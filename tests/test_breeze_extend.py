"""Guard: the Breeze development extension never touches Reserve-B (SCALP_RESEARCH Part BA)."""
import sqlite3
import unittest
from datetime import date
from unittest import mock

from ml_pipeline import breeze_history as bh


class BreezeExtendTest(unittest.TestCase):
    def _db(self):
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE candles (symbol TEXT, timeframe TEXT, timestamp TEXT, low REAL, high REAL)")
        for d in ("2025-06-02", "2025-12-31", "2026-01-01", "2026-02-15", "2026-03-31", "2026-04-01", "2026-05-12",
                  "2026-05-13", "2025-05-30"):
            c.execute("INSERT INTO candles VALUES ('NIFTY','FIVE_MINUTE',?,1,2)", (d + " 09:15:00",))
        return c

    def test_extend_days_skip_reserve_b_and_stay_in_range(self):
        with mock.patch("ml_pipeline.db_manager.get_connection", self._db):
            days = [d.isoformat() for d in bh._extend_days()]
        self.assertEqual(days, ["2026-05-12", "2026-04-01", "2025-12-31", "2025-06-02"])

    def test_download_refuses_reserve_b(self):
        with mock.patch.object(bh, "connect", lambda: None):
            with self.assertRaises(AssertionError):
                bh.download(days=[date(2026, 2, 2)])

    def test_fut_not_planned(self):
        self.assertFalse(bh.INCLUDE_FUT)

    def test_history_days_in_range_and_outside_reserves(self):
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE option_eod (date TEXT)")
        for d in ("2024-07-05", "2024-07-08", "2025-01-15", "2025-05-30", "2025-06-02", "2026-02-02"):
            c.execute("INSERT INTO option_eod VALUES (?)", (d,))
        with mock.patch("ml_pipeline.db_manager.get_connection", lambda: c):
            days = [d.isoformat() for d in bh._history_days()]
        self.assertEqual(days, ["2025-05-30", "2025-01-15", "2024-07-08"])

    def test_day_without_candles_uses_one_index_call_and_stops_on_budget(self):
        import tempfile
        from pathlib import Path
        import pandas as pd
        d = date(2025, 1, 15)
        table = {d: [date(2025, 1, 16), date(2025, 1, 23)], "_registered": []}
        calls = []

        def empty_db():
            c = sqlite3.connect(":memory:")
            c.execute("CREATE TABLE candles (symbol TEXT, timeframe TEXT, timestamp TEXT, low REAL, high REAL)")
            return c

        def fake_fetch(b, inst, day, t0, t1, interval="1second"):
            calls.append((inst["name"], interval))
            return pd.DataFrame({"datetime": ["x"], "low": [23110.0], "high": [23290.0]}), "OK"
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("ml_pipeline.db_manager.get_connection", empty_db), \
                mock.patch("ml_pipeline.option_backtest.expiry_table", lambda: table), \
                mock.patch.object(bh, "OUT_DIR", Path(tmp)), mock.patch.object(bh, "fetch", fake_fetch):
            plan = bh._day_plan(d, b=object())
            self.assertEqual(plan["strikes"], [23050, 23350])    # 2024-25 day: one extra strike each side
            self.assertEqual(plan["expiry"], "2025-01-16")
            bh._day_plan(d, b=object())                        # cached: no second call
            self.assertEqual(calls, [("IDX", "1minute")])
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("ml_pipeline.db_manager.get_connection", empty_db), \
                mock.patch("ml_pipeline.option_backtest.expiry_table", lambda: table), \
                mock.patch.object(bh, "OUT_DIR", Path(tmp)), \
                mock.patch.object(bh, "fetch", lambda *a, **k: (None, "BUDGET")):
            self.assertEqual(bh._day_plan(d, b=object()), {"stop": "BUDGET"})


if __name__ == "__main__":
    unittest.main()
