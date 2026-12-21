"""Use small known distributions to verify repeat and budget calculations."""

from fractions import Fraction as F
import unittest

from poe2craft.costs import _budget_probability, cost_summary, plan_cost
from poe2craft.database import open_catalog
from poe2craft.exchange import local_rates, rate_history, update_exchange
from tests.test_exchange import DEMO, HOUR
from tests.test_items import copied, load_crossbow, mod


class CostTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(open_catalog(":memory:"))
        update_exchange(self.db, HOUR, file=DEMO)
        self.digest = rate_history(self.db, "Demo", source="file")[0]
        self.mods = [
            mod("Taken", "prefix", "Accurate", [], 1),
            mod("Goal", "prefix", "Powerful", [], 1),
            mod("Other", "suffix", "Quick", [], 3),
        ]
        self.base = {"name": "Test Crossbow", "metadata": "test-base"}
        self.snapshot = load_crossbow(self.db, self.mods, self.base)

    def cost(self, plan=("exalt",), rarity="Rare", **options):
        kwargs = dict(mod="Goal", digest=self.digest, base_cost="2", budget="6")
        kwargs.update(options)
        return plan_cost(self.db, self.snapshot, copied("Accurate", rarity), list(plan), **kwargs)

    def test_exact_single_step_rebuys_base(self):
        report = self.cost()
        self.assertEqual(report["expected_attempts"], 4)
        self.assertEqual(report["mean_cost_per_attempt"]["exalt"], 3)
        self.assertEqual(report["expected_cost_to_success"], {"exalt": 12, "divine": 0.12})
        self.assertAlmostEqual(report["success_within_budget"]["lower"], 1 - 0.75**2)
        self.assertAlmostEqual(report["budget_shortfall_risk"]["upper"], 0.75**2)
        self.assertIn("File rates are unverified", cost_summary(report))

    def test_exact_decimal_budget_boundary(self):
        for amount, expected in (("0.02999", 0), ("0.03", 0.25), ("0.06", 0.4375)):
            report = self.cost(unit="divine", base_cost="0.02", budget=amount)
            self.assertAlmostEqual(report["success_within_budget"]["upper"], expected)

    def test_local_estimates_need_no_market_history(self):
        digest = local_rates("Example", ["divine=100", "regal=0.25"])
        report = self.cost(digest=digest, unit="divine", base_cost="0.02", budget="0.06")
        self.assertAlmostEqual(report["success_within_budget"]["lower"], 0.4375)
        self.assertIn("local assumptions", cost_summary(report))
        with self.assertRaises(ValueError):
            rate_history(self.db, "Example")
        for invalid in (["divine=-1"], ["divine=0"], ["regal=1", "regal=2"], ["exalt=2"]):
            with self.assertRaises(ValueError):
                local_rates("Example", invalid)

    def test_magic_upgrade_and_cost_of_early_hits(self):
        report = self.cost(["regal", "exalt"], "Magic", budget="2.2")
        # A miss on Regal leaves only the target. No trial needs a second base.
        p = report["hits_by_step"][0] / report["trials"]
        self.assertAlmostEqual(report["mean_cost_per_attempt"]["exalt"], 2.2 + 1 - p)
        self.assertEqual(report["expected_attempts"], 1)
        self.assertAlmostEqual(report["success_within_budget"]["lower"], p)
        self.assertEqual(self.cost(["regal", "exalt"], "Magic", budget="3.2")
                         ["success_within_budget"]["lower"], 1)

    def test_budget_can_cover_early_hit_after_one_failed_run(self):
        # Success for 1 with p=1/4, success for 2 with p=1/4, failure for 2 otherwise.
        result = _budget_probability([(F(1), F(1, 4)), (F(2), F(1, 4))],
                                     [(F(2), F(1, 2))], F(3))
        self.assertAlmostEqual(result["lower"], 0.5 + 0.5 * 0.25)
        self.assertEqual(result["lower"], result["upper"])

    def test_stalled_runs_use_bounds(self):
        result = _budget_probability([(F(1), F(1, 2))],
                                     [(F(1), F(1, 4)), (F(2), F(1, 4))], F(2))
        self.assertAlmostEqual(result["lower"], 0.5)
        self.assertAlmostEqual(result["upper"], 0.75)

    def test_no_simulated_hits_is_not_a_zero_cost(self):
        self.mods[1]["tiers"][0]["weight"] = 1
        self.mods[2]["tiers"][0]["weight"] = 99999
        self.mods[2]["families"].append("Goal")
        self.snapshot = load_crossbow(self.db, self.mods, self.base)
        report = self.cost(["exalt", "exalt"], trials=1, seed=13)
        self.assertEqual(report["hits"], 0)
        self.assertIsNone(report["expected_cost_to_success"])
        self.assertIsNone(report["budget_shortfall_risk"])
        self.assertIn("No simulated hits", cost_summary(report))

    def test_missing_rates_and_invalid_amounts(self):
        del self.digest["pairs"]["divine"]
        self.assertIsNone(self.cost()["budget"]["divine"])
        with self.assertRaisesRegex(ValueError, "divine"):
            self.cost(unit="divine")
        del self.digest["pairs"]["regal"]
        with self.assertRaisesRegex(ValueError, "regal"):
            self.cost(["regal"], "Magic")
        for amount in ("NaN", "-1", "inf", "0/0", "1,23"):
            with self.assertRaises(ValueError):
                self.cost(budget=amount)
