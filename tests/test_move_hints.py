import unittest

import numpy as np
import pandas as pd

from ml_pipeline.research.move_hints import move_hints as mh


def flat_day(level=26000.0):
    x = np.full(mh.N, level)
    x += (np.arange(mh.N) % 2) * 0.05          # tiny wiggle so nothing looks frozen
    return x


def shadow(lean_by_sec):
    """lean_by_sec: function sec -> (pCE, pPE); rows every 5 s."""
    secs = np.arange(0, mh.N, 5, dtype=float)
    rows = {f"p_{m}_{s}": [] for m in mh.MODELS for s in ("CE", "PE")}
    for s in secs:
        ce, pe = lean_by_sec(s)
        for m in mh.MODELS:
            rows[f"p_{m}_CE"].append(ce)
            rows[f"p_{m}_PE"].append(pe)
    return pd.DataFrame(rows, index=secs)


class MoveHintsTest(unittest.TestCase):
    def test_mask_frozen(self):
        x = np.arange(300, dtype=float)
        x[100:160] = 5.0        # 60 identical seconds -> masked
        x[200:259] = 7.0        # 59 identical -> kept
        m = mh.mask_frozen(x)
        self.assertTrue(np.isnan(m[100:160]).all())
        self.assertTrue(np.isfinite(m[200:259]).all())
        self.assertTrue(np.isfinite(m[:100]).all())

    def test_ret15_alignment_and_big_moves(self):
        x = flat_day()
        # drop 50 points linearly over minutes 30..40 (seconds 1800..2400), stay down
        x[1800:2400] -= np.linspace(0, 50, 600)
        x[2400:] -= 50
        r = mh.ret15(mh.minute_values(x))
        moves = mh.big_moves(r)
        self.assertEqual(len(moves), 1)
        t = moves[0]
        self.assertTrue(r[t] <= -40)
        self.assertTrue(abs(t - 26) <= 5)
        # value used at minute t is from before minute t starts (no look-ahead into t)
        self.assertAlmostEqual(np.r_[np.nan, mh.minute_values(x)][t], mh.ffill(mh.mask_frozen(x))[60 * t - 1])

    def test_big_moves_spacing(self):
        r = np.full(400, 0.0)
        r[50], r[55], r[70], r[100] = -60, -45, 41, 39
        self.assertEqual(mh.big_moves(r), [50, 70])

    def test_lean_labels_and_min_pairs(self):
        P = shadow(lambda s: (0.2, 0.5) if s < 1800 else (0.5, 0.45))
        self.assertAlmostEqual(mh.lean_at(P, 25, "y20"), 0.3, places=6)
        self.assertEqual(mh.label(mh.lean_at(P, 25, "y20")), "PE")
        self.assertEqual(mh.label(mh.lean_at(P, 50, "y15")), "none")
        self.assertIsNone(mh.lean_at(P.iloc[:10], 25, "y20"))   # too few pairs
        self.assertEqual(mh.label(None), "missing")

    def test_lean_ignores_future(self):
        base = shadow(lambda s: (0.3, 0.3))
        later = shadow(lambda s: (0.3, 0.3) if s <= 1500 else (0.0, 0.9))
        self.assertEqual(mh.lean_at(base, 25, "y20"), mh.lean_at(later, 25, "y20"))

    def test_day_rows_verdict_and_false_alarm(self):
        x = flat_day()
        x[1800:2400] -= np.linspace(0, 50, 600)
        x[2400:] -= 50
        P = shadow(lambda s: (0.2, 0.5))      # PE lean all day
        moves, minutes = mh.day_rows("2026-01-01", x, P, {"y15": 0.59, "y20": 0.575})
        self.assertEqual(len(moves), 1)
        self.assertEqual(moves[0]["move_side"], "PE")
        self.assertEqual(moves[0]["y20"]["verdict"], "pointed right")
        fa = mh.false_alarm(pd.DataFrame(minutes))["y20"]
        q = fa["PE_lean"]
        self.assertEqual(q["minutes"], fa["base"]["minutes"])
        self.assertGreater(q["same_direction_move"], 0)
        self.assertEqual(q["opposite_move"], 0)
        self.assertLess(q["same_direction_share"], 0.2)   # PE lean all day -> mostly false alarms


    def test_shadow_without_model_output_is_skipped(self):
        import tempfile
        from pathlib import Path as _P
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            pd.DataFrame({"t": ["09:20:00"], "side_name": ["CE"], "atm_off": [0]}).to_pickle(_P(tmp) / "2026-01-01.pkl")
            with mock.patch.object(mh, "SHADOW_DIR", _P(tmp)):
                self.assertTrue(mh.shadow_atm("2026-01-01").empty)


if __name__ == "__main__":
    unittest.main()
