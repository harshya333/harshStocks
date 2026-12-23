"""fade_download checks: order, stopping and resuming, with every Breeze call replaced (no call is made)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ml_pipeline.research import fade_download as f


class T(unittest.TestCase):
    def go(self, left=(), z_stop=None, e_stop=None):
        log, tmp = [], Path(tempfile.mkdtemp())
        with mock.patch.object(f.z0, "run", lambda n: log.append("expiry") or {"stopped": z_stop}), \
                mock.patch.object(f, "expiry_left", lambda: list(left)), \
                mock.patch.object(f.r2, "FILL_FILE", tmp / "none"), \
                mock.patch.object(f.r2, "fetch_index", lambda: log.append("14 jul")), \
                mock.patch.object(f.bh, "connect", lambda: None), \
                mock.patch.object(f.ef, "download", lambda b: log.append("exam") or {"stopped": e_stop}):
            return f.run(), log

    def test_order(self):
        r, log = self.go()
        self.assertIsNone(r["stopped_in"])
        self.assertEqual((r["detail"], log), ("all done", ["exam", "expiry", "14 jul"]))

    def test_index_waits_for_expiry_days(self):
        r, log = self.go(left=["2026-05-19"], z_stop="BUDGET")
        self.assertEqual((r["stopped_in"], log), ("expiry days", ["exam", "expiry"]))

    def test_stops_at_the_cap(self):
        r, log = self.go(e_stop="BUDGET")
        self.assertEqual((r["stopped_in"], r["detail"], log), ("normal days", "BUDGET", ["exam"]))

    def test_real_day_list(self):
        n = [d.isoformat() for d in f.normal_days()]
        self.assertEqual((len(n), len(set(n))), (156, 156))
        self.assertTrue(all("2024-07-08" <= d <= "2025-05-30" for d in n))
        self.assertNotIn("2024-11-01", n)
        self.assertFalse(set(n) & set(f.z0.expiry_days()))


if __name__ == "__main__":
    unittest.main()
