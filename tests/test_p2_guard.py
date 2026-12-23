import unittest

import numpy as np

from ml_pipeline import scalp_engine as se


def wiggle(n, level=26000.0, amp=10.0, period=240):
    t = np.arange(n)
    return level + amp * np.sin(2 * np.pi * t / period)


class P2GuardTest(unittest.TestCase):
    def test_follow_blocked_in_chop(self):
        x = wiggle(6000)                       # sideways: big path, no net move
        c = {"i": 5000, "dir": 1, "state": "follow"}
        x[5000] = x[4999]                       # not a new high
        self.assertIn("sideways", se.p2_guard(x, c) or "")

    def test_fade_not_blocked_by_chop(self):
        x = wiggle(6000)
        c = {"i": 5000, "dir": -1, "state": "fade"}
        x[5000] = 26000.0
        self.assertIsNone(se.p2_guard(x, c))

    def test_follow_allowed_in_trend_inside_range(self):
        x = np.linspace(26000, 26200, 6000)
        x[1000:1100] = 26400                    # an earlier high above the push, outside the 30-min window
        c = {"i": 5000, "dir": 1, "state": "follow"}
        self.assertIsNone(se.p2_guard(x, c))

    def test_new_high_and_low_blocked(self):
        x = np.linspace(26000, 26200, 6000)
        self.assertIn("new day high", se.p2_guard(x, {"i": 5000, "dir": 1, "state": "fade"}) or "")
        y = np.linspace(26200, 26000, 6000)
        self.assertIn("new day low", se.p2_guard(y, {"i": 5000, "dir": -1, "state": "fade"}) or "")

    def test_guard_ignores_future(self):
        x = wiggle(6000)
        c = {"i": 5000, "dir": 1, "state": "follow"}
        x[5000] = x[4999]
        a = se.p2_guard(x, c)
        x[5001:] = 99999.0
        self.assertEqual(a, se.p2_guard(x, c))

    def test_step_logs_blocked_call_and_opens_nothing(self):
        from datetime import datetime, timedelta
        from unittest import mock
        from ml_pipeline import day_memory as dm
        from tests.test_scalp_day_memory_signal import path
        x = path()                               # synthetic staircase: the FOLLOW call is a push UP at a new high
        call_sec = next(int(r.i) for r in dm.day_events(x).itertuples() if r.call != 0)
        now = datetime(2026, 12, 10, 9, 15) + timedelta(seconds=call_sec + 1)
        se._dm.update(day=now.date().isoformat(), x=x.copy(), acted=set(), last_eval=-10, last=None)

        class FakeStream:
            def live_snapshot(self):
                return {"index": {"live": True, "ltp": float(x[call_sec + 1])}, "options": []}
        opened = []
        try:
            with mock.patch.dict(se.PRACTICE, {"P2": se.RETIRED_PRACTICE["P2"]}), \
                    mock.patch.object(se, "_stream", return_value=FakeStream()),                     mock.patch.object(se, "_rows", return_value=[]),                     mock.patch.object(se, "_choose_contract", return_value={"token": "T1"}),                     mock.patch.object(se, "open_paper", side_effect=lambda *a, **k: opened.append(k)):
                se.p2_step(now)
            self.assertEqual(opened, [])
            self.assertEqual(se._dm["last"]["how"], "BLOCKED")
        finally:
            se._dm.update(day=None, x=None, acted=set(), last_eval=-10, last=None)


if __name__ == "__main__":
    unittest.main()
