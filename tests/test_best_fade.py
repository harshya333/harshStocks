"""LH-4 on made-up prices only."""
import unittest

import numpy as np
import pandas as pd

from ml_pipeline.research import best_fade as bf
from ml_pipeline.research import long_history as lh
from ml_pipeline.research import move_reversal as mr
from ml_pipeline.research import zero_dte_scalp1 as r1
from tests.test_long_history import day, walk_path


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = pd.concat([lh.day_table(f"2022-01-{d:02d}", day(walk_path(d) ** 1.6 / 10000 ** 0.6)) for d in range(1, 20)], ignore_index=True)
        t["ce10x"] = t["pe10x"] = t["m"] + 10
        cls.t = t

    def test_family(self):
        self.assertEqual((len(bf.FAMILY), bf.MR1 in bf.FAMILY), (576, True))
        self.assertEqual(len(bf.neighbours(bf.MR1)), 5)

    def test_mr1_form_is_the_lh1_rule(self):
        a, b = bf.play(self.t, bf.side_of(self.t, bf.MR1), "lim"), lh.play(self.t, lh.rule1_side(self.t), "lim")
        self.assertGreater(len(b), 5)
        pd.testing.assert_frame_equal(a[b.columns], b, check_dtype=False)

    def test_filters(self):
        t = pd.DataFrame({"r5": [2, 2, -2, -2.0], "sp15": 2.0, "vix": [12, 14, 16, 16], "m": [100, 200, 100, 200], "L": 1,
                          "to_high": [0, 1, 0, 1.0], "to_low": [1, 0, 0, 1.0], "bn5": [1, -1, 1, -1.0]})
        g = lambda f: bf.side_of(t, {**bf.MR1, "filter": f}).tolist()
        self.assertEqual(g("none"), [-1, -1, 1, 1])
        self.assertEqual((g("vix13"), g("vix15")), ([0, -1, 1, 1], [0, 0, 1, 1]))
        self.assertEqual((g("extreme"), g("inside")), ([-1, 0, 1, 0], [0, -1, 0, 1]))
        self.assertEqual((g("bank_less"), g("bank_more")), ([0, -1, 1, 0], [-1, 0, 0, 1]))
        self.assertEqual((g("am"), g("pm")), ([-1, 0, 1, 0], [0, -1, 0, 1]))

    def test_real_trade_equals_the_tested_one(self):
        rng = np.random.default_rng(1)
        for _ in range(5):
            c = 100 + np.cumsum(rng.normal(0, 0.15, r1.N_SEC))
            o = {"close": c, "high": c + 0.1, "low": c - 0.1}
            for loss in (None, 1500.0):
                self.assertEqual(bf.real_trade(o, 5000, 1200, 0.25, loss), mr.trade(o, 5000, 0.25, loss))

    def test_luck(self):
        rng, days = np.random.default_rng(2), [f"2022-{i:03d}" for i in range(200)]
        noise = [pd.DataFrame({"day": days, "rs": rng.normal(-60, 900, 200), "other": rng.normal(-60, 900, 200)}) for _ in range(40)]
        self.assertGreater(bf.family_p(noise, max(x.rs.sum() for x in noise), 1000)[0], 0.02)
        self.assertLess(bf.family_p(noise, 200 * 400.0, 1000)[0], 0.01)


if __name__ == "__main__":
    unittest.main()
