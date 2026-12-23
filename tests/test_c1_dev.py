"""Synthetic tests of C1-DEV (ml_pipeline/research/c1_dev/step.py). No market data is read."""
import gzip
import json
import math
import shutil
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research.c1_dev import step as c1
from ml_pipeline.research.struct_l1 import step as sl

AFTER_CLOSE = datetime(2026, 12, 16, 19, 30)          # Wednesday evening


# ─── synthetic world ────────────────────────────────────────────────────────────────────────────────────────────
def weekdays(first: str, n: int):
    d, out = date.fromisoformat(first), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def tuesdays_from(d: date, n=3):
    out, x = [], d
    while len(out) < n:
        if x.weekday() == 1:
            out.append(x)
        x += timedelta(days=1)
    return out


def make_db(path: Path, spot_by_day, extra_days=()):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE candles (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, timeframe TEXT "
                "NOT NULL, timestamp DATETIME NOT NULL, open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, "
                "close REAL NOT NULL, volume REAL, oi REAL, createdAt DATETIME DEFAULT CURRENT_TIMESTAMP, "
                "UNIQUE(symbol, timeframe, timestamp))")
    con.execute("CREATE TABLE option_eod (date TEXT, expiry TEXT, optionType TEXT)")
    con.execute("CREATE TABLE option_contracts (expiry TEXT, instrument TEXT)")
    rows = []
    for d, closes in list(spot_by_day.items()) + [(d, np.full(375, 99999.0)) for d in extra_days]:
        t0 = datetime.fromisoformat(f"{d} 09:15:00")
        for m, c in enumerate(closes):
            if np.isfinite(c):
                ts = (t0 + timedelta(minutes=m)).strftime("%Y-%m-%d %H:%M:%S")
                rows.append(("NIFTY", "ONE_MINUTE", ts, c, c, c, c))
    con.executemany("INSERT INTO candles (symbol, timeframe, timestamp, open, high, low, close) VALUES "
                    "(?,?,?,?,?,?,?)", rows)
    eod = []
    for d in list(spot_by_day) + list(extra_days):
        for e in tuesdays_from(date.fromisoformat(d)):
            for ot in ("CE", "PE"):
                eod.append((d, e.isoformat(), ot))
    con.executemany("INSERT INTO option_eod VALUES (?,?,?)", eod)
    con.commit()
    con.close()


class World:
    """30 weekdays 2026-10-19 .. 2026-11-27 (Tuesday expiries -> 6 expiry days, 24 eligible, 4 scored), Black-76
    option prices whose IV = 0.12 - 2 x (30-min log return) + noise, so beta < 0 and |z| >= 1 fires about 1 / 3."""

    def __init__(self, root: Path, n_days=30, seed=3, drop_pe=False, every=10):
        self.root = Path(root)
        self.breeze = self.root / "breeze_1s"
        self.flow = self.root / "flow_1s"
        self.db = self.root / "custom.db"
        self.breeze.mkdir(parents=True)
        self.flow.mkdir(parents=True)
        self.days = weekdays("2026-10-19", n_days)
        rng = np.random.default_rng(seed)
        spot_by_day = {}
        self.paths = {}
        for d in self.days:
            S = 25000 + np.cumsum(rng.normal(0, 0.6, sl.N_SEC))
            spot_by_day[d] = S[59::60][:375].copy()
            self.paths[d] = S
            exp = [e for e in tuesdays_from(date.fromisoformat(d)) if e.isoformat() >= d]
            dd = date.fromisoformat(d)
            expiry = (exp[1] if exp[0] == dd else exp[0]).isoformat()   # skip0
            self._write_day(d, expiry, S, rng, drop_pe, every)
        # a protected-period folder that must never be listed / read, and a Muhurat-like Sunday folder
        bad = self.breeze / "2026-12-16"
        bad.mkdir()
        (bad / "_complete").write_text("x")
        (bad / "CE_25000_2026-12-22.csv.gz").write_bytes(b"not a gzip")
        sun = self.breeze / "2026-11-08"
        sun.mkdir()
        (sun / "_complete").write_text("x")
        spot_by_day_sorted = dict(sorted(spot_by_day.items()))
        make_db(self.db, spot_by_day_sorted, extra_days=("2026-12-07", "2026-12-16"))
        if "2026-11-25" in self.paths:
            self._write_flow("2026-11-25")

    def _iv_path(self, S, rng):
        lr = np.log(S)
        r30 = np.zeros_like(lr)
        r30[1800:] = lr[1800:] - lr[:-1800]
        noise = np.repeat(rng.normal(0, 0.004, sl.N_SEC // 600 + 1), 600)[:sl.N_SEC]
        return 0.12 - 2.0 * r30 + noise

    def _write_day(self, d, expiry, S, rng, drop_pe, every):
        ddir = self.breeze / d
        ddir.mkdir()
        (ddir / "_complete").write_text("x")
        iv = self._iv_path(S, rng)
        self.ivs = getattr(self, "ivs", {})
        self.ivs[d] = iv
        lab = np.arange(0, sl.N_SEC - 1, every)
        tau = sl.tau_years(d, expiry, lab + 1)
        t0 = pd.Timestamp(f"{d} 09:15:00")
        stamps = [(t0 + pd.Timedelta(seconds=int(i))).strftime("%Y-%m-%d %H:%M:%S") for i in lab]
        lo, hi = 50 * math.floor(S.min() / 50) - 100, 50 * math.ceil(S.max() / 50) + 100
        for k in range(int(lo), int(hi) + 1, 50):
            for side in ("CE", "PE"):
                if drop_pe and side == "PE":
                    continue
                px = sl.b76(S[lab], float(k), iv[lab] * np.sqrt(tau), side == "CE")
                df = pd.DataFrame({"datetime": stamps, "close": np.round(px, 2), "volume": 10,
                                   "open_interest": 1})
                df.to_csv(ddir / f"{side}_{k}_{expiry}.csv.gz", index=False, compression="gzip")
        pd.DataFrame({"datetime": stamps[:3], "close": 1.0}).to_csv(ddir / f"FUT_{expiry}.csv.gz", index=False,
                                                                   compression="gzip")
        self.expiry = getattr(self, "expiry", {})
        self.expiry[d] = expiry

    def _write_flow(self, d):
        S = self.paths[d]
        expiry = self.expiry[d]
        iv = self.ivs[d]
        secs = np.arange(0, sl.N_SEC, 5)
        t0 = pd.Timestamp(f"{d} 09:15:00")
        ts = [(t0 + pd.Timedelta(seconds=int(i))).strftime("%Y-%m-%d %H:%M:%S") for i in secs]
        tau = sl.tau_years(d, expiry, secs)
        frames = [pd.DataFrame({"ts": ts, "token": "IDX", "kind": "IDX", "strike": np.nan, "expiry": "",
                                "ltp": S[secs], "best_bid": np.nan, "best_ask": np.nan, "volume": np.nan})]
        for k in range(24850, 25151, 50):
            for side in ("CE", "PE"):
                mid = sl.b76(S[secs], float(k), iv[secs] * np.sqrt(tau), side == "CE")
                frames.append(pd.DataFrame({"ts": ts, "token": f"{side}{k}", "kind": side, "strike": float(k),
                                            "expiry": expiry, "ltp": mid, "best_bid": mid - 0.2,
                                            "best_ask": mid + 0.2, "volume": np.arange(len(secs)) * 65.0}))
        pd.concat(frames).to_csv(self.flow / f"{d}.csv.gz", index=False, compression="gzip")


# ─── unit tests ─────────────────────────────────────────────────────────────────────────────────────────────────
class TestFrozenDesign(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(c1.SLOT_CLOCKS, ("10:15", "10:45", "11:15", "11:45", "12:15", "12:45", "13:15"))
        self.assertEqual(c1.SLOT_I, (3600, 5400, 7200, 9000, 10800, 12600, 14400))
        self.assertEqual((c1.LOOKBACK_S, c1.HOLD_S, c1.Z_THR, c1.N_FIT_DAYS, c1.MIN_SLOT_ROWS), (1800, 1800, 1.0, 20, 15))
        self.assertEqual((c1.INPUT_END_LAG_S, c1.INPUT_WIN_S, c1.ENTRY_DELAY_S), (60, 60, 1))
        self.assertEqual((c1.D1_FIRST, c1.D1_LAST, c1.SPOT_CAP), ("2026-05-14", "2026-12-04", "2026-12-04"))
        self.assertEqual((c1.D2_FIRST, c1.D2_LAST), ("2026-11-25", "2026-12-04"))
        self.assertEqual((c1.BETA_NEG_MIN, c1.FIRE_LO, c1.FIRE_HI, c1.IV_NAN_MAX), (0.50, 0.20, 0.55, 0.10))
        self.assertEqual((c1.G0_MIN, c1.G1_BA, c1.G1_SIDE, c1.G2_MIN, c1.G3_HALF, c1.G3_MONTH_MIN),
                         (150, 0.530, 0.50, 1.5, 0.50, 15))
        self.assertEqual(c1.HALF_SPREAD, {("CE", "1-2"): 0.125, ("CE", "3-4"): 0.177, ("CE", "5-8"): 0.251,
                                          ("PE", "1-2"): 0.108, ("PE", "3-4"): 0.164, ("PE", "5-8"): 0.203})
        self.assertEqual((c1.COST_DAY, c1.LOT, c1.SPREAD_MULTS), ("2026-12-16", 65, (1, 2)))
        self.assertFalse(hasattr(c1, "HOLD_60"))

    def test_dte_group(self):
        self.assertEqual([c1.dte_group(x) for x in (1, 2, 3, 4, 5, 6, 7, 8)],
                         ["1-2", "1-2", "3-4", "3-4", "5-8", "5-8", "5-8", "5-8"])
        self.assertIsNone(c1.dte_group(0))
        self.assertIsNone(c1.dte_group(9))

    def test_side_mapping(self):
        self.assertEqual(c1.side_from_z(1.0), "PE")
        self.assertEqual(c1.side_from_z(2.5), "PE")
        self.assertEqual(c1.side_from_z(-1.0), "CE")
        self.assertEqual(c1.side_from_z(-3.0), "CE")
        self.assertIsNone(c1.side_from_z(0.999))
        self.assertIsNone(c1.side_from_z(-0.999))
        self.assertIsNone(c1.side_from_z(float("nan")))
        self.assertEqual(c1.opposite("PE"), "CE")

    def test_direction_hit_and_ba(self):
        self.assertEqual(c1.direction_hit("CE", 100, 101), 1)
        self.assertEqual(c1.direction_hit("CE", 100, 99), 0)
        self.assertEqual(c1.direction_hit("PE", 100, 99), 1)
        self.assertEqual(c1.direction_hit("PE", 100, 101), 0)
        self.assertIsNone(c1.direction_hit("PE", 100, 100))          # exact zero excluded
        self.assertIsNone(c1.direction_hit("PE", np.nan, 100))
        self.assertAlmostEqual(c1.balanced_accuracy([1, 1, 0, 0], [1, 1, 1, 0]), 0.5 * (0.5 + 0.75))
        self.assertTrue(np.isnan(c1.balanced_accuracy([], [1])))
        # BA cancels drift: an always-up period, a coin-flip rule -> PE 0, CE 1 -> 0.5
        self.assertAlmostEqual(c1.balanced_accuracy([0] * 10, [1] * 3), 0.5)

    def test_net_per_unit(self):
        n, b, s = c1.net_per_unit(100.0, 110.0, 0.2)
        self.assertAlmostEqual(b, 100.2)
        self.assertAlmostEqual(s, 109.8)
        self.assertAlmostEqual(n, 109.8 - 100.2 - costs.charges_per_unit(100.2, 109.8, "2026-12-16", 65))
        n, b, s = c1.net_per_unit(1.0, 0.1, 0.2)                    # sell floor 0.05
        self.assertAlmostEqual(s, 0.05)


class TestInputs(unittest.TestCase):
    def test_spot_at_minute_ending(self):
        closes = np.arange(375, dtype=float)
        # t = 10:15 -> t - 60 = 10:14:00 -> minute ending 10:14:00 = candle labelled 10:13 (index 58)
        self.assertEqual(c1.spot_at(closes, 3600 - 60), 58.0)
        self.assertEqual(c1.spot_at(closes, 3600 - 1800 - 60), 28.0)        # 09:43 candle
        self.assertEqual(c1.spot_at(closes, 3600), 59.0)                    # S_e: minute ending at t (10:14 candle)
        self.assertEqual(c1.spot_at(closes, 3600 + 1800), 89.0)             # S_x: 10:44 candle
        self.assertTrue(np.isnan(c1.spot_at(closes, 0)))
        self.assertTrue(np.isnan(c1.spot_at(None, 3600)))
        with self.assertRaises(c1.C1Error):
            c1.spot_at(closes, 3601)

    def test_window_is_t_minus_120_to_t_minus_60(self):
        t = 7200
        px = np.full(sl.N_SEC, np.nan)
        px[t - 119:t - 59] = 50.0                        # seconds t-119 .. t-60 inclusive = (t-120, t-60]
        self.assertEqual(c1.window_median(px, t), 50.0)
        px2 = px.copy()
        px2[t - 59:] = 1e6                               # anything after t - 60 is ignored
        px2[:t - 119] = -1e6                             # anything at or before t - 120 is ignored
        self.assertEqual(c1.window_median(px2, t), 50.0)
        px3 = px.copy()
        px3[t - 60] = np.nan                             # a hole inside the window -> NaN input
        self.assertTrue(np.isnan(c1.window_median(px3, t)))
        px4 = px.copy()
        px4[t - 119:t - 59] = np.arange(60.0)
        self.assertEqual(c1.window_median(px4, t), 29.5)

    def test_parity_iv_recovers_sigma_trading_time(self):
        day, exp, i = "2026-11-25", "2026-12-01", 3540
        tau = float(sl.tau_years(day, exp, i))
        # trading time: 4 business days after the 25th up to the 1st incl. -> ((22500-3540) + 4*22500) / (252*22500)
        self.assertAlmostEqual(tau, ((22500 - 3540) + 22500 * 4) / (252 * 22500))
        F, K, sig = 25030.0, 25000.0, 0.13
        C = float(sl.b76(F, K, sig * math.sqrt(tau), True))
        P = float(sl.b76(F, K, sig * math.sqrt(tau), False))
        iv, FK = c1.parity_iv(C, P, K, day, exp, i)
        self.assertAlmostEqual(FK, F, places=6)
        self.assertAlmostEqual(iv, sig, places=4)
        self.assertTrue(np.isnan(c1.parity_iv(np.nan, P, K, day, exp, i)[0]))

    def test_slot_inputs_use_own_strikes_and_lag(self):
        day, exp = "2026-11-25", "2026-12-01"
        closes = np.full(375, np.nan)
        t = 3600
        closes[58] = 25012.0                     # S(t): K = 25000
        closes[28] = 25080.0                     # S(t - 30 min): K0 = 25100
        closes[59] = 1e9                         # minute ending at t must not be used as an input
        seen = []

        def get_px(side, k):
            seen.append((side, k))
            px = np.full(sl.N_SEC, np.nan)
            F = 25012.0 if k == 25000 else 25080.0
            tau = float(sl.tau_years(day, exp, 0))
            px[:] = float(sl.b76(F, k, 0.12 * math.sqrt(tau), side == "CE"))
            return px

        row = c1.slot_inputs(day, exp, closes, get_px, t)
        self.assertEqual((row["K"], row["K0"]), (25000.0, 25100.0))
        self.assertAlmostEqual(row["r"], math.log(25012.0) - math.log(25080.0))
        self.assertEqual(set(seen), {("CE", 25000.0), ("PE", 25000.0), ("CE", 25100.0), ("PE", 25100.0)})
        self.assertIsNone(row["reason"])
        self.assertTrue(np.isfinite(row["div"]))
        closes[28] = np.nan
        row = c1.slot_inputs(day, exp, closes, get_px, t)
        self.assertEqual(row["reason"], "no_spot")
        row = c1.slot_inputs(day, exp, np.where(np.isnan(closes), 25080.0, closes), lambda s, k: None, t)
        self.assertEqual(row["reason"], "iv_nan")
        self.assertEqual(row["iv_status"], ["no_option_price", "no_option_price"])


class TestFit(unittest.TestCase):
    def test_fit_days_strictly_before_and_twenty(self):
        el = [f"2026-06-{d:02d}" for d in range(1, 26)]
        self.assertIsNone(c1.fit_days_for(el, "2026-06-20"))           # only 19 before
        fd = c1.fit_days_for(el, "2026-06-21")
        self.assertEqual(len(fd), 20)
        self.assertEqual(fd[-1], "2026-06-20")
        self.assertNotIn("2026-06-21", fd)
        fd = c1.fit_days_for(el, "2026-06-25")
        self.assertEqual((fd[0], fd[-1]), ("2026-06-05", "2026-06-24"))
        self.assertTrue(all(d < "2026-06-25" for d in fd))
        # an expiry day is not in `eligible`, so the 20 days reach one day further back
        el2 = [d for d in el if d != "2026-06-02"]
        fd = c1.fit_days_for(el2, "2026-06-22")
        self.assertEqual(len(fd), 20)
        self.assertNotIn("2026-06-02", fd)
        self.assertEqual((fd[0], fd[-1]), ("2026-06-01", "2026-06-21"))
        # the fit never sees the decision day: changing that day's rows leaves the fit rows unchanged
        self.assertNotIn("2026-06-22", fd)

    def test_ols_recovers_and_per_slot_sd(self):
        rng = np.random.default_rng(1)
        rows = []
        a = [0.01 * k for k in range(7)]
        for k in range(7):
            for _ in range(20):
                r = rng.normal(0, 0.002)
                rows.append((k, a[k] - 3.0 * r + rng.normal(0, 0.0002 * (k + 1)), r))
        f = c1.fit_day(rows)
        self.assertTrue(f["ok"])
        self.assertAlmostEqual(f["beta"], -3.0, delta=0.15)
        X = np.zeros((len(rows), 8)); X[np.arange(len(rows)), [x[0] for x in rows]] = 1; X[:, 7] = [x[2] for x in rows]
        ref = np.linalg.lstsq(X, np.array([x[1] for x in rows]), rcond=None)[0]
        self.assertAlmostEqual(f["beta"], ref[7], places=10)
        for k in range(7):
            self.assertAlmostEqual(f["a"][k], ref[k], places=10)
        self.assertGreater(f["sd"][6], 3 * f["sd"][0])                # same-clock scaling
        self.assertTrue(all(f["slot_ok"]))
        # manual per-slot SD of residuals
        s = np.array([x[0] for x in rows]); y = np.array([x[1] for x in rows]); r = np.array([x[2] for x in rows])
        e = y - np.array(f["a"])[s] - f["beta"] * r
        self.assertAlmostEqual(f["sd"][3], float(np.std(e[s == 3], ddof=1)), places=10)
        z = c1.zscore(f, 3, rows[60][1], rows[60][2])
        self.assertAlmostEqual(z, (rows[60][1] - f["a"][3] - f["beta"] * rows[60][2]) / f["sd"][3])

    def test_slot_needs_15_rows(self):
        rng = np.random.default_rng(2)
        rows = [(k, rng.normal(), rng.normal()) for k in range(7) for _ in range(15)]
        rows = [x for x in rows if not (x[0] == 2)] + [(2, rng.normal(), rng.normal()) for _ in range(14)]
        rows.append((4, np.nan, 0.1))                                  # NaN rows do not count
        f = c1.fit_day(rows)
        self.assertEqual(f["n_slot"][2], 14)
        self.assertFalse(f["slot_ok"][2])
        self.assertTrue(f["slot_ok"][4])
        self.assertEqual(f["n_slot"][4], 15)
        self.assertTrue(np.isnan(c1.zscore(f, 2, 0.1, 0.1)))
        self.assertTrue(np.isfinite(c1.zscore(f, 4, 0.1, 0.1)))


class TestGatesAndStageA(unittest.TestCase):
    months = {"2026-07": (30, 0.6), "2026-08": (30, 0.6), "2026-09": (30, 0.4)}

    def test_pass(self):
        g = c1.gates(200, 0.56, 0.55, 0.57, 1.6, [0.55, 0.57], self.months)
        self.assertEqual(g["verdict"], "PASS")
        self.assertEqual((g["G3_months_counted"], g["G3_months_needed"], g["G3_months_won"]), (3, 2, 2))

    def test_too_few(self):
        g = c1.gates(149, 0.7, 0.7, 0.7, 5.0, [0.7, 0.7], self.months)
        self.assertEqual(g["verdict"], "TOO_FEW")
        self.assertFalse(g["G0"])
        self.assertEqual(c1.gates(150, 0.56, 0.55, 0.57, 1.6, [0.55, 0.57], self.months)["verdict"], "PASS")

    def test_each_gate_fails(self):
        base = dict(n_scored=200, ba=0.56, acc_pe=0.55, acc_ce=0.57, g2_mean=1.6, ba_halves=[0.55, 0.57],
                    month_acc=self.months)
        for k, v, gate in (("ba", 0.529, "G1"), ("acc_pe", 0.499, "G1"), ("acc_ce", 0.49, "G1"),
                           ("g2_mean", 1.49, "G2"), ("ba_halves", [0.55, 0.50], "G3"),
                           ("month_acc", {"2026-07": (30, 0.6), "2026-08": (30, 0.4), "2026-09": (30, 0.4)}, "G3"),
                           ("month_acc", {"2026-07": (14, 0.9)}, "G3"), ("ba", float("nan"), "G1")):
            kw = dict(base)
            kw[k] = v
            g = c1.gates(**kw)
            self.assertFalse(g[gate], (k, v))
            self.assertEqual(g["verdict"], "FAIL", (k, v))
        # boundary values are inclusive where the spec says >=
        self.assertTrue(c1.gates(200, 0.530, 0.50, 0.50, 1.5, [0.51, 0.51], self.months)["G1"])
        self.assertTrue(c1.gates(200, 0.530, 0.50, 0.50, 1.5, [0.51, 0.51], self.months)["G2"])
        # months with < 15 trades are not counted: 2 counted, need ceil(4/3) = 2
        m = {"a": (20, 0.6), "b": (20, 0.6), "c": (10, 0.1)}
        g = c1.gates(200, 0.56, 0.55, 0.57, 1.6, [0.55, 0.57], m)
        self.assertEqual((g["G3_months_counted"], g["G3_months_needed"]), (2, 2))
        self.assertTrue(g["G3"])
        m = {"a": (20, 0.6), "b": (20, 0.6), "c": (20, 0.6), "d": (20, 0.4)}   # need ceil(8/3) = 3
        self.assertEqual(c1.gates(200, 0.56, 0.55, 0.57, 1.6, [0.55, 0.57], m)["G3_months_needed"], 3)
        self.assertTrue(c1.gates(200, 0.56, 0.55, 0.57, 1.6, [0.55, 0.57], m)["G3"])

    def test_stage_a_stop(self):
        self.assertEqual(c1.stage_a_stop(0.5, 0.20, 0.10), [])
        self.assertEqual(c1.stage_a_stop(0.9, 0.55, 0.0), [])
        self.assertEqual(len(c1.stage_a_stop(0.49, 0.3, 0.0)), 1)
        self.assertEqual(len(c1.stage_a_stop(0.9, 0.19, 0.0)), 1)
        self.assertEqual(len(c1.stage_a_stop(0.9, 0.56, 0.0)), 1)
        self.assertEqual(len(c1.stage_a_stop(0.9, 0.3, 0.101)), 1)
        self.assertEqual(len(c1.stage_a_stop(float("nan"), float("nan"), float("nan"))), 3)


class TestGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_spot_sql_cap(self):
        db = self.tmp / "x.db"
        make_db(db, {"2026-12-03": np.full(375, 25000.0), "2026-12-04": np.full(375, 25001.0)},
                extra_days=("2026-12-05", "2026-12-16", "2026-12-17"))
        spot = c1.load_spot(db)
        self.assertEqual(sorted(spot), ["2026-12-03", "2026-12-04"])
        self.assertTrue(all(d <= "2026-12-04" for d in spot))
        with self.assertRaises(c1.C1Error):
            c1.load_spot(db, cap="2026-12-16")
        tab = c1.expiry_table_ro(db)
        self.assertTrue(all(k <= date(2026, 12, 4) for k in tab if k != "_registered"))
        # read-only connection: a write must fail
        con = c1._ro(db)
        with self.assertRaises(sqlite3.OperationalError):
            con.execute("INSERT INTO option_contracts VALUES ('2026-12-01','OPTIDX')")
        con.close()

    def test_sql_text_has_cap(self):
        import inspect
        src = inspect.getsource(c1.load_spot)
        self.assertIn("date(timestamp) <= ?", src)
        self.assertIn("mode=ro", inspect.getsource(c1._ro))

    def test_folder_listing_and_flow_guard(self):
        for d in ("2026-05-13", "2026-05-14", "2026-12-04", "2026-12-05", "2026-12-16"):
            (self.tmp / d).mkdir()
            (self.tmp / d / "_complete").write_text("x")
        (self.tmp / "2026-06-01").mkdir()                         # incomplete
        self.assertEqual(c1.list_d1_folders(self.tmp), ["2026-05-14", "2026-12-04"])
        for d in ("2026-11-24", "2026-12-05", "2026-12-16"):
            with self.assertRaises(c1.C1Error):
                c1.guard_flow_day(d)
        c1.guard_flow_day("2026-11-25")
        c1.guard_flow_day("2026-12-04")
        with self.assertRaises(sl.StructError):
            sl.guard_path(Path("data/breeze_1s/2026-06-01/FUT_2026-06-30.csv.gz"), "breeze")
        with self.assertRaises(sl.StructError):
            sl.guard_path(Path("data/breeze_1s/2026-12-16/CE_25000_2026-12-22.csv.gz"), "breeze")

    def test_day_status(self):
        t = {date(2026, 6, 2): [date(2026, 6, 2), date(2026, 6, 9)], date(2026, 6, 3): [date(2026, 6, 9)]}
        self.assertEqual(c1.day_status("2026-06-02", t), "expiry_day")
        self.assertEqual(c1.day_status("2026-06-03", t), "eligible")
        self.assertEqual(c1.day_status("2026-06-04", t), "no_bhavcopy")
        self.assertEqual(c1.day_status("2026-11-08", t), "not_regular")         # Sunday (Muhurat)

    def test_market_hours_refused(self):
        for now in (datetime(2026, 12, 16, 9, 0), datetime(2026, 12, 16, 12, 0), datetime(2026, 12, 16, 15, 44)):
            with self.assertRaises(c1.C1Error):
                c1.run(out_dir=self.tmp / "o", now=now, breeze_dir=self.tmp, expected_folders=None)
            self.assertFalse((self.tmp / "o" / c1.MARKER_NAME).exists())
        # 15:45 is outside, Saturday noon is outside (it proceeds to the folder-count check)
        with self.assertRaises(c1.C1Error) as cm:
            c1.run(out_dir=self.tmp / "o", now=datetime(2026, 12, 19, 12, 0), breeze_dir=self.tmp,
                   expected_folders=999)
        self.assertIn("expected 999", str(cm.exception))


# ─── end to end on the synthetic world ──────────────────────────────────────────────────────────────────────────
class TestEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.w = World(cls.tmp / "w")
        cls.out = cls.tmp / "out"
        cls.rep = c1.run(out_dir=cls.out, now=AFTER_CLOSE, breeze_dir=cls.w.breeze, flow_dir=cls.w.flow,
                         db_path=cls.w.db, expected_folders=None, n_boot=200)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_marker(self):
        m = json.loads((self.out / c1.MARKER_NAME).read_text())
        import hashlib
        self.assertEqual(m["script_sha256"], hashlib.sha256(Path(c1.__file__).read_bytes()).hexdigest())
        self.assertIn("git_head", m)
        self.assertEqual(m["started_at"], AFTER_CLOSE.isoformat(timespec="seconds"))
        for name in (c1.STAGE_A_NAME, c1.STAGE_B_NAME, c1.REPORT_NAME, c1.SUMMARY_NAME):
            self.assertTrue((self.out / name).exists(), name)

    def test_single_run(self):
        with self.assertRaises(c1.C1Error):
            c1.run(out_dir=self.out, now=AFTER_CLOSE, breeze_dir=self.w.breeze, flow_dir=self.w.flow,
                   db_path=self.w.db, expected_folders=None)
        with self.assertRaises(c1.C1Error):                       # even with a note: Stage B started
            c1.run(out_dir=self.out, now=AFTER_CLOSE, breeze_dir=self.w.breeze, flow_dir=self.w.flow,
                   db_path=self.w.db, expected_folders=None, rerun_note="x")

    def test_days(self):
        a = self.rep["stage_a"]["days"]
        self.assertEqual(a["d1_complete_folders"], 31)               # 30 weekdays + the Sunday; 12-16 not listed
        self.assertEqual(a["excluded"], {"expiry_day": 6, "not_regular": 1})
        self.assertEqual(a["eligible"], 24)
        self.assertEqual(a["scored_days"], 4)
        self.assertEqual(a["first_scored"], "2026-11-23")

    def test_no_trade_on_expiry_or_warmup(self):
        days = {t["day"] for t in self.rep["trade_rows"]}
        self.assertTrue(days <= {"2026-11-23", "2026-11-25", "2026-11-26", "2026-11-27"})
        self.assertNotIn("2026-11-24", days)                       # Tuesday expiry

    def test_stage_a_values(self):
        a = self.rep["stage_a"]
        self.assertFalse(a["stopped"])
        self.assertEqual(a["beta"]["fits"], 4)
        self.assertEqual(a["beta"]["neg_share"], 1.0)
        self.assertLess(a["beta"]["median"], 0)
        self.assertEqual(a["iv_nan_share"]["all_eligible_days"], 0.0)
        self.assertEqual(a["decisions"]["slot_days"], 28)
        self.assertEqual(a["valid_decision_share"], 1.0)

    def test_trades_consistent(self):
        rep = self.rep
        for t in rep["trade_rows"]:
            self.assertEqual(t["side"], "PE" if t["z"] >= 1 else "CE")
            self.assertEqual(t["entry_s"], t["t"] + 1)
            self.assertEqual(t["exit_s"], t["t"] + 1801)
            w = self.w
            S = w.paths[t["day"]]
            self.assertAlmostEqual(t["S_e"], S[59::60][t["t"] // 60 - 1])
            hs = c1.HALF_SPREAD[(t["side"], t["dte_group"])]
            px = t["C_e"] if t["side"] == "CE" else t["P_e"]
            self.assertAlmostEqual(t[f"buy_{t['side']}"], px + hs)
        # sequential: exit second of slot k equals entry second of slot k + 1
        for k in range(len(c1.SLOT_I) - 1):
            self.assertEqual(c1.SLOT_I[k] + c1.ENTRY_DELAY_S + c1.HOLD_S, c1.SLOT_I[k + 1] + c1.ENTRY_DELAY_S)
        self.assertEqual(rep["trades"]["fired"], len(rep["trade_rows"]))
        self.assertEqual(rep["verdict"], "TOO_FEW")
        ba = rep["direction"]["BA"]["mean"]
        pe, ce = rep["direction"]["acc_PE"]["mean"], rep["direction"]["acc_CE"]["mean"]
        if pe is not None and ce is not None:
            self.assertAlmostEqual(ba, 0.5 * (pe + ce))

    def test_d2_check_ran(self):
        d2 = self.rep["d2_execution_check"]
        n25 = sum(1 for t in self.rep["trade_rows"] if t["day"] == "2026-11-25")
        self.assertEqual(d2["n_trades_in_window"],
                         sum(1 for t in self.rep["trade_rows"] if "2026-11-25" <= t["day"] <= "2026-12-04"))
        self.assertEqual(d2["skipped"].get("no_recorder_file", 0), d2["n_trades_in_window"] - n25)
        if d2["n_compared"]:
            for r in d2["rows"]:
                self.assertEqual(r["day"], "2026-11-25")

    def test_summary(self):
        s = (self.out / c1.SUMMARY_NAME).read_text(encoding="utf-8")
        self.assertIn("VERDICT: TOO_FEW", s)


class TestStageAStop(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_iv_nan_stops_before_outcomes(self):
        w = World(self.tmp / "w", n_days=26, drop_pe=True, every=30)
        out = self.tmp / "out"
        with mock.patch.object(c1, "stage_b_stats", side_effect=AssertionError("outcomes computed")), \
                mock.patch.object(c1, "d2_check", side_effect=AssertionError("outcomes computed")):
            rep = c1.run(out_dir=out, now=AFTER_CLOSE, breeze_dir=w.breeze, flow_dir=w.flow, db_path=w.db,
                         expected_folders=None, n_boot=50)
        self.assertEqual(rep["verdict"], "STOPPED")
        self.assertTrue(rep["stage_a"]["stopped"])
        self.assertTrue(any("IV NaN" in r for r in rep["stage_a"]["stop_reasons"]))
        self.assertTrue((out / c1.STAGE_A_NAME).exists())
        self.assertFalse((out / c1.STAGE_B_NAME).exists())
        self.assertNotIn("direction", rep)
        # no rerun without a note; with a note the old marker / stage A / report are kept as attempt files
        with self.assertRaises(c1.C1Error):
            c1.run(out_dir=out, now=AFTER_CLOSE, breeze_dir=w.breeze, flow_dir=w.flow, db_path=w.db,
                   expected_folders=None)
        rep2 = c1.run(out_dir=out, now=AFTER_CLOSE, breeze_dir=w.breeze, flow_dir=w.flow, db_path=w.db,
                      expected_folders=None, rerun_note="test rerun", n_boot=50)
        self.assertTrue((out / "run_started.attempt1.json").exists())
        self.assertTrue((out / "stage_a.attempt1.json").exists())
        self.assertTrue((out / "report.attempt1.json").exists())
        m = json.loads((out / c1.MARKER_NAME).read_text())
        self.assertEqual(m["rerun_note"], "test rerun")
        self.assertEqual(len(m["previous_attempts"]), 1)
        self.assertEqual(rep2["verdict"], "STOPPED")

    def test_crash_before_stage_b_rerun_needs_note(self):
        out = self.tmp / "out"
        out.mkdir()
        (out / c1.MARKER_NAME).write_text(json.dumps({"started_at": "x"}))
        with self.assertRaises(c1.C1Error):
            c1.run(out_dir=out, now=AFTER_CLOSE, breeze_dir=self.tmp, expected_folders=None)


if __name__ == "__main__":
    unittest.main()
