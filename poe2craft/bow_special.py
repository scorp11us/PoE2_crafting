"""Optional socket effects and Desecration candidates from the selected snapshot."""

from collections import Counter
import json
import re
from pathlib import Path

AUGMENTS = frozenset(Path(__file__).with_name("augment_names.txt").read_text(encoding="utf-8").splitlines())


# Path of Building 4ca8cb2 ModRunes.lua, weapon effects below Perfect.
RUNE_TIERS = {
    "Adept Rune": "+9 to Dexterity",
    "Body Rune": "Leeches 6% of Physical Damage as Life",
    "Desert Rune": "Adds 7 to 11 Fire Damage",
    "Glacial Rune": "Adds 6 to 10 Cold Damage",
    "Greater Adept Rune": "+12 to Dexterity",
    "Greater Body Rune": "Leeches 7% of Physical Damage as Life",
    "Greater Desert Rune": "Adds 13 to 16 Fire Damage",
    "Greater Glacial Rune": "Adds 9 to 15 Cold Damage",
    "Greater Inspiration Rune": "Gain 30 Mana per enemy killed",
    "Greater Iron Rune": "18% increased Physical Damage",
    "Greater Mind Rune": "Leeches 7% of Physical Damage as Mana",
    "Greater Rebirth Rune": "Gain 35 Life per enemy killed",
    "Greater Resolve Rune": "+12 to Intelligence",
    "Greater Robust Rune": "+12 to Strength",
    "Greater Stone Rune": "Causes 40% increased Stun Buildup",
    "Greater Storm Rune": "Adds 1 to 30 Lightning Damage",
    "Greater Vision Rune": "+120 to Accuracy Rating",
    "Inspiration Rune": "Gain 20 Mana per enemy killed",
    "Iron Rune": "16% increased Physical Damage",
    "Lesser Adept Rune": "+6 to Dexterity",
    "Lesser Body Rune": "Leeches 5% of Physical Damage as Life",
    "Lesser Desert Rune": "Adds 4 to 6 Fire Damage",
    "Lesser Glacial Rune": "Adds 3 to 5 Cold Damage",
    "Lesser Inspiration Rune": "Gain 10 Mana per enemy killed",
    "Lesser Iron Rune": "14% increased Physical Damage",
    "Lesser Mind Rune": "Leeches 5% of Physical Damage as Mana",
    "Lesser Rebirth Rune": "Gain 15 Life per enemy killed",
    "Lesser Resolve Rune": "+6 to Intelligence",
    "Lesser Robust Rune": "+6 to Strength",
    "Lesser Stone Rune": "Causes 20% increased Stun Buildup",
    "Lesser Storm Rune": "Adds 1 to 10 Lightning Damage",
    "Lesser Vision Rune": "+60 to Accuracy Rating",
    "Mind Rune": "Leeches 6% of Physical Damage as Mana",
    "Rebirth Rune": "Gain 25 Life per enemy killed",
    "Resolve Rune": "+9 to Intelligence",
    "Robust Rune": "+9 to Strength",
    "Stone Rune": "Causes 30% increased Stun Buildup",
    "Storm Rune": "Adds 1 to 20 Lightning Damage",
    "Vision Rune": "+90 to Accuracy Rating",
}
AUGMENTS = AUGMENTS.union(RUNE_TIERS)


def special_effects(db, snapshot, pool):
    if pool not in ("socketable", "desecrated"):
        raise ValueError("Choose socketable or desecrated")
    records = db.execute("""
        SELECT mod_id, name, affix, families, tags, template, ranges, mod_level, tier
        FROM bow_special WHERE snapshot_id=? AND pool=? ORDER BY name, template
    """, (snapshot, pool))
    result = []
    for record in records:
        row = dict(record)
        for key in ("families", "tags", "ranges"):
            row[key] = json.loads(row[key])
        text = row["template"]
        for i, (low, high) in enumerate(row["ranges"]):
            value = f"{low:g}" if low == high else f"({low:g}–{high:g})"
            text = text.replace("{" + str(i) + "}", value)
        row["text"] = text
        if pool == "desecrated":
            row["mod_id"] = "desecrated:" + row["mod_id"]
            # The combined export merges tags across classes. Bow owner's
            # name agrees with the RePoE bow-specific modifier in all 17 rows.
            owner = row["name"].lower().removeprefix("of ").removesuffix("'s")
            if owner in ("amanamu", "ulaman", "kurgal"):
                row["tags"] = [t for t in row["tags"] if not t.endswith("_mod")] + [owner + "_mod"]
        result.append(row)
    if not result:
        raise ValueError(f"No {pool} data. Reimport a mods.json containing this pool.")
    if pool == "socketable":
        known = {row["name"] for row in result}
        for name, effect in RUNE_TIERS.items():
            if name in known:
                continue
            values = []
            def placeholder(match):
                value = int(match.group())
                values.append([value, value])
                return "{" + str(len(values) - 1) + "}"
            template = re.sub(r"\d+", placeholder, effect)
            result.append(dict(name=name, text=effect, template=template, ranges=values,
                               affix="implicit", families=[], tags=[], mod_id="pob:" + name,
                               mod_level=None, tier=None))
        result.sort(key=lambda row: row["name"])
    return result


def socket_change(db, snapshot, old, new):
    """Match one extra explicit rune line or advanced multi-line rune block."""
    def lines(item, rune):
        return Counter((m["kind"], m["text"].casefold()) for m in item["additional_effects"]
                       if (m["kind"] == "rune") == rune)

    before, after = lines(old, True), lines(new, True)
    added = after - before
    if before - after or sum(added.values()) != 1 or lines(old, False) != lines(new, False):
        raise ValueError("Expected one new rune effect without other changes")
    _, text = next(iter(added))
    matches = [r["name"] for r in special_effects(db, snapshot, "socketable")
               if r["name"] in AUGMENTS and r["ranges"] and r["text"].casefold() == text
               and all(lo == hi for lo, hi in r["ranges"])]
    if len(matches) != 1:
        raise ValueError("No unique fixed socket effect. Check advanced copy or record a manual expense.")
    return matches[0]


# PoE-Craft currencies2.json uses modifier-level bounds, not item level caps.
JAWBONES = {"gnawed_jawbone": (0, 64), "preserved_jawbone": (0, None), "ancient_jawbone": (40, None)}
REVEAL_OMENS = {
    "abyssal_echoes": (None, None),
    "sinistral_necromancy": ("prefix", None), "dextral_necromancy": ("suffix", None),
    "the_sovereign": (None, "ulaman_mod"), "the_liege": (None, "amanamu_mod"),
    "the_blackblooded": (None, "kurgal_mod"),
}
REVEALS = {bone: (bone, None) for bone in JAWBONES}
REVEALS.update({bone + "+" + omen: (bone, omen) for bone in JAWBONES for omen in REVEAL_OMENS})


def reveal_preview(db, snapshot, item, pool, code, side):
    bone, omen = REVEALS[code]
    if item["rarity"] != "rare":
        raise ValueError("A Jawbone requires a Rare bow")
    if any(e["input"]["desecrated"] for e in item["explicit"]):
        raise ValueError("This bow already has a desecrated modifier")
    if omen and side:
        raise ValueError("Choose one reveal omen or a side")
    if omen:
        side, tag = REVEAL_OMENS[omen]
    else:
        tag = None
    if side not in (None, "prefix", "suffix"):
        raise ValueError("Choose prefix or suffix")
    low, high = JAWBONES[bone]
    ceiling = min(item["item_level"], high or item["item_level"])
    free = item["open_slots"]
    blocked = set(item["blocked_families"])

    def eligible(row, level):
        return (low <= level <= ceiling and free[row["affix"]] > 0
                and (not side or side == row["affix"]) and blocked.isdisjoint(row["families"]))

    if not any(n > 0 and (not side or side == key) for key, n in free.items()):
        raise ValueError("No free slot on the requested side")
    special = [r for r in special_effects(db, snapshot, "desecrated")
               if eligible(r, r["mod_level"]) and (not tag or tag in r["tags"])]
    ordinary = [dict(mod_id=r["mod_id"], name=r["name"], tier=r["tier"], affix=r["affix"])
                for r in pool if eligible(r, r["min_item_level"])]
    model = "Candidate tiers only. The distribution of revealed choices is unknown."
    if omen == "abyssal_echoes":
        model += " One reroll of the options. Confirm only if the reroll was used."
    return dict(currency=bone.replace("_", " ").title(), omen=omen, side=side,
                verification="unverified", minimum_mod_level=low, maximum_mod_level=ceiling,
                model=model,
                guaranteed_tag=tag, special_candidates=special, ordinary_candidates=ordinary)

def revealed_rows(db, snapshot, level):
    """Match only explicitly marked effects. They have no ordinary spawn weight."""
    return [dict(r, min_item_level=r["mod_level"], group_id=r["families"][0],
                 tier_name=r["name"], name=r["template"], weight=0)
            for r in special_effects(db, snapshot, "desecrated") if r["mod_level"] <= level]


def active_reveals(item):
    return [e["reveal"] for e in item["explicit"] if "reveal" in e]
