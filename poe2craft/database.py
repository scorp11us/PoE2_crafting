"""SQLite connections owned by the catalog. No network or third-party packages."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

APPLICATION_ID = 0x504F4532  # POE2
MIGRATIONS = ("001_catalog.sql", "002_exchange.sql", "003_scout.sql", "004_sessions.sql", "005_materials.sql", "006_bow_effects.sql", "007_bow_special.sql", "008_currency_catalog.sql")


def _prepare(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA foreign_keys = ON")
    app_id = db.execute("PRAGMA application_id").fetchone()[0]
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if app_id == 0 and version == 0:
        if db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
            raise ValueError("Refusing to initialize a non-empty, unrelated database")
    elif app_id != APPLICATION_ID:
        raise ValueError("This database does not belong to PoE2 Crafting Analyzer")
    if not 0 <= version <= len(MIGRATIONS):
        raise ValueError(f"Unsupported catalog schema version {version}")
    for index, file in enumerate(MIGRATIONS[version:], start=version + 1):
        sql = Path(__file__).with_name(file).read_text(encoding="utf-8")
        db.executescript(
            f"BEGIN IMMEDIATE;\n{sql}\nPRAGMA application_id = {APPLICATION_ID};"
            f"\nPRAGMA user_version = {index};"
        )
        if file == "008_currency_catalog.sql":
            from .currency import catalog, PLANNING_MODES
            db.executemany("""
                INSERT INTO currency_catalog(name, action, mode, source, minimum_mod_level, planner)
                VALUES (:name, :action, :mode, :source, :minimum_mod_level, :planner)
            """, (dict(row, planner=row["mode"] in PLANNING_MODES) for row in catalog()))
        db.commit()


@contextmanager
def open_catalog(path: str | Path):
    db = sqlite3.connect(path)
    try:
        db.row_factory = sqlite3.Row
        _prepare(db)
        yield db
    finally:
        db.close()
