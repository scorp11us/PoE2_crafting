"""Synthetic equipment examples exercise the parser independently of the download."""

import json
from pathlib import Path
import tempfile
import unittest

from poe2craft.analysis import analyze_item
from poe2craft.database import open_catalog
from poe2craft.items import parse_item
from poe2craft.reference import import_reference


def copied(stats="", rarity="Rare", base="Test Crossbow", level=82):
    name = "Test Core\n" if rarity in ("Rare", "Unique") else ""
    return (f"Item Class: Crossbows\nRarity: {rarity}\n{name}{base}\n"
            f"--------\nPhysical Damage: 1-10\n--------\nRequires: Level 76\n"
            f"--------\nItem Level: {level}\n--------\n{stats}")


def mod(key, affix, text, ranges, weight=10, level=1):
    return {"id": key, "group": key, "name": key, "affix": affix,
            "families": [key], "itemClasses": ["Crossbows"], "tags": [], "text": text,
            "tiers": [{"t": 1, "name": key, "ilvl": level, "v": ranges, "weight": weight}]}


def load_crossbow(db, mods, base):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        bases = {"Crossbows": {"classTags": [], "itemClass": "Crossbow", "bases": [base]}}
        (path / "bases.json").write_text(json.dumps(bases), encoding="utf-8")
        (path / "mods.json").write_text(json.dumps({"normal": mods}), encoding="utf-8")
        return import_reference(db, path)


class ItemTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(open_catalog(":memory:"))
        self.mods = [
            mod("Strong", "prefix", "{0}% increased Damage", [[1, 10]], level=82),
            mod("Aim", "prefix", "+{0} to Accuracy", [[20, 40]]),
            mod("Hybrid", "prefix", "{0}% increased Damage\n+{1} to Accuracy",
                [[1, 10], [20, 40]]),
            mod("of Speed", "suffix", "{0}% increased Speed", [[1, 10]], None),
            mod("of Fire", "suffix", "+{0}% to Fire", [[1.1, 2.5]]),
            mod("Bolt", "suffix", "Loads an extra bolt", []),
        ]
        self.mods[1]["families"].append("AimFamily")
        self.mods[2]["families"].append("AimFamily")
        self.base = {"name": "Test Crossbow", "metadata": "test-base"}
        self.load()

    def load(self):
        self.snapshot = load_crossbow(self.db, self.mods, self.base)

    def analyze(self, *args, **kwargs):
        return analyze_item(self.db, self.snapshot, copied(*args, **kwargs))

    def test_windows_advanced_text_and_hybrid(self):
        text = copied(
            "25% increased Speed (rune)\n--------\n{ Implicit Modifier — Attack }\n"
            "20% increased Speed\n--------\n"
            '{ Prefix Modifier "Hybrid" (Tier: 1) — Damage }\n'
            "5(1-10)% increased Damage\n+30(20-40) to Accuracy\n"
            '{ Suffix Modifier "of Fire" (Tier: 1) }\n+1.5(1.1–2.5)% to Fire'
        )
        result = analyze_item(self.db, self.snapshot, "\ufeff" + text.replace("\n", "\r\n"))
        self.assertEqual(result["name"], "Test Core")
        self.assertEqual(result["item_level"], 82)
        self.assertEqual(result["issues"], [])
        self.assertEqual(len(result["additional_effects"]), 2)
        self.assertEqual(result["open_slots"], {"prefix": 2, "suffix": 2})
        self.assertEqual(result["explicit"][0]["matches"][0]["values"], [5, 30])
        self.assertIn("AimFamily", result["blocked_families"])
        preview, = result["operation_preview"]
        self.assertEqual(preview["currency"], "Exalted Orb")
        self.assertEqual(preview["candidate_tiers"], {"prefix": 1, "suffix": 2})
        self.assertEqual(preview["unknown_weights"], 1)

    def test_normal_implicit_and_enchant(self):
        result = self.analyze("3% increased Speed (implicit)\n+20 to Accuracy (enchant)", "Normal")
        self.assertEqual(result["explicit"], [])
        self.assertEqual(result["open_slots"], {"prefix": 0, "suffix": 0})
        self.assertEqual(result["operation_preview"][0]["currency"], "Orb of Transmutation")

    def test_magic_name_and_upgrade_uses_rare_limits(self):
        result = self.analyze("5% increased Damage", "Magic", "Strong Test Crossbow")
        self.assertEqual(result["base"], "Test Crossbow")
        aug, regal = result["operation_preview"]
        self.assertEqual(aug["currency"], "Orb of Augmentation")
        self.assertEqual(aug["candidate_tiers"], {"suffix": 3})
        self.assertEqual(regal["currency"], "Regal Orb")
        self.assertEqual(regal["candidate_tiers"], {"prefix": 2, "suffix": 3})
        full = self.analyze("5% increased Damage\nLoads an extra bolt", "Magic",
                            "Strong Test Crossbow of Bolts")
        self.assertEqual([x["currency"] for x in full["operation_preview"]], ["Regal Orb"])

    def test_fractured_explicit_and_adjusted_limit(self):
        result = self.analyze("+1 Suffix Modifier allowed (rune)\n"
                              "-1 Prefix Modifier allowed (implicit)\n+30 to Accuracy (fractured)")
        self.assertTrue(result["explicit"][0]["input"]["fractured"])
        self.assertEqual(result["open_slots"], {"prefix": 1, "suffix": 4})

    def test_missing_slot_adjustment(self):
        self.base["implicits"] = [{"text": "{0} Prefix Modifier allowed", "v": [[-1, -1]]}]
        self.load()
        self.assertFalse(self.analyze("Loads an extra bolt")["operation_preview"])

    def test_incomplete_or_inconsistent_stats_disable_preview(self):
        for stats in [
            "Unlisted stat", "11% increased Damage", "5(1-9)% increased Damage",
            "5% increased Damage\n+30 to Accuracy", "5% increased Speed\n4% increased Speed",
            "{ Suffix Modifier }\n5% increased Damage",
            '{ Prefix Modifier "Strong" (Tier: 2) }\n5% increased Damage',
            '{ Prefix Modifier "Other" (Tier: 1) }\n5% increased Damage', "",
        ]:
            with self.subTest(stats=stats):
                result = self.analyze(stats)
                self.assertTrue(result["issues"])
                self.assertIsNone(result["open_slots"])
                self.assertFalse(result["operation_preview"])
        self.assertIsNone(self.analyze("5% increased Damage", level=81)["open_slots"])
        self.assertIsNone(self.analyze("Loads an extra bolt", "Normal")["open_slots"])
        self.assertIsNone(self.analyze("Loads an extra bolt\n5% increased Speed", "Magic")["open_slots"])

    def test_ambiguous_tiers_are_preserved(self):
        self.mods[0]["tiers"].append({"t": 2, "ilvl": 1, "weight": 5, "v": [[1, 5]]})
        self.load()
        result = self.analyze("5% increased Damage")
        self.assertEqual(len(result["explicit"][0]["matches"]), 2)
        self.assertFalse(result["operation_preview"])
        resolved = self.analyze("{ Prefix Modifier (Tier: 1) }\n5% increased Damage")
        self.assertEqual(resolved["issues"], [])

    def test_header_conflict_keeps_both_tiers_separate(self):
        result = self.analyze('{ Suffix Modifier "of Fire" (Tier: 2) }\n+1.5% to Fire')
        entry, = result["explicit"]
        self.assertEqual(entry["input"]["tier"], 2)
        self.assertEqual(entry["matches"], [])
        self.assertEqual(entry["tier_conflicts"][0]["tier"], 1)
        self.assertEqual(result["matched_counts"]["suffix"], 0)
        self.assertEqual(result["header_counts"]["suffix"], 1)
        self.assertIsNone(result["open_slots"])
        self.assertFalse(result["operation_preview"])

    def test_flagged_items(self):
        for flag in ("Corrupted", "Twice Corrupted", "Mirrored", "Unidentified", "Sanctified"):
            result = self.analyze("Loads an extra bolt\n--------\n" + flag)
            self.assertIn(flag, result["flags"])
            self.assertFalse(result["operation_preview"])
        self.assertFalse(self.analyze("Loads an extra bolt", "Unique")["operation_preview"])

    def test_full_rare(self):
        self.mods[2]["families"] = ["Hybrid"]
        self.load()
        result = self.analyze(
            "{ Prefix Modifier }\n5% increased Damage\n{ Prefix Modifier }\n+21 to Accuracy\n"
            "{ Prefix Modifier }\n7% increased Damage\n+35 to Accuracy\n--------\n"
            "Loads an extra bolt\n+1.2% to Fire\n8% increased Speed"
        )
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["open_slots"], {"prefix": 0, "suffix": 0})
        self.assertEqual(result["operation_preview"], [])

    def test_invalid_headers_and_multiple_items(self):
        for text in ("", "Some copied text", copied(level=0), copied(level="x"),
                     copied() + "\n" + copied(), copied("{ Prefix Modifier }"),
                     copied("{ Prefix Modifier (Tier: ?) }\n5% increased Damage"),
                     copied().replace("Item Class: Crossbows", "Item Class:"),
                     copied().replace("Item Level:", "Level:")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_item(text)
        with self.assertRaisesRegex(ValueError, "Item Class"):
            analyze_item(self.db, self.snapshot, copied().replace("Crossbows", "Boots"))
        with self.assertRaisesRegex(ValueError, "Unknown base"):
            self.analyze(base="Missing")
