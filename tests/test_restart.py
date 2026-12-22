import json
import os
from pathlib import Path
import unittest

from poe2craft.currency import preview
from poe2craft.database import open_catalog
from poe2craft.reference import import_reference
from poe2craft.sessions import start, observe, confirm_last, resume

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
BLOCKED = (EXAMPLES / "bow-blocked.txt").read_text()
MAGIC = (EXAMPLES / "bow-magic.txt").read_text()
CONFIG = json.loads((EXAMPLES / "bow-essences.json").read_text())
RESTART = json.loads((EXAMPLES / "bow-restart.json").read_text())


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT")
class RestartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = cls.enterClassContext(open_catalog(":memory:"))
        source = Path(os.environ["POE_CRAFT_OUT"])
        cls.snapshot = import_reference(cls.db, source, bow_profile="1.0")
        cls.extras = (source / "extras.json").is_file()

    def test_chaos_repair(self):
        session, report = start(self.db, self.snapshot, BLOCKED, RESTART)
        baseline = report["restart"]
        first = {o["action"]: o for o in report["recovery"]}
        possible = []
        for curve in report["repair_curves"]:
            previous = 0
            for point in curve["points"]:
                self.assertAlmostEqual(sum(point["follow_up"].values()), 1)
                self.assertLessEqual(previous, point["probability"])
                self.assertLessEqual(point["probability"], 1)
                previous = point["probability"]
                if point["cost"] <= RESTART["budget"]:
                    possible.append(previous)
        self.assertLessEqual(report["best_repair"]["cost"], RESTART["budget"])
        self.assertEqual(report["best_repair"]["probability"], max(possible))
        for choice in baseline["alternatives"]:
            action = choice["first"]
            self.assertAlmostEqual(sum(choice["follow_up"].values()), 1)
            self.assertGreaterEqual(choice["repair_success"] + 1e-14, first[action]["complete"])
            self.assertAlmostEqual(choice["follow_up"].get("complete", 0), first[action]["complete"])
            self.assertAlmostEqual(choice["expected_cost"], choice["repair_spend"] +
                                   (1-choice["repair_success"]) * baseline["restart_cost"])
            if "+" in action:
                self.assertFalse(any("+" in a for a in choice["follow_up"]))
        self.assertEqual(resume(self.db, session)[2]["restart"], baseline)

    def test_essence_routes_and_confirmation(self):
        if not self.extras:
            self.skipTest("Requires extras.json")
        session, report = start(self.db, self.snapshot, MAGIC, CONFIG)
        best = report["strategies"][0]
        self.assertEqual(best["plan"], ["greater_battle"])
        self.assertEqual(best["probability"], 1)
        self.assertEqual(best["expected_cost"], 5)
        self.assertFalse(any("battle" in r["plan"] for r in report["strategies"]))
        upgraded = MAGIC.replace("Magic", "Rare") + "{ Prefix Modifier (Tier: 4) }\n+300 to Accuracy Rating"
        with self.assertRaises(ValueError):
            observe(self.db, session, upgraded, "battle")
        self.assertEqual(observe(self.db, session, upgraded)["status"], "complete")
        ledger = confirm_last(self.db, session, "greater_battle")
        self.assertEqual(ledger["remaining"], 5)
        self.assertEqual(ledger["confirmed"], {"greater_battle": 1})

    def test_essence_gates_and_group_exclusions(self):
        if not self.extras:
            self.skipTest("Requires extras.json")
        for code, tier in (("lesser_battle", 8), ("battle", 6), ("greater_battle", 4),
                           ("lesser_electricity", 9)):
            result = preview(self.db, self.snapshot, MAGIC, code)
            self.assertEqual(result["outcomes"][0]["tier"], tier)
        for text in (MAGIC.replace("82", "59"), MAGIC.replace("Magic", "Rare"),
                     MAGIC + "{ Prefix Modifier (Tier: 6) }\n+150 to Accuracy Rating"):
            with self.assertRaises(ValueError):
                preview(self.db, self.snapshot, text, "greater_battle")
