"""Part BR - closing-auction buy under today's rules (auction 15:30-15:40, NIFTY options trade to 15:45; from 7 Dec 2026).

download: one small free Breeze batch per day for 15:25:00-15:50:00 at 1 second - the next-week CE/PE at the three
strikes nearest the 15:29 NIFTY close, the near-month future and the NIFTY index - into data/breeze_auction/<day>/.
The owner said yes to this download on 15 Dec 2026 ("Yes, download"). Budget, pacing and login: breeze_history.

CLI: python -m ml_pipeline.research.closing_auction.auction_live download 2026-12-07 [2026-12-08 ...]
     python -m ml_pipeline.research.closing_auction.auction_live layout      (rows and times only, no prices)
"""
from __future__ import annotations

import gzip
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pandas as pd

from ml_pipeline import breeze_history as bh

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[2]
OUT = PROJECT_ROOT / "data" / "breeze_auction"
DB = PROJECT_ROOT / "db" / "custom.db"
FIRST_DAY = "2026-12-07"                       # today's auction rules start
CHUNKS = (("15:25:00", "15:41:39"), ("15:41:40", "15:50:00"))   # <= 1000 seconds per call


def close_1529(day: str):
    """The NIFTY 1-minute close of the last bar 15:20-15:29 on `day` (the app's candles), or None."""
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        r = con.execute("select close from candles where symbol='NIFTY' and timeframe='ONE_MINUTE' and timestamp >= ? "
                        "and timestamp <= ? order by timestamp desc limit 1",
                        (f"{day} 15:20:00", f"{day} 15:29:00")).fetchone()
        return float(r[0]) if r else None
    finally:
        con.close()


def plan(day: str):
    """Instruments for `day`: index, near-month future, next-week CE/PE at ATM-50, ATM, ATM+50 (ATM from close_1529)."""
    from ml_pipeline.option_backtest import expiry_table, pick_expiry
    d = date.fromisoformat(day)
    table = expiry_table()
    e = pick_expiry(d, table, "skip0")
    px = close_1529(day)
    if e is None or px is None:
        return None
    exps = sorted(x for x in table.get(d, table["_registered"]) if x >= d)
    monthly = [x for x in exps if not any(y.year == x.year and y.month == x.month and y > x for y in exps)]
    fut = next((x for x in monthly if x > d), None)
    atm = int(round(px / 50.0)) * 50
    inst = [{"name": "IDX", "exch": "NSE", "product": "cash"}]
    if fut:
        inst.append({"name": f"FUT_{fut.isoformat()}", "exch": "NFO", "product": "futures", "expiry": fut})
    for k in (atm - 50, atm, atm + 50):
        for right, t in (("call", "CE"), ("put", "PE")):
            inst.append({"name": f"{t}_{k}_{e.isoformat()}", "exch": "NFO", "product": "options", "expiry": e,
                         "right": right, "strike": k})
    return {"day": day, "expiry": e.isoformat(), "fut_expiry": fut.isoformat() if fut else None, "close_1529": px,
            "instruments": inst}


def download(days) -> dict:
    b = bh.connect()
    out = {}
    for day in days:
        assert day >= FIRST_DAY, f"{day} is before today's auction rules"
        p = plan(day)
        if p is None:
            out[day] = "NO_PLAN"
            continue
        folder = OUT / day
        folder.mkdir(parents=True, exist_ok=True)
        status, stop = {}, False
        for inst in p["instruments"]:
            f = folder / f"{inst['name']}.csv.gz"
            if f.exists():
                status[inst["name"]] = "HAVE"
                continue
            parts, st = [], "OK"
            for t0, t1 in CHUNKS:
                df, st = bh.fetch(b, inst, date.fromisoformat(day), t0, t1)
                if df is None:
                    break
                if len(df):
                    parts.append(df)
                st = "OK"
            if st != "OK":
                status[inst["name"]] = st
                stop = st == "BUDGET"
                if stop:
                    break
                continue
            df = pd.concat(parts, ignore_index=True).drop_duplicates("datetime") if parts else pd.DataFrame(columns=bh.COLS)
            with gzip.open(f, "wt", newline="", encoding="utf-8") as fh:
                df.to_csv(fh, index=False)
            status[inst["name"]] = "OK" if len(df) else "EMPTY"
        meta = {k: v for k, v in p.items() if k != "instruments"}
        (folder / "_plan.json").write_text(json.dumps({**meta, "status": status}, indent=1), encoding="utf-8")
        out[day] = status
        if stop:
            break
    return out


def layout() -> list:
    """Rows and times per file (no prices): to check that trades exist after 15:30."""
    rows = []
    for f in sorted(OUT.glob("*/*.csv.gz")):
        t = pd.read_csv(f, usecols=["datetime"])["datetime"].astype(str).str[11:19]
        rows.append({"day": f.parent.name, "file": f.name[:-7], "rows": int(len(t)),
                     "first": t.min() if len(t) else None, "last": t.max() if len(t) else None,
                     "after_1530": int((t > "15:30:00").sum()), "after_1540": int((t > "15:40:00").sum())})
    return rows


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "download":
        print(json.dumps(download(sys.argv[2:]), indent=1))
    elif cmd == "layout":
        print(pd.DataFrame(layout()).to_string(index=False))
    else:
        print(__doc__)
