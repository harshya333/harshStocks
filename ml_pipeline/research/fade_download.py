"""One ordered free Breeze batch for the fade rule (owner 22 Dec 2026: "Yes, download"). Downloads only; tests nothing.

Order, until the shared daily cap (breeze_history, 4,800 calls) stops it; run it again the next evening to continue:
  1. the 156 MR-1 EXAM days not on disk yet (move_reversal_frozen.json: active non-expiry days Jul 2024 - May 2025, newest
     first). Since 23 Dec 2026 (owner: "Yes, shorten it") only the option seconds around sharp moves are fetched, by
     `exam_fast` into data/breeze_exam: about 4,200 calls instead of about 20,000. Reserve-B is never touched.
     They go first since 23 Dec 2026 (owner: "Yes, exam first").
  2. the remaining dev expiry days of 0DTE-R2 (download_0dte)     3. the 14 Jul NIFTY minutes (zero_dte_scalp2 index)
Prices are saved, never printed or analysed: these days stay unread until a test is registered.
CLI: python -m ml_pipeline.research.fade_download list | run        (run refuses weekdays 09:00-15:45)
"""
import json
import logging
import socket
import sys
from datetime import date, datetime
from typing import Dict, List

from ml_pipeline import breeze_history as bh
from ml_pipeline.research import exam_fast as ef
from ml_pipeline.research import zero_dte_scalp2 as r2
from ml_pipeline.research.zero_dte_step0 import download_0dte as z0

LOCK_PORT = 47653               # held while running, freed by Windows when the program ends


def expiry_left() -> List[str]:
    return [d for d in z0.expiry_days() if d >= z0.DEV_FROM and not (z0.OUT / d / "_complete").exists()]


def normal_days() -> List[date]:
    return [date.fromisoformat(d) for d in sorted(ef.exam_days(), reverse=True)]


def progress() -> Dict:
    n = [d.isoformat() for d in normal_days()]
    return {"expiry_days_left": len(expiry_left()), "index_14_jul": r2.FILL_FILE.exists(),
            "normal_days_done": sum(map(ef.done, n)), "normal_days_target": len(n),
            "normal_index_left": sum(not ef.index_ok(d) for d in n),
            "calls_today": bh._budget().get(date.today().isoformat(), 0)}


def run() -> Dict:
    s = ef.download(bh.connect())
    if s["stopped"]:
        return {"stopped_in": "normal days", "detail": s["stopped"]}
    st = z0.run(sum(d >= z0.DEV_FROM for d in z0.expiry_days()))
    if st["stopped"] or expiry_left():
        return {"stopped_in": "expiry days", "detail": st["stopped"]}
    if not r2.FILL_FILE.exists():
        r2.fetch_index()                                           # if it fails, 0DTE-R2 has a written fallback
    return {"stopped_in": None, "detail": "all done"}


def main(argv: List[str]) -> int:
    if argv[1:] == ["list"]:
        n = normal_days()
        print(json.dumps({**progress(), "first": str(n[0]), "last": str(n[-1])}, indent=1))
        return 0
    if argv[1:] != ["run"]:
        print(__doc__)
        return 1
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        print("Refused: this download is already running.")
        return 3
    try:
        print(json.dumps({**run(), **progress()}, indent=1))
    finally:
        lock.close()
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    sys.exit(main(sys.argv))
