"""Integration audit of every available bow, using raw weights independently."""

from fractions import Fraction
import json
import os
from pathlib import Path
import unittest

from poe2craft.advisor import advise
from poe2craft.analysis import analyze_item
from poe2craft.bow_special import AUGMENTS, special_effects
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


from poe2craft.currency import FINISHING, INFINITE, coverage


class CurrencyNames(unittest.TestCase):
    def test_coverage(self):
        rows = list(catalog())
        self.assertEqual(len({r["name"] for r in rows}), len(rows))
        names = {r["name"] for r in rows}
        self.assertEqual(len(names), 367)
        self.assertEqual(sum(r["mode"] == "adaptive repair and preview" for r in rows), 12)
        self.assertEqual(sum(r["source"] == "RePoE" for r in rows), 9)
        self.assertTrue({"Greater Iron Rune", "Soul Core of Zalatl", "Omen of Putrefaction"} <= names)
        self.assertNotIn("Omen of Corruption", names)
        self.assertEqual(sum(r["mode"].startswith("directional") for r in rows), 10)
        self.assertEqual(sum(r["mode"] == "omen preview" for r in rows), 1)
        self.assertEqual(sum(r["mode"] == "first action and preview" for r in rows), 9)
        self.assertFalse(any("vaal" in r["name"].lower() for r in rows))
        self.assertEqual({r["action"] for r in rows if r["action"]}, set(TRACKABLE) | set(FINISHING) | set(INFINITE) | {"essence_abyss", "wisdom"})
        self.assertEqual(coverage()["planner"], 68)
        self.assertEqual(coverage()["manual_only"], 180)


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

    def test_homogenising_omens(self):
        tags = {m["id"]: set(m["tags"]) for m in self.mods}
        for item, orb, omen in ((MAGIC, "regal", "homogenising_coronation"),
                                (RARE, "exalt", "homogenising_exaltation")):
            current = analyze_item(self.db, self.snapshot, item)
            active = set().union(*(tags[e["matches"][0]["mod_id"]] for e in current["explicit"]))
            for grade in ("", "greater_", "perfect_"):
                ordinary = self.view(item, grade + orb)["outcomes"]
                eligible = [r for r in ordinary if tags[r["mod_id"]] & active]
                total = sum(r["probability"] for r in eligible)
                self.assertLess(total, 1)
                result = self.view(item, grade + orb + "+" + omen)
                self.assertEqual(result["existing_tags"], sorted(active))
                self.assertEqual(len(result["outcomes"]), len(eligible))
                for row, expected in zip(result["outcomes"], eligible):
                    self.assertEqual(row["mod_id"], expected["mod_id"])
                    self.assertAlmostEqual(row["probability"], expected["probability"] / total)

    def test_double_add_and_remove(self):
        for orb in ("exalt", "greater_exalt", "perfect_exalt"):
            view = self.view(RARE, orb + "+greater_exaltation")
            self.assertAlmostEqual(sum(r["probability"] for r in view["outcomes"]), 2)
            self.assertTrue(all(0 <= r["probability"] <= 1 for r in view["outcomes"]))
        pairs = self.view(FOUR, "annul+greater_annulment")["pairs"]
        self.assertEqual(len(pairs), 6)
        self.assertAlmostEqual(sum(p["probability"] for p in pairs), 1)
        fixed = FOUR.replace("175% increased Physical Damage", "175% increased Physical Damage (fractured)")
        self.assertEqual(len(self.view(fixed, "annul+greater_annulment")["pairs"]), 3)
        config = dict(goals=[dict(mod="AdditionalArrows", tier=1)], budget=6,
                      rates=dict(annul=1, greater_annulment=1, greater_exaltation=1))
        session, _ = start(self.db, self.snapshot, RARE, config)
        with self.assertRaises(ValueError):
            observe(self.db, session, FOUR.split("{ Suffix Modifier }")[0], "exalt+greater_exaltation")
        observe(self.db, session, FOUR, "exalt+greater_exaltation")
        result = observe(self.db, session, RARE, "annul+greater_annulment")
        self.assertEqual(result["ledger"]["remaining"], 2)
        self.assertEqual(result["ledger"]["confirmed"],
                         dict(exalt=1, annul=1, greater_exaltation=1, greater_annulment=1))

    def test_whittling(self):
        from poe2craft.catalog import normal_pool
        levels = {(r["mod_id"], r["tier"]): r["min_item_level"]
                  for r in normal_pool(self.db, self.snapshot, "Dualstring Bow", 82)}
        ordinary = self.view(FOUR, "chaos")["branches"]
        def level(branch):
            m = branch["selected"]
            return levels[m["mod_id"], m["tier"]]
        lowest = min(map(level, ordinary))
        for orb in ("chaos", "greater_chaos", "perfect_chaos"):
            view = self.view(FOUR, orb + "+whittling")
            self.assertEqual({level(b) for b in view["branches"]}, {lowest})
            self.assertEqual(len(view["branches"]), sum(level(b) == lowest for b in ordinary))
            self.assertAlmostEqual(sum(b["probability"] for b in view["branches"]), 1)
        with self.assertRaises(ValueError):
            self.view(FOUR, "chaos+whittling", "suffix")

    def test_separate_pools(self):
        sockets = special_effects(self.db, self.snapshot, "socketable")
        self.assertEqual(len(sockets), 95)
        self.assertEqual({r["name"] for r in sockets}, AUGMENTS)
        self.assertEqual(len(special_effects(self.db, self.snapshot, "desecrated")), 17)
        self.assertNotIn("Aldur's Legacy", AUGMENTS)
        self.assertEqual(next(r["text"] for r in sockets if r["name"] == "Perfect Iron Rune"),
                         "20% increased Physical Damage")

    def test_jawbone_bounds_and_omens(self):
        gnawed = self.view(RARE, "gnawed_jawbone")
        self.assertEqual(gnawed["special_candidates"], [])
        self.assertTrue(gnawed["ordinary_candidates"])
        view = self.view(RARE, "ancient_jawbone+sinistral_necromancy")
        self.assertEqual(view["minimum_mod_level"], 40)
        self.assertTrue(view["special_candidates"])
        self.assertTrue(all(r["affix"] == "prefix" for r in view["special_candidates"] + view["ordinary_candidates"]))
        for omen, tag in (("the_liege", "amanamu_mod"), ("the_sovereign", "ulaman_mod"),
                          ("the_blackblooded", "kurgal_mod")):
            view = self.view(RARE, "preserved_jawbone+" + omen)
            self.assertTrue(view["special_candidates"])
            for row in view["special_candidates"]:
                self.assertIn(tag, row["tags"])
                self.assertNotIn("IncreasedAttackSpeed", row["families"])
                self.assertNotIn("probability", row)
        with self.assertRaises(ValueError):
            self.view(MAGIC, "ancient_jawbone")

    def test_socket_confirmation(self):
        config = dict(goals=[dict(mod="AdditionalArrows", tier=1)], budget=2,
                      rates={"Perfect Iron Rune": "0.5", "Soul Core of Atmohua": 1})
        session, _ = start(self.db, self.snapshot, RARE, config)
        first = RARE + "--------\n20% increased Physical Damage (rune)"
        both = first + "\nConvert 20% of Requirements to Strength (rune)"
        for invalid in (both, first.replace("20%", "99%"), first.replace("(rune)", "(implicit)")):
            with self.assertRaises(ValueError):
                observe(self.db, session, invalid, "socket")
        result = observe(self.db, session, first, "socket")
        self.assertEqual(result["ledger"]["confirmed"], {"Perfect Iron Rune": 1})
        self.assertEqual(result["ledger"]["remaining"], 1.5)
        self.assertEqual(result["item"]["open_slots"], {"prefix": 2, "suffix": 2})
        pending = observe(self.db, session, both)
        self.assertEqual(pending["ledger"]["pending"], 1)
        result = confirm_last(self.db, session, "socket")
        self.assertEqual(result["confirmed"], {"Perfect Iron Rune": 1, "Soul Core of Atmohua": 1})
        self.assertEqual(result["remaining"], 0.5)
        with self.assertRaises(ValueError):
            observe(self.db, session, first, "socket")

    def test_alchemy_omens(self):
        for side in ("prefix", "suffix"):
            for text in (NORMAL, MAGIC):
                view = self.view(text, "alchemy", side)
                self.assertEqual(view["required_count"], 3)
                for affix in ("prefix", "suffix"):
                    count = sum(r["probability"] for r in view["outcomes"] if r["affix"] == affix)
                    self.assertAlmostEqual(count, 3 if side == affix else 1)
        config = dict(goals=[dict(mod="IncreasedAttackSpeed")], budget=4,
                      rates=dict(alchemy=1, sinistral_alchemy="0.5"))
        session, _ = start(self.db, self.snapshot, NORMAL, config)
        prefixes = FOUR.split("{ Suffix Modifier }")[0] + "{ Prefix Modifier (Tier: 4) }\n+300 to Accuracy Rating"
        for item, action in ((FOUR, "alchemy+sinistral_alchemy"), (prefixes, "alchemy+dextral_alchemy")):
            with self.assertRaisesRegex(ValueError, "does not match"):
                observe(self.db, session, item, action)
        result = observe(self.db, session, prefixes, "alchemy+sinistral_alchemy")
        self.assertEqual(result["ledger"]["confirmed"], dict(alchemy=1, sinistral_alchemy=1))
        self.assertEqual(result["ledger"]["remaining"], 2.5)

    def test_blessed_implicit_only(self):
        action = "divine+the_blessed"
        for base in ("Warden Bow", "Runeforged Warden Bow", "Protector Bow", "Guardian Bow"):
            item = RARE.replace("Dualstring Bow", base) + "--------\n25(25-35)% chance to Chain an additional time (implicit)"
            view = self.view(item, action)
            self.assertEqual(view["implicit_ranges"][0]["ranges"], [[25, 35]])
            config = dict(goals=[dict(mod="AdditionalArrows", tier=1)], budget=5,
                          rates=dict(divine=2, the_blessed=1))
            session, _ = start(self.db, self.snapshot, item, config)
            for changed in (item.replace("25(", "36("), item.replace("25(25-35)", "25"),
                            item.replace("25(", "30(") + "\n20% increased Physical Damage (rune)"):
                with self.assertRaises(ValueError):
                    observe(self.db, session, changed, action)
            new = item.replace("25(", "35(")
            with self.assertRaises(ValueError):
                observe(self.db, session, new, "divine")
            observe(self.db, session, new)
            result = confirm_last(self.db, session, action)
            self.assertEqual(result["confirmed"], {"divine": 1, "the_blessed": 1})
            self.assertEqual(result["remaining"], 2)
        with self.assertRaises(ValueError):
            self.view(RARE, action)

    def test_additional_previews(self):
        unidentified = NORMAL.replace("Normal", "Magic") + "\n--------\nUnidentified"
        self.assertIn("Identify", self.view(unidentified, "wisdom")["model"])
        with self.assertRaises(ValueError):
            self.view(MAGIC, "wisdom")
        for code in INFINITE:
            self.assertIn("Dexterity", self.view(MAGIC, code)["model"])
            with self.assertRaises(ValueError):
                self.view(RARE, code)
        for bone in ("ancient", "gnawed", "preserved"):
            code = bone + "_jawbone+putrefaction"
            self.assertIn("CORRUPTS", self.view(RARE, code)["model"])
            with self.assertRaises(ValueError):
                self.view(MAGIC, code)
        self.assertIn("unconfirmed", self.view(RARE, "essence_abyss")["model"])

    def test_rune_grades(self):
        for amount, name in [(14, "Lesser Iron Rune"), (16, "Iron Rune"), (18, "Greater Iron Rune")]:
            config = dict(goals=[dict(mod="AdditionalArrows", tier=1)], budget=2, rates={name: 1})
            session, _ = start(self.db, self.snapshot, RARE, config)
            text = RARE + f"--------\n{amount}% increased Physical Damage (rune)"
            self.assertEqual(observe(self.db, session, text, "socket")["ledger"]["confirmed"], {name: 1})

    def test_finishing(self):
        for code in FINISHING:
            with self.assertRaises(ValueError):
                self.view(RARE, code, "prefix")
        with self.assertRaises(ValueError):
            self.view(NORMAL, "divine+sanctification")
        self.assertEqual(self.view(RARE, "divine+sanctification")["costs"],
                         ["Omen of Sanctification", "Divine Orb"])
        with self.assertRaises(ValueError):
            self.view(RARE, "extraction")
        socketed = RARE + "\n--------\n20% increased Physical Damage (rune)"
        self.assertIn("DESTROYS", self.view(socketed, "extraction")["model"])
        self.assertIn("Original unchanged", self.view(NORMAL, "mirror")["model"])

    def test_quality_and_sockets(self):
        text = NORMAL.replace("Item Level:", "Quality: +20%\nSockets: S S\n--------\nItem Level:")
        for action in ("whetstone", "artificer"):
            with self.assertRaisesRegex(ValueError, "limit"):
                self.view(text, action)
        warbow = text.replace("Dualstring Bow", "Warbow")
        self.assertEqual(self.view(warbow, "whetstone")["projected"], 21)
        with self.assertRaisesRegex(ValueError, "limit"):
            self.view(warbow.replace("+20%", "+40%"), "whetstone")
        with self.assertRaises(ValueError):
            self.view(NORMAL + "\n--------\n20% increased Physical Damage (rune)", "artificer")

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
