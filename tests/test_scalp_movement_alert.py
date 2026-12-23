"""P1 movement alert (owner's decision, 9 Dec 2026; docs/SCALP_RESEARCH.md Part AM): the detector is unchanged, its
direction is UNCERTAIN — NOT VALIDATED, and no BUY CE / BUY PE or paper trade is generated. Synthetic only."""
import unittest
from datetime import datetime, timedelta
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import scalp_engine as se
from ml_pipeline.scalp_research import r2_trigger

DAY = datetime(2026, 12, 10)


def bars(rise=10.0, n=33):
    """Flat 1-min bars from 10:00 (high - low = 2), then three bars rising `rise` points each."""
    ts = [DAY.replace(hour=10, minute=0) + timedelta(minutes=k) for k in range(n)]
    c = np.full(n, 25000.0)
    c[-3:] = 25000.0 + rise * np.arange(1, 4)
    return pd.DataFrame({"ts": pd.to_datetime(ts), "open": c, "high": c + 1, "low": c - 1, "close": c})


class FakeStream:
    def live_snapshot(self):
        return {"index": {"live": True}}


class TestMovementAlert(unittest.TestCase):
    def setUp(self):
        se._movement.update({"day": None, "count": 0, "last": None})
        se._last_eval_minute.update({"ts": None})
        se._last_signal.clear()

    def test_detector_itself_is_unchanged(self):
        b = bars()
        c = b["close"].to_numpy(float)
        atr = (b["high"] - b["low"]).rolling(14, min_periods=5).mean().to_numpy(float)
        e9 = b["close"].ewm(span=9, adjust=False).mean().to_numpy(float)
        e21 = b["close"].ewm(span=21, adjust=False).mean().to_numpy(float)
        self.assertEqual(r2_trigger(c, atr, e9, e21, None, None, len(c) - 1), "CE")
        self.assertEqual(se.PRACTICE["P1"]["trigger"], "r2")
        self.assertEqual(se.PRACTICE["P1"]["window"], ("09:30", "15:00"))
        self.assertEqual(se.PRACTICE["P1"]["direction"], "UNCERTAIN")
        self.assertEqual(se.DIRECTION_UNCERTAIN, "UNCERTAIN — NOT VALIDATED")

    def _step(self, b, now):
        with mock.patch.object(se, "_bars_today", return_value=b), \
                mock.patch.object(se, "_stream", return_value=FakeStream()), \
                mock.patch.object(se, "_rows", return_value=[]), \
                mock.patch.object(se, "_choose_contract", return_value={"token": "1"}), \
                mock.patch.object(se, "open_paper") as op:
            se.strategy_step(now)
        return op

    def test_trigger_records_alert_and_never_trades(self):
        b = bars()
        now = b["ts"].iloc[-1].to_pydatetime() + timedelta(minutes=1, seconds=2)
        op = self._step(b, now)
        op.assert_not_called()
        m = se.current_movement(now)
        self.assertIsNotNone(m)
        self.assertEqual((m["burst"], m["bar"], m["points"], m["atm"]), ("UP", "10:32", 30.0, 25050.0))
        self.assertEqual(m["direction"], "UNCERTAIN — NOT VALIDATED")
        self.assertEqual(se._movement["count"], 1)
        self.assertIsNone(se._last_signal["P1"]["side"])

    def test_down_burst_and_no_trigger(self):
        b = bars(rise=-10.0)
        now = b["ts"].iloc[-1].to_pydatetime() + timedelta(minutes=1, seconds=2)
        self.assertFalse(self._step(b, now).called)
        self.assertEqual(se.current_movement(now)["burst"], "DOWN")
        se._movement.update({"day": None, "count": 0, "last": None})
        se._last_eval_minute.update({"ts": None})
        flat = bars(rise=0.0)
        self._step(flat, now)
        self.assertIsNone(se.current_movement(now))

    def test_alert_expires_after_five_minutes_and_at_day_change(self):
        b = bars()
        now = b["ts"].iloc[-1].to_pydatetime() + timedelta(minutes=1, seconds=2)
        self._step(b, now)
        self.assertIsNotNone(se.current_movement(now + timedelta(seconds=250)))
        self.assertIsNone(se.current_movement(now + timedelta(seconds=310)))
        self.assertIsNone(se.current_movement(now + timedelta(days=1)))

    def test_signal_view_shows_movement_uncertain_without_buy(self):
        b = bars()
        now = b["ts"].iloc[-1].to_pydatetime() + timedelta(minutes=1, seconds=2)
        self._step(b, now)
        with mock.patch.object(se, "_now", return_value=now + timedelta(seconds=30)), \
                mock.patch.object(se, "_stream", return_value=None), \
                mock.patch.object(se, "market_overview", return_value={"live": True}), \
                mock.patch.object(se, "research_results", return_value={}), \
                mock.patch.object(se, "_rows", return_value=[]), \
                mock.patch.object(se, "positions", return_value=[]), \
                mock.patch.object(se, "trades", return_value=[]):
            v = se.signal_view()
        self.assertEqual(v["decision"], "MOVEMENT_UNCERTAIN")
        self.assertIsNone(v["signal"])
        self.assertIn("UNCERTAIN — NOT VALIDATED", v["reason"])
        self.assertIn("No BUY CE / BUY PE", v["reason"])
        self.assertEqual(v["movement"]["burst"], "UP")
        self.assertEqual(v["practice"]["direction"], "UNCERTAIN — NOT VALIDATED")
        self.assertEqual(v["practice"]["alerts_today"], 1)

    def test_no_alert_means_no_trade(self):
        now = DAY.replace(hour=11)
        with mock.patch.object(se, "_now", return_value=now), \
                mock.patch.object(se, "_stream", return_value=None), \
                mock.patch.object(se, "market_overview", return_value={"live": True}), \
                mock.patch.object(se, "research_results", return_value={}), \
                mock.patch.object(se, "_rows", return_value=[]), \
                mock.patch.object(se, "positions", return_value=[]), \
                mock.patch.object(se, "trades", return_value=[]):
            v = se.signal_view()
        self.assertEqual(v["decision"], "NO_TRADE")
        self.assertIn("no BUY is generated", v["reason"])
        self.assertIsNone(v["movement"])


if __name__ == "__main__":
    unittest.main()
