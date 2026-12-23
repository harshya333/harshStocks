"""Part AC (Direction Engine, Stage 0) on synthetic data only: Black-76, implied and straddle volatility, delta, the
aggressor rule, the chain flow, the skew change, the OI build-up, the inputs table (kinds outside IDX/CE/PE/EQ change
nothing), the mirror-symmetric engine, leave-one-session-out without leakage, scoring, the gate, the pipeline view, a
whole synthetic world (run once, Part Z tables read-only, writes only its own folders), the CLI and isolation."""
import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import direction_engine as de
from ml_pipeline import outcome_ledger as ol

SHORT = 1501                                  # 09:15:00 .. 09:40:00 in the synthetic worlds


def _short_grid(day):
    return pd.date_range(f"{day} 09:15:00", periods=SHORT, freq="1s")


def _raw_day(day, side="CE", pe_oi_slope=0.0, drift=0.0, seed=1, extra_kinds=False, drop=None):
    """Synthetic recorder rows: index, CE/PE of two weeklies (strikes 24700-25300), six stocks. Contracts of `side`
    trade at the ask (bought), the others at the bid (sold)."""
    rng = np.random.default_rng(seed)
    ts = _short_grid(day)
    n = len(ts)
    ix = 25000.0 + drift * np.arange(n) + np.cumsum(rng.normal(0, 0.3, n))
    cols = ["ts", "token", "kind", "strike", "expiry", "ltp", "best_bid", "best_ask", "volume", "oi"]
    parts = [pd.DataFrame({"ts": ts, "token": "99926000", "kind": "IDX", "strike": np.nan, "expiry": None, "ltp": ix,
                           "best_bid": np.nan, "best_ask": np.nan, "volume": 0.0, "oi": np.nan})]
    tok = 1000
    for e_days in (1, 8):
        e = (pd.Timestamp(day) + pd.Timedelta(days=e_days)).strftime("%Y-%m-%d")
        T = de.years_to_expiry(ts, e)
        for k in np.arange(24700.0, 25301.0, 50.0):
            for kind in ("CE", "PE"):
                tok += 1
                if drop and (e_days, k, kind) in drop:
                    continue
                vol_k = 0.12 if kind == "CE" else 0.12 + 0.005 * np.sin(np.arange(n) / 40.0)   # a moving skew
                px = np.maximum(de.black76(ix, k, vol_k, T, kind == "CE"), 3.0)
                bid, ask = px - 2.0, px + 2.0
                vol = np.cumsum(rng.integers(1, 4, n)).astype(float)
                oi = 1e5 + (pe_oi_slope * np.arange(n) if kind == "PE" else 0.0)
                parts.append(pd.DataFrame({"ts": ts, "token": str(tok), "kind": kind, "strike": k, "expiry": e,
                                           "ltp": ask if kind == side else bid, "best_bid": bid, "best_ask": ask,
                                           "volume": vol, "oi": oi}))
    for s in range(6):
        m = 1000.0 + np.cumsum(rng.normal(0, 0.2, n)) + drift * 0.4 * np.arange(n)
        parts.append(pd.DataFrame({"ts": ts, "token": f"eq{s}", "kind": "EQ", "strike": np.nan, "expiry": None,
                                   "ltp": m, "best_bid": m - 0.05, "best_ask": m + 0.05, "volume": 0.0, "oi": np.nan}))
    if extra_kinds:
        for kind, tk in (("FUT", "fut1"), ("VIX", "vix1")):
            parts.append(pd.DataFrame({"ts": ts, "token": tk, "kind": kind, "strike": np.nan, "expiry": "2026-12-29",
                                       "ltp": 1e9, "best_bid": 1e9, "best_ask": -5.0, "volume": 1e12, "oi": -1.0}))
    return pd.concat(parts, ignore_index=True)[cols]


def _write_flow(path, raw):
    out = raw.copy()
    out["ts"] = out["ts"].dt.strftime("%Y-%m-%dT%H:%M:%S")
    with gzip.open(path, "wt", encoding="utf-8") as f:
        out.to_csv(f, index=False)


def _ledger(day, seed):
    rng = np.random.default_rng(seed)
    i = np.arange(ol.FIRST_S, SHORT, ol.DECIDE_EVERY_S)
    cls, cur = [], "none"
    for _ in i:
        if rng.random() < 0.15:
            cur = rng.choice(["clean_up", "clean_down", "none", "two_sided"])
        cls.append(cur)
    T = pd.DataFrame({"day": day, "i": i, "t": [f"09:{15 + k // 60:02d}:{k % 60:02d}" for k in i],
                      "decision": True, "bucket": "09:20-09:45", "rv300": rng.uniform(0.5, 2.0, len(i)),
                      "cls_index": cls, "ce_net": rng.normal(0, 5, len(i)), "pe_net": rng.normal(0, 5, len(i))})
    return {"meta": {"day": day, "version": ol.VERSION, "expiry_day": False}, "table": T}


class BlackScholes(unittest.TestCase):
    def test_parity_and_implied_vol_round_trip(self):
        F, T = 25000.0, 3 / 365
        for K in (24700.0, 25000.0, 25300.0):
            c, p = de.black76(F, K, 0.15, T, True), de.black76(F, K, 0.15, T, False)
            self.assertAlmostEqual(float(c - p), F - K, places=6)
            self.assertAlmostEqual(float(de.implied_vol(c, F, K, T, True)), 0.15, places=6)
            self.assertAlmostEqual(float(de.implied_vol(p, F, K, T, False)), 0.15, places=6)

    def test_straddle_vol_and_missing_values(self):
        F, K, T = 25020.0, 25000.0, 2 / 365
        st = de.black76(F, K, 0.11, T, True) + de.black76(F, K, 0.11, T, False)
        self.assertAlmostEqual(float(de.straddle_vol(st, F, K, T)), 0.11, places=6)
        self.assertTrue(np.isnan(de.straddle_vol(15.0, F, K, T)))          # below intrinsic (20)
        self.assertTrue(np.isnan(de.straddle_vol(np.nan, F, K, T)))
        self.assertTrue(np.isnan(de.implied_vol(1.0, F, 24900.0, T, True)))  # below intrinsic (120)

    def test_delta(self):
        F, T, s = 25000.0, 5 / 365, 0.13
        for K in (24500.0, 25000.0, 25500.0):
            c, p = float(de.delta76(F, K, s, T, True)), float(de.delta76(F, K, s, T, False))
            self.assertTrue(0 < c < 1 and -1 < p < 0)
            self.assertAlmostEqual(c - p, 1.0, places=12)
        self.assertGreater(float(de.delta76(F, 24500.0, s, T, True)), float(de.delta76(F, 25500.0, s, T, True)))

    def test_years_to_expiry_floor(self):
        g = pd.date_range("2026-12-08 09:15:00", "2026-12-08 15:30:00", freq="1h")
        T = de.years_to_expiry(g, "2026-12-08")
        self.assertTrue(np.all(T >= de.T_FLOOR_S / de.YEAR_S - 1e-15))


class FlowPieces(unittest.TestCase):
    def test_signed_volume(self):
        f = pd.DataFrame({"ltp": [10.5, 11.0, 10.0, 10.5], "best_bid": [10.0] * 4, "best_ask": [11.0] * 4,
                          "volume": [0.0, 5.0, 8.0, 8.0]})
        sv, dv = de.signed_volume(f)
        np.testing.assert_array_equal(dv, [0.0, 5.0, 3.0, 0.0])
        np.testing.assert_array_equal(sv, [0.0, 5.0, -3.0, 0.0])

    def test_flow_ratio_needs_ten_active_seconds(self):
        num, den = np.ones(60), np.ones(60)
        active = np.zeros(60, bool)
        active[:9] = True
        self.assertTrue(np.isnan(de.flow_ratio(num, den, active, 60)[-1]))
        active[9] = True
        self.assertAlmostEqual(de.flow_ratio(num, den, active, 60)[-1], 1.0)

    def test_skew_change_sign(self):
        rng = np.random.default_rng(3)
        rr = 0.001 * np.arange(2000) + rng.normal(0, 0.002, 2000)      # puts getting dearer: bearish
        out = de.skew_change(rr, 60)
        self.assertTrue(np.isnan(out[:300]).all())
        self.assertLess(np.nanmean(out), 0)

    def test_lag_and_atm(self):
        np.testing.assert_array_equal(de.lag(np.array([1.0, 2.0, 3.0]), 1)[1:], [1.0, 2.0])
        self.assertTrue(np.isnan(de.lag(np.array([1.0, 2.0]), 5)).all())
        np.testing.assert_array_equal(de.atm_strikes(np.array([25012.0, 25030.0, np.nan]))[:2], [25000.0, 25050.0])


class Inputs(unittest.TestCase):
    day = "2026-12-01"

    def build(self, **kw):
        return de.build_inputs(self.day, _raw_day(self.day, **kw), _short_grid(self.day))

    def test_columns_and_decision_seconds(self):
        X = self.build()
        self.assertEqual(list(X.columns), ["i"] + de.INPUTS + de.DESCRIPTIVE + de.REPORT_ONLY)
        np.testing.assert_array_equal(X["i"].to_numpy(), np.arange(300, 1501, 5))
        late = X[X["i"] >= 1300]
        for c in ("chain_flow60", "chain_flow300", "skew_chg60", "oi_build900", "atm_flow60", "syn_lead15", "mom60",
                  "breadth60", "oi_level"):
            self.assertTrue(np.isfinite(late[c]).all(), c)

    def test_other_kinds_change_nothing(self):
        a = self.build()
        b = self.build(extra_kinds=True)
        pd.testing.assert_frame_equal(a, b)

    def test_chain_flow_sign(self):
        up = self.build(side="CE")
        dn = self.build(side="PE")
        self.assertGreater(up["chain_flow60"].mean(), 0.2)
        self.assertLess(dn["chain_flow60"].mean(), -0.2)
        self.assertGreater(up["atm_flow60"].mean(), 0)
        self.assertLess(dn["atm_flow60"].mean(), 0)

    def test_oi_build_sign_and_missing_contract(self):
        X = self.build(pe_oi_slope=20.0)
        late = X[X["i"] >= 1000]
        self.assertTrue((late["oi_build900"] > 0).all())
        self.assertTrue((late["oi_level"] > 0).all())
        self.assertTrue(X.loc[X["i"] < 900, "oi_build900"].isna().all())
        Y = self.build(pe_oi_slope=20.0, drop={(1, 25100.0, "PE"), (1, 24900.0, "PE"), (1, 25000.0, "CE")})
        self.assertTrue(Y["oi_build900"].isna().all())

    def test_momentum_sign(self):
        X = self.build(drift=0.05)
        self.assertGreater(X["mom60"].mean(), 0)
        self.assertGreater(X["breadth60"].mean(), 0)

    def test_no_index_gives_empty_table(self):
        raw = _raw_day(self.day)
        X = de.build_inputs(self.day, raw[raw["kind"] != "IDX"], _short_grid(self.day))
        self.assertTrue(X.empty)

    def test_read_flow_drops_other_kinds(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / f"{self.day}.csv.gz"
            raw = _raw_day(self.day, extra_kinds=True)
            raw["ltp"] = raw["ltp"].astype(object)
            raw.loc[raw["kind"] == "FUT", "ltp"] = "garbage"
            _write_flow(p, raw)
            got = de.read_flow(p)
            self.assertEqual(set(got["kind"]), {"IDX", "CE", "PE", "EQ"})
            self.assertTrue(pd.api.types.is_float_dtype(got["ltp"]))


class Engine(unittest.TestCase):
    def data(self, n=600, seed=5, signal=1.5):
        rng = np.random.default_rng(seed)
        y = rng.integers(0, 2, n).astype(float)
        X = rng.normal(0, 1, (n, len(de.INPUTS)))
        X[:, 0] += signal * (2 * y - 1)
        return X, y

    def test_mirror_symmetry(self):
        X, y = self.data()
        m = de.fit_engine(X, y)
        p, q = de.predict_engine(m, X), de.predict_engine(m, -X)
        np.testing.assert_allclose(p + q, 1.0, atol=1e-12)
        self.assertGreater(m["coef"][0], 0)

    def test_missing_input_is_neutral(self):
        X, y = self.data()
        m = de.fit_engine(X, y)
        A = X[:5].copy()
        A[:, 3] = np.nan
        B = X[:5].copy()
        B[:, 3] = 0.0
        np.testing.assert_allclose(de.predict_engine(m, A), de.predict_engine(m, B))

    def test_clipping(self):
        m = {"scale": np.ones(len(de.INPUTS)), "coef": np.r_[1.0, np.zeros(len(de.INPUTS) - 1)]}
        big = np.zeros((1, len(de.INPUTS)))
        big[0, 0] = 1e6
        self.assertAlmostEqual(float(de.predict_engine(m, big)[0]), 1 / (1 + np.exp(-de.CLIP)))

    def frame(self, days=("d1", "d2", "d3", "d4"), per=150, signal=1.5):
        rng = np.random.default_rng(11)
        rows = []
        for d in days:
            y = rng.integers(0, 2, per).astype(float)
            X = rng.normal(0, 1, (per, len(de.INPUTS)))
            X[:, 0] += signal * (2 * y - 1)
            df = pd.DataFrame(X, columns=de.INPUTS)
            df["day"], df["y"], df["clean"] = d, y, True
            rows.append(df)
        return pd.concat(rows, ignore_index=True)

    def test_loso_has_no_leakage(self):
        D = self.frame()
        seen = []

        def fit(X, y):
            seen.append(len(X))
            return de.fit_engine(X, y)

        p, folds = de.loso(D, fit, de.predict_engine)
        for d, tr in folds.items():
            self.assertNotIn(d, tr)
            self.assertEqual(len(tr), 3)
        self.assertEqual(seen, [450] * 4)
        self.assertGreater(de.correct(p, D["y"].to_numpy()).mean(), 0.8)

    def test_loso_with_nothing_to_learn_is_near_half(self):
        D = self.frame(signal=0.0, per=400)
        p, _ = de.loso(D, de.fit_engine, de.predict_engine)
        self.assertLess(abs(de.correct(p, D["y"].to_numpy()).mean() - 0.5), 0.06)

    def test_lgb_twin_is_symmetric(self):
        X, y = self.data(n=800)
        m = de.fit_lgb(X, y)
        np.testing.assert_allclose(de.predict_lgb(m, X[:20]) + de.predict_lgb(m, -X[:20]), 1.0, atol=1e-9)


class Scoring(unittest.TestCase):
    def test_half_or_missing_is_wrong(self):
        ok = de.correct(np.array([0.7, 0.3, 0.5, np.nan, 0.6]), np.array([1.0, 0.0, 1.0, 0.0, 0.0]))
        np.testing.assert_array_equal(ok, [True, True, False, False, False])

    def test_sign_rule(self):
        np.testing.assert_array_equal(de.sign_rule(np.array([2.0, -1.0, 0.0, np.nan])), [1.0, 0.0, 0.5, 0.5])

    def test_first_rows(self):
        D = pd.DataFrame({"day": ["a"] * 7 + ["b"] * 2,
                          "i": [300, 305, 310, 320, 325, 330, 335, 300, 305],
                          "cls_index": ["clean_up", "clean_up", "clean_down", "clean_down", "none", "clean_up",
                                        "clean_up", "clean_up", "clean_up"]})
        np.testing.assert_array_equal(de.first_rows(D), [True, False, True, True, False, True, False, True, False])

    def test_bootstrap(self):
        days = np.repeat(["a", "b", "c", "d"], 50)
        ok = np.r_[np.ones(50), np.zeros(50), np.ones(50), np.zeros(50)]
        lo, hi = de.boot_acc(days, ok, 500)
        self.assertEqual((lo, hi), de.boot_acc(days, ok, 500))
        self.assertTrue(0.0 <= lo <= 0.5 <= hi <= 1.0)
        lo1, hi1 = de.boot_acc(days, np.ones(200), 500)
        self.assertEqual((lo1, hi1), (1.0, 1.0))

    def test_gate(self):
        self.assertEqual(de.gate(0.56, 0.501), "STAGE1_OPEN")
        self.assertEqual(de.gate(0.559, 0.6), "STOP")
        self.assertEqual(de.gate(0.60, 0.50), "STOP")
        self.assertEqual(de.gate(float("nan"), 0.6), "STOP")

    def test_pipeline_margin_and_spacing(self):
        i = np.arange(300, 2000, 5)
        D = pd.DataFrame({"day": "a", "i": i, "rv_high": True, "clean": True, "ce_net": 2.0, "pe_net": -1.0,
                          "mom60": 1.0})
        r = de.pipeline(D, np.full(len(D), 0.8))
        self.assertEqual(r["trades"], 6)                       # 300, 600, ..., 1800
        self.assertAlmostEqual(r["ENGINE"]["mean_net"], 2.0)
        self.assertAlmostEqual(r["RANDOM"]["mean_net"], 0.5)
        self.assertAlmostEqual(r["FADE"]["mean_net"], -1.0)
        self.assertEqual(de.pipeline(D, np.full(len(D), 0.53))["trades"], 0)
        D2 = D.assign(rv_high=False)
        self.assertEqual(de.pipeline(D2, np.full(len(D), 0.8))["trades"], 0)

    def test_side_nets(self):
        F = pd.DataFrame({"ce_net": [1.0, 1.0, 1.0], "pe_net": [-2.0, -2.0, -2.0]})
        v = de.side_nets(F, np.array([0.9, 0.1, 0.5]))
        self.assertEqual(list(v[:2]), [1.0, -2.0])
        self.assertTrue(np.isnan(v[2]))


class WholeWorld(unittest.TestCase):
    days = ("2026-12-01", "2026-12-02", "2026-12-03")

    def world(self, tmp):
        flow, ledger, out = Path(tmp) / "flow", Path(tmp) / "ledger", Path(tmp) / "out"
        flow.mkdir()
        ledger.mkdir()
        for k, d in enumerate(self.days):
            _write_flow(flow / f"{d}.csv.gz", _raw_day(d, side="CE" if k % 2 else "PE", seed=k, extra_kinds=True))
            pd.to_pickle(_ledger(d, k), ledger / f"{d}.pkl")
        return flow, ledger, out

    def test_run_once_read_only_and_own_folders(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(de, "second_grid", _short_grid):
            flow, ledger, out = self.world(tmp)
            files = sorted(ledger.glob("*.pkl")) + sorted(flow.glob("*.gz"))
            before = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime) for p in files}
            report = Path(tmp) / "models" / "stage0_report.json"
            rep = de.run(report, flow, ledger, out, self.days + ("2026-12-04",), n_boot=200,
                         fingerprint_files=sorted(ledger.glob("*.pkl")))
            self.assertTrue(report.exists())
            saved = json.loads(report.read_text(encoding="utf-8"))
            self.assertIn(saved["primary"]["verdict"], ("STOP", "STAGE1_OPEN"))
            self.assertEqual(rep["skipped_sessions"], ["2026-12-04"])
            self.assertEqual(rep["sessions"], list(self.days))
            self.assertTrue(rep["fingerprints_unchanged"])
            self.assertGreater(rep["episodes"], 10)
            for k in ("engine_description", "descriptive_rules", "options_view_first_rows", "pipeline_view",
                      "data_path", "existing_models"):
                self.assertIn(k, saved)
            self.assertIn("LGB_ENGINE", saved["descriptive_rules"])
            after = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime) for p in files}
            self.assertEqual(before, after)
            self.assertEqual(sorted(p.name for p in out.iterdir()), [f"{d}.pkl" for d in self.days])
            with self.assertRaises(FileExistsError):
                de.run(report, flow, ledger, out, self.days, n_boot=50, fingerprint_files=[])

    def test_cached_inputs_are_reused(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(de, "second_grid", _short_grid):
            flow, ledger, out = self.world(tmp)
            a = de.build_day(self.days[0], flow, out)
            with mock.patch.object(de, "read_flow", side_effect=AssertionError("should use the cache")):
                b = de.build_day(self.days[0], flow, out)
            pd.testing.assert_frame_equal(a, b)


class Cli(unittest.TestCase):
    def test_market_hours(self):
        self.assertTrue(de._market_hours(datetime(2026, 12, 8, 10, 0)))
        self.assertTrue(de._market_hours(datetime(2026, 12, 8, 15, 44)))
        self.assertFalse(de._market_hours(datetime(2026, 12, 8, 15, 45)))
        self.assertFalse(de._market_hours(datetime(2026, 12, 12, 10, 0)))      # Saturday

    def test_refusals(self):
        class Day(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 8, 11, 0)

        class Night(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 8, 21, 0)

        with mock.patch.object(de, "datetime", Day), mock.patch.object(de, "run") as run:
            self.assertEqual(de.main(["x", "stage0"]), 2)
            run.assert_not_called()
        with mock.patch.object(de, "datetime", Night), \
                mock.patch.object(de, "run", side_effect=FileExistsError("exists")):
            self.assertEqual(de.main(["x", "stage0"]), 3)


class Isolation(unittest.TestCase):
    def test_no_futures_in_the_code(self):
        src = Path(de.__file__).read_text(encoding="utf-8")
        for bad in ("FUT", "fut_", "VIX"):
            self.assertNotIn(bad, src)

    def test_nothing_imports_it(self):
        # Part AE (pre-registration 47f9e12) allows its research-only forward shadow test; Part BE (a93bba7) adds
        # its research-only money reading of the same frozen model. Nothing in the app imports either.
        root = Path(de.__file__).resolve().parent.parent
        for f in list((root / "ml_pipeline").rglob("*.py")) + list(root.glob("*.py")):
            if f.name not in ("direction_engine.py", "lgb_shadow.py", "ae_money.py"):
                self.assertNotIn("direction_engine", f.read_text(encoding="utf-8", errors="ignore"), str(f))

    def test_writes_only_its_folders(self):
        self.assertEqual(de.OUT_DIR, de.PROJECT_ROOT / "data" / "direction_engine")
        self.assertEqual(de.REPORT, de.MODELS_DIR / "direction_engine" / "stage0_report.json")

    def test_report_only_columns_are_never_inputs(self):
        self.assertFalse(set(de.REPORT_ONLY) & set(de.INPUTS))
        self.assertFalse(set(de.DESCRIPTIVE) & set(de.INPUTS))
        self.assertEqual(len(de.INPUTS), 10)

    def test_stage0_sessions_end_before_the_preregistration_day(self):
        self.assertEqual(len(de.STAGE0_DAYS), 9)
        self.assertTrue(all(d <= "2026-12-07" for d in de.STAGE0_DAYS))


if __name__ == "__main__":
    unittest.main()
