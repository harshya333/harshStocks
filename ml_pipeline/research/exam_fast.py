"""MR-1 exam data, the short way (owner: "Yes, shorten it", 23 Dec 2026). Downloads and loads only; judges nothing.
Written and committed BEFORE any price of the 156 exam days was downloaded. The rule, the exam days and the pass marks of
`move_reversal` are unchanged.

Why it is safe : a signal needs |5-min move| >= the straddle's move and speed >= 1.3. The same two numbers can be estimated
                 from the index and yesterday's VIX. Minutes far below both limits cannot be signals, so their option prices
                 are not needed. On the used 2026 days every real signal minute (142 of 142) had an estimated size >= 1.02 and
                 speed >= 1.26; this file keeps every minute with size >= 0.7 AND speed >= 0.9.
What is fetched: for each kept minute 09:45..14:50 the CE and PE of the strike nearest NIFTY (nearest weekly expiry), from 7 s
                 before the minute close to 61 s after the 20-min exit, in pieces of at most 1,000 s (one free Breeze call each).
Index          : official 1-min NIFTY closes from Angel for these days only, saved per day, never printed. A day with too many
                 missing minutes there uses Breeze's own 1-min NIFTY bars instead (one call, the source registered first).
Guard          : if more than 2 % of the real signal minutes of these days sit close to the filter (size < 0.75 or speed < 0.95),
                 the filter may have cut signals: the exam must refuse and the filter must be widened first.
CLI: python -m ml_pipeline.research.exam_fast parity | index | count          (downloads run through fade_download)
"""
import functools
import gzip
import json
import logging
import math
import sys
import time
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from ml_pipeline import breeze_history as bh
from ml_pipeline.research import long_history as lh
from ml_pipeline.research import normal_day_fade as nd
from ml_pipeline.research import zero_dte_scalp1 as r1

ROOT = r1.PROJECT_ROOT / "data" / "breeze_exam"
INDEX = r1.PROJECT_ROOT / "data" / "angel_exam_index"
SIZE_MIN, SPEED_MIN, EDGE, EDGE_SHARE = 0.7, 0.9, 0.05, 0.02
BEFORE_S, AFTER_S, CHUNK = 7, r1.DELAY_S + 1200 + 61, 1000
LAST_HISTORY = "2025-05-30"


def exam_days() -> List[str]:
    from ml_pipeline.research.move_reversal import FROZEN
    return [d for d in json.loads(FROZEN.read_text(encoding="utf-8"))["exam_days"] if d <= LAST_HISTORY]


# ─── which minutes, strikes and seconds ─────────────────────────────────────────────────────────────────────────
def index_state(px: np.ndarray, vix: float, L: int) -> Tuple[np.ndarray, np.ndarray]:
    """(size, speed) at every minute 0..375, estimated from the index and yesterday's VIX; NaN where unknown."""
    v = vix / 100 / math.sqrt(252 * lh.DAY_SEC) * lh.KV[min(L, 4)]
    size, speed = np.full(len(px), np.nan), np.full(len(px), np.nan)
    for m in range(r1.FROM_M, r1.TO_M + 1):
        size[m] = abs(px[m] - px[m - 5]) / px[m] / (v * math.sqrt(300))
        speed[m] = math.sqrt(float(np.sum(np.diff(px[m - 15:m + 1]) ** 2)) / 900) / px[m] / v
    return size, speed


def windows(px: np.ndarray, vix: float, L: int) -> Dict[int, List[Tuple[int, int]]]:
    """{strike: [(first second, last second), ...]} merged, inclusive."""
    size, speed = index_state(px, vix, L)
    out: Dict[int, List[Tuple[int, int]]] = {}
    with np.errstate(invalid="ignore"):
        keep = np.flatnonzero((size >= SIZE_MIN) & (speed >= SPEED_MIN))
    for m in keep:
        K, a, b = int(math.floor(px[m] / 50 + 0.5)) * 50, int(m) * 60 - BEFORE_S, min(int(m) * 60 + AFTER_S, r1.N_SEC - 1)
        w = out.setdefault(K, [])
        if w and a <= w[-1][1] + 1:
            w[-1] = (w[-1][0], max(w[-1][1], b))
        else:
            w.append((a, b))
    return out


def pieces(w: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    return [(t, min(t + CHUNK - 1, b)) for a, b in w for t in range(a, b + 1, CHUNK)]


@functools.lru_cache(maxsize=1)
def _facts():
    from ml_pipeline.option_backtest import expiry_table
    from ml_pipeline.research.move_reversal import vix_before
    return expiry_table(), nd.calendar()["days"], vix_before()


def vix_and_days(day: str) -> Tuple[float, int]:
    _, days, vix = _facts()
    e = expiry(day).isoformat()
    return vix(day), sum(day < x <= e for x in days)


def day_windows(day: str) -> Dict[int, List[Tuple[int, int]]]:
    return windows(load_index(day), *vix_and_days(day))


def expiry(day: str) -> date:
    from ml_pipeline.option_backtest import pick_expiry
    e = pick_expiry(date.fromisoformat(day), _facts()[0], "skip0")
    assert e is not None and e.isoformat() > day, (day, e)
    return e


# ─── files ──────────────────────────────────────────────────────────────────────────────────────────────────────
def load_index(day: str) -> np.ndarray:
    px, p = np.full(r1.N_MIN + 1, np.nan), INDEX / f"{day}.csv"
    if p.exists():
        d = pd.read_csv(p)
        px[d["m"].to_numpy(int)] = d["close"].to_numpy(float)
    elif (bh.OUT_DIR / day / "IDX_1m.csv.gz").exists():
        d = pd.read_csv(bh.OUT_DIR / day / "IDX_1m.csv.gz")
        for ts, c in zip(pd.to_datetime(d["datetime"]), pd.to_numeric(d["close"], errors="coerce")):
            m = ts.hour * 60 + ts.minute - 555
            if 0 <= m < r1.N_MIN:
                px[m + 1] = float(c)
    return px


def index_ok(day: str) -> bool:
    return int(np.isfinite(load_index(day)[1:357]).sum()) >= nd.MIN_INDEX


def fetch_index() -> Dict:
    from ml_pipeline import fade_live as fl
    want = set(exam_days())
    INDEX.mkdir(parents=True, exist_ok=True)
    left, thin = sorted(d for d in want if not (INDEX / f"{d}.csv").exists()), []
    while left:
        a = date.fromisoformat(left[0])
        b = min(a + timedelta(days=24), date.fromisoformat(LAST_HISTORY))
        bars: Optional[list] = None
        for k in range(5):
            bars = fl._candles(fl.INDEX_TOKEN, "ONE_MINUTE", f"{a} 09:15", f"{b} 15:30")
            if bars:
                break
            time.sleep(2 * (k + 1))
        if not bars:
            return {"stopped": f"no index candles from {a}", "days_left": len(left)}
        for d in [d for d in left if a.isoformat() <= d <= b.isoformat()]:
            px = fl.minute_closes(d, [x for x in bars if str(x[0])[:10] == d])
            m = np.flatnonzero(np.isfinite(px))
            left.remove(d)
            if np.isfinite(px[1:357]).sum() < nd.MIN_INDEX:
                thin.append(d)                                                     # Breeze's own bars are used instead
                continue
            pd.DataFrame({"m": m, "close": px[m]}).to_csv(INDEX / f"{d}.csv", index=False)
        time.sleep(0.7)
    return {"stopped": None, "days_left": 0, "from_breeze": thin}


def done(day: str) -> bool:
    return (ROOT / day / "_complete").exists()


def plan(day: str) -> List[Dict]:
    e = expiry(day)
    return [{"name": f"{t}_{K}_{e.isoformat()}", "exch": "NFO", "product": "options", "expiry": e, "right": r, "strike": K,
             "pieces": pieces(w)} for K, w in sorted(day_windows(day).items()) for r, t in (("call", "CE"), ("put", "PE"))]


def _hms(s: int) -> str:
    return (datetime(2000, 1, 1, 9, 15) + timedelta(seconds=s)).strftime("%H:%M:%S")


def download(b) -> Dict:
    """Newest day first; stops at the shared daily cap and continues the next evening (finished files are kept)."""
    out = {"days_done": 0, "stopped": None}
    for day in sorted(exam_days(), reverse=True):
        if done(day):
            continue
        if not index_ok(day):
            x = bh._idx_range(b, date.fromisoformat(day))
            if not index_ok(day):
                return {**out, "stopped": f"{day} index: {x if isinstance(x, str) else 'minutes missing in both sources'}"}
        d = ROOT / day
        d.mkdir(parents=True, exist_ok=True)
        for inst in plan(day):
            p = d / f"{inst['name']}.csv.gz"
            if p.exists():
                continue
            parts = []
            for a, z in inst["pieces"]:
                df, st = bh.fetch(b, inst, date.fromisoformat(day), _hms(a), _hms(z))
                if df is None:
                    return {**out, "stopped": f"{day} {inst['name']}: {st}"}
                parts.append(df if len(df) else pd.DataFrame(columns=bh.COLS))
            tmp = p.with_suffix(".tmp")
            with gzip.open(tmp, "wt", newline="", encoding="utf-8") as f:
                pd.concat([x for x in parts if len(x)] or parts[:1], ignore_index=True).drop_duplicates("datetime").to_csv(f, index=False)
            tmp.replace(p)
        (d / "_complete").write_text(datetime.now().isoformat(timespec="seconds"))
        out["days_done"] += 1
    return out


def near_filter(day: str, minutes: List[int]) -> int:
    """How many of these real signal minutes sit close to the filter (see Guard)."""
    size, speed = index_state(load_index(day), *vix_and_days(day))
    return sum(bool(size[m] < SIZE_MIN + EDGE or speed[m] < SPEED_MIN + EDGE) for m in minutes)


# ─── proof on the used days ─────────────────────────────────────────────────────────────────────────────────────
def cut(book: Dict, w: Dict[int, List[Tuple[int, int]]]) -> Dict:
    """The book as the short download would have delivered it."""
    out = {}
    for (K, s), o in book.items():
        if K in w:
            keep = np.zeros(r1.N_SEC, bool)
            for a, b in w[K]:
                keep[a:b + 1] = True
            out[(K, s)] = {c: np.where(keep, x, np.nan) for c, x in o.items()}
    return out


def _parity_day(a):
    from ml_pipeline.research import move_reversal as mr
    day, vix, later = a
    px, book = r1.load_index(day), nd.load_book(day)[0]
    w = windows(px, vix, later)
    return mr.day_rows(day, px, book, later), mr.day_rows(day, px, cut(book, w), later), sum(2 * len(pieces(x)) for x in w.values())


def parity() -> int:
    from concurrent.futures import ProcessPoolExecutor
    from ml_pipeline.research import move_reversal as mr
    v, cal = mr.vix_before(), nd.calendar()["days"]
    days = [d for d in mr.build_days() if d not in r1.DAYS and v(d) >= mr.VIX_MIN]
    with ProcessPoolExecutor(5) as ex:
        R = list(ex.map(_parity_day, [(d, v(d), sum(d < x <= mr.expiry_of(d) for x in cal)) for d in days], chunksize=4))
    A, B = (pd.DataFrame([r for x in R for r in x[i]]) for i in (0, 1))
    ok = True
    for lim in (False, True):
        a, b = (mr.simulate(x, mr.fade_if(1.3), lim) for x in (A, B))
        same = len(a) == len(b) and a.equals(b)
        ok &= same
        print("loss limit" if lim else "plain rule", "| trades full", len(a), "short", len(b), "| identical:", same)
    fa, fb = A[A["fast"] >= 1.3], B[B["fast"] >= 1.3]
    print("signal minutes full", len(fa), "short", len(fb), "| calls a day", round(np.mean([x[2] for x in R]), 1), "over", len(days), "days")
    return 0 if ok else 1


def main(argv) -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    logging.disable(logging.INFO)
    c = argv[1] if len(argv) == 2 else ""
    if c == "parity":
        return parity()
    if c == "index":
        print(fetch_index())
        return 0
    if c == "count":
        ok = [d for d in exam_days() if index_ok(d)]
        n = [sum(len(i["pieces"]) for i in plan(d)) for d in ok]
        print("exam days", len(exam_days()), "index ready", len(n), "days without any call", sum(x == 0 for x in n), "calls", sum(n), "most in a day", max(n), "done", sum(map(done, exam_days())))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
