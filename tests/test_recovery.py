import json
import os
from pathlib import Path
import unittest

from poe2craft.advisor import advise, summary
from poe2craft.database import open_catalog
from poe2craft.reference import import_reference
from poe2craft.sessions import start, observe, history, resume

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
BLOCKED = (EXAMPLES / "bow-blocked.txt").read_text()
BASE = (EXAMPLES / "bow.txt").read_text()
CONFIG = json.loads((EXAMPLES / "bow-recovery.json").read_text())


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT")
class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = cls.enterClassContext(open_catalog(":memory:"))
        cls.snapshot = import_reference(cls.db, Path(os.environ["POE_CRAFT_OUT"]), bow_profile="1.0")

    def test_removal_probabilities_and_prices(self):
        report = advise(self.db, self.snapshot, BLOCKED, **CONFIG)
        self.assertEqual(report["status"], "blocked")
        options = {o["action"]: o for o in report["recovery"]}
        self.assertEqual(len(options), 8)
        for option in options.values():
            self.assertAlmostEqual(option["complete"] + option["open"] + option["blocked"], 1)
        self.assertAlmostEqual(options["annul"]["open"], 1/3)
        self.assertAlmostEqual(options["annul"]["risk"], 2/3)
        self.assertEqual(options["annul+dextral_annulment"]["open"], .5)
        self.assertEqual(options["annul+dextral_annulment"]["risk"], .5)
        self.assertAlmostEqual(options["chaos"]["complete"], 100/93355/3)
        self.assertAlmostEqual(options["chaos+dextral_erasure"]["complete"], 100/93355/2)
        self.assertFalse(options["perfect_chaos+dextral_erasure"]["affordable"])
        self.assertTrue(report["recovery"][0]["affordable"])
        self.assertIn("over budget", summary(report))

    def test_locked_wrong_tier(self):
        text = BLOCKED.rstrip() + " (fractured)"
        report = advise(self.db, self.snapshot, text, **CONFIG)
        self.assertEqual(report["recovery"], [])

    def test_replan_after_confirmed_annulment(self):
        session, _ = start(self.db, self.snapshot, BLOCKED, CONFIG)
        with self.assertRaises(ValueError):
            observe(self.db, session, BASE, "annul+sinistral_annulment")
        self.assertEqual(len(history(self.db, session)), 1)
        report = observe(self.db, session, BASE, "annul+dextral_annulment")
        self.assertEqual(report["status"], "ready")
        self.assertEqual(report["ledger"]["remaining"], 2)
        self.assertEqual(report["ledger"]["confirmed"], {"annul": 1, "dextral_annulment": 1})
        self.assertEqual(resume(self.db, session)[2]["affordable"], ["exalt", "exalt"])

    def test_chaos_replacement(self):
        session, _ = start(self.db, self.snapshot, BLOCKED, CONFIG)
        success = BLOCKED.replace("(Tier: 2)", "(Tier: 1)").replace("+3 to Level", "+4 to Level")
        report = observe(self.db, session, success, "chaos+dextral_erasure")
        self.assertEqual(report["status"], "complete")
        self.assertEqual(report["ledger"]["remaining"], 4)

    def test_rescue_replans_each_annulment_result(self):
        config = json.loads((EXAMPLES / "bow-rescue.json").read_text())
        session, report = start(self.db, self.snapshot, BLOCKED, config)
        plan = report["adaptive"]
        self.assertEqual(plan["first"], "annul")
        self.assertGreater(plan["probability"], report["best_repair"]["probability"])
        self.assertAlmostEqual(plan["probability"], sum(b["probability"] * b["finish_probability"]
                                                        for b in plan["branches"]))
        self.assertAlmostEqual(plan["removal_risk"], 1/3)
        self.assertEqual({b["next_action"] for b in plan["branches"]}, {"annul", "exalt", "restart"})
        self.assertIn("Start on a fresh Normal bow", summary(report))
        chunks = BLOCKED.split("{ ")
        for i, branch in enumerate(plan["branches"]):
            if i:
                session, _ = start(self.db, self.snapshot, BLOCKED, config)
            removed = branch["removed"]
            index = next(j for j, entry in enumerate(report["item"]["explicit"], 1)
                         if entry["matches"][0]["mod_id"] == removed["mod_id"])
            text = "{ ".join(c for j, c in enumerate(chunks) if j != index)
            changed = observe(self.db, session, text, "annul")
            self.assertEqual(changed["ledger"]["remaining"], 2.5)
            response = changed["adaptive"]
            self.assertEqual(response["repairs_left"], 1)
            self.assertEqual(response["first"], branch["next_action"])
            self.assertAlmostEqual(response["probability"], branch["finish_probability"])
            if response["first"] == "restart":
                blank = "Rarity: Normal\nDualstring Bow\n--------\nItem Level: 82"
                replaced = observe(self.db, session, blank, "restart")
                self.assertEqual(replaced["ledger"]["remaining"], 2)
                self.assertEqual(replaced["adaptive"]["first"], "transmute")
                self.assertAlmostEqual(replaced["adaptive"]["probability"], response["probability"])

    def test_adaptive_chaos_probabilities_match_preview(self):
        from poe2craft.currency import preview
        config = dict(CONFIG, adaptive=True, rates=dict(greater_chaos=1, dextral_erasure="0.1"),
                      grade="greater", budget="1.1")
        plan = advise(self.db, self.snapshot, BLOCKED, **config)["adaptive"]
        self.assertEqual(plan["first"], "greater_chaos+dextral_erasure")
        self.assertAlmostEqual(plan["removal_risk"], 0.5)
        view = preview(self.db, self.snapshot, BLOCKED, "greater_chaos", "suffix")
        raw = {(b["selected"]["mod_id"], r["mod_id"], r["tier"]): b["probability"] * r["probability"]
               for b in view["branches"] for r in b["replacement"]}
        actual = {(b["removed"]["mod_id"], r["mod_id"], r["tier"]): r["probability"]
                  for b in plan["branches"] for r in b["outcomes"]}
        self.assertEqual(raw, actual)
        self.assertAlmostEqual(sum(actual.values()), 1)
        self.assertEqual(plan["expected_spend"], 1.1)
        self.assertEqual({b["next_action"] for b in plan["branches"]}, {"stop", "complete"})
