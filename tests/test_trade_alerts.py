"""Trade alerts with a fake mail server, a fake Telegram and made-up trades."""
import io
import json
import smtplib
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from ml_pipeline import trade_alerts as t

NOW = datetime(2026, 12, 23, 10, 31, 0)
ROW = {"id": 90, "strike": 25900.0, "side": "PE", "expiry": "2026-12-29", "lots": 1, "qty": 65, "opened_at": "2026-12-23T10:30:40",
       "entry_price": 140.5, "stop_price": 118.0, "note": "NIFTY +45 points in 5 min", "status": "OPEN", "exit_by": "2026-12-23T10:50:40",
       "closed_at": None, "exit_price": None, "exit_reason": None, "net_rs": None}
DONE = {**ROW, "status": "CLOSED", "closed_at": "2026-12-23T10:50:41", "exit_price": 150.0, "exit_reason": "TIME", "net_rs": 545.2}


class T(unittest.TestCase):
    def setUp(self):
        self.mails, self.fail = [], None
        self.tg, self.tg_fail, self.tok, self.chats = [], None, None, [7]
        t._next.clear()

        def telegram(method, **d):
            if self.tg_fail:
                raise self.tg_fail
            if method == "getUpdates":
                return [{"message": {"chat": {"id": c, "type": "private"}}} for c in self.chats] + [{"edited_message": {}}]
            self.tg.append((d["chat_id"], d["text"]))

        def send(subject, body):
            if self.fail:
                raise self.fail
            self.mails.append((subject, body))
        self.rows = []
        for p in (mock.patch.object(t, "STATE", Path(tempfile.mkdtemp()) / "s.json"), mock.patch.object(t, "send", send),
                  mock.patch.object(t, "telegram", telegram), mock.patch.object(t, "token", lambda: self.tok),
                  mock.patch.object(t, "trades", lambda d: self.rows), mock.patch.object(t, "settings", lambda: self.cfg)):
            p.start()
            self.addCleanup(p.stop)
        self.cfg = ("a@example.com", "x")

    def test_one_mail_for_each_event(self):
        t.step(NOW)
        self.rows = [ROW]
        for _ in range(3):
            t.step(NOW)
        self.rows = [DONE]
        for _ in range(3):
            t.step(datetime(2026, 12, 23, 10, 50, 43))
        self.assertEqual([m[0] for m in self.mails], ["NIFTY paper alerts are ON", "PAPER SIGNAL: BUY NIFTY 25900 PE at Rs 140.50",
                                                      "PAPER EXIT: NIFTY 25900 PE profit Rs 545"])
        self.assertIn("Stop-loss: Rs 118.00", self.mails[1][1])
        self.assertIn("NOT PROVEN", self.mails[1][1])

    def test_waits_for_settings_and_then_works(self):
        self.cfg = None
        t.step(NOW)
        self.cfg = ("a@example.com", "x")
        t.step(NOW + timedelta(seconds=9))
        self.assertEqual(self.mails, [])
        t.step(NOW + timedelta(seconds=10))
        self.assertEqual(len(self.mails), 1)

    def test_failed_mail_is_tried_again_and_refused_login_is_not_hammered(self):
        self.rows, self.fail = [ROW], OSError("offline")
        t.step(NOW)
        self.assertEqual(t._next["email"], NOW + timedelta(seconds=t.WAIT_AFTER_ERROR_S))
        t._next.clear()
        self.fail = smtplib.SMTPAuthenticationError(535, b"no")
        t.step(NOW)
        self.assertEqual(t._next["email"], NOW + timedelta(seconds=t.WAIT_AFTER_REFUSAL_S))
        t._next.clear()
        self.fail = None
        t.step(NOW)
        self.assertEqual(len(self.mails), 2)

    def test_telegram_gets_each_event_once_in_the_owners_chat(self):
        self.tok = "123456789:" + "a" * 35
        self.rows = [ROW]
        for _ in range(3):
            t.step(NOW)
        self.rows = [DONE]
        t.step(datetime(2026, 12, 23, 10, 50, 43))
        self.assertEqual([c for c, _ in self.tg], [7, 7, 7])
        self.assertEqual([x.split("\n")[0] for _, x in self.tg], [m[0] for m in self.mails])
        self.assertIn("BUY NIFTY 25900 PE", self.tg[1][1])

    def test_one_broken_channel_does_not_stop_the_other(self):
        self.tok, self.rows = "123456789:" + "a" * 35, [ROW]
        self.tg_fail = urllib.error.HTTPError("secret-address", 403, "", {}, None)
        with self.assertLogs(t.logger, "WARNING") as log:
            t.step(NOW)
        self.assertNotIn("secret", str(log.output))
        self.assertEqual((len(self.mails), len(self.tg)), (2, 0))
        self.tg_fail, self.fail = None, OSError()
        t.step(NOW + timedelta(seconds=30))
        self.assertEqual((len(self.mails), len(self.tg)), (2, 2))

    def test_telegram_waits_for_start_and_refuses_two_people(self):
        self.tok = "123456789:" + "a" * 35
        for chats, n in (([], 0), ([7, 8], 0), ([7], 1)):
            self.chats = chats
            t._next.clear()
            t.step(NOW)
            self.assertEqual(len(self.tg), n)

    def test_old_state_file_still_works(self):
        t.STATE.write_text(json.dumps({"ready": True, "sent": ["open-90"]}), encoding="utf-8")
        self.rows = [ROW]
        t.step(NOW)
        self.assertEqual(self.mails, [])

    def test_old_news_is_not_sent(self):
        self.assertEqual(t.messages([ROW], [], datetime(2026, 12, 23, 10, 45)), [])
        self.assertEqual(t.messages([DONE], [], datetime(2026, 12, 23, 12, 0)), [])

    def test_no_stop(self):
        self.assertIn("none", t.messages([{**ROW, "stop_price": None}], [], NOW)[0][2])


class Mail(unittest.TestCase):
    def test_goes_only_to_the_owner(self):
        with mock.patch.object(t, "settings", lambda: ("a@example.com", "x")), mock.patch.object(t.smtplib, "SMTP") as S:
            t.send("s", "b")
        s = S.return_value.__enter__.return_value
        self.assertEqual([c[0] for c in s.method_calls], ["starttls", "login", "send_message"])
        m = s.send_message.call_args[0][0]
        self.assertEqual((m["From"], m["To"], S.call_args[0]), ("a@example.com", "a@example.com", ("smtp.gmail.com", 587)))

    def test_half_a_telegram_token_is_not_used(self):
        for text, ok in (("a" * 35, False), ("123456789:" + "a" * 35, True), ("", False)):
            with mock.patch.object(t, "_env", lambda k: text):
                self.assertEqual(t.token() is not None, ok)

    def test_telegram_call(self):
        with mock.patch.object(t, "token", lambda: "1:x"), mock.patch.object(t.urllib.request, "urlopen") as u:
            u.return_value.__enter__.return_value = io.BytesIO(b'{"ok": true, "result": [1]}')
            self.assertEqual(t.telegram("sendMessage", chat_id=7, text="hi"), [1])
        q = u.call_args[0][0]
        self.assertEqual((q.full_url, json.loads(q.data)), ("https://api.telegram.org/bot1:x/sendMessage", {"chat_id": 7, "text": "hi"}))

    def test_spaces_in_the_app_password_are_fine(self):
        with mock.patch.object(t, "_env", lambda k: "a@example.com" if k == "ALERT_EMAIL" else "ab cd ef"):
            self.assertEqual(t.settings(), ("a@example.com", "abcdef"))


if __name__ == "__main__":
    unittest.main()
