"""Tests for the NSE historical order/trade parser (Route 3 Phase 0, research only)."""
from datetime import datetime

import tempfile
import unittest
from pathlib import Path

from ml_pipeline.research.nse_tbt import nse_hist as h


def _order(ordno, jif, bs, act, price, qty, sym="NIFTY", strike=2585000, opt="CE", mkt="N", spread="*"):
    s = ("RM" + "FAOb" + f"{ordno:016d}" + f"{jif:014d}" + bs + act + sym.rjust(10, "b") + "OPTIDX" + "16DEC2026"
         + f"{strike:08d}" + opt + "0" * 8 + f"{qty:08d}" + f"{price:08d}" + "0" * 8 + mkt + "N" + "N" + spread + "0" + "3" + "Y")
    assert len(s) == 112
    return s


def _trade(tno, jif, price, qty, bord, sord, sym="NIFTY", strike=2585000, opt="CE"):
    s = ("RM" + "FAOb" + f"{tno:017d}" + f"{jif:014d}" + sym.rjust(10, "b") + "OPTIDX" + "16DEC2026" + f"{strike:08d}"
         + opt + f"{price:08d}" + f"{qty:08d}" + f"{bord:016d}" + "13" + f"{sord:016d}" + "02")
    assert len(s) == 124
    return s


class NseHistTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_jiffy_conversion_matches_spec_example(self):
        t = h.to_ist(91200611817221)                       # spec section 4: 05-02-2024 14:34:58.090 IST
        assert abs((t.replace(tzinfo=None) - datetime(2024, 2, 5, 14, 34, 58, 90000)).total_seconds()) < 0.001


    def test_layout_lengths(self):
        assert sum(w for _, w in h.ORDER_FULL) == 112 and sum(w for _, w in h.TRADE_FULL) == 124
        assert sum(w for _, w in h.ORDER_TRIM) == 91 and sum(w for _, w in h.TRADE_TRIM) == 103


    def test_ragged_file_rejected(self):
        p = self.tmp / "x_Orders.txt"
        p.write_text(_order(1, 10, "B", "1", 100, 1) + "\n" + "RM\n")
        with self.assertRaises(ValueError):
            h.read_fixed(p, "order")


    def _book(self, tmp_path, orders, trades):

        (tmp_path / "FAO_Orders_x.txt").write_text("\n".join(orders) + "\n")
        (tmp_path / "FAO_Trades_x.txt").write_text("\n".join(trades) + "\n")
        O, _ = h.read_fixed(tmp_path / "FAO_Orders_x.txt", "order")
        T, _ = h.read_fixed(tmp_path / "FAO_Trades_x.txt", "trade")
        return h.replay(O, T, h.contract_keys(O), h.contract_keys(T))


    def test_aggressor_is_later_order_and_book_never_crosses(self):
        J = 65536
        orders = [_order(1, 100 * J, "S", "1", 15000, 2),        # resting ask 150.00 x2
                  _order(2, 101 * J, "B", "1", 14900, 1),        # resting bid 149.00
                  _order(3, 102 * J, "B", "1", 15000, 1),        # buyer crosses -> BUY aggressor
                  _order(4, 103 * J, "S", "1", 14900, 1)]        # seller hits bid -> SELL aggressor
        trades = [_trade(1, 102 * J, 15000, 1, 3, 1), _trade(2, 103 * J, 14900, 1, 2, 4)]
        r = self._book(self.tmp, orders, trades)
        assert r["aggressor"] == {"BUY": 1, "SELL": 1}
        assert r["book_crossed_after_events"].get("crossed", 0) == 0
        assert r["trade_minus_aggressor_event_s"]["share_same_jiffy"] == 1.0
        assert r["events"].get("trade_order_missing", 0) == 0


    def test_cancel_and_modify_update_book(self):
        J = 65536
        orders = [_order(1, 100 * J, "S", "1", 15000, 2), _order(2, 101 * J, "B", "1", 14000, 1),
                  _order(2, 102 * J, "B", "4", 15100, 1),         # modify bid above ask -> would cross if not traded
                  _order(1, 103 * J, "S", "3", 15000, 2)]          # cancel the ask
        r = self._book(self.tmp, orders, [])
        assert r["events"]["modify"] == 1 and r["events"]["cancel"] == 1
        assert r["book_crossed_after_events"]["crossed"] == 1     # the untraded cross is detected
        assert r["live_orders_at_end"] == 1


    def test_spread_orders_skipped(self):
        J = 65536
        r = self._book(self.tmp, [_order(1, 100 * J, "S", "1", 200, 2, spread="2")], [])
        assert r["events"]["spread_order_events_skipped"] == 1 and r["live_orders_at_end"] == 0


if __name__ == "__main__":
    unittest.main()
