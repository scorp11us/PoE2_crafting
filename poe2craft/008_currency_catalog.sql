CREATE TABLE currency_catalog (
    name TEXT PRIMARY KEY NOT NULL,
    action TEXT,
    mode TEXT NOT NULL,
    source TEXT NOT NULL,
    minimum_mod_level INTEGER CHECK(minimum_mod_level >= 0),
    planner INTEGER NOT NULL CHECK(planner IN (0,1)),
    configuration TEXT CHECK(configuration IS NULL OR
        CASE WHEN json_valid(configuration) THEN json_type(configuration) = 'object' ELSE 0 END),
    configuration_status TEXT GENERATED ALWAYS AS
        (CASE WHEN configuration IS NULL THEN 'pending' ELSE 'draft' END) VIRTUAL
) STRICT;
