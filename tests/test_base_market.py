import json
from datetime import date
import unittest

from poe2craft.base_market import ROOT, band, parse_page
from poe2craft.prices_ui import base_quote, price_set

ITEM = dict(base_id=ROOT+"11", base="Greatbow", item_level=60)


def page(count=6, kind="normal", league="Standard"):
    row = dict(baseId=ROOT+"12", cls="bows", baseKind=kind, nameEn="Greatbow",
               bands={"<75": dict(medianEx=4.63, listings=count, latestDay="2026-12-21")})
    data = dict(league=league, windowDays=14, asOfDay="2026-12-22", items=[row])
    inner = ["$", "a", None, dict(children=["$", "b", None, dict(initial=data, initialKind="normal")])]
    return "self.__next_f.push(" + json.dumps([1, "5:"+json.dumps(inner)]) + ")"


class BaseMarket(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 12, 22)
        self.book = dict(source=dict(league="Standard"),
                         market_bases=parse_page(page(), "Standard", self.day))

    def test_exact_and_grouped(self):
        self.assertEqual([band(n) for n in (74, 75, 79, 80, 81, 82, 83, 100)],
                         ["<75", "75-79", "75-79", "80", "81", "82", "83+", "83+"])
        self.assertEqual(price_set(self.book, ITEM)["base"], "4.63")
        self.assertEqual(base_quote(self.book, ITEM)["band"], "<75")
        self.assertIsNone(price_set(self.book, dict(ITEM, item_level=80)))
        self.assertIsNone(price_set(self.book, dict(ITEM, base="Double Limb Bow")))
        self.book["source"]["league"] = "Hardcore"
        self.assertIsNone(price_set(self.book, ITEM))

    def test_wrong_kind_stale_small_sample_or_wrong_league(self):
        for html in (page(kind="exceptional"), page(league="Other"), "invalid"):
            with self.assertRaises(ValueError):
                parse_page(html, "Standard", self.day)
        with self.assertRaises(ValueError):
            parse_page(page(), "Standard", date(2026, 12, 26))
        self.book["market_bases"] = parse_page(page(count=2), "Standard", self.day)
        self.assertIsNone(price_set(self.book, ITEM))

    def test_manual_override_and_disabled(self):
        self.book["bases"] = {ROOT+"11@60": "0"}
        self.assertEqual(price_set(self.book, ITEM)["base"], "0")
        self.book["bases"][ROOT+"11@60"] = None
        self.assertIsNone(price_set(self.book, ITEM))
