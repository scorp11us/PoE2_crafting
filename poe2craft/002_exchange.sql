CREATE TABLE exchange_hours (
    source TEXT NOT NULL CHECK (source IN ('ggg','file')),
    hour INTEGER NOT NULL CHECK (hour > 0 AND hour % 3600 = 0),
    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source, hour)
) STRICT;

-- One pair of traded volumes per quoted currency against Exalted Orbs.
CREATE TABLE exchange_rates (
    source TEXT NOT NULL,
    hour INTEGER NOT NULL,
    league TEXT NOT NULL CHECK (length(trim(league)) > 0),
    currency TEXT NOT NULL,
    units INTEGER NOT NULL CHECK (units > 0),
    exalts INTEGER NOT NULL CHECK (exalts > 0),
    PRIMARY KEY (source, hour, league, currency),
    FOREIGN KEY (source, hour) REFERENCES exchange_hours ON DELETE CASCADE
) STRICT;
CREATE INDEX exchange_history ON exchange_rates(source, league, hour DESC);
