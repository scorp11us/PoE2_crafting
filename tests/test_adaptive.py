"""Independently check the example policy against raw eligible weights and pasted rolls."""

import json
import os
from pathlib import Path
import unittest

from poe2craft.advisor import advise, summary
from poe2craft.catalog import normal_pool
from poe2craft.currency import preview
from poe2craft.database import open_catalog
from poe2craft.reference import import_reference
from poe2craft.sessions import start, observe, resume, confirm_last, record_material

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
MAGIC = (EXAMPLES / "bow-magic.txt").read_text()
CONFIG = json.loads((EXAMPLES / "bow-adaptive.json").read_text())


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT")
class AdaptiveBows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(os.environ["POE_CRAFT_OUT"])
        if not (source / "extras.json").is_file():
            raise unittest.SkipTest("Requires extras.json")
        cls.db = cls.enterClassContext(open_catalog(":memory:"))
        cls.snapshot = import_reference(cls.db, source, bow_profile="1.0")

    def test_conditional_policy_from_weights(self):
        report = advise(self.db, self.snapshot, MAGIC, **CONFIG)
        plan = report["adaptive"]
        self.assertEqual(plan["first"], "augment")
        self.assertAlmostEqual(sum(b["probability"] for b in plan["branches"]), 1)
        self.assertAlmostEqual(sum(b["probability"] * b["finish_probability"]
                                   for b in plan["branches"]), plan["probability"])
        odds = {(o["mod_id"], o["tier"]): o["probability"]
                for b in plan["branches"] for o in b["outcomes"]}
        expected = preview(self.db, self.snapshot, MAGIC, "augment")["outcomes"]
        self.assertEqual(odds, {(o["mod_id"], o["tier"]): o["probability"] for o in expected})

        # Magic already has a suffix. A good prefix permits a deterministic
        # essence finish. An unrelated prefix leaves exactly Regal + Exalt.
        pool = normal_pool(self.db, self.snapshot, "Dualstring Bow", 82,
                           blocked_families=["IncreasedAttackSpeed"])
        prefixes = [r for r in pool if r["affix"] == "prefix"]
        total = sum(r["weight"] for r in prefixes)
        mass = {}
        for goal in CONFIG["goals"]:
            mass[goal["mod"]] = sum(r["weight"] for r in prefixes
                                     if r["group_id"] == goal["mod"] and r["tier"] <= goal["tier"])
        weights = {group: sum(r["weight"] for r in prefixes if r["group_id"] == group)
                   for group in {r["group_id"] for r in prefixes}}
        expected = sum(mass.values()) / total
        for group, w in weights.items():
            if group in mass:
                continue
            remaining = sum(r["weight"] for r in pool) - w
            for first, last in (tuple(mass), tuple(reversed(mass))):
                expected += w / total * mass[first] / remaining * mass[last] / (remaining - weights[first])
        self.assertAlmostEqual(plan["probability"], expected, places=14)
        self.assertAlmostEqual(plan["fixed_probability"], max(mass.values()) / total)
        self.assertGreater(plan["probability"], plan["fixed_probability"])
        self.assertEqual({b["next_action"] for b in plan["branches"]},
                         {"greater_abrasion", "greater_battle", "stop", "regal"})
        self.assertIn("T5–T10", summary(report))
        json.dumps(report, allow_nan=False)

    def test_replan_from_pasted_results(self):
        for tier, stat, response in ((3, "Adds 20 to 35 Physical Damage", "greater_battle"),
                                     (4, "+290 to Accuracy Rating", "greater_abrasion"),
                                     (1, "175% increased Physical Damage", "regal")):
            with self.subTest(stat=stat):
                session, report = start(self.db, self.snapshot, MAGIC, CONFIG)
                text = MAGIC + f"{{ Prefix Modifier (Tier: {tier}) }}\n{stat}"
                changed = observe(self.db, session, text)
                self.assertIn("unavailable", changed["adaptive"])
                self.assertIn("Adaptive plan paused", summary(changed))
                confirm_last(self.db, session, "augment")
                plan = resume(self.db, session)[2]["adaptive"]
                self.assertEqual(plan["remaining"], 2)
                self.assertEqual(plan["first"], response)
                match = next(b for b in report["adaptive"]["branches"]
                             if any(o["tier"] == tier and o["mod_id"] ==
                                    changed["item"]["explicit"][-1]["matches"][0]["mod_id"]
                                    for o in b["outcomes"]))
                self.assertAlmostEqual(plan["probability"], match["finish_probability"])
                if response == "regal":
                    self.assertTrue(any(b["next_action"] == "exalt" for b in plan["branches"]))
                else:
                    self.assertEqual(plan["probability"], 1)
                    self.assertEqual(plan["expected_spend"], 2)

    def test_confirmed_omen_consumes_allowance(self):
        config = json.loads((EXAMPLES / "bow-two-omens.json").read_text())
        config.update(adaptive=True, omen_limit=1, budget=10)
        session, _ = start(self.db, self.snapshot, MAGIC, config)
        rare = MAGIC.replace("Magic", "Rare") + "{ Prefix Modifier (Tier: 3) }\nAdds 20 to 35 Physical Damage"
        observe(self.db, session, rare, "greater_abrasion")
        rare += "\n{ Suffix Modifier (Tier: 4) }\n+22 to Dexterity"
        plan = observe(self.db, session, rare, "exalt+dextral_exaltation")["adaptive"]
        self.assertEqual(plan["omen_limit"], 0)
        self.assertEqual(plan["first"], "exalt")
        self.assertFalse(any("+" in a for a in plan["fixed_plan"]))
        self.assertEqual(plan, resume(self.db, session)[2]["adaptive"])

    def test_manual_expenses_and_unknown_balance(self):
        session, _ = start(self.db, self.snapshot, MAGIC, CONFIG)
        record_material(self.db, session, "Blacksmith's Whetstone", 1, "0.001")
        plan = resume(self.db, session)[2]["adaptive"]
        self.assertEqual(plan["remaining"], 2.099)
        self.assertFalse(any(b["next_action"].startswith("greater_") for b in plan["branches"]))
        record_material(self.db, session, "Artificer's Orb", 1)
        self.assertIn("unavailable", resume(self.db, session)[2]["adaptive"])
