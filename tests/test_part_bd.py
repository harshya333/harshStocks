"""Part BD code checks on SYNTHETIC data only (no real Part BD number is looked at before the pre-registered run)."""
import sqlite3
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ml_pipeline.research.part_bd_oi_wall import oi_wall as bd  # noqa: E402


def eod(rows):
    return pd.DataFrame(rows, columns=["expiry", "strike", "optionType", "oi", "underlying"])


class Walls(unittest.TestCase):
    def test_nearest_live_expiry_range_and_max_oi(self):
        r = eod([("2026-04-07", 25000, "CE", 900, 24500), ("2026-04-14", 25200, "CE", 5000, 24500),   # later expiry
                 ("2026-04-07", 26000, "CE", 9999, 24500),                                              # > 1,000 away
                 ("2026-04-07", 24800, "CE", 1200, 24500), ("2026-04-07", 24000, "PE", 3000, 24500),
                 ("2026-04-07", 24300, "PE", 100, 24500), ("2026-03-31", 24500, "CE", 99999, 24500)])   # expired
        w = bd.walls_from_eod(r, "2026-04-06")
        self.assertEqual((w["ce"], w["pe"], w["expiry"]), (24800.0, 24000.0, "2026-04-07"))

    def test_previous_day_never_reserved(self):
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE option_eod (date TEXT, expiry TEXT, strike REAL, optionType TEXT, oi REAL, underlying REAL)")
        for d in ("2026-03-31", "2026-04-01", "2026-04-02"):
            c.executemany("INSERT INTO option_eod VALUES (?,?,?,?,?,?)",
                          [(d, "2026-04-07", 24000, "CE", 10, 23900), (d, "2026-04-07", 23800, "PE", 10, 23900)])
        class Keep:                                        # the code closes its connection; keep the in-memory DB
            def __getattr__(self, k):
                return getattr(c, k)

            def close(self):
                pass
        with mock.patch.object(bd, "_ro", lambda: Keep()):
            w = bd.load_walls(["2026-04-01", "2026-04-02"])
        self.assertNotIn("2026-04-01", w)                  # its previous day 31 Mar is Reserve-B
        self.assertEqual(w["2026-04-02"]["prev_day"], "2026-04-01")


class StatesAndEvents(unittest.TestCase):
    def test_state_boundaries(self):
        self.assertEqual(bd.state_of(+1, 25030, 25000, 10)[0], "APPROACH")    # 3 ATR below the CE wall
        self.assertEqual(bd.state_of(+1, 25031, 25000, 10)[0], "FAR")
        self.assertEqual(bd.state_of(+1, 25000, 25000, 10)[0], "BREAK")       # at the wall = broken
        self.assertEqual(bd.state_of(+1, 24970, 25000, 10)[0], "BREAK")
        self.assertEqual(bd.state_of(-1, 24980, 25000, 10)[0], "APPROACH")    # DOWN burst, PE wall 2 ATR below
        self.assertEqual(bd.state_of(-1, 25010, 25000, 10)[0], "BREAK")

    @staticmethod
    def frame(path):
        ts = pd.date_range("2026-04-06 09:15", periods=len(path), freq="1min")
        g = pd.DataFrame({"open": path, "high": np.array(path) + 2, "low": np.array(path) - 2, "close": path}, index=ts)
        g["atr"] = (g["high"] - g["low"]).rolling(14, min_periods=5).mean()
        g["ema9"] = g["close"].ewm(span=9, adjust=False).mean()
        g["ema21"] = g["close"].ewm(span=21, adjust=False).mean()
        return g

    def test_trigger_dedup_and_signed_outcome(self):
        p = [25000.0] * 40 + [25005.0, 25010.0, 25020.0] + [25022.0] * 5 + [25005.0] * 40   # trigger 09:56 (+10 >= 2 x 4)
        ev = bd.day_events(self.frame(p), {"ce": 25020.0, "pe": 24000.0})
        self.assertEqual(len(ev), 1)                                         # 09:57 trigger of the same burst de-duplicated
        e = ev[0]
        self.assertEqual((e["d"], e["ts"][11:16], e["state"], e["x"]), (1, "09:56", "APPROACH", 2.5))
        self.assertEqual((e["out10"], e["out5"]), (-5.0, 12.0))             # 25010 -> 25005 (10:06), 25022 (10:01)
        self.assertEqual(bd.day_events(self.frame(p), {"ce": 25010.0, "pe": 24000.0})[0]["state"], "BREAK")

    def test_hypothesis_scoring(self):
        E = pd.DataFrame({"state": ["APPROACH"] * 3 + ["BREAK"] * 2, "out10": [-1.0, 0.0, 2.0, 3.0, -1.0]})
        self.assertAlmostEqual(bd.share(E, "APPROACH")[0], 2 / 3)          # FADE right when out <= 0
        self.assertAlmostEqual(bd.share(E, "BREAK")[0], 1 / 2)             # FOLLOW right when out > 0


class Guards(unittest.TestCase):
    def test_reserves(self):
        self.assertTrue(bd.is_reserved("2026-02-10") and bd.is_reserved("2026-10-01"))
        self.assertFalse(bd.is_reserved("2026-11-25") or bd.is_reserved("2026-04-01"))
        with self.assertRaises(AssertionError):
            bd.load_index(["2026-10-01"])

    def test_time_guard(self):
        with self.assertRaises(SystemExit):
            bd.run(datetime(2026, 12, 10, 15, 30))


if __name__ == "__main__":
    unittest.main()
