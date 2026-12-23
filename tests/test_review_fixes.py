"""Regression tests for the 10 Dec 2026 review fixes. Touch no live data (temp SQLite file; no network).

1. option_pricing.b76 uses scipy.special.ndtr: results must be bit-identical to the old norm.cdf version, and the
   option board's 20 implied-vol solves must be cheap (they ran every second inside the live server).
2. live_data_feeder.reconcile_after_close must not store Angel's post-close 15:35 bar or a fake-low 15:20 bar,
   and must delete such bars if they are already stored.
"""
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ml_pipeline import option_pricing as op  # noqa: E402


def b76_old(F, K, T, sigma, cp):
    """The pre-review implementation, kept here as the reference."""
    F, K, T, sigma, cp = map(np.asarray, (F, K, T, sigma, cp))
    T = np.maximum(T, 1e-8)
    sig = np.maximum(sigma, 1e-4)
    v = sig * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * v * v) / v
    d2 = d1 - v
    call = F * norm.cdf(d1) - K * norm.cdf(d2)
    put = K * norm.cdf(-d2) - F * norm.cdf(-d1)
    return np.where(cp > 0, call, put)


class B76Identical(unittest.TestCase):
    def test_arrays_bit_identical(self):
        rng = np.random.default_rng(7)
        n = 20000
        F = rng.uniform(20000, 30000, n)
        K = np.round(F / 50) * 50 + rng.integers(-40, 41, n) * 50
        T = np.concatenate([rng.uniform(0, 30 / 252, n - 4), [0.0, 1e-9, 1e-6, 2.0]])
        sig = np.concatenate([rng.uniform(0.0, 0.8, n - 4), [0.0, 0.1, 3.0, 1e-5]])
        cp = rng.choice([1, -1], n)
        np.testing.assert_array_equal(op.b76(F, K, T, sig, cp), b76_old(F, K, T, sig, cp))

    def test_scalars_and_implied_vol_identical(self):
        for F, K, T, s, cp in [(25850.0, 25850.0, 3 / 252, 0.11, 1), (25850.0, 25900.0, 0.5 / 252, 0.14, -1),
                               (25850.0, 24000.0, 10 / 252, 0.2, 1), (25850.0, 28000.0, 1e-7, 0.1, -1)]:
            self.assertEqual(float(op.b76(F, K, T, s, cp)), float(b76_old(F, K, T, s, cp)))
        with mock.patch.object(op, "b76", b76_old):
            ref = op.implied_vol(152.5, 25855.4, 25850.0, 3.2 / 252, -1)
        self.assertEqual(float(op.implied_vol(152.5, 25855.4, 25850.0, 3.2 / 252, -1)), float(ref))
        self.assertTrue(0.05 < float(ref) < 0.5)

    def test_board_iv_cost(self):
        t = time.perf_counter()
        for k in range(20):                                  # the board solves ~20 IVs per poll
            op.implied_vol(150.0 + k, 25850.0, 25750.0 + 10 * k, 3 / 252, 1 if k % 2 else -1)
        self.assertLess(time.perf_counter() - t, 0.1)        # was ~0.12 s on this laptop before the fix


class ReconcileDropsInvalidBars(unittest.TestCase):
    def setUp(self):
        from ml_pipeline import db_manager
        self.dbm = db_manager
        self.tmp = Path(tempfile.mkdtemp()) / "t.db"
        self.patches = [mock.patch.object(db_manager, "DB_PATH", self.tmp)]
        for p in self.patches:
            p.start()
        db_manager._db_ready = False
        db_manager.init_db(force=True)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.dbm._db_ready = False

    @staticmethod
    def _day(d: str, bad: bool) -> pd.DataFrame:
        ts = pd.date_range(f"{d} 09:15", f"{d} 15:25", freq="5min")
        px = 25900 + np.sin(np.arange(len(ts)) / 5) * 30
        df = pd.DataFrame({"timestamp": ts, "open": px, "high": px + 10, "low": px - 10, "close": px + 2,
                           "volume": 0.0, "oi": 0.0})
        if bad:
            i = int(np.where(ts == pd.Timestamp(f"{d} 15:20"))[0][0])
            df.loc[i, "low"] = 25370.0                           # the fake low seen on 1 and 3 Dec
            df = pd.concat([df, pd.DataFrame([{"timestamp": pd.Timestamp(f"{d} 15:35"), "open": 25935.35,
                                               "high": 25935.35, "low": 25935.35, "close": 25935.35,
                                               "volume": 0.0, "oi": 0.0}])], ignore_index=True)
        return df

    def test_reconcile(self):
        from ml_pipeline import live_data_feeder as lf
        d = "2026-12-08"                                          # a Tuesday
        angel_final = self._day(d, bad=True)
        self.dbm.save_candles(angel_final, symbol="NIFTY", timeframe="FIVE_MINUTE")   # what the old code stored
        lf._reconciled_date = None
        with mock.patch.object(lf, "_get_client", lambda: object()), \
                mock.patch.object(lf, "_fetch", lambda *a, **k: angel_final.copy()), \
                mock.patch.object(lf, "_no_session_date", None):
            removed = lf.reconcile_after_close(datetime(2026, 12, 8, 15, 40))
        conn = self.dbm.get_connection()
        rows = dict(conn.execute("SELECT timestamp, low FROM candles WHERE symbol='NIFTY' AND timeframe='FIVE_MINUTE'"
                                 ).fetchall())
        conn.close()
        self.assertEqual(removed, 2)
        self.assertNotIn(f"{d} 15:35:00", rows)
        self.assertNotIn(f"{d} 15:20:00", rows)
        self.assertEqual(len(rows), 74)                           # 75 session bars minus the fake-low 15:20
        self.assertGreater(min(rows.values()), 25800)             # MIN(low) readers no longer see 25,370


class FeederRetries(unittest.TestCase):
    """3. A rate-limited bar is retried at +5/+45/+90/+150 s instead of being given up after one retry."""

    def run_with(self, results, market_open=True):
        from ml_pipeline import live_data_feeder as lf
        clock = {"t": 1000.0}
        calls = []

        def fake_fetch():
            calls.append(clock["t"] - 1000.0)
            clock["t"] += 12.0                                  # a failed round (3 tries + back-off) takes ~12 s
            return results.pop(0)

        def fake_sleep(s):
            clock["t"] += s
        with mock.patch.object(lf, "_fetch_and_save", fake_fetch), \
                mock.patch.object(lf, "_is_market_open", lambda now=None: market_open), \
                mock.patch.object(lf, "_feeder_running", True):
            ok = lf._fetch_with_retries(sleep=fake_sleep, clock=lambda: clock["t"])
        return ok, calls

    def test_success_first_try_makes_one_call(self):
        self.assertEqual(self.run_with([True]), (True, [0.0]))

    def test_retries_same_bar_until_success(self):
        ok, calls = self.run_with([False, False, False, True])
        self.assertTrue(ok)
        self.assertEqual(calls, [0.0, 12.0, 45.0, 90.0])        # +5 s already passed while the first round ran

    def test_gives_up_before_next_bar(self):
        ok, calls = self.run_with([False] * 5)
        self.assertFalse(ok)
        self.assertEqual(calls, [0.0, 12.0, 45.0, 90.0, 150.0])
        self.assertLess(calls[-1] + 15, 303)                    # done before the next bar's fetch (+303 s)

    def test_stops_when_market_closes(self):
        ok, calls = self.run_with([False], market_open=False)
        self.assertEqual((ok, calls), (False, [0.0]))


if __name__ == "__main__":
    unittest.main()
