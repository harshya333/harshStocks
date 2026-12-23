"""Free email and Telegram alerts for the MR1 paper trades (owner, 23 Dec 2026: "when the trade will come I will get notified").
Reads the paper-trade table (read-only) every 2 s and tells the owner when an MR1 trade opens and when it closes.
Places no order and changes nothing in the app. Mail goes from the owner's Gmail to the same address, nowhere else;
Telegram messages go only to the one private chat that pressed Start in the owner's bot.

Settings, saved by the owner in .env (never printed, never logged):
  ALERT_EMAIL=...                    the Gmail address
  ALERT_EMAIL_APP_PASSWORD=...       a Google "app password" (not the normal password)
  TELEGRAM_BOT_TOKEN=...             the whole token from @BotFather, 123456789:ABC...
A channel without settings waits. The first time it works it sends one "alerts are ON" message.

CLI: python -m ml_pipeline.trade_alerts check | run        (check says only whether the settings exist)
"""
import json
import logging
import re
import smtplib
import socket
import sqlite3
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Dict, List, Optional, Tuple

from ml_pipeline.breeze_history import _env
from ml_pipeline.config import PROJECT_ROOT

logger = logging.getLogger(__name__)
DB, STATE = PROJECT_ROOT / "db" / "custom.db", PROJECT_ROOT / "data" / "trade_alerts.json"
STRATEGY, LOCK_PORT, POLL_S = "MR1", 47654, 2
FRESH_OPEN_S, FRESH_CLOSE_S = 300, 900              # an older event is not news any more
WAIT_AFTER_REFUSAL_S, WAIT_AFTER_ERROR_S = 300, 10   # a refused login is not repeated quickly


def settings() -> Optional[Tuple[str, str]]:
    a, p = _env("ALERT_EMAIL"), _env("ALERT_EMAIL_APP_PASSWORD").replace(" ", "")
    return (a, p) if "@" in a and p else None


def send(subject: str, body: str) -> None:
    a, p = settings()
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = a, a, subject
    m.set_content(body)
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as s:       # port 465 is blocked on this laptop (23 Dec 2026)
        s.starttls(context=ssl.create_default_context())            # encrypted before the login; fails if it cannot be
        s.login(a, p)
        s.send_message(m)


def trades(day: str) -> List[Dict]:
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute("select * from scalp_paper_trades where strategy=? and opened_at>=? order by id",
                                           (STRATEGY, day))]


def messages(rows: List[Dict], sent: List[str], now: datetime) -> List[Tuple[str, str, str]]:
    """[(key, subject, body)] still to be mailed."""
    out = []
    age = lambda t: (now - datetime.fromisoformat(t)).total_seconds()
    hm = lambda t: str(t)[11:16]
    for r in rows:
        name = f"NIFTY {r['strike']:.0f} {r['side']}"
        if f"open-{r['id']}" not in sent and r["status"] == "OPEN" and age(r["opened_at"]) <= FRESH_OPEN_S:
            stop = f"Stop-loss: Rs {r['stop_price']:.2f}\n" if r["stop_price"] else "Stop-loss: none (cheap option)\n"
            out.append((f"open-{r['id']}", f"PAPER SIGNAL: BUY {name} at Rs {r['entry_price']:.2f}",
                        f"BUY {name} (expiry {r['expiry']})\nEntry: Rs {r['entry_price']:.2f} at {hm(r['opened_at'])}\n{stop}"
                        f"Exit by: {hm(r['exit_by'])}\nLots: {r['lots']} ({r['qty']} quantity)\n\nWhy: {r['note']}\n\n"
                        "PAPER ONLY. This rule is NOT PROVEN. Do not use real money."))
        if f"close-{r['id']}" not in sent and r["status"] == "CLOSED" and age(r["closed_at"]) <= FRESH_CLOSE_S:
            n = float(r["net_rs"] or 0)
            out.append((f"close-{r['id']}", f"PAPER EXIT: {name} {'profit' if n > 0 else 'loss'} Rs {abs(n):,.0f}",
                        f"EXIT {name}\nEntry: Rs {r['entry_price']:.2f} at {hm(r['opened_at'])}\nExit: Rs {r['exit_price']:.2f} at "
                        f"{hm(r['closed_at'])} ({r['exit_reason']})\nResult after charges: Rs {n:,.0f} for {r['lots']} lot\n\nPAPER ONLY."))
    return out


def _state() -> Dict:
    new = {"ready": False, "sent": [], "tg_ready": False, "bot": "", "chat": None}
    try:
        return {**new, **json.loads(STATE.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return new


def _save(s: Dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps({**s, "sent": s["sent"][-400:]}), encoding="utf-8")
    tmp.replace(STATE)


def token() -> Optional[str]:
    t = _env("TELEGRAM_BOT_TOKEN").strip()
    return t if re.fullmatch(r"\d{6,}:[\w-]{30,}", t) else None


def telegram(method: str, **data):
    """One call to Telegram. Its address holds the token, so errors are logged by type only."""
    q = urllib.request.Request(f"https://api.telegram.org/bot{token()}/{method}", json.dumps(data).encode(),
                               {"Content-Type": "application/json"})
    with urllib.request.urlopen(q, timeout=10) as r:
        return json.load(r)["result"]


def find_chat(s: Dict) -> bool:
    """The owner's own chat with the bot: the only private chat that pressed Start. Kept until the bot changes."""
    bot = token().split(":")[0]
    if s["bot"] != bot:
        s.update(bot=bot, chat=None, tg_ready=False)
    if s["chat"] is None:
        chats = {m["chat"]["id"] for m in (u.get("message") for u in telegram("getUpdates")) if m and m["chat"]["type"] == "private"}
        if len(chats) > 1:
            logger.warning("Telegram: more than one person wrote to the bot; not sending")
        if len(chats) != 1:
            return False
        s["chat"] = chats.pop()
        _save(s)
    return True


READY = ("NIFTY paper alerts are ON", "You will get a message when the first rule opens a paper trade and when it closes it.\n\n"
         "No message means no trade, or that the laptop is off, asleep or offline.\n\nPAPER ONLY.")
_next: Dict[str, datetime] = {}


def _deliver(name: str, rows: List[Dict], s: Dict, now: datetime) -> int:
    """Send what is still due on one channel. Returns the seconds to wait before this channel's next try."""
    tg = name == "telegram"
    pre, ready = ("tg-", "tg_ready") if tg else ("", "ready")
    try:
        if tg and (token() is None or not find_chat(s)):
            return 10
        todo = messages(rows, [k[len(pre):] for k in s["sent"] if k.startswith(pre)], now)
        if not s[ready]:
            todo.insert(0, ("ready", *READY))
        if todo and not tg and settings() is None:
            return 10
        for key, subject, body in todo:
            if tg:
                telegram("sendMessage", chat_id=s["chat"], text=f"{subject}\n\n{body}")
            else:
                send(subject, body)
            logger.info("Alert sent by %s: %s", name, key)
            if key == "ready":
                s[ready] = True
            else:
                s["sent"].append(pre + key)
            _save(s)
    except smtplib.SMTPAuthenticationError:
        logger.warning("Alert mail: Gmail refused the login (check the app password)")
        return WAIT_AFTER_REFUSAL_S
    except urllib.error.HTTPError as e:
        logger.warning("Alert by telegram refused (code %s)", e.code)
        return 30
    except Exception as e:                           # one channel must never stop the other
        logger.warning("Alert by %s not sent (%s); trying again", name, type(e).__name__)
        return WAIT_AFTER_ERROR_S
    return 0


def step(now: datetime) -> None:
    """One look at the trades, for both channels. Each has its own waiting time."""
    s, rows = _state(), trades(now.date().isoformat())
    for name in ("telegram", "email"):
        if name not in _next or _next[name] <= now:
            _next[name] = now + timedelta(seconds=_deliver(name, rows, s, now))


def loop() -> None:
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))          # only one sender, freed when the program ends
    except OSError:
        logger.warning("Trade alerts are already running")
        return
    while True:
        try:
            step(datetime.now())
        except Exception as e:
            logger.warning("Trade alerts: %s", type(e).__name__)
        time.sleep(POLL_S)


def main(argv) -> int:
    if argv[1:] == ["check"]:
        print("email settings saved:", settings() is not None, "| first mail sent:", _state()["ready"])
        print("telegram token complete:", token() is not None, "| first message sent:", _state()["tg_ready"])
        return 0
    if argv[1:] == ["run"]:
        loop()
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    sys.exit(main(sys.argv))
