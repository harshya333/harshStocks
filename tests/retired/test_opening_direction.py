"""Part AB (opening direction, Stage 1) on synthetic data only: the one-minute Changli label, the opening strike, the
tick rule and FLOW, episodes, the sign rules, the leave-one-session-out logistic model (no leakage), scoring and the
bootstrap, the go/no-go rule, a whole synthetic Breeze folder and database (the futures file is never opened), the
run-once rule and isolation."""
import contextlib
import gzip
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

from ml_pipeline import opening_direction as od


def _minutes(day, closes, spread=2.0, first_open=None):
    """34 one-minute bars 09:15..09:48 from closes; high/low = the bar's open/close -/+ spread."""
    closes = np.asarray(closes, float)
    opens = np.concatenate([[closes[0] if first_open is None else first_open], closes[:-1]])
    ts = [f"{day} {(555 + i) // 60:02d}:{(555 + i) % 60:02d}:00" for i in range(len(closes))]
    return pd.DataFrame({"timestamp": ts, "open": opens, "high": np.maximum(opens, closes) + spread,
                         "low": np.minimum(opens, closes) - spread, "close": closes})


def _write_leg(path, day, prices, volumes):
    secs = pd.date_range(f"{day} 09:15:00", periods=len(prices), freq="1s").strftime("%Y-%m-%d %H:%M:%S")
    df = pd.DataFrame({"datetime": secs, "open": prices, "high": prices, "low": prices, "close": prices,
                       "volume": volumes, "open_interest": 1000})
    with gzip.open(path, "wt", encoding="utf-8") as f:
        df.to_csv(f, index=False)


def _schema(con):
    con.execute("CREATE TABLE candles (id INTEGER PRIMARY KEY, symbol TEXT, timeframe TEXT, timestamp DATETIME, "
                "open REAL, high REAL, low REAL, close REAL, volume REAL, oi REAL, createdAt DATETIME)")


def _insert(con, tf, bars):
    con.executemany("INSERT INTO candles (symbol, timeframe, timestamp, open, high, low, close) "
                    "VALUES ('NIFTY', ?, ?, ?, ?, ?, ?)",
                    [(tf, r.timestamp, r.open, r.high, r.low, r.close) for r in bars.itertuples(index=False)])


def _world(root: Path, con, n=8, seed=5):
    """A Breeze folder and candles for n weekdays from 1 Jun 2026, plus days that must be skipped."""
    rng = np.random.default_rng(seed)
    bz = root / "breeze_1s"
    bz.mkdir(parents=True)
    _schema(con)
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-06-01", periods=n)]
    prev_day = "2026-05-29"
    _insert(con, "FIVE_MINUTE", pd.DataFrame({"timestamp": [f"{prev_day} 15:25:00"], "open": [25000.0],
                                              "high": [25010.0], "low": [24990.0], "close": [25000.0]}))
    px = 25000.0
    for i, d in enumerate(days):
        steps = rng.normal(0, 6, 34)
        steps[rng.integers(5, 25)] += rng.choice([-60.0, 60.0])
        closes = px + rng.normal(0, 20) + np.cumsum(steps)
        bars = _minutes(d, closes, first_open=float(closes[0]))
        _insert(con, "ONE_MINUTE", bars)
        px = float(closes[-1])
        _insert(con, "FIVE_MINUTE", pd.DataFrame({"timestamp": [f"{d} 09:15:00", f"{d} 15:25:00"],
                                                  "open": [closes[0], px], "high": [px + 5, px + 5],
                                                  "low": [px - 5, px - 5], "close": [closes[0], px]}))
        folder = bz / d
        folder.mkdir()
        d0 = pd.Timestamp(d)
        expiry = (d0 + pd.Timedelta(days=((1 - d0.weekday()) % 7) or 7)).strftime("%Y-%m-%d")   # next Tuesday after d
        (folder / "_plan.json").write_text(json.dumps({"day": d, "expiry": expiry}), encoding="utf-8")
        k0 = od.opening_strike(float(bars["open"].iloc[0]))
        for k in (k0 - 50, k0, k0 + 50):
            for side in ("CE", "PE"):
                prices = 100 + np.cumsum(rng.normal(0, 0.5, 1800))
                _write_leg(folder / f"{side}_{int(k)}_{expiry}.csv.gz", d, prices, rng.integers(0, 500, 1800))
        (folder / "FUT_2026-06-30.csv.gz").write_bytes(b"not a gzip file: must never be opened")
        (folder / "_complete").write_text("", encoding="utf-8")
    # days that must not be used: outside the range, unfinished, and without full opening bars
    (bz / "2026-05-12").mkdir()
    (bz / "2026-05-12" / "_complete").write_text("", encoding="utf-8")
    (bz / "2026-06-30").mkdir()                                           # no _complete
    short = "2026-06-15"
    (bz / short).mkdir()
    (bz / short / "_complete").write_text("", encoding="utf-8")
    _insert(con, "ONE_MINUTE", _minutes(short, np.full(20, 25000.0)))   # only 20 bars
    (bz / "_budget.json").write_text("{}", encoding="utf-8")
    con.commit()
    return bz, days


class Label(unittest.TestCase):
    R = 100.0

    def test_clean_up_and_down(self):
        self.assertEqual(od.minute_label([105, 140, 120, 110, 100], [95, 99, 110, 100, 95], self.R), "clean_up")
        self.assertEqual(od.minute_label([105, 101, 99, 99, 99], [95, 60, 70, 80, 90], self.R), "clean_down")

    def test_stop_first_and_same_bar(self):
        self.assertEqual(od.minute_label([105, 141, 120, 110, 100], [85, 99, 110, 100, 95], self.R), "two_sided")
        self.assertEqual(od.minute_label([141, 120, 110, 100, 100], [84, 95, 95, 95, 95], self.R), "two_sided")
        self.assertEqual(od.minute_label([114, 115, 99, 99, 99], [95, 95, 60, 90, 90], self.R), "two_sided")

    def test_none_and_exact_levels(self):
        self.assertEqual(od.minute_label([139, 120, 110, 100, 100], [61, 95, 95, 95, 95], self.R), "none")
        self.assertEqual(od.minute_label([105, 140.0, 100, 100, 100], [95.0, 99, 95, 95, 95], self.R), "clean_up")
        self.assertEqual(od.minute_label([105, 140.0, 100, 100, 100], [85.0, 99, 95, 95, 95], self.R), "two_sided")


class StrikeAndFlow(unittest.TestCase):
    def test_expiry_flags_with_a_holiday_shift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plans = {"2026-11-02": "2026-11-03", "2026-11-03": "2026-11-09", "2026-11-04": "2026-11-09",
                     "2026-11-09": "2026-11-17", "2026-11-11": "2026-11-17"}           # 10 Nov: a holiday
            for d, e in plans.items():
                (root / d).mkdir()
                (root / d / "_plan.json").write_text(json.dumps({"day": d, "expiry": e}), encoding="utf-8")
            (root / "2026-11-01").mkdir()                                         # a folder without a plan
            flags = od.expiry_flags(root, list(plans) + ["2026-11-12"])
        self.assertEqual(flags, {"2026-11-02": False, "2026-11-03": True, "2026-11-04": False,
                                 "2026-11-09": True, "2026-11-11": False, "2026-11-12": False})

    def test_opening_strike(self):
        for px, k in ((25524, 25500), (25525, 25500), (25526, 25550), (25550, 25550), (25575, 25550),
                      (25575.1, 25600)):
            self.assertEqual(od.opening_strike(px), k, px)

    def test_tick_rule(self):
        np.testing.assert_array_equal(od.tick_signs([10, 10, 11, 11, 10, 10, 12]), [0, 0, 1, 1, -1, -1, 1])

    def test_flow_share(self):
        sec = np.arange(7)
        vol = np.array([5, 5, 10, 0, 20, 5, 10], float)
        signed = od.tick_signs([10, 10, 11, 11, 10, 10, 12]) * vol
        out = od.flow_share(sec, signed, vol, np.array([0, 3, 7]))
        self.assertTrue(np.isnan(out[0]))
        self.assertAlmostEqual(out[1], 10 / 20)
        self.assertAlmostEqual(out[2], -5 / 55)
        self.assertTrue(np.isnan(od.flow_share(sec, signed * 0, vol * 0, np.array([7]))[0]))
        self.assertTrue(np.isnan(od.flow_share(np.array([], int), np.array([]), np.array([]), np.array([7]))[0]))

    def test_read_leg_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CE.csv.gz"
            _write_leg(p, "2026-06-01", 100 + np.arange(2000) * 0.1, np.ones(2000))     # runs to 09:48:19
            sec, signed, vol = od.read_leg(p, "2026-06-01")
            self.assertEqual((sec[0], sec[-1], len(sec)), (0, 1799, 1800))
            self.assertEqual(signed[0], 0.0)
            self.assertTrue((signed[1:] == 1).all())


class Sessions(unittest.TestCase):
    def test_build_session(self):
        day = "2026-06-01"
        closes = np.full(34, 25000.0)
        closes[10:] = 25050.0                         # a jump inside bar 10 (09:25)
        bars = _minutes(day, closes, spread=1.0)
        empty = (np.array([], int), np.array([]), np.array([]))
        T = od.build_session(day, bars, 24900.0, empty, empty)
        self.assertEqual(len(T), 25)
        self.assertEqual((T["time"].iloc[0], T["time"].iloc[-1]), ("09:20", "09:44"))
        self.assertAlmostEqual(T["gap"].iloc[0], np.log(25000 / 24900))
        self.assertAlmostEqual(T.loc[T["bar"] == 12, "move"].iloc[0], np.log(25050 / 25000))
        self.assertEqual(T.loc[T["bar"].between(5, 9), "cls"].tolist(), ["clean_up"] * 5)
        self.assertEqual(T.loc[T["bar"] == 4, "cls"].iloc[0], "none")      # the jump is the 6th bar after 09:19
        self.assertTrue(T["flow"].isna().all())

    def test_episodes(self):
        rows = pd.DataFrame({"day": "d1", "bar": range(8),
                             "cls": ["none", "clean_up", "clean_up", "none", "clean_up", "clean_down", "clean_down",
                                     "two_sided"]})
        E = od.episodes(rows)
        self.assertEqual(E["bar"].tolist(), [1, 4, 5])
        self.assertEqual(E["truth"].tolist(), [1, 1, -1])

    def test_rule_sides(self):
        E = pd.DataFrame({"gap": [0.01, -0.02, 0.0, np.nan]})
        np.testing.assert_array_equal(od.rule_side(E, "GAP_FOLLOW"), [1, -1, 0, 0])
        np.testing.assert_array_equal(od.rule_side(E, "GAP_FADE"), [-1, 1, 0, 0])


class Logit(unittest.TestCase):
    def _E(self, flip_day=None):
        rng = np.random.default_rng(3)
        rows = []
        for i in range(10):
            for _ in range(6):
                move = rng.choice([-1.0, 1.0]) * rng.uniform(0.002, 0.003)
                truth = int(np.sign(move))
                if f"d{i}" == flip_day:
                    truth = -truth
                rows.append({"day": f"d{i}", "gap": rng.normal(0, 0.003), "move": move, "flow": rng.normal(0, 0.1),
                             "truth": truth})
        return pd.DataFrame(rows)

    def test_learns_a_plain_pattern(self):
        E = self._E()
        self.assertEqual(float((od.logit_loso(E) == E["truth"]).mean()), 1.0)

    def test_no_leakage(self):
        a = od.logit_loso(self._E())
        b = od.logit_loso(self._E(flip_day="d3"))
        m = (self._E()["day"] == "d3").to_numpy()
        np.testing.assert_array_equal(a[m], b[m])                         # its own labels never reach it
        self.assertEqual(od.logit_full_fit(self._E())["episodes"], 60)

    def test_missing_measure_gives_no_side(self):
        E = self._E()
        E.loc[0, "flow"] = np.nan
        self.assertEqual(od.logit_loso(E)[0], 0.0)


class Scoring(unittest.TestCase):
    def test_accuracy_halves_and_bootstrap(self):
        E = pd.DataFrame({"day": ["a", "a", "b", "c", "c", "c"], "truth": [1, -1, 1, 1, 1, -1]})
        side = np.array([1, 1, 1, -1, 1, -1])
        days = ["a", "b", "c", "z"]                                       # z has no episode
        boot = np.random.default_rng(7).integers(0, 4, size=(500, 4))
        r = od.score(E, side, days, boot)
        self.assertAlmostEqual(r["accuracy"], 4 / 6)
        self.assertAlmostEqual(r["older"], 2 / 3)                         # a, b
        self.assertAlmostEqual(r["newer"], 2 / 3)                         # c, z
        self.assertTrue(0 <= r["ci95"][0] <= r["accuracy"] <= r["ci95"][1] <= 1)
        self.assertEqual(r, od.score(E, side, days, boot))
        self.assertEqual(od.score(E, np.zeros(6), days, boot)["no_side"], 6)

    def _cands(self, acc, lo=0.6, older=0.7, newer=0.7):
        c = {k: {"accuracy": 0.5, "ci95": [0.4, 0.6], "older": 0.5, "newer": 0.5} for k in od.CANDIDATES}
        c["MOVE_FADE"] = {"accuracy": acc, "ci95": [lo, 0.9], "older": older, "newer": newer}
        return c

    def test_go_no_go(self):
        base = {"ALWAYS_CE": {"accuracy": 0.55}, "ALWAYS_PE": {"accuracy": 0.45}}
        g = od.go_no_go(self._cands(0.70), base)
        self.assertEqual(g["selected"], "MOVE_FADE")
        self.assertTrue(g["stage2_opens"])
        self.assertFalse(od.go_no_go(self._cands(0.67), base)["stage2_opens"])
        self.assertFalse(od.go_no_go(self._cands(0.70, lo=0.49), base)["stage2_opens"])
        self.assertFalse(od.go_no_go(self._cands(0.70, newer=0.5), base)["stage2_opens"])
        high_base = {"ALWAYS_CE": {"accuracy": 0.72}, "ALWAYS_PE": {"accuracy": 0.28}}
        self.assertFalse(od.go_no_go(self._cands(0.70), high_base)["stage2_opens"])
        self.assertIn("closes", od.go_no_go(self._cands(0.60), base)["verdict"])

    def test_ties_go_to_the_earlier_candidate(self):
        c = {k: {"accuracy": 0.6, "ci95": [0.5, 0.7], "older": 0.6, "newer": 0.6} for k in od.CANDIDATES}
        base = {"ALWAYS_CE": {"accuracy": 0.5}, "ALWAYS_PE": {"accuracy": 0.5}}
        self.assertEqual(od.go_no_go(c, base)["selected"], "GAP_FOLLOW")


class WholeWorld(unittest.TestCase):
    def test_analyse(self):
        with tempfile.TemporaryDirectory() as tmp:
            con = sqlite3.connect(":memory:")
            bz, days = _world(Path(tmp), con)
            rep = od.analyse(con, bz, n_boot=100)
            con.close()
        self.assertEqual(rep["sessions"]["used"], len(days))
        self.assertEqual(rep["sessions"]["listed_complete_breeze_days"], len(days) + 1)   # + the short day
        self.assertEqual([s["day"] for s in rep["sessions"]["skipped"]], ["2026-06-15"])
        self.assertEqual(rep["sessions"]["expiry_days"], 2)                       # Tuesdays 2 and 9 Jun
        self.assertEqual(rep["decisions"], 25 * len(days))
        self.assertEqual(rep["flow_missing_decisions"], 0)
        self.assertEqual(set(rep["candidates"]), set(od.CANDIDATES))
        self.assertIn(rep["go_no_go"]["selected"], od.CANDIDATES)
        self.assertAlmostEqual(sum(rep["class_shares"].values()), 1.0)
        self.assertEqual(len(rep["per_session"]), len(days))
        self.assertEqual(rep["clean_episodes"]["total"], len(rep["episodes"]))

    def test_sql_reads_only_candles(self):
        with tempfile.TemporaryDirectory() as tmp:
            con = sqlite3.connect(":memory:")
            bz, _ = _world(Path(tmp), con, n=3)
            seen = []
            con.set_trace_callback(seen.append)
            od.analyse(con, bz, n_boot=10)
            con.close()
        self.assertEqual(len(seen), 2, seen)
        self.assertTrue(all("FROM candles" in s and "*" not in s for s in seen))

    def test_run_once_and_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.db"
            con = sqlite3.connect(db)
            bz, _ = _world(Path(tmp), con, n=4)
            con.close()
            before = hashlib.sha256(db.read_bytes()).hexdigest()
            out = Path(tmp) / "out" / "opening_direction_report.json"
            od.run(report=out, db=db, breeze_dir=bz, n_boot=20)
            self.assertIn("verdict", json.loads(out.read_text(encoding="utf-8"))["go_no_go"])
            with self.assertRaises(FileExistsError):
                od.run(report=out, db=db, breeze_dir=bz, n_boot=20)
            self.assertEqual(before, hashlib.sha256(db.read_bytes()).hexdigest())


class Cli(unittest.TestCase):
    def test_market_hours(self):
        self.assertTrue(od._market_hours(datetime(2026, 12, 7, 10, 0)))
        self.assertFalse(od._market_hours(datetime(2026, 12, 7, 15, 45)))
        self.assertFalse(od._market_hours(datetime(2026, 12, 5, 10, 0)))         # Saturday

    def test_run_refusals(self):
        with contextlib.redirect_stdout(io.StringIO()):
            with mock.patch.object(od, "_market_hours", return_value=True):
                self.assertEqual(od.main(["x", "run"]), 2)
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "r.json"
                p.write_text("{}", encoding="utf-8")
                with mock.patch.object(od, "_market_hours", return_value=False), mock.patch.object(od, "REPORT", p):
                    self.assertEqual(od.main(["x", "run"]), 2)
                self.assertEqual(p.read_text(encoding="utf-8"), "{}")


class Isolation(unittest.TestCase):
    def test_no_futures_in_the_code(self):
        src = Path(od.__file__).read_text(encoding="utf-8")
        for bad in ("FUT", "fut_"):
            self.assertNotIn(bad, src)

    def test_nothing_imports_it(self):
        root = Path(od.__file__).resolve().parent.parent
        for f in list((root / "ml_pipeline").rglob("*.py")) + list(root.glob("*.py")):
            if f.name != "opening_direction.py":
                self.assertNotIn("opening_direction", f.read_text(encoding="utf-8", errors="ignore"), str(f))

    def test_writes_only_its_report(self):
        self.assertEqual(od.REPORT.parent, od.MODELS_DIR / "opening_direction")
        self.assertEqual(od.REPORT.name, "opening_direction_report.json")


if __name__ == "__main__":
    unittest.main()
