"""Recording must start by itself when the laptop opens (22 Dec 2026): prices are subscribed before the instrument list
is downloaded, missing internet is retried every few seconds, and the watchdog notices a server that records nothing."""
import logging
import threading
import time
import unittest
from datetime import datetime
from unittest import mock

import pandas as pd

import ml_server_watchdog as wd
from ml_pipeline import live_data_feeder as lf
from ml_pipeline import tick_stream as ts

for _h in [h for h in logging.getLogger().handlers if isinstance(h, logging.FileHandler)]:
    logging.getLogger().removeHandler(_h)          # importing the watchdog must not write into the real watchdog.log
    _h.close()


class StreamBase(unittest.TestCase):
    def setUp(self):
        self._s, self._t, self._o = dict(ts._state), dict(ts._ticks), dict(ts._opt_tokens)
        ts._state.update({"subscribed": {}, "official_day": None, "fut_token": None, "atm": None})
        self.sent = []
        p = mock.patch.object(ts, "_send", side_effect=self.sent.append)
        p.start(); self.addCleanup(p.stop)

    def tearDown(self):
        for d, old in ((ts._state, self._s), (ts._ticks, self._t), (ts._opt_tokens, self._o)):
            d.clear(); d.update(old)

    def tokens(self, action=1):
        return {t for m in self.sent if m["action"] == action for g in m["params"]["tokenList"] for t in g["tokens"]}


REG = {"FUTIDX": pd.DataFrame({"token": ["58875"], "symbol": ["NIFTY29DEC26FUT"]}),
       "OPTIDX": pd.DataFrame({"token": ["1", "2", "3"], "symbol": ["a", "b", "c"], "strike_rs": [25500.0, 25500.0, 27000.0],
                               "type": ["CE", "PE", "CE"], "exp": pd.to_datetime(["2026-12-29"] * 3)})}


class TestSubscribeFirst(StreamBase):
    def test_nothing_waits_for_the_instrument_list(self):
        gate = threading.Event()

        def slow(*a):
            gate.wait(10)
            return "777", "NIFTYNEWFUT"

        with mock.patch.object(ts, "_registry", side_effect=lambda k, d: REG[k]), \
                mock.patch.object(lf, "resolve_futures_contract", side_effect=slow), \
                mock.patch.object(lf, "_option_universe", return_value=REG["OPTIDX"]):
            t0 = time.time()
            ts._on_open(None)
            ts._ticks[ts.INDEX_TOKEN] = {"ltp": 25510.0}
            ts._recentre_options()
            self.assertLess(time.time() - t0, 2)
            self.assertTrue({ts.INDEX_TOKEN, ts.VIX_TOKEN, "58875", "1", "2"} <= self.tokens())
            self.assertNotIn("3", self.tokens())
            gate.set()                                   # the list arrives: its contract replaces the saved one
            for _ in range(100):
                if ts._state.get("official_day"):
                    break
                time.sleep(0.05)
            self.assertEqual(ts._state["fut_token"], "777")
            self.assertIn("777", self.tokens())
            self.assertIn("58875", self.tokens(action=0))

    def test_empty_registry_still_streams_the_index(self):
        with mock.patch.object(ts, "_registry", return_value=None), mock.patch.object(ts, "_load_official"):
            ts._on_open(None)
        self.assertIn(ts.INDEX_TOKEN, self.tokens())


class TestNetworkRetry(StreamBase):
    def test_no_internet_never_logs_in_and_never_backs_off(self):
        waits, client = [], mock.Mock(feed_token="x")
        up = iter([False] * 8 + [True])

        def run(c):
            ts._running = False

        with mock.patch.object(ts, "market_window", return_value=True), \
                mock.patch.object(ts, "_network_up", side_effect=lambda: next(up)), \
                mock.patch.object(ts.time, "sleep", side_effect=waits.append), \
                mock.patch.object(lf, "_get_client", return_value=client) as login, \
                mock.patch.object(ts, "_run_once", side_effect=run), mock.patch.object(ts, "_running", True):
            ts._loop()
        self.assertEqual(waits, [ts.NETWORK_RETRY_SEC] * 8)
        self.assertEqual(login.call_count, 1)


class TestWatchdogRule(unittest.TestCase):
    now = datetime(2026, 12, 22, 11, 0)                          # a Tuesday

    def stalled(self, now=None, quiet=0.0, **st):
        return wd.recording_stalled(now or self.now, {"market_window": True, **st}, quiet)

    def test_rule(self):
        n = self.now.timestamp()
        self.assertTrue(self.stalled(last_tick_at=n - 301))
        self.assertTrue(self.stalled())                          # no price at all since 09:15
        self.assertFalse(self.stalled(last_tick_at=n - 299))
        self.assertFalse(self.stalled(last_tick_at=n - 9000, quiet=n - 100))        # just started / just woke up
        self.assertFalse(self.stalled(market_window=False))                         # holiday
        self.assertFalse(self.stalled(now=datetime(2026, 12, 26, 11, 0)))           # Saturday
        self.assertFalse(self.stalled(now=datetime(2026, 12, 22, 9, 18)))           # 3 minutes after the open
        self.assertFalse(self.stalled(now=datetime(2026, 12, 22, 16, 0)))

    def test_too_many_restarts_never_ends_the_watchdog(self):
        import inspect
        self.assertNotIn("break", inspect.getsource(wd.main))


if __name__ == "__main__":
    unittest.main()
