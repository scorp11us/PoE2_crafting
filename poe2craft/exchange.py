"""Hourly PoE2 Currency Exchange volumes. No player session or game access."""

from datetime import datetime, timezone
from fractions import Fraction
import json
import os
import re
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


URL = "https://web.poecdn.com/api/currency-exchange/poe2"
IDS = {
    "exalt": "CurrencyAddModToRare",
    "divine": "CurrencyModValues",
    "chaos": "CurrencyRerollRare",
    "transmute": "CurrencyUpgradeToMagic",
    "augment": "CurrencyAddModToMagic",
    "regal": "CurrencyUpgradeMagicToRare",
}
CURRENCIES = {"Metadata/Items/Currency/" + v: k for k, v in IDS.items()}


def current_hour():
    return int(time.time()) // 3600 * 3600


def parse_hour(text):
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:00Z", text):
        raise ValueError("Specify a UTC hour such as 2026-01-01T12:00Z")
    return int(datetime.strptime(text, "%Y-%m-%dT%H:00Z").replace(tzinfo=timezone.utc).timestamp())


def hour_label(hour):
    return datetime.fromtimestamp(hour, timezone.utc).strftime("%Y-%m-%dT%H:00Z")


def _validate_hour(hour):
    if type(hour) is not int or hour <= 0 or hour % 3600 or hour >= current_hour():
        raise ValueError("Choose a completed UTC hour")


def _fetch(hour):
    client = os.getenv("POE_CLIENT_ID", "")
    contact = os.getenv("POE_CONTACT", "")
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", client) or not re.fullmatch(r"[^()\s]+", contact) \
            or not contact.isascii() or not contact.isprintable():
        raise ValueError("Set POE_CLIENT_ID and POE_CONTACT locally before fetching GGG data")
    request = Request(f"{URL}/{hour}", headers={
        "User-Agent": f"OAuth {client}/1.0.0 (contact: {contact}) PoE2Craft",
        "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        retry = exc.headers.get("Retry-After")
        wait = f" Retry-After: {retry}." if retry else ""
        raise ValueError(f"GGG returned HTTP {exc.code}.{wait} No rates saved.") from exc


def _pairs(markets):
    for market in markets:
        if not isinstance(market, dict):
            raise ValueError("Invalid market entry")
        pair = market.get("market_pair")
        if pair is None and isinstance(market.get("market_id"), str):
            pair = market["market_id"].split("|")
        if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(s, str) for s in pair):
            raise ValueError("Invalid market pair")
        mapped = {CURRENCIES.get(key): key for key in pair}
        if "exalt" not in mapped or None in mapped or len(mapped) != 2:
            continue
        currency = next(k for k in mapped if k != "exalt")
        league = market.get("league")
        volumes = market.get("volume_traded")
        if not isinstance(league, str) or not league.strip() or not isinstance(volumes, dict):
            raise ValueError("Invalid league or missing volume_traded")
        units, exalts = volumes.get(mapped[currency]), volumes.get(mapped["exalt"])
        if any(type(n) is not int or not 0 <= n < 2**63 for n in (units, exalts)):
            raise ValueError(f"Invalid volume for {currency} in {league}")
        if units and exalts:
            yield league, currency, units, exalts


def update_exchange(db, hour=None, *, file=None):
    """Fetch once per completed hour, or read an isolated offline response."""
    source = "file" if file is not None else "ggg"
    if hour is None:
        if file is not None:
            raise ValueError("File import requires --hour for the start of the digest")
        hour = current_hour() - 3600
    _validate_hour(hour)
    result = {"source": source, "hour": hour_label(hour)}
    stored = db.execute("SELECT 1 FROM exchange_hours WHERE source=? AND hour=?",
                        (source, hour)).fetchone()
    if not stored or file is not None:
        data = json.loads(file.read_bytes()) if file is not None else _fetch(hour)
        if not isinstance(data, dict) or type(data.get("next_change_id")) is not int:
            raise ValueError("Invalid exchange digest")
        if data["next_change_id"] == hour:
            raise ValueError("No completed digest available. Wait until the next UTC hour.")
        if data["next_change_id"] != hour + 3600 or not isinstance(data.get("markets"), list):
            raise ValueError("Expected one hourly digest matching the requested UTC hour")
        rows = list(_pairs(data["markets"]))
        if not rows:
            raise ValueError("No supported Exalted Orb markets with positive volume")
        if stored:
            existing = db.execute("""SELECT league,currency,units,exalts FROM exchange_rates
                                     WHERE source=? AND hour=?""", (source, hour))
            if sorted(map(tuple, existing)) != sorted(rows):
                raise ValueError("Different file rates already stored for this UTC hour")
        else:
            with db:
                db.execute("INSERT INTO exchange_hours(source,hour) VALUES (?,?)", (source, hour))
                db.executemany("INSERT INTO exchange_rates VALUES (?,?,?,?,?,?)",
                               [(source, hour, *row) for row in rows])
    counts = db.execute("""SELECT league, count(*) FROM exchange_rates
                           WHERE source=? AND hour=? GROUP BY league ORDER BY league""", (source, hour))
    return dict(result, cached=bool(stored), pairs_by_league=dict(counts.fetchall()))


def rate_history(db, league, *, source="ggg", hour=None, limit=1):
    if not league.strip() or type(limit) is not int or limit < 1:
        raise ValueError("Provide a league and a positive history length")
    if hour is not None:
        _validate_hour(hour)
    rows = db.execute("""
        SELECT hour, imported_at, currency, units, exalts
        FROM exchange_rates JOIN exchange_hours USING (source, hour)
        WHERE source=? AND league=? AND (? IS NULL OR hour=?)
        ORDER BY hour DESC, currency
    """, (source, league, hour, hour))
    history = []
    for row in rows:
        label = hour_label(row["hour"])
        if not history or history[-1]["hour"] != label:
            if len(history) == limit:
                break
            history.append({"source": source, "league": league, "hour": label,
                            "imported_utc": row["imported_at"],
                            "hours_since_close": (current_hour() - row["hour"]) // 3600 - 1,
                            "pairs": {}})
        history[-1]["pairs"][row["currency"]] = {
            "units": row["units"], "exalts": row["exalts"],
            "exalts_per_unit": row["exalts"] / row["units"],
        }
    if not history:
        raise ValueError(f"No {source} rates for {league!r} in the requested period")
    return history


def local_rates(league, values):
    """Explicit assumptions for a single calculation, never stored as market history."""
    if not league.strip():
        raise ValueError("Choose a league")
    rates = {}
    for pair in values:
        key, _, amount = pair.partition("=")
        if key not in IDS or key == "exalt" or key in rates:
            raise ValueError(f"Unknown, fixed or duplicate currency: {key}")
        if not re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,12})?", amount) or Fraction(amount) <= 0:
            raise ValueError("Use a positive Exalted Orb price, for example --rate regal=0.25")
        rates[key] = amount
    return {"source": "local", "league": league, "assumed_exalts_per_unit": rates}


def prices_in_exalts(digest):
    if digest["source"] == "scout":
        return {key: Fraction(str(row["exalts_per_unit"])) for key, row in digest["quotes"].items()}
    if digest["source"] == "local":
        return {"exalt": Fraction(1), **{k: Fraction(v) for k, v in
                                        digest["assumed_exalts_per_unit"].items()}}
    return {"exalt": Fraction(1), **{
        k: Fraction(row["exalts"], row["units"]) for k, row in digest["pairs"].items()
    }}
