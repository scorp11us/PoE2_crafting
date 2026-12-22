CREATE TABLE bow_special (
    snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    pool TEXT NOT NULL CHECK(pool IN ('socketable', 'desecrated')),
    mod_id TEXT NOT NULL,
    name TEXT NOT NULL,
    affix TEXT NOT NULL,
    families TEXT NOT NULL CHECK(json_type(families)='array'),
    tags TEXT NOT NULL CHECK(json_type(tags)='array'),
    template TEXT NOT NULL,
    ranges TEXT NOT NULL CHECK(json_type(ranges)='array'),
    mod_level INTEGER NOT NULL,
    tier INTEGER NOT NULL,
    PRIMARY KEY (snapshot_id, pool, mod_id, tier)
) STRICT;
