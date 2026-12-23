"""
0-DTE data (owner 18 Dec 2026: "Yes, download"): ICICI Breeze free 1-second OHLCV of the EXPIRING NIFTY weekly CE/PE on
its own expiry day, for every strike the day's NIFTY range touched, +-1 strike. The regular downloader
(ml_pipeline/breeze_history.py) skips the expiring contract on expiry day; this one fetches only it.

Days: NSE expiry days (option_eod) 2025-06-02..2026-12-15 that were trading days; Reserve-B (Jan-Mar 2026) never.
  Order: dev days (>= 2026-05-14, newest first) then validation days (< 2026-05-14, newest first).
  Validation days are downloaded but must not be read before a 0-DTE rule is pre-registered and passes on dev.
Files: data/breeze_0dte/YYYY-MM-DD/{CE|PE}_<strike>_<expiry>.csv.gz, _plan.json, _complete. Resumable.
Budget and pacing are shared with breeze_history (<= 4 800 calls/day, ~90/min); credentials only via .env.
CLI: python -m ml_pipeline.research.zero_dte_step0.download_0dte list | run [max_days]
"""
import gzip, json, logging, sqlite3, sys
from datetime import date, datetime
from ml_pipeline.config import PROJECT_ROOT
from ml_pipeline import breeze_history as bh

logger = logging.getLogger("Breeze0DTE")
OUT = PROJECT_ROOT / "data" / "breeze_0dte"
DB = PROJECT_ROOT / "db" / "custom.db"
LO, HI, DEV_FROM = "2025-06-02", "2026-12-15", "2026-05-14"
RESERVE_B = bh.RESERVE_B


def expiry_days():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    days = {r[0] for r in c.execute("select distinct date from option_eod")}
    ex = [r[0] for r in c.execute("select distinct expiry from option_eod where expiry between ? and ? order by 1",
                                  (LO, HI))]
    e = [x for x in ex if x in days and not (RESERVE_B[0] <= x <= RESERVE_B[1])]
    dev = sorted((x for x in e if x >= DEV_FROM), reverse=True)
    val = sorted((x for x in e if x < DEV_FROM), reverse=True)
    return dev + val


def plan(d: str):
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    r = None
    for tf in ("ONE_MINUTE", "FIVE_MINUTE"):
        r = c.execute("select min(low), max(high) from candles where symbol='NIFTY' and timeframe=? and "
                      "substr(timestamp,1,10)=?", (tf, d)).fetchone()
        if r and r[0]: break
    if not r or not r[0]:
        return None
    k_lo, k_hi = int(round(r[0] / 50.0)) * 50 - 50, int(round(r[1] / 50.0)) * 50 + 50
    e = date.fromisoformat(d)
    inst = [{"name": f"{t}_{k}_{d}", "exch": "NFO", "product": "options", "expiry": e, "right": right, "strike": k}
            for k in range(k_lo, k_hi + 1, 50) for right, t in (("call", "CE"), ("put", "PE"))]
    return {"day": d, "expiry": d, "strikes": [k_lo, k_hi], "instruments": inst}


def run(max_days: int = 100):
    assert all(not (RESERVE_B[0] <= d <= RESERVE_B[1]) for d in expiry_days())
    b = bh.connect()
    st = {"days_done": 0, "files": 0, "empty": 0, "stopped": None}
    for d in expiry_days()[:max_days]:
        dd = OUT / d
        if (dd / "_complete").exists():
            continue
        p = plan(d)
        if not p:
            continue
        dd.mkdir(parents=True, exist_ok=True)
        (dd / "_plan.json").write_text(json.dumps(p, default=str))
        ok = True
        for inst in p["instruments"]:
            path = dd / f"{inst['name']}.csv.gz"
            if path.exists() or (dd / f"{inst['name']}.empty").exists():
                continue
            df, s = bh.fetch_day(b, inst, date.fromisoformat(d))
            if df is None:
                st["stopped"] = f"{d} {inst['name']}: {s}"; ok = False; break
            if df.empty:
                (dd / f"{inst['name']}.empty").write_text(s); st["empty"] += 1
            else:
                with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
                    df.to_csv(f, index=False)
                st["files"] += 1
        if not ok:
            break
        (dd / "_complete").write_text(datetime.now().isoformat(timespec="seconds"))
        st["days_done"] += 1
        logger.info("%s complete (%d instruments)", d, len(p["instruments"]))
    done = sum((OUT / d / "_complete").exists() for d in expiry_days())
    st["complete_total"] = f"{done} of {len(expiry_days())}"
    return st


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        print(run(int(sys.argv[2]) if len(sys.argv) > 2 else 100))
    else:
        ds = expiry_days(); n = [len(plan(d)["instruments"]) for d in ds]
        print(len(ds), "days;", sum(n), "instruments;", sum(n) * 23, "calls; first", ds[:2], "last", ds[-2:])
