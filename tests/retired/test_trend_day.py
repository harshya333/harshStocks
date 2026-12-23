"""Part AJ (Trend day) — synthetic paths and tables only. No real Breeze day is read."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import history_bench as hb
from ml_pipeline import outcome_ledger as ol
from ml_pipeline import trend_day as td


def points(i, moves, n=22501):
    """x is NaN everywhere except the 46 one-minute points before i, which follow `moves` (oldest first)."""
    x = np.full(n, np.nan)
    vals = np.concatenate([[25000.0], 25000.0 + np.cumsum(moves)])      # oldest .. newest
    for k, v in enumerate(vals[::-1]):                                  # k = 0 is second i
        x[i - 60 * k] = v
    return x


def table(n, ce=3.0, pe=-3.0, cls="clean_up"):
    i = np.arange(n)
    dec = (i % 5 == 0) & (i >= ol.FIRST_S) & (i <= ol.LAST_S)
    return pd.DataFrame({"i": i, "bucket": ol.BUCKETS[1][0], "decision": dec,
                         "cls_index": np.where(dec, cls, None), "ce_net": np.where(dec, ce, np.nan),
                         "pe_net": np.where(dec, pe, np.nan)})


def rows(day_calls, ce=5.0, pe=-5.0):
    """R for evaluate(): {day: [call, ...]} with the given nets on every row."""
    out = []
    for d, calls in day_calls.items():
        for j, c in enumerate(calls):
            out.append({"day": d, "i": 3000 + 300 * j, "er": 0.5, "net": 50.0 * c, "dir": c, "call": c,
                        "bucket": ol.BUCKETS[1][0], "cls_index": "clean_up", "ce_net": ce, "pe_net": pe,
                        "expiry_day": False})
    return pd.DataFrame(out)


class TestFixed(unittest.TestCase):
    def test_fixed_by_preregistration(self):
        self.assertEqual((td.WIN_S, td.POINT_S, td.N_STEPS), (2700, 60, 45))
        self.assertEqual((td.FIRST_CALL_S, td.LAST_CALL_S, td.SPACING_S), (2700, 20700, 300))
        self.assertEqual((td.ER_MIN, td.NET_MIN, td.MIN_TRADES), (0.40, 40.0, 60))
        self.assertAlmostEqual(td.GATE_Q, 0.005)
        self.assertEqual((td.N_BOOT, td.SEED, td.COUNT_MIN_SHARE), (2000, 7, 0.75))
        self.assertTrue(td.PROTOCOL.startswith("docs/SCALP_RESEARCH.md Part AJ"))


class TestRule(unittest.TestCase):
    def test_straight_up_and_down(self):
        n = 22501
        up = 25000 + np.arange(n) * (60.0 / 2700)
        er, net, d = td.trend_state(up, 5000)
        self.assertAlmostEqual(er, 1.0)
        self.assertAlmostEqual(net, 60.0)
        self.assertEqual(d, 1)
        self.assertEqual(td.trend_state(2 * 25000 - up, 5000)[2], -1)

    def test_straight_but_small_net_is_off(self):
        x = 25000 + np.arange(22501) * (30.0 / 2700)
        er, net, d = td.trend_state(x, 5000)
        self.assertAlmostEqual(er, 1.0)
        self.assertEqual(d, 0)

    def test_er_boundary(self):
        on = [3.0] * 32 + [-3.0] * 13                                   # ER 19/45 = 0.422, net 57
        off = [3.0] * 31 + [-3.0] * 14                                  # ER 17/45 = 0.378, net 51
        er, net, d = td.trend_state(points(6000, on), 6000)
        self.assertAlmostEqual(er, 19 / 45)
        self.assertAlmostEqual(net, 57.0)
        self.assertEqual(d, 1)
        er, net, d = td.trend_state(points(6000, off), 6000)
        self.assertAlmostEqual(er, 17 / 45)
        self.assertEqual(d, 0)

    def test_only_the_46_points_matter(self):
        x = points(6000, [3.0] * 45)
        self.assertEqual(td.trend_state(x, 6000)[2], 1)                # NaN between the points is ignored
        x[6000 - 60 * 17] = np.nan
        er, net, d = td.trend_state(x, 6000)
        self.assertTrue(np.isnan(er))
        self.assertEqual(d, 0)

    def test_flat_path_and_too_early(self):
        self.assertEqual(td.trend_state(np.full(22501, 25000.0), 6000)[2], 0)
        self.assertTrue(np.isnan(td.trend_state(np.full(22501, 25000.0), 6000)[0]))
        self.assertEqual(td.trend_state(np.full(22501, 25000.0), 2699)[2], 0)

    def test_rows_only_from_10_to_15(self):
        x = 25000 + np.arange(22501) * (60.0 / 2700)
        R = td.day_rows(x, range(300, 20701, 5))
        self.assertEqual(R["i"].min(), 2700)
        self.assertEqual(R["i"].max(), 20700)
        self.assertEqual(list(R.columns), td.ROW_COLS)

    def test_calls_every_300s_in_a_steady_trend(self):
        x = 25000 + np.arange(22501) * (60.0 / 2700)
        R = td.day_rows(x, range(300, 20701, 5))
        self.assertTrue((R["dir"] == 1).all())
        self.assertEqual(R.loc[R["call"] != 0, "i"].tolist(), list(range(2700, 20701, 300)))

    def test_spacing_counts_from_the_last_call(self):
        on = {2700: 1, 2900: -1, 3000: -1, 3005: 1}
        with mock.patch.object(td, "trend_state", side_effect=lambda x, i: (0.5, 50.0, on.get(i, 0))):
            R = td.day_rows(np.zeros(22501), range(2700, 3010, 5))
        self.assertEqual(R.loc[R["call"] != 0, ["i", "call"]].values.tolist(), [[2700, 1], [3000, -1]])


class TestScoring(unittest.TestCase):
    def test_pass(self):
        days = {f"2026-06-{d:02d}": [1, -1, 1, 1, -1] * 4 for d in range(1, 9)}
        R = rows(days)
        R.loc[R["call"] < 0, ["ce_net", "pe_net"]] = [-5.0, 5.0]       # the called side always earns 5
        ev = td.evaluate(R, list(days), n_boot=200)
        self.assertEqual(ev["primary"]["trades"], 160)
        self.assertAlmostEqual(ev["primary"]["mean_net"], 5.0)
        self.assertAlmostEqual(ev["primary"]["mean_edge"], 5.0)
        self.assertEqual(ev["up_vs_down"]["UP_trades"], 96)
        self.assertAlmostEqual(ev["same_calls"]["FADE"]["net"]["mean_net"], -5.0)
        self.assertEqual(ev["days_with_a_call"], 8)
        v, checks = td.verdict(ev)
        self.assertEqual(v, "PASS")
        self.assertTrue(all(checks.values()))

    def test_fail_and_too_few(self):
        days = {f"2026-06-{d:02d}": [1] * 10 for d in range(1, 9)}
        ev = td.evaluate(rows(days, ce=-5.0, pe=5.0), list(days), n_boot=200)
        self.assertEqual(td.verdict(ev)[0], "FAIL")
        few = {f"2026-06-{d:02d}": [1] * 2 for d in range(1, 9)}
        self.assertEqual(td.verdict(td.evaluate(rows(few), list(few), n_boot=200))[0], "TOO_FEW")

    def test_halves_split_counted_days_by_date(self):
        days = {f"2026-06-{d:02d}": [1] * 10 for d in range(1, 9)}
        R = rows(days)
        R.loc[R["day"] >= "2026-06-05", ["ce_net", "pe_net"]] = [-5.0, 5.0]
        ev = td.evaluate(R, list(days), n_boot=200)
        self.assertEqual(ev["primary"]["halves"]["sessions"], [["2026-06-01", "2026-06-04"], ["2026-06-05", "2026-06-08"]])
        self.assertEqual(ev["primary"]["halves"]["mean_edge"], [5.0, -5.0])
        self.assertFalse(td.verdict(ev)[1]["edge_above_0_in_both_halves"])

    def test_calls_without_nets_are_not_trades(self):
        days = {"2026-06-01": [1, 1, 1]}
        R = rows(days)
        R.loc[0, "ce_net"] = np.nan
        ev = td.evaluate(R, list(days), n_boot=50)
        self.assertEqual((ev["calls"], ev["trades"], ev["calls_without_nets"]), (3, 2, 1))


class TestRun(unittest.TestCase):
    def _bench(self, t):
        root, cache = Path(t) / "breeze", Path(t) / "cache"
        cache.mkdir()
        n = hb.grid_len("2026-06-02")
        x = 25000 + np.arange(n) * (60.0 / 2700)
        for d, counted in (("2026-06-02", True), ("2026-06-03", True), ("2026-06-04", False)):
            (root / d).mkdir(parents=True)
            (root / d / "_complete").write_text("x")
            meta = {"day": d, "expiry": "2026-06-09", "expiry_day": False, "strikes": 9, "path_seconds": n,
                    "labelled_share": 1.0 if counted else 0.5, "counted": counted}
            pd.to_pickle({"version": hb.TABLE_VERSION, "F": x, "table": table(n), "meta": meta}, cache / f"{d}.pkl")
        (root / "2026-06-05").mkdir()                                   # no cache, no files: built in memory
        (root / "2026-06-05" / "_complete").write_text("x")
        (root / "2026-06-05" / "FUT_2026-06-30.csv.gz").write_bytes(b"not a gzip file: reading it would fail")
        return root, cache

    def test_end_to_end_once_and_read_only(self):
        with tempfile.TemporaryDirectory() as t:
            root, cache = self._bench(t)
            guard = Path(t) / "guard.pkl"
            guard.write_bytes(b"g")
            rep = Path(t) / "rep" / "history_report.json"
            before = {p.name: p.stat().st_mtime_ns for p in cache.iterdir()}
            r = td.run(report=rep, root=root, cache_dir=cache, n_boot=100, files=[guard])
            self.assertEqual((r["days_read"], r["counted_days"]), (4, 2))
            self.assertEqual(set(r["skipped"]), {"2026-06-04", "2026-06-05"})
            self.assertEqual(r["skipped"]["2026-06-05"], "no path")
            self.assertEqual(r["trades"], 2 * len(range(2700, 20701, 300)))
            self.assertEqual(r["verdict"], "PASS")                      # every call earns +3 against RANDOM 0
            self.assertTrue(r["fingerprints_unchanged"])
            self.assertEqual({p.name: p.stat().st_mtime_ns for p in cache.iterdir()}, before)   # cache untouched
            self.assertTrue(json.loads(rep.read_text(encoding="utf-8"))["protocol"].startswith("docs/SCALP_RESEARCH.md Part AJ"))
            with self.assertRaises(FileExistsError):
                td.run(report=rep, root=root, cache_dir=cache, n_boot=100, files=[guard])

    def test_refuses_in_market_hours(self):
        with mock.patch.object(td, "_market_hours", return_value=True), \
                mock.patch.object(td, "run", side_effect=AssertionError("must not run")):
            self.assertEqual(td.main(["x", "run"]), 2)

    def test_fingerprints_cover_other_parts_not_its_own(self):
        with tempfile.TemporaryDirectory() as t:
            m = Path(t)
            (m / "other").mkdir()
            (m / "other" / "frozen.pkl").write_bytes(b"a")
            (m / "trend_day").mkdir()
            (m / "trend_day" / "history_report.json").write_text("{}")
            (m / "top.json").write_text("{}")
            names = sorted(p.name for p in td.fingerprint_files(m))
            self.assertEqual(names, ["frozen.pkl", "top.json"])


class TestIsolation(unittest.TestCase):
    def test_nothing_imports_it(self):
        root = Path(td.__file__).resolve().parent
        pat = re.compile(r"\btrend_day\b")
        users = [p.name for p in root.glob("*.py") if p.name != "trend_day.py" and pat.search(p.read_text("utf-8"))]
        self.assertEqual(users, [])

    def test_imports_and_writes(self):
        src = Path(td.__file__).read_text(encoding="utf-8")
        rel = set(re.findall(r"^from \.(\w*) import", src, re.M)) | set(re.findall(r"^from \. import (\w+)", src, re.M))
        self.assertEqual(rel - {""}, {"history_bench", "outcome_ledger", "config"})
        self.assertNotRegex(src, r"\bday_memory\b")                    # Part AH's files stay untouched
        self.assertNotIn("to_pickle", src)                              # never saves a cache
        self.assertEqual(td.REPORT.parent.name, "trend_day")


if __name__ == "__main__":
    unittest.main()
