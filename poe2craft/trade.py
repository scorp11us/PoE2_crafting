"""Prepare a manual comparison on the official PoE2 market without contacting it."""

import re
from decimal import Decimal

from .analysis import analyze_item


TRADE_URL = "https://pathofexile2.com/trade/search/poe2"
_VALUE = re.compile(r"\{(\d+)\}")


def trade_filters(db, snapshot, text, *, league, tolerance=10):
    """Suggest comparable rolls. Keep the league explicit and never assume price direction."""
    if not league.strip() or not league.isprintable():
        raise ValueError("Provide the league used for the comparison")
    if type(tolerance) is not int or not 0 <= tolerance <= 100:
        raise ValueError("Tolerance must be an integer percentage between 0 and 100")
    item = analyze_item(db, snapshot, text)
    if item["rarity"] == "unique" or "Unidentified" in item["flags"]:
        raise ValueError("Only identified Normal, Magic and Rare equipment is supported")
    stats = []
    unresolved = []
    for entry in item["explicit"]:
        if len(entry["matches"]) != 1:
            unresolved.append(entry["input"]["text"])
            continue
        match = entry["matches"][0]
        for line in match["template"].splitlines():
            indices = [int(i) for i in _VALUE.findall(line)]
            label = _VALUE.sub("#", line)
            # Multiple numbers can represent a damage range. Leave such lines
            # intact rather than guessing how Trade combines their values.
            if len(indices) != 1:
                rendered = _VALUE.sub(lambda m: f"{match['values'][int(m[1])]:g}", line)
                stats.append({"stat": rendered, "groups": [match["group"]]})
                continue
            value = Decimal(str(match["values"][indices[0]]))
            if label == "#% increased Physical Damage":
                previous = next((s for s in stats if s["stat"] == label), None)
                if previous:
                    previous["value"] += value
                    previous["groups"].append(match["group"])
                    continue
            stats.append({"stat": label, "value": value, "groups": [match["group"]]})
    for stat in stats:
        if "value" in stat:
            value = stat["value"]
            margin = abs(value) * tolerance / 100
            stat.update(value=float(value), minimum=float(value - margin), maximum=float(value + margin))
    return {
        "trade_url": TRADE_URL, "league": league.strip(), "snapshot_id": snapshot,
        "base": item["base"], "rarity": item["rarity"], "item_level": item["item_level"],
        "flags": item["flags"], "open_slots": item["open_slots"],
        "fractured": [e["input"]["text"] for e in item["explicit"] if e["input"]["fractured"]],
        "other_effects": item["additional_effects"], "tolerance_percent": tolerance,
        "suggested_stats": stats, "unresolved": unresolved, "issues": item["issues"],
        "verification": "unverified", "listing_prices_fetched": False,
    }


def trade_summary(result):
    lines = [
        result["trade_url"],
        "Manual comparison only. No listings fetched. Verify these provisional filters.",
        f"{result['league']} | {result['base']} | {result['rarity'].title()} | "
        f"iLvl {result['item_level']} | flags: {', '.join(result['flags']) or 'none'}",
    ]
    if result["open_slots"] is not None:
        free = result["open_slots"]
        lines.append(f"Compare open slots: {free['prefix']} prefix, {free['suffix']} suffix")
    for text in result["fractured"]:
        lines.append("Fractured: " + text.replace("\n", " / "))
    for effect in result["other_effects"]:
        lines.append(f"Compare {effect['kind']}: " + effect["text"].replace("\n", " / "))
    lines.append(f"Suggested explicit stats (+/- {result['tolerance_percent']}% of each roll):")
    for stat in result["suggested_stats"]:
        line = stat["stat"]
        if "value" in stat:
            line += f" | {stat['value']:g} | range {stat['minimum']:g} to {stat['maximum']:g}"
        lines.append(line)
    for issue in result["issues"]:
        lines.append("Review: " + issue)
    return "\n".join(lines)
