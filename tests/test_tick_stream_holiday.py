"""False 'holiday' latch (11 and 14 Dec 2026): a stale cached index tick must not stop the stream unless the stream has
been connected and receiving for >= 120 s after 09:15; a tick dated today clears the latch."""
import unittest
from datetime import datetime

from ml_pipeline import tick_stream as ts


class TestHolidayLatch(unittest.TestCase):
    def setUp(self):
        self._state, self._ticks = dict(ts._state), dict(ts._ticks)
        ts._state["no_session_date"] = None
        self.stale = datetime(2026, 12, 10, 15, 41).timestamp() * 1000

    def tearDown(self):
        ts._state.clear(); ts._state.update(self._state)
        ts._ticks.clear(); ts._ticks.update(self._ticks)

    def _set(self, connected, since, last):
        ts._state.update({"connected": connected, "connected_since": since, "last_message_at": last})

    def test_stale_tick_while_disconnected_is_not_a_holiday(self):
        now = datetime(2026, 12, 14, 10, 49, 31)
        ts._ticks[ts.INDEX_TOKEN] = {"exch_ts_ms": self.stale}
        self._set(False, None, None)
        self.assertTrue(ts.market_window(now))
        self.assertIsNone(ts._state.get("no_session_date"))

    def test_stale_tick_just_after_reconnect_is_not_a_holiday(self):
        now = datetime(2026, 12, 11, 9, 20, 8)
        ts._ticks[ts.INDEX_TOKEN] = {"exch_ts_ms": self.stale}
        self._set(True, now.timestamp() - 20, now.timestamp() - 1)
        self.assertTrue(ts.market_window(now))

    def test_real_holiday_after_two_live_minutes(self):
        now = datetime(2026, 12, 14, 9, 25, 0)
        ts._ticks[ts.INDEX_TOKEN] = {"exch_ts_ms": self.stale}
        self._set(True, datetime(2026, 12, 14, 9, 10).timestamp(), now.timestamp() - 1)
        self.assertFalse(ts.market_window(now))
        self.assertEqual(ts._state["no_session_date"], now.date())

    def test_today_tick_clears_latch(self):
        now = datetime(2026, 12, 14, 11, 5)
        ts._state["no_session_date"] = now.date()
        ts._ticks[ts.INDEX_TOKEN] = {"exch_ts_ms": datetime(2026, 12, 14, 11, 4, 59).timestamp() * 1000}
        self._set(True, now.timestamp() - 300, now.timestamp() - 1)
        self.assertTrue(ts.market_window(now))
        self.assertIsNone(ts._state["no_session_date"])


if __name__ == "__main__":
    unittest.main()
