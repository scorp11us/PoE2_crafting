"""Cross-check first-action plans against previews and explicit joint probabilities."""

import json
import os
from pathlib import Path
import unittest

from poe2craft.advisor import advise, summary
from poe2craft.catalog import normal_pool
from poe2craft.currency import preview
from poe2craft.database import open_catalog
from poe2craft.reference import import_reference
from poe2craft.sessions import start, observe, resume
from tests.test_bows import NORMAL, MAGIC, RARE, FOUR, EXAMPLES


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT")
class OpeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = cls.enterClassContext(open_catalog(":memory:"))
        cls.snapshot = import_reference(cls.db, Path(os.environ["POE_CRAFT_OUT"]))
        cls.config = json.loads((EXAMPLES / "bow-alchemy.json").read_text())
        cls.rows = normal_pool(cls.db, cls.snapshot, "Dualstring Bow", 82)
        cls.target = next(r["mod_id"] for r in cls.rows if r["group_id"] == "AdditionalArrows")

    def plan(self, item, **kwargs):
        config = self.config | kwargs
        report = advise(self.db, self.snapshot, item, **config)
        plan = report["adaptive"]
        self.assertIn("Adaptive plan", summary(report))
        self.assertAlmostEqual(sum(b["probability"] for b in plan["branches"]), 1)
        self.assertAlmostEqual(sum(b["probability"] * b["finish_probability"]
                                   for b in plan["branches"]), plan["probability"])
        return plan

    def chance(self, rows):
        return sum(r["probability"] for r in rows if r["mod_id"] == self.target and r["tier"] == 1)

    def test_alchemy_and_budget(self):
        for item in (NORMAL, MAGIC):
            plan = self.plan(item)
            self.assertEqual(plan["first"], "alchemy+dextral_alchemy")
            self.assertEqual(plan["expected_rolls"], 1)
            self.assertEqual(plan["expected_spend"], 1.5)
            self.assertEqual(len(plan["alternatives"]), 3)
            for option in plan["alternatives"]:
                view = preview(self.db, self.snapshot, item, option["first"])
                self.assertAlmostEqual(option["probability"], self.chance(view["outcomes"]))
            self.assertEqual(self.plan(item, budget="1.49999999999")["first"], "alchemy")
        invalid = MAGIC.replace("175% increased Physical Damage", "175% increased Physical Damage (fractured)")
        report = advise(self.db, self.snapshot, invalid, **self.config)
        self.assertIn("unavailable", report["adaptive"])

    def test_fanatic_restart_matches_confirmed_normal_bow(self):
        normal = (EXAMPLES / "fanatic-bow-normal.txt").read_text()
        rare = RARE.replace("Dualstring Bow", "Fanatic Bow").replace("Level: 82", "Level: 100")
        config = json.loads((EXAMPLES / "bow-alchemy-restart.json").read_text())
        session, report = start(self.db, self.snapshot, rare, config)
        plan = report["adaptive"]
        self.assertEqual(plan["first"], "restart")
        self.assertEqual(plan["branches"][0]["next_action"], "alchemy+dextral_alchemy")
        self.assertEqual(plan["expected_spend"], 2.5)
        after = observe(self.db, session, normal, "restart")
        self.assertEqual(after["ledger"]["remaining"], 1.5)
        self.assertEqual(after["adaptive"]["first"], plan["branches"][0]["next_action"])
        self.assertAlmostEqual(after["adaptive"]["probability"], plan["probability"])
        self.assertFalse(after["adaptive"]["fresh_available"])

    def test_restart_budget_and_enabled_omen_are_part_of_decision(self):
        for budget, enabled, expected in (
            ("2.5", ["dextral_alchemy"], "alchemy+dextral_alchemy"),
            ("2.5", [], "alchemy"),
            ("2.49999999999", ["dextral_alchemy"], "alchemy"),
        ):
            plan = self.plan(RARE, fresh_base_cost=1, budget=budget, omens=enabled)
            self.assertEqual(plan["first"], "restart")
            self.assertEqual(plan["branches"][0]["next_action"], expected)
        plan = self.plan(RARE, fresh_base_cost=1, budget="1.99999999999")
        restart = next(a for a in plan["alternatives"] if a["first"] == "restart")
        self.assertEqual(restart["probability"], 0)
        self.assertEqual(plan["first"], "exalt")

    def test_double_exalt_joint_goal(self):
        # Both specific top tiers must appear. Each second draw excludes
        # the entire family of the first, with both orders contributing.
        goals = [dict(mod="AdditionalArrows", tier=1), dict(mod="PhysicalDamage", tier=1)]
        plan = self.plan(RARE, goals=goals, rates={"greater_exaltation": "0.5"}, omens=["greater_exaltation"])
        self.assertEqual(plan["first"], "exalt+greater_exaltation")
        rows = [r for r in self.rows if set(r["families"]).isdisjoint(
            {"LocalPhysicalDamagePercent", "IncreasedAttackSpeed"})]
        total = sum(r["weight"] for r in rows)
        a, b = [next(r for r in rows if r["group_id"] == g["mod"] and r["tier"] == 1) for g in goals]
        def order(first, second):
            left = sum(r["weight"] for r in rows if set(r["families"]).isdisjoint(first["families"]))
            return first["weight"] / total * second["weight"] / left
        self.assertAlmostEqual(plan["probability"], order(a, b) + order(b, a), places=14)
        self.assertEqual(plan["expected_rolls"], 1)

    def test_single_operation_preview_parity(self):
        for item, orb, omen in ((MAGIC, "regal", "homogenising_coronation"),
                                (RARE, "exalt", "homogenising_exaltation"),
                                (FOUR, "chaos", "whittling")):
            for grade in ("standard", "greater", "perfect"):
                action = orb if grade == "standard" else grade + "_" + orb
                code = action + "+" + omen
                plan = self.plan(item, grade=grade, rates={action: 1, omen: "0.5"}, omens=[omen])
                option = next(o for o in plan["alternatives"] if o["first"] == code)
                view = preview(self.db, self.snapshot, item, code)
                if orb == "chaos":
                    chance = sum(b["probability"] * self.chance(b["replacement"]) for b in view["branches"])
                else:
                    chance = self.chance(view["outcomes"])
                self.assertAlmostEqual(option["probability"], chance)

    def test_annul_and_ledger(self):
        config = self.config | dict(rates=dict(annul=1, greater_annulment="0.5", greater_exaltation="0.5"),
                                    omens=["greater_annulment", "greater_exaltation"], budget="2.5")
        session, report = start(self.db, self.snapshot, FOUR, config)
        first = {o["first"] for o in report["adaptive"]["alternatives"]}
        self.assertIn("annul+greater_annulment", first)
        result = observe(self.db, session, RARE, "annul+greater_annulment")
        self.assertEqual(result["ledger"]["remaining"], 1)
        self.assertEqual(result["adaptive"]["omen_limit"], 0)
        self.assertEqual(result["adaptive"]["first"], "exalt")
        self.assertEqual(resume(self.db, session)[2]["adaptive"], result["adaptive"])
