import os
from pathlib import Path
import unittest

from poe2craft.advisor import advise
from poe2craft.analysis import analyze_item
from poe2craft.audit_sources import compare
from poe2craft.bow_profile import profile_source
from poe2craft.catalog import normal_pool
from poe2craft.database import open_catalog
from poe2craft.reference import import_reference
from tests.test_bows import RARE


class ProfileValidation(unittest.TestCase):
    def test_refuse_unreviewed_data(self):
        with self.assertRaises(ValueError):
            profile_source("test", "changed", "changed")


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT")
class Profiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = cls.enterClassContext(open_catalog(":memory:"))
        cls.path = Path(os.environ["POE_CRAFT_OUT"])
        cls.old = import_reference(cls.db, cls.path)
        cls.new = import_reference(cls.db, cls.path, bow_profile="1.0")

    def test_isolation(self):
        self.assertNotEqual(self.old, self.new)
        self.assertEqual(self.new, import_reference(self.db, self.path, bow_profile="1.0"))
        self.assertEqual(normal_pool(self.db, self.old, "Flexed Crossbow", 82),
                         normal_pool(self.db, self.new, "Flexed Crossbow", 82))
        for sid, n, weight in [(self.old, 140, 99030), (self.new, 144, 101030)]:
            pool = normal_pool(self.db, sid, "Dualstring Bow", 82)
            self.assertEqual(len(pool), n)
            self.assertEqual(sum(r["weight"] for r in pool), weight)

    def test_goal_odds_and_critical(self):
        for sid, total in ((self.old, 91355), (self.new, 93355)):
            result = advise(self.db, sid, RARE, goals=[{"mod": "IncreaseSocketedGemLevel", "tier": 1}])
            self.assertAlmostEqual(result["strategies"][0]["next_goal_odds"][0], 100 / total)
        text = RARE + "\n{ Suffix Modifier (Tier: 1) }\n60% increased Critical Hit Chance"
        self.assertTrue(analyze_item(self.db, self.old, text)["issues"])
        self.assertFalse(analyze_item(self.db, self.new, text)["issues"])

    def test_fixed_ranges(self):
        for side, tier, stat in [
            ("Prefix", 9, "Adds 1 to 15 Lightning Damage"),
            ("Suffix", 2, "+30 to Accuracy Rating\n10% increased Light Radius"),
            ("Suffix", 1, "40% increased Magnitude of Damaging Ailments you inflict"),
        ]:
            text = RARE + f"\n{{ {side} Modifier (Tier: {tier}) }}\n{stat}"
            self.assertFalse(analyze_item(self.db, self.new, text)["issues"])

    @unittest.skipUnless(os.environ.get("REPOE_DATA") and os.environ.get("COE_POOLS"),
                         "Optional alternative exports not configured")
    def test_source_comparison(self):
        for sid, matched in [(self.old, 140), (self.new, 144)]:
            result = compare(self.db, sid, Path(os.environ["REPOE_DATA"]), Path(os.environ["COE_POOLS"]))
            self.assertEqual(result["matched"], matched)
            self.assertEqual(result["bows"], 36)
            self.assertFalse(result["local_only"])
            self.assertEqual(len(result["coe_outside_ordinary"]), 17)
            if sid == self.new:
                self.assertEqual(result["differences"], {})
