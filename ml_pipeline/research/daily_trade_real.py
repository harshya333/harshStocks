"""LH-3: the near miss of LH-2, tested ONCE on real option prices (owner: "Yes, test it", 23 Dec 2026). Research only.

RULES, written and committed BEFORE the single run. Exception: LH-2 closed all its versions; the owner allowed this one check.
Version: LH-2 "LightGBM, 20 min, one trade a day", nothing changed. Trained once on 2021-07-01..2024-06-30 (its usual three
         years), level = what 90 % of those days reached. It never saw a day of 2025 or 2026.
Days   : the 123 used 2026 days of MR-1's build (14 May - 15 Dec). They were used for OTHER rules, and the volatility scale
         KV was measured on them (size of moves only, no direction). NIFTY minutes from the app database, BANKNIFTY minutes
         from Angel for these dates only. Nothing after 15 Dec 2026 and no MR-1 exam day is read.
Trade  : the first minute 09:45..14:50 whose better side reaches the level and has prices on both sides: buy that ATM option.
Fills  : real Breeze 1-s prices as in MR-1: HIGH 2 s after the minute close plus Rs 0.25 (0.10 on expiry days), sell 20 min
         later at the LOW minus the same, today's charges, 1 lot of 65. Stress 0.40 / 0.25.
PASS   : trades on >= 80 % of days, mean >= Rs 100, both halves of the days > 0, stress > 0, total without the best day > 0,
         mean > the average of both sides, luck p <= 0.05 (20,000 day-by-day side flips). Anything else = FAIL, closed for good.
Power  : about 115 trades leave an uncertainty near +-Rs 180 a trade, so a PASS is support, not proof, and leads at most to
         paper signals with a separate owner yes.
Shown for description only: buying 60 s later, the estimated price of the same trades, months, VIX above / below 13.

CLI: python -m ml_pipeline.research.daily_trade_real fetch | check | run      (run once; refuses weekdays 09:00-15:45)
"""
import json
import logging
import math
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta
from typing import Dict, List

import numpy as np
import pandas as pd

from ml_pipeline.research import long_history as lh
from ml_pipeline.research import move_reversal as mr
from ml_pipeline.research import normal_day_fade as nd
from ml_pipeline.research import zero_dte_scalp1 as r1
from ml_pipeline.research import zero_dte_scalp2 as r2

SRC = lh.PROJECT_ROOT / "data" / "angel_history_2026"
OUT = lh.PROJECT_ROOT / "data" / "research_daily_trade_real"
TRAIN, HOLD = ("2021-07-01", "2024-06-30"), 20


def fetch() -> int:
    from ml_pipeline.research import long_history_download as dl
    logging.disable(logging.INFO)
    SRC.mkdir(parents=True, exist_ok=True)
    days = mr.build_days()
    a, end = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    while a <= end:
        b = min(a + timedelta(days=24), end)
        p = SRC / f"BANKNIFTY_{a}_{b}.pkl"
        for k in range(5):
            if p.exists():
                break
            r = dl.fl._candles(dl.SYMBOLS["BANKNIFTY"], "ONE_MINUTE", f"{a} 09:15", f"{b} 15:30")
            if r:
                pd.DataFrame([x[:6] for x in r], columns=dl.COLS).to_pickle(p)
            time.sleep(1 + 2 * k)
        assert p.exists(), (a, b)
        a = b + timedelta(days=1)
    print("files", len(list(SRC.glob("*.pkl"))))
    return 0


def days_2026() -> Dict[str, Dict]:
    want, v, cal = mr.build_days(), mr.vix_before(), nd.calendar()["days"]
    with sqlite3.connect(f"file:{r1.DB}?mode=ro", uri=True) as c:
        N = pd.read_sql("select timestamp ts, open, high, low, close from candles where symbol='NIFTY' and "
                        "timeframe='ONE_MINUTE' and timestamp>=? and timestamp<=?", c, params=(want[0], want[-1] + " 23:59:59"))
    B = pd.concat([pd.read_pickle(p) for p in sorted(SRC.glob("*.pkl"))], ignore_index=True)
    out, keep = [], set(want)
    for X in (N, B):
        X["day"] = X["ts"].str[:10]
        out.append(lh._grid(X[X["day"].isin(keep)].drop_duplicates("ts").sort_values("ts")))
    N, B = out
    L = {d: 0 if d in r1.DAYS else min(sum(d < x <= mr.expiry_of(d) for x in cal), 4) for d in want}
    return {d: {**N[d], "b": B[d]["c"], "vix": v(d), "L": L[d]} for d in want}


def picks(D: Dict[str, Dict], f, q: float) -> Dict[str, List]:
    """{day: [(minute, side), ...]} of every minute that reaches the level, in time order."""
    out = {}
    for d, x in D.items():
        T = lh.day_table(d, x)
        T = T[np.isfinite(T[lh.FEATS].to_numpy(float)).all(axis=1)]
        c, p = f(T[lh.FEATS]), f(lh.mirror(T[lh.FEATS]))
        on = np.maximum(c, p) >= q
        out[d] = [(int(m), 1 if a >= b else -1) for m, a, b in zip(T["m"][on], c[on], p[on])]
    return out


def model():
    T = lh.table("final")
    T = pd.concat([lh.table("dev"), T], ignore_index=True)
    T = T[(T["day"] >= TRAIN[0]) & (T["day"] <= TRAIN[1])]
    f = lh.fit(T, "L", HOLD)
    best = np.maximum(f(T[lh.FEATS]), f(lh.mirror(T[lh.FEATS])))
    return f, float(pd.Series(best).groupby(T["day"].to_numpy()).max().quantile(0.10))


def first_trade(day: str, px: np.ndarray, book: Dict, cand: List, expiry: bool) -> List[Dict]:
    slip, stress = mr.SLIP[expiry]
    for m, s in cand:
        K = int(math.floor(px[m] / 50 + 0.5)) * 50
        a, b = book.get((K, "CE" if s > 0 else "PE")), book.get((K, "PE" if s > 0 else "CE"))
        if a is None or b is None:
            continue
        e = m * 60 + r1.DELAY_S
        r = {"day": day, "m": m, "side": s, "K": K, "expiry": expiry, "rs": mr.trade(a, e, slip)[0], "other": mr.trade(b, e, slip)[0],
             "stress": mr.trade(a, e, stress)[0], "late60": mr.trade(a, e + 60, slip)[0], "entry": float(a["high"][e])}
        if all(np.isfinite(r[k]) for k in ("rs", "other", "stress")):
            return [{**r, "tries": cand.index((m, s)) + 1}]
    return []


def _job(a) -> List[Dict]:
    day, px, cand, expiry = a
    return first_trade(day, px, r2.load_book(day) if expiry else nd.load_book(day)[0], cand, expiry)


def verdict(P: pd.DataFrame, days: List[str]) -> Dict:
    a, by, h = lh.measure(P), P.groupby("day")["rs"].sum(), P["day"].isin(days[:(len(days) + 1) // 2])
    r = {"n": a["n"], "days_share": P["day"].nunique() / len(days), "mean": a["mean"], "total": a["total"], "win": a["win"],
         "half1": float(P["rs"][h].mean()), "half2": float(P["rs"][~h].mean()), "stress": a["stress"], "random": a["random"],
         "without_best_day": float(by.sum() - by.max()), "worst": a["worst"], "luck_p": lh.luck_p(P)}
    ok = (r["days_share"] >= 0.8 and r["mean"] >= 100 and r["half1"] > 0 and r["half2"] > 0 and r["stress"] > 0
          and r["without_best_day"] > 0 and r["mean"] > r["random"] and r["luck_p"] <= 0.05)
    return {"verdict": "PASS" if ok else "FAIL", **r}


def check() -> int:
    """Data only: no pick, no result."""
    D = days_2026()
    bad = {d: (int(np.isfinite(x["c"]).sum()), int(np.isfinite(x["b"]).sum())) for d, x in D.items()
           if np.isfinite(x["c"]).sum() < 370 or np.isfinite(x["b"]).sum() < 370}
    T = pd.concat([lh.day_table(d, x)[lh.FEATS] for d, x in D.items()])
    print("days", len(D), "days with missing minutes", bad, "| usable minutes", int(np.isfinite(T.to_numpy(float)).all(1).sum()), "of", len(T))
    O = lh.table("final")[lh.FEATS]
    print(pd.DataFrame({"2022-24 mean": O.mean(), "2026 mean": T.mean(), "2022-24 sd": O.std(), "2026 sd": T.std()}).round(2).to_string())
    return 0


def run() -> int:
    if (OUT / "report.json").exists():
        print("Refused: this test was already run.")
        return 3
    D = days_2026()
    f, q = model()
    C = picks(D, f, q)
    with ProcessPoolExecutor(5) as ex:
        P = pd.DataFrame([r for p in ex.map(_job, [(d, D[d]["c"], C[d], D[d]["L"] == 0) for d in D], chunksize=5) for r in p])
    P["estimated"] = [float(lh.nets(D[p.day], np.array([p.m]), HOLD, int(p.side), lh.SLIP[bool(p.expiry)])[0][0]) for p in P.itertuples()]
    P["vix"] = P["day"].map(lambda d: D[d]["vix"])
    rep = {"run_at": datetime.now().isoformat(timespec="seconds"), "level": q, "days_with_a_pick": sum(map(bool, C.values())), **verdict(P, sorted(D))}
    OUT.mkdir(parents=True, exist_ok=True)
    P.to_csv(OUT / "trades.csv", index=False)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep, indent=1))
    g = lambda k: P.groupby(k)["rs"].agg(["size", "mean"]).round(0).T.to_string()
    print("60 s late", round(P["late60"].mean()), "| estimated price", round(P["estimated"].mean()), "| corr", round(P["rs"].corr(P["estimated"]), 3))
    print(g(P["day"].str[:7]), "\n", g(np.where(P["vix"] >= 13, "active", "calm")), "\n", g("side"), "\n", g("expiry"))
    return 0


def main(argv) -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    f = {"fetch": fetch, "check": check, "run": run}.get(argv[1] if len(argv) == 2 else "")
    if f is None:
        print(__doc__)
        return 1
    return f()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
