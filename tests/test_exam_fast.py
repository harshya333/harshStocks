"""Short exam download on made-up prices (no Breeze call)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline.research import exam_fast as ef
from ml_pipeline.research import move_reversal as mr
from ml_pipeline.research import zero_dte_scalp1 as r1


def moving(at=100, jump=12.0):
    px = 25010 + np.cumsum(np.random.default_rng(1).normal(0, 0.5, 376))
    px[at - 4:] += np.minimum(np.arange(376 - at + 4) + 1, 5) * jump
    return px


class T(unittest.TestCase):
    def test_quiet_day_needs_nothing_and_a_sharp_move_is_covered(self):
        self.assertEqual(ef.windows(moving(jump=0), 14, 2), {})
        px, w = moving(), None
        w = ef.windows(px, 14, 2)
        size, speed = ef.index_state(px, 14, 2)
        for m in range(30, 336):
            if size[m] >= 0.7 and speed[m] >= 0.9:
                K = int(np.floor(px[m] / 50 + 0.5)) * 50
                self.assertTrue(any(a <= m * 60 - 7 and b >= m * 60 + 1263 for a, b in w[K]), m)
        self.assertGreaterEqual(size[100], 1)

    def test_pieces_cover_exactly_and_fit_one_call(self):
        w = [(0, 2500), (4000, 4000)]
        p = ef.pieces(w)
        self.assertEqual(sorted(x for a, b in p for x in range(a, b + 1)), list(range(2501)) + [4000])
        self.assertLessEqual(max(b - a + 1 for a, b in p), 1000)

    def test_stops_and_resumes_without_paying_twice(self):
        calls, tmp = [], Path(tempfile.mkdtemp())
        inst = [{"name": n, "pieces": [(0, 10), (20, 30)]} for n in ("CE_1_x", "PE_1_x")]

        def fetch(b, i, d, a, z):
            if len(calls) == b:
                return None, "BUDGET"
            calls.append((i["name"], a))
            return pd.DataFrame({"datetime": [f"{d} {a}"], "close": [1.0]}), "OK"
        with mock.patch.object(ef, "ROOT", tmp), mock.patch.object(ef, "exam_days", lambda: ["2025-01-02"]), \
                mock.patch.object(ef, "index_ok", lambda d: True), mock.patch.object(ef, "plan", lambda d: inst), \
                mock.patch.object(ef.bh, "fetch", fetch):
            self.assertIn("BUDGET", ef.download(3)["stopped"])
            self.assertFalse(ef.done("2025-01-02"))
            self.assertIsNone(ef.download(99)["stopped"])
            self.assertTrue(ef.done("2025-01-02"))
        self.assertEqual(calls, [("CE_1_x", "09:15:00"), ("CE_1_x", "09:15:20"), ("PE_1_x", "09:15:00"), ("PE_1_x", "09:15:00"),
                                 ("PE_1_x", "09:15:20")])

    def test_exam_refuses_when_signals_sit_at_the_filter(self):
        px = moving()
        F = np.repeat(px, 60)[:r1.N_SEC]
        book = {(K, s): {"close": np.maximum((F - K) * c, 0) + 60} for K in range(24800, 25300, 50) for s, c in (("CE", 1), ("PE", -1))}
        for o in book.values():                                       # the price of minute m is reached at its last second
            o["close"] = np.roll(o["close"], -60)
        R = pd.DataFrame({"day": "2025-01-02", "m": range(100, 110), "fast": 1.5})
        with mock.patch.object(mr, "load_index", lambda d: px), mock.patch.object(mr, "short_book", lambda d: book):
            with mock.patch.object(ef, "near_filter", lambda d, m: 0):
                self.assertIsNone(mr.check_short(R, ["2025-01-02"]))
            with mock.patch.object(ef, "near_filter", lambda d, m: 1):
                self.assertIn("filter", mr.check_short(R, ["2025-01-02"]))
            with mock.patch.object(mr, "load_index", lambda d: np.roll(px, 1)):
                self.assertIn("clocks", mr.check_short(R, ["2025-01-02"]))


if __name__ == "__main__":
    unittest.main()
