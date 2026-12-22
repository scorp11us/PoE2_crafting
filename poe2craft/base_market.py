"""Normal bow medians from the public POE2WAY market page. Never execute page scripts."""
from datetime import date, datetime, timezone
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BANDS = ("<75", "75-79", "80", "81", "82", "83+")
ROOT = "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow"
# The local b8aecd3 export reverses this pair. Only remap for price lookup.
CORRECTIONS = {("Double Limb Bow", ROOT+"12"): ROOT+"11", ("Greatbow", ROOT+"11"): ROOT+"12"}


def band(level):
    if level < 75:
        return "<75"
    if level < 80:
        return "75-79"
    return str(level) if level < 83 else "83+"


def parse_page(page, league, today):
    decoder = json.JSONDecoder()
    for chunk in page.split("self.__next_f.push(")[1:]:
        try:
            frame, _ = decoder.raw_decode(chunk)
            if frame[0] != 1 or '"asOfDay"' not in frame[1]:
                continue
            props = json.loads(frame[1].split(":", 1)[1])[3]["children"][3]
            data = props["initial"]
        except (ValueError, KeyError, TypeError, IndexError):
            continue
        if data.get("league") != league or props.get("initialKind") != "normal":
            continue
        if data.get("windowDays") != 14 or not 0 <= (today-date.fromisoformat(data["asOfDay"])).days <= 2:
            continue
        prices = {}
        for item in data["items"]:
            if item.get("cls") != "bows" or item.get("baseKind") != "normal":
                continue
            key = item["baseId"]
            if not key.startswith(ROOT) or key in prices:
                raise ValueError("Invalid bow identity")
            levels = {}
            for name, row in item["bands"].items():
                price, n = row.get("medianEx"), row.get("listings")
                if name not in BANDS or type(n) is not int or n < 3:
                    continue
                if type(price) not in (float, int) or not 0 < price < 10**12:
                    continue
                if not 0 <= (today-date.fromisoformat(row["latestDay"])).days < 14:
                    continue
                levels[name] = dict(price=str(price), listings=n, day=row["latestDay"])
            prices[key] = dict(name=item["nameEn"], bands=levels)
        if prices:
            return dict(league=league, as_of=data["asOfDay"], bows=prices)
    raise ValueError("No matching normal bow market")


def download_bases(league):
    url = "https://www.poe2way.com/market/bases?" + urlencode({"league": league})
    request = Request(url, headers={"User-Agent": "PoE2Craft/1.0 (bow prices)", "Accept": "text/html"})
    with urlopen(request, timeout=15) as response:
        page = response.read(8_000_000).decode("utf-8")
    return parse_page(page, league, datetime.now(timezone.utc).date())


def lookup(book, item):
    data = book.get("market_bases")
    if not item or not data or data["league"] != book["source"]["league"]:
        return None
    key = CORRECTIONS.get((item["base"], item["base_id"]), item["base_id"])
    row = data["bows"].get(key)
    if not row or row["name"] != item["base"]:
        return None
    group = band(item["item_level"])
    quote = row["bands"].get(group)
    if quote:
        return dict(quote, source="POE2WAY", band=group, as_of=data["as_of"], base_id=key)
