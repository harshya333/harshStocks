"""0DTE-R2 checks on made-up numbers only (no price of the 19 new days is read)."""
import unittest

import numpy as np
import pandas as pd

from ml_pipeline.research import zero_dte_scalp1 as r1
from ml_pipeline.research import zero_dte_scalp2 as z


def made(edge, seed=0, per_day=1, days=z.DAYS):
    rng = np.random.default_rng(seed)
    e = rng.normal(0, 15, len(days) * per_day)
    return pd.DataFrame({"day": np.repeat(days, per_day), "net": e + edge - 1.5, "other": -e - edge - 1.5,
                         "stress": e + edge - 1.8})


class T(unittest.TestCase):
    def test_days(self):
        self.assertEqual(len(z.DAYS), 19)
        self.assertEqual(sorted(z.DAYS), list(z.DAYS))
        self.assertTrue(all("2026-05-14" <= d < "2026-09-22" for d in z.DAYS))

    def test_rule_is_the_r1_rule(self):
        self.assertEqual(r1.name(z.RULE), "FADE-5m-FAST-hold20")

    def test_luck_p(self):
        t = pd.DataFrame({"day": ["a", "b", "c"], "net": [3., 2., 1.], "other": [-3., -2., -1.]})
        self.assertAlmostEqual(z.luck_p(t), 1 / 8)

    def test_pass_fail_inconclusive(self):
        self.assertEqual(z.verdict(made(25))["verdict"], "PASS")
        self.assertEqual(z.verdict(made(-25))["verdict"], "FAIL")
        self.assertEqual(z.verdict(made(25, days=z.DAYS[3:17]))["verdict"], "INCONCLUSIVE")
        self.assertEqual(z.verdict(pd.DataFrame())["verdict"], "INCONCLUSIVE")

    def test_no_edge_rarely_passes(self):
        got = [z.verdict(made(0, s))["verdict"] for s in range(20)]
        self.assertLessEqual(got.count("PASS"), 4)

    def test_index_fill(self):
        px = np.arange(376.) + 25000
        a = px.copy()
        a[:170] = np.nan
        np.testing.assert_array_equal(z.fill_index(a, px), px)
        np.testing.assert_array_equal(z.fill_index(a, px + 5), a)           # disagrees with the DB: not used
        np.testing.assert_array_equal(z.fill_index(a, None), a)


if __name__ == "__main__":
    unittest.main()
