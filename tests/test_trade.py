"""Comparison filter suggestions stay local and separate from market observations."""

import unittest

from poe2craft.database import open_catalog
from poe2craft.trade import trade_filters, trade_summary
from tests.test_items import copied, load_crossbow, mod


class TradeTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(open_catalog(":memory:"))
        self.snapshot = load_crossbow(self.db, [
            mod("Physical", "prefix", "{0}% increased Physical Damage", [[150, 179]]),
            mod("Hybrid", "prefix", "{0}% increased Physical Damage\n+{1} to Accuracy",
                [[75, 79], [175, 200]]),
            mod("Flat", "prefix", "Adds {0} to {1} Fire Damage", [[1, 4], [8, 12]]),
            mod("Penalty", "suffix", "{0}% to Resistance", [[-30, -10]]),
        ], {"name": "Test Crossbow", "metadata": "test-base"})

    def test_combine_physical_and_preserve_secondary_stat(self):
        text = copied("{ Prefix Modifier }\n175% increased Physical Damage\n"
                      "{ Prefix Modifier }\n77% increased Physical Damage\n+185 to Accuracy")
        report = trade_filters(self.db, self.snapshot, text, league="Standard")
        physical, accuracy = report["suggested_stats"]
        self.assertEqual(physical["groups"], ["Physical", "Hybrid"])
        self.assertEqual((physical["value"], physical["minimum"], physical["maximum"]),
                         (252, 226.8, 277.2))
        self.assertEqual(accuracy["value"], 185)
        self.assertEqual(report["open_slots"], {"prefix": 1, "suffix": 3})
        self.assertFalse(report["listing_prices_fetched"])
        self.assertIn("Standard | Test Crossbow", trade_summary(report))

    def test_keep_ranges_and_signed_values(self):
        text = copied("Adds 2 to 10 Fire Damage\n-20% to Resistance (fractured)")
        report = trade_filters(self.db, self.snapshot, text, league="Standard", tolerance=5)
        flat, negative = report["suggested_stats"]
        self.assertEqual(flat["stat"], "Adds 2 to 10 Fire Damage")
        self.assertNotIn("minimum", flat)
        self.assertEqual((negative["minimum"], negative["maximum"]), (-21, -19))
        self.assertIn("Fractured: -20% to Resistance", trade_summary(report))

    def test_unknown_mod_and_flags(self):
        text = copied("Mystery\n--------\nCorrupted")
        report = trade_filters(self.db, self.snapshot, text, league="Standard")
        self.assertEqual(report["unresolved"], ["Mystery"])
        self.assertEqual(report["suggested_stats"], [])
        self.assertIn("Corrupted", trade_summary(report))
        self.assertIn("Mystery", trade_summary(report))

    def test_invalid_inputs(self):
        for kwargs in ({"league": " "}, {"league": "Standard", "tolerance": -1},
                       {"league": "Standard", "tolerance": 101}):
            with self.assertRaises(ValueError):
                trade_filters(self.db, self.snapshot, copied(rarity="Normal"), **kwargs)
        for text in (copied("Unidentified"), copied(rarity="Unique")):
            with self.assertRaises(ValueError):
                trade_filters(self.db, self.snapshot, text, league="Standard")
