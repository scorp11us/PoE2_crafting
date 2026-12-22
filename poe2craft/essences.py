"""Opt-in Magic to Rare bow upgrades. See docs/restart.md."""

from dataclasses import dataclass
import json

from .bow_profile import PROFILE


@dataclass(frozen=True)
class Essence:
    name: str
    group: str
    side: str
    mod_key: str
    mod_level: int
    gate: int
    ranges: list


def _bow_essences():
    # Path of Building 4ca8cb2 Bow IDs and tierLevel, RePoE 6e752dd ordinary stats.
    # PoE-Craft extras.json combines ranges from multiple weapon classes.
    families = {
        "Abrasion": ("PhysicalDamage", "prefix", [
            ("LocalAddedPhysicalDamage2", 8, 12, [[4, 6], [7, 11]]),
            ("LocalAddedPhysicalDamage5", 46, 40, [[10, 15], [18, 26]]),
            ("LocalAddedPhysicalDamage7", 60, 60, [[16, 24], [28, 42]])]),
        "Battle": ("IncreasedAccuracy", "prefix", [
            ("LocalIncreasedAccuracy3", 18, 20, [[61, 84]]),
            ("LocalIncreasedAccuracy5", 36, 40, [[124, 167]]),
            ("IncreasedAccuracy7", 58, 60, [[237, 346]])]),
        "Electricity": ("LightningDamage", "prefix", [
            ("LocalAddedLightningDamage2", 8, 12, [[1, 1], [13, 19]]),
            ("LocalAddedLightningDamage5", 46, 40, [[1, 3], [55, 60]]),
            ("LocalAddedLightningDamage7", 60, 60, [[1, 6], [85, 107]])]),
        "Flames": ("FireDamage", "prefix", [
            ("LocalAddedFireDamage2", 8, 12, [[4, 6], [7, 10]]),
            ("LocalAddedFireDamage5", 46, 40, [[20, 24], [32, 37]]),
            ("LocalAddedFireDamage7", 60, 60, [[35, 44], [56, 71]])]),
        "Haste": ("IncreasedAttackSpeed", "suffix", [
            ("LocalIncreasedAttackSpeed2", 11, 22, [[8, 10]]),
            ("LocalIncreasedAttackSpeed3", 22, 40, [[11, 13]]),
            ("LocalIncreasedAttackSpeed4", 30, 60, [[14, 16]])]),
        "Ice": ("ColdDamage", "prefix", [
            ("LocalAddedColdDamage2", 8, 12, [[3, 5], [6, 9]]),
            ("LocalAddedColdDamage5", 46, 40, [[17, 20], [26, 32]]),
            ("LocalAddedColdDamage7", 60, 60, [[31, 38], [47, 59]])]),
        "Seeking": ("CriticalStrikeChanceIncrease", "suffix", [
            ("LocalIncreasedCriticalStrikeChance2", 20, 23, [[17, 26]]),
            ("LocalIncreasedCriticalStrikeChance3", 30, 40, [[27, 36]]),
            ("LocalIncreasedCriticalStrikeChance4", 44, 60, [[37, 46]])]),
    }
    for family, (group, side, tiers) in families.items():
        for grade, tier in zip(("Lesser ", "", "Greater "), tiers, strict=True):
            code = (grade + family).lower().replace(" ", "_")
            yield code, Essence(grade + "Essence of " + family, group, side, *tier)


ESSENCES = dict(_bow_essences())
REFERENCE = {"lesser_battle", "battle", "greater_battle", "lesser_electricity"}


def essence_row(db, snapshot, level, rows, action):
    """Match exactly one eligible ordinary tier. Keep the original export isolated."""
    spec = ESSENCES[action]
    if level < max(spec.gate, spec.mod_level):
        return None
    effect = db.execute("""
        SELECT e.*, s.source FROM bow_effects e JOIN snapshots s ON s.id=e.snapshot_id
        WHERE snapshot_id=? AND name=? AND group_id=? AND mod_level=? AND affix=?
    """, (snapshot, spec.name, spec.group, spec.mod_level, spec.side)).fetchone()
    if not effect:
        return None
    profile = PROFILE in effect["source"]
    if not profile and action not in REFERENCE:
        return None
    ranges = spec.ranges
    if not profile:
        if action == "lesser_electricity":
            ranges = ranges[1:]  # Fixed 1 is part of the template in the original export.
        if json.loads(effect["ranges"]) != ranges:
            return None
    matches = [r for r in rows if r["affix"] == spec.side and r["group_id"] == spec.group
               and r["min_item_level"] == spec.mod_level and r["ranges"] == ranges
               and (profile or r["template"] == effect["template"])]
    return matches[0] if len(matches) == 1 else None


def upgrades(actions, enabled):
    yield actions
    for i, action in enumerate(actions):
        if action in ("regal", "greater_regal", "perfect_regal"):
            for essence in enabled:
                yield [*actions[:i], essence, *actions[i+1:]]
