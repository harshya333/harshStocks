"""LH-2 on made-up prices only."""
import unittest

import numpy as np
import pandas as pd

from ml_pipeline.research import daily_trade as dt
from ml_pipeline.research import long_history as lh
from tests.test_long_history import day, walk_path


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = pd.concat([lh.day_table(f"2022-01-{d:02d}", day(walk_path(d))) for d in range(1, 9)], ignore_index=True)

    def test_same_trades_as_the_tested_player(self):
        for v in (dt.A[5], dt.A[40], dt.A[201]):
            s = dt.side_of(self.t, v)
            pd.testing.assert_frame_equal(dt.play(self.t, s, v["hold"], 4), lh.play(self.t, s, str(v["hold"])), check_dtype=False)

    def test_versions_and_clock_rules(self):
        self.assertEqual((len(dt.A), len(dt.B), len(dt.C)), (288, 160, 4))
        P = dt.play(self.t, dt.side_of(self.t, dt.B[0]), 10, 1)
        self.assertEqual((len(P), set(P["m"])), (8, {45}))
        self.assertEqual((min(v["at"] for v in dt.B), max(v["at"] for v in dt.B)), (45, 315))

    def test_family_luck(self):
        days, rng = [f"d{i:03d}" for i in range(200)], np.random.default_rng(3)
        noise = [pd.DataFrame({"day": days, "rs": rng.normal(-60, 900, 200), "other": rng.normal(-60, 900, 200)}) for _ in range(60)]
        self.assertGreater(dt.family_p(noise, days, 1000)[0], 0.05)
        good = pd.DataFrame({"day": days, "rs": rng.normal(500, 900, 200), "other": rng.normal(-600, 900, 200)})
        self.assertLess(dt.family_p(noise + [good], days, 1000)[0], 0.01)

    def test_judge(self):
        a = {"mean": 150, "years": {"2022": [9, 1], "2023": [9, 1], "2024": [9, 1]}, "stress": 1, "less5": 1}
        self.assertTrue(dt.judge(a, 0.9))
        self.assertFalse(dt.judge(a, 0.5))
        self.assertFalse(dt.judge({**a, "less5": -1}, 0.9))


if __name__ == "__main__":
    unittest.main()
