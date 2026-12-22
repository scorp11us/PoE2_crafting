import unittest

from poe2craft.overlay import guidance


class OverlayTests(unittest.TestCase):
    def test_pending_blocks_recommendation(self):
        title, _ = guidance(dict(status="ready", ledger={"pending": 1}, adaptive={}))
        self.assertIn("historię", title)

    def test_no_price_and_small_probability(self):
        plan = dict(first="alchemy", first_cost=None, probability=1e-8, removal_risk=0)
        _, stats = guidance(dict(status="ready", adaptive=plan))
        self.assertIn("brak ceny", stats)
        self.assertNotIn("0.000%", stats)

    def test_pause(self):
        self.assertEqual(guidance(dict(status="ready", adaptive={"unavailable": "Budget"}))[1], "Budget")
