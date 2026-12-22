"""Cross-check bow-specific essence mappings and multi-operation omen plans."""

import json
import os
from pathlib import Path
import re
import unittest

from poe2craft.advisor import advise, summary
from poe2craft.bows import bow_list
from poe2craft.catalog import normal_pool
from poe2craft.currency import effects, preview, preview_summary
from poe2craft.database import open_catalog
from poe2craft.essences import ESSENCES, REFERENCE, essence_row
from poe2craft.omens import variants
from poe2craft.reference import import_reference
from poe2craft.sessions import start, observe, resume

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
MAGIC = (EXAMPLES / "bow-magic.txt").read_text()
PREFIX = MAGIC.replace("Suffix", "Prefix").replace("18% increased Attack Speed",
                                                     "175% increased Physical Damage")
CONFIG = json.loads((EXAMPLES / "bow-two-omens.json").read_text())


class OmenVariants(unittest.TestCase):
    def test_one_per_roll(self):
        plan = ["regal", "exalt", "exalt"]
        omens = ["sinistral_coronation", "sinistral_exaltation", "dextral_exaltation"]
        routes = list(variants(plan, omens, 2))
        self.assertEqual(len(routes), 1 + 5 + 2 + 2 + 4)
        self.assertEqual(len({tuple(r) for r in routes}), len(routes))
        self.assertIn(["regal", "exalt+dextral_exaltation", "exalt+dextral_exaltation"], routes)
        self.assertTrue(all(sum("+" in a for a in r) <= 2 for r in routes))
        self.assertEqual(len(list(variants(plan, omens))), 6)


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT")
class BowPlans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(os.environ["POE_CRAFT_OUT"])
        if not (source / "extras.json").is_file():
            raise unittest.SkipTest("Requires extras.json")
        cls.db = cls.enterClassContext(open_catalog(":memory:"))
        cls.old = import_reference(cls.db, source)
        cls.new = import_reference(cls.db, source, bow_profile="1.0")

    def test_all_bases_and_profiles(self):
        for sid, expected in ((self.old, REFERENCE), (self.new, set(ESSENCES))):
            bows = bow_list(self.db, sid)
            self.assertEqual(len(bows), 36)
            for bow in bows:
                pool = normal_pool(self.db, sid, bow["base_id"], 82)
                found = {a for a in ESSENCES if essence_row(self.db, sid, 82, pool, a)}
                self.assertEqual(found, expected)
        self.assertEqual(len(ESSENCES), 21)

    @unittest.skipUnless(os.environ.get("REPOE_DATA") and os.environ.get("POB_ESSENCE"),
                         "Set REPOE_DATA and POB_ESSENCE for source comparison")
    def test_source_links(self):
        # Parse Lua text as data. Each Bow ID must lead to the same ordinary tier.
        repoe = Path(os.environ["REPOE_DATA"])
        items = json.loads((repoe / "base_items.json").read_bytes())
        mods = json.loads((repoe / "mods.json").read_bytes())
        data = Path(os.environ["POB_ESSENCE"]).read_text(encoding="utf-8")
        pattern = (r'\["([^"]+)"\] = \{ name = "([^"]+)".*?tierLevel = (\d+)'
                   r'.*?\["Bow"\] = "([^"]+)"')
        links = {name: (key, int(level), mod) for key, name, level, mod in re.findall(pattern, data)}
        pool = normal_pool(self.db, self.new, "Dualstring Bow", 82)
        for action, spec in ESSENCES.items():
            with self.subTest(action=action):
                key, level, mod = links[spec.name]
                self.assertEqual((level, mod), (spec.gate, spec.mod_key))
                self.assertEqual(items[key]["name"], spec.name)
                self.assertIn("Magic] item to a [ItemRarity|Rare] item, adding a guaranteed modifier",
                              items[key]["properties"]["description"])
                raw = mods[mod]
                row = essence_row(self.db, self.new, 82, pool, action)
                self.assertEqual(row["tier_name"], raw["name"])
                self.assertEqual(row["affix"], raw["generation_type"])
                self.assertEqual(row["min_item_level"], raw["required_level"])
                self.assertEqual(row["families"], raw["groups"])
                self.assertEqual(row["ranges"], [[v["min"], v["max"]] for v in raw["stats"]])

    def test_suffix_and_profile_gates(self):
        for sid, text in [(self.old, PREFIX), (self.new, MAGIC), (self.new, PREFIX.replace("82", "59"))]:
            with self.assertRaises(ValueError):
                preview(self.db, sid, text, "greater_haste")
        view = preview(self.db, self.new, PREFIX, "greater_haste")
        self.assertIn("Suffix T2   (14–16)% increased Attack Speed", preview_summary(view))
        rows = effects(self.db, self.new, PREFIX)
        self.assertEqual(next(r for r in rows if r.get("action") == "greater_seeking")["ranges"], [[37, 46]])
        config = dict(goals=[dict(mod="IncreasedAttackSpeed", tier=2)],
                      rates=dict(greater_haste=1), essences=["greater_haste"])
        session, report = start(self.db, self.new, PREFIX, config)
        self.assertEqual(report["strategies"][0]["plan"], ["greater_haste"])
        rare = PREFIX.replace("Magic", "Rare") + "{ Suffix Modifier (Tier: 2) }\n15% increased Attack Speed"
        self.assertEqual(observe(self.db, session, rare, "greater_haste")["status"], "complete")
        with self.assertRaises(ValueError):
            preview(self.db, self.new, MAGIC.replace("82", "45"), "abrasion")

    def test_budget_and_two_confirmed_omens(self):
        session, report = start(self.db, self.new, MAGIC, CONFIG)
        action = "exalt+dextral_exaltation"
        route = ["greater_abrasion", action, action]
        self.assertEqual(report["affordable"], route)
        best = next(r for r in report["strategies"] if r["plan"] == route)
        self.assertIn("0.617954%", summary(report))
        steps = best["steps"]
        self.assertEqual([s["cost"] for s in steps], [2, 1.2, 1.2])
        self.assertAlmostEqual(steps[2]["reach"], sum(steps[1]["goal_odds"]))
        self.assertAlmostEqual(steps[2]["reach"] * sum(steps[2]["goal_odds"]), best["probability"])
        # Independent calculation for the two possible successful suffix orders.
        pool = normal_pool(self.db, self.new, "Dualstring Bow", 82)
        suffixes = [r for r in pool if r["affix"] == "suffix" and r["group_id"] != "IncreasedAttackSpeed"]
        total = sum(r["weight"] for r in suffixes)
        def weight(group, tier=100):
            return sum(r["weight"] for r in suffixes if r["group_id"] == group and r["tier"] <= tier)
        dex, crit = "Dexterity", "CriticalStrikeMultiplier"
        expected = sum(weight(a, 4) / total * weight(b, 4) / (total - weight(a))
                       for a, b in ((dex, crit), (crit, dex)))
        self.assertAlmostEqual(best["probability"], expected, places=14)
        for change in (dict(omen_limit=1), dict(budget="4.399")):
            other = advise(self.db, self.new, MAGIC, **(CONFIG | change))
            self.assertNotEqual(other["affordable"], route)
        rare = MAGIC.replace("Magic", "Rare") + "{ Prefix Modifier (Tier: 3) }\nAdds 20 to 35 Physical Damage"
        self.assertEqual(observe(self.db, session, rare, "greater_abrasion")["affordable"], route[1:])
        self.assertEqual(resume(self.db, session)[2]["affordable"], route[1:])
        rare += "\n{ Suffix Modifier (Tier: 4) }\n+22 to Dexterity"
        second = observe(self.db, session, rare, action)
        self.assertEqual(second["ledger"]["remaining"], 1.2)
        rare += "\n{ Suffix Modifier (Tier: 4) }\n+15% to Critical Damage Bonus"
        done = observe(self.db, session, rare, action)
        self.assertEqual(done["status"], "complete")
        self.assertEqual(done["ledger"]["remaining"], 0)
        self.assertEqual(done["ledger"]["confirmed"], dict(greater_abrasion=1, exalt=2, dextral_exaltation=2))

    def test_two_omen_repair(self):
        blocked = (EXAMPLES / "bow-blocked.txt").read_text()
        goals = json.loads((EXAMPLES / "bow-recovery.json").read_text())["goals"]
        settings = dict(omens=["dextral_annulment", "dextral_exaltation"], budget=4,
                        rates=dict(annul=1, dextral_annulment=1, dextral_exaltation=1))
        single = advise(self.db, self.new, blocked, goals, **settings)["best_repair"]
        double = advise(self.db, self.new, blocked, goals, **settings, omen_limit=2)["best_repair"]
        self.assertEqual(double["first"], "annul+dextral_annulment")
        self.assertEqual(double["follow_up"], {"stop": 0.5, "exalt+dextral_exaltation": 0.5})
        self.assertAlmostEqual(double["probability"], 1.5 * single["probability"])
