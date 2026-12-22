"""League-scoped auto quotes for the overlay. Never transmit bow or account data."""
from concurrent.futures import Future
import json
from threading import Thread
import time

from .base_market import download_bases
from .economy import CORE, OPTIONAL, parse_prices
from .exchange import CURRENCIES
from .omens import label
from .scout import ENDPOINT, _fetch, _league, _quotes, _request, _valid_price

CACHE_SECONDS = 3600
MODES = ("Auto", "Auto HC", "Standard", "Hardcore", "Manual")
CURRENCY = {**CURRENCIES, "Metadata/Items/Currency/CurrencyRemoveMod": "annul",
            "Metadata/Items/Currency/CurrencyUpgradeToRare": "alchemy"}
ESSENCE_NAMES = {label(code): code for code in OPTIONAL if code != "alchemy"}


def current_league(mode):
    if mode in ("Standard", "Hardcore"):
        return mode
    if mode not in MODES[:2]:
        raise ValueError("Invalid league selection")
    leagues = _request(ENDPOINT.rstrip("/"))
    selected = [x["Value"] for x in leagues if x.get("IsCurrent") is True
                and x["Value"].startswith("HC ") == (mode == "Auto HC")]
    if len(selected) != 1:
        raise ValueError("Cannot identify the active league")
    return _league(selected[0])


def decimal(value):
    if not _valid_price(value):
        raise ValueError("Invalid currency quote")
    result = f"{value:.12f}".rstrip("0").rstrip(".")
    if result == "0":
        raise ValueError("Price below supported precision")
    return result


def essence_prices(data):
    items = data["Items"]
    if not isinstance(items, list) or int(data["CurrentPage"]) != 1 or int(data["Pages"]) != 1 or int(data["Total"]) != len(items):
        raise ValueError("Incomplete essence data")
    result = {}
    for item in items:
        key = ESSENCE_NAMES.get(item.get("Text"))
        value = item.get("CurrentPrice")
        if not key or not value:
            continue
        if key in result:
            raise ValueError("Duplicate essence")
        result[key] = decimal(value)
    return result


def download(mode, previous=None):
    league = current_league(mode)
    quotes = _quotes(_fetch(league), CURRENCY)
    rates = {k: decimal(v["exalts_per_unit"]) for k, v in quotes.items() if k in (*CORE, "alchemy")}
    parse_prices(dict(rates, base=0))
    try:
        extra = essence_prices(_fetch(league, "essences"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        extra = {}
    result = dict(league=league, fetched=int(time.time()), rates={**rates, **extra}, essences=len(extra))
    if previous is not None:
        old = previous.get("market_bases") or {}
        if old.get("league") == league and 0 <= time.time() - old.get("fetched", 0) < 3 * CACHE_SECONDS:
            result["market_bases"] = old
        else:
            try:
                result["market_bases"] = dict(download_bases(league), fetched=int(time.time()))
            except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
                result["base_error"] = True
    return result


def write_data(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


class Market:
    def __init__(self, path, enabled=True):
        self.path = path
        self.mode = "Auto" if enabled else "Manual"
        self.quotes = {}
        self.bases = {}
        self.job = None
        self.failed = False
        self.next_check = 0
        if enabled:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data["mode"] in MODES:
                    self.mode = data["mode"]
                if isinstance(data["bases"], dict):
                    self.bases = data["bases"]
                for key, snapshot in data["quotes"].items():
                    parse_prices(dict(snapshot["rates"], base=0))
                    _league(snapshot["league"])
                    if 0 < snapshot["fetched"] <= time.time():
                        self.quotes[key] = snapshot
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass

    @property
    def snapshot(self):
        return self.quotes.get(self.mode)

    def save(self):
        write_data(self.path, dict(mode=self.mode, quotes=self.quotes, bases=self.bases))

    def select(self, mode):
        if mode not in MODES:
            raise ValueError("Unknown price source")
        self.mode, self.failed, self.next_check = mode, False, 0
        self.save()

    def book(self, manual):
        if self.mode == "Manual":
            return manual
        snap = self.snapshot
        if not snap:
            return {}
        data = snap.get("market_bases")
        if data and not 0 <= time.time() - data.get("fetched", 0) < 4 * CACHE_SECONDS:
            data = None
        return dict(rates=snap["rates"], bases=self.bases.get(snap["league"], {}), market_bases=data,
                    source={"league": snap["league"], "fetched": snap["fetched"]})

    def tick(self):
        """Called on the GUI thread. Only the daemon touches the network."""
        now = time.time()
        if self.job:
            mode, job = self.job
            if not job.done():
                return False
            self.job = None
            try:
                self.quotes[mode] = job.result()
                self.save()
            except Exception:
                if mode == self.mode:
                    self.failed = True
                    self.next_check = now + 1800
            else:
                if mode == self.mode:
                    self.failed = False
            return True
        if self.mode == "Manual" or now < self.next_check:
            return False
        if self.snapshot and now - self.snapshot["fetched"] < CACHE_SECONDS and (
                "market_bases" in self.snapshot or self.snapshot.get("base_error")):
            return False
        mode, job = self.mode, Future()
        previous = self.snapshot or {}
        self.job = mode, job

        def run():
            try:
                job.set_result(download(mode, previous))
            except Exception as exc:
                job.set_exception(exc)

        Thread(target=run, daemon=True).start()
        return True
