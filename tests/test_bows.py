"""Integration audit of every available bow, using raw weights independently."""

from fractions import Fraction
import json
import os
from pathlib import Path
import unittest

from poe2craft.advisor import advise
from poe2craft.analysis import analyze_item
from poe2craft.bows import overview, ROOT
from poe2craft.currency import catalog, preview, TRACKABLE, effects
from poe2craft.database import open_catalog
from poe2craft.reference import import_reference
from poe2craft.sessions import start, observe, ledger, confirm_last

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
RARE = (EXAMPLES / "bow.txt").read_text()
NORMAL = "Item Class: Bows\nRarity: Normal\nDualstring Bow\n--------\nItem Level: 82"
MAGIC = NORMAL.replace("Normal", "Magic") + "\n--------\n175% increased Physical Damage"
FOUR = RARE + "\n{ Prefix Modifier (Tier: 1) }\nAdds 30 to 50 Physical Damage\n{ Suffix Modifier }\n+4 to Level of all Projectile Skills"


class CurrencyNames(unittest.TestCase):
    def test_coverage(self):
        rows = list(catalog())
        self.assertEqual(len({r["name"] for r in rows}), len(rows))
        self.assertFalse(any("vaal" in r["name"].lower() for r in rows))
        self.assertEqual({r["action"] for r in rows if r["action"]}, set(TRACKABLE))


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT")
class BowAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = cls.enterClassContext(open_catalog(":memory:"))
        source = Path(os.environ["POE_CRAFT_OUT"])
        cls.snapshot = import_reference(cls.db, source)
        cls.mods = json.loads((source / "mods.json").read_bytes())["normal"]

    def view(self, text, action, side=None):
        return preview(self.db, self.snapshot, text, action, side)

    def test_all_bases_raw_distributions(self):
        for level in (1, 44, 70, 82):
            bows = list(overview(self.db, self.snapshot, level))
            self.assertEqual(len(bows), 36)
            for grade, floor in (("", 0), ("greater_", 44), ("perfect_", 70)):
                if level < floor:
                    continue
                weights = {}
                for mod in self.mods:
                    if "Bows" not in mod["itemClasses"] or mod.get("reqDefence"):
                        continue
                    for t in mod["tiers"]:
                        w = t.get("weightByClass", {}).get("Bows", t["weight"])
                        if floor <= t["ilvl"] <= level and w != 0:
                            weights[mod["id"], t["t"]] = w
                total = sum(weights.values())
                for b in bows:
                    text = NORMAL.replace("Dualstring Bow", b["base_id"]).replace("Level: 82", f"Level: {level}")
                    result = self.view(text, grade + "transmute")["outcomes"]
                    actual = {(r["mod_id"], r["tier"]): r["probability"] for r in result}
                    self.assertEqual(weights.keys(), actual.keys())
                    self.assertAlmostEqual(sum(actual.values()), 1, places=13)
                    for key, w in weights.items():
                        self.assertLess(abs(Fraction(actual[key]) - Fraction(w, total)), Fraction(1, 10**14))

    def test_export_discrepancies(self):
        text = RARE + "\n{ Suffix Modifier }\nBow Attacks have +180% Surpassing chance to fire an additional Projectile"
        report = advise(self.db, self.snapshot, text, [dict(mod="AdditionalArrows", tier=1)])
        self.assertEqual(report["status"], "complete")
        report = advise(self.db, self.snapshot, RARE.replace("Dualstring Bow", "Artillery Bow"),
                        [dict(mod="CriticalStrikeChanceIncrease")])
        self.assertEqual(len(report["warnings"]), 2)

    def test_shortbow_variants(self):
        text = NORMAL.replace("Dualstring Bow", "Runeforged Shortbow")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            analyze_item(self.db, self.snapshot, text)
        text += "\n--------\nProjectiles have 50% chance for an additional Projectile when Forking (implicit)"
        self.assertEqual(analyze_item(self.db, self.snapshot, text)["base_id"], ROOT + "Verisium2b")

    def test_graded_rolls_and_omens(self):
        for key, text in (("transmute", NORMAL), ("augment", MAGIC), ("regal", MAGIC), ("exalt", RARE)):
            sizes = []
            for grade in ("", "greater_", "perfect_"):
                rows = self.view(text, grade + key)["outcomes"]
                sizes.append(len(rows))
                self.assertAlmostEqual(sum(r["probability"] for r in rows), 1)
            self.assertGreater(sizes[0], sizes[1])
            self.assertGreater(sizes[1], sizes[2])
        rows = self.view(RARE, "perfect_exalt", "suffix")["outcomes"]
        self.assertEqual({r["affix"] for r in rows}, {"suffix"})
        with self.assertRaises(ValueError):
            self.view(NORMAL, "transmute", "prefix")

    def test_omen_plans_match_single_roll_preview(self):
        for text, orb, omen in ((MAGIC, "regal", "coronation"), (RARE, "exalt", "exaltation")):
            for side, direction, mod in (("prefix", "sinistral", "PhysicalDamage"),
                                         ("suffix", "dextral", "IncreaseSocketedGemLevel")):
                key = direction + "_" + omen
                report = advise(self.db, self.snapshot, text, [dict(mod=mod, tier=1)],
                                grade="compare", omens=[key])
                for grade in ("", "greater_", "perfect_"):
                    code = grade + orb + "+" + key
                    route, = [s for s in report["strategies"] if s["plan"] == [code]]
                    rows = self.view(text, grade + orb, side)["outcomes"]
                    ids = report["goals"][0]["ids"]
                    p = sum(r["probability"] for r in rows if r["tier"] == 1 and r["mod_id"] in ids)
                    self.assertAlmostEqual(route["probability"], p, places=14)
                self.assertTrue(all(sum("+" in a for a in s["plan"]) <= 1
                                    for s in report["strategies"]))

    def test_advisor_and_session(self):
        config = dict(goals=[dict(mod="IncreaseSocketedGemLevel", tier=1)],
                      grade="compare", rates={"perfect_exalt": 8})
        session, report = start(self.db, self.snapshot, RARE, config)
        for key in ("exalt", "greater_exalt", "perfect_exalt"):
            strategy = next(s for s in report["strategies"] if s["plan"] == [key])
            outcomes = self.view(RARE, key)["outcomes"]
            target = next(r for r in outcomes if "projectile_skills" in r["mod_id"] and r["tier"] == 1)
            self.assertAlmostEqual(strategy["probability"], target["probability"])
        observe(self.db, session, RARE + "\n{ Suffix Modifier }\n+4 to Level of all Projectile Skills")
        self.assertEqual(confirm_last(self.db, session, "perfect_exalt")["known_exalt"], 8)
        observe(self.db, session, RARE, "annul")
        self.assertEqual(ledger(self.db, session)["confirmed"]["annul"], 1)

    def test_essence_groups(self):
        if not (Path(os.environ["POE_CRAFT_OUT"]) / "extras.json").exists():
            self.skipTest("No optional extras file")
        rows = effects(self.db, self.snapshot, RARE)
        self.assertEqual(len({r["name"] for r in rows}), 37)
        haste = next(r for r in rows if r["name"] == "Greater Essence of Haste")
        self.assertTrue(haste["group_present"])
        self.assertEqual(haste["ranges"], [[14, 25]])
        self.assertEqual({r["affix"] for r in rows if r["name"] == "Essence of the Abyss"},
                         {"prefix", "suffix"})

    def test_special_currency(self):
        for text in (NORMAL, MAGIC):
            rolls = self.view(text, "alchemy")["outcomes"]
            self.assertAlmostEqual(sum(t["probability"] for t in rolls), 4)
        self.assertEqual(len(self.view(FOUR, "divine")["ranges"]), 4)
        branches = self.view(FOUR, "fracture")["branches"]
        self.assertEqual([b["probability"] for b in branches], [0.25]*4)
        with self.assertRaises(ValueError):
            self.view(RARE, "fracture")
        fixed = FOUR.replace("175% increased Physical Damage", "175% increased Physical Damage (fractured)")
        for action in ("annul", "chaos", "greater_chaos", "perfect_chaos"):
            view = self.view(fixed, action)
            self.assertEqual(len(view["branches"]), 3)
            for b in view["branches"]:
                self.assertNotEqual(b["selected"]["group"], "LocalPhysicalDamagePercent")
                if action != "annul":
                    self.assertAlmostEqual(sum(r["probability"] for r in b["replacement"]), 1)
