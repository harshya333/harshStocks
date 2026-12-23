"""Tests for the raw message recorder (every Angel message, zero-cost own data)."""
import gzip
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import pandas as pd

from ml_pipeline import raw_recorder as rr


class RawRecorderTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(rr, "RAW_DIR", Path(self._td.name))
        self.p.start()
        self.t = mock.patch.object(rr, "_ensure_thread", lambda: None)
        self.t.start()
        rr._q.clear()

    def tearDown(self):
        self.p.stop()
        self.t.stop()
        rr._q.clear()
        self._td.cleanup()

    def test_session_filter(self):
        self.assertTrue(rr.in_session(datetime(2026, 12, 10, 9, 15).timestamp()))
        self.assertFalse(rr.in_session(datetime(2026, 12, 10, 15, 31).timestamp()))
        self.assertFalse(rr.in_session(datetime(2026, 12, 12, 10, 0).timestamp()))      # Saturday

    def test_every_message_kept_in_order(self):
        base = datetime(2026, 12, 10, 10, 0).timestamp()
        for i in range(5):                                   # 5 messages inside ONE second for one token
            rr.push({"exchange_type": 2, "token": "123", "seq": 100 + i, "exch_ts_ms": 1000, "ltp": 100 + i,
                     "ltq": 65, "volume": 1000 + 65 * i, "best_bid": 99.5, "bid_px2": 99.0}, now=base + i * 0.1)
        rr.push({"token": "x"}, now=datetime(2026, 12, 10, 8, 0).timestamp())          # pre-market: ignored
        self.assertEqual(rr.flush(), 5)
        df = pd.read_csv(Path(self._td.name) / "2026-12-10.csv.gz")
        self.assertEqual(list(df.columns), list(rr.RAW_COLS))
        self.assertEqual(df.seq.tolist(), [100, 101, 102, 103, 104])
        self.assertEqual(df.exch.iloc[0], 2)
        self.assertTrue((df.recv_ms.diff().dropna() > 0).all())

    def test_append_keeps_single_header(self):
        base = datetime(2026, 12, 10, 11, 0).timestamp()
        for k in range(2):
            rr.push({"token": "1", "ltp": 1.0}, now=base + k)
            rr.flush()
        with gzip.open(Path(self._td.name) / "2026-12-10.csv.gz", "rt") as f:
            lines = f.read().strip().splitlines()
        self.assertEqual(len(lines), 3)

    def test_push_never_raises(self):
        rr.push(None, now=datetime(2026, 12, 10, 10, 0).timestamp())                    # bad input is swallowed
        self.assertGreaterEqual(rr.status()["errors"], 1)


if __name__ == "__main__":
    unittest.main()
