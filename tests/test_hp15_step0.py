"""Synthetic tests of the HP-15 Step 0 (ml_pipeline/research/hp15_step0/step0.py). No market data is read."""
import json
import math
import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research.hp15_step0 import step0 as s0


def ramp(slope=0.01, base=24000.0):
    return base + slope * np.arange(s0.N_SEC, dtype=float)


class TestSlotStatistic(unittest.TestCase):
    def test_slot_grid(self):
        self.assertEqual(s0.slot_start(0), 900)                        # 09:30
        self.assertEqual(s0.slot_start(21), 900 + 21 * 900)            # 14:45
        self.assertEqual(s0.slot_start(21) + s0.HOLD_S, 20700)         # 15:00
        self.assertEqual(s0.slot_start(-1), 0)                         # 09:15 (momentum control only)

    def test_known_series(self):
        r = s0.slot_returns(ramp(0.01))
        self.assertEqual(len(r), 23)
        np.testing.assert_allclose(r, 9.0)

    def test_last_finite_within_30s(self):
        F = ramp(0.01)
        a = s0.slot_start(2)
        F[a - 25:a + 1] = np.nan                                       # last print 26 s before the start: complete
        r = s0.slot_returns(F)
        self.assertAlmostEqual(r[3], 0.01 * (900 + 26), places=9)
        F2 = ramp(0.01)
        F2[a - 40:a + 1] = np.nan                                      # 41 s stale: incomplete
        self.assertTrue(np.isnan(s0.slot_returns(F2)[3]))
        F3 = ramp(0.01)
        F3[a + 900 - 31:a + 901] = np.nan                              # end stale > 30 s: incomplete
        self.assertTrue(np.isnan(s0.slot_returns(F3)[3]))

    def test_signal_known_values(self):
        hist = []
        for i in range(25):
            row = np.zeros(s0.N_SLOTS)
            row[0] = i + 1.0                                           # 1..25
            row[1] = np.nan if i % 2 else 5.0                          # only 13 complete days: no signal
            row[2] = 3.0 + (1.0 if i % 2 else -1.0)
            hist.append(row)
        sig = s0.signal(hist)
        last20 = np.arange(6, 26, dtype=float)
        self.assertAlmostEqual(sig["m"][0], last20.mean())
        self.assertAlmostEqual(sig["s"][0], last20.std(ddof=1))
        self.assertAlmostEqual(sig["t"][0], last20.mean() / (last20.std(ddof=1) / math.sqrt(20)))
        self.assertTrue(np.isnan(sig["m"][1]) and np.isnan(sig["t"][1]))
        self.assertAlmostEqual(sig["m"][2], 3.0)
        self.assertTrue(np.isnan(sig["t"][3]))                         # zero SD: no t
        self.assertAlmostEqual(sig["M"], np.nanmean(sig["m"]))

    def test_signal_needs_20_complete_past_days(self):
        hist = [np.ones(s0.N_SLOTS) * (1 + 0.1 * i) for i in range(19)]
        self.assertTrue(np.isnan(s0.signal(hist)["m"]).all())
        hist.append(np.ones(s0.N_SLOTS))
        self.assertTrue(np.isfinite(s0.signal(hist)["m"]).all())


class TestRule(unittest.TestCase):
    def test_trade_cap_and_ranking(self):
        t = np.full(s0.N_SLOTS, np.nan)
        m = np.zeros(s0.N_SLOTS)
        t[[0, 1, 2, 3, 4, 5]] = [2.5, -3.0, 2.0, 5.0, 2.5, 1.99]
        m[[0, 1, 2, 3, 4, 5]] = [1, -1, 1, 1, 1, 1]
        picks = s0.select_slots(m, t)
        self.assertEqual(picks, [(0, "CE"), (1, "PE"), (3, "CE")])     # 5, |-3|, then the 2.5 tie -> earlier slot
        self.assertLessEqual(len(picks), 3)

    def test_threshold_inclusive(self):
        t = np.full(s0.N_SLOTS, np.nan)
        m = np.zeros(s0.N_SLOTS)
        t[7], m[7] = -2.0, -0.5
        self.assertEqual(s0.select_slots(m, t), [(7, "PE")])

    def test_drift_benchmark_side(self):
        self.assertEqual(s0.drift_side(0.3), "CE")
        self.assertEqual(s0.drift_side(-0.3), "PE")
        self.assertEqual(s0.drift_side(0.0), "PE")
        self.assertEqual(s0.drift_side(float("nan")), "PE")

    def test_strike(self):
        self.assertEqual(s0.atm_strike(24024.9), 24000.0)
        self.assertEqual(s0.atm_strike(24026.0), 24050.0)


class TestFillsAndCosts(unittest.TestCase):
    def test_today_charges(self):
        self.assertEqual(s0.COST_DAY, "2026-12-16")
        self.assertAlmostEqual(costs.stt_rate(s0.COST_DAY), 0.0015)
        self.assertEqual(s0.LOT, 65)

    def test_fill(self):
        x = np.full(s0.N_SEC, 100.0)
        k = 4
        e, xi = s0.slot_start(k) + 1, s0.slot_start(k) + 900
        x[xi] = 110.0
        f = s0.fill(x, e, xi)
        self.assertAlmostEqual(f["entry"], 100.2)
        self.assertAlmostEqual(f["exit"], 109.8)
        cpu = float(costs.charges_per_unit(100.2, 109.8, "2026-12-16", 65))
        self.assertAlmostEqual(f["net"], 109.8 - 100.2 - cpu)
        self.assertAlmostEqual(cpu, (40 + 0.0015 * 109.8 * 65 + (0.0003503 + 1e-6) * 210 * 65
                                     + 0.18 * (40 + (0.0003503 + 1e-6) * 210 * 65) + 0.00003 * 100.2 * 65) / 65)
        w = s0.fill(x, e, xi, half=0.35)
        self.assertAlmostEqual(w["entry"], 100.35)
        self.assertAlmostEqual(w["exit"], 109.65)

    def test_last_print_before_exit_and_never_dropped(self):
        x = np.full(s0.N_SEC, np.nan)
        e, xi = s0.slot_start(0) + 1, s0.slot_start(0) + 900
        x[e] = 80.0
        x[xi - 300] = 90.0
        f = s0.fill(x, e, xi)
        self.assertAlmostEqual(f["exit"], 89.8)
        self.assertEqual(f["stale_exit_s"], 300)
        x2 = np.full(s0.N_SEC, np.nan)
        x2[e] = 80.0                                                   # nothing after entry: still a trade
        f2 = s0.fill(x2, e, xi)
        self.assertAlmostEqual(f2["exit"], 79.8)
        self.assertTrue(np.isfinite(f2["net"]))
        x3 = np.full(s0.N_SEC, 0.1)                                    # sale floor
        self.assertAlmostEqual(s0.fill(x3, e, xi)["exit"], s0.MIN_SELL)
        x4 = np.full(s0.N_SEC, 100.0)
        x4[xi + 1:] = 500.0                                            # prices after the exit are never used
        self.assertAlmostEqual(s0.fill(x4, e, xi)["exit"], 99.8)

    def test_nearest_strike_on_disk(self):
        e = s0.slot_start(0) + 1
        good = np.full(s0.N_SEC, 50.0)
        bad = np.full(s0.N_SEC, np.nan)
        prices = {24000.0: bad, 23950.0: good, 24050.0: good}
        self.assertEqual(s0.pick_strike(prices, 24000.0, 24010.0, e), (24050.0, True))   # tie: closer to F
        self.assertEqual(s0.pick_strike(prices, 24000.0, 23990.0, e), (23950.0, True))
        self.assertEqual(s0.pick_strike({24000.0: good}, 24000.0, 24000.0, e), (24000.0, False))
        self.assertIsNone(s0.pick_strike({24000.0: bad}, 24000.0, 24000.0, e))
        leg = s0.price_leg({}, prices, "PE", 24000.0, 24010.0, 0)
        self.assertTrue(leg["substituted"])
        self.assertEqual(leg["side"], "PE")


class TestClusteredT(unittest.TestCase):
    def test_hc1_when_every_cluster_is_one_obs(self):
        rng = np.random.default_rng(1)
        n = 60
        x = rng.normal(size=n)
        y = 0.5 * x + rng.normal(size=n) * (1 + np.abs(x))
        X = np.column_stack([np.ones(n), x])
        res = s0.cluster_ols(y, X, np.arange(n))
        b = np.linalg.lstsq(X, y, rcond=None)[0]
        e = y - X @ b
        A = np.linalg.inv(X.T @ X)
        hc0 = A @ (X.T * e ** 2) @ X @ A
        cr1 = hc0 * n / (n - 1) * (n - 1) / (n - 2)                    # = HC1
        np.testing.assert_allclose(res["beta"], b)
        np.testing.assert_allclose(res["se"], np.sqrt(np.diag(cr1)))

    def test_day_shocks_widen_se(self):
        rng = np.random.default_rng(2)
        days, k = 80, 22
        g = np.repeat(np.arange(days), k)
        xd = rng.normal(size=days)                                      # regressor constant within a day
        x = xd[g] + 0.05 * rng.normal(size=days * k)
        y = rng.normal(size=days)[g] * 2.0 + rng.normal(size=days * k)  # common day shock
        X = np.column_stack([np.ones(len(y)), x])
        cl = s0.cluster_ols(y, X, g)
        one = s0.cluster_ols(y, X, np.arange(len(y)))
        self.assertGreater(cl["se"][1], 2.0 * one["se"][1])
        self.assertEqual(cl["clusters"], days)
        self.assertAlmostEqual(cl["t"][1], cl["beta"][1] / cl["se"][1])

    def test_manual_cluster_meat(self):
        y = np.array([1.0, 2.0, 2.5, 4.0, 3.0, 6.5, 7.0])
        x = np.array([0.0, 1.0, 1.5, 2.0, 2.0, 3.0, 4.0])
        g = np.array(["a", "a", "b", "b", "b", "c", "c"])
        X = np.column_stack([np.ones(7), x])
        res = s0.cluster_ols(y, X, g)
        b = np.linalg.solve(X.T @ X, X.T @ y)
        e = y - X @ b
        A = np.linalg.inv(X.T @ X)
        meat = sum(np.outer(X[g == c].T @ e[g == c], X[g == c].T @ e[g == c]) for c in "abc")
        V = 3 / 2 * 6 / 5 * A @ meat @ A
        np.testing.assert_allclose(res["se"], np.sqrt(np.diag(V)))


class TestExpiryExclusion(unittest.TestCase):
    def test_union_of_sources(self):
        tab = {"2026-06-16": {"2026-06-16", "2026-06-23"}, "2026-06-17": {"2026-06-23"}}
        self.assertTrue(s0.is_expiry_day("2026-06-16", {"expiry": "2026-06-23"}, tab)[0])   # table says expiry
        self.assertTrue(s0.is_expiry_day("2026-06-17", {"expiry": "2026-06-17"}, tab)[0])   # meta says expiry
        self.assertFalse(s0.is_expiry_day("2026-06-17", {"expiry": "2026-06-23"}, tab)[0])
        self.assertEqual(s0.is_expiry_day("2026-06-18", {"expiry": "2026-06-23"}, tab), (False, "meta_only"))
        self.assertEqual(s0.is_expiry_day("2026-06-18", {}, tab), (True, "unknown"))
        # weekday is never used: a Monday expiry (holiday-shifted) is caught, a Tuesday non-expiry is not excluded
        self.assertTrue(s0.is_expiry_day("2026-06-22", {"expiry": "2026-06-22"}, {})[0])

    def test_expiry_table_read_only(self):
        import sqlite3
        d = Path(tempfile.mkdtemp(prefix="hp15db_"))
        try:
            p = d / "t.db"
            c = sqlite3.connect(p)
            c.execute("create table option_eod(date text, expiry text, optionType text)")
            c.executemany("insert into option_eod values (?,?,?)", [("2026-06-16", "2026-06-16", "CE"),
                          ("2026-06-17", "2026-06-23", "PE"), ("2026-04-01", "2026-04-07", "CE"),
                          ("2026-06-18", "2026-06-23", "FUT")])
            c.commit()
            c.close()
            self.assertEqual(s0.expiry_table_ro(p), {"2026-06-16": {"2026-06-16"}, "2026-06-17": {"2026-06-23"}})
            with self.assertRaises(sqlite3.OperationalError):
                s0.expiry_table_ro(d / "missing.db")
            self.assertFalse((d / "missing.db").exists())
        finally:
            shutil.rmtree(d, ignore_errors=True)


# ─── end-to-end on synthetic bench files ──────────────────────────────────────────────────────────────────────────
def _days(n):
    out, d = [], date(2026, 5, 14)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def _next_tuesday(day):
    d = date.fromisoformat(day)
    while d.weekday() != 1:
        d += timedelta(days=1)
    return d.isoformat()


def _make_F(seed, strong_slot=5, drift=30.0):
    rng = np.random.default_rng(seed)
    steps = rng.normal(0, 0.3, s0.N_SEC)
    a = s0.slot_start(strong_slot)
    steps[a + 1:a + 901] += drift / 900.0
    return 24000.0 + np.cumsum(steps)


class Synthetic:
    def __init__(self, n_days=32, future_shift=None):
        self.root = Path(tempfile.mkdtemp(prefix="hp15_"))
        self.bench = self.root / "bench"
        self.out = self.root / "out"
        self.bench.mkdir()
        self.days = _days(n_days)
        self.table, self.F = {}, {}
        for i, d in enumerate(self.days):
            F = _make_F(100 + i)
            if future_shift is not None and i >= future_shift:
                F = F + np.linspace(0, 500, s0.N_SEC)                   # alter the future only
            self.F[d] = F
            exp = d if date.fromisoformat(d).weekday() == 1 else _next_tuesday(d)
            self.table[d] = {exp}
            pd.to_pickle({"version": 1, "F": F, "table": None,
                          "meta": {"day": d, "expiry": exp, "expiry_day": exp == d}}, self.bench / f"{d}.pkl")

    def loader(self, day):
        F = self.F[day]
        calls, puts = {}, {}
        for K in np.arange(23000.0, 25550.0, 50.0):
            calls[float(K)] = np.maximum(100.0 + 0.5 * (F - K), 0.05)
            puts[float(K)] = np.maximum(100.0 - 0.5 * (F - K), 0.05)
        return calls, puts, _next_tuesday(day) if date.fromisoformat(day).weekday() != 1 else day

    def run(self, **kw):
        args = dict(bench_dir=self.bench, out_dir=self.out, now=datetime(2026, 12, 16, 19, 30),
                    price_loader=self.loader, expiry_table=self.table, expected_days=None, score_from=self.days[20])
        args.update(kw)
        return s0.run(**args)

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.syn = Synthetic()

    def tearDown(self):
        self.syn.close()

    def test_run_and_outputs(self):
        calls = []
        real = s0.price_leg

        def spy(c, p, side, K, f0, k):
            calls.append((side, k))
            return real(c, p, side, K, f0, k)

        with mock.patch.object(s0, "price_leg", side_effect=spy):
            rep = self.syn.run()
        scored = [d for d in self.syn.days[20:] if date.fromisoformat(d).weekday() != 1]
        self.assertEqual(rep["data"]["scored_days"], len(scored))
        self.assertTrue((self.syn.out / "report.json").exists() and (self.syn.out / "summary.md").exists())
        json.loads((self.syn.out / "report.json").read_text(encoding="utf-8"))
        n = rep["S2"]["trades"]
        self.assertGreaterEqual(n, len(scored))                         # the strong slot fires every scored day
        self.assertLessEqual(n, 3 * len(scored))                        # cap
        self.assertGreater(rep["S2"]["mean_net"], 0)
        self.assertGreater(rep["S1"]["beta_s"], 0)
        self.assertEqual(rep["verdict"], "FAIL")                        # G2: far fewer than 80 trades
        self.assertFalse(rep["gate"]["G2_trades"])
        self.assertIn("TOO_FEW", rep["note"])
        self.assertTrue(("CE", 5) in calls)
        self.assertNotIn("per_slot", json.dumps(rep))
        self.assertEqual(rep["fixed"]["stt_rate"], 0.0015)

    def test_expiry_days_give_no_trades_but_feed_history(self):
        traded_days, hist_lens = [], []
        real_loader, real_signal = self.syn.loader, s0.signal

        def loader(day):
            traded_days.append(day)
            return real_loader(day)

        def sig(history, n_past=s0.N_PAST):
            hist_lens.append(len(history))
            return real_signal(history, n_past)

        with mock.patch.object(s0, "signal", side_effect=sig):
            self.syn.run(price_loader=loader)
        self.assertTrue(traded_days)
        self.assertFalse([d for d in traded_days if date.fromisoformat(d).weekday() == 1])
        idx = [self.syn.days.index(d) for d in self.syn.days[20:] if date.fromisoformat(d).weekday() != 1]
        self.assertEqual(hist_lens, idx)                               # history = every earlier day, Tuesdays included

    def test_future_perturbation_does_not_change_past_signals(self):
        def capture(syn):
            got = {}
            real = s0.signal

            def sig(history, n_past=s0.N_PAST):
                r = real(history, n_past)
                got[len(history)] = (r["t"].copy(), r["M"])
                return r

            with mock.patch.object(s0, "signal", side_effect=sig):
                syn.run()
            return got

        a = capture(self.syn)
        other = Synthetic(future_shift=26)
        try:
            b = capture(other)
        finally:
            other.close()
        for i in a:
            if i <= 26:                                                 # signal of day i uses days < i only
                np.testing.assert_array_equal(a[i][0], b[i][0])
        self.assertTrue(any(not np.array_equal(a[i][0], b[i][0], equal_nan=True) for i in a if i > 27))


class TestGuards(unittest.TestCase):
    def setUp(self):
        self.syn = Synthetic(n_days=22)

    def tearDown(self):
        self.syn.close()

    def test_single_run(self):
        self.syn.run()
        with self.assertRaises(s0.Step0Error):
            self.syn.run()

    def test_marker_blocks_rerun_after_crash(self):
        self.syn.out.mkdir(parents=True)
        (self.syn.out / s0.MARKER_NAME).write_text("{}")
        with self.assertRaises(s0.Step0Error):
            self.syn.run()

    def test_report_exists_refused_before_any_read(self):
        self.syn.out.mkdir(parents=True)
        (self.syn.out / s0.REPORT_NAME).write_text("{}")
        with mock.patch.object(s0, "load_bench_day", side_effect=AssertionError("read")):
            with self.assertRaises(s0.Step0Error):
                self.syn.run()

    def test_market_hours(self):
        self.assertTrue(s0.market_hours(datetime(2026, 12, 16, 9, 0)))
        self.assertTrue(s0.market_hours(datetime(2026, 12, 16, 15, 44)))
        self.assertFalse(s0.market_hours(datetime(2026, 12, 16, 15, 45)))
        self.assertFalse(s0.market_hours(datetime(2026, 12, 16, 8, 59)))
        self.assertFalse(s0.market_hours(datetime(2026, 12, 19, 12, 0)))   # Saturday
        with mock.patch.object(s0, "load_bench_day", side_effect=AssertionError("read")):
            with self.assertRaises(s0.Step0Error):
                self.syn.run(now=datetime(2026, 12, 16, 12, 0))
        self.assertFalse((self.syn.out / s0.MARKER_NAME).exists())

    def test_bench_range_and_count(self):
        pd.to_pickle({"F": np.zeros(3)}, self.syn.bench / "2026-05-12.pkl")   # protected range
        with self.assertRaises(s0.Step0Error):
            s0.bench_days(self.syn.bench, None)
        (self.syn.bench / "2026-05-12.pkl").unlink()
        with self.assertRaises(s0.Step0Error):
            s0.bench_days(self.syn.bench, 132)


if __name__ == "__main__":
    unittest.main()
