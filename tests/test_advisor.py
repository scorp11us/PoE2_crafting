from collections import Counter
import json
import os
from pathlib import Path
import tempfile
import unittest

from poe2craft.advisor import advise, summary
from poe2craft.database import open_catalog
from poe2craft.reference import import_reference
from poe2craft.sessions import start, observe, history, confirm_last, resume
from tests.test_items import mod


def bow(rarity="Normal", stats="", level=82):
    return f"Item Class: Bows\nRarity: {rarity}\nTest Bow\n--------\nItem Level: {level}\n--------\n{stats}"


class BowTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(open_catalog(":memory:"))
        mods = [mod("Damage", "prefix", "Damage {0}", [[5, 10]], level=75),
                mod("Speed", "suffix", "Speed", []),
                mod("Cold", "prefix", "Cold", [])]
        mods[0]["tiers"].append(dict(t=2, name="Low", ilvl=1, v=[[1, 4]], weight=10))
        for m in mods:
            m["itemClasses"] = ["Bows"]
        bases = {"Bows": {"classTags": [], "itemClass": "Bow",
                          "bases": [{"name": "Test Bow", "metadata": "test"}]}}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "bases.json").write_text(json.dumps(bases))
            (Path(d) / "mods.json").write_text(json.dumps({"normal": mods}))
            self.snapshot = import_reference(self.db, Path(d))
        self.config = dict(goals=[dict(mod="Damage", tier=1), dict(mod="Speed")],
                           rates=dict(transmute=1, augment=1, regal=2), budget=2)

    def plan(self, text, **kwargs):
        return advise(self.db, self.snapshot, text, **{**self.config, **kwargs})

    def test_omen_price_and_budget(self):
        kwargs = dict(goals=[dict(mod="Speed")], omens=["dextral_exaltation"] * 2,
                      rates={"dextral_exaltation": "0.5"})
        report = self.plan(bow("Rare", "Cold"), **kwargs)
        code = "exalt+dextral_exaltation"
        single, = [s for s in report["strategies"] if s["plan"] == [code]]
        self.assertEqual(single["probability"], 1)
        self.assertEqual(single["expected_cost"], 1.5)
        self.assertEqual(single["budget_chance"]["lower"], 1)
        self.assertIn("Omen of Dextral Exaltation", summary(report))
        report = self.plan(bow("Rare", "Cold"), budget="1.49", **kwargs)
        self.assertEqual(report["affordable"], ["exalt"])
        with self.assertRaises(ValueError):
            self.plan(bow(), omens=["unknown"])

    def test_coronation_and_confirmation(self):
        config = dict(goals=[dict(mod="Speed")], omens=["dextral_coronation"],
                      rates=dict(regal="0.5", dextral_coronation=2), budget=4)
        session, report = start(self.db, self.snapshot, bow("Magic", "Cold"), config)
        code = "regal+dextral_coronation"
        self.assertTrue(any(s["plan"] == [code] for s in report["strategies"]))
        text = bow("Rare", "Cold\nSpeed")
        with self.assertRaises(ValueError):
            observe(self.db, session, text, "regal+sinistral_coronation")
        observe(self.db, session, text)
        with self.assertRaises(ValueError):
            confirm_last(self.db, session, "regal+sinistral_coronation")
        balance = confirm_last(self.db, session, code)
        self.assertEqual(balance["confirmed"], {"regal": 1, "dextral_coronation": 1})
        self.assertEqual(balance["remaining"], 1.5)

    def test_unpriced_omen_and_cli_history(self):
        import subprocess
        import sys
        session, _ = start(self.db, self.snapshot, bow("Rare", "Cold"), self.config)
        report = observe(self.db, session, bow("Rare", "Cold\nSpeed"), "exalt+dextral_exaltation")
        self.assertEqual(report["ledger"]["known_exalt"], 1)
        self.assertIsNone(report["ledger"]["remaining"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "catalog.sqlite3"
            with open_catalog(path) as db:
                self.db.backup(db)
            output = subprocess.check_output([sys.executable, "-m", "poe2craft", "--db",
                                              str(path), "history", str(session)])
            self.assertEqual(json.loads(output)["events"][-1]["action"], "exalt+dextral_exaltation")

    def test_blocked_recovery_and_delayed_confirmation(self):
        session, report = start(self.db, self.snapshot, bow("Rare", "Damage 2\nSpeed"),
                                dict(self.config, omens=["sinistral_annulment"]))
        options = {o["action"]: o for o in report["recovery"]}
        self.assertEqual(options["annul"]["open"], 0.5)
        self.assertEqual(options["annul"]["risk"], 0.5)
        self.assertEqual(options["annul+sinistral_annulment"]["open"], 1)
        self.assertAlmostEqual(options["chaos"]["complete"], 1/6)
        observe(self.db, session, bow("Rare", "Speed"))
        with self.assertRaises(ValueError):
            confirm_last(self.db, session, "annul+dextral_annulment")
        balance = confirm_last(self.db, session, "annul+sinistral_annulment")
        self.assertEqual(balance["confirmed"], {"annul": 1, "sinistral_annulment": 1})
        self.assertIsNone(balance["remaining"])

    def test_restart_counts_only_future_purchases(self):
        text = bow("Rare", "Damage 2\nSpeed")
        rates = dict(transmute=1, augment=1, annul="0.25")
        result = self.plan(text, rates=rates, fresh_base_cost=1, base_cost=50)
        comparison = result["restart"]
        # The fresh route costs 1 + 1 + 1/2 per attempt, succeeding with probability 1/3.
        self.assertAlmostEqual(comparison["restart_cost"], 7.5)
        self.assertEqual(comparison["restart_plan"], ["transmute", "augment"])
        attempt, = comparison["alternatives"]
        # Half of annulments clear Damage. Only those get a 1/3 Exalted roll.
        self.assertEqual(attempt["follow_up"], {"restart": .5, "exalt": .5})
        self.assertAlmostEqual(attempt["repair_success"], 1/6)
        self.assertAlmostEqual(attempt["repair_spend"], .75)
        self.assertAlmostEqual(attempt["expected_cost"], 7)
        self.assertEqual(comparison["lowest_cost"], "annul")
        self.assertIn("first action over budget", summary(result))
        self.assertIsNone(result["best_repair"])
        pick = self.plan(text, rates=rates, fresh_base_cost=1, budget="1.25")["best_repair"]
        self.assertEqual(pick["first"], "annul")
        self.assertAlmostEqual(pick["probability"], 1/6)
        self.assertEqual(pick["follow_up"], {"stop": 0.5, "exalt": 0.5})
        self.assertIsNone(self.plan(text, rates=rates, budget="1.249")["best_repair"])
        rates["annul"] = 10
        result = self.plan(text, rates=rates, fresh_base_cost=1)
        self.assertEqual(result["restart"]["lowest_cost"], "restart")

    def test_budget_after_repair_without_restart_price(self):
        text = bow("Rare", "Damage 2\nSpeed")
        config = dict(self.config, rates=dict(annul="0.25", chaos=2))
        session, report = start(self.db, self.snapshot, text, config)
        self.assertNotIn("restart", report)
        self.assertAlmostEqual(report["best_repair"]["probability"], 1/6)
        self.assertEqual(report["best_repair"]["cost"], 1.25)
        changed = observe(self.db, session, bow("Rare", "Damage 3\nSpeed"))
        self.assertNotIn("best_repair", changed)
        confirm_last(self.db, session, "chaos")
        report = resume(self.db, session)[2]
        self.assertEqual(report["ledger"]["remaining"], 0)
        self.assertIsNone(report["best_repair"])

    def test_restart_unavailable_or_disabled(self):
        text = bow("Rare", "Damage 2\nSpeed")
        self.assertNotIn("restart", self.plan(text))
        self.assertIn("unavailable", self.plan(text, rates={}, fresh_base_cost=1)["restart"])
        with self.assertRaises(ValueError):
            self.plan(text, fresh_base_cost=-1)
        with self.assertRaises(ValueError):
            self.plan(text, essences=["unknown"])

    def test_adaptive_mixed_grades_and_hard_cap(self):
        text = bow("Magic", "Cold")
        settings = dict(adaptive=True, grade="compare", rates=dict(augment="0.1", perfect_regal="0.2"),
                        base_cost="0.3")
        report = self.plan(text, budget="0.6", **settings)
        plan = report["adaptive"]
        self.assertIsNone(report["affordable"])
        self.assertIsNone(plan["fixed_plan"])
        self.assertEqual(plan["first"], "augment")
        self.assertEqual(plan["branches"][0]["next_action"], "perfect_regal")
        self.assertEqual(plan["probability"], 1)
        self.assertAlmostEqual(plan["expected_spend"], 0.3)
        self.assertEqual(plan["expected_rolls"], 2)
        self.assertNotIn("Pause.", summary(report))
        for budget in ("0.599999999999", "0.1"):
            self.assertIn("unavailable", self.plan(text, budget=budget, **settings)["adaptive"])

    def test_adaptive_unknown_prices_and_stop(self):
        self.assertNotIn("adaptive", self.plan(bow()))
        self.assertIn("unavailable", self.plan(bow(), rates={}, adaptive=True)["adaptive"])
        plan = self.plan(bow(), rates={}, adaptive=True, budget=None)["adaptive"]
        self.assertIsNone(plan["expected_spend"])
        self.assertGreaterEqual(plan["probability"] + 1e-14, plan["fixed_probability"])
        bad = next(b for b in plan["branches"] if b["outcomes"][0]["tier"] == 2)
        self.assertEqual(bad["next_action"], "stop")
        self.assertEqual(bad["finish_probability"], 0)
        self.assertEqual(self.plan(bow("Rare", "Damage 7\nSpeed"), adaptive=True)["status"], "complete")
        with self.assertRaises(ValueError):
            self.plan(bow(), adaptive="false")

    def test_adaptive_goal_alternatives_and_ties(self):
        report = self.plan(bow("Magic", "Cold"), goals=[dict(mod="Speed", alternatives=["Damage"])],
                           rates=dict(augment="0.3", regal="0.1"), adaptive=True)
        plan = report["adaptive"]
        self.assertEqual(plan["first"], "regal")
        self.assertEqual(plan["probability"], 1)
        self.assertTrue(all(b["next_action"] == "complete" for b in plan["branches"]))
        self.assertEqual(plan["expected_spend"], 0.1)

    def test_adaptive_repair_after_wrong_tier(self):
        # Speed is already present. Among the three equally weighted prefixes,
        # Damage T1 finishes, Cold allows a 1/2 Exalt and Damage T2 needs Chaos.
        plan = self.plan(bow("Rare", "Speed"), adaptive=True, rates=dict(chaos=1))["adaptive"]
        self.assertEqual(plan["first"], "exalt")
        self.assertAlmostEqual(plan["probability"], (1 + 1/2 + 1/6) / 3)
        self.assertAlmostEqual(plan["fixed_probability"], 1/2)
        self.assertAlmostEqual(plan["repair_probability"], 1/3)
        self.assertAlmostEqual(plan["expected_spend"], 1 + 2/3)
        self.assertEqual({b["next_action"] for b in plan["branches"]}, {"complete", "chaos", "exalt"})

    def test_adaptive_repairs_preserve_fractures(self):
        config = dict(adaptive=True, rates=dict(chaos=1))
        item = bow("Rare", "Damage 2\nSpeed (fractured)")
        report = self.plan(item, **config)
        plan = report["adaptive"]
        self.assertEqual(plan["first"], "chaos")
        self.assertAlmostEqual(plan["probability"], (1 + 1/2 + 1/3) / 3)
        self.assertEqual({b["removed"]["name"] for b in plan["branches"]}, {"Damage"})
        self.assertAlmostEqual(sum(b["probability"] for b in plan["branches"]), 1)
        self.assertIn("unavailable", self.plan(bow("Rare", "Damage 2 (fractured)\nSpeed"), **config)["adaptive"])
        self.assertAlmostEqual(self.plan(item, budget=1, **config)["adaptive"]["probability"], 1/3)

    def test_identical_chaos_requires_explicit_possible_roll(self):
        text = bow("Rare", "Damage 2\nSpeed")
        config = dict(self.config, budget=5, rates=dict(chaos=1, dextral_erasure="0.5"), adaptive=True)
        session, _ = start(self.db, self.snapshot, text, config)
        for action in (None, "chaos"):
            with self.assertRaisesRegex(ValueError, "No change"):
                observe(self.db, session, text, action)
        for action in (None, "exalt", "greater_chaos+sinistral_erasure"):
            with self.assertRaises(ValueError):
                observe(self.db, session, text, action, unchanged_chaos=True)
        with self.assertRaisesRegex(ValueError, "text changed"):
            observe(self.db, session, bow("Rare", "Damage 3\nSpeed"), "chaos", unchanged_chaos=True)
        self.assertEqual(len(history(self.db, session)), 1)
        result = observe(self.db, session, text, "chaos+dextral_erasure", unchanged_chaos=True)
        self.assertTrue(history(self.db, session)[-1]["delta"]["unchanged_chaos"])
        self.assertEqual(result["ledger"]["confirmed"], {"chaos": 1, "dextral_erasure": 1})
        self.assertEqual(result["ledger"]["remaining"], 3.5)
        self.assertEqual(result["adaptive"]["repairs_left"], 1)
        observe(self.db, session, text, "chaos", unchanged_chaos=True)
        saved = resume(self.db, session)[2]
        self.assertEqual(saved["ledger"]["remaining"], 2.5)
        self.assertIn("unavailable", saved["adaptive"])

    def test_identical_chaos_cannot_target_fracture(self):
        text = bow("Rare", "Damage 2 (fractured)\nSpeed")
        session, _ = start(self.db, self.snapshot, text, self.config)
        with self.assertRaisesRegex(ValueError, "No eligible"):
            observe(self.db, session, text, "chaos+sinistral_erasure", unchanged_chaos=True)
        self.assertEqual(len(history(self.db, session)), 1)

    def test_reuse_adaptive_continuations(self):
        from poe2craft.adaptive import _continuations
        config = dict(adaptive=True, budget=5, rates=dict(transmute=1, augment=1, regal=1, chaos=1))
        _continuations.cache_clear()
        self.plan(bow(), **config)
        magic = bow("Magic", "Speed")
        config["budget"] = 4
        warm = self.plan(magic, **config)["adaptive"]
        self.assertEqual(_continuations.cache_info().hits, 1)
        config["rates"]["chaos"] = 2
        changed = self.plan(magic, **config)["adaptive"]
        self.assertEqual(_continuations.cache_info().misses, 2)
        _continuations.cache_clear()
        self.assertEqual(self.plan(magic, **config)["adaptive"], changed)
        config["rates"]["chaos"] = 1
        self.assertEqual(self.plan(magic, **config)["adaptive"], warm)

    def test_adaptive_two_removal_limit(self):
        config = dict(self.config, budget=5, rates=dict(chaos=1), adaptive=True)
        session, _ = start(self.db, self.snapshot, bow("Rare", "Damage 2\nSpeed"), config)
        first = observe(self.db, session, bow("Rare", "Damage 3\nSpeed"), "chaos")
        self.assertEqual(first["adaptive"]["repairs_left"], 1)
        last = observe(self.db, session, bow("Rare", "Damage 4\nSpeed"), "chaos")
        self.assertEqual(last["ledger"]["remaining"], 3)
        self.assertIn("unavailable", last["adaptive"])
        self.assertEqual(resume(self.db, session)[2]["adaptive"], last["adaptive"])

    def test_adaptive_restart_and_exact_balance(self):
        config = dict(self.config, adaptive=True, rates=dict(transmute=1, augment=1),
                      fresh_base_cost="0.5", budget="2.75", base_cost="0.25")
        text = bow("Rare", "Damage 2 (fractured)\nSpeed")
        self.assertIn("unavailable", self.plan(text, **(config | dict(budget="2.749999999999")))["adaptive"])
        session, report = start(self.db, self.snapshot, text, config)
        plan = report["adaptive"]
        self.assertEqual(plan["first"], "restart")
        self.assertEqual(plan["branches"][0]["next_action"], "transmute")
        self.assertAlmostEqual(plan["probability"], 1/3)
        self.assertAlmostEqual(plan["expected_spend"], 2)
        self.assertEqual(plan["restart_probability"], 1)
        self.assertEqual(plan["expected_rolls"], 1.5)
        for invalid in [bow("Magic", "Speed"), bow(level=81)]:
            with self.assertRaises(ValueError):
                observe(self.db, session, invalid, "restart")
        self.assertEqual(len(history(self.db, session)), 1)
        pending = observe(self.db, session, bow())
        self.assertIsNone(pending["ledger"]["remaining"])
        self.assertIn("unavailable", pending["adaptive"])
        self.assertEqual(confirm_last(self.db, session, "restart")["remaining"], 2)
        saved = resume(self.db, session)[2]
        self.assertEqual(saved["ledger"]["confirmed"], {"restart": 1})
        self.assertEqual(saved["adaptive"]["first"], "transmute")
        self.assertEqual(saved["adaptive"]["probability"], plan["probability"])
        self.assertFalse(saved["adaptive"]["fresh_available"])
        self.assertEqual(saved["adaptive"]["repairs_left"], 0)
        observe(self.db, session, bow("Magic", "Speed"), "transmute")
        with self.assertRaises(ValueError):
            observe(self.db, session, bow(), "restart")
        final = observe(self.db, session, bow("Magic", "Damage 9\nSpeed"), "augment")
        self.assertEqual(final["status"], "complete")
        self.assertEqual(final["ledger"]["remaining"], 0)

    def test_restart_explicit_only(self):
        text = bow("Rare", "Damage 2\nSpeed")
        session, _ = start(self.db, self.snapshot, text, dict(self.config, adaptive=True))
        with self.assertRaises(ValueError):
            observe(self.db, session, bow(), "restart")
        session, _ = start(self.db, self.snapshot, text, dict(self.config, adaptive=True, fresh_base_cost=0))
        result = observe(self.db, session, bow(), "restart")
        self.assertEqual(result["ledger"]["remaining"], 2)
        self.assertEqual(result["ledger"]["confirmed"], {"restart": 1})

    def test_exact_two_goals(self):
        report = self.plan(bow())
        routes = {tuple(s["plan"]): s for s in report["strategies"]}
        # Damage then guaranteed Speed, or Speed then one of three prefixes.
        route = routes["transmute", "augment"]
        self.assertAlmostEqual(route["probability"], 1/4 + 1/12)
        self.assertEqual(route["next_goal_odds"], [.25, .25])
        # Only Damage T1 or Speed can still finish after the first roll.
        self.assertEqual(route["steps"][1]["reach"], 0.5)
        self.assertAlmostEqual(route["steps"][1]["goal_odds"][0], 1/6)
        self.assertAlmostEqual(route["steps"][1]["goal_odds"][1], 0.5)
        self.assertAlmostEqual(route["budget_chance"]["lower"], 1/3)
        self.assertAlmostEqual(route["expected_cost"], 1.5 * 3)
        self.assertEqual(routes["transmute", "regal"]["budget_chance"]["upper"], 0)
        self.assertIn("Next roll", summary(report))

    def test_blocked_and_complete(self):
        self.assertEqual(self.plan(bow("Magic", "Damage 2"))["status"], "blocked")
        self.assertEqual(self.plan(bow(level=74))["status"], "blocked")
        self.assertEqual(self.plan(bow(level=74))["minimum_ilvl"], 75)
        self.assertEqual(self.plan(bow("Rare", "Damage 8\nSpeed"))["status"], "complete")
        self.assertEqual(self.plan(bow("Magic", "Cold"), goals=[
            dict(mod="Damage", alternatives=["Cold"])])["status"], "complete")

    def test_budget_pause(self):
        report = self.plan(bow(), budget="1.99")
        self.assertIsNone(report["affordable"])
        self.assertIn("Pause.", summary(report))
        self.assertNotIn("Next for single", summary(report))

    def test_unknown_rates_never_free(self):
        report = self.plan(bow(), rates={})
        self.assertNotIn("cheapest", report)
        self.assertTrue(all(s["expected_cost"] is None for s in report["strategies"]))

    def test_invalid_inputs(self):
        for goals in ([], [dict(mod="Speed", tier=False)], [dict(mod="X")],
                      [dict(mod="Speed")] * 2, [dict(mod="Cold", priority="optional")]):
            with self.assertRaises(ValueError):
                self.plan(bow(), goals=goals)
        for limit in (False, 0, 3, "2"):
            with self.assertRaises(ValueError):
                self.plan(bow(), omen_limit=limit)
        with self.assertRaisesRegex(ValueError, "non-unique"):
            self.plan(bow("Unique"))
        self.db.execute("UPDATE item_classes SET name='Other' WHERE class_id='Bows'")
        with self.assertRaises(ValueError):
            self.plan(bow().replace("Bows", "Crossbows"))

    def test_additional_expenses(self):
        from poe2craft.sessions import record_material
        session, _ = start(self.db, self.snapshot, bow(), self.config)
        result = record_material(self.db, session, "Blacksmith's Whetstone", 3, "0.1")
        self.assertEqual(result["remaining"], 1.7)
        for name, quantity in (("Vaal Orb", 1), ("Chaos Orb", 0), ("Divine Orb", -1)):
            with self.assertRaises(ValueError):
                record_material(self.db, session, name, quantity)
        self.assertEqual(len(history(self.db, session)), 1)
        self.assertIsNone(record_material(self.db, session, "Artificer's Orb", 1)["remaining"])

    def test_foreseen_result_is_read_only(self):
        config = dict(self.config, adaptive=True, rates=dict(chaos=1, sinistral_erasure="0.5"), budget=3)
        session, _ = start(self.db, self.snapshot, bow("Rare", "Damage 2\nSpeed"), config)
        original = resume(self.db, session)
        changed = bow("Rare", "Damage 3\nSpeed")
        count = self.db.total_changes
        with self.assertRaises(ValueError):
            observe(self.db, session, changed, forecast=True)
        with self.assertRaises(ValueError):
            observe(self.db, session, changed, "chaos+dextral_erasure", forecast=True)
        action = "chaos+sinistral_erasure"
        prediction = observe(self.db, session, changed, action, forecast=True)
        self.assertIn("Foreseen result only", summary(prediction))
        self.assertEqual(prediction["ledger"]["remaining"], 1.5)
        self.assertEqual(prediction["adaptive"]["repairs_left"], 1)
        self.assertEqual(prediction["adaptive"]["omen_limit"], 0)
        self.assertEqual(self.db.total_changes, count)
        self.assertEqual(resume(self.db, session), original)
        actual = observe(self.db, session, changed, action)
        self.assertEqual(actual["ledger"], prediction["ledger"])
        self.assertEqual(actual["adaptive"], prediction["adaptive"])

    def test_property_session(self):
        session, _ = start(self.db, self.snapshot, bow(), dict(
            self.config, rates=dict(self.config["rates"], whetstone="0.1", artificer="0.25")))
        first = bow().replace("Item Level:", "Quality: +1% (augmented)\n--------\nItem Level:")
        quality = observe(self.db, session, first)
        self.assertEqual(quality["ledger"]["confirmed"], {})
        self.assertIsNone(quality["ledger"]["remaining"])
        self.assertEqual(history(self.db, session)[-1]["delta"]["properties"], {"quality": [None, 1]})
        with self.assertRaises(ValueError):
            confirm_last(self.db, session, "artificer")
        self.assertEqual(confirm_last(self.db, session, "whetstone")["remaining"], 1.9)
        second = first.replace("Item Level:", "Sockets: S\n--------\nItem Level:")
        observe(self.db, session, second, "artificer")
        third = second.replace("Sockets: S", "Sockets: S S")
        observe(self.db, session, third, "artificer")
        result = resume(self.db, session)[2]
        self.assertEqual(result["ledger"]["confirmed"], {"whetstone": 1, "artificer": 2})
        self.assertEqual(result["ledger"]["remaining"], 1.4)
        self.assertIn("Quality 1%   /   Sockets 2", summary(result))
        self.assertEqual(result["item"]["open_slots"], {"prefix": 0, "suffix": 0})
        with self.assertRaises(ValueError):
            observe(self.db, session, third, "artificer")

    def test_property_guards(self):
        first = bow("Rare", "Damage 2").replace("Item Level:", "Quality: +19%\nSockets: S\n--------\nItem Level:")
        session, _ = start(self.db, self.snapshot, first, self.config)
        next_item = first.replace("19%", "20%")
        for changed in (first.replace("19%", "18%"), first.replace("19%", "21%"),
                        next_item.replace("Sockets: S", "Sockets: S S"), next_item.replace("Damage 2", "Damage 3"),
                        next_item.replace("Sockets: S", "Sockets: invalid"), next_item.replace("Quality:", "Quality: +4%\nQuality:")):
            with self.assertRaises(ValueError):
                observe(self.db, session, changed, "whetstone")
        self.assertEqual(len(history(self.db, session)), 1)
        result = observe(self.db, session, next_item, "whetstone")
        self.assertEqual(result["ledger"]["pending"], 1)
        with self.assertRaisesRegex(ValueError, "limit"):
            observe(self.db, session, first.replace("19%", "21%"), "whetstone")

    def test_session(self):
        session, _ = start(self.db, self.snapshot, bow(), self.config)
        magic = bow("Magic", "Damage 8")
        with self.assertRaises(ValueError):
            observe(self.db, session, magic, "exalt")
        observe(self.db, session, magic, "transmute")
        self.assertEqual(resume(self.db, session)[2]["affordable"], ["augment"])
        for text in (magic, bow(level=80)):
            with self.assertRaises(ValueError):
                observe(self.db, session, text)
        result = observe(self.db, session, bow("Magic", "Damage 8\nSpeed"))
        self.assertEqual(result["status"], "complete")
        self.assertIsNone(result["ledger"]["remaining"])
        self.assertEqual(confirm_last(self.db, session, "augment")["remaining"], 0)
        with self.assertRaises(ValueError):
            confirm_last(self.db, session, "augment")
        observe(self.db, session, bow("Magic", "Damage 6\nSpeed"))
        events = history(self.db, session)
        self.assertEqual([e["status"] for e in events], ["start", "confirmed", "confirmed", "unknown"])
        self.assertEqual(events[2]["action"], "augment")
        self.assertEqual(events[3]["delta"]["removed"][0][2], [8])

    @unittest.skipUnless(os.environ.get("POE_TEST_TK"), "Requires a graphical display")
    def test_overlay_copy(self):
        from poe2craft.desktop import Workbench, tk
        root = tk.Tk()
        self.addCleanup(root.destroy)
        ui = Workbench(root, self.db)
        first, _ = start(self.db, self.snapshot, bow(), self.config)
        ui.sessions.set(str(first))
        ui.restore()
        ui.open_overlay()
        root.clipboard_get = lambda: bow(level=65)
        ui.poll()
        self.assertIn("65", ui.overlay.header.cget("text"))
        self.assertEqual(len(history(self.db, first)), 1)
        ui.overlay.save.invoke()
        self.assertNotEqual(first, ui.session)
        root.clipboard_get = lambda: bow("Magic", "Speed", level=65)
        ui.poll()
        self.assertEqual(len(history(self.db, ui.session)), 1)
        ui.overlay.save.invoke()
        ui.poll()
        self.assertEqual(len(history(self.db, ui.session)), 2)
        ui.overlay.close()

    @unittest.skipUnless(os.environ.get("POE_TEST_TK"), "Requires a graphical display")
    def test_workbench(self):
        from poe2craft.desktop import Workbench, tk
        root = tk.Tk()
        self.addCleanup(root.destroy)
        ui = Workbench(root, self.db)
        ui.blank()
        ui.extra_rates = {"greater_haste": "0.5", "dextral_exaltation": "1.5"}
        ui.prices()
        root.update_idletasks()
        popup = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
        self.assertLessEqual(popup.winfo_reqwidth(), 890)
        self.assertLessEqual(popup.winfo_reqheight(), 650)
        next(w for w in popup.winfo_children() if w.winfo_class() == "TButton").invoke()
        self.assertEqual(ui.extra_rates, {"greater_haste": "0.5", "dextral_exaltation": "1.5"})
        ui.mod.current(list(ui.mods).index("Speed"))
        ui.add()
        ui.preview()
        ui.fields["Fresh"].insert(0, "0.5")
        ui.essences["battle"].set(True)
        ui.omens["dextral_exaltation"].set(True)
        ui.omen_limit.set(2)
        ui.begin()
        self.assertIn("Adaptive plan", ui.output.get("1.0", "end"))
        ui.watch.set(True)
        ui.action.set("transmute")
        ui.forecast()
        self.assertFalse(ui.watch.get())
        forecast = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
        field = next(w for w in forecast.winfo_children() if w.winfo_class() == "Frame").winfo_children()
        editor = next(w for w in field if w.winfo_class() == "Text")
        editor.delete("1.0", "end")
        editor.insert("1.0", bow("Magic", "Speed"))
        next(w for w in forecast.winfo_children() if w.winfo_class() == "TButton").invoke()
        self.assertIn("Foreseen result only", ui.output.get("1.0", "end"))
        self.assertEqual(len(history(self.db, ui.session)), 1)
        ui.action.set("Infer")
        ui.adaptive.set(False)
        ui.omen_limit.set(1)
        ui.essences["battle"].set(False)
        ui.fields["Fresh"].delete(0, "end")
        ui.omens["dextral_exaltation"].set(False)
        ui.watch.set(True)
        root.clipboard_clear()
        root.clipboard_append(bow("Magic", "Speed"))
        root.update()
        ui.poll()
        self.assertIn("Required goals met", ui.output.get("1.0", "end"))
        ui.log()
        self.assertIn("inferred transmute", ui.output.get("1.0", "end"))
        ui.restore()
        self.assertFalse(ui.watch.get())
        self.assertTrue(ui.omens["dextral_exaltation"].get())
        self.assertTrue(ui.essences["battle"].get())
        self.assertEqual(ui.omen_limit.get(), 2)
        self.assertTrue(ui.adaptive.get())
        self.assertEqual(ui.fields["Fresh"].get(), "0.5")
        self.assertIn("Required goals met", ui.output.get("1.0", "end"))
        ui.replace(bow("Rare", "Damage 2\nSpeed"))
        ui.begin()
        ui.action.set("chaos")
        ui.record(unchanged_chaos=True)
        self.assertEqual(ui.action.get(), "Infer")
        self.assertEqual(history(self.db, ui.session)[-1]["action"], "chaos")


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT to the reference export")
class ExportBowTests(unittest.TestCase):
    def test_two_exalts_against_raw_weights(self):
        source = Path(os.environ["POE_CRAFT_OUT"])
        examples = Path(__file__).resolve().parents[1] / "examples"
        with open_catalog(":memory:") as db:
            snapshot = import_reference(db, source)
            report = advise(db, snapshot, (examples / "bow.txt").read_text(),
                            **json.loads((examples / "bow.json").read_text()))
        self.assertEqual(report["minimum_ilvl"], 81)
        weights = Counter()
        for m in json.loads((source / "mods.json").read_bytes())["normal"]:
            if "Bows" not in m["itemClasses"] or m.get("reqDefence"):
                continue
            families = set(m["families"]) | {m["group"]}
            if families & {"LocalPhysicalDamagePercent", "IncreasedAttackSpeed"}:
                continue
            for t in m["tiers"]:
                if t["ilvl"] <= 82:
                    weight = t.get("weightByClass", {}).get("Bows", t["weight"])
                    weights["all"] += weight
                    for group, tier in (("PhysicalDamage", 2), ("IncreaseSocketedGemLevel", 1)):
                        if group in families:
                            weights[group] += weight
                        if m["group"] == group and t["t"] <= tier:
                            weights[group + "_hit"] += weight
        total = weights["all"]
        physical, skills = "PhysicalDamage", "IncreaseSocketedGemLevel"
        expected = sum(weights[a + "_hit"] / total * weights[b + "_hit"] / (total - weights[a])
                       for a, b in ((physical, skills), (skills, physical)))
        plan = next(s for s in report["strategies"] if len(s["plan"]) == 2)
        self.assertAlmostEqual(plan["probability"], expected, places=14)
