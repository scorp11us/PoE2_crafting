"""Marked copies, confirmed Jawbone use, ordinary pool isolation and Omen of Light."""

import json
import os
from pathlib import Path
import unittest

from poe2craft.advisor import advise
from poe2craft.analysis import analyze_item
from poe2craft.bow_special import special_effects
from poe2craft.currency import preview
from poe2craft.database import open_catalog
from poe2craft.reference import import_reference
from poe2craft.sessions import confirm_last, history, observe, resume, start
from tests.test_bows import RARE

CHAIN = "Projectiles have 30% chance to Chain an additional time from terrain"
REVEALED = RARE + "--------\n" + CHAIN + " (desecrated)"
CONFIG = dict(goals=[dict(mod="AdditionalArrows", tier=1)], adaptive=True,
              rates=dict(preserved_jawbone=1, the_blackblooded="0.5", annul=1, light="0.25"),
              budget=4, omens=["light"], omen_limit=2)


@unittest.skipUnless(os.environ.get("POE_CRAFT_OUT"), "Set POE_CRAFT_OUT")
class DesecrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = cls.enterClassContext(open_catalog(":memory:"))
        cls.snapshot = import_reference(cls.db, Path(os.environ["POE_CRAFT_OUT"]), bow_profile="1.0")
        cls.rows = special_effects(cls.db, cls.snapshot, "desecrated")

    @unittest.skipUnless(os.environ.get("REPOE_DATA"), "Set REPOE_DATA")
    def test_bow_links(self):
        data = Path(os.environ["REPOE_DATA"])
        items = json.loads((data / "base_items.json").read_bytes())
        tags = next(x["tags"] for x in items.values() if x["name"] == "Dualstring Bow")
        mods = json.loads((data / "mods.json").read_bytes())
        active = [r for r in mods.values() if r["domain"] == "desecrated" and
                  next((w["weight"] for w in r["spawn_weights"] if w["tag"] in tags), 0)]
        self.assertEqual(len(active), len(self.rows))
        for row in self.rows:
            source, = [r for r in active if r["groups"] == row["families"] and r["name"] == row["name"]]
            self.assertEqual(source["generation_type"], row["affix"])
            self.assertEqual(source["required_level"], row["mod_level"])
            self.assertEqual([[v["min"], v["max"]] for v in source["stats"]], row["ranges"])
            self.assertEqual(set(row["tags"]) & {"ulaman_mod", "kurgal_mod", "amanamu_mod"},
                             set(source["implicit_tags"]) & {"ulaman_mod", "kurgal_mod", "amanamu_mod"})

    def test_every_special_effect(self):
        bare = RARE.split("{ Prefix")[0]
        self.assertEqual(len(self.rows), 17)
        for row in self.rows:
            with self.subTest(mod=row["mod_id"]):
                text = row["template"].format(*(r[0] for r in row["ranges"]))
                header = f'{{ Desecrated {row["affix"].title()} Modifier "{row["name"]}" (Tier: 1) }}'
                item = analyze_item(self.db, self.snapshot, bare + header + "\n" + text)
                self.assertEqual(item["issues"], [])
                self.assertEqual(item["explicit"][0]["matches"][0]["mod_id"], row["mod_id"])
                self.assertEqual(item["open_slots"][row["affix"]], 2)

    def test_jawbone_and_light(self):
        session, _ = start(self.db, self.snapshot, RARE, CONFIG)
        for wrong in ("exalt", "gnawed_jawbone", "preserved_jawbone+the_liege",
                      "preserved_jawbone+dextral_necromancy"):
            with self.assertRaises(ValueError):
                observe(self.db, session, REVEALED, wrong)
        self.assertEqual(len(history(self.db, session)), 1)
        pending = observe(self.db, session, REVEALED)
        self.assertIsNone(pending["ledger"]["remaining"])
        confirm_last(self.db, session, "preserved_jawbone+the_blackblooded")
        report = resume(self.db, session)[2]
        self.assertEqual(report["ledger"]["remaining"], 2.5)
        self.assertEqual(report["adaptive"]["omen_limit"], 1)
        self.assertIn("annul+light", {a["first"] for a in report["adaptive"]["alternatives"]})
        for action in ("exalt", "chaos", "perfect_chaos", "divine"):
            view = preview(self.db, self.snapshot, REVEALED, action)
            for outcome in view["outcomes"] + [r for b in view["branches"] for r in b["replacement"]]:
                self.assertFalse(outcome["mod_id"].startswith("desecrated:"))
        with self.assertRaises(ValueError):
            preview(self.db, self.snapshot, REVEALED, "ancient_jawbone")
        done = observe(self.db, session, RARE, "annul+light")
        self.assertEqual(done["ledger"]["confirmed"], dict(preserved_jawbone=1, the_blackblooded=1, annul=1, light=1))
        self.assertEqual(done["ledger"]["remaining"], 1.25)
        self.assertEqual(done["adaptive"]["repairs_left"], 1)

    def test_ordinary_reveal_and_echoes(self):
        session, _ = start(self.db, self.snapshot, RARE, CONFIG)
        result = RARE + "{ Desecrated Prefix Modifier (Tier: 4) }\n+300 to Accuracy Rating"
        with self.assertRaises(ValueError):
            observe(self.db, session, result, "exalt")
        report = observe(self.db, session, result, "preserved_jawbone+abyssal_echoes")
        self.assertEqual(report["ledger"]["confirmed"], dict(preserved_jawbone=1, abyssal_echoes=1))
        self.assertIsNone(report["ledger"]["remaining"])
        change = result.replace("Desecrated ", "")
        with self.assertRaises(ValueError):
            observe(self.db, session, change, "divine")
        self.assertEqual(len(preview(self.db, self.snapshot, result, "annul+light")["branches"]), 1)

    def test_reject_unmarked_or_conflicting_effects(self):
        with self.assertRaises(ValueError):
            advise(self.db, self.snapshot, REVEALED.replace(" (desecrated)", ""), **CONFIG)
        with self.assertRaises(ValueError):
            advise(self.db, self.snapshot, REVEALED + "\n" + CHAIN + " (desecrated)", **CONFIG)
        with self.assertRaises(ValueError):
            preview(self.db, self.snapshot, RARE, "annul+light")
