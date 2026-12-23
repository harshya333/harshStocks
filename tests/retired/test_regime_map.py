"""Part AA (regime map) on synthetic data only: Black-76 and the straddle IV, gamma at the next open, net shares and the
hedger share, the causal regime, the naive split, block returns, continuation, the permutation test, Holm, the decision
rule, a whole synthetic database (futures columns and FUT rows change nothing), the run-once rule and isolation."""
import contextlib
import hashlib
import io
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import regime_map as rm


def _weekdays(n, start="2026-01-05"):
    return [d.strftime("%Y-%m-%d") for d in pd.bdate_range(start, periods=n)]


def _bars(n=75, step=0.001, first=0, drop=()):
    """A synthetic session: bar i starts at minute first + 5 i; every close is up `step` in log from the last."""
    minutes = first + 5 * np.arange(n)
    closes = 100.0 * np.exp(step * (np.arange(n) + 1))
    opens = np.concatenate([[100.0], closes[:-1]])
    b = pd.DataFrame({"minute": minutes, "open": opens, "high": np.maximum(opens, closes) + 0.01,
                      "low": np.minimum(opens, closes) - 0.01, "close": closes})
    return b[~b["minute"].isin(drop)].reset_index(drop=True)


def _chain(d, S, expiries, strikes=(25900, 25950, 26000, 26050, 26100)):
    """CE/PE rows dated d priced with Black-76 at each expiry's sigma (T from d's close)."""
    rows = []
    for e, sig in expiries:
        tc = (pd.Timestamp(e) - pd.Timestamp(d)).days / 365.0
        for K in strikes:
            for kind in ("CE", "PE"):
                rows.append({"expiry": e, "strike": float(K), "optionType": kind, "underlying": S,
                             "settle": rm.black76(S, K, tc, sig, kind), "oi": 1000.0 + K / 10.0})
    return pd.DataFrame(rows)


def _expected_gamma(rows, s, S, sigmas):
    gc = gp = 0.0
    for e, sig in sigmas.items():
        g = rows[rows["expiry"] == e]
        t = ((pd.Timestamp(e) - pd.Timestamp(s)).days + 0.26) / 365.0
        w = g["oi"].to_numpy() * rm.gamma76(S, g["strike"].to_numpy(), t, sig)
        call = (g["optionType"] == "CE").to_numpy()
        gc += w[call].sum()
        gp += w[~call].sum()
    return gc, gp


def _make_db(con, n=80, seed=11):
    rng = np.random.default_rng(seed)
    con.executescript("""
        CREATE TABLE participant_oi (date DATE, client_type TEXT, fut_idx_long REAL, fut_idx_short REAL,
            fut_stk_long REAL, fut_stk_short REAL, opt_idx_call_long REAL, opt_idx_put_long REAL,
            opt_idx_call_short REAL, opt_idx_put_short REAL);
        CREATE TABLE option_eod (date DATE, expiry DATE, strike REAL, optionType TEXT, open REAL, high REAL, low REAL,
            close REAL, settle REAL, prev_close REAL, underlying REAL, oi REAL, chg_oi REAL, volume REAL, lot INTEGER);
        CREATE TABLE candles (id INTEGER PRIMARY KEY, symbol TEXT, timeframe TEXT, timestamp DATETIME, open REAL,
            high REAL, low REAL, close REAL, volume REAL, oi REAL, createdAt DATETIME);
    """)
    days = _weekdays(n)
    px = 26000.0
    for d in days:
        closes = px * np.exp(np.cumsum(rng.normal(0, 0.0008, 75)))
        opens = np.concatenate([[px], closes[:-1]])
        for i in range(75):
            t = (pd.Timestamp(d) + pd.Timedelta(minutes=555 + 5 * i)).strftime("%Y-%m-%d %H:%M:%S")
            con.execute("INSERT INTO candles (symbol, timeframe, timestamp, open, high, low, close) "
                        "VALUES ('NIFTY', 'FIVE_MINUTE', ?, ?, ?, ?, ?)",
                        (t, opens[i], max(opens[i], closes[i]) + 1, min(opens[i], closes[i]) - 1, closes[i]))
        px = float(closes[-1])
        d0 = pd.Timestamp(d)
        e1 = d0 + pd.Timedelta(days=((1 - d0.weekday()) % 7) or 7)          # the next Tuesday after d
        for e in (e1, e1 + pd.Timedelta(days=7)):
            tc = (e - d0).days / 365.0
            sig = 0.10 + 0.04 * rng.random()
            k0 = round(px / 50) * 50
            for K in k0 + 50 * np.arange(-6, 7):
                for kind in ("CE", "PE"):
                    con.execute("INSERT INTO option_eod (date, expiry, strike, optionType, settle, underlying, oi, "
                                "lot) VALUES (?, ?, ?, ?, ?, ?, ?, 65)",
                                (d, e.strftime("%Y-%m-%d"), float(K), kind, rm.black76(px, float(K), tc, sig, kind),
                                 px, float(rng.integers(1, 5000)) * 65))
        con.execute("INSERT INTO option_eod (date, expiry, strike, optionType, settle, underlying, oi, lot) "
                    "VALUES (?, ?, 0, 'FUT', ?, ?, ?, 65)", (d, e1.strftime("%Y-%m-%d"), px + 30, px, 1e6))
        for grp in ("Client", "DII", "FII", "Pro"):
            fut = [float(v) for v in rng.integers(1000, 100000, 4)]
            cl, pl, cs, ps = (float(v) for v in rng.integers(1000, 100000, 4))
            con.execute("INSERT INTO participant_oi VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (d, grp, *fut, cl, pl, cs, ps))
    con.commit()
    return days


class BlackSeventySix(unittest.TestCase):
    def test_parity_and_round_trip(self):
        F, K, T = 26000.0, 26050.0, 3 / 365.0
        c, p = rm.black76(F, K, T, 0.13, "CE"), rm.black76(F, K, T, 0.13, "PE")
        self.assertAlmostEqual(c - p, F - K, places=6)
        self.assertAlmostEqual(rm.straddle_iv(F, K, T, c + p), 0.13, places=7)

    def test_no_solution(self):
        F, K, T = 26000.0, 26050.0, 3 / 365.0
        self.assertIsNone(rm.straddle_iv(F, K, T, 10.0))                 # below the 50-point intrinsic value
        self.assertIsNone(rm.straddle_iv(F, K, T, 1e6))                  # above sigma = 3.0
        self.assertIsNone(rm.straddle_iv(F, K, 0.0, 300.0))
        self.assertIsNone(rm.straddle_iv(F, K, T, float("nan")))

    def test_gamma_matches_second_difference(self):
        F, K, T, s, h = 26000.0, 25900.0, 5 / 365.0, 0.12, 1.0
        fd = (rm.black76(F + h, K, T, s, "CE") - 2 * rm.black76(F, K, T, s, "CE") + rm.black76(F - h, K, T, s, "CE"))
        g = float(rm.gamma76(F, K, T, s))
        self.assertLess(abs(g - fd / h ** 2) / g, 1e-5)
        fdp = (rm.black76(F + h, K, T, s, "PE") - 2 * rm.black76(F, K, T, s, "PE") + rm.black76(F - h, K, T, s, "PE"))
        self.assertLess(abs(g - fdp / h ** 2) / g, 1e-5)                  # calls and puts share one gamma


class DayGamma(unittest.TestCase):
    d, s, S = "2026-01-05", "2026-01-06", 26010.0
    sig = {"2026-01-06": 0.11, "2026-01-13": 0.13}

    def _rows(self):
        return _chain(self.d, self.S, list(self.sig.items()))

    def test_gamma_at_next_open(self):
        rows = self._rows()
        out = rm.day_gamma(rows, self.d, self.s)
        gc, gp = _expected_gamma(rows, self.s, self.S, self.sig)
        self.assertEqual(out["expiries_used"], 2)
        self.assertAlmostEqual(out["front_iv"], 0.11, places=7)
        self.assertLess(abs(out["gamma_call"] / gc - 1), 1e-6)
        self.assertLess(abs(out["gamma_put"] / gp - 1), 1e-6)
        self.assertEqual(out["iv_strike_not_nearest"], 0)

    def test_excluded_rows_change_nothing(self):
        rows = self._rows()
        base = rm.day_gamma(rows, self.d, self.s)
        extra = pd.DataFrame([
            {"expiry": self.d, "strike": 26000.0, "optionType": "CE", "underlying": self.S, "settle": 50.0, "oi": 1e9},
            {"expiry": "2026-01-13", "strike": 0.0, "optionType": "CE", "underlying": self.S, "settle": 50.0,
             "oi": 1e9},
            {"expiry": "2026-01-13", "strike": 26010.0, "optionType": "CE", "underlying": self.S, "settle": 99.0,
             "oi": 0.0},
            {"expiry": "2026-01-13", "strike": 26010.0, "optionType": "PE", "underlying": self.S, "settle": 99.0,
             "oi": 0.0}])
        out = rm.day_gamma(pd.concat([rows, extra], ignore_index=True), self.d, self.s)
        for k in ("gamma_call", "gamma_put", "expiries_used", "iv_strike_not_nearest", "front_iv"):
            self.assertEqual(out[k], base[k], k)

    def test_nearest_strike_without_both_legs(self):
        rows = self._rows()
        rows = rows[~((rows["expiry"] == "2026-01-13") & (rows["strike"] == 26000.0) & (rows["optionType"] == "PE"))]
        out = rm.day_gamma(rows, self.d, self.s)
        self.assertEqual(out["iv_strike_not_nearest"], 1)                # IV from 26050, the nearest pair
        gc, gp = _expected_gamma(rows, self.s, self.S, self.sig)
        self.assertLess(abs(out["gamma_call"] / gc - 1), 1e-6)

    def test_expiry_without_iv_is_skipped(self):
        rows = self._rows()
        rows.loc[rows["expiry"] == "2026-01-13", "settle"] = 0.01        # below intrinsic: no sigma solves it
        out = rm.day_gamma(rows, self.d, self.s)
        self.assertEqual((out["expiries_used"], out["expiries_no_iv"]), (1, 1))
        gc, _ = _expected_gamma(rows, self.s, self.S, {"2026-01-06": 0.11})
        self.assertLess(abs(out["gamma_call"] / gc - 1), 1e-6)

    def test_expiry_before_next_session(self):
        rows = _chain("2026-01-09", self.S, [("2026-01-10", 0.12), ("2026-01-13", 0.12)])
        out = rm.day_gamma(rows, "2026-01-09", "2026-01-12")
        self.assertEqual((out["expiries_used"], out["expiries_past"]), (1, 1))

    def test_empty(self):
        out = rm.day_gamma(pd.DataFrame(), self.d, self.s)
        self.assertTrue(np.isnan(out["gamma_call"]))


class Positioning(unittest.TestCase):
    def _pos(self):
        return pd.DataFrame({"client_type": ["Client", "DII", "FII", "Pro"],
                             "opt_idx_call_long": [100, 10, 50, 40], "opt_idx_call_short": [60, 10, 70, 60],
                             "opt_idx_put_long": [80, 5, 90, 25], "opt_idx_put_short": [120, 5, 50, 25]})

    def test_net_shares(self):
        sh = rm.net_shares(self._pos())
        self.assertAlmostEqual(sh["call"]["FII"], -0.1)
        self.assertAlmostEqual(sh["call"]["Pro"], -0.1)
        self.assertAlmostEqual(sh["put"]["FII"], 0.2)
        self.assertAlmostEqual(sh["put"]["Pro"], 0.0)
        self.assertAlmostEqual(sh["call"]["Client"], 0.2)

    def test_hedger_share(self):
        sh = rm.net_shares(self._pos())
        self.assertAlmostEqual(rm.hedger_share(sh, 1.0, 3.0), (-0.2 * 1 + 0.2 * 3) / 4)
        self.assertAlmostEqual(rm.hedger_share(sh, 1.0, 1.0), 0.0)
        self.assertTrue(np.isnan(rm.hedger_share(sh, 0.0, 0.0)))
        self.assertTrue(np.isnan(rm.hedger_share(sh, float("nan"), 1.0)))
        self.assertTrue(np.isnan(rm.hedger_share(None, 1.0, 1.0)))

    def test_missing_hedger_group(self):
        self.assertIsNone(rm.net_shares(self._pos().iloc[:3]))           # no Pro row
        self.assertIsNone(rm.net_shares(pd.DataFrame()))


class Regimes(unittest.TestCase):
    days = _weekdays(70)

    def test_rising_and_falling(self):
        up = rm.assign_regimes(self.days, {d: float(i) for i, d in enumerate(self.days)})
        self.assertIsNone(up[self.days[60]]["regime"])                    # its d has only 59 earlier h values
        self.assertEqual(up[self.days[61]]["regime"], rm.MORE)
        self.assertAlmostEqual(up[self.days[61]]["median60"], 29.5)
        self.assertEqual(up[self.days[61]]["prev"], self.days[60])
        down = rm.assign_regimes(self.days, {d: -float(i) for i, d in enumerate(self.days)})
        self.assertEqual(down[self.days[69]]["regime"], rm.LESS)

    def test_equal_to_median_is_more_long(self):
        flat = rm.assign_regimes(self.days, {d: 0.1 for d in self.days})
        self.assertEqual({flat[s]["regime"] for s in self.days[61:]}, {rm.MORE})

    def test_causal(self):
        h = {d: float((i * 37) % 11) for i, d in enumerate(self.days)}
        a = rm.assign_regimes(self.days, h)
        h2 = dict(h)
        for d in self.days[61:]:
            h2[d] = -1e6                                                  # the session itself and everything later
        b = rm.assign_regimes(self.days, h2)
        self.assertEqual(a[self.days[61]], b[self.days[61]])

    def test_missing_h(self):
        h = {d: float(i) for i, d in enumerate(self.days)}
        h[self.days[30]] = float("nan")
        r = rm.assign_regimes(self.days, h)
        self.assertIsNone(r[self.days[31]]["regime"])
        self.assertIsNone(r[self.days[61]]["regime"])                     # days[60] now has 59 earlier h values
        self.assertAlmostEqual(r[self.days[62]]["median60"], 30.0)        # 0..29 and 31..60
        self.assertEqual(r[self.days[62]]["regime"], rm.MORE)


class Naive(unittest.TestCase):
    def _b(self, close):
        return pd.DataFrame({"minute": [0, 5], "open": [100.0, 103.0], "high": [104.0, 110.0], "low": [100.0, 102.0],
                             "close": [103.0, close]})

    def test_split(self):
        self.assertEqual(rm.naive_regime(self._b(106.0)), rm.TREND)
        self.assertEqual(rm.naive_regime(self._b(105.0)), rm.TREND)       # exactly half the range
        self.assertEqual(rm.naive_regime(self._b(104.0)), rm.RANGE)
        self.assertIsNone(rm.naive_regime(None))
        self.assertIsNone(rm.naive_regime(pd.DataFrame()))


class Blocks(unittest.TestCase):
    def test_usable(self):
        self.assertTrue(rm.usable(_bars()))
        self.assertFalse(rm.usable(_bars(n=74)))                          # last bar 15:20
        self.assertFalse(rm.usable(_bars(n=74, first=5)))                 # first bar 09:20
        self.assertFalse(rm.usable(_bars(drop=(5, 10, 15, 20, 25, 30))))  # 69 bars
        self.assertFalse(rm.usable(_bars(n=12)))                          # a Muhurat-like session
        self.assertFalse(rm.usable(None))

    def test_constant_drift(self):
        r15, e15 = rm.block_returns(_bars(), 15, 25)
        r30, e30 = rm.block_returns(_bars(), 30, 12)
        self.assertEqual((len(r15), len(r30), e15, e30), (25, 12, 0, 0))
        np.testing.assert_allclose(r15, 0.003, atol=1e-12)
        np.testing.assert_allclose(r30, 0.006, atol=1e-12)

    def test_first_block_starts_at_the_open(self):
        b = _bars()
        b.loc[0, "open"] = 99.0
        r, _ = rm.block_returns(b, 15, 25)
        self.assertAlmostEqual(r[0], np.log(b["close"].iloc[2] / 99.0))

    def test_empty_block(self):
        r, empty = rm.block_returns(_bars(drop=(15, 20, 25)), 15, 25)
        self.assertEqual(empty, 1)
        self.assertAlmostEqual(r[1], 0.0)                                 # P_1 = P_0 under the rule
        self.assertAlmostEqual(r[2], 0.006)
        self.assertAlmostEqual(r[3], 0.003)

    def test_continuation(self):
        alt = np.array([1.0, -1.0] * 12 + [1.0])
        self.assertAlmostEqual(rm.continuation(alt), -1.0)
        self.assertAlmostEqual(rm.continuation(np.arange(25.0)), 1.0)
        self.assertTrue(np.isnan(rm.continuation(np.full(25, 0.002))))
        r = np.full(25, np.nan)
        r[:8] = np.arange(8.0) ** 2
        self.assertTrue(np.isnan(rm.continuation(r)))                     # 7 valid pairs
        r[8] = 64.0
        self.assertTrue(np.isfinite(rm.continuation(r)))                  # 8 valid pairs

    def test_morning_pairs(self):
        self.assertEqual(int(rm.pair_mask(15, 25, True).sum()), 10)
        self.assertEqual(int(rm.pair_mask(30, 12, True).sum()), 4)
        self.assertEqual(int(rm.pair_mask(15, 25, False).sum()), 24)
        self.assertTrue(np.isnan(rm.continuation(np.arange(12.0) ** 2, rm.pair_mask(30, 12, True))))
        self.assertTrue(np.isfinite(rm.continuation(np.arange(25.0) ** 2, rm.pair_mask(15, 25, True))))

    def test_realised_vol(self):
        self.assertAlmostEqual(rm.realised_vol(_bars()), 0.0, places=9)
        self.assertTrue(np.isnan(rm.realised_vol(_bars(n=2))))


class Statistics(unittest.TestCase):
    def test_permutation(self):
        same = rm.perm_test(np.ones(20), np.arange(20) < 10, n_perm=500)
        self.assertEqual((same["delta"], same["p"]), (0.0, 1.0))
        apart = rm.perm_test(np.r_[np.ones(10), np.zeros(10)], np.arange(20) < 10, n_perm=2000)
        self.assertEqual(apart["delta"], 1.0)
        self.assertLess(apart["p"], 0.01)
        again = rm.perm_test(np.r_[np.ones(10), np.zeros(10)], np.arange(20) < 10, n_perm=2000)
        self.assertEqual(apart, again)

    def test_permutation_drops_missing_and_empty(self):
        v = np.r_[1.0, 2.0, np.nan, 4.0, np.nan]
        res = rm.perm_test(v, np.array([True, True, True, False, False]), n_perm=100)
        self.assertEqual((res["n_a"], res["n_b"]), (2, 1))
        self.assertAlmostEqual(res["delta"], 1.5 - 4.0)
        self.assertTrue(np.isnan(rm.perm_test(v, np.zeros(5, bool), n_perm=10)["delta"]))

    def test_holm(self):
        a = rm.holm({"15m": 0.01, "30m": 0.04})
        self.assertAlmostEqual(a["15m"], 0.02)
        self.assertAlmostEqual(a["30m"], 0.04)
        b = rm.holm({"15m": 0.03, "30m": 0.02})
        self.assertAlmostEqual(b["30m"], 0.04)
        self.assertAlmostEqual(b["15m"], 0.04)
        c = rm.holm({"15m": 0.8, "30m": float("nan")})
        self.assertAlmostEqual(c["15m"], 0.8)
        self.assertTrue(np.isnan(c["30m"]))

    def test_pooled_slope(self):
        x = np.arange(10.0)
        self.assertAlmostEqual(rm.pooled_slope(x, 0.5 * x + 3)["slope"], 0.5)
        self.assertTrue(np.isnan(rm.pooled_slope([1.0, 1.0, 1.0], [1.0, 2.0, 3.0])["slope"]))


class Decision(unittest.TestCase):
    @staticmethod
    def _case(p15=0.01, old=0.05, new=0.04, dg=0.06, dn=0.02, p30=0.5):
        base = {"15m": {"gamma": {"delta": dg}, "naive": {"delta": dn}},
                "30m": {"gamma": {"delta": 0.01}, "naive": {"delta": 0.02}}}
        extras = {"p_holm": {"15m": p15, "30m": p30},
                  "halves": {"15m": {"older": {"delta": old}, "newer": {"delta": new}},
                             "30m": {"older": {"delta": 0.01}, "newer": {"delta": -0.01}}}}
        return rm.decide(base, extras)

    def test_all_three_needed(self):
        self.assertTrue(self._case()["worth_stage_b"])
        self.assertFalse(self._case(p15=0.06)["worth_stage_b"])
        self.assertFalse(self._case(new=-0.01)["worth_stage_b"])
        self.assertFalse(self._case(dn=0.07)["worth_stage_b"])
        self.assertFalse(self._case(p15=float("nan"))["worth_stage_b"])
        self.assertIn("closes", self._case(p15=0.06)["verdict"])

    def test_both_signs(self):
        self.assertTrue(self._case(old=-0.05, new=-0.04, dg=-0.06)["worth_stage_b"])


class WholeDatabase(unittest.TestCase):
    def test_futures_change_nothing_and_shapes(self):
        con = sqlite3.connect(":memory:")
        days = _make_db(con)
        a = rm.analyse(con, n_perm=200)
        con.execute("UPDATE participant_oi SET fut_idx_long = fut_idx_long * 1000 + 7, fut_idx_short = 0, "
                    "fut_stk_long = -5, fut_stk_short = 1e12")
        con.execute("UPDATE option_eod SET settle = 1e9, oi = 1e12, strike = 26000 WHERE optionType = 'FUT'")
        con.execute("INSERT INTO option_eod (date, expiry, strike, optionType, settle, underlying, oi, lot) "
                    "SELECT date, expiry, 26050, 'FUT', 5, underlying, 1e15, 65 FROM option_eod "
                    "WHERE optionType = 'FUT'")
        b = rm.analyse(con, n_perm=200)
        con.close()
        a.pop("generated_at")
        b.pop("generated_at")
        self.assertEqual(json.dumps(rm._clean(a), sort_keys=True), json.dumps(rm._clean(b), sort_keys=True))
        self.assertEqual(a["inputs"]["candle_sessions"], len(days))
        self.assertEqual(a["inputs"]["usable_sessions"], len(days) - 1)
        self.assertEqual(a["inputs"]["sessions_with_regime"], len(days) - 61)
        self.assertEqual(a["samples"]["primary"]["sessions"], len(days) - 61)  # all synthetic days are after 1 Oct 2025
        self.assertEqual(a["samples"]["before_break"]["sessions"], 0)
        self.assertEqual(a["gamma"]["expiries_used"], 2 * (len(days) - 1))
        self.assertEqual(a["gamma"]["expiries_no_iv"], 0)
        self.assertIn(a["decision"]["worth_stage_b"], (True, False))
        self.assertEqual(a["samples"]["primary"]["morning"]["15m"]["pairs_per_session"], 10)
        self.assertIsNotNone(a["samples"]["primary"]["morning"]["30m"]["note"])
        first = {r["session"]: r for r in a["per_session"]}
        self.assertIsNone(first[days[60]]["regime"])
        self.assertIsNotNone(first[days[61]]["regime"])

    def test_run_once_and_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.db"
            con = sqlite3.connect(db)
            _make_db(con, n=66)
            con.close()
            before = hashlib.sha256(db.read_bytes()).hexdigest()
            out = Path(tmp) / "out" / "regime_map_report.json"
            rm.run(report=out, db=db, n_perm=50)
            rep = json.loads(out.read_text(encoding="utf-8"))
            self.assertIn("verdict", rep["decision"])
            with self.assertRaises(FileExistsError):
                rm.run(report=out, db=db, n_perm=50)
            self.assertEqual(before, hashlib.sha256(db.read_bytes()).hexdigest())


class Cli(unittest.TestCase):
    def test_market_hours(self):
        self.assertTrue(rm._market_hours(datetime(2026, 12, 7, 10, 0)))
        self.assertTrue(rm._market_hours(datetime(2026, 12, 7, 15, 44)))
        self.assertFalse(rm._market_hours(datetime(2026, 12, 7, 15, 45)))
        self.assertFalse(rm._market_hours(datetime(2026, 12, 7, 8, 59)))
        self.assertFalse(rm._market_hours(datetime(2026, 12, 5, 10, 0)))        # Saturday

    def test_run_refusals(self):
        with contextlib.redirect_stdout(io.StringIO()):
            with mock.patch.object(rm, "_market_hours", return_value=True):
                self.assertEqual(rm.main(["x", "run"]), 2)
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "r.json"
                p.write_text("{}", encoding="utf-8")
                with mock.patch.object(rm, "_market_hours", return_value=False), mock.patch.object(rm, "REPORT", p):
                    self.assertEqual(rm.main(["x", "run"]), 2)
                self.assertEqual(p.read_text(encoding="utf-8"), "{}")


class Isolation(unittest.TestCase):
    def test_no_futures_in_the_code(self):
        src = Path(rm.__file__).read_text(encoding="utf-8")
        for bad in ("fut_", "'FUT'", '"FUT"'):
            self.assertNotIn(bad, src)

    def test_sql_selects_only_option_columns_and_rows(self):
        con = sqlite3.connect(":memory:")
        _make_db(con, n=63)
        seen = []
        con.set_trace_callback(seen.append)
        rm.analyse(con, n_perm=10)
        con.close()
        sql = " | ".join(seen)
        self.assertEqual(len(seen), 3, sql)
        self.assertNotIn("fut_", sql)
        self.assertNotIn("*", sql)
        self.assertIn("WHERE optionType IN ('CE', 'PE')", sql)

    def test_nothing_imports_it(self):
        root = Path(rm.__file__).resolve().parent.parent
        for f in list((root / "ml_pipeline").rglob("*.py")) + list(root.glob("*.py")):
            if f.name != "regime_map.py":
                self.assertNotIn("regime_map", f.read_text(encoding="utf-8", errors="ignore"), str(f))

    def test_writes_only_its_report(self):
        self.assertEqual(rm.REPORT.parent, rm.MODELS_DIR / "regime_map")
        self.assertEqual(rm.REPORT.name, "regime_map_report.json")


if __name__ == "__main__":
    unittest.main()
