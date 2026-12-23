"""Fixes from the A5 execution audit (16 Dec 2026, docs/agent_reports/2026-12-16_A5_execution_qa.md). Synthetic only.
B1: a time exit that fell due during an outage is closed as TIME LATE, before stop / target can fire.
B2: a bar seen with a negative lag (PC clock behind exchange time) is re-checked, not skipped for good.
B3: practice totals use the dated charges of each row's close day."""
import unittest
from datetime import datetime, timedelta
from unittest import mock

from ml_pipeline import scalp_engine as se
from tests.test_scalp_movement_alert import FakeStream, bars

NOW = datetime(2026, 12, 15, 14, 52, 31)


class FakeConn:
    def execute(self, *a, **k):
        return self

    def commit(self):
        pass

    def close(self):
        pass


def trade(**kw):
    t = {"id": 7, "token": "1", "symbol": "NIFTY", "strike": 25000, "side": "CE", "expiry": "2026-12-22",
         "qty": 65, "entry_price": 100.0, "stop_price": 90.0, "target_price": 110.0, "source": "PRACTICE",
         "opened_at": "2026-12-15T14:10:00", "exit_by": "2026-12-15T14:18:00", "last_bid": 100.0}
    t.update(kw)
    return t


class TestLateTimeExit(unittest.TestCase):
    def _monitor(self, t, bid, now=NOW):
        q = {"fresh": True, "best_bid": bid}
        with mock.patch.object(se, "_rows", return_value=[t]), \
                mock.patch.object(se, "_live_quote", return_value=q), \
                mock.patch.object(se, "_stream", return_value=None), \
                mock.patch.object(se, "get_connection", return_value=FakeConn()), \
                mock.patch.object(se, "_close") as cl:
            se.monitor_step(now)
        return cl

    def test_overdue_trade_closes_as_late_time_exit_not_target(self):
        cl = self._monitor(trade(), bid=125.0)            # above the target: before the fix this was a TARGET
        cl.assert_called_once()
        reason = cl.call_args[0][2]
        self.assertTrue(reason.startswith("TIME LATE (14:18"), reason)
        self.assertIn("14:52:31", reason)

    def test_on_time_rules_unchanged(self):
        now = datetime(2026, 12, 15, 14, 18, 5)           # 5 s after exit_by: an ordinary time exit
        self.assertEqual(self._monitor(trade(), bid=101.0, now=now).call_args[0][2], "TIME (14:18)")
        before = datetime(2026, 12, 15, 14, 15, 0)
        self.assertEqual(self._monitor(trade(), bid=125.0, now=before).call_args[0][2], "TARGET")
        self.assertEqual(self._monitor(trade(), bid=85.0, now=before).call_args[0][2], "STOP")
        self.assertFalse(self._monitor(trade(exit_by=None), bid=100.0, now=before).called)


class TestBarLagRecheck(unittest.TestCase):
    def setUp(self):
        se._movement.update({"day": None, "count": 0, "last": None})
        se._last_eval_minute.update({"ts": None})
        se._last_signal.clear()

    def _step(self, b, now):
        with mock.patch.object(se, "_bars_today", return_value=b), \
                mock.patch.object(se, "_stream", return_value=FakeStream()), \
                mock.patch.object(se, "_rows", return_value=[]), \
                mock.patch.object(se, "_choose_contract", return_value={"token": "1"}), \
                mock.patch.object(se, "open_paper"):
            se.strategy_step(now)

    def test_negative_lag_is_rechecked_on_the_next_pass(self):
        b = bars()
        close = b["ts"].iloc[-1].to_pydatetime() + timedelta(minutes=1)
        self._step(b, close - timedelta(seconds=2))       # PC clock 2 s behind: bar looks not yet closed
        self.assertIsNone(se._last_eval_minute["ts"])
        self.assertIsNone(se.current_movement(close))
        self._step(b, close + timedelta(seconds=1))       # next pass: evaluated
        self.assertEqual(se._last_eval_minute["ts"], b["ts"].iloc[-1])
        self.assertEqual(se.current_movement(close + timedelta(seconds=1))["burst"], "UP")

    def test_old_bar_is_marked_and_skipped(self):
        b = bars()
        late = b["ts"].iloc[-1].to_pydatetime() + timedelta(minutes=2)
        self._step(b, late)
        self.assertEqual(se._last_eval_minute["ts"], b["ts"].iloc[-1])
        self.assertIsNone(se.current_movement(late))


class TestDatedPracticeTotals(unittest.TestCase):
    def test_practice_total_uses_dated_charges(self):
        rows = [{"strategy": "P1", "status": "CLOSED", "closed_at": "2026-12-01T10:20:00", "entry_price": 150.0,
                 "exit_price": 160.0, "qty": 65, "gross_rs": 650.0, "net_rs": 560.0, "exit_reason": "TARGET"},
                {"strategy": "P1", "status": "CLOSED", "closed_at": "2026-12-01T14:43:05", "entry_price": 150.0,
                 "exit_price": 140.0, "qty": 65, "gross_rs": -650.0, "net_rs": -730.0,
                 "exit_reason": "TIME LATE (14:18, no live quote until 14:43:05)"}]
        with mock.patch.object(se, "_rows", return_value=rows):
            st = se.practice_stats(datetime(2026, 12, 16, 10, 0))
        exp = sum(r["gross_rs"] - se.charges(r["entry_price"], r["exit_price"], 65, "2026-12-01")["total"]
                  for r in rows)
        self.assertAlmostEqual(st["all"]["net_rs"], round(exp, 2), places=2)
        self.assertEqual(st["all"]["net_rs_stored"], -170.0)
        self.assertEqual(st["all"]["late_exits"], 1)


if __name__ == "__main__":
    unittest.main()
