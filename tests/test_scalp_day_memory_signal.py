"""P2 Day memory practice signals (owner's request, 10 Dec 2026): the live engine shows Part AH's rule, imported
unchanged, as PAPER practice signals. The calls must be exactly Part AH's calls, made causally. Synthetic only."""
import unittest
from datetime import datetime
from unittest import mock

import numpy as np

from ml_pipeline import day_memory as dm
from ml_pipeline import scalp_engine as se

N = se.DM_GRID_N


def path() -> np.ndarray:
    """Flat at 25,000, then every 400 s from 09:21 an UP push of +20 in 40 s that goes on another +20 (so the
    memory says FOLLOW from the 4th push), then one DOWN push that comes back."""
    x = np.full(N, 25000.0)
    lvl = 25000.0
    for k in range(6):
        a = 360 + 400 * k
        x[a:a + 40] = lvl + np.linspace(0, 20, 40)
        x[a + 40:a + 80] = lvl + 20 + np.linspace(0, 20, 40)
        lvl += 40
        x[a + 80:] = lvl
    b = 360 + 400 * 6
    x[b:b + 40] = lvl - np.linspace(0, 20, 40)
    x[b + 40:] = lvl - 20 + np.minimum(np.arange(N - b - 40), 30)
    return x


class TestDayMemorySignal(unittest.TestCase):
    def tearDown(self):
        # the step test fills the engine's shared index grid; clear it so later tests do not inherit a synthetic day
        se._dm.update(day=None, x=None, acted=set(), last_eval=-10, last=None)

    def test_calls_equal_part_ah_and_are_causal(self):
        x = path()
        full = dm.day_events(x)
        expected = {int(r.i): int(r.call) for r in full.itertuples() if r.call != 0}
        self.assertTrue(expected, "the synthetic day must produce at least one Part AH call")
        acted, got = set(), {}
        for s in range(0, 6000):
            for c in se.dm_new_calls(x, s, acted):
                acted.add(c["i"])
                got[c["i"]] = c["call"]
                self.assertLessEqual(c["i"], s)            # never a call about a push that has not happened
        self.assertEqual(got, expected)

    def test_follow_after_pushes_that_went_on(self):
        x = path()
        calls = se.dm_new_calls(x, 5999, set(), max_age_s=10 ** 6)
        ups = [c for c in calls if c["dir"] == 1]
        self.assertTrue(ups and all(c["state"] == "follow" and c["call"] == 1 for c in ups))

    def test_old_pushes_are_not_acted_on(self):
        x = path()
        self.assertEqual(se.dm_new_calls(x, 5999, set()), [])   # the last call is far more than 10 s old

    def test_future_values_are_ignored(self):
        x = path()
        y = x.copy()
        y[3000:] = 0.0                                         # garbage after second 2,999
        self.assertEqual(se.dm_new_calls(x, 2999, set(), max_age_s=10 ** 6),
                         se.dm_new_calls(y, 2999, set(), max_age_s=10 ** 6))

    def test_p2_is_switched_off_and_kept_for_the_record(self):
        self.assertNotIn("P2", se.PRACTICE)                   # owner, 15 Dec 2026: "Yes, remove it"
        spec = se.RETIRED_PRACTICE["P2"]
        self.assertEqual(spec["trigger"], "day_memory")
        self.assertIn("NOT VALIDATED", spec["evidence"])
        self.assertEqual((spec["target_pts"], spec["stop_pts"], spec["hold_min"]), (20.0, 7.5, 5))
        self.assertEqual(se.PRACTICE["P1"]["direction"], "UNCERTAIN")   # P1 stays a movement alert

    def test_step_does_nothing_while_p2_is_off(self):
        no = AssertionError("P2 is off: it must not read the stream or open a trade")
        with mock.patch.object(se, "_stream", side_effect=no), mock.patch.object(se, "open_paper", side_effect=no):
            self.assertIsNone(se.p2_step(datetime(2026, 12, 16, 10, 0)))

    def test_step_opens_practice_trade_on_a_fresh_call(self):
        """Mechanism check of the retired rule, switched back on only inside this test."""
        x = path()
        call_sec = next(int(r.i) for r in dm.day_events(x).itertuples() if r.call != 0)
        now = datetime(2026, 12, 10, 9, 15) + __import__("datetime").timedelta(seconds=call_sec + 1)
        se._dm.update(day=now.date().isoformat(), x=x.copy(), acted=set(), last_eval=-10, last=None)

        class FakeStream:
            def live_snapshot(self):
                return {"index": {"live": True, "ltp": float(x[call_sec + 1])}, "options": []}
        opened = []
        with mock.patch.dict(se.PRACTICE, {"P2": se.RETIRED_PRACTICE["P2"]}), \
                mock.patch.object(se, "_stream", return_value=FakeStream()), \
                mock.patch.object(se, "_rows", return_value=[]), \
                mock.patch.object(se, "_choose_contract", return_value={"token": "T1"}), \
                mock.patch.object(se, "p2_guard", return_value=None),                 mock.patch.object(se, "open_paper", side_effect=lambda *a, **k: opened.append((a, k)) or {"ok": True}):
            se.p2_step(now)
        self.assertEqual(len(opened), 1)
        a, k = opened[0]
        self.assertEqual((k["source"], k["strategy"]), ("PRACTICE", "P2"))
        self.assertIn("P2 FOLLOW", k["note"])


if __name__ == "__main__":
    unittest.main()
