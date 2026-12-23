import tempfile
import time
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import patch

from poe2craft.market import Market, current_league, download
from tests.test_scout import quote


def page(items):
    return {"CurrentPage": 1, "Pages": 1, "Total": len(items), "Items": items}


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "scout.json"
        self.common = [quote(key, price) for key, price in (
            ("CurrencyAddModToRare", 1), ("CurrencyRemoveMod", 12), ("CurrencyUpgradeToRare", 0.1),
            ("CurrencyUpgradeToMagic", 0.02), ("CurrencyAddModToMagic", 0.05),
            ("CurrencyUpgradeMagicToRare", 0.2), ("CurrencyRerollRare", 3))]

    def test_leagues(self):
        with patch("poe2craft.market._request", return_value=[
                dict(Value="Old", IsCurrent=False), dict(Value="HC New", IsCurrent=True),
                dict(Value="New", IsCurrent=True)]):
            self.assertEqual(current_league("Auto"), "New")
            self.assertEqual(current_league("Auto HC"), "HC New")
            self.assertEqual(current_league("Standard"), "Standard")

    def test_quotes(self):
        extras = page([dict(Text="Essence of Haste", CurrentPrice=0.25)])
        with patch("poe2craft.market._fetch", side_effect=[page(self.common), extras]):
            rates = download("Standard")["rates"]
            self.assertEqual(rates["haste"], "0.25")
            self.assertEqual(rates["annul"], "12")
            self.assertEqual(rates["alchemy"], "0.1")
        with patch("poe2craft.market._fetch", side_effect=[page(self.common), OSError()]):
            self.assertEqual(download("Standard")["essences"], 0)
        with patch("poe2craft.market._fetch", return_value=page(self.common[:-1])):
            with self.assertRaises(ValueError):
                download("Standard")

    def test_cache_failure_isolation_and_manual_mode(self):
        market = Market(self.path)
        with patch("poe2craft.market._fetch", side_effect=[page(self.common), page([])]):
            market.quotes["Standard"] = download("Standard")
        market.quotes["Standard"]["base_error"] = True
        market.bases["Standard"] = {"bow@60": "2"}
        market.select("Standard")
        market = Market(self.path)
        self.assertFalse(market.tick())
        market.snapshot["fetched"] = int(time.time()) - 26000
        error = Future()
        error.set_exception(OSError())
        market.job = ("Standard", error)
        self.assertTrue(market.tick())
        self.assertTrue(market.failed)
        self.assertFalse(market.tick())
        self.assertEqual(market.book({})["rates"]["chaos"], "3")
        market.select("Hardcore")
        self.assertFalse(market.book({}))
        market.select("Manual")
        self.assertFalse(market.tick())
        self.assertEqual(market.book({"manual": True}), {"manual": True})

    def test_hourly_quotes_and_three_hour_base_cache(self):
        market = Market(self.path)
        with patch("poe2craft.market._fetch", side_effect=[page(self.common), page([])]):
            snapshot = download("Standard")
        snapshot.update(fetched=10000, market_bases=dict(league="Standard", fetched=10000))
        market.quotes["Standard"] = snapshot
        market.select("Standard")
        with patch("poe2craft.market.time.time", return_value=13599):
            self.assertFalse(market.tick())
        with patch("poe2craft.market.time.time", return_value=13600), patch(
                "poe2craft.market._fetch", side_effect=[page(self.common), page([])]), patch(
                "poe2craft.market.download_bases") as bases:
            self.assertTrue(market.tick())
            market.job[1].result(timeout=3)
            market.tick()
            bases.assert_not_called()
        with patch("poe2craft.market.time.time", return_value=20800), patch(
                "poe2craft.market._fetch", side_effect=[page(self.common), page([])]), patch(
                "poe2craft.market.download_bases", side_effect=ValueError()) as bases:
            self.assertTrue(market.tick())
            market.job[1].result(timeout=3)
            market.tick()
            bases.assert_called_once_with("Standard")
            self.assertEqual(market.book({})["rates"]["annul"], "12")
            self.assertIsNone(market.book({})["market_bases"])

    def test_background_result_matches_requested_mode(self):
        market = Market(self.path)
        with patch("poe2craft.market.download", return_value=dict(league="New", fetched=time.time(),
                                                                 rates={}, essences=0)) as fetch:
            self.assertTrue(market.tick())
            market.job[1].result(timeout=2)
            market.select("Standard")
            self.assertTrue(market.tick())
            fetch.assert_called_once_with("Auto", {})
            self.assertIsNone(market.snapshot)
            self.assertEqual(market.quotes["Auto"]["league"], "New")
