import unittest

import numpy as np

from ml_pipeline.research.model_v2 import model_v2 as mv


class ModelV2HelpersTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(1)
        self.x = 26000 + np.cumsum(rng.normal(0, 1.5, mv.N))

    def _same_after_future_change(self, fn):
        s = 9000
        a = fn(self.x, s)
        y = self.x.copy()
        y[s + 1:] += 500
        self.assertEqual(a, fn(y, s))

    def test_helpers_are_causal(self):
        for fn in (lambda x, s: mv._chg(x, s, 300), lambda x, s: mv._path(x, s, 900),
                   lambda x, s: mv._er(x, s, 1800), lambda x, s: mv._rng(x, s, 900),
                   lambda x, s: mv.candle_inputs(x, s), lambda x, s: mv.fade_memory(x, s)):
            self._same_after_future_change(fn)

    def test_fade_memory_counts_snap_backs(self):
        x = np.full(mv.N, 26000.0)
        x[600:1500] = np.linspace(26000, 26100, 900)     # stretch up
        x[1500:2400] = np.linspace(26100, 26040, 900)    # 60-pt fall back toward the open
        x[2400:] = 26040
        n, share = mv.fade_memory(x, 2400 + 1200)
        self.assertGreaterEqual(n, 1)

    def test_er_straight_line_is_one(self):
        x = np.linspace(26000, 26300, mv.N)
        self.assertAlmostEqual(mv._er(x, 6000, 1800), 1.0, places=6)

    def test_feature_list_has_no_label(self):
        for bad in ("ce_net", "pe_net", "fut15", "day", "month", "i"):
            self.assertNotIn(bad, mv.FEATS)


if __name__ == "__main__":
    unittest.main()
