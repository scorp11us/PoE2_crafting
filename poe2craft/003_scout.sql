-- Scout publishes quoted prices rather than GGG's pairs of traded volumes.
CREATE TABLE scout_snapshots (
    league TEXT NOT NULL CHECK (length(trim(league)) > 0),
    fetched_at INTEGER NOT NULL CHECK (fetched_at > 0),
    quotes TEXT NOT NULL CHECK (json_type(quotes) = 'object'),
    PRIMARY KEY (league, fetched_at)
) STRICT;
