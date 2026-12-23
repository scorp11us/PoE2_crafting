"""Resolve copied equipment against one unverified ordinary-modifier snapshot."""

from collections import Counter
from dataclasses import asdict, replace
from functools import lru_cache
import re
import sqlite3

from .guaranteed import replacement_rows
from .bow_special import revealed_rows
from .bows import SHORT, ROOT
from .catalog import find_base, normal_pool
from .items import Item, ModifierText, parse_item
from .weapons import bow_properties, weapon_report


def _resolve_base(db, snapshot, item: Item):
    name = item.base_text
    if item.rarity == "magic":
        # A magic item's single name can contain a prefix and/or suffix.
        names = db.execute("SELECT DISTINCT name FROM bases WHERE snapshot_id=?", (snapshot,))
        padded = f" {name.casefold()} "
        matches = [r[0] for r in names if f" {r[0].casefold()} " in padded]
        if matches:
            width = max(map(len, matches))
            longest = [s for s in matches if len(s) == width]
            if len(longest) != 1:
                raise ValueError(f"Ambiguous magic item base: {name}")
            name = longest[0]
    if name.casefold() == SHORT.casefold() and any(
        m.kind == "implicit" and "when forking" in m.text.casefold() for m in item.modifiers
    ) and db.execute("SELECT 1 FROM bases WHERE snapshot_id=? AND base_id=?",
                     (snapshot, ROOT + "Verisium2b")).fetchone():
        name = ROOT + "Verisium2b"
    base = find_base(db, snapshot, name)
    class_id = base["class_id"]
    singular = db.execute(
        "SELECT name FROM item_classes WHERE snapshot_id=? AND class_id=?",
        (snapshot, class_id)
    ).fetchone()[0]
    class_name = re.sub(r"(_(?:str|dex|int))+$", "", class_id).replace("_", " ")
    if item.item_class and item.item_class.casefold() not in {
        class_name.casefold(), (singular or "").casefold()
    }:
        raise ValueError(f"Item Class {item.item_class!r} does not match {base['name']}")
    return base


_NUMBER = r"-?\d+(?:\.\d+)?"
_ROLL = rf"({_NUMBER})(?:\(({_NUMBER})[-–—]({_NUMBER})\))?"


@lru_cache(maxsize=1024)
def _pattern(template):
    # Escape literal stats, including plus signs, parentheses and percent signs.
    parts = re.split(r"\{(\d+)\}", template)
    pattern = "".join(_ROLL if i % 2 else re.escape(s) for i, s in enumerate(parts))
    return re.compile(pattern, re.I), tuple(map(int, parts[1::2]))


def _roll_values(match, indices, ranges):
    if not match or set(indices) != set(range(len(ranges))):
        return None
    values = {}
    for i, index in enumerate(indices):
        raw, lo, hi = match.groups()[3*i:3*i+3]
        value = float(raw)
        low, high = ranges[index]
        if not low <= value <= high or values.get(index, value) != value:
            return None
        if lo is not None and (float(lo), float(hi)) != (low, high):
            return None
        values[index] = value
    return [values[i] for i in range(len(values))]


def implicit_rolls(db, snapshot, item):
    """Match the complete set of base implicits before an implicit-only reroll."""
    base = find_base(db, snapshot, item["base_id"])
    copied = [m for m in item["additional_effects"] if m["kind"] == "implicit"]
    rolls = []
    for implicit in base["implicits"]:
        pattern, indices = _pattern(implicit["text"])
        ranges = implicit.get("v", [])
        matches = [(m, values) for m in copied
                   if (values := _roll_values(pattern.fullmatch(m["text"]), indices, ranges)) is not None]
        if len(matches) != 1:
            raise ValueError("Copy the full matching bow implicit and its numeric value")
        mod, values = matches[0]
        copied.remove(mod)
        if any(low != high for low, high in ranges):
            rolls.append(dict(template=implicit["text"], values=values, ranges=ranges))
    if copied or not rolls:
        raise ValueError("No matching variable bow implicit")
    return rolls


def _match(mod: ModifierText, row: dict):
    if row["mod_id"].startswith("desecrated:") and not mod.desecrated:
        return None
    if mod.kind != "plain" and mod.kind != row["affix"]:
        return None
    if mod.tier is not None and mod.tier != row["tier"]:
        return None
    if mod.name and row["tier_name"] and mod.name.casefold() != row["tier_name"].casefold():
        return None
    pattern, indices = _pattern(row["template"])
    match = pattern.fullmatch(mod.text)
    if (not match and row["group_id"] == "AdditionalArrows"
            and row["template"] == "+{0}% Surpassing chance to fire an additional Arrow"):
        alternate, _ = _pattern("Bow Attacks have +{0}% Surpassing chance to fire an additional Projectile")
        match = alternate.fullmatch(mod.text)
    values = _roll_values(match, indices, row["ranges"])
    if values is None:
        return None
    return {
        "mod_id": row["mod_id"], "affix": row["affix"], "tier": row["tier"],
        "tier_name": row["tier_name"], "group": row["group_id"], "template": row["template"],
        "values": values,
    }


def _resolve_modifiers(item: Item, pool):
    mods = item.modifiers
    candidates = []
    issues = []
    multiline = [r for r in pool if "\n" in r["template"]]
    for i, mod in enumerate(mods):
        if mod.kind in ("implicit", "rune", "enchant"):
            continue
        if mod.kind == "plain":
            # Never guess whether two plain stats are a hybrid or separate rolls.
            for row in multiline:
                size = row["template"].count("\n") + 1
                chunk = mods[i:i+size]
                if len(chunk) == size and all(m.kind == "plain" for m in chunk):
                    joined = ModifierText("\n".join(m.text for m in chunk))
                    if _match(joined, row):
                        issues.append("Possible multi-line modifier. Copy with advanced details.")
                        break
        matches = [m for row in pool if (m := _match(mod, row)) is not None]
        entry = {"input": asdict(mod), "matches": matches}
        candidates.append(entry)
        if not matches:
            without_tier = replace(mod, tier=None)
            alternatives = ([m for row in pool if (m := _match(without_tier, row)) is not None]
                            if mod.tier is not None else [])
            if alternatives:
                entry["tier_conflicts"] = alternatives
                tiers = sorted({m["tier"] for m in alternatives})
                issues.append(f"Copied tier {mod.tier} conflicts with catalog {tiers}: {mod.text}")
            else:
                issues.append(f"No matching ordinary tier: {mod.text}")
        elif len(matches) > 1:
            issues.append(f"Ambiguous tier: {mod.text}")
    return candidates, issues


_SIDES = ("prefix", "suffix")
_LIMIT = {"normal": 0, "magic": 1, "rare": 3}
_ADJUSTMENT = re.compile(r"([+-]?\d+) (Prefix|Suffix) Modifiers? allowed", re.I)


def _adjustments(item, base, issues):
    changes = Counter()
    seen = set()
    for mod in item.modifiers:
        if mod.kind not in ("implicit", "rune", "enchant"):
            continue
        for line in mod.text.splitlines():
            match = _ADJUSTMENT.fullmatch(line)
            if match:
                side = match[2].lower()
                changes[side] += int(match[1])
                if mod.kind == "implicit":
                    seen.add(side)
            elif "modifier" in line.lower() and "allowed" in line.lower():
                issues.append(f"Unsupported slot rule: {line}")
    for implicit in base["implicits"]:
        for side in re.findall(r"(Prefix|Suffix) Modifiers? allowed", implicit["text"], re.I):
            if side.lower() not in seen:
                issues.append(f"Missing base slot rule for {side}")
    return changes


def slots(rarity, changes, counts):
    if rarity == "normal":
        return {side: -counts[side] for side in _SIDES}
    return {side: max(0, _LIMIT[rarity] + changes[side]) - counts[side] for side in _SIDES}


ACTIONS = {
    "transmute": ("Orb of Transmutation", "normal", "magic"),
    "augment": ("Orb of Augmentation", "magic", "magic"),
    "regal": ("Regal Orb", "magic", "rare"),
    "exalt": ("Exalted Orb", "rare", "rare"),
}


def eligible_tiers(remaining, free, blocked):
    return [r for r in remaining if free[r["affix"]] > 0 and blocked.isdisjoint(r["families"])]


def _operations(item, changes, counts, remaining):
    """Preview basic add-one operations using the target rarity's slot limits."""
    options = []
    for key, (currency, source, target) in ACTIONS.items():
        if source != item.rarity:
            continue
        tiers = eligible_tiers(remaining, slots(target, changes, counts), set())
        if tiers:
            options.append({
                "action": key, "currency": currency, "result_rarity": target,
                "candidate_tiers": dict(Counter(r["affix"] for r in tiers)),
                "unknown_weights": sum(r["weight"] is None for r in tiers),
            })
    return options


def analyze_item(db: sqlite3.Connection, snapshot: int, text: str) -> dict:
    report, _ = prepare_item(db, snapshot, text)
    return report


def prepare_item(db: sqlite3.Connection, snapshot: int, text: str) -> tuple[dict, list[dict]]:
    """Resolve the item and return the remaining pool before any rarity transition."""
    item = parse_item(text)
    base = _resolve_base(db, snapshot, item)
    pool = normal_pool(db, snapshot, base["base_id"], item.item_level)
    special = replacement_rows(db, snapshot, item.item_level) if base["class_id"] == "Bows" and item.rarity == "rare" else []
    marked = [m for m in item.modifiers if m.desecrated]
    if marked and (item.rarity != "rare" or base["class_id"] != "Bows" or len(marked) != 1):
        raise ValueError("Only one revealed desecrated modifier on a Rare bow is supported")
    if marked:
        special.extend(revealed_rows(db, snapshot, item.item_level))
    explicit, issues = _resolve_modifiers(item, pool + special)
    changes = _adjustments(item, base, issues)
    if item.rarity == "unique" or base["class_id"] == "Charms":
        issues.append("Standard equipment limits are unsupported for this item")
    if "Unidentified" in item.flags:
        issues.append("Unidentified item")
    if item.rarity in ("magic", "rare") and not explicit:
        issues.append("No explicit modifiers found. Check the copied text.")

    headers = Counter(mod.kind for mod in item.modifiers if mod.kind in _SIDES)
    counts, blocked = Counter(), set()
    families_by_id = {r["mod_id"]: r["families"] for r in pool + special}
    for entry in explicit:
        if len(entry["matches"]) != 1:
            continue
        match = entry["matches"][0]
        if match["mod_id"].startswith("desecrated:"):
            entry["reveal"] = next(r for r in special if r["mod_id"] == match["mod_id"]
                                   and r["tier"] == match["tier"])
        families = set(families_by_id[match["mod_id"]])
        if blocked & families:
            issues.append(f"Conflicting modifier families: {sorted(blocked & families)}")
        blocked.update(families)
        counts[match["affix"]] += 1

    free = None
    if not issues:
        free = slots(item.rarity, changes, counts)
        if min(free.values()) < 0:
            issues.append("More modifiers than available slots")
            free = None
    operations = []
    remaining = []
    if item.flags:
        issues.append("Standard operation preview disabled for flagged items")
    if not issues:
        remaining = [r for r in pool if blocked.isdisjoint(r["families"])]
        operations = _operations(item, changes, counts, remaining)
    return {
        "snapshot_id": snapshot, "verification": "unverified",
        "name": item.name, "rarity": item.rarity, "item_level": item.item_level,
        "base": base["name"], "base_id": base["base_id"], "class_id": base["class_id"],
        "weapon": weapon_report(item, base),
        "bow_properties": bow_properties(item, base) if base["class_id"] == "Bows" else None,
        "flags": item.flags,
        "additional_effects": [asdict(m) for m in item.modifiers
                               if m.kind in ("implicit", "rune", "enchant")],
        "explicit": explicit, "header_counts": {side: headers[side] for side in _SIDES},
        "matched_counts": {side: counts[side] for side in _SIDES},
        "open_slots": free, "blocked_families": sorted(blocked),
        "slot_adjustments": {side: changes[side] for side in _SIDES},
        "operation_preview": operations, "issues": issues,
    }, remaining
