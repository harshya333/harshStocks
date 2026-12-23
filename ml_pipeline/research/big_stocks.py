"""BS-1: do the big stocks behind a sharp NIFTY move tell whether it turns back? (owner, 23 Dec 2026: "Yes, test it").
Research only, buyer only; nothing in the app imports this. ALL RULES were written and committed BEFORE any stock candle
was downloaded.

New data: official 1-min candles (price AND traded volume) of the ten heavy NIFTY stocks the app already records. The index
         candle has no volume. Earlier heavy-stock tests (Parts AD, AF, Y) forecast direction at any moment on about 9 days;
         this asks another question: a sharp 5-min move has happened, does it turn back or go on?
Ideas  : (1) most stocks moved = a rush that turns back; one or two moved = news that stays. (2) A move on heavy volume is
         forced trading that turns back; a move on light volume is not (Campbell, Grossman, Wang 1993). The opposite of each
         is tested too.
Measures at every minute close, from past minutes only, over the same 5 minutes as the NIFTY move R:
  broad : average over the stocks of (stock move / R), each capped to 0..1. 1 = every stock moved as much as NIFTY.
  vol   : median over the stocks of (5-min volume / the average volume of the same 5 minutes on the last 10 sessions; at
          least 5 sessions, none older than 20 days). Both need at least 8 of the 10 stocks.
Days   : DEV = Jan 2022 - Jun 2023. FINAL = Jul 2023 - Jun 2024 (LH-1 estimated option prices) and the 123 used 2026 days
         with REAL Breeze prices. Before 2022 fast moves behaved differently (LH-1), so those years are not used. The index
         side of all these days was seen before, the stocks were not. Jul 2024 - 13 May 2026 is never requested (MR-1 exam,
         reserved days). If Angel's history starts after Jan 2022 the DEV days are fewer; under 250 days = STOP.
Family : 128 versions = fade / follow x speed all / slow (< 1.3, what MR-1 skips) x size >= 1 / 1.5 x VIX any / >= 13 x
         filter broad, narrow, volhigh, vollow (top / bottom third) or broad / narrow with volhigh / vollow (halves).
         Thirds and halves come from the DEV sharp moves, without looking at money. Exit 20 min or the Rs 1,500 loss limit,
         at most 4 trades a day, one at a time, 1 lot, all charges and slippage as in LH-1 / MR-1.
DEV    : eligible = n >= 60, mean >= Rs 100, 2022 H1, 2022 H2 and 2023 H1 each > 0, stress > 0, total without the best 5
         days > 0, and at least Rs 50 better than the same version without the stock filter. The highest total without its
         best 5 days is frozen. Nothing eligible = NO RULE, and FINAL stays closed.
FINAL  : once. n < 40 (2023-24) or < 20 (2026) = INCONCLUSIVE. PASS: in BOTH parts mean >= Rs 100 and stress > 0; together
         total without the best 5 days > 0, better than without the stock filter, luck p <= 0.01. Else FAIL, closed.
After  : a PASS only leads to asking the owner about paper signals and a check on fresh days. MR-1 and its exam do not change.

CLI: python -m ml_pipeline.research.big_stocks check | download | dev | final        (refuses weekdays 09:00-15:45)
"""
import json
import logging
import math
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

from ml_pipeline.research import best_fade as bf
from ml_pipeline.research import long_history as lh
from ml_pipeline.research import move_reversal as mr

SRC = lh.PROJECT_ROOT / "data" / "angel_stocks"
OUT = lh.PROJECT_ROOT / "data" / "research_big_stocks"
FROZEN = Path(__file__).resolve().parent / "big_stocks_frozen.json"
SPANS, STEP = ((date(2021, 12, 15), date(2024, 6, 30)), (date(2026, 5, 14), date(2026, 12, 15))), 25
DEV_END, W, MIN_STOCKS, BASE_DAYS, BASE_MIN, BASE_AGE = "2023-06-30", 5, 8, 10, 5, 20
FILTERS = ("broad", "narrow", "volhigh", "vollow", "broad+volhigh", "broad+vollow", "narrow+volhigh", "narrow+vollow")
FAMILY = [dict(how=h, speed=s, size=z, vix=x, filter=g) for h in ("fade", "follow") for s in ("all", "slow")
          for z in (1.0, 1.5) for x in (0.0, 13.0) for g in FILTERS]


# ─── data ───────────────────────────────────────────────────────────────────────────────────────────────────────
def jobs(spans=SPANS) -> List:
    from ml_pipeline.tick_stream import HEAVY_TOKENS
    out = []
    for a, end in spans:
        while a <= end:
            b = min(a + timedelta(days=STEP - 1), end)
            out += [(n.replace("-EQ", ""), t, a, b) for t, n in HEAVY_TOKENS.items()]
            a = b + timedelta(days=1)
    return out


def allowed(d: str) -> bool:
    return any(a.isoformat() <= d <= b.isoformat() for a, b in SPANS)


def read(token: str, a: date, b: date, tries: int = 6, ok=allowed) -> pd.DataFrame:
    from ml_pipeline import fade_live as fl
    assert ok(a.isoformat()) and ok(b.isoformat())
    for k in range(tries):
        try:
            r = fl._candles(token, "ONE_MINUTE", f"{a} 09:15", f"{b} 15:30")
            if r:
                d = pd.DataFrame([x[:6] for x in r], columns=["ts", "open", "high", "low", "close", "volume"])
                assert d["ts"].str[:10].map(ok).all()
                return d
        except (OSError, ValueError) as e:                                          # network error or a bad answer
            print("retry", a, type(e).__name__, flush=True)
        time.sleep(3 * (k + 1))
    raise RuntimeError(f"no candles for {a}..{b}")


def download(src: Path = SRC, spans=SPANS, ok=allowed) -> int:
    src.mkdir(parents=True, exist_ok=True)
    J = jobs(spans)
    for i, (s, t, a, b) in enumerate(J):
        p = src / f"{s}_{a}_{b}.pkl"
        if not p.exists():
            d = read(t, a, b, ok=ok)
            tmp = p.with_suffix(".tmp")
            d.to_pickle(tmp)
            tmp.replace(p)
            time.sleep(0.6)
        if i % 50 == 0:
            print(i, "of", len(J), s, a, flush=True)
    print("done", len(J), "files")
    return 0


def check() -> int:
    """Does the free feed go back far enough? One small request a stock, no result looked at."""
    for s, t, a, _ in jobs()[:10]:
        d = read(t, a, a + timedelta(days=6), 3)
        print(s, "days", d["ts"].str[:10].nunique(), "first", d["ts"].iloc[0][:16], "rows", len(d), "volume > 0:", round((d["volume"] > 0).mean(), 3))
        time.sleep(0.6)
    return 0


def stock_grid(d: pd.DataFrame) -> Dict[str, Dict[str, np.ndarray]]:
    """{day: c, v}; c[m] = price known m minutes after 09:15 (last known one if a minute had no trade), v[m] = the volume
    of the last W minutes up to m."""
    d = d.drop_duplicates("ts").sort_values("ts")
    d = d.assign(day=d["ts"].str[:10], k=d["ts"].str[11:13].astype(int) * 60 + d["ts"].str[14:16].astype(int) - 555)
    d, out = d[(d["k"] >= 0) & (d["k"] < lh.NMIN)], {}
    for day, g in d.groupby("day", sort=True):
        if len(g) < 300:
            continue
        c, v, k = np.full(lh.NMIN + 1, np.nan), np.zeros(lh.NMIN + 1), g["k"].to_numpy() + 1
        c[k], v[k] = g["close"], g["volume"]
        s = np.concatenate([[0.0], np.cumsum(v)])
        w = np.full(lh.NMIN + 1, np.nan)
        w[W:] = s[W + 1:] - s[1:-W]
        out[day] = {"c": pd.Series(c).ffill().to_numpy(), "v": w}
    return out


def base_volume(G: Dict[str, Dict], day: str) -> np.ndarray:
    """Average 5-min volume of the same minutes on the sessions before `day`."""
    old = (date.fromisoformat(day) - timedelta(days=BASE_AGE)).isoformat()
    past = [d for d in G if old <= d < day][-BASE_DAYS:]
    return np.mean([G[d]["v"] for d in past], axis=0) if len(past) >= BASE_MIN else np.full(lh.NMIN + 1, np.nan)


def measures(c: np.ndarray, m: np.ndarray, S: List[Dict]) -> Dict[str, np.ndarray]:
    """broad and vol at minutes m; S = one {c, v, base} for each stock that has this day."""
    if len(S) < MIN_STOCKS:
        return {"broad": np.full(len(m), np.nan), "vol": np.full(len(m), np.nan)}
    with np.errstate(divide="ignore", invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        R = np.log(c[m] / c[m - W])
        a = np.stack([np.clip(np.log(s["c"][m] / s["c"][m - W]) / R, 0, 1) for s in S])
        v = np.stack([s["v"][m] / np.where(s["base"][m] > 0, s["base"][m], np.nan) for s in S])
        f = lambda x, g: np.where(np.isfinite(x).sum(axis=0) >= MIN_STOCKS, g(x, axis=0), np.nan)
        return {"broad": f(a, np.nanmean), "vol": f(v, np.nanmedian)}


def add_stocks(T: pd.DataFrame, C: Dict[str, np.ndarray], G: Dict[str, Dict]) -> pd.DataFrame:
    parts = []
    for day, g in T.groupby("day", sort=True):
        S = [{**x[day], "base": base_volume(x, day)} for x in G.values() if day in x]
        parts.append(g.assign(**measures(C[day], g["m"].to_numpy(), S)))
    return pd.concat(parts, ignore_index=True).dropna(subset=["broad", "vol"]).reset_index(drop=True)


KEEP = ["day", "m", "L", "vix", "r5", "sp15"] + [f"{n}lim{x}" for n in ("ce", "pe") for x in ("", "s", "x")]


def _real_day(job) -> pd.DataFrame:
    """The sharp moves of one 2026 day with real option prices (same fills as best_fade._real_day)."""
    day, D = job
    T = lh.day_table(day, D)[["day", "m", "L", "vix", "r5", "sp15"]]
    T = T[(T["r5"].abs() >= 1) & np.isfinite(T["sp15"])].reset_index(drop=True)
    ex = D["L"] == 0
    book, (slip, stress), rows = (bf.r2.load_book(day) if ex else bf.nd.load_book(day)[0]), mr.SLIP[ex], []
    for m in T["m"]:
        K, e, r = int(math.floor(D["c"][m] / 50 + 0.5)) * 50, m * 60 + bf.r1.DELAY_S, {}
        for n, s in (("ce", "CE"), ("pe", "PE")):
            o = book.get((K, s))
            a, x = bf.real_trade(o, e, 1200, slip, mr.LOSS_RS) if o else (np.nan, e)
            r[f"{n}lim"], r[f"{n}limx"] = a, math.ceil(x / 60)
            r[f"{n}lims"] = bf.real_trade(o, e, 1200, stress, mr.LOSS_RS)[0] if o else np.nan
        rows.append(r)
    return pd.concat([T, pd.DataFrame(rows, columns=KEEP[6:])], axis=1)


@lru_cache(None)
def history() -> Dict[str, Dict]:
    return lh.load("final")


def table(part: str) -> pd.DataFrame:
    """'dev', 'A' (Jul 2023 - Jun 2024) or 'B' (2026, real prices): sharp moves only, with the stock measures."""
    names = sorted({p.name.split("_")[0] for p in SRC.glob("*.pkl")})
    G = {n: stock_grid(pd.concat([pd.read_pickle(p) for p in sorted(SRC.glob(f"{n}_*.pkl"))], ignore_index=True)) for n in names}
    assert len(G) == 10 and all(allowed(d) for x in G.values() for d in x)
    if part == "B":
        D = bf.d3.days_2026()
        with ProcessPoolExecutor(5) as ex:
            T = pd.concat([t for t in ex.map(_real_day, D.items(), chunksize=5) if len(t)], ignore_index=True)
    else:
        D, T = history(), lh.table("final")
        T = T[(T["r5"].abs() >= 1) & ((T["day"] <= DEV_END) == (part == "dev"))][KEEP]
    return add_stocks(T, {d: x["c"] for d, x in D.items()}, G)


# ─── rules ──────────────────────────────────────────────────────────────────────────────────────────────────────
def cuts(T: pd.DataFrame) -> Dict[str, List[float]]:
    return {k: [float(x) for x in T[k].quantile([1 / 3, 0.5, 2 / 3])] for k in ("broad", "vol")}


def side_of(T: pd.DataFrame, v: Dict, cut: Dict) -> np.ndarray:
    a, on = T["r5"].to_numpy(), (T["r5"].abs() >= v["size"]) & (T["vix"] >= v["vix"])
    if v["speed"] == "slow":
        on &= T["sp15"] < 1.3
    names = {"broad": ("broad", True), "narrow": ("broad", False), "volhigh": ("vol", True), "vollow": ("vol", False)}
    parts = [] if v["filter"] == "none" else v["filter"].split("+")
    for p in parts:
        k, high = names[p]
        lo, mid, hi = cut[k]
        if len(parts) == 2:
            on &= T[k] > mid if high else T[k] <= mid
        else:
            on &= T[k] >= hi if high else T[k] <= lo
    return np.where(on, np.sign(a) * (1 if v["how"] == "follow" else -1), 0).astype(int)


def trades(T: pd.DataFrame, v: Dict, cut: Dict) -> pd.DataFrame:
    return bf.play(T, side_of(T, v, cut), "lim")


def half(day: pd.Series) -> pd.Series:
    return day.str[:4] + np.where(day.str[5:7] <= "06", " H1", " H2")


def stats(P: pd.DataFrame) -> Dict:
    if not len(P):
        return {"n": 0, "mean": 0.0, "win": 0.0, "stress": 0.0, "random": 0.0, "total": 0.0, "less5": 0.0, "halves": {}}
    return {**{k: x for k, x in lh.measure(P).items() if k != "years"},
            "halves": {k: [len(g), round(float(g.mean()))] for k, g in P["rs"].groupby(half(P["day"]))}}


def plain(v: Dict) -> Dict:
    return {**v, "filter": "none"}


def eligible(a: Dict, base: Dict, halves=("2022 H1", "2022 H2", "2023 H1")) -> bool:
    return bool(a["n"] >= 60 and a["mean"] >= 100 and all(a["halves"].get(h, [0, 0])[1] > 0 for h in halves)
                and a["stress"] > 0 and a["less5"] > 0 and a["mean"] >= base["mean"] + 50)


def verdict(A: pd.DataFrame, B: pd.DataFrame, base: float) -> Dict:
    a, b, P = stats(A), stats(B), pd.concat([A, B], ignore_index=True)
    r = {"2023-24": a, "2026 real": b, "together": stats(P), "without_filter": base}
    if a["n"] < 40 or b["n"] < 20:
        return {"verdict": "INCONCLUSIVE", **r}
    p = lh.luck_p(P)
    ok = (min(a["mean"], b["mean"]) >= 100 and min(a["stress"], b["stress"]) > 0 and r["together"]["less5"] > 0
          and r["together"]["mean"] > base and p <= 0.01)
    return {"verdict": "PASS" if ok else "FAIL", "luck_p": p, **r}


def dev() -> int:
    if FROZEN.exists():
        print("Refused: the search was already run.")
        return 3
    T = table("dev")
    n = T["day"].nunique()
    print("DEV days with a sharp move and stock data:", n, T["day"].min(), "to", T["day"].max(), "| sharp minutes", len(T))
    if sum(T["day"].min() <= d <= DEV_END for d in history()) < 250:
        print("STOP: fewer than 250 DEV days")
        return 4
    cut = cuts(T)
    P = [trades(T, v, cut) for v in FAMILY]
    S, base = [stats(p) for p in P], [stats(trades(T, plain(v), cut)) for v in FAMILY]
    good = [i for i, v in enumerate(FAMILY) if eligible(S[i], base[i])]
    top = max(good, key=lambda i: S[i]["less5"]) if good else None
    luck = bf.family_p(P, S[top]["total"]) if good else (None, None)
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{**v, **s, "plain": b["mean"], "eligible": i in good} for i, (v, s, b) in enumerate(zip(FAMILY, S, base))]
                 ).to_csv(OUT / "dev_versions.csv", index=False)
    FROZEN.write_text(json.dumps({"run_at": datetime.now().isoformat(timespec="seconds"), "versions": len(FAMILY), "eligible": len(good),
                                  "cuts": cut, "winner": FAMILY[top] if good else None, "dev": S[top] if good else None,
                                  "dev_plain": base[top] if good else None, "dev_family_luck_p": luck[0]}, indent=1), encoding="utf-8")
    print("cuts", cut, "| mean > 0:", sum(s["mean"] > 0 for s in S), "of", len(S), "| eligible", len(good), "| family luck p", luck[0])
    for i in sorted(range(len(FAMILY)), key=lambda i: -S[i]["less5"])[:10]:
        print("*" if i in good else " ", list(FAMILY[i].values()), "n", S[i]["n"], "mean", round(S[i]["mean"]), "plain", round(base[i]["mean"]),
              "less5", round(S[i]["less5"]), S[i]["halves"])
    print("WINNER", FAMILY[top] if good else None)
    return 0


def final() -> int:
    p = OUT / "final_report.json"
    fz = json.loads(FROZEN.read_text(encoding="utf-8"))
    if p.exists() or not fz["winner"]:
        print("Refused: already run, or no winner.")
        return 3
    v, cut, T = fz["winner"], fz["cuts"], {k: table(k) for k in "AB"}
    P = {k: trades(T[k], v, cut) for k in "AB"}
    base = stats(pd.concat([trades(T[k], plain(v), cut) for k in "AB"], ignore_index=True))["mean"]
    rep = {"version": v, **verdict(P["A"], P["B"], base)}
    p.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    pd.concat(P.values()).to_csv(OUT / "final_trades.csv", index=False)
    print(json.dumps(rep, indent=1))
    return 0


def main(argv) -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    logging.disable(logging.INFO)
    f = {"check": check, "download": download, "dev": dev, "final": final}.get(argv[1] if len(argv) > 1 else "")
    if f is None:
        print(__doc__)
        return 1
    return f()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
