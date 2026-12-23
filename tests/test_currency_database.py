import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from poe2craft.currency import catalog, coverage, filter_catalog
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

    def test_support_and_configuration_are_independent(self):
        with open_catalog(":memory:") as db:
            db.execute("UPDATE currency_catalog SET configuration='{}' WHERE name='Iron Rune'")
            rows = list(catalog(db))
            self.assertEqual([len(list(filter_catalog(rows, support=group)))
                              for group in ("planner", "additional", "manual")], [68, 119, 180])
            matches = list(filter_catalog(rows, " RUNE iron ", "additional", "draft"))
            self.assertEqual([r["name"] for r in matches], ["Iron Rune"])
            self.assertEqual(coverage(rows=filter_catalog(rows, "iron rune", status="pending"))["total"], 3)
            self.assertEqual(list(filter_catalog(rows, "%")), [])

    @unittest.skipUnless(os.environ.get("POE_TEST_TK"), "Requires a graphical display")
    def test_live_search(self):
        from types import SimpleNamespace
        from poe2craft.desktop import Workbench, tk, ttk
        root = tk.Tk()
        self.addCleanup(root.destroy)
        with open_catalog(":memory:") as db:
            popup = Workbench.currency_index(SimpleNamespace(root=root, db=db, session=None))
            table = next(w for w in popup.winfo_children() if isinstance(w, ttk.Treeview))
            bar = next(w for w in popup.winfo_children() if isinstance(w, ttk.Frame))
            entry = next(w for w in bar.winfo_children() if type(w) is ttk.Entry)
            group, status = [w for w in bar.winfo_children() if isinstance(w, ttk.Combobox)]
            entry.insert(0, "Iron Rune")
            self.assertEqual(len(table.get_children()), 4)
            group.set("planner")
            self.assertFalse(table.get_children())
            group.set("additional")
            status.set("draft")
            self.assertFalse(table.get_children())
            status.set("pending")
            self.assertIn("Iron Rune", table.get_children())
