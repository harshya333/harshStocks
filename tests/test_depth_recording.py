"""Part S2: depth levels 2-5 are decoded, recorded in SEC_COLS order, and a file started by older code keeps its
own columns (rows never shift)."""
import csv
import gzip
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ml_pipeline import flow_recorder as fr
from ml_pipeline import tick_stream as ts


def snap_packet(bids, asks, token="47834"):
    b = bytearray(347)
    b[0] = ts.MODE_SNAP
    b[1] = 2
    b[2:2 + len(token)] = token.encode()
    struct.pack_into("<q", b, 27, 7)                    # seq
    struct.pack_into("<q", b, 35, 1_795_000_000_000)    # exchange ms
    struct.pack_into("<q", b, 43, 15000)                # ltp 150.00
    levels = [(1, q, int(px * 100), n) for px, q, n in bids] + [(0, q, int(px * 100), n) for px, q, n in asks]
    for i, (flag, q, px, n) in enumerate(levels[:10]):
        struct.pack_into("<HqqH", b, 147 + i * 20, flag, q, px, n)
    return bytes(b)


class Depth(unittest.TestCase):
    def test_parse_levels(self):
        bids = [(149.5, 650, 3), (150.0, 130, 1), (149.0, 975, 5), (148.5, 65, 1), (148.0, 1300, 7)]
        asks = [(150.6, 195, 2), (150.4, 260, 2), (151.0, 65, 1)]            # only 3 ask levels, unsorted
        d = ts.parse_packet(snap_packet(bids, asks))
        self.assertEqual((d["best_bid"], d["bid_qty1"], d["bid_orders1"]), (150.0, 130, 1))
        self.assertEqual((d["best_ask"], d["ask_qty1"]), (150.4, 260))
        self.assertEqual([d[f"bid_px{k}"] for k in range(2, 6)], [149.5, 149.0, 148.5, 148.0])
        self.assertEqual([d[f"bid_q{k}"] for k in range(2, 6)], [650, 975, 65, 1300])
        self.assertEqual([d[f"ask_px{k}"] for k in range(2, 6)], [150.6, 151.0, None, None])
        self.assertEqual(d["bid_qty5"], 130 + 650 + 975 + 65 + 1300)
        self.assertEqual(set(ts.DEPTH_FIELDS) - set(d), set())

    def test_cols_append_only(self):
        old = ("ts", "token", "kind", "symbol", "strike", "expiry", "ltp", "best_bid", "best_ask", "bid_qty1",
               "ask_qty1", "bid_orders1", "ask_orders1", "bid_qty5", "ask_qty5", "tot_buy_qty", "tot_sell_qty",
               "volume", "oi", "ltq", "exch_ts_ms", "recv_ms", "seq")
        self.assertEqual(fr.SEC_COLS[:len(old)], old)
        self.assertEqual(fr.SEC_COLS[len(old):], ts.DEPTH_FIELDS)

    def test_old_file_keeps_its_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cols = fr.SEC_COLS[:23]
            path = Path(tmp) / "2026-11-30.csv.gz"
            with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(old_cols)
            row = tuple(range(len(fr.SEC_COLS)))
            row = ("2026-11-30T10:00:00",) + row[1:]
            with mock.patch.object(fr, "SEC_DIR", Path(tmp)), \
                 mock.patch.object(fr, "_sec_path", lambda day: Path(tmp) / f"{day}.csv.gz"):
                fr._sec["buf"] = [row]
                fr._headers.clear()
                fr.flush_seconds()
                new_path = Path(tmp) / "2026-12-01.csv.gz"
                fr._sec["buf"] = [("2026-12-01T10:00:00",) + row[1:]]
                fr.flush_seconds()
            with gzip.open(path, "rt", newline="", encoding="utf-8") as f:
                lines = list(csv.reader(f))
            self.assertEqual(len(lines[1]), 23)
            self.assertEqual(lines[1][22], "22")                 # 'seq' stayed in its column
            with gzip.open(new_path, "rt", newline="", encoding="utf-8") as f:
                lines = list(csv.reader(f))
            self.assertEqual(tuple(lines[0]), fr.SEC_COLS)
            self.assertEqual(len(lines[1]), len(fr.SEC_COLS))


if __name__ == "__main__":
    unittest.main()
