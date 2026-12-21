CREATE TABLE craft_materials (
    id INTEGER PRIMARY KEY,
    session INTEGER NOT NULL REFERENCES craft_sessions(id),
    recorded TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    name TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_exalt TEXT
) STRICT;
CREATE INDEX materials_session ON craft_materials(session);
