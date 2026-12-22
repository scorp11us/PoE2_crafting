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
