"""MR1 live paper signals: the live path must be the tested rule, fail closed, and never trade twice in a minute."""
import json
import math
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np

from ml_pipeline import fade_live as fl
from ml_pipeline import scalp_engine as se
from ml_pipeline.flow_recorder import SEC_COLS
from ml_pipeline.research import move_reversal as mr

DAY, EXP = "2027-01-06", "2027-01-12"
START = datetime.fromisoformat(f"{DAY}T09:15:00")


def fast_up(m=100, jump=60.0):
    px = np.full(376, np.nan)
    px[1:m + 1] = 26000.0
    px[m - 4:m + 1] = 26000.0 + jump * np.arange(1, 6) / 5
    return px


def bars(px, m):
    return [[f"{(START + timedelta(minutes=k - 1)).isoformat()}+05:30", 0, 0, 0, px[k], 0] for k in range(1, m + 1)]


def row(side, K, ltp, sec, expiry=EXP):
    r = dict.fromkeys(SEC_COLS)
    r.update(ts=(START + timedelta(seconds=sec)).isoformat(), token=side, kind=side, strike=float(K), expiry=expiry, ltp=ltp,
             exch_ts_ms=int((START + timedelta(seconds=sec)).timestamp() * 1000))
    return tuple(r[c] for c in SEC_COLS)


class Rule(unittest.TestCase):
    def test_up_buys_pe_down_buys_ce_slow_buys_nothing(self):
        K = 26050
        self.assertEqual(fl.decide(fast_up(), 100, 60.0, 50.0, 4)["side"], "PE")
        d = fl.decide(fast_up(jump=-60.0), 100, 50.0, 60.0, 4)
        self.assertEqual((d["side"], d["strike"]), ("CE", 25950))
        self.assertIsNone(fl.decide(fast_up(jump=3.0), 100, 60.0, 60.0, 4)["side"])
        self.assertEqual(fl.decide(fast_up(), 100, 60.0, 50.0, 4)["strike"], K)

    def test_nothing_after_the_minute_is_used_and_missing_data_is_no_trade(self):
        a, px = fl.decide(fast_up(), 100, 60.0, 50.0, 4), fast_up()
        px[101:] = 99999.0
        self.assertEqual(a, fl.decide(px, 100, 60.0, 50.0, 4))
        px[90] = np.nan
        self.assertIsNone(fl.decide(px, 100, 60.0, 50.0, 4)["side"])
        self.assertIsNone(fl.decide(fast_up(), 100, math.nan, 50.0, 4)["side"])


class Inputs(unittest.TestCase):
    def test_trading_days_to_expiry(self):
        self.assertEqual(fl.sessions_later(date(2026, 12, 23), date(2026, 12, 29)), 3)       # Christmas is closed
        self.assertEqual(fl.sessions_later(date(2026, 12, 29), date(2026, 12, 29)), 0)

    def test_vix_is_the_last_close_before_today_and_not_old(self):
        b = [["2027-01-04T00:00", 0, 0, 0, 12.0], ["2027-01-05T00:00", 0, 0, 0, 13.5], [f"{DAY}T00:00", 0, 0, 0, 20.0]]
        self.assertEqual(fl.pick_vix(b, DAY, "2027-01-05"), ("2027-01-05", 13.5))
        self.assertIsNone(fl.pick_vix(b[:1], DAY, "2027-01-05"))
        self.assertIsNone(fl.pick_vix([], DAY, "2027-01-05"))

    def test_option_price_is_before_the_minute_fresh_and_the_right_contract(self):
        end = int((START + timedelta(minutes=100)).timestamp() * 1000)
        R = [row("CE", 26050, 1.0, 5990), row("CE", 26050, 61.0, 5999), row("CE", 26050, 99.0, 6000),
             row("CE", 26050, 7.0, 5999, "2027-01-19"), row("CE", 26000, 8.0, 5999), row("PE", 26050, 50.0, 5993)]
        ce, pe = fl.option_prices(R, SEC_COLS, EXP, 26050, end)
        self.assertEqual(ce, 61.0)
        self.assertTrue(math.isnan(pe))                                                      # 7 s old: too old

    def test_minute_label(self):
        px = fl.minute_closes(DAY, bars(fast_up(), 100))
        self.assertTrue(np.array_equal(px, fast_up(), equal_nan=True))


class Step(unittest.TestCase):
    """A whole minute, with a real (temporary) trade table and made-up prices."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        db = Path(self.dir.name) / "t.db"
        conn = lambda: sqlite3.connect(db)
        self.px, self.ask, self.vix, self.sec = fast_up(), 50.5, 14.0, 6005
        self.reads = 0
        t = self

        def candles(token, interval, frm, to):
            if token == fl.VIX_TOKEN:
                return [["2027-01-05T00:00", 0, 0, 0, t.vix]]
            t.reads += 1
            return bars(t.px, int((datetime.strptime(to, "%Y-%m-%d %H:%M") - START).total_seconds() // 60))

        class Stream:
            def live_snapshot(self):
                return {"index": {"live": True, "ltp": 26060.0,
                                  "exchange_time": (START + timedelta(seconds=t.sec)).isoformat()},
                        "options": [{"token": s, "symbol": f"NIFTY{s}", "expiry": EXP, "strike": 26050.0, "type": s,
                                     "best_ask": t.ask, "best_bid": t.ask - 0.5} for s in ("CE", "PE")]}

            def option_tick(self, token):
                return {"symbol": f"NIFTY{token}", "type": token, "strike": 26050.0, "expiry": EXP, "live": True, "age_sec": 0.5,
                        "best_ask": t.ask, "best_bid": t.ask - 0.5}

            def watch(self, *a): pass

            def unwatch(self, *a): pass
        stream = Stream()
        for p in (mock.patch.object(se, "get_connection", conn), mock.patch.object(se, "_stream", lambda: stream),
                  mock.patch.object(se, "_now", lambda: START + timedelta(seconds=t.sec)),
                  mock.patch.object(fl, "_candles", candles), mock.patch.object(fl, "CONFIRM_S", 0.0),
                  mock.patch.object(fl, "RETRY_S", 0.0), mock.patch.object(fl, "_last_session", lambda d: "2027-01-05"),
                  mock.patch.object(fl, "OUT", Path(self.dir.name) / "log"),
                  mock.patch("ml_pipeline.flow_recorder.recent_rows",
                             lambda s: [row(k, 26050, v, (t.sec // 60) * 60 - 1) for k, v in (("CE", 60.0), ("PE", 50.0))])):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(fl._st.update, day=None)
        fl._st.update(day=None, last_signal=None)
        se.init_table()

    def go(self):
        fl.step(START + timedelta(seconds=self.sec))
        return se._rows("SELECT * FROM scalp_paper_trades ORDER BY id")

    def test_opens_one_marked_paper_trade_with_limit_and_time_exit(self):
        T = self.go()
        self.assertEqual(len(T), 1)
        x = T[0]
        self.assertEqual((x["source"], x["strategy"], x["side"], x["lots"], x["entry_price"], x["target_price"]),
                         ("PRACTICE", "MR1", "PE", 1, 50.5, None))
        self.assertAlmostEqual((x["entry_price"] - x["stop_price"]) * x["qty"], 1500, delta=1)
        self.assertEqual(datetime.fromisoformat(x["exit_by"]) - datetime.fromisoformat(x["opened_at"]), timedelta(minutes=20))
        self.assertEqual(self.reads, 2)                                                      # confirmed by a second read
        self.assertEqual(len(self.go()), 1)                                                  # same minute: never twice
        s = fl.status(START + timedelta(seconds=self.sec))
        self.assertEqual(s["last_signal"]["action"], "BUY PE paper trade opened")
        v = se.practice_stats(START + timedelta(seconds=self.sec))["mr1"]
        self.assertEqual((v["enabled"], v["all"]["n"]), (True, 0))
        json.dumps(se.clean(v))

    def test_exit_after_twenty_minutes_and_on_the_loss_limit(self):
        self.go()
        t0 = START + timedelta(seconds=self.sec)
        se.monitor_step(t0 + timedelta(minutes=19))
        self.assertEqual(se._rows("SELECT status FROM scalp_paper_trades")[0]["status"], "OPEN")
        self.ask = 27.0
        se.monitor_step(t0 + timedelta(minutes=19, seconds=30))
        x = se._rows("SELECT * FROM scalp_paper_trades")[0]
        self.assertEqual((x["status"], x["exit_reason"], x["exit_price"]), ("CLOSED", "STOP", 26.5))
        self.assertEqual(se.practice_stats(t0)["all"]["n"], 0)                                # not mixed into P1's figures

    def test_cheap_option_has_no_stop_but_is_still_taken(self):
        self.ask = 15.0
        self.assertIsNone(self.go()[0]["stop_price"])

    def test_one_at_a_time_and_four_a_day(self):
        self.go()
        self.px, self.sec = fast_up(m=101), 6065
        self.assertEqual(len(self.go()), 1)
        c = se.get_connection()
        c.execute("UPDATE scalp_paper_trades SET status='CLOSED', closed_at=?", (f"{DAY}T10:56:30",))
        for _ in range(3):
            c.execute("INSERT INTO scalp_paper_trades (source,strategy,symbol,token,expiry,strike,side,lots,qty,opened_at,"
                      "entry_price,entry_bid,entry_ask,status,closed_at) SELECT source,strategy,symbol,token,expiry,strike,side,lots,qty,"
                      "opened_at,entry_price,entry_bid,entry_ask,'CLOSED',closed_at FROM scalp_paper_trades WHERE id=1")
        c.commit(); c.close()
        self.px, self.sec = fast_up(m=110), 6605
        self.assertEqual(len(self.go()), 4)
        self.assertIn("4 trades already", fl._st["last_signal"]["action"])

    def test_calm_day_unknown_vix_late_or_missing_candle_mean_no_trade(self):
        self.vix = 12.9
        self.assertEqual(self.go(), [])
        self.assertIn("calm market", fl.status(START + timedelta(seconds=self.sec))["text"])
        fl._st.update(day=None); self.vix = 14.0
        with mock.patch.object(fl, "_last_session", lambda d: "2027-01-06"):
            self.assertEqual(self.go(), [])
        fl._st.update(day=None); self.sec = 6058
        self.assertEqual(self.go(), [])
        fl._st.update(day=None); self.sec = 6005; self.px[100] = np.nan
        self.assertEqual(self.go(), [])

    def test_changed_candle_cancels_the_signal(self):
        good, calm = bars(self.px, 100), bars(fast_up(jump=2.0), 100)
        seq = iter([good, calm])
        with mock.patch.object(fl, "_candles", lambda tok, *a: [["2027-01-05T00:00", 0, 0, 0, 14.0]] if tok == fl.VIX_TOKEN
                               else next(seq)):
            self.assertEqual(self.go(), [])
        self.assertIsNone(fl._st.get("last_signal"))


if __name__ == "__main__":
    unittest.main()
