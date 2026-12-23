"""21 Dec 2026 fixes: gap guard in the P1 trigger, 0.0 s tick age, pending lag, Yahoo previous close. Synthetic only."""
import unittest
from datetime import datetime, timedelta
from unittest import mock

import pandas as pd

from ml_pipeline import scalp_engine as se
from ml_pipeline.market_context import _previous_close
from tests.test_scalp_movement_alert import FakeStream, bars


class Base(unittest.TestCase):
    def setUp(self):
        se._movement.update({"day": None, "count": 0, "last": None})
        se._last_eval_minute.clear()
        se._last_eval_minute.update({"ts": None})
        se._last_signal.clear()

    def step(self, b, sec=2):
        now = b["ts"].iloc[-1].to_pydatetime() + timedelta(minutes=1, seconds=sec)
        with mock.patch.object(se, "_bars_today", return_value=b), \
                mock.patch.object(se, "_stream", return_value=FakeStream()), \
                mock.patch.object(se, "_rows", return_value=[]):
            se.strategy_step(now)


class TestGap(Base):
    def test_normal_bars_still_alert(self):
        self.step(bars())
        self.assertEqual(se._movement["count"], 1)

    def test_burst_across_an_outage_is_not_an_alert(self):
        for k in (1, 2, 3):                       # gap before the last, second-last or third-last bar
            self.setUp()
            b = bars()
            b.loc[len(b) - k:, "ts"] += timedelta(minutes=20)
            self.step(b)
            self.assertEqual(se._movement["count"], 0, k)

    def test_old_gap_does_not_block(self):
        b = bars()
        b.loc[len(b) - 4:, "ts"] += timedelta(minutes=20)
        self.step(b)
        self.assertEqual(se._movement["count"], 1)


class TestLagAndAge(Base):
    def test_pending_lag_is_kept_apart(self):
        b = bars()
        self.step(b.iloc[:-1], 2)
        self.step(b, -3)
        s = se.engine_status()
        self.assertEqual((s["bar_close_to_eval_sec"], s["pending_lag_sec"]), (2.0, -3.0))
        self.step(b, 1)
        s = se.engine_status()
        self.assertEqual((s["bar_close_to_eval_sec"], s["pending_lag_sec"]), (1.0, None))

    def test_zero_age_is_fresh_and_missing_is_not(self):
        lim = se.CFG["max_tick_age_sec"]
        self.assertTrue(se._age_ok({"age_sec": 0.0}))
        self.assertTrue(se._age_ok({"age_sec": lim}))
        self.assertFalse(se._age_ok({"age_sec": lim + 0.1}))
        self.assertFalse(se._age_ok({"age_sec": None}))


class TestPreviousClose(unittest.TestCase):
    D = 86400

    def res(self, now, closes, off=0):
        return {"meta": {"regularMarketTime": now, "gmtoffset": off, "chartPreviousClose": 1.0},
                "timestamp": [100 * self.D + k * self.D for k in range(len(closes))],
                "indicators": {"quote": [{"close": closes}]}}

    def test_uses_the_day_before_not_the_chart_start(self):
        self.assertEqual(_previous_close(self.res(102 * self.D + 5000, [10.0, 20.0, 30.0])), 20.0)

    def test_skips_empty_bars_and_handles_no_history(self):
        self.assertEqual(_previous_close(self.res(102 * self.D + 5000, [10.0, None, 30.0])), 10.0)
        self.assertIsNone(_previous_close(self.res(100 * self.D + 5000, [10.0])))


class TestGlobalMarkets(unittest.TestCase):
    def test_symbols_are_fetched_together_and_one_failure_stays_alone(self):
        import time
        from ml_pipeline import market_context as mc

        def get(url, **kw):
            time.sleep(0.2)
            if "NQ=F" in url:
                raise OSError("down")
            t = 100 * 86400
            res = {"meta": {"regularMarketPrice": 110.0, "regularMarketTime": t + 86400 + 60, "gmtoffset": 0},
                   "timestamp": [t, t + 86400], "indicators": {"quote": [{"close": [100.0, 110.0]}]}}
            return mock.Mock(json=lambda: {"chart": {"result": [res]}})

        with mock.patch.object(mc, "_cache", {}), mock.patch.object(mc.requests, "get", side_effect=get):
            t0 = time.time()
            m = mc.global_markets()["markets"]
        self.assertLess(time.time() - t0, 0.2 * len(mc.GLOBAL) / 2)
        self.assertEqual(list(m), list(mc.GLOBAL))
        self.assertEqual(m["S&P 500 fut"]["chg_pct"], 10.0)
        self.assertIn("error", m["Nasdaq fut"])


if __name__ == "__main__":
    unittest.main()
