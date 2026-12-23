import os
from pathlib import Path
import unittest

from poe2craft.advisor import advise
from poe2craft.database import open_catalog
from poe2craft.economy import compare, parse_prices, base_key
from poe2craft.prices_ui import price_set
from poe2craft.reference import import_reference

PRICES = dict(base=0, transmute="0,02", augment="0.05", regal="0.2", chaos=1, annul=2, alchemy="0.15")
BOW = """Item Class: Bows
Rarity: Rare
Greatbow
--------
Item Level: 60
--------
{ Suffix Modifier (Tier: 3) }
+20 to Accuracy Rating
5% increased Light Radius
{ Suffix Modifier (Tier: 1) }
18% increased Attack Speed
{ Suffix Modifier (Tier: 3) }
Leeches 7.85% of Physical Damage as Life"""
GOALS = [{"mod": "IncreaseSocketedGemLevel", "tier": 3}]


class Prices(unittest.TestCase):
    def test_validate(self):
        self.assertEqual(parse_prices(PRICES)["transmute"], "0.02")
        for value in ("", "nan", "-1", "0"):
            with self.assertRaises(ValueError):
                parse_prices(dict(PRICES, chaos=value))

    def test_scope(self):
        item = dict(base_id="a", item_level=60)
        book = dict(rates={}, bases={base_key(item): "0"})
        self.assertEqual(price_set(book, item)["base"], "0")
        self.assertIsNone(price_set(book, dict(item, item_level=61)))
        self.assertIsNone(price_set(book, dict(item, base_id="b")))


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT")
class Economics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = cls.enterClassContext(open_catalog(":memory:"))
        cls.sid = import_reference(cls.db, Path(os.environ["POE_CRAFT_OUT"]), bow_profile="1.0")

    def evaluate(self, text=BOW, **changes):
        report = advise(self.db, self.sid, text, GOALS, adaptive=True, overlay_options=True)
        return compare(self.db, self.sid, text, GOALS, report, dict(PRICES, **changes))

    def test_overlay_grade_odds(self):
        from unittest.mock import patch
        from contextlib import nullcontext
        from poe2craft.quickbow import calculate, recommendation
        from poe2craft.overlay import guidance
        text = "Item Class: Bows\nRarity: Normal\nDualstring Bow\n--------\nItem Level: 81"
        goals = [dict(mod="IncreaseSocketedGemLevel", tier=1)]
        with patch("poe2craft.quickbow.open_catalog", return_value=nullcontext(self.db)):
            report = calculate(None, self.sid, text, goals)
        title, hint = recommendation(report)
        self.assertIn("Perfect", title)
        self.assertIn("T1", hint)
        self.assertIn("Greater", hint)
        self.assertIn("Perfect", guidance(report)[1])
        self.assertIn("Next roll", recommendation(report, True)[1])
        for code, odds in zip(("transmute", "greater_transmute", "perfect_transmute"),
                              report["grade_comparison"]["odds"], strict=True):
            route = next(r for r in report["strategies"] if r["plan"][0] == code)
            self.assertAlmostEqual(odds, route["next_goal_odds"][0])

    def test_unpriced_replacement_is_explicit(self):
        from poe2craft.quickbow import recommendation
        text = Path("examples/bow.txt").read_text()
        report = advise(self.db, self.sid, text, [dict(mod="perfect_flames")],
                        adaptive=True, overlay_options=True, grade="compare")
        title, hint = recommendation(report)
        self.assertIn("Perfect Essence of Flames", title)
        self.assertIn("Zastępuje", hint)
        self.assertIsNone(report["adaptive"]["first_cost"])

    def test_selected_omen_and_comparison(self):
        from poe2craft.currency import preview
        magic = Path("examples/bow-magic.txt").read_text()
        goals = [dict(mod="IncreaseSocketedGemLevel", tier=1)]
        report = advise(self.db, self.sid, magic, goals, adaptive=True, overlay_options=True,
                        grade="compare", omens=["dextral_coronation"])
        self.assertEqual(report["adaptive"]["first"], "perfect_regal+dextral_coronation")
        for prefix, chance in zip(("", "greater_", "perfect_"), report["grade_comparison"]["odds"], strict=True):
            view = preview(self.db, self.sid, magic, prefix + "regal+dextral_coronation")
            expected = sum(r["probability"] for r in view["outcomes"]
                           if r["mod_id"] in report["goals"][0]["ids"] and r["tier"] == 1)
            self.assertAlmostEqual(chance, expected)

    def test_desecrated_overlay(self):
        from tests.test_desecration import REVEALED
        self.assertIn("best", self.evaluate(REVEALED))

    def test_restart_or_repair(self):
        cheap = self.evaluate()
        self.assertEqual(cheap["best"]["kind"], "restart")
        expensive = self.evaluate(base=20, chaos="0.01")
        self.assertEqual(expensive["best"]["first"], "chaos")
        baseline = next(o["cost"] for o in expensive["choices"] if o["kind"] == "restart")
        for option in expensive["repairs"]:
            self.assertAlmostEqual(option["expected_cost"],
                                   option["repair_spend"] + (1 - option["repair_success"]) * baseline)
        self.assertGreater(expensive["savings"], 0)

    def test_continue_and_alchemy(self):
        open_bow = BOW.rsplit("{ Suffix", 1)[0]
        best = self.evaluate(open_bow, base=100, chaos=100, annul=100)
        self.assertEqual(best["best"]["kind"], "continue")
        self.assertEqual(self.evaluate(alchemy="0.0001")["restart_plan"], ["alchemy"])

    def test_essence(self):
        high = BOW.replace("Level: 60", "Level: 82")
        result = self.evaluate(high, perfect_abrasion="0.01", base=20)
        self.assertIn("perfect_abrasion", [r["first"] for r in result["repairs"]])
