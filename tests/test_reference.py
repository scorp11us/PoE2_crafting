"""Optional integration check against a local, user-provided reference export."""

import json
import os
import unittest
from fractions import Fraction
from pathlib import Path

from poe2craft.analysis import analyze_item
from poe2craft.catalog import normal_pool, snapshot_info
from poe2craft.database import open_catalog
from poe2craft.probability import odds, simulate
from poe2craft.reference import import_reference
from poe2craft.trade import trade_filters


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT for local data checks")
class CrossbowTests(unittest.TestCase):
    def test_weapon_examples_keep_same_crafting_pool(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        with open_catalog(":memory:") as db:
            snapshot = import_reference(db, Path(os.environ["POE_CRAFT_OUT"]))
            partial, full = [analyze_item(db, snapshot, (examples / file).read_text(encoding="utf-8"))
                             for file in ("flexed-crossbow.txt", "weapon-crossbow.txt")]
            self.assertTrue(partial["weapon"]["issues"])
            self.assertIsNone(partial["weapon"]["physical_dps"])
            self.assertEqual(full["weapon"]["issues"], [])
            self.assertEqual(full["weapon"]["physical_dps"], 582.12)
            self.assertEqual(full["weapon"]["estimated_physical_dps_at_20_quality"], 635.04)
            self.assertEqual(full["operation_preview"], partial["operation_preview"])
            text = (examples / "weapon-crossbow.txt").read_text(encoding="utf-8")
            comparison = trade_filters(db, snapshot, text, league="Standard", weapon_mode="upgrade")
            self.assertEqual(comparison["weapon_filters"][0]["minimum"], 582.12)

    def test_three_exalts_against_enumerated_raw_export(self):
        # Independent check for this specific copied item. Sum paths directly
        # from raw JSON without the catalog, sampler or shared filtering code.
        mods = json.loads((Path(os.environ["POE_CRAFT_OUT"]) / "mods.json").read_bytes())
        blocked = {"LocalPhysicalDamagePercent", "LocalIncreasedPhysicalDamagePercentAndAccuracyRating",
                   "IncreasedAttackSpeed"}
        pool = []
        for mod in mods["normal"]:
            families = set(mod["families"]) | {mod["group"]}
            if "Crossbows" not in mod["itemClasses"] or mod.get("reqDefence") or families & blocked:
                continue
            for tier in mod["tiers"]:
                weight = tier.get("weightByClass", {}).get("Crossbows", tier["weight"])
                if tier["ilvl"] <= 82 and weight != 0:
                    self.assertIsNotNone(weight)
                    pool.append((mod["affix"], families, weight, tier["name"] == "of the Sniper"))

        def exact(rows, free):
            total = sum(row[2] for row in rows)
            chance = Fraction(sum(row[2] for row in rows if row[3]), total)
            if sum(free.values()) > 1:
                for side, families, weight, hit in rows:
                    if hit:
                        continue
                    after = free.copy()
                    after[side] -= 1
                    rest = [r for r in rows if after[r[0]] and not r[1] & families]
                    chance += Fraction(weight, total) * exact(rest, after)
            return chance

        expected = float(exact(pool, {"prefix": 1, "suffix": 2}))
        sample = Path(__file__).resolve().parents[1] / "examples" / "flexed-crossbow.txt"
        text = sample.read_text(encoding="utf-8")
        with open_catalog(":memory:") as db:
            snapshot = import_reference(db, Path(os.environ["POE_CRAFT_OUT"]))
            target = {"mod": "IncreaseSocketedGemLevel", "tier": 1}
            result = odds(db, snapshot, text, "exalt", **target)
            self.assertEqual(result["total_weight"], sum(r[2] for r in pool))
            self.assertEqual(result["selected_weight"], sum(r[2] for r in pool if r[3]))
            trials = 100000
            sim = simulate(db, snapshot, text, ["exalt"] * 3, trials=trials, seed=42, **target)
            self.assertEqual(sim["stalled"], 0)
            self.assertAlmostEqual(sim["probability"], expected,
                                   delta=5 * (expected * (1 - expected) / trials) ** 0.5)

    def test_example_with_imported_tiers(self):
        sample = Path(__file__).resolve().parents[1] / "examples" / "flexed-crossbow.txt"
        with open_catalog(":memory:") as db:
            snapshot = import_reference(db, Path(os.environ["POE_CRAFT_OUT"]))
            result = analyze_item(db, snapshot, sample.read_text(encoding="utf-8"))
            self.assertEqual(result["issues"], [])
            self.assertEqual(result["open_slots"], {"prefix": 1, "suffix": 2})
            self.assertEqual(len(result["explicit"]), 3)
            self.assertEqual(result["operation_preview"][0]["currency"], "Exalted Orb")

    def test_reference_crossbow(self):
        folder = Path(os.environ["POE_CRAFT_OUT"])
        mods = json.loads((folder / "mods.json").read_bytes())["normal"]
        bases = json.loads((folder / "bases.json").read_bytes())
        crossbow = next(b for b in bases["Crossbows"]["bases"] if b["name"] == "Flexed Crossbow")
        with open_catalog(":memory:") as db:
            snapshot = import_reference(db, folder)
            self.assertEqual(import_reference(db, folder), snapshot)
            info = snapshot_info(db)
            raw = {b["metadata"] for c in bases.values() for b in c["bases"]}
            stored = {r[0] for r in db.execute("SELECT base_id FROM bases WHERE snapshot_id=?", (snapshot,))}
            self.assertTrue(raw <= stored)
            self.assertEqual(info["bases"], len(stored))
            self.assertEqual({key.split("/")[-1] for key in stored - raw},
                             {"FourBowVerisium2b", "FourBow10Endgame", "FourBow12Endgame"})
            self.assertEqual(info["tiers"], sum(len(m["tiers"]) for m in mods))
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            for level in (1, 81, 82, 83):
                with self.subTest(level=level):
                    expected = {}
                    for mod in mods:
                        if "Crossbows" not in mod["itemClasses"] or mod.get("reqDefence"):
                            continue
                        for tier in mod["tiers"]:
                            weight = tier.get("weightByClass", {}).get("Crossbows", tier["weight"])
                            if tier["ilvl"] <= level and weight != 0:
                                expected[mod["id"], tier["t"]] = (weight, tier["v"])
                    actual = normal_pool(db, snapshot, crossbow["metadata"], level)
                    self.assertEqual(len(expected), len(actual))
                    self.assertEqual(expected, {
                        (row["mod_id"], row["tier"]): (row["weight"], row["ranges"])
                        for row in actual
                    })
