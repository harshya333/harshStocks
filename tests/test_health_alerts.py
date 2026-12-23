"""Live health alert rules (pure function, no server needed)."""
import unittest
from datetime import datetime

from ml_pipeline.health_monitor import evaluate

MON_11 = datetime(2026, 11, 30, 11, 0, 0)
OK_STREAM = {"market_window": True, "running": True, "connected": True, "tick_age_s": 1.0, "last_error": None,
             "down_for_s": 0}
OK_REC = {"row_age_s": 1.0, "new_errors": 0}


def ev(now=MON_11, stream=None, rec=None, engine=None, backup=None, free_gb=100.0, grace=False):
    return evaluate(now, {**OK_STREAM, **(stream or {})}, {**OK_REC, **(rec or {})}, engine, backup, free_gb, grace)


class Rules(unittest.TestCase):
    def test_all_fine(self):
        self.assertEqual(ev(), {})

    def test_no_ticks_and_recording(self):
        a = ev(stream={"tick_age_s": 300}, rec={"row_age_s": 300})
        self.assertIn("NO_TICKS", a)
        self.assertIn("RECORDING_STALLED", a)
        self.assertNotIn("NO_TICKS", ev(stream={"tick_age_s": 60}))

    def test_stream_down_needs_90s(self):
        self.assertNotIn("STREAM_DOWN", ev(stream={"connected": False, "down_for_s": 30}))
        self.assertIn("STREAM_DOWN", ev(stream={"connected": False, "down_for_s": 120}))
        self.assertIn("STREAM_DOWN", ev(stream={"running": False}))

    def test_login(self):
        self.assertIn("LOGIN_FAILED", ev(stream={"last_error": "Angel One login failed"}))

    def test_quiet_outside_session_and_in_grace(self):
        bad = {"tick_age_s": None, "connected": False, "down_for_s": 999}
        self.assertEqual(ev(now=datetime(2026, 11, 29, 11, 0), stream=bad), {})          # Sunday
        self.assertEqual(ev(now=datetime(2026, 11, 30, 16, 0), stream=bad, rec={"row_age_s": None}), {})
        self.assertEqual(ev(stream={**bad, "market_window": False}), {})                # holiday
        self.assertEqual(ev(stream=bad, grace=True), {})                                # just woke up
        self.assertNotIn("NO_TICKS", ev(now=datetime(2026, 11, 30, 9, 17), stream={"tick_age_s": None}))

    def test_disk_and_backup_any_time(self):
        sun = datetime(2026, 11, 29, 11, 0)
        self.assertIn("DISK_LOW", ev(now=sun, free_gb=2.0))
        self.assertIn("BACKUP_FAILED", ev(now=sun, backup={"configured": True, "last_ok": False, "last_error": "x"}))
        self.assertIn("BACKUP_OLD", ev(now=sun, backup={"configured": True, "last_ok": True, "days_behind": 3}))
        self.assertEqual(ev(now=sun, backup={"configured": False, "last_ok": None}), {})

    def test_errors(self):
        self.assertIn("RECORDING_ERRORS", ev(rec={"new_errors": 2, "last_error": "disk"}))
        self.assertIn("ENGINE_ERRORS", ev(engine={"new_errors": 1, "last_error": "x"}))


if __name__ == "__main__":
    unittest.main()
