CREATE TABLE craft_sessions (
    id INTEGER PRIMARY KEY,
    snapshot INTEGER NOT NULL REFERENCES snapshots(id),
    config TEXT NOT NULL CHECK(json_valid(config))
) STRICT;

CREATE TABLE craft_events (
    session INTEGER NOT NULL REFERENCES craft_sessions(id),
    step INTEGER NOT NULL,
    recorded TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    item_text TEXT NOT NULL,
    action TEXT,
    status TEXT NOT NULL CHECK(status IN ('start','confirmed','inferred','unknown')),
    delta TEXT NOT NULL CHECK(json_valid(delta)),
    PRIMARY KEY(session, step)
) STRICT;
