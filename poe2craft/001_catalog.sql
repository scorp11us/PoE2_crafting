-- One snapshot is a complete import. Compound keys isolate different game versions.
CREATE TABLE snapshots (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    game_version TEXT CHECK (length(trim(game_version)) > 0),
    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    bases_sha256 TEXT NOT NULL,
    mods_sha256 TEXT NOT NULL,
    importer_version INTEGER NOT NULL,
    UNIQUE (source, bases_sha256, mods_sha256, importer_version)
) STRICT;

CREATE TABLE item_classes (
    snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    class_id TEXT NOT NULL,
    name TEXT,
    tags TEXT NOT NULL CHECK (json_type(tags) = 'array'),
    PRIMARY KEY (snapshot_id, class_id)
) STRICT;

CREATE TABLE bases (
    snapshot_id INTEGER NOT NULL,
    base_id TEXT NOT NULL,
    class_id TEXT NOT NULL,
    name TEXT NOT NULL,
    requirements TEXT NOT NULL CHECK (json_type(requirements) = 'object'),
    properties TEXT NOT NULL CHECK (json_type(properties) = 'object'),
    implicits TEXT NOT NULL CHECK (json_type(implicits) = 'array'),
    PRIMARY KEY (snapshot_id, base_id),
    FOREIGN KEY (snapshot_id, class_id) REFERENCES item_classes ON DELETE CASCADE
) STRICT;
CREATE INDEX bases_by_name ON bases(snapshot_id, name COLLATE NOCASE);

CREATE TABLE modifiers (
    snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    mod_id TEXT NOT NULL,
    name TEXT NOT NULL,
    template TEXT NOT NULL,
    affix TEXT NOT NULL CHECK (affix IN ('prefix','suffix')),
    group_id TEXT NOT NULL,
    required_defence TEXT CHECK (required_defence IN ('ar','ev','es')),
    tags TEXT NOT NULL CHECK (json_type(tags) = 'array'),
    PRIMARY KEY (snapshot_id, mod_id)
) STRICT;

CREATE TABLE modifier_families (
    snapshot_id INTEGER NOT NULL,
    mod_id TEXT NOT NULL,
    family TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, mod_id, family),
    FOREIGN KEY (snapshot_id, mod_id) REFERENCES modifiers ON DELETE CASCADE
) STRICT;

CREATE TABLE modifier_classes (
    snapshot_id INTEGER NOT NULL,
    mod_id TEXT NOT NULL,
    class_id TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, mod_id, class_id),
    FOREIGN KEY (snapshot_id, mod_id) REFERENCES modifiers ON DELETE CASCADE,
    FOREIGN KEY (snapshot_id, class_id) REFERENCES item_classes ON DELETE CASCADE
) STRICT;
CREATE INDEX mods_by_class ON modifier_classes(snapshot_id, class_id, mod_id);

CREATE TABLE tiers (
    snapshot_id INTEGER NOT NULL,
    mod_id TEXT NOT NULL,
    tier INTEGER NOT NULL CHECK (tier > 0),
    min_item_level INTEGER NOT NULL CHECK (min_item_level > 0),
    name TEXT,
    ranges TEXT NOT NULL CHECK (json_type(ranges) = 'array'),
    weight INTEGER CHECK (weight >= 0),
    PRIMARY KEY (snapshot_id, mod_id, tier),
    FOREIGN KEY (snapshot_id, mod_id) REFERENCES modifiers ON DELETE CASCADE
) STRICT;

CREATE TABLE weight_overrides (
    snapshot_id INTEGER NOT NULL,
    mod_id TEXT NOT NULL,
    tier INTEGER NOT NULL,
    class_id TEXT NOT NULL,
    weight INTEGER CHECK (weight >= 0),
    PRIMARY KEY (snapshot_id, mod_id, tier, class_id),
    FOREIGN KEY (snapshot_id, mod_id, tier) REFERENCES tiers ON DELETE CASCADE,
    FOREIGN KEY (snapshot_id, mod_id, class_id) REFERENCES modifier_classes ON DELETE CASCADE
) STRICT;
