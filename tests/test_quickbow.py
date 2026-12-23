import unittest

from poe2craft.quickbow import clipboard_bow, recommendation, describe


class QuickBowTests(unittest.TestCase):
    def test_only_bows(self):
        self.assertFalse(clipboard_bow("Item Class: Crossbows"))
        self.assertFalse(clipboard_bow("Item Class: Bows extra"))
        self.assertEqual(clipboard_bow("\ufeffItem Class: Bows\r\nHeavy Bow\r\n"),
                         "Item Class: Bows\nHeavy Bow")

    def test_level_before_plan(self):
        report = dict(status="ready", item={"item_level": 65}, minimum_ilvl=82)
        self.assertIn("82", recommendation(report)[0])
        self.assertEqual(recommendation(report, True)[0], "Requires iLvl 82")
        report["status"] = "complete"
        self.assertEqual(recommendation(report, True)[0], "Goal reached")
        self.assertIn("osiągnięty", recommendation(report)[0])

    def test_unknown_affix_stays_visible(self):
        item = dict(weapon={}, additional_effects=[],
                    explicit=[dict(matches=[], input={"text": "Test mod"})])
        self.assertIn("?  ·  Test mod", describe(item))
