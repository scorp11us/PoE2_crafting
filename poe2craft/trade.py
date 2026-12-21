"""Prepare a manual comparison on the official PoE2 market without contacting it."""

import re
from decimal import Decimal

from .analysis import analyze_item


TRADE_URL = "https://pathofexile2.com/trade/search/poe2"
_VALUE = re.compile(r"\{(\d+)\}")


def _window(value, tolerance):
    value = Decimal(str(value))
    margin = abs(value) * tolerance / 100
    return {"minimum": float(value - margin), "maximum": float(value + margin)}


def _weapon_filters(weapon, tolerance, mode):
    if not weapon:
        return []
    filters = []
    for key, label in (
        ("physical_dps", "Physical DPS"), ("elemental_dps", "Elemental DPS"),
        ("total_dps", "Total DPS"), ("attacks_per_second", "Attacks per Second"),
        ("critical_hit_percent", "Critical Hit Chance (%)"), ("reload_seconds", "Reload Time (s)"),
    ):
        value = weapon[key]
        if value is None:
            continue
        if mode == "similar":
            bounds = _window(value, tolerance)
        elif key == "reload_seconds":
            bounds = {"minimum": None, "maximum": value}
        else:
            bounds = {"minimum": value, "maximum": None}
        filters.append({"key": key, "stat": label, "value": value, **bounds})
    return filters


def trade_filters(db, snapshot, text, *, league, tolerance=10, profile="equipment",
                  weapon_mode="similar"):
    """Suggest comparable rolls. Keep the league explicit and never assume price direction."""
    if not league.strip() or not league.isprintable():
        raise ValueError("Provide the league used for the comparison")
    if type(tolerance) is not int or not 0 <= tolerance <= 100:
        raise ValueError("Tolerance must be an integer percentage between 0 and 100")
    if profile not in ("equipment", "base") or weapon_mode not in ("similar", "upgrade"):
        raise ValueError("Invalid comparison profile or weapon mode")
    if profile == "base" and weapon_mode == "upgrade":
        raise ValueError("Weapon upgrades require the equipment profile")
    item = analyze_item(db, snapshot, text)
    if item["rarity"] == "unique" or "Unidentified" in item["flags"]:
        raise ValueError("Only identified Normal, Magic and Rare equipment is supported")
    weapon = item["weapon"] if profile == "equipment" else None
    if weapon_mode == "upgrade" and weapon is None:
        raise ValueError("Weapon upgrades require an attack weapon")
    stats = []
    unresolved = []
    for entry in item["explicit"]:
        if len(entry["matches"]) != 1:
            unresolved.append(entry["input"]["text"])
            continue
        if profile == "base":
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
            stat.update(value=float(value), **_window(value, tolerance))
    return {
        "trade_url": TRADE_URL, "league": league.strip(), "snapshot_id": snapshot,
        "profile": profile, "weapon_mode": weapon_mode if weapon else None,
        "weapon": weapon, "weapon_filters": _weapon_filters(weapon, tolerance, weapon_mode),
        "base": item["base"], "rarity": item["rarity"], "item_level": item["item_level"],
        "flags": item["flags"], "open_slots": item["open_slots"],
        "fractured": [e["input"]["text"] for e in item["explicit"] if e["input"]["fractured"]],
        "other_effects": [m for m in item["additional_effects"]
                          if profile == "equipment" or m["kind"] == "implicit"],
        "tolerance_percent": tolerance,
        "suggested_stats": stats, "unresolved": unresolved, "issues": item["issues"],
        "verification": "unverified", "listing_prices_fetched": False,
    }


def trade_summary(result):
    lines = [
        result["trade_url"],
        "Manual comparison only. No listings fetched. Verify these provisional filters.",
        "Comparison profile: " + result["profile"],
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
    weapon = result["weapon"]
    if weapon:
        quality = weapon["quality_percent"]
        lines.append("Displayed quality: " + ("unknown" if quality is None else f"{quality:g}%"))
        estimate = weapon["estimated_physical_dps_at_20_quality"]
        if estimate is not None and quality != 20:
            lines.append(f"Estimated physical DPS at 20% quality: {estimate:.4f}")
        if result["weapon_filters"]:
            lines.append(f"Weapon criteria ({result['weapon_mode']}, current quality, before reload):")
        for stat in result["weapon_filters"]:
            bounds = []
            if stat["minimum"] is not None:
                bounds.append(f"min {stat['minimum']:g}")
            if stat["maximum"] is not None:
                bounds.append(f"max {stat['maximum']:g}")
            lines.append(f"{stat['stat']} | {stat['value']:g} | " + ", ".join(bounds))
        lines.extend("Weapon: " + issue for issue in weapon["issues"])
    if result["suggested_stats"]:
        lines.append(f"Optional explicit stats (+/- {result['tolerance_percent']}% of each roll):")
    for stat in result["suggested_stats"]:
        line = stat["stat"]
        if "value" in stat:
            line += f" | {stat['value']:g} | range {stat['minimum']:g} to {stat['maximum']:g}"
        lines.append(line)
    for issue in result["issues"]:
        lines.append("Review: " + issue)
    return "\n".join(lines)
