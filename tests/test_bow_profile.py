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

    def test_shining_and_projectile_goal(self):
        from poe2craft.quickbow import recommendation
        text = ('Item Class: Bows\nRarity: Magic\nGreatbow of Shining\n--------\nItem Level: 60\n--------\n'
                '{ Suffix Modifier "of Shining" (Tier: 3) — Attack }\n'
                '+20(10-20) to Accuracy Rating\n5% increased Light Radius')
        goals = [{"mod": "IncreaseSocketedGemLevel", "tier": 3}]
        result = advise(self.db, self.new, text, goals, adaptive=True)
        self.assertEqual(result["item"]["explicit"][0]["matches"][0]["tier"], 3)
        title, hint = recommendation(result, True)
        self.assertEqual(title, "Regal Orb")
        self.assertIn("Next roll", hint)
        haste = advise(self.db, self.new, text, [{"mod": "IncreasedAttackSpeed"}],
                       adaptive=True, overlay_options=True)
        self.assertIn("Essence of Haste", recommendation(haste, True)[0])
        full = text.replace("Rarity: Magic", "Rarity: Rare").replace("Greatbow of Shining", "Greatbow") + (
            '\n{ Suffix Modifier (Tier: 1) }\n18(17-19)% increased Attack Speed'
            '\n{ Suffix Modifier (Tier: 3) }\nLeeches 7.85(7-7.9)% of Physical Damage as Life')
        result = advise(self.db, self.new, full, goals, adaptive=True)
        self.assertEqual(recommendation(result, True)[0], "Suffixes full")
        self.assertIn("sufiksów", recommendation(result)[0])
        hint = recommendation(result, True)[1]
        self.assertIn("Chaos Orb", hint)
        self.assertIn("Orb of Annulment", hint)
        self.assertNotIn("Perfect Essence of Battle", hint)
        high = full.replace("Item Level: 60", "Item Level: 82")
        replacement = advise(self.db, self.new, high, [{"mod": "perfect_battle"}],
                             adaptive=True, overlay_options=True)
        self.assertEqual("Perfect Essence of Battle", recommendation(replacement, True)[0])
        self.assertIn("Replaces a modifier", recommendation(replacement, True)[1])
        repair = advise(self.db, self.new, high, goals, adaptive=True, overlay_options=True)
        self.assertIn("Perfect Essence of Abrasion", recommendation(repair, True)[1])
        self.assertNotIn("Perfect Essence of Battle", recommendation(repair, True)[1])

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
