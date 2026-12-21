"""Offline tests for manually requested PoE2 Scout snapshots."""

import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from poe2craft.costs import plan_cost
from poe2craft.database import open_catalog
from poe2craft.exchange import parse_hour, prices_in_exalts, rate_history
from poe2craft.scout import CACHE_SECONDS, scout_history, update_scout
from tests.test_items import copied, load_crossbow, mod


def quote(key, price):
    return {"BaseItemTypeId": "Metadata/Items/Currency/" + key, "CurrentPrice": price,
            "PriceLogs": [None, {"Time": "2026-01-01T06:00:00Z", "Price": 15},
                          {"Time": "2026-01-01T00:00:00Z", "Price": 10}]}


def response(*rows):
    data = {"CurrentPage": 1, "Pages": 1, "Total": len(rows), "Items": rows}
    return io.BytesIO(json.dumps(data).encode())


class ScoutTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(open_catalog(":memory:"))
        self.fetch = self.enterContext(patch("poe2craft.scout.urlopen"))
        self.when = parse_hour("2026-01-01T12:00Z")
        self.clock = self.enterContext(patch("poe2craft.scout.time.time", return_value=self.when + 30))
        self.exalt = quote("CurrencyAddModToRare", 1)
        self.divine = quote("CurrencyModValues", 20)
        self.fetch.return_value = response(self.exalt, self.divine)

    def test_one_manual_request_then_offline(self):
        first = update_scout(self.db, "Test League")
        self.assertFalse(first["cached"])
        request = self.fetch.call_args.args[0]
        self.assertIn("/poe2/Leagues/Test%20League/Currencies/ByCategory?", request.full_url)
        self.assertIn("referenceCurrency=exalted", request.full_url)
        self.assertEqual(set(dict(request.header_items())), {"Accept", "User-agent"})
        self.assertNotIn("@", request.get_header("User-agent"))
        self.clock.return_value += CACHE_SECONDS - 1
        self.assertTrue(update_scout(self.db, "Test League")["cached"])
        self.clock.return_value += 7200
        latest, = scout_history(self.db, "Test League", hour=self.when)
        self.assertEqual(latest["age_hours"], 7)
        self.assertEqual(prices_in_exalts(latest)["divine"], 20)
        self.assertEqual(latest["quotes"]["divine"]["last_history"]["exalts_per_unit"], 15)
        with self.assertRaises(ValueError):
            scout_history(self.db, "Other")
        with self.assertRaises(ValueError):
            rate_history(self.db, "Test League", source="ggg")
        self.fetch.assert_called_once()

    def test_no_filling_missing_prices_from_history(self):
        update_scout(self.db, "Standard")
        self.clock.return_value += CACHE_SECONDS
        self.divine["CurrentPrice"] = None
        self.fetch.return_value = response(self.exalt, self.divine, quote("CurrencyRerollRare", 5))
        update_scout(self.db, "Standard")
        new, old = scout_history(self.db, "Standard", limit=2)
        self.assertIn("divine", new["missing_currencies"])
        self.assertNotIn("divine", prices_in_exalts(new))
        self.assertEqual(prices_in_exalts(old)["divine"], 20)

    def test_bad_data_and_http_errors_preserve_existing_snapshot(self):
        update_scout(self.db, "Standard")
        self.clock.return_value += CACHE_SECONDS
        for data in (response(self.exalt, self.divine, self.divine), response(self.divine),
                     response(self.exalt, quote("CurrencyModValues", -2)),
                     response(quote("CurrencyAddModToRare", 2), self.divine),
                     io.BytesIO(b'{"Pages":2}')):
            self.fetch.return_value = data
            with self.assertRaises(ValueError):
                update_scout(self.db, "Standard")
        self.fetch.reset_mock()
        self.fetch.side_effect = HTTPError("https://example.invalid", 429, "", {"Retry-After": "60"}, None)
        with self.assertRaisesRegex(ValueError, "Retry-After: 60"):
            update_scout(self.db, "Standard")
        self.fetch.assert_called_once()
        self.assertEqual(len(scout_history(self.db, "Standard", limit=20)), 1)

    def test_invalid_league_never_connects(self):
        for league in ("", " ", "..", "Bad/League", "a\nb"):
            with self.assertRaises(ValueError):
                update_scout(self.db, league)
        self.fetch.assert_not_called()

    def test_calculate_from_saved_prices(self):
        update_scout(self.db, "Standard")
        snapshot = load_crossbow(self.db, [
            mod("Taken", "prefix", "Accurate", []),
            mod("Goal", "suffix", "Quick", []),
        ], {"name": "Test Crossbow", "metadata": "test-base"})
        self.clock.return_value += 86400
        result = plan_cost(self.db, snapshot, copied("Accurate"), ["exalt"], mod="Goal",
                           digest=scout_history(self.db, "Standard")[0], base_cost="2", budget="3")
        self.assertEqual(result["expected_cost_to_success"], {"exalt": 3, "divine": 0.15})
        self.assertIn("24h ago", result["warnings"][0])
        self.fetch.assert_called_once()
