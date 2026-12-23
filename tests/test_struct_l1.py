"""Synthetic tests of STRUCT-L1 (ml_pipeline/research/struct_l1/step.py). No market data is read."""
import gzip
import json
import shutil
import tempfile
import unittest
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research.struct_l1 import step as sl

AFTER_CLOSE = datetime(2026, 12, 16, 19, 30)


def bars(day, closes, every=1, vol=10):
    """Breeze-style 1-s bars: close[i] for bar labelled 09:15:00 + i (every `every` seconds)."""
    t0 = pd.Timestamp(f"{day} 09:15:00")
    idx = np.arange(0, len(closes), every)
    return pd.DataFrame({"datetime": [(t0 + pd.Timedelta(seconds=int(i))).strftime("%Y-%m-%d %H:%M:%S") for i in idx],
                         "close": np.asarray(closes, float)[idx], "volume": vol})


def forward_path(n=sl.N_SEC, base=25000.0):
    i = np.arange(n, dtype=float)
    return base + 40.0 * np.sin(i / 3000.0) + 0.002 * i


def contracts_from_F(day, F, strikes, every=1):
    """CE = 100 + 0.5 (F - K), PE = 100 - 0.5 (F - K): parity gives K + C - P = F."""
    out = {}
    for k in strikes:
        for side, sgn in (("CE", 1), ("PE", -1)):
            out[(side, float(k))] = sl.bars_to_grid(bars(day, 100 + sgn * 0.5 * (F - k), every), day)
    return out


class TestFrozenDesign(unittest.TestCase):
    def test_grid_is_exactly_the_frozen_grid(self):
        self.assertEqual(sl.MONEYNESS, ("ITM2", "ITM1", "ATM", "OTM1", "OTM2"))
        self.assertEqual(sl.HOLD_NAMES, ("2m", "5m", "10m", "20m", "30m", "60m", "120m", "to1520"))
        self.assertEqual([h for _, h in sl.HOLDS], [120, 300, 600, 1200, 1800, 3600, 7200, None])
        self.assertEqual(len(sl.MONEYNESS) * len(sl.HOLDS), 40)
        g = sl.contract_grid(25000.0)
        self.assertEqual(len(g), 10)
        self.assertEqual([k for m, s, k in g if s == "CE"], [24900, 24950, 25000, 25050, 25100])
        self.assertEqual([k for m, s, k in g if s == "PE"], [25100, 25050, 25000, 24950, 24900])
        for c, (m, s, k) in enumerate(g):
            self.assertEqual(sl.contract_index(m, s), c)
        self.assertEqual(sl.EOD_I, 6 * 3600 + 5 * 60)                       # 15:20:00
        self.assertEqual((sl.WIN_FROM_I, sl.WIN_TO_I), (300, 14400))          # 09:20:00 .. 13:15:00
        self.assertEqual((sl.ENTRY_SEED, sl.N_ENTRIES, sl.N_BOOT, sl.BOOT_SEED), (20261216, 400, 4000, 7))
        self.assertEqual(sl.COST_DAY, "2026-12-16")
        self.assertEqual(sl.LOT, 65)
        self.assertEqual(sl.LOTS, (1, 2, 5))
        self.assertEqual(sl.DTE_GROUPS, ("1-2", "3-4", "5-7"))
        self.assertEqual([sl.dte_group(d) for d in (1, 2, 3, 4, 5, 6, 7)], ["1-2"] * 2 + ["3-4"] * 2 + ["5-7"] * 3)

    def test_entry_seconds(self):
        a = sl.entry_seconds("2026-11-26")
        self.assertEqual(len(a), 400)
        self.assertEqual(len(np.unique(a)), 400)
        self.assertTrue(a.min() >= 300 and a.max() <= 14400)
        self.assertTrue(np.all(np.diff(a) > 0))
        np.testing.assert_array_equal(a, sl.entry_seconds("2026-11-26"))
        self.assertFalse(np.array_equal(a, sl.entry_seconds("2026-11-27")))

    def test_exit_index(self):
        self.assertEqual(sl.exit_index(1001, 120), 1121)
        self.assertEqual(sl.exit_index(1001, None), 21900)


class TestTimingAndFills(unittest.TestCase):
    def test_bar_known_one_second_later(self):
        closes = np.arange(sl.N_SEC, dtype=float)                           # bar labelled s closes at s
        g = sl.bars_to_grid(bars("2026-11-26", closes), "2026-11-26")
        self.assertTrue(np.isnan(g["px"][0]))
        self.assertEqual(g["px"][10], 9.0)                                    # known at 10 = close of bar 9
        self.assertEqual(g["age"][10], 0)

    def test_decision_uses_t_minus_1_and_entry_at_t_plus_1(self):
        day = "2026-11-26"
        t = 5000
        F = np.full(sl.N_SEC, 25010.0)
        F[t + 1:] = 25060.0                                                   # moves only after the decision
        closes = np.full(sl.N_SEC, 50.0)
        closes[t] = 77.0                                                      # bar labelled t -> known at t+1
        closes[t + 1:] = 60.0
        cs = {}
        for k in range(24800, 25300, 50):
            for s in ("CE", "PE"):
                cs[(s, float(k))] = sl.bars_to_grid(bars(day, closes), day)
        with mock.patch.object(sl, "entry_seconds", return_value=np.array([t])):
            r = sl.d1_day(day, cs, F)
        self.assertEqual(r["atm"][0], 25000.0)                                # from F[t] = 25010, not 25060
        self.assertEqual(r["e"][0], t + 1)
        np.testing.assert_allclose(r["px_e"][0], 77.0)                         # close of bar t

    def test_last_print_exit_and_never_dropped(self):
        day = "2026-11-26"
        t = 2000
        F = np.full(sl.N_SEC, 25000.0)
        closes = np.full(sl.N_SEC, np.nan)
        closes[:t + 1] = 40.0
        closes[t] = 41.0
        closes[t + 200] = 45.0                                                # one print after entry, then none
        cs = {(s, float(k)): sl.bars_to_grid(bars(day, closes), day) for k in range(24800, 25300, 50)
              for s in ("CE", "PE")}
        with mock.patch.object(sl, "entry_seconds", return_value=np.array([t])):
            r = sl.d1_day(day, cs, F)
        self.assertEqual(len(r["t"]), 1)
        self.assertTrue(r["avail"].all())
        px_x = r["px_x"][0, sl.contract_index("ATM", "CE")]
        self.assertEqual(px_x[0], 41.0)                                       # 2 min: no print since entry -> entry bar
        self.assertTrue(np.all(px_x[1:] == 45.0))                             # 5 min on: last print (bar t+200)
        self.assertTrue(np.isfinite(r["px_x"]).all())                         # nothing dropped after entry

    def test_missing_contract_is_not_available(self):
        day = "2026-11-26"
        F = np.full(sl.N_SEC, 25000.0)
        cs = contracts_from_F(day, F, range(24900, 25150, 50))               # 25100 PE ok, 24900 PE ok; no 25150
        F2 = np.full(sl.N_SEC, 25040.0)                                       # ATM 25050 -> needs 24950 .. 25150
        with mock.patch.object(sl, "entry_seconds", return_value=np.array([3000])):
            r = sl.d1_day(day, cs, F2)
        self.assertFalse(r["avail"][0].all())
        self.assertFalse(r["avail"][0, sl.contract_index("OTM2", "CE")])       # CE 25150 missing
        self.assertTrue(r["avail"][0, sl.contract_index("ATM", "CE")])

    def test_walk_book(self):
        p, short = sl.walk_book([10.0, 10.5, 11.0, np.nan, np.nan], [65, 65, 65, np.nan, np.nan], 130)
        self.assertAlmostEqual(p, 10.25)
        self.assertFalse(short)
        p, short = sl.walk_book([10.0, 10.5, 11.0, np.nan, np.nan], [65, 65, 65, np.nan, np.nan], 325)
        self.assertAlmostEqual(p, (650 + 682.5 + 715 + 130 * 11.0) / 325)
        self.assertTrue(short)

    def test_charges_today(self):
        self.assertEqual(costs.stt_rate(sl.COST_DAY), 0.0015)


class TestFormulas(unittest.TestCase):
    def test_p_star(self):
        self.assertAlmostEqual(sl.p_star(2.0, -1.0), 1 / 3)
        self.assertAlmostEqual(sl.p_star(1.0, -1.0), 0.5)
        self.assertIsNone(sl.p_star(-1.0, -1.0))
        self.assertIsNone(sl.p_star(-2.0, 1.0))
        p = sl.p_star(3.0, -2.0)
        self.assertAlmostEqual(p * 3.0 + (1 - p) * -2.0, 0.0)

    def test_hurdle(self):
        self.assertAlmostEqual(sl.hurdle(-1.0, 0.5, 0.0, 0.0), 2.0)
        self.assertEqual(sl.hurdle(2.0, 0.5, 0.0, 1.0), 0.0)
        self.assertAlmostEqual(sl.hurdle(-0.2, 0.5, 0.001, 1.3), (-0.5 + np.sqrt(0.25 + 4 * 0.001 * 1.5)) / 0.002)
        self.assertIsNone(sl.hurdle(-1.0, 0.1, -0.01, 1.0))                  # concave, never reaches
        self.assertIsNone(sl.hurdle(-1.0, -0.1, 0.0, 0.0))
        h = sl.hurdle(-1.0, 0.5, -0.001, 0.5)
        self.assertAlmostEqual(-1.0 + 0.5 * h - 0.001 * h * h, 0.5, places=9)

    def test_binding_rule_order(self):
        A = 0.52
        self.assertEqual(sl.binding_label(A, 0.51, 0.50, 0.50, [], []), "none (p* 1 lot already below accuracy)")
        self.assertEqual(sl.binding_label(A, 0.60, 0.50, 0.55, [0.51], [0.51]), "costs")
        self.assertEqual(sl.binding_label(A, 0.60, 0.53, 0.515, [0.51], []), "lots")
        self.assertEqual(sl.binding_label(A, 0.60, 0.53, None, [0.59, 0.519], [0.51]), "strike")
        self.assertEqual(sl.binding_label(A, 0.60, 0.53, 0.56, [0.58], [None, 0.515]), "hold")
        self.assertEqual(sl.binding_label(A, 0.60, 0.53, 0.56, [0.58], [0.6]), "direction skill")
        self.assertEqual(sl.binding_label(A, None, None, None, [], []), "direction skill")

    def test_coverage_guard_labels(self):
        h = {hn: {"CE": 0.0, "PE": 0.0, "random": 0.0} for hn in sl.HOLD_NAMES}
        g = sl.coverage_guard(h, h, 0.10)
        self.assertFalse(g["biased"])
        self.assertEqual(g["biased_rows"], [])
        h2 = {hn: dict(v) for hn, v in h.items()}
        h2["60m"]["random"] = -0.11
        g = sl.coverage_guard(h2, h, 0.10)
        self.assertTrue(g["biased"])
        self.assertEqual(g["biased_rows"], ["ITM2", "OTM2"])
        h3 = {hn: dict(v) for hn, v in h.items()}
        h3["2m"]["CE"] = 0.10                                                 # exactly 0.10: not > 0.10
        self.assertFalse(sl.coverage_guard(h3, h, 0.25)["biased"])           # exactly 25 %: not > 25 %
        self.assertTrue(sl.coverage_guard(h, h, 0.2501)["biased"])

    def test_hist_stats(self):
        h = Counter({100: 5, 150: 4, 300: 1})                                # half-spreads 0.10 / 0.15 / 0.30
        st = sl.hist_stats(h)
        self.assertAlmostEqual(st["mean"], (0.5 + 0.6 + 0.3) / 10)
        self.assertAlmostEqual(st["p90"], 0.15)
        tab = {("ATM", "CE", "1-2"): {"n": 10, "mean": 0.2, "p90": 0.25}}
        hs, hw, fb = sl.table_value(tab, "ATM", "CE", "1-2")
        self.assertEqual((hs, fb), (0.2, False))
        self.assertAlmostEqual(hw, 0.35)                                      # max(p90, mean + 0.15)
        tab[("ATM", "CE", "1-2")]["p90"] = 0.5
        self.assertAlmostEqual(sl.table_value(tab, "ATM", "CE", "1-2")[1], 0.5)

    def test_cluster_fit_recovers_quadratic(self):
        rng = np.random.default_rng(1)
        u = rng.normal(0, 20, 2000)
        y = -0.3 + 0.5 * u + 0.002 * u * u + rng.normal(0, 0.5, 2000)
        f = sl.fit_quadratic(y, u, np.repeat(np.arange(40), 50))
        self.assertAlmostEqual(f["a"], -0.3, delta=0.1)
        self.assertAlmostEqual(f["c"], 0.002, delta=0.0005)
        self.assertTrue(f["a_ci"][0] < f["a"] < f["a_ci"][1])

    def test_black76_theta_negative(self):
        th = sl.bs_theta_h(np.array([150.0]), np.array([25000.0]), np.array([25000.0]), np.array([4 / 252]),
                           np.array([1200 / sl.TRADING_SECONDS_PER_YEAR]), True)
        self.assertTrue(th[0] < 0)


class TestGuards(unittest.TestCase):
    def test_paths(self):
        root = Path("C:/x/data")
        ok = [(root / "breeze_1s" / "2026-05-14" / "CE_25000_2026-05-15.csv.gz", "breeze"),
              (root / "breeze_1s" / "2026-12-04" / "PE_25000_2026-12-08.csv.gz", "breeze"),
              (root / "history_bench" / "2026-11-23.pkl", "bench"),
              (root / "flow_1s" / "2026-11-25.csv.gz", "flow"), (root / "flow_1s" / "2026-12-15.csv.gz", "flow")]
        for p, k in ok:
            self.assertEqual(sl.guard_path(p, k), p)
        bad = [(root / "breeze_1s" / "2026-05-13" / "CE_25000_2026-05-15.csv.gz", "breeze"),
               (root / "breeze_1s" / "2025-01-10" / "CE_25000_2025-01-16.csv.gz", "breeze"),
               (root / "breeze_1s" / "2026-12-07" / "CE_25000_2026-12-08.csv.gz", "breeze"),
               (root / "breeze_1s" / "2026-11-20" / "FUT_2026-11-23.csv.gz", "breeze"),
               (root / "breeze_bm" / "2026-11-20" / "CE_25000_2026-11-23.csv.gz", "breeze"),
               (root / "history_bench_ext" / "2026-11-20.pkl", "bench"),
               (root / "history_bench" / "2026-11-24.pkl", "bench"),
               (root / "history_bench" / "2026-05-13.pkl", "bench"),
               (root / "flow_1s" / "2026-12-16.csv.gz", "flow"),
               (root / "flow_1s" / "2026-11-24.csv.gz", "flow"),
               (root / "flow_raw" / "2026-12-15.csv.gz", "flow")]
        for p, k in bad:
            with self.assertRaises(sl.StructError, msg=str(p)):
                sl.guard_path(p, k)

    def test_listing_skips_protected_days(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            for d in ("2025-06-02", "2026-05-13", "2026-05-14", "2026-11-08", "2026-12-04", "2026-12-07"):
                (tmp / "breeze_1s" / d).mkdir(parents=True)
                (tmp / "breeze_1s" / d / "_complete").touch()
            (tmp / "flow_1s").mkdir()
            for d in ("2026-11-24", "2026-11-25", "2026-12-15", "2026-12-16"):
                (tmp / "flow_1s" / f"{d}.csv.gz").touch()
            self.assertEqual(sl.list_d1_days(tmp / "breeze_1s"), ["2026-05-14", "2026-11-08", "2026-12-04"])
            self.assertEqual(sl.list_d2_days(tmp / "flow_1s"), ["2026-11-25", "2026-12-15"])
        finally:
            shutil.rmtree(tmp)

    def test_market_hours_refused(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            with self.assertRaises(sl.StructError):
                sl.run(out_dir=tmp / "out", now=datetime(2026, 12, 16, 10, 0), bench_dir=tmp, breeze_dir=tmp,
                       flow_dir=tmp, expiry_table={}, expected=(None, None, None))
            self.assertFalse((tmp / "out" / sl.MARKER_NAME).exists())
        finally:
            shutil.rmtree(tmp)


# ─── end-to-end on synthetic files ──────────────────────────────────────────────────────────────────────────────
D1_DAYS = ("2026-11-20", "2026-11-26")
D2_DAY = "2026-11-26"
EXP = {"2026-11-20": "2026-11-23", "2026-11-26": "2026-12-01"}


def write_fixture(root: Path):
    F = forward_path()
    for day in D1_DAYS:
        d = root / "breeze_1s" / day
        d.mkdir(parents=True)
        (d / "_complete").touch()
        (d / f"FUT_{EXP[day]}.csv.gz").write_bytes(b"not a csv: must never be opened")
        for k in range(24750, 25300, 50):
            for side, sgn in (("CE", 1), ("PE", -1)):
                df = bars(day, 100 + sgn * 0.5 * (F - k), every=2, vol=np.where(k == 24750, 0, 10))
                df.to_csv(d / f"{side}_{k}_{EXP[day]}.csv.gz", index=False, compression="gzip")
    (root / "history_bench").mkdir()
    cs, _ = sl.load_breeze_day("2026-11-20", root / "breeze_1s")
    pd.to_pickle({"version": 1, "F": sl.forward_from_contracts(cs), "meta": {"day": "2026-11-20",
                                                                              "expiry": "2026-11-23"}},
                 root / "history_bench" / "2026-11-20.pkl")
    # recorder day: rows every 10 s, a gap 14:13-14:39 (no rows at all), strikes of the engine contract + 2 others
    (root / "flow_1s").mkdir()
    secs = np.arange(0, sl.N_SEC, 10)
    gap = (secs >= 17880) & (secs < 19440)
    secs = secs[~gap]
    t0 = pd.Timestamp(f"{D2_DAY} 09:15:00")
    ts = [(t0 + pd.Timedelta(seconds=int(s))).strftime("%Y-%m-%dT%H:%M:%S") for s in secs]
    S = F[secs] - 10.0
    parts = [pd.DataFrame({"ts": ts, "token": "99926000", "kind": "IDX", "strike": np.nan, "expiry": np.nan,
                           "ltp": S})]
    parts.append(pd.DataFrame({"ts": ts, "token": "1", "kind": "FUT", "strike": np.nan, "expiry": "2026-12-29",
                               "ltp": S + 50}))
    for exp, ks in (("2026-12-01", range(24800, 25300, 50)), ("2026-12-08", (25000, 25050))):
        for k in ks:
            for side, sgn in (("CE", 1), ("PE", -1)):
                mid = 100 + sgn * 0.5 * (F[secs] - k) + (5 if exp == "2026-12-08" else 0)
                hs = 0.10 if side == "CE" else 0.05
                row = {"ts": ts, "token": f"{exp}{side}{k}", "kind": side, "strike": float(k), "expiry": exp,
                       "ltp": mid, "best_bid": mid - hs, "best_ask": mid + hs, "bid_qty1": 65, "ask_qty1": 65,
                       "volume": np.arange(len(secs)) * 65}
                for i in range(2, 6):
                    row[f"bid_px{i}"] = mid - hs - 0.05 * (i - 1)
                    row[f"bid_q{i}"] = 65
                    row[f"ask_px{i}"] = mid + hs + 0.05 * (i - 1)
                    row[f"ask_q{i}"] = 65
                parts.append(pd.DataFrame(row))
    df = pd.concat(parts, ignore_index=True).sort_values("ts", kind="stable")
    df.to_csv(root / "flow_1s" / f"{D2_DAY}.csv.gz", index=False, compression="gzip")


def table_fixture():
    t = {date(2026, 11, 20): [date(2026, 11, 23), date(2026, 12, 1)],
         date(2026, 11, 26): [date(2026, 12, 1), date(2026, 12, 8)],
         "_registered": [date(2026, 12, 1)]}
    return t


class TestRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        write_fixture(cls.tmp)
        cls.out = cls.tmp / "out"
        cls.rep = sl.run(out_dir=cls.out, now=AFTER_CLOSE, bench_dir=cls.tmp / "history_bench",
                         breeze_dir=cls.tmp / "breeze_1s", flow_dir=cls.tmp / "flow_1s", expiry_table=table_fixture(),
                         expected=(2, 1, 1), n_boot=200)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_outputs_and_fixed_grid(self):
        self.assertTrue((self.out / sl.REPORT_NAME).exists() and (self.out / sl.SUMMARY_NAME).exists())
        self.assertTrue((self.out / sl.MARKER_NAME).exists())
        rep = json.loads((self.out / sl.REPORT_NAME).read_text(encoding="utf-8"))
        keys = [f"{m}|{h}" for m in sl.MONEYNESS for h in sl.HOLD_NAMES]
        self.assertEqual(list(rep["cells"]["D1"]), keys)                     # exactly the 40 cells, fixed order
        self.assertEqual(list(rep["cells"]["D2"]), keys)
        self.assertEqual(list(rep["binding"]), keys)
        self.assertEqual(rep["data"]["D1_days_used"], 2)
        self.assertEqual(rep["data"]["D1_days_with_entries"], 2)
        self.assertEqual(rep["data"]["D2_days_used"], 1)
        self.assertFalse(rep["data"]["futures_files_read"])
        summ = (self.out / sl.SUMMARY_NAME).read_text(encoding="utf-8")
        self.assertNotIn("**", summ.split("\n", 1)[1])                       # no bold highlighting in the table

    def test_bench_forward_matches_rebuild(self):
        info = self.rep["data"]["D1_per_day"]["2026-11-20"]
        self.assertEqual(info["F_source"], "bench")
        self.assertLess(info["F_rebuilt_max_abs_diff"], 1e-6)
        self.assertEqual(self.rep["data"]["D1_per_day"]["2026-11-26"]["F_source"][:7], "rebuilt")

    def test_engine_contract_and_dte(self):
        self.assertEqual(self.rep["data"]["D2_per_day"][D2_DAY]["engine_expiry"], "2026-12-01")
        self.assertEqual(self.rep["data"]["D2_per_day"][D2_DAY]["dte"], 5)
        self.assertEqual(self.rep["data"]["D1_per_day"]["2026-11-20"]["dte"], 3)

    def test_spread_table_from_recorder(self):
        tab = self.rep["half_spread_table"]
        self.assertAlmostEqual(tab["ATM|CE|5-7"]["mean"], 0.10, places=6)
        self.assertAlmostEqual(tab["ATM|PE|5-7"]["mean"], 0.05, places=6)
        self.assertEqual(tab["ATM|CE|3-4"]["n"], 0)

    def test_d1_costs_use_table_and_charges(self):
        c = self.rep["cells"]["D1"]["ATM|2m"]["CE"]
        self.assertAlmostEqual(c["spread"], 0.20, places=6)                  # 2 x 0.10 (pooled fallback for 3-4)
        self.assertGreater(self.rep["data"]["D1_dte_fallback_rows"], 0)
        self.assertAlmostEqual(c["net1"]["mean"], c["gross"]["mean"] - c["spread"] - c["charges"], places=6)

    def test_d2_outage_exits_dropped_and_counted(self):
        dr = self.rep["D2_exit_drops"]
        self.assertGreater(dr["120m"]["exit_in_outage_dropped"], 0)
        self.assertGreaterEqual(dr["120m"]["exit_in_outage_dropped"], dr["2m"]["exit_in_outage_dropped"])
        n2, n120 = (self.rep["cells"]["D2"]["ATM|" + h]["random"]["n"] for h in ("2m", "120m"))
        self.assertGreater(n2, n120)

    def test_d2_five_lots_walk_book(self):
        c = self.rep["cells"]["D2"]["ATM|2m"]["CE"]
        self.assertLess(c["net5"]["mean"], c["net1"]["mean"] + 1.0)
        self.assertIsNotNone(self.rep["binding"]["ATM|2m"]["p_star_5lots_D2"])

    def test_stale_flag(self):
        # 24750 has volume 0 on every bar: when it is in the grid its rows are stale (> 30 s without a trade)
        flags = [r for k, v in self.rep["cells"]["D1"].items() for r in (v["CE"], v["PE"])
                 if "STALE" in r["flags"]]
        for k, v in self.rep["cells"]["D1"].items():
            for side in ("CE", "PE"):
                r = v[side]
                self.assertEqual("STALE" in r["flags"], r["stale_share"] is not None and r["stale_share"] > 0.10)
        self.assertIsInstance(flags, list)

    def test_guard_and_binding_present(self):
        g = self.rep["coverage_guard"]
        self.assertIn("bias", g)
        self.assertEqual(set(g["bias"]), set(sl.HOLD_NAMES))
        for v in self.rep["binding"].values():
            self.assertIn(v["label"].split(" ")[0], ("none", "costs", "lots", "strike", "hold", "direction"))

    def test_single_run(self):
        with self.assertRaises((AssertionError, sl.StructError)):
            sl.run(out_dir=self.out, now=AFTER_CLOSE, bench_dir=self.tmp / "history_bench",
                   breeze_dir=self.tmp / "breeze_1s", flow_dir=self.tmp / "flow_1s", expiry_table=table_fixture(),
                   expected=(2, 1, 1), n_boot=50)


class TestMarker(unittest.TestCase):
    def test_marker_written_before_any_read_and_blocks_rerun(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            for d in ("breeze_1s/2026-11-26", "history_bench", "flow_1s"):
                (tmp / d).mkdir(parents=True)
            (tmp / "breeze_1s/2026-11-26/_complete").touch()
            (tmp / "flow_1s/2026-11-26.csv.gz").touch()
            out = tmp / "out"
            seen = {}

            def fake_read(path, day, expiry, *a, **k):
                seen["marker"] = (out / sl.MARKER_NAME).exists()
                raise RuntimeError("stop")
            with mock.patch.object(sl, "read_flow", side_effect=fake_read):
                with self.assertRaises(RuntimeError):
                    sl.run(out_dir=out, now=AFTER_CLOSE, bench_dir=tmp / "history_bench", breeze_dir=tmp / "breeze_1s",
                           flow_dir=tmp / "flow_1s", expiry_table=table_fixture(), expected=(1, 0, 1))
            self.assertTrue(seen["marker"])
            with self.assertRaises(sl.StructError):                          # crashed run: marker blocks a rerun
                sl.run(out_dir=out, now=AFTER_CLOSE, bench_dir=tmp / "history_bench", breeze_dir=tmp / "breeze_1s",
                       flow_dir=tmp / "flow_1s", expiry_table=table_fixture(), expected=(1, 0, 1))
        finally:
            shutil.rmtree(tmp)

    def test_report_exists_refused(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "out").mkdir()
            (tmp / "out" / sl.REPORT_NAME).write_text("{}")
            with self.assertRaises(AssertionError):
                sl.run(out_dir=tmp / "out", now=AFTER_CLOSE, bench_dir=tmp, breeze_dir=tmp, flow_dir=tmp,
                       expiry_table={}, expected=(None, None, None))
            self.assertFalse((tmp / "out" / sl.MARKER_NAME).exists())
        finally:
            shutil.rmtree(tmp)

    def test_module_report_path_guard(self):
        self.assertEqual(sl.REPORT, sl.OUT_DIR / "report.json")
        self.assertEqual(sl.OUT_DIR.name, "research_struct_l1")


class TestNoDepthRecorderDay(unittest.TestCase):
    def test_book_without_levels_2_5(self):
        raw = pd.DataFrame({"sec": [10, 20, 10], "token": ["a", "a", "i"], "kind": ["CE", "CE", "IDX"],
                            "strike": [25000.0, 25000.0, np.nan], "expiry": ["2026-12-01"] * 2 + [None],
                            "ltp": [100.0, 101.0, 25000.0], "best_bid": [99.9, 100.9, np.nan],
                            "best_ask": [100.1, 101.1, np.nan], "bid_qty1": [65, 65, np.nan],
                            "ask_qty1": [65, 65, np.nan], "volume": [65, 130, 0]})
        book, idx = sl.build_book(raw)
        b = book[("CE", 25000.0)]
        self.assertFalse(b["has_depth"])
        self.assertTrue(np.isnan(b["ap"][:, 1:]).all())
        self.assertEqual(list(idx["sec"]), [10])
        S = np.full(sl.N_SEC, 25000.0)
        idx2 = {"sec": np.arange(0, sl.N_SEC, 5), "ltp": np.full(len(np.arange(0, sl.N_SEC, 5)), 25000.0)}
        bk = {}
        for k in range(24800, 25250, 50):
            for side in ("CE", "PE"):
                secs = np.arange(0, sl.N_SEC, 5)
                n = len(secs)
                bk[(side, float(k))] = {"vsec": secs, "bid": np.full(n, 99.9), "ask": np.full(n, 100.1),
                                        "ap": np.column_stack([np.full(n, 100.1)] + [np.full(n, np.nan)] * 4),
                                        "aq": np.column_stack([np.full(n, 65.0)] + [np.full(n, np.nan)] * 4),
                                        "bp": np.column_stack([np.full(n, 99.9)] + [np.full(n, np.nan)] * 4),
                                        "bq": np.column_stack([np.full(n, 65.0)] + [np.full(n, np.nan)] * 4),
                                        "tsec": secs, "has_depth": False}
        with mock.patch.object(sl, "entry_seconds", return_value=np.array([3000])):
            r = sl.d2_day("2026-11-26", bk, idx2)
        self.assertTrue(np.isfinite(r["buy"][0, :, 0]).all())               # 1 lot: top of book
        self.assertTrue(np.isnan(r["buy"][0, :, 1:]).all())                 # 2 / 5 lots: not computed
        self.assertTrue(np.isnan(r["sell"][0, :, :, 1:]).all())
        del S


if __name__ == "__main__":
    unittest.main()
