"""Weapon comparisons from displayed English properties, independent of affix rolls."""

from decimal import Decimal
import re

from .items import Item


_ELEMENTS = ("fire", "cold", "lightning")
_NUMBER = r"(?:\d{1,3}(?:,\d{3}){1,2}|\d{1,9})"
_DAMAGE = re.compile(
    rf"({_NUMBER})\s*[-–—]\s*({_NUMBER})(?:\s*\((fire|cold|lightning|chaos|physical)\))?", re.I
)
_SCALARS = {
    "Quality": ("quality_percent", r"\+?(\d{1,3})%"),
    "Critical Hit Chance": ("critical_hit_percent", r"(\d{1,3}(?:\.\d{1,4})?)%"),
    "Attacks per Second": ("attacks_per_second", r"(\d{1,4}(?:\.\d{1,4})?)"),
    "Reload Time": ("reload_seconds", r"(\d{1,4}(?:\.\d{1,4})?)"),
}
_DAMAGE_KEYS = {"Physical Damage", "Elemental Damage", "Fire Damage", "Cold Damage",
                "Lightning Damage", "Chaos Damage"}


def _ranges(label, text):
    kind = label.split()[0].lower()
    # Thousands separators in English numbers are not element separators.
    parts = re.split(r",\s+|(?<=\)),", text) if kind == "elemental" else [text]
    ranges = {}
    for part in parts:
        match = _DAMAGE.fullmatch(part.strip())
        if not match:
            return None
        low, high = (int(s.replace(",", "")) for s in match.group(1, 2))
        tag = (match[3] or kind).lower()
        if low > high or tag in ranges:
            return None
        if kind == "elemental":
            if tag not in _ELEMENTS and not (tag == "elemental" and len(parts) == 1):
                return None
        elif tag != kind:
            return None
        ranges[tag] = [low, high]
    return ranges


def weapon_report(item: Item, base: dict) -> dict | None:
    """Keep property issues separate from crafting eligibility."""
    props = base["properties"]
    fields = [line.partition(":") for line in item.property_lines]
    if ("Attacks per Second" not in props and base["class_id"] != "Crossbows"
            and not any(k in _DAMAGE_KEYS or k == "Attacks per Second" for k, _, _ in fields)):
        return None
    result = {key: None for key, _ in _SCALARS.values()}
    damage, issues, seen = {}, [], set()
    invalid_damage = False
    for label, _, raw in fields:
        value = raw.strip().removesuffix(" (augmented)").strip()
        if label in _SCALARS:
            key, pattern = _SCALARS[label]
            match = re.fullmatch(pattern, value)
            number = float(match[1]) if match else None
            if (label in seen or number is None or
                    (label in ("Quality", "Critical Hit Chance") and number > 100) or
                    (label == "Attacks per Second" and number == 0)):
                issues.append(f"Invalid or duplicate weapon property: {label}")
                number = None
            result[key] = number
            seen.add(label)
        elif label in _DAMAGE_KEYS:
            ranges = _ranges(label, value)
            if (not ranges or label in seen or damage.keys() & ranges.keys()
                    or (label == "Elemental Damage" and any(k in damage for k in _ELEMENTS))
                    or ("Elemental Damage" in seen and label.split()[0].lower() in _ELEMENTS)):
                issues.append(f"Invalid or overlapping damage ranges: {label}")
                invalid_damage = True
            else:
                damage.update(ranges)
            seen.add(label)

    aps = result["attacks_per_second"]
    if aps is None and "Attacks per Second" not in seen:
        issues.append("Missing Attacks per Second. Copy the full weapon properties.")
    if "physical" not in damage and "Physical Damage" not in seen and (
        "Physical Damage" in props or base["class_id"] == "Crossbows"
    ):
        issues.append("Missing Physical Damage. Total DPS unavailable.")
        invalid_damage = True
    if not damage and not invalid_damage:
        issues.append("No weapon damage ranges found.")
    result.update(damage=damage, issues=issues, physical_dps=None, elemental_dps=None,
                  chaos_dps=None, total_dps=None, estimated_physical_dps_at_20_quality=None)
    if not aps or not damage or invalid_damage:
        return result

    # Displayed damage and speed already include local modifiers and current quality.
    dps = {k: Decimal(sum(pair)) * Decimal(str(aps)) / 2 for k, pair in damage.items()}
    result["total_dps"] = float(sum(dps.values()))
    if "chaos" in dps:
        result["chaos_dps"] = float(dps["chaos"])
    elemental = [v for k, v in dps.items() if k in _ELEMENTS or k == "elemental"]
    if elemental:
        result["elemental_dps"] = float(sum(elemental))
    if "physical" in dps:
        result["physical_dps"] = float(dps["physical"])
        quality = result["quality_percent"]
        if (quality is not None and quality <= 20 and not item.flags and item.rarity != "unique"
                and not any("quality" in mod.text.lower() for mod in item.modifiers)):
            estimate = dps["physical"] * 120 / (100 + Decimal(str(quality)))
            result["estimated_physical_dps_at_20_quality"] = float(round(estimate, 4))
    return result


def weapon_summary(weapon):
    if weapon is None:
        return []
    lines = []
    for key, label in (
        ("quality_percent", "Quality (%)"), ("attacks_per_second", "Attacks per second"),
        ("critical_hit_percent", "Critical hit chance (%)"), ("reload_seconds", "Reload (s)"),
        ("physical_dps", "Physical DPS"), ("elemental_dps", "Elemental DPS"),
        ("chaos_dps", "Chaos DPS"), ("total_dps", "Total weapon DPS before reload"),
        ("estimated_physical_dps_at_20_quality", "Estimated physical DPS at 20% quality"),
    ):
        if weapon[key] is not None:
            lines.append(f"{label}: {weapon[key]:g}")
    lines.extend("Weapon: " + issue for issue in weapon["issues"])
    return lines


def bow_properties(item: Item, base: dict) -> dict:
    """Keep absent properties distinct from a malformed or duplicate line."""
    result = {"quality": None, "sockets": None, "invalid": []}
    for label, key, pattern in (("Quality", "quality", _SCALARS["Quality"][1]),
                                ("Sockets", "sockets", r"S(?:\s+S)*")):
        values = [line.partition(":")[2].strip() for line in item.property_lines if line.startswith(label + ":")]
        if not values:
            continue
        value = values[0]
        if key == "quality":
            value = value.removesuffix(" (augmented)").strip()
        match = re.fullmatch(pattern, value)
        if len(values) != 1 or not match or (key == "quality" and int(match[1]) > 100):
            result["invalid"].append(key)
        else:
            result[key] = int(match[1]) if key == "quality" else len(value.split())

    # Warbow's inherent bonus may appear both on the copy and in the catalog.
    effects = {m.text for m in item.modifiers if m.kind == "implicit"}
    effects.update(m["text"] for m in base["implicits"])
    result["quality_cap"] = 40 if "+20% to Maximum Quality" in effects else 20
    return result
