"""Offline tests with synthetic input. No reference checkout is needed."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from poe2craft.catalog import find_base, normal_pool, snapshot_info
from poe2craft.database import open_catalog
from poe2craft.reference import import_reference


def item_class(base_id, name, properties):
    return {"classTags": [], "itemClass": None, "bases": [
        {"metadata": base_id, "name": name, "properties": properties,
         "requires": {"level": 7}, "implicits": [{"text": "Test implicit"}]}
    ]}


def modifier():
    return {
        "id": "test", "group": "primary", "families": ["primary", "secondary"],
        "name": "Example", "text": "{0} and {1}", "affix": "prefix", "tags": ["test"],
        "itemClasses": ["A", "B"],
        "tiers": [
            {"t": 1, "name": "High", "ilvl": 82, "weight": 20,
             "weightByClass": {"B": 6}, "v": [[1.5, 2.5], [-8, -3]]},
            {"t": 2, "ilvl": 1, "weight": None, "v": [[1, 1], [-10, -9]]}
        ]
    }


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.file = self.folder / "db.sqlite3"
        self.db = self.enterContext(open_catalog(self.file))
        self.classes = {
            "A": item_class("base-a", "Test A", {"Armour": 10}),
            "B": item_class("base-b", "Test B", {"Evasion Rating": 20}),
            "C": item_class("base-c", "Test C", {}),
        }
        self.mod = modifier()

    def load(self):
        for name, data in [("bases", self.classes), ("mods", {"normal": [self.mod]})]:
            (self.folder / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
        return import_reference(self.db, self.folder)

    def test_persistent_migration_and_repeat_import(self):
        snapshot = self.load()
        with open_catalog(self.file) as reopened:
            self.assertEqual(reopened.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(reopened.execute("PRAGMA user_version").fetchone()[0], 4)
            self.assertEqual(import_reference(reopened, self.folder), snapshot)
            info = snapshot_info(reopened)
            self.assertEqual(info["bases"], 3)
            self.assertEqual(info["unknown_default_weights"], 1)
            self.assertIsNone(info["game_version"])
            self.assertEqual(reopened.execute("SELECT count(*) FROM snapshots").fetchone()[0], 1)
            self.assertEqual(reopened.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_separate_snapshots_and_old_pool(self):
        old = self.load()
        self.mod["tiers"][0]["weight"] = 200
        new = self.load()
        self.assertNotEqual(old, new)
        self.assertEqual(snapshot_info(self.db)["id"], new)
        self.assertEqual(normal_pool(self.db, old, "Test A", 82)[0]["weight"], 20)
        self.assertEqual(normal_pool(self.db, new, "Test A", 82)[0]["weight"], 200)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO modifier_classes VALUES (?, 'test', 'A')", (new + 1,))

    def test_class_level_and_unknown_weight(self):
        s = self.load()
        self.assertEqual(normal_pool(self.db, s, "base-c", 82), [])
        low = normal_pool(self.db, s, "test a", 1)
        self.assertEqual([x["tier"] for x in low], [2])
        self.assertIsNone(low[0]["weight"])
        self.assertEqual(len(normal_pool(self.db, s, "Test A", 81)), 1)
        top = normal_pool(self.db, s, "Test B", 82)[0]
        self.assertEqual((top["tier"], top["weight"], top["weight_source"]), (1, 6, "class"))
        self.assertEqual(top["ranges"], [[1.5, 2.5], [-8, -3]])
        self.assertEqual(top["name"], "Example")
        self.assertEqual(top["tier_name"], "High")

    def test_zero_and_unknown_override_do_not_fall_back(self):
        self.mod["tiers"][0]["weightByClass"] = {"A": 0, "B": None}
        s = self.load()
        self.assertEqual([x["tier"] for x in normal_pool(self.db, s, "Test A", 82)], [2])
        self.assertIsNone(normal_pool(self.db, s, "Test B", 82)[0]["weight"])

    def test_defence_and_family_exclusions(self):
        self.mod["reqDefence"] = "ev"
        s = self.load()
        self.assertEqual(normal_pool(self.db, s, "Test A", 82), [])
        self.assertEqual(len(normal_pool(self.db, s, "Test B", 82)), 2)
        for family in ("primary", "secondary"):
            self.assertEqual(normal_pool(self.db, s, "Test B", 82, blocked_families=(family,)), [])

    def test_ambiguous_names_require_id(self):
        self.classes["B"]["bases"][0]["name"] = "Test A"
        s = self.load()
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            find_base(self.db, s, "Test A")
        base = find_base(self.db, s, "base-b")
        self.assertEqual(base["class_id"], "B")
        self.assertEqual(base["requirements"], {"level": 7})
        self.assertEqual(base["implicits"], [{"text": "Test implicit"}])

    def test_invalid_queries(self):
        s = self.load()
        with self.assertRaisesRegex(ValueError, "Unknown base"):
            normal_pool(self.db, s, "Missing", 50)
        for level in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                normal_pool(self.db, s, "Test A", level)
        with self.assertRaises(ValueError):
            snapshot_info(self.db, s + 1)

    def test_invalid_data_rolls_back_whole_import(self):
        s = self.load()
        original = snapshot_info(self.db)
        for field, invalid in [
            ("t", 0), ("t", 2), ("ilvl", 0), ("weight", -1), ("weight", 1.1),
            ("weight", True), ("v", [[3, 1]]), ("v", [[2]]), ("v", [["x", 1]]),
            ("weightByClass", {"C": 1}), ("weightByClass", {"B": -1}),
        ]:
            with self.subTest(field=field, value=invalid):
                self.mod = modifier()
                self.mod["tiers"][0][field] = invalid
                with self.assertRaisesRegex(ValueError, "mods.json"):
                    self.load()
                self.assertEqual(snapshot_info(self.db), original)
                self.assertEqual(len(normal_pool(self.db, s, "Test A", 82)), 2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM bases").fetchone()[0], 3)

    def test_invalid_modifier_or_missing_class(self):
        for key, value in [("affix", "other"), ("itemClasses", ["D"]), ("tiers", [])]:
            self.mod = modifier()
            self.mod[key] = value
            with self.assertRaises(ValueError):
                self.load()
        with self.assertRaises(ValueError):
            snapshot_info(self.db)

    def test_bad_json_does_not_create_snapshot(self):
        s = self.load()
        (self.folder / "mods.json").write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "mods.json"):
            import_reference(self.db, self.folder)
        self.assertEqual(snapshot_info(self.db)["id"], s)

    def test_reject_unrelated_and_newer_databases(self):
        unrelated = self.folder / "another.sqlite3"
        db = sqlite3.connect(unrelated)
        db.execute("CREATE TABLE unrelated(id INTEGER)")
        db.close()
        with self.assertRaisesRegex(ValueError, "unrelated"), open_catalog(unrelated):
            self.fail()
        self.db.execute("PRAGMA user_version = 999")
        with self.assertRaisesRegex(ValueError, "Unsupported"), open_catalog(self.file):
            self.fail()
