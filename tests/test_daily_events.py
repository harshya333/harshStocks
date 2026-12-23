"""Part BO code checks on synthetic data only (no history, no option prices)."""
import unittest

import numpy as np
import pandas as pd

from ml_pipeline.research.daily_direction import daily_events as bo


def _series(rets, start="2024-01-01"):
    idx = pd.bdate_range(start, periods=len(rets) + 1).strftime("%Y-%m-%d")
    return pd.Series(100 * np.cumprod(np.r_[1.0, 1 + np.asarray(rets, float)]), index=idx)


class TestDailyEvents(unittest.TestCase):
    def test_drop_needs_a_move_beyond_1_5_sd_of_the_previous_20(self):
        c = _series([0.005, -0.005] * 12 + [-0.03, -0.004])
        drop = bo.signal_days(c)["DROP"]
        self.assertEqual(drop, {c.index[25]})

    def test_streak_starts_at_the_fourth_down_close(self):
        c = _series([0.01, -0.01, -0.01, -0.01, 0.01, -0.01, -0.01, -0.01, -0.01, -0.01, 0.01])
        self.assertEqual(bo.signal_days(c)["STREAK"], {c.index[9], c.index[10]})

    def test_preholiday_entry_is_two_closes_before_the_holiday(self):
        cal = [d for d in pd.bdate_range("2024-03-18", "2024-04-05").strftime("%Y-%m-%d")
               if d not in ("2024-03-25", "2024-03-29")]
        c = pd.Series(np.linspace(100, 110, len(cal)), index=cal)
        self.assertEqual(bo.signal_days(c)["PREHOL"], {"2024-03-21", "2024-03-27"})

    def test_next_day_returns_are_indexed_by_the_entry_day(self):
        c = _series([0.01, -0.01, -0.01, -0.01, -0.01, 0.02])
        r = bo.next_day_returns(c)["STREAK"]
        self.assertEqual(list(r.index), [c.index[5]])
        self.assertAlmostEqual(float(r.iloc[0]), 0.02, places=9)


if __name__ == "__main__":
    unittest.main()
