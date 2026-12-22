"""Opt-in Magic to Rare bow upgrades matching ordinary tiers. See docs/restart.md."""

import json

# Display name, group, mod level, audited ranges, conservative level gate.
ESSENCES = {
    "lesser_battle": ("Lesser Essence of Battle", "IncreasedAccuracy", 18, [[61, 84]], 20),
    "battle": ("Essence of Battle", "IncreasedAccuracy", 36, [[124, 167]], 40),
    "greater_battle": ("Greater Essence of Battle", "IncreasedAccuracy", 58, [[237, 346]], 60),
    "lesser_electricity": ("Lesser Essence of Electricity", "LightningDamage", 8, [[13, 19]], 12),
}


def essence_row(db, snapshot, level, rows, action):
    """Only allow an exact template/range match, including normalized fixed lightning damage."""
    name, group, mod_level, ranges, gate = ESSENCES[action]
    if level < gate:
        return None
    effect = db.execute("""
        SELECT * FROM bow_effects WHERE snapshot_id=? AND name=? AND group_id=?
        AND mod_level=? AND affix='prefix'
    """, (snapshot, name, group, mod_level)).fetchone()
    if not effect or json.loads(effect["ranges"]) != ranges:
        return None
    template = effect["template"]
    matches = []
    for r in rows:
        if r["affix"] != "prefix" or r["group_id"] != group or r["min_item_level"] != mod_level:
            continue
        if r["ranges"] == ranges and r["template"] == template:
            matches.append(r)
        elif (action == "lesser_electricity" and template == "Adds 1 to {0} Lightning Damage"
              and r["template"] == "Adds {0} to {1} Lightning Damage"
              and r["ranges"] == [[1, 1], *ranges]):
            matches.append(r)
    return matches[0] if len(matches) == 1 else None


def upgrades(actions, enabled):
    yield actions
    for i, action in enumerate(actions):
        if action in ("regal", "greater_regal", "perfect_regal"):
            for essence in enabled:
                yield [*actions[:i], essence, *actions[i+1:]]
