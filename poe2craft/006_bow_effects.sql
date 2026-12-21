CREATE TABLE bow_effects (
    snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    affix TEXT NOT NULL CHECK(affix IN ('prefix','suffix')),
    group_id TEXT NOT NULL,
    template TEXT NOT NULL,
    ranges TEXT NOT NULL CHECK(json_type(ranges)='array'),
    mod_level INTEGER NOT NULL,
    PRIMARY KEY (snapshot_id, name, affix, group_id)
) STRICT;
