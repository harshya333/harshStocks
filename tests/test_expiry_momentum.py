"""Part BM: entry/exit picking and index levels (synthetic data only)."""
import unittest
import pandas as pd
from ml_pipeline.research.expiry_momentum import close_momentum as cm


class ExpiryMomentumTest(unittest.TestCase):
    def test_idx_levels(self):
        idx = pd.DataFrame({"datetime": ["2025-01-16 09:15:00", "2025-01-16 14:59:00", "2025-01-16 15:24:00"],
                            "open": [23000, 23100, 23150], "close": [23010, 23105, 23160]})
        self.assertEqual(cm.idx_levels(idx), (23000.0, 23105.0, 23160.0))
        self.assertIsNone(cm.idx_levels(idx.iloc[:2]))

    def test_leg_net_uses_window_prices_and_costs(self):
        opt = pd.DataFrame({"datetime": ["2025-01-16 14:59:59", "2025-01-16 15:00:05", "2025-01-16 15:10:00",
                                         "2025-01-16 15:24:40", "2025-01-16 15:25:10"],
                            "close": [90.0, 100.0, 120.0, 110.0, 200.0]})
        v = cm.leg_net(opt, "2025-01-16")
        gross = (110.0 - 0.25 - (100.0 + 0.25)) * 65
        self.assertLess(v, gross)            # charges are subtracted
        self.assertGreater(v, gross - 120)   # and they are about Rs 60-70 a lot
        self.assertTrue(pd.isna(cm.leg_net(opt.iloc[[0, 2]], "2025-01-16")))   # no price in a window -> no trade


if __name__ == "__main__":
    unittest.main()
