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
from poe2craft.guaranteed import ALLOYS, PERFECT, REPLACEMENTS, replacement_rows
from poe2craft.omens import variants
from poe2craft.reference import import_reference
from poe2craft.sessions import start, observe, resume

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
RARE = (EXAMPLES / "bow.txt").read_text()
REPAIR = json.loads((EXAMPLES / "bow-perfect.json").read_text())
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

    def test_perfect_session(self):
        session, report = start(self.db, self.new, RARE, REPAIR)
        plan = report["adaptive"]
        self.assertEqual(plan["first"], "perfect_flames+sinistral_crystallisation")
        self.assertEqual(plan["probability"], 1)
        self.assertEqual(plan["removal_risk"], 0)
        self.assertEqual(plan["branches"][0]["outcomes"][0]["mod_id"], "perfect_flames")
        self.assertEqual(plan["expected_spend"], 1.5)
        plain = advise(self.db, self.new, RARE, **(REPAIR | {"budget": 1}))["adaptive"]
        self.assertEqual(plain["first"], "perfect_flames")
        self.assertEqual(plain["probability"], 0.5)
        self.assertEqual(plain["removal_risk"], 0.5)
        item = RARE.replace("175% increased Physical Damage", "Gain 17% of Damage as Extra Fire Damage")
        with self.assertRaises(ValueError):
            observe(self.db, session, item, "perfect_flames+dextral_crystallisation")
        with self.assertRaises(ValueError):
            observe(self.db, session, item, "chaos")
        result = observe(self.db, session, item, plan["first"])
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["ledger"]["confirmed"], dict(perfect_flames=1, sinistral_crystallisation=1))
        self.assertEqual(resume(self.db, session)[2]["ledger"]["remaining"], 0)
        with self.assertRaisesRegex(ValueError, "family"):
            preview(self.db, self.new, item, "perfect_ice")
        with self.assertRaises(ValueError):
            preview(self.db, self.new, item.replace("17%", "29%"), "exalt")

    def test_guaranteed_replacements(self):
        self.assertEqual(len(replacement_rows(self.db, self.new, 72)), 12)
        for action, spec in REPLACEMENTS.items():
            with self.subTest(action=action):
                for sid, invalid in ((self.old, RARE), (self.new, MAGIC), (self.new, RARE.replace("82", str(spec.level - 1)))):
                    with self.assertRaises(ValueError):
                        preview(self.db, sid, invalid, action)
                view = preview(self.db, self.new, RARE, action)
                self.assertEqual([b["probability"] for b in view["branches"]], [0.5, 0.5])
                row = view["outcomes"][0]
                line = row["template"].format(*(r[0] for r in row["ranges"]))
                item = (RARE.split("{ Prefix")[0] + "{ " + spec.side.title() + " Modifier }\n" +
                        line + "\n{ Suffix Modifier }\n18% increased Attack Speed")
                plan = advise(self.db, self.new, RARE, goals=[dict(mod=action)], budget=1,
                              rates={action: 1}, adaptive=True)["adaptive"]
                self.assertEqual(plan["first"], action)
                self.assertEqual(plan["probability"], 1)
                self.assertEqual(len(plan["branches"]), 2)
                session, _ = start(self.db, self.new, RARE, dict(goals=[dict(mod=action)], rates={action: 1}))
                self.assertEqual(observe(self.db, session, item, action)["status"], "complete")
                for orb in ("exalt", "chaos", "divine"):
                    report = preview(self.db, self.new, item, orb)
                    for branch in report["branches"]:
                        self.assertTrue(all(r["mod_id"] not in REPLACEMENTS for r in branch["replacement"]))
                    self.assertTrue(all(r["mod_id"] not in REPLACEMENTS for r in report["outcomes"]))

    def test_guaranteed_followup_and_resume(self):
        config = dict(goals=[dict(mod="perfect_flames"), dict(mod="perfect_haste")],
                      rates=dict(perfect_flames=1, perfect_haste=1, sinistral_crystallisation=1,
                                 dextral_crystallisation=1), budget=4, adaptive=True, omen_limit=2,
                      omens=["sinistral_crystallisation", "dextral_crystallisation"])
        session, report = start(self.db, self.new, RARE, config)
        self.assertEqual(report["adaptive"]["probability"], 1)
        item = RARE.replace("175% increased Physical Damage", "Gain 17% of Damage as Extra Fire Damage")
        result = observe(self.db, session, item, "perfect_flames+sinistral_crystallisation")
        plan = result["adaptive"]
        self.assertEqual(plan["repairs_left"], 1)
        self.assertEqual(plan["omen_limit"], 1)
        self.assertEqual(plan["first"], "perfect_haste+dextral_crystallisation")
        self.assertEqual(resume(self.db, session)[2]["adaptive"], plan)
        final = item.replace("18% increased Attack Speed", "23% chance to gain Onslaught on Killing Hits with this Weapon")
        done = observe(self.db, session, final, plan["first"])
        self.assertEqual(done["status"], "complete")
        self.assertEqual(done["ledger"]["remaining"], 0)

    def test_perfect_restrictions(self):
        fixed = RARE.replace("175% increased Physical Damage", "175% increased Physical Damage (fractured)")
        with self.assertRaisesRegex(ValueError, "No eligible"):
            preview(self.db, self.new, fixed, "perfect_flames+sinistral_crystallisation")
        full = RARE + "{ Prefix Modifier (Tier: 1) }\nAdds 30 to 50 Physical Damage\n{ Prefix Modifier (Tier: 4) }\n+300 to Accuracy Rating"
        rolls = preview(self.db, self.new, full, "perfect_flames")["branches"]
        self.assertEqual(len(rolls), 3)
        self.assertTrue(all(b["selected"]["affix"] == "prefix" for b in rolls))
        with self.assertRaises(ValueError):
            preview(self.db, self.new, full, "perfect_flames+dextral_crystallisation")
        with self.assertRaisesRegex(ValueError, "family"):
            preview(self.db, self.new, RARE + "{ Suffix Modifier }\n+4 to Level of all Projectile Skills", "perfect_battle")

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
        self.assertEqual({name for name in links if name.startswith("Perfect Essence")},
                         {spec[0] for spec in PERFECT.values()})
        for effect in ALLOYS.values():
            raw = mods[effect.mod_key]
            self.assertEqual(raw["generation_type"], effect.side)
            self.assertEqual(raw["required_level"], effect.level)
            self.assertEqual(raw["groups"], list(effect.families))
            self.assertEqual(sorted(effect.bounds), sorted([v["min"], v["max"]] for v in raw["stats"]))
        for name, side, groups, mod, _, _, bounds, _ in PERFECT.values():
            key, level, target = links[name]
            self.assertEqual((level, target), (72, mod))
            self.assertIn("Removes a random modifier", items[key]["properties"]["description"])
            raw = mods[target]
            self.assertEqual((raw["generation_type"], raw["groups"], raw["required_level"]), (side, list(groups), 72))
            self.assertEqual(bounds, [[v["min"], v["max"]] for v in raw["stats"]])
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
