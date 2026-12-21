"""Exercise the documented format and the network boundary entirely offline."""

import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from poe2craft.database import APPLICATION_ID, open_catalog
from poe2craft.exchange import current_hour, parse_hour, rate_history, update_exchange


DEMO = Path(__file__).resolve().parents[1] / "examples" / "exchange-demo.json"
HOUR = parse_hour("2026-01-01T12:00Z")


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(open_catalog(":memory:"))
        self.payload = json.loads(DEMO.read_bytes())

    def test_existing_catalog_migrates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.sqlite3"
            db = sqlite3.connect(path)
            sql = DEMO.parents[1] / "poe2craft" / "001_catalog.sql"
            db.executescript(sql.read_text(encoding="utf-8"))
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute("PRAGMA user_version=1")
            db.execute("""INSERT INTO snapshots(source,bases_sha256,mods_sha256,importer_version)
                          VALUES ('old','hash1','hash2',1)""")
            db.commit()
            db.close()
            with open_catalog(path) as upgraded:
                self.assertEqual(upgraded.execute("SELECT source FROM snapshots").fetchone()[0], "old")
                self.assertEqual(upgraded.execute("PRAGMA user_version").fetchone()[0], 2)
                self.assertEqual(update_exchange(upgraded, HOUR, file=DEMO)["pairs_by_league"], {"Demo": 4})

    def test_file_import_is_isolated_and_idempotent(self):
        self.assertFalse(update_exchange(self.db, HOUR, file=DEMO)["cached"])
        self.assertTrue(update_exchange(self.db, HOUR, file=DEMO)["cached"])
        pairs = rate_history(self.db, "Demo", source="file")[0]["pairs"]
        self.assertEqual(pairs["divine"]["exalts_per_unit"], 100)
        self.assertEqual(pairs["regal"]["exalts_per_unit"], 0.2)
        with self.assertRaisesRegex(ValueError, "No ggg rates"):
            rate_history(self.db, "Demo")
        with self.assertRaises(ValueError):
            update_exchange(self.db, file=DEMO)
        with tempfile.TemporaryDirectory() as folder:
            changed = Path(folder) / "changed.json"
            self.payload["markets"].pop()
            changed.write_text(json.dumps(self.payload), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Different file"):
                update_exchange(self.db, HOUR, file=changed)

    @patch.dict(os.environ, {"POE_CLIENT_ID": "test-client", "POE_CONTACT": "test@example.invalid"})
    @patch("poe2craft.exchange.urlopen")
    def test_public_request_and_cache(self, fetch):
        fetch.return_value = io.BytesIO(json.dumps(self.payload).encode())
        update_exchange(self.db, HOUR)
        request = fetch.call_args.args[0]
        self.assertEqual(request.full_url, f"https://web.poecdn.com/api/currency-exchange/poe2/{HOUR}")
        self.assertIn("OAuth test-client/", request.get_header("User-agent"))
        self.assertFalse(request.has_header("Authorization"))
        self.assertTrue(update_exchange(self.db, HOUR)["cached"])
        fetch.assert_called_once()

    @patch.dict(os.environ, {"POE_CLIENT_ID": "", "POE_CONTACT": ""})
    @patch("poe2craft.exchange.urlopen")
    def test_no_contact_or_incomplete_hours_never_connect(self, fetch):
        with self.assertRaisesRegex(ValueError, "POE_CONTACT"):
            update_exchange(self.db)
        for invalid in (current_hour(), HOUR + 1, -3600):
            with self.assertRaises(ValueError):
                update_exchange(self.db, invalid)
        fetch.assert_not_called()

    @patch.dict(os.environ, {"POE_CLIENT_ID": "test-client", "POE_CONTACT": "test@example.invalid"})
    @patch("poe2craft.exchange.urlopen")
    def test_rate_limit_has_no_retry(self, fetch):
        fetch.side_effect = HTTPError("https://example.invalid", 429, "", {"Retry-After": "120"}, None)
        with self.assertRaisesRegex(ValueError, "Retry-After: 120"):
            update_exchange(self.db, HOUR)
        fetch.assert_called_once()
        self.assertEqual(self.db.execute("SELECT count(*) FROM exchange_hours").fetchone()[0], 0)

    @patch("poe2craft.exchange._fetch")
    def test_history_does_not_mix_hours_or_leagues(self, fetch):
        fetch.return_value = self.payload
        update_exchange(self.db, HOUR)
        self.payload["next_change_id"] += 3600
        self.payload["markets"][0]["league"] = "Second"
        update_exchange(self.db, HOUR + 3600)
        latest, earlier = rate_history(self.db, "Demo", limit=2)
        self.assertNotIn("divine", latest["pairs"])
        self.assertIn("divine", earlier["pairs"])
        self.assertEqual(rate_history(self.db, "Demo", hour=HOUR), [earlier])
        self.assertEqual(list(rate_history(self.db, "Second")[0]["pairs"]), ["divine"])

    @patch("poe2craft.exchange._fetch")
    def test_invalid_or_duplicate_digest_never_partially_saved(self, fetch):
        rows = self.payload["markets"]
        for data in ({"next_change_id": HOUR}, {"next_change_id": HOUR + 7200, "markets": rows},
                     dict(self.payload, markets=rows + [rows[0]]),
                     dict(self.payload, markets=rows + [dict(rows[0], volume_traded={})])):
            fetch.return_value = data
            with self.assertRaises((ValueError, sqlite3.IntegrityError)):
                update_exchange(self.db, HOUR)
            self.assertEqual(self.db.execute("SELECT count(*) FROM exchange_hours").fetchone()[0], 0)
            self.assertEqual(self.db.execute("SELECT count(*) FROM exchange_rates").fetchone()[0], 0)
