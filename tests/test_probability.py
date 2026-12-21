"""Check probability and simulation against small, hand-computable pools."""

import unittest

from poe2craft.database import open_catalog
from poe2craft.probability import odds, simulate
from tests.test_items import copied, load_crossbow, mod


class ProbabilityTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(open_catalog(":memory:"))
        self.normal = copied(rarity="Normal")
        self.magic = copied("Accurate", "Magic")
        self.rare = copied("Accurate")
        self.mods = [
            mod("Aim", "prefix", "Accurate", [], 6),
            mod("Damage", "prefix", "Damage {0}", [[10, 20]], 1, level=82),
            mod("Fast", "suffix", "Quick", [], 70),
            mod("Hidden", "suffix", "Unavailable", [], 0),
        ]
        self.mods[1]["group"] = "Physical"
        self.mods[1]["tiers"].append({"t": 2, "ilvl": 1, "weight": 3, "v": [[1, 9]]})
        self.mods[2]["tiers"][0]["weightByClass"] = {"Crossbows": 6}
        self.load()

    def load(self):
        self.snapshot = load_crossbow(self.db, self.mods,
                                      {"name": "Test Crossbow", "metadata": "test-base"})

    def test_exact_weights_and_unconditional_target(self):
        report = odds(self.db, self.snapshot, self.rare, "exalt")
        self.assertEqual(report["verification"], "unverified")
        self.assertEqual(report["candidate_count"], 3)
        self.assertEqual(report["side_weights"], {"prefix": 4, "suffix": 6})
        self.assertEqual(report["total_weight"], 10)
        self.assertAlmostEqual(sum(r["probability"] for r in report["outcomes"]), 1)
        for key in ("Physical", "Damage"):
            result = odds(self.db, self.snapshot, self.rare, "exalt", mod=key)
            self.assertEqual(result["probability"], 0.4)
            result = odds(self.db, self.snapshot, self.rare, "exalt", mod=key, tier=1)
            self.assertEqual(result["selected_weight"], 1)
            self.assertEqual(result["probability"], 0.1)
            self.assertEqual(result["outcomes"][0]["probability"], 0.1)
        self.assertEqual(odds(self.db, self.snapshot, copied("Accurate", level=81),
                              "exalt")["total_weight"], 9)

    def test_unknown_weight_blocks_only_relevant_plans(self):
        self.mods[1]["tiers"][0]["weight"] = None
        self.load()
        aug = odds(self.db, self.snapshot, self.magic, "augment")
        self.assertEqual(aug["side_weights"], {"prefix": 0, "suffix": 6})
        with self.assertRaisesRegex(ValueError, "Unknown weights"):
            odds(self.db, self.snapshot, self.magic, "regal", mod="Fast")
        with self.assertRaisesRegex(ValueError, "Unknown weights"):
            simulate(self.db, self.snapshot, self.magic, ["augment", "regal"], mod="Damage")
        self.assertEqual(odds(self.db, self.snapshot, copied("Damage 5"),
                              "exalt")["total_weight"], 12)

    def test_slot_adjustments_apply_before_sampling(self):
        text = copied("-2 Prefix Modifiers allowed (rune)\nAccurate")
        self.assertEqual(odds(self.db, self.snapshot, text, "exalt")["total_weight"], 6)
        with self.assertRaisesRegex(ValueError, "No eligible target"):
            odds(self.db, self.snapshot, text, "exalt", mod="Damage")

    def test_group_with_multiple_template_ids(self):
        extra = mod("Variant", "prefix", "Alternate", [], 10)
        extra["group"] = "Physical"
        self.mods.append(extra)
        self.load()
        result = odds(self.db, self.snapshot, self.rare, "exalt", mod="Physical")
        self.assertEqual(result["probability"], 14 / 20)
        with self.assertRaisesRegex(ValueError, "Choose an ID"):
            odds(self.db, self.snapshot, self.rare, "exalt", mod="Physical", tier=1)
        self.assertEqual(odds(self.db, self.snapshot, copied("Alternate"),
                              "exalt")["total_weight"], 12)

    def test_sequential_sampling_blocks_sibling_tiers(self):
        def run():
            return simulate(self.db, self.snapshot, self.rare, ["exalt", "exalt"],
                            mod="Damage", tier=1, trials=20000, seed=25)
        result = run()
        self.assertEqual(result, run())
        first, second = result["hits_by_step"]
        # T1 immediately, or Fast then T1. T2 first locks out T1.
        self.assertAlmostEqual(first / 20000, 1 / 10, delta=0.01)
        self.assertAlmostEqual(second / 20000, 6 / 10 * 1 / 4, delta=0.01)
        self.assertAlmostEqual(result["probability"], 0.25, delta=0.015)
        self.assertEqual(result["uses_by_step"], [20000, 20000 - first])
        self.assertEqual(result["stalled"], 0)

    def test_shared_secondary_family_can_stall_a_plan(self):
        for row in self.mods[1:3]:
            row["families"].append("Shared")
        self.load()
        result = simulate(self.db, self.snapshot, self.rare, ["exalt", "exalt"], mod="Fast")
        self.assertEqual(result["hits_by_step"][1], 0)
        self.assertEqual(result["uses_by_step"][1], 0)
        self.assertGreater(result["stalled"], 0)
        self.assertEqual(result["stalled"] + result["hits"], result["trials"])

    def test_upgrades_reopen_slots(self):
        result = simulate(self.db, self.snapshot, self.normal,
                          ["transmute", "augment", "regal"], mod="Fast", trials=1000)
        self.assertEqual(result["hits"], 1000)
        self.assertEqual(result["uses_by_step"][2], 0)
        result = simulate(self.db, self.snapshot, self.magic, ["augment", "regal"], mod="Damage")
        self.assertEqual(result["hits_by_step"], [0, 10000])
        self.assertEqual(result["result_rarity"], "rare")

    def test_invalid_queries_and_unsafe_inputs(self):
        for text in (copied("Unknown"), copied("Accurate\n--------\nCorrupted")):
            with self.assertRaisesRegex(ValueError, "Cannot roll"):
                odds(self.db, self.snapshot, text, "exalt")
        for kwargs in ({"tier": 1}, {"mod": "Aim"}, {"mod": "Damage", "tier": 3},
                       {"mod": "Damage", "tier": 0}, {"mod": "Hidden"}):
            with self.assertRaises(ValueError):
                odds(self.db, self.snapshot, self.rare, "exalt", **kwargs)
        for plan in ([], ["exalt"], ["augment", "augment"], ["regal", "augment"]):
            with self.assertRaises(ValueError):
                simulate(self.db, self.snapshot, self.magic, plan, mod="Damage")
        for kwargs in ({"trials": 0}, {"trials": 0.5}, {"seed": None}):
            with self.assertRaises(ValueError):
                simulate(self.db, self.snapshot, self.rare, ["exalt"], mod="Fast", **kwargs)
