"""Part X (moment-start) on synthetic data only: labels, new features, signal rule, threshold, halves, pass rules,
and that the module never points at the order-flow test's folders."""
import unittest
from datetime import datetime

import numpy as np
import pandas as pd

from ml_pipeline import moment_start as ms
from ml_pipeline import orderflow_features as of


def _path(n=2000, base=25000.0):
    return np.full(n, base)


class Labels(unittest.TestCase):
    def test_up_hit_before_stop(self):
        ix = _path()
        ix[110:] = 25041.0                       # +41 at 110 s; reference = ix[101] = 25000
        L = ms.move_labels(ix, np.array([100]))
        self.assertEqual(L["up"][0], 1)
        self.assertEqual(L["dn"][0], 0)
        self.assertEqual(L["move"][0], 1)
        self.assertEqual(L["pts_up"][0], 40.0)

    def test_stop_first_is_not_a_move(self):
        ix = _path()
        ix[105:] = 24984.0                       # −16 first
        ix[150:] = 25100.0                       # then +100
        L = ms.move_labels(ix, np.array([100]))
        self.assertEqual(L["up"][0], 0)
        self.assertEqual(L["pts_up"][0], -15.0)

    def test_down_move(self):
        ix = _path()
        ix[200:] = 24955.0
        L = ms.move_labels(ix, np.array([100]))
        self.assertEqual(L["dn"][0], 1)
        self.assertEqual(L["up"][0], 0)

    def test_reference_is_one_second_later(self):
        ix = _path()
        ix[101:] = 25041.0                       # jump already in the reference price → no further 40 points
        L = ms.move_labels(ix, np.array([100]))
        self.assertEqual(L["up"][0], 0)

    def test_horizon_is_300_s(self):
        ix = _path()
        ix[101 + 301:] = 25050.0                 # after the 300-s path
        self.assertEqual(ms.move_labels(ix, np.array([100]))["up"][0], 0)
        ix = _path()
        ix[101 + 300:] = 25050.0                 # last second of the path
        self.assertEqual(ms.move_labels(ix, np.array([100]))["up"][0], 1)

    def test_timeout_points(self):
        ix = _path()
        ix[300:] = 25010.0
        L = ms.move_labels(ix, np.array([100]))
        self.assertAlmostEqual(L["pts_up"][0], 10.0)
        self.assertAlmostEqual(L["pts_dn"][0], -10.0)

    def test_gap_gives_nan(self):
        ix = _path()
        ix[250] = np.nan
        L = ms.move_labels(ix, np.array([100]))
        self.assertTrue(np.isnan(L["up"][0]) and np.isnan(L["move"][0]))

    def test_end_of_day_gives_nan(self):
        ix = _path(400)
        self.assertTrue(np.isnan(ms.move_labels(ix, np.array([200]))["up"][0]))

    def test_earliness(self):
        ix = _path()
        ix[0:100] = np.linspace(24980, 25000, 100)   # 20 points already done from the low of the last 300 s
        ix[100] = 25000.0
        ix[150:] = 25080.0                            # move ends at 25080
        L = ms.move_labels(ix, np.array([100]))
        self.assertEqual(L["up"][0], 1)
        self.assertAlmostEqual(L["early_up"][0], 20 / 100)


class NewFeatures(unittest.TestCase):
    def test_values(self):
        n = 1200
        ix = 25000 + np.arange(n, dtype=float) * 0.1
        ix[600] = 24000.0
        fv = np.arange(n, dtype=float) * 10
        F = ms.new_features(ix, fv)
        self.assertAlmostEqual(F["i_r120"][500], 12.0)
        self.assertAlmostEqual(F["i_r900"][1000], 90.0)
        self.assertTrue(np.isnan(F["i_r900"][800]))
        self.assertAlmostEqual(F["d_lo"][700], ix[700] - 24000.0)
        self.assertAlmostEqual(F["d_hi"][700], 0.0)                # rising series: at its high
        self.assertAlmostEqual(F["d_hi"][600], ix[599] - 24000.0)  # the dip is below the running high
        self.assertAlmostEqual(F["f_vol60_rel"][1000], 1.0)
        self.assertEqual(set(F), set(ms.NEW_FEATURES))
        self.assertEqual(len(ms.FEATURES), 80)


def _session(day, n=4000, seed=0):
    rng = np.random.default_rng(seed)
    i = np.arange(n) * 5 + 300
    up = rng.integers(0, 2, n).astype(float)
    return pd.DataFrame({"day": day, "t": [f"t{k}" for k in range(n)], "i": i, "up": up, "dn": 1 - up,
                         "pts_up": np.where(up == 1, 40.0, -15.0), "pts_dn": np.where(up == 0, 40.0, -15.0),
                         "early_up": 0.2, "early_dn": 0.3})


class SignalRule(unittest.TestCase):
    def test_spacing_and_cap(self):
        D = _session("d1", 400)
        p = np.full(len(D), 0.9)
        S = ms.signals(D, p, np.zeros(len(D)), 0.5)
        self.assertEqual(len(S), ms.MAX_SIGNALS)
        self.assertTrue((np.diff(S["i"].to_numpy()) >= ms.SPACING_S).all())
        self.assertTrue((S["side"] == "CE").all())

    def test_side_and_label(self):
        D = _session("d1", 10)
        pu, pd_ = np.zeros(10), np.zeros(10)
        pd_[3] = 0.8
        S = ms.signals(D, pu, pd_, 0.5)
        self.assertEqual(list(S["side"]), ["PE"])
        self.assertEqual(S["y"].iloc[0], int(D["dn"].iloc[3]))

    def test_below_threshold_none(self):
        D = _session("d1", 50)
        self.assertEqual(len(ms.signals(D, np.full(50, 0.4), np.zeros(50), 0.5)), 0)

    def test_threshold_targets_four_a_day(self):
        rng = np.random.default_rng(1)
        oof = {}
        for k in range(6):
            D = _session(f"d{k}", 4000, k)
            oof[f"d{k}"] = (D, rng.random(len(D)), rng.random(len(D)) * 0.5)
        t = ms.choose_threshold(oof)
        per_day = [len(ms.signals(D, pu, pd_, t)) for D, pu, pd_ in oof.values()]
        self.assertAlmostEqual(np.mean(per_day), 4.0, delta=0.5)


class PassRules(unittest.TestCase):
    def test_halves(self):
        self.assertEqual(ms.halves(list("abcde")), (list("abc"), list("de")))
        self.assertEqual(ms.halves(list("abcd")), (list("ab"), list("cd")))

    def _S(self, days, wins_per_day, n_per_day=4):
        rows = []
        for d, w in zip(days, wins_per_day):
            for k in range(n_per_day):
                rows.append({"day": d, "t": "x", "i": k * 400, "side": "CE", "p": 0.9, "y": int(k < w),
                             "pts": 40.0 if k < w else -15.0, "early": 0.2})
        return pd.DataFrame(rows)

    def test_pass(self):
        days = [f"d{k:02d}" for k in range(10)]
        r = ms.evaluate(self._S(days, [2] * 10), days, True)      # 50 %, 40 signals
        self.assertTrue(r["pass"])

    def test_too_few_signals(self):
        days = [f"d{k:02d}" for k in range(10)]
        r = ms.evaluate(self._S(days, [2] * 10, 2)[lambda x: x.day < "d07"], days, True)
        self.assertFalse(r["verdict_possible"])
        self.assertFalse(r["pass"])

    def test_one_half_fails(self):
        days = [f"d{k:02d}" for k in range(10)]
        r = ms.evaluate(self._S(days, [4] * 5 + [1] * 5), days, True)  # overall 62.5 %, newer half 25 %
        self.assertFalse(r["pass"])


class Isolation(unittest.TestCase):
    def test_paths(self):
        for p in (ms.DATA_DIR, ms.OUT_DIR, ms.REPORT, ms.CACHE):
            self.assertNotIn(of.FEAT_DIR.resolve(), [p.resolve(), *p.resolve().parents])
            self.assertNotIn(of.FLOW_DIR.resolve(), [p.resolve(), *p.resolve().parents])
        self.assertNotEqual(ms.REPORT.resolve(), of.REPORT.resolve())

    def test_market_hours_guard(self):
        self.assertTrue(ms._market_hours(datetime(2026, 12, 7, 10, 0)))       # Monday 10:00
        self.assertFalse(ms._market_hours(datetime(2026, 12, 7, 15, 50)))
        self.assertFalse(ms._market_hours(datetime(2026, 12, 6, 10, 0)))      # Sunday


if __name__ == "__main__":
    unittest.main()
