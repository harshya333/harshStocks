"""Part AF (Absorption, Stage 0) on synthetic data only: the forward min/max, sell hits and buy lifts and whether their
level held (known only 10 s later), the pooled ratio and its minimum events, breadth, the inputs table (other kinds
change nothing, no look-ahead), labels from Part Z tables read-only or built in memory into this part's folder, the
fixed-sign ABSORB rule, leave-one-session-out scales, the 0.83 % gate, the mechanism rows, a whole synthetic world (run
once, read-only, own folders), the CLI and isolation."""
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

from ml_pipeline import absorption as af
from ml_pipeline import outcome_ledger as ol

SHORT = 1501                                  # 09:15:00 .. 09:40:00 in the synthetic worlds


def _short_grid(day):
    return pd.date_range(f"{day} 09:15:00", periods=SHORT, freq="1s")


def _stock(n, trend, seed):
    """One stock: the mid moves one tick (0.05) every 6 s in the trend's direction (0 = flat); sell hits at the bid
    and buy lifts at the ask on alternate seconds."""
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    mid = 1000.0 + trend * 0.05 * (t // 6)
    bid, ask = mid - 0.05, mid + 0.05
    ltp = np.where(t % 2 == 0, bid, ask)
    vol = np.cumsum(rng.integers(1, 5, n)).astype(float)
    return ltp, bid, ask, vol


def _raw_day(day, trends=(1,) * 6, seed=1, extra_kinds=False, ts=None):
    ts = _short_grid(day) if ts is None else ts
    n = len(ts)
    rng = np.random.default_rng(seed)
    cols = ["ts", "token", "kind", "symbol", "strike", "expiry", "ltp", "best_bid", "best_ask", "volume", "oi"]
    parts = [pd.DataFrame({"ts": ts, "token": "99926000", "kind": "IDX", "symbol": "Nifty 50", "strike": np.nan,
                           "expiry": None, "ltp": 25000.0 + np.cumsum(rng.normal(0, 0.3, n)), "best_bid": np.nan,
                           "best_ask": np.nan, "volume": 0.0, "oi": np.nan})]
    for k, tr in enumerate(trends):
        ltp, bid, ask, vol = _stock(n, tr, seed + k)
        parts.append(pd.DataFrame({"ts": ts, "token": f"eq{k}", "kind": "EQ", "symbol": f"S{k}-EQ", "strike": np.nan,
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


def _table(day, seed):
    rng = np.random.default_rng(seed)
    i = np.arange(ol.FIRST_S, SHORT, ol.DECIDE_EVERY_S)
    cls, cur = [], "none"
    for _ in i:
        if rng.random() < 0.15:
            cur = rng.choice(["clean_up", "clean_down", "none", "two_sided"])
        cls.append(cur)
    return pd.DataFrame({"day": day, "i": i, "t": [f"09:{15 + k // 60:02d}:{k % 60:02d}" for k in i],
                         "decision": True, "bucket": "09:20-09:45", "rv300": rng.uniform(0.5, 2.0, len(i)),
                         "cls_index": cls, "ce_net": rng.normal(0, 5, len(i)), "pe_net": rng.normal(0, 5, len(i))})


def _ledger(day, seed):
    return {"meta": {"day": day, "version": ol.VERSION, "expiry_day": False}, "table": _table(day, seed)}


def _frame(ltp, bid, ask, vol):
    return pd.DataFrame({"ltp": ltp, "best_bid": bid, "best_ask": ask, "volume": vol})


class Pieces(unittest.TestCase):
    def test_forward_min_and_max(self):
        x = np.array([3.0, 1.0, 2.0, np.nan, 5.0])
        np.testing.assert_allclose(af.fwd_extreme(x, 1, "min"), [1, 1, 2, 5, 5])
        np.testing.assert_allclose(af.fwd_extreme(x, 1, "max"), [3, 2, 2, 5, 5])
        self.assertTrue(np.isnan(af.fwd_extreme(np.array([1.0, np.nan, np.nan]), 1, "min")[1]))

    def test_hits_lifts_held_and_known_ten_seconds_later(self):
        n = 50
        bid, ask = np.full(n, 100.0), np.full(n, 100.1)
        bid[18:21] = 99.95                     # the level hit at 15 breaks within 10 s
        ask[37] = 100.15                       # the level lifted at 30 breaks within 10 s
        ltp = np.full(n, 100.05)               # between bid and ask: unsigned
        ltp[[5, 15]] = 100.0                   # sell hits at the bid
        ltp[[25, 30]] = 100.1                  # buy lifts at the ask
        vol = np.arange(n, dtype=float)
        ev = af.stock_events(_frame(ltp, bid, ask, vol), hold=10)
        self.assertEqual(list(np.flatnonzero(ev["nS"])), [15, 25])
        self.assertEqual(list(np.flatnonzero(ev["SRH"])), [15])
        self.assertEqual(list(np.flatnonzero(ev["nB"])), [35, 40])
        self.assertEqual(list(np.flatnonzero(ev["BRH"])), [35])
        self.assertAlmostEqual(ev["SR"][15], 100.0)
        self.assertAlmostEqual(ev["BR"][35], 100.1)

    def test_pooled_ratio_and_minimum_events(self):
        ev = {"SR": np.array([1., 1, 1, 0]), "SRH": np.array([1., 0, 1, 0]), "BR": np.array([0., 2, 2, 0]),
              "BRH": np.array([0., 0, 2, 0]), "nS": np.array([1., 1, 1, 0]), "nB": np.array([0., 1, 1, 0])}
        r = af.absorb_ratio(ev, 4, 2)
        self.assertTrue(np.isnan(r[0]) and np.isnan(r[1]))
        self.assertAlmostEqual(r[2], 2 / 3 - 1 / 2)
        self.assertTrue(np.isnan(af.absorb_ratio(ev, 4, 3)[3]))

    def test_breadth_counts_stocks_beyond_the_threshold(self):
        n = 10
        one, zero = np.ones(n), np.zeros(n)

        def ev(sell_held, buy_held):
            return {"SR": one, "SRH": one * sell_held, "BR": one, "BRH": one * buy_held, "nS": one, "nB": one}

        stocks = [ev(1, 0)] * 4 + [ev(0, 1), ev(1, 1)]
        b = af.breadth(stocks, 10)
        self.assertTrue(np.isnan(b[3]))         # fewer than 5 events per stock so far
        self.assertAlmostEqual(b[-1], (4 - 1) / 6)
        self.assertTrue(np.isnan(af.breadth(stocks[:4], 10)[-1]))
        self.assertEqual(len(af.breadth([], 10)), 0)
        _ = zero


class Inputs(unittest.TestCase):
    day = "2026-12-01"

    def build(self, raw):
        return af.build_inputs(self.day, raw, _short_grid(self.day))

    def test_rising_is_bullish_falling_bearish(self):
        up, st = self.build(_raw_day(self.day, (1,) * 6))
        dn, _ = self.build(_raw_day(self.day, (-1,) * 6))
        late = up["i"] >= 1200
        for c in af.INPUTS:
            self.assertTrue((up.loc[late, c] > 0.9).all(), c)
            self.assertTrue((dn.loc[late, c] < -0.9).all(), c)
        self.assertEqual(len(st["stocks"]), 6)
        self.assertAlmostEqual(st["held"]["S0-EQ"]["sell_held_rupee_share"], 1.0)
        self.assertAlmostEqual(st["held"]["S0-EQ"]["buy_held_rupee_share"], 0.0)

    def test_other_kinds_change_nothing(self):
        a, _ = self.build(_raw_day(self.day, (1, -1, 0, 1, -1, 1)))
        b, _ = self.build(_raw_day(self.day, (1, -1, 0, 1, -1, 1), extra_kinds=True))
        pd.testing.assert_frame_equal(a, b)

    def test_no_look_ahead(self):
        k = 900
        raw = _raw_day(self.day, (1,) * 6)
        later = _raw_day(self.day, (-1,) * 6, seed=9)
        cut = raw["ts"] > _short_grid(self.day)[k]
        mixed = pd.concat([raw[~cut], later[later["ts"] > _short_grid(self.day)[k]]], ignore_index=True)
        a, _ = self.build(raw)
        b, _ = self.build(mixed)
        early = a["i"] <= k
        cols = af.INPUTS + ["mom60", "mom300", "bflow300"]
        pd.testing.assert_frame_equal(a.loc[early, cols].reset_index(drop=True),
                                      b.loc[early, cols].reset_index(drop=True))
        self.assertFalse(a.loc[~early, "absorb300"].equals(b.loc[~early, "absorb300"]))

    def test_too_few_stocks_leave_breadth_missing(self):
        X, _ = self.build(_raw_day(self.day, (1,) * 4))
        self.assertTrue(X["absorb_breadth300"].isna().all())
        self.assertTrue((X.loc[X["i"] >= 1200, "absorb300"] > 0.9).all())

    def test_decision_seconds_and_columns(self):
        X, _ = self.build(_raw_day(self.day))
        self.assertEqual(list(X.columns), ["i"] + af.INPUTS + af.REPORT_ONLY)
        self.assertEqual(int(X["i"].iloc[0]), ol.FIRST_S)
        self.assertTrue((np.diff(X["i"]) == ol.DECIDE_EVERY_S).all())


class Labels(unittest.TestCase):
    day = "2026-12-08"

    def test_part_z_table_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            flow, ledger, out = Path(tmp) / "flow", Path(tmp) / "ledger", Path(tmp) / "out"
            flow.mkdir(), ledger.mkdir()
            _write_flow(flow / f"{self.day}.csv.gz", _raw_day(self.day))
            pd.to_pickle(_ledger(self.day, 1), ledger / f"{self.day}.pkl")
            with mock.patch.object(ol, "read_session", side_effect=AssertionError("must read the table")):
                T, meta = af.session_labels(self.day, flow, ledger, out)
            self.assertEqual(meta["label_source"], "part_z_table")
            self.assertEqual(len(T), len(_table(self.day, 1)))
            self.assertFalse(out.exists())

    def test_built_in_memory_and_cached_in_own_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            flow, ledger, out = Path(tmp) / "flow", Path(tmp) / "ledger", Path(tmp) / "out"
            flow.mkdir(), ledger.mkdir()
            _write_flow(flow / f"{self.day}.csv.gz", _raw_day(self.day))
            ix = np.ones(SHORT)
            with mock.patch.object(ol, "read_session", return_value=(ix, {(25000.0, "CE"): {}}, self.day)), \
                    mock.patch.object(ol, "build_session", return_value=_table(self.day, 2)) as bs:
                T, meta = af.session_labels(self.day, flow, ledger, out)
                bs.assert_called_once()
            self.assertEqual(meta["label_source"], "built_in_memory")
            self.assertTrue(meta["expiry_day"])
            self.assertEqual(list(ledger.iterdir()), [])
            self.assertTrue((out / "labels" / f"{self.day}.pkl").exists())
            with mock.patch.object(ol, "read_session", side_effect=AssertionError("should use the cache")):
                T2, _ = af.session_labels(self.day, flow, ledger, out)
            pd.testing.assert_frame_equal(T, T2)


class Rule(unittest.TestCase):
    def test_mirror_missing_and_clip(self):
        X = np.array([[0.5, -0.2, np.nan], [100.0, 0.0, 0.0]])
        sc = np.ones(3)
        np.testing.assert_allclose(af.absorb_score(-X, sc), -af.absorb_score(X, sc))
        self.assertAlmostEqual(af.absorb_score(X, sc)[0], 0.1)
        self.assertAlmostEqual(af.absorb_score(X, sc)[1], 4.0 / 3)

    def test_loso_scales_never_see_the_scored_session(self):
        D = pd.DataFrame({"day": ["a"] * 3 + ["b"] * 3, "absorb300": [1.0, -1, 1, 1, 1, 1],
                          "absorb900": 0.0, "absorb_breadth300": 0.0})
        inputs = {"a": D[D["day"] == "a"][af.INPUTS], "b": pd.DataFrame({c: [9.0, -9.0] for c in af.INPUTS})}
        s, scales = af.loso_absorb(D, inputs)
        self.assertAlmostEqual(scales["a"][0], 9.0)
        self.assertAlmostEqual(scales["b"][0], np.std([1.0, -1, 1]))
        self.assertTrue((s[:3] * np.array([1, -1, 1]) > 0).all())


class Scoring(unittest.TestCase):
    def test_gate(self):
        self.assertAlmostEqual(af.GATE_Q, 0.025 / 3)
        self.assertEqual(af.gate(0.56, 0.5001), "STAGE1_OPEN")
        self.assertEqual(af.gate(0.5599, 0.9), "STOP")
        self.assertEqual(af.gate(0.70, 0.50), "STOP")
        self.assertEqual(af.gate(float("nan"), 0.6), "STOP")

    def test_mechanism_rows(self):
        C = pd.DataFrame({"day": ["a"] * 4, "y": [1.0, 0.0, 1.0, 0.0], "bflow300": [-0.5, 0.5, 0.5, np.nan],
                          "mom300": [1.0, 1.0, -1.0, 1.0]})
        s = np.array([1.0, -1.0, 1.0, 1.0])
        m = af.mechanism_rows(C, s, 50)
        self.assertEqual(m["disagrees_with_flow"]["n"], 2)
        self.assertEqual(m["disagrees_with_flow"]["accuracy"], 1.0)
        self.assertEqual(m["agrees_with_flow"]["n"], 1)
        self.assertEqual(m["disagrees_with_mom300"]["n"], 2)
        self.assertEqual(m["agrees_with_mom300"]["accuracy"], 0.5)


class WholeWorld(unittest.TestCase):
    days = ("2026-12-01", "2026-12-02", "2026-12-08")

    def world(self, tmp):
        flow, ledger, out = Path(tmp) / "flow", Path(tmp) / "ledger", Path(tmp) / "out"
        models = Path(tmp) / "models"
        for p in (flow, ledger, models / "part_ad_folder", models / "frozen_folder"):
            p.mkdir(parents=True)
        pats = [(1,) * 4 + (-1,) * 2, (-1,) * 5 + (1,), (1, -1) * 3]
        for k, d in enumerate(self.days):
            _write_flow(flow / f"{d}.csv.gz", _raw_day(d, trends=pats[k], seed=k, extra_kinds=True))
            if d != "2026-12-08":
                pd.to_pickle(_ledger(d, k), ledger / f"{d}.pkl")
        ad = {"protocol": "docs/SCALP_RESEARCH.md Part AD", "primary": {"rows": "all", "n": 10, "accuracy": 0.516,
                                                                      "ci95": [0.4, 0.6], "verdict": "STOP"}}
        (models / "part_ad_folder" / "stage0_report.json").write_text(json.dumps(ad), encoding="utf-8")
        (models / "frozen_folder" / "frozen_x.pkl").write_bytes(b"model")
        return flow, ledger, out, models

    def test_run_once_read_only_and_own_folders(self):
        mem = (np.ones(SHORT), {(25000.0, "CE"): {}}, "2026-12-29")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(af, "second_grid", _short_grid), \
                mock.patch.object(ol, "read_session", return_value=mem), \
                mock.patch.object(ol, "build_session", side_effect=lambda d, ix, book: _table(d, 7)):
            flow, ledger, out, models = self.world(tmp)
            files = sorted(ledger.glob("*.pkl")) + sorted(flow.glob("*.gz")) + sorted(models.rglob("*.*"))
            before = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime) for p in files}
            report = models / "absorption" / "stage0_report.json"
            rep = af.run(report, flow, ledger, out, self.days + ("2026-12-09",), n_boot=200,
                         fingerprint_files=sorted(ledger.glob("*.pkl")), models_dir=models)
            saved = json.loads(report.read_text(encoding="utf-8"))
            self.assertIn(saved["primary"]["verdict"], ("STOP", "STAGE1_OPEN"))
            self.assertEqual(saved["primary"]["rows"], "all clean decision rows")
            self.assertEqual(saved["primary"]["n"], saved["clean_rows"])
            self.assertAlmostEqual(saved["primary"]["gate_low_q"], 0.025 / 3, places=4)   # the report rounds
            self.assertEqual(rep["skipped_sessions"], ["2026-12-09"])
            self.assertEqual(rep["sessions"], list(self.days))
            self.assertEqual(rep["label_source"], {"2026-12-01": "part_z_table", "2026-12-02": "part_z_table",
                                                   "2026-12-08": "built_in_memory"})
            self.assertEqual(saved["untouched_session"]["day"], "2026-12-08")
            self.assertGreater(saved["untouched_session"]["n"], 0)
            self.assertTrue(rep["fingerprints_unchanged"])
            self.assertEqual(saved["other_parts_quoted"]["part_ad_folder"]["primary"]["accuracy"], 0.516)
            for k in ("mechanism_rows", "absorb_description_all_clean", "absorb_description_first_rows",
                      "rules_by_view", "options_view_first_rows", "options_view_all_clean", "pipeline_view",
                      "held_shares_by_session", "absorb_scales_by_left_out_session"):
                self.assertIn(k, saved)
            self.assertEqual(set(saved["rules_by_view"]), {"all_clean", "first_rows", "clean_rv_high"})
            for k in ("ABSORB", "FIT", "FLOW", "MOM300"):
                self.assertIn(k, saved["rules_by_view"]["all_clean"])
            after = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime) for p in files}
            self.assertEqual(before, after)
            self.assertEqual(sorted(p.name for p in (out / "inputs").iterdir()), [f"{d}.pkl" for d in self.days])
            self.assertEqual(sorted(p.name for p in (out / "labels").iterdir()), ["2026-12-08.pkl"])
            self.assertEqual(sorted(p.name for p in ledger.iterdir()), ["2026-12-01.pkl", "2026-12-02.pkl"])
            with self.assertRaises(FileExistsError):
                af.run(report, flow, ledger, out, self.days, n_boot=50, fingerprint_files=[], models_dir=models)

    def test_frozen_models_and_other_reports_are_fingerprinted(self):
        with tempfile.TemporaryDirectory() as tmp:
            models = Path(tmp)
            for name in ("part_ad_folder", "absorption"):
                (models / name).mkdir()
                (models / name / "stage0_report.json").write_text("{}", encoding="utf-8")
            (models / "part_ad_folder" / "frozen_m.pkl").write_bytes(b"m")
            (models / "part_ad_folder" / "manifest.json").write_text("{}", encoding="utf-8")
            self.assertEqual([p.parent.name for p in af.other_reports(models)], ["part_ad_folder"])
            self.assertEqual([p.name for p in af.frozen_files(models)], ["frozen_m.pkl", "manifest.json"])


class Cli(unittest.TestCase):
    def test_market_hours(self):
        self.assertTrue(af._market_hours(datetime(2026, 12, 8, 9, 0)))
        self.assertTrue(af._market_hours(datetime(2026, 12, 8, 15, 44)))
        self.assertFalse(af._market_hours(datetime(2026, 12, 8, 15, 45)))
        self.assertFalse(af._market_hours(datetime(2026, 12, 12, 11, 0)))

    def test_refusals(self):
        class Day(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 9, 11, 0)

        class Night(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 9, 18, 0)

        with mock.patch.object(af, "datetime", Day), mock.patch.object(af, "run") as run:
            self.assertEqual(af.main(["x", "stage0"]), 2)
            run.assert_not_called()
        with mock.patch.object(af, "datetime", Night), \
                mock.patch.object(af, "run", side_effect=FileExistsError("exists")):
            self.assertEqual(af.main(["x", "stage0"]), 3)


class Isolation(unittest.TestCase):
    def test_no_futures_and_no_other_test_imports_in_the_code(self):
        src = Path(af.__file__).read_text(encoding="utf-8")
        for bad in ("FU" + "T", "fut_", "VI" + "X", "direction" + "_engine", "lgb" + "_shadow"):
            self.assertNotIn(bad, src)

    def test_nothing_imports_it(self):
        root = Path(af.__file__).resolve().parent.parent
        for f in list((root / "ml_pipeline").rglob("*.py")) + list(root.glob("*.py")):
            if f.name != "absorption.py":
                text = f.read_text(encoding="utf-8", errors="ignore")
                for bad in ("import absorption", "ml_pipeline.absorption", "from .absorption"):
                    self.assertNotIn(bad, text, str(f))

    def test_writes_only_its_folders(self):
        self.assertEqual(af.OUT_DIR, af.PROJECT_ROOT / "data" / "absorption")
        self.assertEqual(af.REPORT, af.MODELS_DIR / "absorption" / "stage0_report.json")

    def test_sessions_inputs_and_gate_are_as_registered(self):
        self.assertEqual(len(af.STAGE0_DAYS), 8)
        self.assertTrue(all("2026-11-27" <= d <= "2026-12-08" for d in af.STAGE0_DAYS))
        self.assertEqual(af.UNTOUCHED_DAY, "2026-12-08")
        self.assertEqual(af.INPUTS, ["absorb300", "absorb900", "absorb_breadth300"])
        self.assertFalse(set(af.REPORT_ONLY) & set(af.INPUTS))
        self.assertEqual((af.HOLD_S, af.WINDOWS, af.MIN_EVENTS), (10, (300, 900), 10))
        self.assertEqual((af.MIN_STOCK_EVENTS, af.BREADTH_THR, af.MIN_STOCKS), (5, 0.10, 5))
        self.assertEqual((af.GATE_ACC, af.GATE_LOW, af.PIPE_MARGIN, af.PIPE_SPACING_S), (0.56, 0.50, 0.25, 300))
        self.assertEqual((af.N_BOOT, af.SEED), (2000, 7))


if __name__ == "__main__":
    unittest.main()
