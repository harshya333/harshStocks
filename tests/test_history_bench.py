"""Part AI (history bench) — synthetic Breeze folders only. No real Breeze day is read."""
import json
import re
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from ml_pipeline import history_bench as hb
from ml_pipeline import outcome_ledger as ol


def write_day(root: Path, day: str, S: np.ndarray, strikes=(24950, 25000, 25050), expiry="2026-06-11",
              complete=True, fut=True, carry=0.0):
    """Bars whose put-call parity gives exactly S + carry: C = max(F-K,0)+5, P = max(K-F,0)+5."""
    d = root / day
    d.mkdir(parents=True)
    grid = ol.second_grid(day)
    F = S + carry
    for k in strikes:
        c, p = np.maximum(F - k, 0) + 5.0, np.maximum(k - F, 0) + 5.0
        for side, v in (("CE", c), ("PE", p)):
            pd.DataFrame({"datetime": grid.strftime("%Y-%m-%d %H:%M:%S"), "open": v, "high": v, "low": v,
                          "close": v, "volume": 1, "open_interest": 100}).to_csv(
                d / f"{side}_{k}_{expiry}.csv.gz", index=False)
    if fut:
        (d / "FUT_2026-06-30.csv.gz").write_bytes(b"not a gzip file: reading it would fail")
    if complete:
        (d / "_complete").write_text("x")


def path(n, pushes=()):
    t, v, x = [0], [25000.0], 25000.0
    for s0, dr, after in pushes:
        t += [s0, s0 + 30, s0 + 90]
        v += [x, x + dr * 20, x + dr * 20 + dr * after]
        x = x + dr * 20 + dr * after
    t.append(n - 1)
    v.append(x)
    return np.interp(np.arange(n), t, v)


class TestConstants(unittest.TestCase):
    def test_fixed_by_preregistration(self):
        self.assertEqual(hb.LAST_DAY, "2026-11-24")
        self.assertEqual((hb.HALF_SPREAD, hb.NEAR_PTS, hb.FFILL_S, hb.COUNT_MIN_SHARE), (0.15, 100.0, 10, 0.75))
        self.assertAlmostEqual(hb.dm.GATE_Q, 0.00625)


class TestPath(unittest.TestCase):
    def test_bar_shifted_one_second_and_ffill_limit(self):
        day = "2026-06-02"
        grid = ol.second_grid(day)
        df = pd.DataFrame({"datetime": [grid[100].strftime("%Y-%m-%d %H:%M:%S")], "close": [7.0]})
        x = hb.bar_series(df, day)
        self.assertTrue(np.isnan(x[100]))
        self.assertEqual(x[101], 7.0)
        self.assertEqual(x[111], 7.0)
        self.assertTrue(np.isnan(x[112]))

    def test_synthetic_forward_is_parity_median_of_near_strikes(self):
        n = 50
        S = np.linspace(25000, 25030, n)
        calls = {k: np.maximum(S - k, 0) + 5 for k in (24900, 25000, 25100)}
        puts = {k: np.maximum(k - S, 0) + 5 for k in (24900, 25000, 25100)}
        calls[26000] = np.full(n, 1.0)                    # far strike with a broken quote
        puts[26000] = np.full(n, 500.0)
        F = hb.synthetic_forward(calls, puts, n)
        np.testing.assert_allclose(F, S, atol=1e-9)

    def test_missing_side_and_empty(self):
        self.assertTrue(np.isnan(hb.synthetic_forward({25000: np.ones(5)}, {}, 5)).all())

    def test_book_spread(self):
        b = hb.book_from_bars({25000.0: np.array([10.0])}, {25000.0: np.array([8.0])})
        self.assertEqual(b[(25000.0, "CE")]["ask"][0], 10.15)
        self.assertEqual(b[(25000.0, "PE")]["bid"][0], 7.85)


class TestDays(unittest.TestCase):
    def test_day_selection(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            n = len(ol.second_grid("2026-06-02"))
            write_day(root, "2026-06-02", path(n))
            write_day(root, "2026-06-03", path(n), complete=False)
            write_day(root, "2026-06-06", path(n))          # Saturday
            write_day(root, "2026-11-25", path(n))          # after LAST_DAY
            self.assertEqual(hb.breeze_days(root), ["2026-06-02"])

    def test_read_day_ignores_fut_and_other_expiry(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            n = len(ol.second_grid("2026-06-02"))
            write_day(root, "2026-06-02", path(n))
            v = np.full(n, 1.0)
            pd.DataFrame({"datetime": ol.second_grid("2026-06-02").strftime("%Y-%m-%d %H:%M:%S"), "close": v}).to_csv(
                root / "2026-06-02" / "CE_25000_2026-06-18.csv.gz", index=False)
            calls, puts, expiry = hb.read_day("2026-06-02", root)
            self.assertEqual(expiry, "2026-06-11")
            self.assertEqual(sorted(calls), [24950.0, 25000.0, 25050.0])
            self.assertEqual(sorted(puts), [24950.0, 25000.0, 25050.0])


class TestRun(unittest.TestCase):
    def test_end_to_end_once(self):
        with tempfile.TemporaryDirectory() as t:
            root, out, rep = Path(t) / "breeze", Path(t) / "out", Path(t) / "rep" / "r.json"
            guard = Path(t) / "guard.pkl"
            guard.write_bytes(b"g")
            n = len(ol.second_grid("2026-06-02"))
            S = path(n, [(400 + 600 * k, 1, 20) for k in range(12)])
            strikes = tuple(range(24900, 25550, 50))
            for d in ("2026-06-02", "2026-06-03"):
                write_day(root, d, S, strikes=strikes, carry=12.0)
            r = hb.run(report=rep, root=root, out_dir=out, n_boot=100, files=[guard])
            self.assertEqual(r["days_read"], 2)
            self.assertEqual(r["counted_days"], 2)
            self.assertIn(r["verdict"], ("PASS", "FAIL", "TOO_FEW"))
            self.assertGreater(r["calls"], 0)
            self.assertTrue(r["fingerprints_unchanged"])
            self.assertTrue(json.loads(rep.read_text(encoding="utf-8"))["protocol"].startswith("docs/SCALP_RESEARCH.md Part AI"))
            with self.assertRaises(FileExistsError):
                hb.run(report=rep, root=root, out_dir=out, n_boot=100, files=[guard])

    def test_refuses_in_market_hours(self):
        from unittest import mock
        with mock.patch.object(hb.dm, "_market_hours", return_value=True):
            self.assertEqual(hb.main(["x", "run"]), 2)


class TestIsolation(unittest.TestCase):
    def test_nothing_imports_it(self):
        root = Path(hb.__file__).resolve().parent
        pat = re.compile(r"\bhistory_bench\b")
        users = [p.name for p in root.glob("*.py") if p.name != "history_bench.py" and pat.search(p.read_text("utf-8"))]
        self.assertEqual(users, [])                         # its readers (Parts AJ, AK) are retired

    def test_never_reads_futures(self):
        src = Path(hb.__file__).read_text(encoding="utf-8")
        self.assertIn('startswith(("CE_", "PE_"))', src)


if __name__ == "__main__":
    unittest.main()
