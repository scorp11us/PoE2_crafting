import json
from pathlib import Path
import tempfile
import unittest

from poe2craft.craftlog import CraftLog


class CraftLogTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "history.jsonl"
        self.log = CraftLog(self.path, {})
        self.bow = dict(class_id="Bows", base="Heavy Bow", item_level=65)

    def test_append_across_runs(self):
        self.log.copy(self.bow, "first", [], None)
        self.log.display(dict(title="Choose a goal"))
        other = CraftLog(self.path, {})
        other.copy(self.bow, "second", [], None)
        first, display, second = map(json.loads, self.path.read_text(encoding="utf-8").splitlines())
        self.assertEqual(first["copy_id"], display["copy_id"])
        self.assertNotEqual(first["run"], second["run"])
        self.assertIsNone(second["previous_copy"])

    def test_skip_unrecognized_items(self):
        for item in (None, dict(class_id="Crossbows")):
            self.log.copy(item, "other", [], None)
            self.log.display(dict(title="Other"))
        self.assertFalse(self.path.exists())

    def test_write_failure_does_not_count_copy(self):
        self.path.mkdir()
        with self.assertRaises(OSError):
            self.log.copy(self.bow, "bow", [], None)
        self.assertEqual(self.log.count, 0)
        self.assertIsNone(self.log.current)
