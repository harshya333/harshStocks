"""Part AD (Basket Flow, Stage 0) on synthetic data only: the stocks' signed rupees, basket flow, coherence,
persistence, the inputs table (kinds outside EQ/IDX change nothing), the fixed-sign BASKET rule and its mirror,
leave-one-session-out scales without leakage, scoring on all clean rows (amendment A), the 1.25 % gate, a whole
synthetic world (run once, Part Z tables read-only, writes only its own folders, Part AC's report quoted and
fingerprinted, never imported), the CLI and isolation."""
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

from ml_pipeline import basket_flow as bf
from ml_pipeline import outcome_ledger as ol

SHORT = 1501                                  # 09:15:00 .. 09:40:00 in the synthetic worlds
SYMBOLS = [f"S{k}-EQ" for k in range(10)]


def _short_grid(day):
    return pd.date_range(f"{day} 09:15:00", periods=SHORT, freq="1s")


def _raw_day(day, buy=(1,) * 10, seed=1, extra_kinds=False, n_stocks=10):
    """Synthetic recorder rows: the index and n stocks. Stock k trades at the ask when buy[k] > 0, at the bid when
    buy[k] < 0, and between bid and ask when buy[k] == 0. Every second some volume trades."""
    rng = np.random.default_rng(seed)
    ts = _short_grid(day)
    n = len(ts)
    cols = ["ts", "token", "kind", "symbol", "strike", "expiry", "ltp", "best_bid", "best_ask", "volume", "oi"]
    ix = 25000.0 + np.cumsum(rng.normal(0, 0.3, n))
    parts = [pd.DataFrame({"ts": ts, "token": "99926000", "kind": "IDX", "symbol": "Nifty 50", "strike": np.nan,
                           "expiry": None, "ltp": ix, "best_bid": np.nan, "best_ask": np.nan, "volume": 0.0,
                           "oi": np.nan})]
    for k in range(n_stocks):
        m = 1000.0 + 0.0 * np.arange(n)
        bid, ask = m - 0.05, m + 0.05
        ltp = ask if buy[k] > 0 else (bid if buy[k] < 0 else m)
        vol = np.cumsum(rng.integers(1, 5, n)).astype(float)
        parts.append(pd.DataFrame({"ts": ts, "token": f"eq{k}", "kind": "EQ", "symbol": SYMBOLS[k], "strike": np.nan,
                                   "expiry": None, "ltp": ltp, "best_bid": bid, "best_ask": ask, "volume": vol,
                                   "oi": np.nan}))
    if extra_kinds:
        for kind, tk in (("FU" + "T", "f1"), ("VI" + "X", "v1")):
            parts.append(pd.DataFrame({"ts": ts, "token": tk, "kind": kind, "symbol": "x", "strike": np.nan,
                                       "expiry": "2026-12-29", "ltp": 1e9, "best_bid": 1e9, "best_ask": -5.0,
                                       "volume": 1e12, "oi": -1.0}))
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


def _frame(ltp, bid, ask, vol):
    return pd.DataFrame({"ltp": ltp, "best_bid": bid, "best_ask": ask, "volume": vol})


class StockFlow(unittest.TestCase):
    def test_aggressor_sign_and_rupees(self):
        f = _frame([100.0, 100.1, 99.9, 100.0, 100.1], [99.9] * 5, [100.1] * 5, [50.0, 60.0, 65.0, 67.0, 60.0])
        S, R, dv = bf.stock_flow(f)
        np.testing.assert_allclose(dv, [0.0, 10.0, 5.0, 2.0, 0.0])          # first second 0; a fall counts 0
        np.testing.assert_allclose(R, [0.0, 1001.0, 499.5, 200.0, 0.0])
        np.testing.assert_allclose(S, [0.0, 1001.0, -499.5, 0.0, 0.0])     # at ask +, at bid -, between 0

    def test_missing_quotes_leave_the_second_unsigned(self):
        f = _frame([100.0, 100.1], [np.nan, np.nan], [np.nan, np.nan], [1.0, 3.0])
        S, R, _ = bf.stock_flow(f)
        self.assertEqual(S[1], 0.0)
        self.assertGreater(R[1], 0.0)


class BasketPieces(unittest.TestCase):
    def test_basket_flow_ratio_and_minimum_activity(self):
        n = 100
        S, R = np.ones(n), np.ones(n)
        act = np.ones(n)
        out = bf.basket_flow(S, R, act, 60)
        self.assertTrue(np.isnan(out[8]))                                   # only 9 active stock-seconds
        self.assertAlmostEqual(out[9], 1.0)
        self.assertAlmostEqual(bf.basket_flow(-S, R, act, 60)[50], -1.0)
        self.assertTrue(np.all(np.isnan(bf.basket_flow(S, np.zeros(n), act, 60))))

    def test_coherence_counts_stocks_beyond_the_threshold(self):
        n = 400
        per = [(np.ones(n), np.ones(n))] * 6 + [(-np.ones(n), np.ones(n))] * 3 + [(0.05 * np.ones(n), np.ones(n))]
        self.assertAlmostEqual(bf.coherence(per)[-1], (6 - 3) / 10)         # the 0.05 stock counts neither way
        self.assertTrue(np.isnan(bf.coherence(per[:4])[-1]))                 # fewer than 5 stocks with a ratio
        none = [(np.zeros(n), np.zeros(n))] * 10
        self.assertTrue(np.isnan(bf.coherence(none)[-1]))

    def test_persistence_blocks(self):
        n = 1200
        S = np.ones(n)
        S[0] = 0.0
        P = bf.persistence(S)
        self.assertAlmostEqual(P[1000], 1.0)
        self.assertAlmostEqual(P[300], 5 / 15)                               # blocks ending 300..60; 0 and earlier 0
        S2 = np.zeros(n)
        S2[-180:] = 1.0
        self.assertAlmostEqual(bf.persistence(S2)[-1], 3 / 15)
        self.assertAlmostEqual(bf.persistence(-S)[1000], -1.0)


class Inputs(unittest.TestCase):
    day = "2026-12-01"

    def table(self, **kw):
        return bf.build_inputs(self.day, _raw_day(self.day, **kw), _short_grid(self.day))

    def test_other_kinds_change_nothing(self):
        a, sa = self.table(seed=3)
        b, sb = self.table(seed=3, extra_kinds=True)
        pd.testing.assert_frame_equal(a, b)
        self.assertEqual(sa, sb)

    def test_all_buying_is_bullish_and_its_mirror_bearish(self):
        up, st = self.table(buy=(1,) * 10)
        dn, _ = self.table(buy=(-1,) * 10)
        row = up.iloc[-1]
        self.assertAlmostEqual(row["bflow60"], 1.0)
        self.assertAlmostEqual(row["bflow900"], 1.0)
        self.assertAlmostEqual(row["coherence300"], 1.0)
        self.assertAlmostEqual(row["persist900"], 1.0)
        for c in bf.INPUTS:
            self.assertAlmostEqual(dn.iloc[-1][c], -row[c])
        self.assertEqual(sorted(st["stocks"]), sorted(SYMBOLS))
        self.assertTrue(all(v == 0.0 for v in st["unsigned_rupee_share"].values()))

    def test_mixed_basket(self):
        X, st = self.table(buy=(1, 1, 1, 1, 1, 1, -1, -1, 0, 0))
        self.assertAlmostEqual(X.iloc[-1]["coherence300"], (6 - 2) / 10)
        self.assertGreater(X.iloc[-1]["bflow300"], 0.0)
        self.assertEqual(st["unsigned_rupee_share"]["S8-EQ"], 1.0)

    def test_too_few_stocks(self):
        X, _ = self.table(n_stocks=4)
        self.assertTrue(X["coherence300"].isna().all())
        self.assertTrue(X["bflow300"].notna().any())

    def test_decision_seconds_and_columns(self):
        X, _ = self.table()
        self.assertEqual(list(X.columns), ["i"] + bf.INPUTS + bf.REPORT_ONLY)
        self.assertEqual(int(X["i"].iloc[0]), ol.FIRST_S)
        self.assertTrue((np.diff(X["i"]) == ol.DECIDE_EVERY_S).all())


class Rule(unittest.TestCase):
    def test_mirror_missing_and_clip(self):
        X = np.array([[1.0, 2.0, np.nan, -1.0, 0.5], [100.0, 0.0, 0.0, 0.0, 0.0]])
        sc = np.ones(5)
        s = bf.basket_score(X, sc)
        np.testing.assert_allclose(bf.basket_score(-X, sc), -s)
        self.assertAlmostEqual(s[0], (1 + 2 + 0 - 1 + 0.5) / 5)
        self.assertAlmostEqual(s[1], bf.CLIP / 5)

    def test_zero_score_counts_wrong(self):
        p = bf.as_p(np.array([0.3, -0.2, 0.0, np.nan]))
        np.testing.assert_allclose(p, [1.0, 0.0, 0.5, 0.5])
        ok = bf.correct(p, np.array([1.0, 0.0, 1.0, 0.0]))
        self.assertEqual(ok.tolist(), [True, True, False, False])

    def test_loso_scales_never_see_the_scored_session(self):
        rng = np.random.default_rng(0)
        days = ["a", "b", "c"]
        inputs = {d: pd.DataFrame(rng.normal(0, 1 + k, (50, 5)), columns=bf.INPUTS) for k, d in enumerate(days)}
        D = pd.concat([inputs[d].assign(day=d) for d in days], ignore_index=True)
        s, scales = bf.loso_basket(D, inputs)
        for d in days:
            others = pd.concat([inputs[o] for o in days if o != d]).to_numpy(float)
            np.testing.assert_allclose(scales[d], np.nanstd(others, axis=0))
        inputs2 = dict(inputs)
        inputs2["a"] = inputs["a"] * 1000.0
        D2 = pd.concat([inputs2[d].assign(day=d) for d in days], ignore_index=True)
        _, scales2 = bf.loso_basket(D2, inputs2)
        np.testing.assert_allclose(scales2["a"], scales["a"])               # its own size never sets its scale

    def test_fit_is_mirror_symmetric(self):
        rng = np.random.default_rng(1)
        X = rng.normal(size=(300, 5))
        y = (X[:, 0] + rng.normal(0, 1, 300) > 0).astype(float)
        m = bf.fit_lr(X, y)
        np.testing.assert_allclose(bf.predict_lr(m, -X), 1.0 - bf.predict_lr(m, X), atol=1e-12)


class Scoring(unittest.TestCase):
    def test_gate_and_quantile(self):
        self.assertEqual(bf.gate(0.60, 0.51), "STAGE1_OPEN")
        self.assertEqual(bf.gate(0.55, 0.51), "STOP")
        self.assertEqual(bf.gate(0.60, 0.50), "STOP")
        self.assertEqual(bf.gate(float("nan"), 0.6), "STOP")
        self.assertEqual(bf.GATE_Q, 0.0125)
        rng = np.random.default_rng(2)
        days = np.repeat(np.arange(7), 40)
        ok = rng.random(len(days)) < 0.6
        lo125, lo25, hi = bf.boot_acc(days, ok, (0.0125, 0.025, 0.975), 500)
        self.assertLessEqual(lo125, lo25)
        self.assertLess(lo25, hi)

    def test_pipeline_spacing_and_margin(self):
        D = pd.DataFrame({"day": "a", "i": np.arange(300, 1300, 5), "rv_high": True, "clean": True,
                          "ce_net": 1.0, "pe_net": -1.0, "mom60": 1.0})
        s = np.full(len(D), 0.5)
        s[:10] = 0.1                                                         # below the 0.25 margin
        out = bf.pipeline(D, s)
        self.assertEqual(out["trades"], 4)                                   # 350, 650, 950, 1250 (300 s apart)
        self.assertAlmostEqual(out["BASKET"]["mean_net"], 1.0)


class WholeWorld(unittest.TestCase):
    days = ("2026-12-01", "2026-12-02", "2026-12-03")

    def world(self, tmp):
        flow, ledger, out = Path(tmp) / "flow", Path(tmp) / "ledger", Path(tmp) / "out"
        models = Path(tmp) / "models"
        for p in (flow, ledger, models / "part_ac_folder"):
            p.mkdir(parents=True)
        pats = [(1,) * 6 + (-1,) * 4, (-1,) * 7 + (1,) * 3, (1, -1) * 5]
        for k, d in enumerate(self.days):
            _write_flow(flow / f"{d}.csv.gz", _raw_day(d, buy=pats[k], seed=k, extra_kinds=True))
            pd.to_pickle(_ledger(d, k), ledger / f"{d}.pkl")
        ac = {"protocol": "docs/SCALP_RESEARCH.md Part AC (2a4107e)",
              "primary": {"n": 10, "accuracy": 0.5, "ci95": [0.4, 0.6], "verdict": "STOP"},
              "engine_description": {"by_session": {"2026-12-01": {"n": 4, "accuracy": 0.5},
                                                    "2026-11-25": {"n": 6, "accuracy": 0.5}}}}
        (models / "part_ac_folder" / "stage0_report.json").write_text(json.dumps(ac), encoding="utf-8")
        return flow, ledger, out, models

    def test_run_once_read_only_and_own_folders(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(bf, "second_grid", _short_grid):
            flow, ledger, out, models = self.world(tmp)
            files = sorted(ledger.glob("*.pkl")) + sorted(flow.glob("*.gz")) + sorted(models.rglob("*.json"))
            before = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime) for p in files}
            report = models / "basket_flow" / "stage0_report.json"
            rep = bf.run(report, flow, ledger, out, self.days + ("2026-12-04",), n_boot=200,
                         fingerprint_files=sorted(ledger.glob("*.pkl")), models_dir=models)
            saved = json.loads(report.read_text(encoding="utf-8"))
            self.assertIn(saved["primary"]["verdict"], ("STOP", "STAGE1_OPEN"))
            self.assertEqual(saved["primary"]["rows"], "all clean decision rows (amendment A)")
            self.assertEqual(saved["primary"]["n"], saved["clean_rows"])
            self.assertEqual(rep["skipped_sessions"], ["2026-12-04"])
            self.assertEqual(rep["sessions"], list(self.days))
            self.assertTrue(rep["fingerprints_unchanged"])
            self.assertEqual(saved["part_ac_quoted"]["common_sessions"], {"2026-12-01": {"n": 4, "accuracy": 0.5}})
            self.assertGreater(rep["clean_rows"], rep["episodes"])
            for k in ("basket_description_all_clean", "basket_description_first_rows", "rules_by_view",
                      "options_view_first_rows", "options_view_all_clean", "pipeline_view", "data_path",
                      "existing_models", "unsigned_rupee_share_by_session", "basket_scales_by_left_out_session"):
                self.assertIn(k, saved)
            self.assertEqual(set(saved["rules_by_view"]), {"all_clean", "first_rows", "clean_rv_high"})
            self.assertIn("FIT", saved["rules_by_view"]["all_clean"])
            after = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime) for p in files}
            self.assertEqual(before, after)
            self.assertEqual(sorted(p.name for p in out.iterdir()), [f"{d}.pkl" for d in self.days])
            with self.assertRaises(FileExistsError):
                bf.run(report, flow, ledger, out, self.days, n_boot=50, fingerprint_files=[], models_dir=models)

    def test_other_reports_are_fingerprinted_but_not_its_own(self):
        with tempfile.TemporaryDirectory() as tmp:
            models = Path(tmp)
            for name in ("part_ac_folder", "basket_flow"):
                (models / name).mkdir()
                (models / name / "stage0_report.json").write_text("{}", encoding="utf-8")
            self.assertEqual([p.parent.name for p in bf.other_reports(models)], ["part_ac_folder"])

    def test_cached_inputs_are_reused(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(bf, "second_grid", _short_grid):
            flow, ledger, out, _ = self.world(tmp)
            a, sa = bf.build_day(self.days[0], flow, out)
            with mock.patch.object(bf, "read_flow", side_effect=AssertionError("should use the cache")):
                b, sb = bf.build_day(self.days[0], flow, out)
            pd.testing.assert_frame_equal(a, b)
            self.assertEqual(sa, sb)


class Cli(unittest.TestCase):
    def test_market_hours(self):
        self.assertTrue(bf._market_hours(datetime(2026, 12, 8, 10, 0)))
        self.assertTrue(bf._market_hours(datetime(2026, 12, 8, 15, 44)))
        self.assertFalse(bf._market_hours(datetime(2026, 12, 8, 15, 45)))
        self.assertFalse(bf._market_hours(datetime(2026, 12, 12, 10, 0)))      # Saturday

    def test_refusals(self):
        class Day(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 8, 11, 0)

        class Night(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 8, 21, 0)

        with mock.patch.object(bf, "datetime", Day), mock.patch.object(bf, "run") as run:
            self.assertEqual(bf.main(["x", "stage0"]), 2)
            run.assert_not_called()
        with mock.patch.object(bf, "datetime", Night), \
                mock.patch.object(bf, "run", side_effect=FileExistsError("exists")):
            self.assertEqual(bf.main(["x", "stage0"]), 3)


class Isolation(unittest.TestCase):
    def test_no_futures_and_no_part_ac_import_in_the_code(self):
        src = Path(bf.__file__).read_text(encoding="utf-8")
        for bad in ("FU" + "T", "fut_", "VI" + "X", "direction" + "_engine"):
            self.assertNotIn(bad, src)

    def test_nothing_imports_it(self):
        root = Path(bf.__file__).resolve().parent.parent
        for f in list((root / "ml_pipeline").rglob("*.py")) + list(root.glob("*.py")):
            # Parts AF (02b5073) and AG (0f25a34) in docs/SCALP_RESEARCH.md reuse the building blocks read-only
            if f.name not in ("basket_flow.py", "absorption.py", "sweep_reclaim.py"):
                self.assertNotIn("basket_flow", f.read_text(encoding="utf-8", errors="ignore"), str(f))

    def test_writes_only_its_folders(self):
        self.assertEqual(bf.OUT_DIR, bf.PROJECT_ROOT / "data" / "basket_flow")
        self.assertEqual(bf.REPORT, bf.MODELS_DIR / "basket_flow" / "stage0_report.json")

    def test_sessions_inputs_and_gate_are_as_registered(self):
        self.assertEqual(len(bf.STAGE0_DAYS), 7)
        self.assertTrue(all("2026-11-27" <= d <= "2026-12-07" for d in bf.STAGE0_DAYS))
        self.assertEqual(bf.INPUTS, ["bflow60", "bflow300", "bflow900", "coherence300", "persist900"])
        self.assertFalse(set(bf.REPORT_ONLY) & set(bf.INPUTS))
        self.assertEqual((bf.GATE_ACC, bf.GATE_Q, bf.GATE_LOW), (0.56, 0.0125, 0.50))
        self.assertEqual(bf.KINDS, ("EQ", "IDX"))


if __name__ == "__main__":
    unittest.main()
