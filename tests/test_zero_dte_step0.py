"""0-DTE Step 0 (descriptive; A1 cycle 2 section 6): synthetic tests only (no market data is read).

Covers: expiring-contract and nearest-ATM selection on an expiry day (and agreement with outcome_ledger.read_session),
Black-76 implied volatility on known prices, ask-in / bid-out fills with dated charges and the worse-fill check,
gap handling (no forward fill across > 5 s, standby gap excluded), and the single-run / allowed-day / market-hour guards.
"""
import json
import math
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research.zero_dte_step0 import step0 as z

DAY = "2026-12-15"
NEXT = "2026-12-22"
V_PTS = 1.0                         # synthetic per-second index vol in points (implied by the quotes)
STRIKES = (25950.0, 26000.0, 26050.0)
GAP = (18000, 19800)                # 14:15:00 .. 14:44:59 missing (standby)


def synth_index(n=z.N_SEC, seed=3):
    rng = np.random.default_rng(seed)
    i = np.arange(n)
    walk = np.cumsum(rng.normal(0, 0.3, n))
    return np.clip(26025 + 20 * np.sin(2 * np.pi * i / 7200) + walk - walk.mean(), 25980, 26070)


def quotes(S, K, i, half=0.05):
    """Black-76 CE/PE mids with total vol s = V_PTS * sqrt(T) / F (T = seconds to 15:30), r = 0, F = S."""
    T = np.maximum(z.EXPIRY_I - i, 1).astype(float)
    s = V_PTS * np.sqrt(T) / S
    d1 = (np.log(S / K) + 0.5 * s * s) / s
    d2 = d1 - s
    from scipy.special import ndtr
    ce = S * ndtr(d1) - K * ndtr(d2)
    pe = K * ndtr(-d2) - S * ndtr(-d1)
    return np.maximum(ce, 0.10), np.maximum(pe, 0.10), half


def make_day_file(path: Path, day=DAY, gap=GAP, with_next=True, exp_day=None):
    n = z.N_SEC
    i = np.arange(n)
    keep = np.ones(n, bool)
    if gap is not None:
        keep[gap[0]:gap[1]] = False
    i = i[keep]
    S = synth_index()[keep]
    ts = (pd.Timestamp(f"{day} 09:15:00") + pd.to_timedelta(i, unit="s")).strftime("%Y-%m-%dT%H:%M:%S")
    frames = [pd.DataFrame({"ts": ts, "token": "99926000", "kind": "IDX", "symbol": "NIFTY", "strike": np.nan,
                            "expiry": np.nan, "ltp": S, "best_bid": np.nan, "best_ask": np.nan}),
              pd.DataFrame({"ts": ts, "token": "FUT1", "kind": "FUT", "symbol": "NIFTYFUT", "strike": np.nan,
                            "expiry": day, "ltp": S + 40, "best_bid": S + 39, "best_ask": S + 41})]
    exp_day = exp_day or day
    for exp, bump in ((exp_day, 0.0), (NEXT, 100.0)) if with_next else ((exp_day, 0.0),):
        for K in STRIKES:
            ce, pe, h = quotes(S, K, i)
            for kind, px in (("CE", ce + bump), ("PE", pe + bump)):
                frames.append(pd.DataFrame({"ts": ts, "token": f"{kind}{int(K)}{exp}", "kind": kind,
                                            "symbol": f"NIFTY{exp}{int(K)}{kind}", "strike": K, "expiry": exp,
                                            "ltp": px, "best_bid": px - h, "best_ask": px + h}))
    df = pd.concat(frames, ignore_index=True).sort_values("ts", kind="stable")
    df.to_csv(path, index=False, compression="gzip")
    return S


class TestStep0(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.gap_file = cls.dir / "gap" / f"{DAY}.csv.gz"
        cls.gap_file.parent.mkdir()
        make_day_file(cls.gap_file)
        cls.ix, cls.book, cls.expiry, cls.idx_secs = z.load_day(cls.gap_file, DAY, chunk_rows=50_000)
        cls.tab = z.build_day(DAY, cls.ix, cls.book)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    # ── contract selection ──
    def test_expiring_contract_selected_on_expiry_day(self):
        self.assertEqual(self.expiry, DAY)
        self.assertEqual(set(self.book), {(K, k) for K in STRIKES for k in ("CE", "PE")})
        # the expiring CE at 26000, second 1000, equals the synthetic expiring price (next week's is +100)
        S = synth_index()
        ce, _, h = quotes(S[1000:1001], 26000.0, np.array([1000]))
        self.assertAlmostEqual(self.book[(26000.0, "CE")]["ask"][1000], ce[0] + h, places=6)

    def test_nearest_atm_each_second(self):
        t = self.tab[self.tab["status"] == "ok"]
        want = (np.round(t["S"] / 50) * 50).to_numpy()
        self.assertTrue(np.array_equal(t["K"].to_numpy(), want))
        self.assertGreater(t["K"].nunique(), 1)            # the index crosses a strike boundary
        self.assertTrue(set(t["K"]).issubset(set(STRIKES)))

    def test_same_selection_as_outcome_ledger(self):
        from ml_pipeline import outcome_ledger as ol
        f = self.dir / f"full_{DAY}.csv.gz"
        make_day_file(f, gap=None)
        ix, book, exp, _ = z.load_day(f, DAY, chunk_rows=50_000)
        lix, lbook, lexp = ol.read_session(f, DAY)
        self.assertEqual(exp, lexp)
        self.assertEqual(set(book), set(lbook))
        self.assertTrue(np.allclose(ix, lix, equal_nan=True))
        for k in book:
            for c in ("bid", "ask", "mid"):
                self.assertTrue(np.allclose(book[k][c], lbook[k][c], equal_nan=True), (k, c))

    def test_non_expiry_day_picks_nearest_expiry(self):
        f = self.dir / "noexp.csv.gz"
        make_day_file(f, day="2026-12-14", gap=None, exp_day=DAY)   # 15 Dec and 22 Dec expiries present
        _, book, exp, _ = z.load_day(f, "2026-12-14", chunk_rows=100_000)
        self.assertEqual(exp, "2026-12-15")

    # ── implied volatility ──
    def test_iv_on_known_price(self):
        F, K = np.array([26010.0, 26000.0, 25980.0]), np.array([26000.0, 26000.0, 26000.0])
        s_true = np.array([0.004, 0.0012, 0.0003])
        P = z.black76_straddle(F, K, s_true)
        self.assertTrue(np.allclose(z.implied_total_vol(P, F, K), s_true, rtol=1e-8))
        # at the money the straddle is 2F(2N(s/2) - 1) ~ 0.798 F s
        self.assertAlmostEqual(float(z.black76_straddle(26000.0, 26000.0, 0.002)), 0.7979 * 26000 * 0.002, delta=0.05)
        self.assertTrue(np.isnan(z.implied_total_vol(9.0, 26010.0, 26000.0)[0]))     # below intrinsic 10

    def test_iv_per_second_recovered_from_quotes(self):
        t = self.tab[np.isfinite(self.tab["iv_sec_to_1530"])]
        self.assertGreater(len(t), 3000)
        # quotes were priced with V_PTS per sqrt(second) to 15:30 (mid used, F = S): recovered within 1 %
        self.assertTrue(np.allclose(t["iv_sec_to_1530"], V_PTS, rtol=0.01))
        # the settlement-effective clock is shorter, so its per-second implied vol is higher
        self.assertTrue((t["iv_sec_settle_eff"] > t["iv_sec_to_1530"]).all())
        # A1's approximation agrees with Black-76 at the money to a few per cent
        atm = t[(t["F"] - t["K"]).abs() < 5]
        r = atm["iv10_a1approx"] / (atm["iv_sec_to_1530"] * math.sqrt(600))
        self.assertGreater(len(atm), 100)
        self.assertTrue(0.97 < float(r.median()) < 1.03)

    # ── fills and costs ──
    def test_fill_ask_in_bid_out_dated_charges(self):
        n = 400
        ask, bid = np.full(n, 50.10), np.full(n, 49.90)
        ask[11], bid[11 + 120] = 50.30, 55.00
        o = {"ask": ask, "bid": bid, "mid": z.mid(bid, ask)}
        f = z.trade_fill(o, 11, 131, DAY)
        b, s = 50.30, 55.00
        buy, sell = b * 65, s * 65
        exch, sebi = 0.0003503 * (buy + sell), 1e-6 * (buy + sell)
        hand = (40 + 0.0015 * sell + exch + sebi + 0.18 * (40 + exch + sebi) + 0.00003 * buy) / 65
        self.assertEqual(f["status"], "ok")
        self.assertAlmostEqual(f["charges"], hand, places=9)
        self.assertAlmostEqual(f["net"], s - b - hand, places=9)
        wb, ws = b + 0.10, s - 0.10
        self.assertAlmostEqual(f["net_worse"], ws - wb - float(costs.charges_per_unit(wb, ws, DAY)), places=9)
        self.assertLess(f["net_worse"], f["net"])
        self.assertEqual(z.trade_fill(None, 11, 131, DAY)["status"], "no_contract")
        bid2 = bid.copy(); bid2[131] = np.nan
        self.assertEqual(z.trade_fill({"ask": ask, "bid": bid2, "mid": bid2}, 11, 131, DAY)["status"], "no_exit")

    def test_build_day_enters_one_second_after_decision(self):
        r = self.tab[(self.tab["status"] == "ok") & (self.tab["ce_2_status"] == "ok")].iloc[50]
        i, K = int(r["i"]), float(r["K"])
        o = self.book[(K, "CE")]
        self.assertAlmostEqual(r["ce_2_entry"], o["ask"][i + 1], places=9)
        x = i + 1 + 120
        self.assertAlmostEqual(r["ce_2_gross"], o["bid"][x] - o["ask"][i + 1], places=9)
        self.assertAlmostEqual(r["ce_2_net"], o["bid"][x] - o["ask"][i + 1]
                               - float(costs.charges_per_unit(o["ask"][i + 1], o["bid"][x], DAY)), places=9)

    # ── gaps ──
    def test_strict_ffill(self):
        out = z.strict_ffill(np.array([0, 3, 9, 30]), np.array([1.0, 2.0, 3.0, 4.0]), n=40, limit=5)
        self.assertTrue(np.array_equal(out[0:10], [1, 1, 1, 2, 2, 2, 2, 2, 2, 3]))   # 5 missing (4..8): filled
        self.assertTrue(np.isnan(out[10:30]).all())                                   # 20 missing: not filled
        six = z.strict_ffill(np.array([0, 7]), np.array([1.0, 2.0]), n=10, limit=5)    # 6 missing: not filled
        self.assertTrue(np.isnan(six[1:7]).all() and six[0] == 1.0 and six[7] == 2.0)
        self.assertTrue(np.array_equal(out[30:36], [4] * 6))                         # trailing fill <= 5 s
        self.assertTrue(np.isnan(out[36:]).all())

    def test_standby_gap_detected_and_excluded(self):
        gaps = z.detect_gaps(self.idx_secs)
        self.assertEqual(gaps, [{"from": "14:15:00", "to": "14:44:59", "seconds": 1800}])
        self.assertTrue(np.isnan(self.ix[GAP[0]:GAP[1]]).all())                     # nothing carried into the gap
        self.assertTrue(all(np.isnan(self.book[k]["ask"][GAP[0]:GAP[1]]).all() for k in self.book))
        before = self.tab[self.tab["i"] == GAP[0] - 300].iloc[0]                      # 14:10, 10-min window hits gap
        self.assertEqual(before["ce_10_status"], "gap")
        self.assertTrue(np.isnan(before["dS_10"]))
        self.assertEqual(before["ce_2_status"], "ok")                                # 2-min window ends 14:12
        inside = self.tab[self.tab["i"] == GAP[0] + 600].iloc[0]
        self.assertEqual(inside["status"], "no_index")
        pre = self.tab[self.tab["i"] == GAP[0] - 5].iloc[0]                         # RV15 window before the gap
        self.assertTrue(np.isfinite(pre["ratio15"]))
        just_after = self.tab[self.tab["i"] == GAP[1] + 100].iloc[0]
        self.assertTrue(pd.isna(just_after.get("ratio15")))
        # no 'ok' fill anywhere has its window across the gap
        for h in z.HOLD_MIN:
            ok = self.tab[self.tab[f"ce_{h}_status"] == "ok"]["i"]
            cross = (ok < GAP[1]) & (ok + 1 + 60 * h >= GAP[0])
            self.assertFalse(cross.any(), h)

    # ── guards and end-to-end ──
    def test_day_and_hour_guards(self):
        with self.assertRaises(z.Step0Error):
            z.check_days(["2026-12-16"])
        with self.assertRaises(z.Step0Error):
            z.check_days(["2026-12-09"])
        with self.assertRaises(z.Step0Error):
            z.check_days([DAY, DAY])
        self.assertEqual(z.check_days([DAY, "2026-12-01"]), ["2026-12-01", DAY])
        out = self.dir / "out_hours"
        with self.assertRaises(z.Step0Error):
            z.run([DAY], self.gap_file.parent, out, now=datetime(2026, 12, 16, 11, 30))
        self.assertFalse(out.exists())

    def test_single_run_end_to_end(self):
        out = self.dir / "out_e2e"
        rep = z.run([DAY], self.gap_file.parent, out, now=datetime(2026, 12, 16, 16, 0), chunk_rows=50_000)
        self.assertTrue((out / "report.json").exists() and (out / "summary.md").exists())
        loaded = json.loads((out / "report.json").read_text(encoding="utf-8"))           # strict JSON
        d = loaded["per_day"][DAY]
        self.assertTrue(d["is_expiry_day"])
        self.assertEqual(d["index_gaps_over_5s"][0]["from"], "14:15:00")
        a10 = loaded["pooled"]["a_implied_vs_realised"]["all"]["10min"]["to_1530"]
        self.assertGreater(a10["n"], 1000)
        b = loaded["pooled"]["b_random_entry"]["all"]["ce"]["10min"]
        self.assertGreater(b["net"]["n"], 1000)
        self.assertLess(b["net_worse"]["mean"], b["net"]["mean"])
        self.assertIsNotNone(b["gross_bid_minus_ask"].get("mean"))
        self.assertIn("c_size_rule_replay", loaded["pooled"])
        self.assertIn(DAY, rep["size_rule_replay"])
        with self.assertRaises(z.Step0Error):                                         # single run
            z.run([DAY], self.gap_file.parent, out, now=datetime(2026, 12, 16, 16, 0))

    def test_existing_report_refused_before_reading(self):
        out = self.dir / "out_exists"
        out.mkdir()
        (out / "report.json").write_text("{}")
        with self.assertRaises(z.Step0Error):
            z.run([DAY], self.dir / "no_such_dir", out, now=datetime(2026, 12, 16, 16, 0))


if __name__ == "__main__":
    unittest.main()
