"""An empty candle fetch records why (HTTP status, Angel error code / message, rate limit), for the log."""
import json
import unittest
from unittest import mock

from ml_pipeline import live_data_feeder as ldf


class Reply:
    def __init__(self, status, body):
        self.status_code = status
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        return json.loads(self.text)


class Client:
    jwt_token = "x"

    def get_auth_headers(self):
        return {}

    def ensure_token(self):
        return True


def run(*replies):
    with mock.patch("requests.post", side_effect=list(replies)), mock.patch.object(ldf.time, "sleep"):
        return ldf._fetch(Client(), "99926000", "NSE")


class FetchNote(unittest.TestCase):
    def test_empty_data_reason(self):
        df = run(Reply(200, {"status": False, "errorcode": "AB2001", "message": "Internal Error", "data": None}))
        self.assertTrue(df.empty)
        self.assertIn("AB2001", ldf._last_fetch_note)
        self.assertIn("HTTP 200", ldf._last_fetch_note)

    def test_rate_limited(self):
        busy = Reply(403, "Access denied because of exceeding access rate")
        self.assertTrue(run(busy, busy, busy).empty)
        self.assertIn("rate limited, 3 tries", ldf._last_fetch_note)

    def test_non_json(self):
        self.assertTrue(run(Reply(502, "<html> Bad   Gateway </html>")).empty)
        self.assertIn("non-JSON", ldf._last_fetch_note)

    def test_rows_ok(self):
        df = run(Reply(200, {"status": True, "data": [["2026-11-30T09:15:00+05:30", 1, 2, 0.5, 1.5, 10]]}))
        self.assertEqual(len(df), 1)
        self.assertEqual(str(df["timestamp"].iloc[0]), "2026-11-30 09:15:00")


if __name__ == "__main__":
    unittest.main()
