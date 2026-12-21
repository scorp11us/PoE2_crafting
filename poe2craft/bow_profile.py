"""Optional, versioned bow-only changes. See docs/alternative-sources.md."""

from .bows import REFERENCE_HASH

MODS_HASH = "203cc8bfe152a0fa1bf671dd38922c15a0028df7d946a6c47c7c2caad2dc3561"
PROFILE = "bow-1.0-v2:RePoE-6e752dd+CoE-1.0.0.1"
CRIT = "CriticalStrikeChanceIncrease"


def profile_source(source, bases_hash, mods_hash):
    if (bases_hash, mods_hash) != (REFERENCE_HASH, MODS_HASH):
        raise ValueError("Bow 1.0 comparison requires the audited PoE-Craft b8aecd3 export")
    return source + "#" + PROFILE


def modifiers():
    # Tier, name, minimum modifier level, displayed range, community weight.
    records = [
        ("AdditionalChargeChance", "{0}% chance when you gain a Frenzy Charge to gain an additional Frenzy Charge",
         [], [(1, "of Frenzy", 50, [30, 50], 500)]),
        ("MovementVelocityPenalty", "{0}% reduced Movement Speed Penalty from using Skills while moving",
         ["speed"], [(1, "of Unencumbrance", 55, [10, 20], 500)]),
        ("AilmentEffect", "{0}% increased Magnitude of Damaging Ailments you inflict",
         ["ailment"], [(1, "of Degeneration", 70, [31, 45], 500),
                       (2, "of Slow Demise", 55, [20, 30], 500)]),
        (CRIT, "{0}% increased Critical Hit Chance", ["attack", "critical"],
         [(1, "of Unmaking", 73, [57, 66], 125), (2, "of Ruin", 59, [47, 56], 250),
          (3, "of Calamity", 44, [37, 46], 500), (4, "of Disaster", 30, [27, 36], 1000),
          (5, "of Havoc", 20, [17, 26], 1000), (6, "of Menace", 1, [10, 16], 1000)]),
    ]
    for group, template, tags, tiers in records:
        yield dict(id="bow10_" + group, group=group, name=template.replace("{0}", "X"),
                   affix="suffix", families=[group], itemClasses=["Bows"], tags=tags,
                   text=template, tiers=[dict(t=t, name=name, ilvl=level, v=[values], weight=weight)
                                         for t, name, level, values, weight in tiers])


def adjust_bows(records):
    """Split shared records before normalizing fixed stats and cross-template ranks."""
    groups = {"LightningDamage": [], "LightRadiusAndAccuracy": []}
    for mod in records:
        group = mod["group"]
        if "Bows" not in mod["itemClasses"] or (group != CRIT and group not in groups):
            yield mod
            continue
        mod["itemClasses"].remove("Bows")
        for t in mod["tiers"]:
            weight = t.get("weightByClass", {}).pop("Bows", t["weight"])
            if group == CRIT:
                continue
            values = t["v"]
            if group == "LightRadiusAndAccuracy":
                fixed = int(mod["text"].splitlines()[1].split("%")[0])
                values = [[fixed, fixed], *values]
            elif len(values) == 1:
                values = [[1, 1], *values]
            groups[group].append(dict(name=t["name"], ilvl=t["ilvl"], v=values, weight=weight))
        if mod["itemClasses"]:
            yield mod
    for group, tiers in groups.items():
        template = ("Adds {0} to {1} Lightning Damage" if group == "LightningDamage"
                    else "+{1} to Accuracy Rating\n{0}% increased Light Radius")
        tiers.sort(key=lambda t: -t["ilvl"])
        for rank, tier in enumerate(tiers, 1):
            tier["t"] = rank
        yield dict(id="bow10_" + group, group=group, name=template.replace("{0}", "X").replace("{1}", "X"),
                   affix="prefix" if group == "LightningDamage" else "suffix", families=[group],
                   itemClasses=["Bows"], tags=["lightning", "damage", "elemental", "attack"]
                   if group == "LightningDamage" else ["attack"], text=template, tiers=tiers)
    yield from modifiers()
