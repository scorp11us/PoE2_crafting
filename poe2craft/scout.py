"""PoE2 Scout public currency and league data."""

from datetime import datetime, timezone
import json
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .exchange import CURRENCIES, IDS


CACHE_SECONDS = 6 * 3600
ENDPOINT = "https://api.poe2scout.com/poe2/Leagues/"


def _league(value):
    value = value.strip()
    if not value or value in (".", "..") or not value.isprintable() or "/" in value or "\\" in value:
        raise ValueError("Provide a valid PoE2 league name")
    return value


def _fetch(league, category="currency"):
    url = (ENDPOINT + quote(league, safe="") + "/Currencies/ByCategory"
           f"?category={category}&perPage=100&referenceCurrency=exalted&dataPoints=7&frequencyHours=6")
    return _request(url)


def _request(url):
    request = Request(url, headers={"User-Agent": "PoE2Craft/1.0 (currency lookup)",
                                    "Accept": "application/json"})
    try:
        with urlopen(request, timeout=20) as response:
            return json.load(response)
    except HTTPError as exc:
        retry = exc.headers.get("Retry-After")
        wait = f" Retry-After: {retry}." if retry else ""
        raise ValueError(f"PoE2 Scout HTTP {exc.code}.{wait} No rates saved.") from exc


def _valid_price(value):
    return type(value) in (float, int) and 0 < value < 10**15


def _last_point(logs):
    """Historical buckets may be null or differ from the current quote."""
    latest = None
    for point in logs if isinstance(logs, list) else []:
        if not isinstance(point, dict) or not _valid_price(point.get("Price")):
            continue
        try:
            when = datetime.fromisoformat(point["Time"])
            if when.tzinfo is None:
                continue
            stamp = when.astimezone(timezone.utc).isoformat()
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if latest is None or stamp > latest["time_utc"]:
            latest = {"time_utc": stamp, "exalts_per_unit": point["Price"]}
    return latest


def _quotes(data, currencies=CURRENCIES):
    if (not isinstance(data, dict) or not isinstance(data.get("Items"), list)
            or str(data.get("CurrentPage")) != "1" or str(data.get("Pages")) != "1"
            or str(data.get("Total")) != str(len(data["Items"]))):
        raise ValueError("Incomplete or unexpected Scout response. No rates saved.")
    quotes = {}
    seen = set()
    for item in data["Items"]:
        if not isinstance(item, dict) or not isinstance(item.get("BaseItemTypeId"), str):
            raise ValueError("Invalid Scout currency record")
        currency = currencies.get(item["BaseItemTypeId"])
        if currency is None:
            continue
        if currency in seen:
            raise ValueError(f"Duplicate Scout currency: {currency}")
        seen.add(currency)
        price = item.get("CurrentPrice")
        if price is None or price == 0:
            continue
        if not _valid_price(price):
            raise ValueError(f"Invalid Scout price for {currency}")
        quotes[currency] = {"exalts_per_unit": price, "last_history": _last_point(item.get("PriceLogs"))}
    if quotes.get("exalt", {}).get("exalts_per_unit") != 1 or len(quotes) < 2:
        raise ValueError("Scout did not return usable Exalted Orb reference prices")
    return quotes


def _report(league, fetched, quotes, now):
    return {
        "source": "scout", "league": league,
        "fetched_utc": datetime.fromtimestamp(fetched, timezone.utc).isoformat(),
        "age_hours": max(0, now - fetched) // 3600,
        "missing_currencies": sorted(IDS.keys() - quotes.keys()),
        "quotes": quotes,
    }


def scout_history(db, league, *, limit=1, hour=None):
    """Never use the network here, even when local data is old or absent."""
    league = _league(league)
    if type(limit) is not int or not 1 <= limit < 2**63:
        raise ValueError("Provide a positive history length")
    rows = db.execute("""
        SELECT fetched_at, quotes FROM scout_snapshots
        WHERE league=? AND (? IS NULL OR (fetched_at>=? AND fetched_at<?+3600))
        ORDER BY fetched_at DESC LIMIT ?
    """, (league, hour, hour, hour, limit))
    now = int(time.time())
    history = [_report(league, row[0], json.loads(row[1]), now) for row in rows]
    if not history:
        raise ValueError(f"No saved Scout rates for {league!r} in the requested period. "
                         "Use scout-update for a manual download.")
    return history


def update_scout(db, league):
    league = _league(league)
    row = db.execute("""SELECT fetched_at, quotes FROM scout_snapshots
                        WHERE league=? ORDER BY fetched_at DESC LIMIT 1""", (league,)).fetchone()
    now = int(time.time())
    if row and now - row[0] < CACHE_SECONDS:
        return dict(_report(league, row[0], json.loads(row[1]), now), cached=True)
    quotes = _quotes(_fetch(league))
    fetched = int(time.time())
    with db:
        db.execute("INSERT INTO scout_snapshots VALUES (?,?,?)", (league, fetched, json.dumps(quotes)))
    return dict(_report(league, fetched, quotes, fetched), cached=False)
