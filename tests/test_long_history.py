"""LH-1 on made-up prices only."""
import unittest

import numpy as np
import pandas as pd

from ml_pipeline.research import long_history as lh


def day(c, L=2, vix=15.0):
    c = np.asarray(c, float)
    return {"c": c, "h": np.maximum.accumulate(c), "l": np.minimum.accumulate(c), "b": c * 2, "vix": vix, "L": L}


def walk_path(seed=1):
    return 10000 * np.exp(np.concatenate([[0], np.cumsum(np.random.default_rng(seed).normal(0, 3e-4, lh.NMIN))]))


class T(unittest.TestCase):
    def test_price_parity_and_known_value(self):
        c, p = lh.black(26010.0, 26000.0, 0.01, 1), lh.black(26010.0, 26000.0, 0.01, -1)
        self.assertAlmostEqual(c - p, 10.0, places=6)
        self.assertAlmostEqual(lh.black(100.0, 100.0, 0.2, 1), 7.9656, places=3)

    def test_flat_market_loses_and_level_does_not_matter(self):
        f, m = np.full(lh.NMIN + 1, 10000.0), np.array([60])
        self.assertLess(lh.nets(day(f), m, 20, 1, 0.25)[0][0], 0)
        x = walk_path()
        np.testing.assert_allclose(lh.nets(day(x), m, 20, 1, 0.25)[0], lh.nets(day(x * 2.5), m, 20, 1, 0.25)[0])

    def test_loss_limit(self):
        x = np.full(lh.NMIN + 1, 26000.0)
        x[65:] = 25800.0
        n, t = lh.nets(day(x), np.array([60]), 20, 1, 0.25, 1500)
        self.assertEqual(int(t[0]), 65)
        self.assertLess(n[0], -1500)
        self.assertEqual(int(lh.nets(day(x), np.array([60]), 20, -1, 0.25, 1500)[1][0]), 80)

    def test_no_future_in_inputs(self):
        x = walk_path()
        y = x.copy()
        y[151:] *= 1.02
        a, b = lh.day_table("2020-01-01", day(x)), lh.day_table("2020-01-01", day(y))
        k = a["m"] <= 150
        pd.testing.assert_frame_equal(a.loc[k, lh.FEATS], b.loc[k, lh.FEATS])
        self.assertFalse(np.allclose(a.loc[a["m"] == 150, "ce20"], b.loc[b["m"] == 150, "ce20"]))

    def test_mirror_is_the_upside_down_market(self):
        x = walk_path()
        a = lh.day_table("2020-01-01", day(x))
        z = 1e8 / x
        b = lh.day_table("2020-01-01", {**day(z), "h": 1e8 / np.minimum.accumulate(x), "l": 1e8 / np.maximum.accumulate(x),
                                        "b": 1e8 / (x * 2)})
        np.testing.assert_allclose(lh.mirror(a[lh.FEATS]).to_numpy(float), b[lh.FEATS].to_numpy(float), atol=1e-7)

    def test_play_one_at_a_time_and_four_a_day(self):
        t = pd.concat([lh.day_table(d, day(walk_path(i))) for i, d in enumerate(("2020-01-01", "2020-01-02"))], ignore_index=True)
        P = lh.play(t, np.ones(len(t), int), "20")
        self.assertEqual(P.groupby("day").size().tolist(), [4, 4])
        self.assertEqual(P["m"].tolist()[:4], [30, 50, 70, 90])

    def test_expiry_days(self):
        d = ["2020-01-06", "2020-01-07", "2020-01-08", "2020-01-10", "2020-01-13", "2020-01-14", "2020-01-15", "2020-01-16"]
        L = lh.days_to_expiry(d)                                        # Thursday 9 Jan is made a holiday
        self.assertEqual([L[x] for x in d], [2, 1, 0, 4, 3, 2, 1, 0])

    def test_rule1_buys_the_opposite_side(self):
        t = pd.DataFrame({"vix": [15, 15, 12, 15], "r5": [1.2, -1.2, 2, 0.9], "sp15": [1.4, 1.4, 2, 2]})
        self.assertEqual(lh.rule1_side(t).tolist(), [-1, 1, 0, 0])

    def test_planted_pattern_is_found_and_noise_is_not(self):
        def make(seed, plant):
            rng = np.random.default_rng(seed)
            r = rng.normal(0, 4.5e-4, lh.NMIN)
            if plant:
                for k in range(40, 340, 60):
                    s = rng.choice([-1, 1])
                    r[k:k + 5] += s * 12e-4
                    r[k + 5:k + 25] -= s * 5e-4
            return day(10000 * np.exp(np.concatenate([[0], np.cumsum(r)])))
        for plant in (True, False):
            t = pd.concat([lh.day_table(f"2020-{1 + i // 28:02d}-{1 + i % 28:02d}", make(i, plant)) for i in range(120)],
                          ignore_index=True)
            v = dict(kind="G", how="fade", w=5, size=1.5, speed=1.3, hold=20)
            a = lh.measure(lh.play(t, lh.grid_side(t, v), "20"))
            self.assertEqual(a["mean"] > 300 if plant else a["mean"] > 100, plant)

    def test_ridge_inputs_are_capped_and_the_model_predicts(self):
        t = pd.concat([lh.day_table(f"2020-01-{d:02d}", day(walk_path(d), L=d % 5, vix=12.0 + d)) for d in range(1, 6)], ignore_index=True)
        t.loc[0, ["vix", "sp15", "r5"]] = [80.0, 9.0, 50.0]
        Z = lh.expand(t[lh.FEATS])
        self.assertEqual((Z.shape[0], Z[0, 23], Z[0, 2]), (len(t), 3.0, 3.0))
        self.assertEqual(Z[0, 25], 40.0)
        self.assertTrue(np.isfinite(lh.fit(t, "R", 20)(t[lh.FEATS])).all())

    def test_verdict(self):
        P = pd.DataFrame({"day": [f"{y}-01-{d:02d}" for y in (2022, 2023, 2024) for d in range(1, 29)], "rs": 300.0,
                          "other": -400.0, "stress": 250.0})
        self.assertEqual(lh.verdict(P)["verdict"], "PASS")
        P.loc[P["day"] < "2023", "rs"] = -10.0
        self.assertEqual(lh.verdict(P)["verdict"], "FAIL")
        self.assertEqual(lh.verdict(P.head(10))["verdict"], "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
