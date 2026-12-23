"""Part BN code checks on synthetic data only (no history, no option prices)."""
import unittest

import numpy as np
import pandas as pd

from ml_pipeline.research.daily_direction import daily_buy as bn


class TestDailyDirection(unittest.TestCase):
    def test_trend_positions_need_200_closes_and_follow_the_average(self):
        c = pd.Series(np.r_[np.full(199, 100.0), 101.0, 99.0], index=[f"d{i:03d}" for i in range(201)])
        p = bn.trend_positions(c)
        self.assertTrue(p.iloc[:199].isna().all())
        self.assertEqual(p.iloc[199], 1.0)
        self.assertEqual(p.iloc[200], -1.0)

    def test_tom_days_skip_list_edges(self):
        days = pd.bdate_range("2024-01-15", "2024-03-29").strftime("%Y-%m-%d").tolist()
        t = bn.tom_days(days)
        self.assertEqual(t, {"2024-01-31", "2024-02-01", "2024-02-02", "2024-02-05", "2024-02-29",
                             "2024-03-01", "2024-03-04", "2024-03-05"})

    def test_directional_returns_use_the_previous_close_decision(self):
        idx = pd.bdate_range("2024-01-01", periods=260).strftime("%Y-%m-%d")
        c = pd.Series(np.linspace(100, 126, 260), index=idx)
        tr = bn.directional_returns(c)["TREND"].dropna()
        self.assertEqual(tr.index[0], idx[200])
        self.assertTrue((tr > 0).all())

    def test_trade_net_uses_fills_and_dated_charges(self):
        buy, sell = 100.5, 109.5
        want = (sell - buy - float(bn.costs.charges_per_unit(buy, sell, "2026-06-01", 65))) * 65
        self.assertAlmostEqual(bn.trade_net(100.0, 110.0, "2026-06-01", 0.5), want, places=6)
        self.assertLess(bn.trade_net(100.0, 110.0, "2026-06-01", 0.5), 9.0 * 65)

    def test_pick_expiry_needs_ten_days_after_exit(self):
        self.assertEqual(bn.pick_expiry(["2026-12-15", "2026-12-22", "2026-12-29"], "2026-12-11"), "2026-12-22")
        self.assertIsNone(bn.pick_expiry(["2026-12-15"], "2026-12-11"))

    def test_block_boot_p(self):
        up = 0.01 + np.random.default_rng(1).normal(0, 0.001, 100)
        self.assertLess(bn.block_boot_p(up), 0.01)
        self.assertGreater(bn.block_boot_p(np.full(100, -0.01)), 0.99)


if __name__ == "__main__":
    unittest.main()
