import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from poe2craft.listings import listing_report, listing_summary

DEMO = Path(__file__).resolve().parents[1] / "examples/listings-demo.json"


class ListingTests(unittest.TestCase):
    def setUp(self):
        self.sample = json.loads(DEMO.read_text(encoding="utf-8"))

    def test_listing_weighted_quartiles(self):
        self.sample["listings"][1]["seller"] = " a "
        report = listing_report(self.sample)
        self.assertEqual((report["listing_count"], report["seller_count"]), (4, 3))
        self.assertEqual((report["asking_q1"], report["asking_median"], report["asking_q3"]),
                         (11.5, 13, 18))
        self.assertIsNone(report["sale_price"])
        self.assertIn("Cheapest offers only", listing_summary(report))

    def test_small_samples(self):
        for size in (0, 1):
            report = listing_report(dict(self.sample, selection="manual",
                                         listings=self.sample["listings"][:size]))
            self.assertEqual(report["asking_median"], 10 if size else None)
            self.assertIsNone(report["asking_q1"])
            self.assertIsNone(report["asking_q3"])
            self.assertEqual(report["confidence"], "low" if size else "unavailable")
            self.assertNotIn("Cheapest", listing_summary(report))

    def test_invalid_sample(self):
        for change in ({"league": ""}, {"observed_at": "2026-01-01T10:00"},
                       {"selection": "all"}, {"filters": None}, {"listings": {}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                listing_report(dict(self.sample, **change))

    def test_bad_rows_and_mixed_context(self):
        for change in ({"price": True}, {"price": 0}, {"price": -1}, {"price": float("inf")},
                       {"price": float("nan")}, {"id": "2"}, {"seller": " "},
                       {"currency": "Divine Orb"}, {"league": "Standard"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                rows = self.sample["listings"]
                listing_report(dict(self.sample, listings=[dict(rows[0], **change), *rows[1:]]))

    def test_cli_without_catalog(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "missing.sqlite3"
            output = subprocess.check_output(
                [sys.executable, "-m", "poe2craft", "--db", str(db), "listings", str(DEMO)],
                cwd=DEMO.parents[1])
            self.assertEqual(json.loads(output), listing_report(self.sample))
            self.assertFalse(db.exists())
