"""Part AK (Midday Trend) — synthetic candles, Breeze folders and recorder files only. No real data is read."""
import json
import math
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import history_bench as hb
from ml_pipeline import midday_trend as mt
from ml_pipeline import outcome_ledger as ol


def closes_for(z_path, open_=25000.0, vix=13.0):
    """Bar closes whose z at each bar equals z_path[s] (approximately: sigma uses the close itself, solved exactly)."""
    c = np.empty(mt.N_BARS)
    for s, z in enumerate(z_path):
        k = vix / 100.0 / math.sqrt(252.0) * math.sqrt((s + 1) / mt.N_BARS)
        c[s] = open_ / (1.0 - z * k)                          # (c - o) / (k c) = z  ->  c = o / (1 - z k)
    return c


def make_db(path: Path, days, vix_by_day, close_fn):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE candles (id INTEGER, symbol TEXT, timeframe TEXT, timestamp TEXT, open REAL, high REAL, "
                "low REAL, close REAL, volume REAL, oi REAL, createdAt TEXT)")
    for d in days:
        c = close_fn(d)
        n = len(c)
        for s in range(n):
            t = pd.Timestamp(f"{d} 09:15:00") + pd.Timedelta(minutes=5 * s)
            o = 25000.0 if s == 0 else c[s - 1]
            con.execute("INSERT INTO candles VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (None, "NIFTY", "FIVE_MINUTE", t.strftime("%Y-%m-%d %H:%M:%S"), o, o, o, c[s], 0, 0, ""))
    for d, v in vix_by_day.items():
        con.execute("INSERT INTO candles VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (None, "INDIAVIX", "ONE_DAY", f"{d} 00:00:00", v, v, v, v, 0, 0, ""))
    con.commit()
    con.close()


def write_breeze(root: Path, day: str, prices: dict, expiry="2026-06-09", fut=True):
    """prices: {(strike, side): value or array over the 1-s grid}."""
    d = root / day
    d.mkdir(parents=True)
    grid = ol.second_grid(day)
    for (k, side), v in prices.items():
        v = np.broadcast_to(np.asarray(v, float), (len(grid),))
        pd.DataFrame({"datetime": grid.strftime("%Y-%m-%d %H:%M:%S"), "open": v, "high": v, "low": v, "close": v,
                      "volume": 1, "open_interest": 1}).to_csv(d / f"{side}_{int(k)}_{expiry}.csv.gz", index=False)
    if fut:
        (d / "FUT_2026-06-30.csv.gz").write_bytes(b"not a gzip file: reading it would fail")
    (d / "_complete").write_text("x")


class TestFixed(unittest.TestCase):
    def test_fixed_by_preregistration(self):
        self.assertEqual((mt.FIRST_S, mt.LAST_S, mt.EXIT_SEC, mt.Z_MIN), (29, 53, 21900, 0.75))
        self.assertEqual((mt.bar_close_sec(29), mt.bar_close_sec(53)), (9000, 16200))     # 11:45:00, 13:45:00
        self.assertEqual((mt.HALF_SPREAD, mt.V1_FROM, mt.HIT_MIN, mt.MIN_TRADES_V2), (0.40, "2026-05-01", 0.55, 30))
        self.assertAlmostEqual(mt.GATE_Q, 0.025 / 6)
        self.assertEqual((mt.N_BOOT, mt.SEED, mt.MIN_BARS), (2000, 7, 70))
        self.assertTrue(mt.PROTOCOL.startswith("docs/SCALP_RESEARCH.md Part AK"))


class TestRule(unittest.TestCase):
    def test_z_formula(self):
        s, o, v = 35, 25000.0, 13.0
        c = 25120.0
        sigma = v / 100 * c / math.sqrt(252) * math.sqrt(36 / 75)
        self.assertAlmostEqual(mt.z_score(c, o, v, s), 120.0 / sigma)

    def test_first_crossing_inside_the_window_only(self):
        z = np.zeros(75)
        z[20:] = 1.0                                          # strong from 11:00, but calls start at 11:45
        sig = mt.signal(closes_for(z), 25000.0, 13.0)
        self.assertEqual((sig["s"], sig["dir"], sig["side"]), (29, 1, "CE"))
        z = np.zeros(75)
        z[40] = -0.8
        z[41:] = -0.5
        sig = mt.signal(closes_for(z), 25000.0, 13.0)
        self.assertEqual((sig["s"], sig["dir"], sig["side"]), (40, -1, "PE"))
        self.assertAlmostEqual(sig["z"], -0.8, places=6)

    def test_no_signal(self):
        z = np.full(75, 0.74)
        z[54:] = 2.0                                          # after 13:45 does not count
        self.assertIsNone(mt.signal(closes_for(z), 25000.0, 13.0))
        self.assertIsNone(mt.signal(closes_for(np.ones(75)), 25000.0, float("nan")))

    def test_strike_nearest_the_open(self):
        self.assertEqual(mt.nearest_strike(25024.9), 25000.0)
        self.assertEqual(mt.nearest_strike(25025.0), 25050.0)
        z = np.zeros(75)
        z[29:] = 1.0
        sig = mt.signal(closes_for(z, open_=25012.0), 25012.0, 13.0)
        self.assertEqual(sig["strike"], 25000.0)
        self.assertGreater(sig["atm"], sig["strike"])         # an up move: the open's strike is in the money

    def test_pick_strike(self):
        self.assertEqual(mt.pick_strike(25000, 25150, [24950, 25000, 25050]), 25000)
        self.assertEqual(mt.pick_strike(25000, 25150, [25100, 25200]), 25100)          # nearest on the ATM side
        self.assertEqual(mt.pick_strike(25000, 24850, [24900, 25100]), 24900)
        self.assertIsNone(mt.pick_strike(25000, 25150, [24900, 25200]))

    def test_index_trades_pts(self):
        z = np.zeros(75)
        z[29:] = 1.0
        c = closes_for(z)
        C = pd.DataFrame([c], index=["2026-06-02"])
        T = mt.index_trades(C, pd.Series({"2026-06-02": 25000.0}), pd.Series({"2026-06-02": 13.0}), ["2026-06-02"])
        self.assertAlmostEqual(T.loc[0, "pts"], c[72] - c[29])


class TestData(unittest.TestCase):
    def test_load_index_filters_and_previous_vix(self):
        with tempfile.TemporaryDirectory() as t:
            db = Path(t) / "c.db"
            z = np.zeros(75)
            z[29:] = 1.0
            make_db(db, ["2026-06-01", "2026-06-02", "2026-06-03"], {"2026-05-29": 11.0, "2026-06-01": 12.0,
                                                                     "2026-06-02": 14.0},
                    lambda d: closes_for(z)[:60] if d == "2026-06-03" else closes_for(z))
            C, opens, vp = mt.load_index(db)
            self.assertEqual(list(C.index), ["2026-06-01", "2026-06-02"])           # 60 bars < 70: dropped
            self.assertEqual(vp.to_dict(), {"2026-06-01": 11.0, "2026-06-02": 12.0})  # previous session's close
            self.assertEqual(float(opens.loc["2026-06-01"]), 25000.0)

    def test_breeze_trade_prices_and_charges(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            grid_n = len(ol.second_grid("2026-06-02"))
            ce = np.full(grid_n, 150.0)
            ce[mt.bar_close_sec(29):] = 160.0                  # bar of 11:45:00 closes at 160 -> entry price 160
            ce[mt.EXIT_SEC - 1:] = 190.0                        # bar of 15:19:59 -> exit price 190
            write_breeze(root, "2026-06-02", {(25000, "CE"): ce, (25050, "CE"): 120.0, (25000, "PE"): 80.0})
            sig = {"s": 29, "dir": 1, "side": "CE", "strike": 25000.0, "atm": 25150.0}
            r = mt.breeze_trade("2026-06-02", sig, root)
            self.assertEqual((r["status"], r["strike"], r["expiry"]), ("ok", 25000.0, "2026-06-09"))
            self.assertEqual((r["p_in"], r["p_out"]), (160.0, 190.0))
            self.assertAlmostEqual(r["net"], (190.0 - 0.4) - (160.0 + 0.4) - float(ol.charges_per_unit(160.4, 189.6)))
            miss = mt.breeze_trade("2026-06-02", {**sig, "strike": 24900.0, "atm": 24950.0}, root)
            self.assertEqual(miss["status"], "no_option")

    def test_recorder_trade_real_quotes_and_kinds(self):
        with tempfile.TemporaryDirectory() as t:
            day = "2026-12-03"
            grid = ol.second_grid(day)
            z = np.zeros(75)
            z[29:] = -1.0
            c = closes_for(z)
            ix = np.repeat(c, 300)[:len(grid)]
            ix = np.r_[ix, np.full(len(grid) - len(ix), c[-1])]
            ix[:300] = 25000.0
            rows = []
            for i in range(0, len(grid), 1):
                ts = grid[i].strftime("%Y-%m-%dT%H:%M:%S")
                if i % 5 == 0 or i in (mt.bar_close_sec(29) - 1, mt.bar_close_sec(29) + 1, mt.EXIT_SEC):
                    rows.append((ts, "99926000", "IDX", "NIFTY", None, None, ix[i], None, None))
                if i in (mt.bar_close_sec(29) + 1, mt.EXIT_SEC):
                    ask = 170.0 if i < mt.EXIT_SEC else 200.0
                    rows.append((ts, "111", "PE", "P", 25000.0, "2026-12-08", ask - 0.3, ask - 0.3, ask))
                    rows.append((ts, "222", "PE", "P", 25000.0, "2026-12-03", 1.0, 1.0, 1.1))       # expires today
                    rows.append((ts, "333", "FUT", "F", None, "2026-12-29", 9e9, 9e9, 9e9))        # must be dropped
            df = pd.DataFrame(rows, columns=["ts", "token", "kind", "symbol", "strike", "expiry", "ltp", "best_bid",
                                             "best_ask"])
            p = Path(t) / f"{day}.csv.gz"
            df.to_csv(p, index=False)
            ix1, expiry, book = mt.read_recorder(p, day)
            self.assertEqual(expiry, "2026-12-08")
            self.assertEqual(set(book), {(25000.0, "PE")})
            r = mt.recorder_trade(day, ix1, expiry, book, 13.0)
            self.assertEqual((r["status"], r["side"], r["s"]), ("ok", "PE", 29))
            self.assertEqual((r["buy"], r["sell"]), (170.0, 199.7))
            self.assertAlmostEqual(r["net"], 199.7 - 170.0 - float(ol.charges_per_unit(170.0, 199.7)))


class TestVerdict(unittest.TestCase):
    def _v2(self, nets, days):
        T = pd.DataFrame({"day": days, "status": "ok", "net": nets, "entry_index": 25100.0, "strike": 25000.0, "dir": 1})
        return mt.v2_summary(T, sorted(set(days)), n_boot=300)

    def test_pass_strong_and_fail(self):
        days = [f"2026-06-{d:02d}" for d in range(1, 31)] + [f"2026-07-{d:02d}" for d in range(1, 11)]
        v1 = {"hit": 0.6}
        strong = self._v2([5.0] * 40, days)
        self.assertEqual(mt.verdict(v1, strong)[0], "STRONG_PASS")
        noisy = self._v2([60.0, -50.0] * 20, days)
        self.assertEqual(mt.verdict(v1, noisy)[0], "PASS")
        self.assertEqual(mt.verdict({"hit": 0.54}, strong)[0], "FAIL")
        neg_half = self._v2([5.0] * 20 + [-6.0] * 20, days)
        self.assertEqual(mt.verdict(v1, neg_half)[0], "FAIL")
        few = self._v2([5.0] * 29, days[:29])
        self.assertEqual(mt.verdict(v1, few)[0], "FAIL")
        self.assertFalse(mt.verdict(v1, few)[1]["v2_at_least_30_trades"])


class TestRun(unittest.TestCase):
    def test_validate_once_end_to_end(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            db = t / "c.db"
            days = ["2026-06-02", "2026-06-03"]
            z = np.zeros(75)
            z[29:] = 1.0
            make_db(db, days, {"2026-06-01": 13.0, "2026-06-02": 13.0}, lambda d: closes_for(z))
            for d in days:
                write_breeze(t / "breeze", d, {(25000, "CE"): 150.0})
            (t / "flow").mkdir()
            guard = t / "guard.json"
            guard.write_text("{}")
            rep = t / "rep" / "validation_report.json"
            r = mt.validate(report=rep, db=db, root=t / "breeze", flow_dir=t / "flow", n_boot=100, files=[guard])
            self.assertEqual(r["v1"]["trades"], 2)
            self.assertEqual(r["v2"]["trades"], 2)
            self.assertEqual(r["verdict"], "FAIL")                    # flat option price: costs only, and < 30 trades
            self.assertTrue(r["fingerprints_unchanged"])
            self.assertTrue(json.loads(rep.read_text(encoding="utf-8"))["protocol"].startswith(
                "docs/SCALP_RESEARCH.md Part AK"))
            with self.assertRaises(FileExistsError):
                mt.validate(report=rep, db=db, root=t / "breeze", flow_dir=t / "flow", n_boot=100, files=[guard])

    def test_refuses_in_market_hours(self):
        with mock.patch.object(mt, "_market_hours", return_value=True), \
                mock.patch.object(mt, "validate", side_effect=AssertionError("must not run")):
            self.assertEqual(mt.main(["x", "validate"]), 2)

    def test_fingerprints_skip_own_folder(self):
        with tempfile.TemporaryDirectory() as t:
            m = Path(t)
            (m / "other").mkdir()
            (m / "other" / "a.pkl").write_bytes(b"a")
            (m / "midday_trend").mkdir()
            (m / "midday_trend" / "validation_report.json").write_text("{}")
            self.assertEqual([p.name for p in mt.fingerprint_files(m)], ["a.pkl"])


class TestIsolation(unittest.TestCase):
    def test_nothing_imports_it(self):
        root = Path(mt.__file__).resolve().parent
        pat = re.compile(r"\bmidday_trend\b")
        users = [p.name for p in root.glob("*.py") if p.name != "midday_trend.py" and pat.search(p.read_text("utf-8"))]
        self.assertEqual(users, [])

    def test_read_only_db_and_no_futures(self):
        src = Path(mt.__file__).read_text(encoding="utf-8")
        self.assertIn("?mode=ro", src)
        self.assertIn('startswith(("CE_", "PE_"))', src)
        self.assertIn('KINDS = ("IDX", "CE", "PE")', src)
        self.assertNotRegex(src, r"\bday_memory\b")
        self.assertNotIn("to_pickle", src)


if __name__ == "__main__":
    unittest.main()
