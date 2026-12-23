"""Part AL (Trade Gate) — synthetic tests only. No recorded session is read."""
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import outcome_ledger as ol
from ml_pipeline import trade_gate as tg

DAY = "2026-11-25"


def raw_session(day=DAY, with_eq=True, with_fut=False):
    """Index 25000 + 0.001 t; ATM 25000 CE bid 100 + 0.001 t, PE bid 100 - 0.001 t; ask = bid + 0.5."""
    grid = ol.second_grid(day)
    t = np.arange(len(grid))
    parts = [pd.DataFrame({"ts": grid, "token": "1", "kind": "IDX", "strike": np.nan, "expiry": None,
                           "ltp": 25000 + 0.001 * t})]
    for tok, side, sign in (("2", "CE", 1), ("3", "PE", -1)):
        bid = 100 + sign * 0.001 * t
        parts.append(pd.DataFrame({"ts": grid, "token": tok, "kind": side, "strike": 25000.0, "expiry": "2026-11-27",
                                   "ltp": bid, "best_bid": bid, "best_ask": bid + 0.5, "bid_qty1": 650.0,
                                   "ask_qty1": 650.0, "bid_qty5": 650.0, "ask_qty5": 650.0, "volume": 65.0 * t}))
    if with_eq:
        b = 1000 + 0.01 * t
        parts.append(pd.DataFrame({"ts": grid, "token": "9", "kind": "EQ", "strike": np.nan, "expiry": None,
                                   "ltp": b, "best_bid": b, "best_ask": b + 0.05, "bid_qty1": 100.0, "ask_qty1": 100.0,
                                   "bid_qty5": 100.0, "ask_qty5": 100.0, "volume": 10.0 * t}))
    if with_fut:
        parts.append(pd.DataFrame({"ts": grid, "token": "8", "kind": "FUT", "strike": np.nan, "expiry": "2026-11-27",
                                   "ltp": 25100.0, "best_bid": 25099.0, "best_ask": 25101.0}))
        parts.append(pd.DataFrame({"ts": grid, "token": "7", "kind": "VIX", "ltp": 12.0}))
    return pd.concat(parts, ignore_index=True)


def synth_tables(n_days, rows=2000, edge=2.0, seed=0):
    """Rows where idx_ret30 predicts every horizon's move; the right side nets +edge, the wrong side -edge."""
    rng = np.random.default_rng(seed)
    days = [f"2026-11-{d:02d}" for d in range(1, n_days + 1)]
    out = {}
    for d in days:
        T = pd.DataFrame({f: rng.normal(size=rows) for f in tg.FEATURES})
        T.insert(0, "i", np.arange(rows) * tg.STEP)
        T.insert(0, "day", d)
        T["expiry_day"] = False
        for h in tg.HORIZONS:
            y = T["idx_ret30"] + 0.3 * rng.normal(size=rows)
            T[f"y{h}"] = y
            T[f"ce{h}"] = np.where(y > 0, edge, -abs(edge))
            T[f"pe{h}"] = np.where(y > 0, -abs(edge), edge)
        out[d] = T
    return days, out


class TestPieces(unittest.TestCase):
    def test_ofi_signs(self):
        b = np.array([100.0, 100.5, 100.5, 100.0])
        a = np.array([101.0, 101.0, 100.8, 100.8])
        q = np.array([10.0, 10.0, 10.0, 10.0])
        e = tg.ofi(b, a, q, q)
        self.assertEqual(e[0], 0)
        self.assertGreater(e[1], 0)        # bid stepped up
        self.assertLess(e[2], 0)           # ask stepped down
        self.assertLess(e[3], 0)           # bid stepped down

    def test_nearest_strike_and_wsum(self):
        self.assertEqual(tg.nearest_strike(24987.0), 25000.0)
        self.assertEqual(tg.nearest_strike(25024.9), 25000.0)
        self.assertEqual(tg.nearest_strike(25025.0), 25050.0)
        self.assertEqual(tg.wsum(np.arange(10.0), 5, 3), 3 + 4 + 5)
        self.assertEqual(tg.wsum(np.arange(10.0), 1, 5), 0 + 1)

    def test_fixed_numbers(self):
        self.assertEqual((tg.FIRST_I, tg.LAST_I, tg.STEP, tg.LAG), (900, 20700, 5, 5))
        self.assertEqual(tg.HORIZONS, (30, 60, 120, 300))
        self.assertEqual(len(tg.FEATURES), 18)
        self.assertEqual((tg.MIN_ROWS, tg.MIN_DAYS, tg.LB_Q, tg.FIRST_TEST, tg.MIN_TRADES), (200, 3, 0.05, 3, 30))
        self.assertEqual((tg.N_BOOT, tg.SEED, tg.ALPHA), (2000, 7, 1.0))
        self.assertNotIn("FUT", tg.KINDS)
        self.assertNotIn("VIX", tg.KINDS)

    def test_read_flow_drops_fut_and_vix(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / f"{DAY}.csv.gz"
            raw_session(with_fut=True).to_csv(p, index=False)
            df = tg.read_flow(p, DAY)
        self.assertEqual(set(df["kind"]), {"IDX", "CE", "PE", "EQ"})


class TestRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = tg.build_rows(raw_session(), DAY)

    def test_row_times(self):
        self.assertEqual(self.R["i"].iloc[0], 900)
        self.assertEqual(self.R["i"].iloc[-1], 20700)
        self.assertTrue((np.diff(self.R["i"]) == 5).all())

    def test_executable_net_is_ask_in_bid_out_minus_charges(self):
        r = self.R[self.R["i"] == 3000].iloc[0]
        for h in tg.HORIZONS:
            a, b = 3000 + 5, 3000 + 5 + h
            buy, sell = 100 + 0.001 * a + 0.5, 100 + 0.001 * b
            self.assertAlmostEqual(r[f"ce{h}"], sell - buy - float(ol.charges_per_unit(buy, sell)), places=6)
            buy, sell = 100 - 0.001 * a + 0.5, 100 - 0.001 * b
            self.assertAlmostEqual(r[f"pe{h}"], sell - buy - float(ol.charges_per_unit(buy, sell)), places=6)
            self.assertAlmostEqual(r[f"y{h}"], 0.001 * h, places=6)

    def test_features_are_causal_values(self):
        r = self.R[self.R["i"] == 3000].iloc[0]
        self.assertAlmostEqual(r["idx_ret30"], 0.03, places=6)
        self.assertAlmostEqual(r["lead"], (25000 + 100.25 + 3.0 - (100.25 - 3.0)) - (25000 + 3.0), places=6)
        self.assertGreater(r["stk_ret30"], 0)

    def test_without_stocks(self):
        R = tg.build_rows(raw_session(with_eq=False), DAY)
        self.assertEqual(len(R), len(self.R))
        self.assertTrue(R["stk_ret30"].isna().all())

    def test_session_rows_cache(self):
        with tempfile.TemporaryDirectory() as t:
            flow, out = Path(t) / "flow", Path(t) / "trade_gate"
            flow.mkdir()
            (flow / f"{DAY}.csv.gz").write_bytes(b"x")
            fake = pd.DataFrame({"i": [900]})
            with mock.patch.object(tg, "read_flow", return_value=None), \
                    mock.patch.object(tg, "build_rows", return_value=fake) as br:
                tg.session_rows(DAY, flow, out)
                got = tg.session_rows(DAY, flow, out)
            self.assertEqual(br.call_count, 1)
            self.assertEqual(list(got["i"]), [900])


class TestGate(unittest.TestCase):
    def test_boot_quantiles(self):
        days = np.array(["a"] * 10 + ["b"] * 10)
        self.assertEqual(tg.boot_quantiles(days, np.full(20, 1.5), (0.05, 0.95), 100), [1.5, 1.5])
        self.assertEqual(tg.boot_quantiles(days, np.full(20, np.nan), (0.05,), 100), [None])

    def test_open_cells_rule(self):
        def ev(n_days, rows_per_day, net):
            return pd.DataFrame({"day": np.repeat([f"d{k}" for k in range(n_days)], rows_per_day), "h": 60, "mc": 4,
                                 "pc": 4, "net": net})
        self.assertIn((60, 4, 4), tg.open_cells(ev(3, 70, 0.5), 100))
        self.assertEqual(tg.open_cells(ev(2, 150, 0.5), 100), {})       # only 2 days
        self.assertEqual(tg.open_cells(ev(3, 60, 0.5), 100), {})        # 180 rows
        self.assertEqual(tg.open_cells(ev(3, 70, -0.5), 100), {})       # loses
        self.assertEqual(tg.open_cells(pd.DataFrame(), 100), {})

    def test_gate_spacing_and_side(self):
        days, T = synth_tables(4, rows=300)
        rows = T[days[3]]
        m = tg.fit(pd.concat([T[d] for d in days[:3]]), 60)
        everything = {(60, mc, pc): 1.0 for mc in range(5) for pc in range(5)}
        D, ev = tg.gate_day(rows, {60: m}, everything)
        tr = D[D["decision"] == "TRADE"]
        self.assertGreater(len(tr), 10)
        self.assertTrue((np.diff(tr["i"]) >= 5 + 60).all())
        p = tg.predict(m, rows.set_index("i").loc[tr["i"]].reset_index())
        self.assertEqual(list(tr["side"]), ["CE" if v > 0 else "PE" for v in p])
        self.assertEqual(len(ev), len(rows))
        D0, _ = tg.gate_day(rows, {60: m}, {})
        self.assertEqual(set(D0["decision"]), {"NO_TRADE"})

    def test_walk_forward_finds_a_real_edge_only_after_evidence(self):
        days, T = synth_tables(8)
        D, per_day = tg.walk(days, T, n_boot=200)
        self.assertEqual(sorted(per_day), days[3:])                    # first three sessions only train
        for d in days[3:6]:                                            # < 3 days of evidence: nothing opens
            self.assertEqual(per_day[d]["open_cells"], 0)
            self.assertEqual(per_day[d]["trades"], 0)
        self.assertGreater(per_day[days[6]]["open_cells"], 0)
        s = tg.summarise(D, n_boot=200)
        self.assertGreaterEqual(s["trades"], tg.MIN_TRADES)
        self.assertEqual(tg.verdict(s), "EDGE_FOUND")

    def test_walk_forward_no_edge_stays_out(self):
        days, T = synth_tables(8, edge=-2.0)                           # both sides always lose
        D, per_day = tg.walk(days, T, n_boot=200)
        s = tg.summarise(D, n_boot=200)
        self.assertEqual(s["trades"], 0)
        self.assertEqual(tg.verdict(s), "NO_TRADE_CONFIRMED")

    def test_verdict_rules(self):
        cf_neg = {h: {"boot_95pct": -0.1} for h in tg.HORIZONS}
        cf_mixed = {60: {"boot_95pct": -0.1}, 300: {"boot_95pct": 0.2}}
        self.assertEqual(tg.verdict({"trades": 30, "trade_mean_net": 0.2, "trade_boot_5pct": 0.01,
                                     "no_trade_counterfactual": cf_neg}), "EDGE_FOUND")
        self.assertEqual(tg.verdict({"trades": 29, "trade_mean_net": 0.2, "trade_boot_5pct": 0.01,
                                     "no_trade_counterfactual": cf_neg}), "NO_TRADE_CONFIRMED")
        self.assertEqual(tg.verdict({"trades": 40, "trade_mean_net": 0.2, "trade_boot_5pct": -0.01,
                                     "no_trade_counterfactual": cf_mixed}), "INCONCLUSIVE")
        self.assertEqual(tg.verdict({"trades": 0, "no_trade_counterfactual": {}}), "INCONCLUSIVE")


class TestCliAndIsolation(unittest.TestCase):
    def test_runs_once(self):
        with tempfile.TemporaryDirectory() as t:
            rep = Path(t) / "walkforward_report.json"
            rep.write_text("{}")
            with self.assertRaises(FileExistsError):
                tg.run(rep, [], files=[])

    def test_refuses_in_market_hours(self):
        with mock.patch.object(tg, "_market_hours", return_value=True):
            self.assertEqual(tg.main(["x", "walkforward"]), 2)
            self.assertEqual(tg.main(["x", "forward"]), 2)

    def test_walkforward_days_stop_at_part_al(self):
        with tempfile.TemporaryDirectory() as t:
            for d in ("2026-11-25", "2026-12-09", "2026-12-10"):
                (Path(t) / f"{d}.csv.gz").write_bytes(b"x")
            self.assertEqual(tg.recorder_days(Path(t), tg.WALKFORWARD_LAST_DAY), ["2026-11-25", "2026-12-09"])
            self.assertEqual(len(tg.recorder_days(Path(t))), 3)

    def test_nothing_imports_it(self):
        root = Path(tg.__file__).resolve().parent
        pat = re.compile(r"\btrade_gate\b")
        users = [p.name for p in root.glob("*.py") if p.name != "trade_gate.py" and pat.search(p.read_text("utf-8"))]
        self.assertEqual(users, [])

    def test_imports_only_part_z_and_config(self):
        src = Path(tg.__file__).read_text(encoding="utf-8")
        rel = set(re.findall(r"^from \.(\w*) import", src, re.M)) | set(re.findall(r"^from \. import (\w+)", src, re.M))
        self.assertEqual(rel - {""}, {"outcome_ledger", "config"})

    def test_fingerprints_cover_other_parts_not_its_own(self):
        with tempfile.TemporaryDirectory() as t:
            m = Path(t)
            (m / "frozen_part").mkdir()
            (m / "frozen_part" / "frozen_model.pkl").write_bytes(b"a")
            (m / "trade_gate").mkdir()
            (m / "trade_gate" / "walkforward_report.json").write_text("{}")
            (m / "top.json").write_text("{}")
            names = {p.name for p in tg.fingerprint_files(m)}
        self.assertIn("frozen_model.pkl", names)
        self.assertIn("top.json", names)
        self.assertNotIn("walkforward_report.json", names)

    def test_writes_only_its_own_folders(self):
        self.assertEqual(tg.OUT_DIR.name, "trade_gate")
        self.assertEqual(tg.REPORT_DIR.name, "trade_gate")


if __name__ == "__main__":
    unittest.main()
