"""Part AG (Liquidity sweep and reclaim, Stage 0) on synthetic data only: the spring and the upthrust and every limit
of the rule (09:27 start, 2-point pierce, 2-minute recent window, 15-point distance, both-at-once), no look-ahead,
day-extreme flag, events, the pipeline (one trade per event, spacing), the gate (0.625 % point, pipeline > 0,
TOO_FEW), labels from Part Z tables read-only or built in memory into this part's folder, a whole synthetic world (run
once, read-only, own folders), the CLI and isolation."""
import hashlib
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import outcome_ledger as ol
from ml_pipeline import sweep_reclaim as sr

N = 2400


def _path(dip_at=1000, depth=5.0, back=3.0, base=25000.0, up=False):
    """Flat index with one excursion of `depth` points under (or over, if up) the base for 10 s at dip_at, then
    `back` points on the other side of the base from dip_at + 20 on."""
    x = np.full(N, base)
    s = 1.0 if up else -1.0
    x[dip_at:dip_at + 10] = base + s * depth
    x[dip_at + 20:] = base - s * back
    return x


def _call(x, i):
    return sr.sweep_at(x, i)[0]


class Rule(unittest.TestCase):
    def test_spring_calls_up_only_inside_its_window(self):
        x = _path()
        self.assertEqual(_call(x, 1005), 0)          # still under the level
        self.assertEqual(_call(x, 1020), 1)
        self.assertEqual(_call(x, 1120), 1)          # dip still in the last 120 s, not yet in the reference
        self.assertEqual(_call(x, 1130), 0)          # dip has left the recent window
        self.assertEqual(_call(x, 990), 0)

    def test_upthrust_is_the_mirror(self):
        x = _path(up=True)
        self.assertEqual(_call(x, 1020), -1)
        self.assertEqual(_call(x, 1130), 0)
        np.testing.assert_array_equal([_call(2 * 25000.0 - _path(), i) for i in (1005, 1020, 1120, 1130)],
                                      [-_call(_path(), i) for i in (1005, 1020, 1120, 1130)])

    def test_pierce_distance_and_start_limits(self):
        self.assertEqual(_call(_path(depth=1.9), 1020), 0)     # pierce under 2 points
        self.assertEqual(_call(_path(depth=2.0), 1020), 1)
        self.assertEqual(_call(_path(back=15.0), 1020), 1)
        self.assertEqual(_call(_path(back=15.1), 1020), 0)     # too far past the level
        self.assertEqual(_call(_path(back=0.0), 1020), 0)      # not above the level
        self.assertEqual(_call(_path(dip_at=650), 700), 0)     # before 09:27:00
        self.assertEqual(_call(_path(dip_at=650), 720), 1)

    def test_both_at_once_and_missing(self):
        x = np.full(N, 25000.0)
        x[100], x[200] = 24995.0, 25005.0                      # reference low 24995, high 25005
        x[1000:1005] = 24990.0                                 # the low is swept
        self.assertEqual(_call(x, 1030), 1)
        x[1005:1010] = 25010.0                                 # and the high too, in the same 2 minutes
        self.assertEqual(_call(x, 1030), 0)
        y = _path()
        y[1020] = np.nan
        self.assertEqual(_call(y, 1020), 0)

    def test_no_look_ahead(self):
        x = _path()
        y = x.copy()
        y[1061:] = 30000.0
        for i in range(720, 1061, 5):
            self.assertEqual(sr.sweep_at(x, i), sr.sweep_at(y, i))

    def test_signals_events_and_day_extreme(self):
        x = _path(dip_at=2100)
        x[100:110] = 24990.0                         # older than 30 minutes: the swept level is not the day's low
        S = sr.signals(x, np.arange(ol.FIRST_S, N, ol.DECIDE_EVERY_S))
        on = S[S["call"] != 0]
        self.assertEqual(int(on["i"].min()), 2120)
        self.assertTrue((on["call"] == 1).all())
        self.assertFalse(on["day_extreme"].any())
        S2 = sr.signals(_path(), np.arange(ol.FIRST_S, N, ol.DECIDE_EVERY_S))
        self.assertTrue(S2.loc[S2["call"] != 0, "day_extreme"].all())
        D = S2.assign(day="a")
        ev = sr.events(D)
        self.assertEqual(int(ev.sum()), 1)
        self.assertEqual(int(D.loc[ev, "i"].iloc[0]), 1020)


def _D(days=("a", "b"), calls=(1, 1, 0, -1), y=(1, 0, np.nan, 0)):
    rows = []
    for d in days:
        for k, (c, yy) in enumerate(zip(calls, y)):
            rows.append({"day": d, "i": 1000 + 400 * k, "call": c, "y": yy, "clean": np.isfinite(yy),
                         "ce_net": 10.0, "pe_net": -5.0, "mom60": 1.0})
    D = pd.DataFrame(rows)
    D["event"] = sr.events(D)
    return D


class Scoring(unittest.TestCase):
    def test_gate(self):
        self.assertAlmostEqual(sr.GATE_Q, 0.025 / 4)
        self.assertEqual(sr.gate(0.6, 0.51, 1.0, 40, 150), "STAGE1_OPEN")
        self.assertEqual(sr.gate(0.6, 0.51, 0.0, 40, 150), "STOP")      # no money in the pipeline
        self.assertEqual(sr.gate(0.6, 0.51, None, 40, 150), "STOP")
        self.assertEqual(sr.gate(0.559, 0.9, 1.0, 40, 150), "STOP")
        self.assertEqual(sr.gate(0.7, 0.50, 1.0, 40, 150), "STOP")
        self.assertEqual(sr.gate(0.9, 0.9, 9.0, 39, 500), "TOO_FEW")
        self.assertEqual(sr.gate(0.9, 0.9, 9.0, 99, 149), "TOO_FEW")

    def test_pipeline_one_trade_per_event_and_spacing(self):
        D = _D()
        p = sr.pipeline(D, spacing=300)
        self.assertEqual(p["events"], 6)
        self.assertEqual(p["trades"], 6)
        self.assertAlmostEqual(p["SWEEP"]["mean_net"], (10 + 10 - 5) / 3)
        self.assertAlmostEqual(p["RANDOM"]["mean_net"], 2.5)
        self.assertEqual(sr.pipeline(D, spacing=1000)["trades"], 4)


class Labels(unittest.TestCase):
    day = "2026-12-08"

    def files(self, tmp):
        flow, ledger, out = Path(tmp) / "flow", Path(tmp) / "ledger", Path(tmp) / "out"
        flow.mkdir(), ledger.mkdir()
        (flow / f"{self.day}.csv.gz").write_bytes(b"x")
        return flow, ledger, out

    def test_part_z_table_read_only_and_index_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            flow, ledger, out = self.files(tmp)
            pd.to_pickle(_ledger(self.day, 1), ledger / f"{self.day}.pkl")
            with mock.patch.object(ol, "read_session", return_value=(_path(), {}, "2026-12-09")) as rs:
                ix, T, meta = sr.session_data(self.day, flow, ledger, out)
                ix2, _, _ = sr.session_data(self.day, flow, ledger, out)
                self.assertEqual(rs.call_count, 1)
            self.assertEqual(meta["label_source"], "part_z_table")
            np.testing.assert_array_equal(ix, ix2)
            self.assertEqual(sorted(p.name for p in ledger.iterdir()), [f"{self.day}.pkl"])
            self.assertFalse((out / "labels").exists())

    def test_built_in_memory_and_cached_in_own_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            flow, ledger, out = self.files(tmp)
            with mock.patch.object(ol, "read_session", return_value=(_path(), {(25000.0, "CE"): {}}, self.day)), \
                    mock.patch.object(ol, "build_session", return_value=_table(self.day, 2)) as bs:
                ix, T, meta = sr.session_data(self.day, flow, ledger, out)
                bs.assert_called_once()
            self.assertEqual(meta["label_source"], "built_in_memory")
            self.assertTrue(meta["expiry_day"])
            self.assertEqual(list(ledger.iterdir()), [])
            with mock.patch.object(ol, "read_session", side_effect=AssertionError("should use the cache")):
                ix2, T2, _ = sr.session_data(self.day, flow, ledger, out)
            pd.testing.assert_frame_equal(T, T2)


def _table(day, seed, n=N):
    rng = np.random.default_rng(seed)
    i = np.arange(ol.FIRST_S, n, 1)
    dec = (i - ol.FIRST_S) % ol.DECIDE_EVERY_S == 0
    cls, cur = [], "none"
    for _ in i:
        if rng.random() < 0.03:
            cur = rng.choice(["clean_up", "clean_down", "none", "two_sided"])
        cls.append(cur)
    return pd.DataFrame({"day": day, "i": i, "t": "09:30:00", "decision": dec, "bucket": "09:20-09:45",
                         "cls_index": cls, "ce_net": rng.normal(0, 5, len(i)), "pe_net": rng.normal(0, 5, len(i))})


def _ledger(day, seed):
    return {"meta": {"day": day, "version": ol.VERSION, "expiry_day": False}, "table": _table(day, seed)}


class WholeWorld(unittest.TestCase):
    days = ("2026-12-01", "2026-12-02", "2026-12-08")

    def test_run_once_read_only_and_own_folders(self):
        paths = {"2026-12-01": _path(), "2026-12-02": _path(up=True), "2026-12-08": _path(dip_at=1500)}

        def read(src, day):
            return paths[day], {(25000.0, "CE"): {}}, "2026-12-29"

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ol, "read_session", side_effect=read), \
                mock.patch.object(ol, "build_session", side_effect=lambda d, ix, book: _table(d, 7)):
            flow, ledger, out, models = (Path(tmp) / n for n in ("flow", "ledger", "out", "models"))
            for p in (flow, ledger, models / "part_af_folder", models / "frozen_folder"):
                p.mkdir(parents=True)
            for k, d in enumerate(self.days):
                (flow / f"{d}.csv.gz").write_bytes(b"x")
                if d != "2026-12-08":
                    pd.to_pickle(_ledger(d, k), ledger / f"{d}.pkl")
            (models / "part_af_folder" / "stage0_report.json").write_text(json.dumps(
                {"protocol": "Part AF", "primary": {"accuracy": 0.394, "verdict": "STOP"}}), encoding="utf-8")
            (models / "frozen_folder" / "frozen_x.pkl").write_bytes(b"model")
            files = sorted(ledger.glob("*.pkl")) + sorted(models.rglob("*.*"))
            before = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime) for p in files}
            report = models / "sweep_reclaim" / "stage0_report.json"
            rep = sr.run(report, flow, ledger, out, self.days + ("2026-12-09",), n_boot=200,
                         fingerprint_files=sorted(ledger.glob("*.pkl")), models_dir=models)
            saved = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(saved["primary"]["verdict"], "TOO_FEW")          # three events only
            self.assertEqual(saved["events"], 3)
            self.assertEqual(saved["primary"]["rows"], "all clean decision rows where it calls")
            self.assertAlmostEqual(saved["primary"]["gate_low_q"], 0.025 / 4, places=4)
            self.assertEqual(rep["skipped_sessions"], ["2026-12-09"])
            self.assertEqual(rep["label_source"], {"2026-12-01": "part_z_table", "2026-12-02": "part_z_table",
                                                   "2026-12-08": "built_in_memory"})
            self.assertTrue(rep["fingerprints_unchanged"])
            self.assertEqual(saved["other_parts_quoted"]["part_af_folder"]["primary"]["accuracy"], 0.394)
            for k in ("pipeline_view", "rules_on_called_clean_rows", "bull_vs_bear", "day_extreme_level",
                      "by_session", "by_bucket", "untouched_session", "options_view_called_clean"):
                self.assertIn(k, saved)
            after = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime) for p in files}
            self.assertEqual(before, after)
            self.assertEqual(sorted(p.name for p in (out / "index").iterdir()), [f"{d}.pkl" for d in self.days])
            self.assertEqual(sorted(p.name for p in (out / "labels").iterdir()), ["2026-12-08.pkl"])
            with self.assertRaises(FileExistsError):
                sr.run(report, flow, ledger, out, self.days, n_boot=50, fingerprint_files=[], models_dir=models)


class Cli(unittest.TestCase):
    def test_market_hours(self):
        self.assertTrue(sr._market_hours(datetime(2026, 12, 8, 9, 0)))
        self.assertFalse(sr._market_hours(datetime(2026, 12, 8, 15, 45)))
        self.assertFalse(sr._market_hours(datetime(2026, 12, 12, 11, 0)))

    def test_refusals(self):
        class Day(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 9, 11, 0)

        class Night(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 9, 18, 0)

        with mock.patch.object(sr, "datetime", Day), mock.patch.object(sr, "run") as run:
            self.assertEqual(sr.main(["x", "stage0"]), 2)
            run.assert_not_called()
        with mock.patch.object(sr, "datetime", Night), \
                mock.patch.object(sr, "run", side_effect=FileExistsError("exists")):
            self.assertEqual(sr.main(["x", "stage0"]), 3)


class Isolation(unittest.TestCase):
    def test_no_futures_and_no_other_test_imports_in_the_code(self):
        src = Path(sr.__file__).read_text(encoding="utf-8")
        for bad in ("FU" + "T", "fut_", "VI" + "X", "direction" + "_engine", "lgb" + "_shadow", "absorp" + "tion"):
            self.assertNotIn(bad, src)

    def test_nothing_imports_it(self):
        root = Path(sr.__file__).resolve().parent.parent
        for f in list((root / "ml_pipeline").rglob("*.py")) + list(root.glob("*.py")):
            if f.name != "sweep_reclaim.py":
                self.assertNotIn("sweep_reclaim", f.read_text(encoding="utf-8", errors="ignore"), str(f))

    def test_writes_only_its_folders(self):
        self.assertEqual(sr.OUT_DIR, sr.PROJECT_ROOT / "data" / "sweep_reclaim")
        self.assertEqual(sr.REPORT, sr.MODELS_DIR / "sweep_reclaim" / "stage0_report.json")

    def test_constants_are_as_registered(self):
        self.assertEqual(len(sr.STAGE0_DAYS), 10)
        self.assertTrue(all("2026-11-25" <= d <= "2026-12-08" for d in sr.STAGE0_DAYS))
        self.assertEqual((sr.LOOK_S, sr.RECENT_S, sr.FIRST_CALL_S, sr.PIERCE, sr.MAX_AWAY), (1800, 120, 720, 2.0, 15.0))
        self.assertEqual((sr.GATE_ACC, sr.GATE_LOW, sr.MIN_EVENTS, sr.MIN_ROWS, sr.PIPE_SPACING_S),
                         (0.56, 0.50, 40, 150, 300))
        self.assertEqual((sr.N_BOOT, sr.SEED), (2000, 7))


if __name__ == "__main__":
    unittest.main()
