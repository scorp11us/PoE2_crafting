"""Weapon properties, DPS and manual Trade comparisons with synthetic English items."""

import unittest

from poe2craft.analysis import analyze_item
from poe2craft.database import open_catalog
from poe2craft.items import parse_item
from poe2craft.trade import trade_filters, trade_summary
from poe2craft.weapons import weapon_report
from tests.test_items import copied, load_crossbow, mod


def weapon_text(properties, stats="18% increased Attack Speed"):
    return copied(stats).replace("Physical Damage: 1-10", properties)


class WeaponTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(open_catalog(":memory:"))
        self.snapshot = load_crossbow(self.db, [
            mod("Speed", "suffix", "{0}% increased Attack Speed", [[17, 19]]),
            mod("Damage", "prefix", "{0}% increased Physical Damage", [[10, 20]]),
        ], {"name": "Test Crossbow", "metadata": "test-base",
            "properties": {"Physical Damage": [10, 40], "Attacks per Second": 1.25}})

    def analyze(self, props, *args):
        return analyze_item(self.db, self.snapshot, weapon_text(props, *args))

    def compare(self, props, **kwargs):
        return trade_filters(self.db, self.snapshot, weapon_text(props), league="Standard", **kwargs)

    def test_audit_regression(self):
        reports = []
        for damage, aps, expected in (("100-200", "1.50", 225), ("150-250", "1.75", 350)):
            report = self.compare(f"Physical Damage: {damage}\nAttacks per Second: {aps}")
            self.assertEqual(report["weapon"]["physical_dps"], expected)
            self.assertEqual(report["weapon"]["total_dps"], expected)
            self.assertIsNone(report["weapon"]["estimated_physical_dps_at_20_quality"])
            self.assertEqual(report["weapon"]["issues"], [])
            reports.append(report)
        self.assertNotEqual(reports[0]["weapon_filters"], reports[1]["weapon_filters"])
        self.assertEqual(reports[0]["suggested_stats"], reports[1]["suggested_stats"])
        self.assertIn("min 202.5, max 247.5", trade_summary(reports[0]))

    def test_multi_element_thousands_and_chaos(self):
        props = ("Quality: +20% (augmented)\nPhysical Damage: 414-1,043 (augmented)\n"
                 "Elemental Damage: 27-36 (fire), 9-13 (cold), 5-82 (lightning)\n"
                 "Chaos Damage: 2–6 (chaos)\nCritical Hit Chance: 5.25% (augmented)\n"
                 "Attacks per Second: 1.20 (augmented)\nReload Time: 0.60 (augmented)")
        weapon = self.analyze(props)["weapon"]
        self.assertEqual(weapon["issues"], [])
        self.assertEqual(weapon["damage"]["physical"], [414, 1043])
        self.assertEqual(weapon["damage"]["lightning"], [5, 82])
        self.assertEqual(weapon["physical_dps"], 874.2)
        self.assertEqual(weapon["elemental_dps"], 103.2)
        self.assertEqual(weapon["chaos_dps"], 4.8)
        self.assertEqual(weapon["total_dps"], 982.2)
        self.assertEqual(weapon["critical_hit_percent"], 5.25)
        self.assertEqual(weapon["reload_seconds"], 0.6)
        self.assertEqual(weapon["estimated_physical_dps_at_20_quality"], 874.2)

    def test_quality_projection_is_separate_and_only_physical(self):
        props = ("Quality: +10%\nPhysical Damage: 100—120\nLightning Damage: 10-40 (lightning)\n"
                 "Fire Damage: 10-20 (fire)\nAttacks per Second: 2")
        weapon = self.analyze(props)["weapon"]
        self.assertEqual(weapon["physical_dps"], 220)
        self.assertEqual(weapon["estimated_physical_dps_at_20_quality"], 240)
        self.assertEqual(weapon["total_dps"], 300)
        for report in (self.analyze(props.replace("+10%", "+25%")),
                       self.analyze(props, "18% increased Attack Speed\n--------\nCorrupted"),
                       self.analyze(props, "Quality affects Speed (enchant)\n18% increased Attack Speed")):
            self.assertIsNone(report["weapon"]["estimated_physical_dps_at_20_quality"])
            self.assertEqual(report["weapon"]["physical_dps"], 220)

    def test_incomplete_or_conflicting_fields_do_not_change_affix_eligibility(self):
        valid = "Physical Damage: 100-200\nAttacks per Second: 1.5"
        for props in ("", "Physical Damage: 10-30", "Attacks per Second: 2",
                      valid + "\nAttacks per Second: 2", valid + "\nPhysical Damage: 1-3",
                      valid.replace("1.5", "0"), valid.replace("100-200", "200-100"),
                      valid + "\nElemental Damage: 1-5 (cold)\nCold Damage: 1-5 (cold)",
                      valid + "\nFire Damage: 1-5 (cold)", valid + "\nChaos Damage: ?"):
            with self.subTest(props=props):
                result = self.analyze(props)
                self.assertIsNone(result["weapon"]["total_dps"])
                self.assertTrue(result["weapon"]["issues"])
                self.assertEqual(result["issues"], [])
                self.assertEqual(result["operation_preview"][0]["action"], "exalt")

    def test_unknown_mod_preserves_displayed_weapon_stats(self):
        result = self.analyze("Physical Damage: 1-5\nAttacks per Second: 2", "Mystery")
        self.assertEqual(result["weapon"]["total_dps"], 6)
        self.assertEqual(result["operation_preview"], [])

    def test_equipment_upgrade_directions(self):
        props = "Physical Damage: 10-20\nAttacks per Second: 1.5\nReload Time: 0.85"
        result = self.compare(props, weapon_mode="upgrade")
        filters = {f["key"]: (f["minimum"], f["maximum"]) for f in result["weapon_filters"]}
        self.assertEqual(filters["reload_seconds"], (None, 0.85))
        self.assertEqual(filters["physical_dps"], (22.5, None))
        self.assertIn("max 0.85", trade_summary(result))

    def test_base_profile_keeps_fractures_and_slots(self):
        text = weapon_text("Physical Damage: 20-40\nAttacks per Second: 2",
                           "18% increased Attack Speed (fractured)")
        result = trade_filters(self.db, self.snapshot, text, league="Standard", profile="base")
        self.assertFalse(result["weapon_filters"])
        self.assertIsNone(result["weapon"])
        self.assertEqual(result["suggested_stats"], [])
        self.assertEqual(result["open_slots"]["suffix"], 2)
        self.assertEqual(result["fractured"], ["18% increased Attack Speed"])
        with self.assertRaises(ValueError):
            self.compare("", profile="base", weapon_mode="upgrade")

    def test_armour_quality_does_not_trigger_weapon_analysis(self):
        item = parse_item(weapon_text("Quality: +20%\nArmour: 100"))
        base = {"properties": {"Armour": 10}, "class_id": "Helmets_str"}
        self.assertIsNone(weapon_report(item, base))
