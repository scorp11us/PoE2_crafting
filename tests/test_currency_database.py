import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from poe2craft.currency import catalog, coverage
from poe2craft.database import MIGRATIONS, open_catalog


class CurrencyDatabase(unittest.TestCase):
    def test_existing_database_and_configuration(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.db"
            with patch("poe2craft.database.MIGRATIONS", MIGRATIONS[:7]), open_catalog(path) as db:
                db.execute("CREATE TABLE marker AS SELECT 42 AS value")
            with open_catalog(path) as db:
                self.assertEqual(db.execute("SELECT value FROM marker").fetchone()[0], 42)
                rows = list(catalog(db))
                self.assertEqual(len(rows), 367)
                self.assertEqual(coverage(db), coverage())
                self.assertEqual(sum(r["planner"] for r in rows), 68)
                for expected, row in zip(catalog(), rows, strict=True):
                    self.assertEqual({k: row[k] for k in expected}, expected)
                    self.assertEqual(row["configuration_status"], "pending")
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("UPDATE currency_catalog SET configuration='[]'")
                db.execute("UPDATE currency_catalog SET configuration='{}' WHERE name='Iron Rune'")
                db.commit()
            with open_catalog(path) as db:
                self.assertEqual(db.execute("SELECT name FROM currency_catalog WHERE configuration_status='draft'").fetchall()[0][0], "Iron Rune")
                self.assertEqual(len(list(catalog(db))), 367)

    def test_seeding_failure_rolls_back_migration(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "failed.db"
            row = next(catalog())
            with patch("poe2craft.currency.catalog", return_value=[row, row]), self.assertRaises(sqlite3.IntegrityError):
                with open_catalog(path):
                    self.fail("Duplicate name accepted")
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 7)
            with open_catalog(path) as db:
                self.assertEqual(len(list(catalog(db))), 367)
