"""Bow-only Rare replacements. Keep guaranteed effects outside random pools."""

from typing import NamedTuple

from .bow_profile import PROFILE


class Effect(NamedTuple):
    name: str
    side: str
    families: tuple[str, ...]
    mod_key: str
    level: int
    template: str
    bounds: list
    tags: tuple[str, ...] = ()


# Path of Building 4ca8cb2 Bow IDs and RePoE 6e752dd stats. The combined
# weapon export includes higher rolls from other weapon types.
PERFECT = {
    "perfect_" + name.lower(): Effect(
        "Perfect Essence of " + name, "prefix", ("MartialWeaponGainedDamage",),
        f"EssenceDamageasExtra{kind}1", 72, f"Gain {{0}}% of Damage as Extra {kind} Damage",
        [[15, 20]], ("damage", "physical") if kind == "Physical" else ("damage", "elemental", kind.lower()))
    for name, kind in (("Abrasion", "Physical"), ("Electricity", "Lightning"),
                       ("Flames", "Fire"), ("Ice", "Cold"))
}
PERFECT.update(
    perfect_battle=Effect("Perfect Essence of Battle", "suffix", ("IncreaseSocketedGemLevel",),
                          "EssenceAttackSkillLevel1H1", 72, "+{0} to Level of all Attack Skills", [[2, 2]], ("attack",)),
    perfect_haste=Effect("Perfect Essence of Haste", "suffix", ("Onslaught",), "EssenceOnslaughtonKill1",
                         72, "{0}% chance to gain Onslaught on Killing Hits with this Weapon", [[20, 25]], ("speed",)),
)

ALLOYS = {
    "celestial_alloy": Effect("Celestial Alloy", "prefix", ("IncreasedAccuracy",), "AlloyAccuracyAttackSpeedHybrid1",
                              65, "+{0} to Accuracy Rating\n{1}% increased Attack Speed", [[327, 427], [5, 8]], ("attack", "speed")),
    "prismatic_alloy": Effect("Prismatic Alloy", "suffix", ("AilmentEffect",), "AlloyAilmentMagnitude1",
                              45, "{0}% increased Magnitude of Ailments you inflict", [[20, 30]], ("damage", "ailment")),
    "protective_alloy": Effect("Protective Alloy", "suffix", ("BaseRunicWard",), "AlloyMaximumRunicWardWeapon1",
                               25, "+{0} to maximum Runic Ward", [[51, 74]], ("runic_ward",)),
    "sovereign_alloy": Effect("Sovereign Alloy", "suffix", ("SoulCore",), "AlloyEffectOfSocketedAugments1",
                              65, "{0}% increased effect of Socketed Augment Items", [[20, 30]]),
    "runebinders_alloy": Effect("The Runebinder's Alloy", "suffix", ("CurseEffectiveness",), "AlloyMarkEffect",
                               65, "{0}% increased Effect of your Mark Skills", [[40, 50]]),
    "transcendent_alloy": Effect("Transcendent Alloy", "suffix", ("Strength", "Dexterity", "Intelligence"),
                                 "AlloyAttributeIncreasedLocalPhysicalDamageHybrid1", 65,
                                 "{0}% increased Physical Damage\n+{1} to all Attributes", [[15, 20], [7, 10]]),
}
REPLACEMENTS = PERFECT | ALLOYS


def replacement_rows(db, snapshot, level):
    if level < 25:
        return []
    effects = db.execute("""
        SELECT name, affix, group_id, template, mod_level FROM bow_effects e
        JOIN snapshots s ON s.id=e.snapshot_id
        WHERE snapshot_id=? AND mod_level<=? AND instr(s.source, ?) > 0
    """, (snapshot, level, PROFILE))
    known = {tuple(row) for row in effects}
    return [dict(mod_id=code, name=e.name, affix=e.side, group_id=e.families[0], families=list(e.families),
                 template=e.template, tier=1, tier_name=None, min_item_level=e.level,
                 ranges=e.bounds, weight=0)
            for code, e in REPLACEMENTS.items()
            if (e.name, e.side, e.families[0], e.template, e.level) in known]
