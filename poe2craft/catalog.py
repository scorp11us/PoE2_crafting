"""Query the imported normal pool before applying crafting-specific rules."""

import json
import sqlite3


def snapshot_info(db: sqlite3.Connection, snapshot: int | None = None) -> dict:
    row = db.execute("""
        SELECT s.*,
            (SELECT count(*) FROM item_classes WHERE snapshot_id=s.id) AS classes,
            (SELECT count(*) FROM bases WHERE snapshot_id=s.id) AS bases,
            (SELECT count(*) FROM modifiers WHERE snapshot_id=s.id) AS modifiers,
            (SELECT count(*) FROM tiers WHERE snapshot_id=s.id) AS tiers,
            (SELECT count(*) FROM tiers WHERE snapshot_id=s.id AND weight IS NULL)
                AS unknown_default_weights,
            (SELECT count(*) FROM weight_overrides WHERE snapshot_id=s.id) AS overrides
        FROM snapshots s WHERE ? IS NULL OR s.id=? ORDER BY s.id DESC LIMIT 1
    """, (snapshot, snapshot)).fetchone()
    if row is None:
        raise ValueError("No matching snapshot. Import reference data first.")
    return dict(row)


def find_base(db: sqlite3.Connection, snapshot: int, name_or_id: str) -> dict:
    matches = db.execute("""
        SELECT * FROM bases WHERE snapshot_id=? AND (base_id=? OR name=? COLLATE NOCASE)
        ORDER BY base_id
    """, (snapshot, name_or_id, name_or_id)).fetchall()
    if not matches:
        raise ValueError(f"Unknown base: {name_or_id}")
    if len(matches) > 1:
        ids = ", ".join(r["base_id"] for r in matches)
        raise ValueError(f"Ambiguous base. Use one of these IDs: {ids}")
    base = dict(matches[0])
    for key in ("properties", "requirements", "implicits"):
        base[key] = json.loads(base[key])
    return base


def normal_pool(db: sqlite3.Connection, snapshot: int, base: str, item_level: int,
                *, blocked_families: tuple[str, ...] = ()) -> list[dict]:
    """Return candidate tiers. Unknown weights stay visible and cannot imply odds."""
    if type(item_level) is not int or not 1 <= item_level <= 2**63 - 1:
        raise ValueError("Item level must be a positive integer")
    if isinstance(blocked_families, str) or any(
        not isinstance(f, str) or not f.strip() for f in blocked_families
    ):
        raise ValueError("Expected a sequence of family IDs")
    item = find_base(db, snapshot, base)
    properties = item["properties"]
    defences = [code for prop, code in (
        ("Armour", "ar"), ("Evasion", "ev"), ("Evasion Rating", "ev"), ("Energy Shield", "es")
    ) if prop in properties]
    rows = db.execute("""
        SELECT m.mod_id, m.name, m.affix, m.template, m.group_id, t.tier,
               t.min_item_level, t.name AS tier_name, t.ranges,
               (SELECT json_group_array(f.family) FROM modifier_families f
                WHERE f.snapshot_id=m.snapshot_id AND f.mod_id=m.mod_id) AS families,
               CASE WHEN w.class_id IS NULL THEN t.weight ELSE w.weight END AS weight,
               CASE WHEN w.class_id IS NULL THEN 'default' ELSE 'class' END AS weight_source
        FROM modifier_classes c
        JOIN modifiers m USING (snapshot_id, mod_id)
        JOIN tiers t USING (snapshot_id, mod_id)
        LEFT JOIN weight_overrides w USING (snapshot_id, mod_id, tier, class_id)
        WHERE c.snapshot_id=? AND c.class_id=? AND t.min_item_level<=?
          AND (m.required_defence IS NULL OR m.required_defence IN (SELECT value FROM json_each(?)))
          AND NOT EXISTS (
              SELECT 1 FROM modifier_families f
              WHERE f.snapshot_id=m.snapshot_id AND f.mod_id=m.mod_id
                AND f.family IN (SELECT value FROM json_each(?))
          )
        ORDER BY m.affix, m.mod_id, t.tier
    """, (snapshot, item["class_id"], item_level, json.dumps(defences),
          json.dumps(blocked_families)))
    return [dict(row, ranges=json.loads(row["ranges"]), families=json.loads(row["families"]))
            for row in rows
            if row["weight"] != 0]
