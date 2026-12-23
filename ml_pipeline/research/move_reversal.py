"""MR-1: "does a sharp NIFTY move turn back?" - buyer-only scalping algorithm, 20-minute hold (owner: "Yes, start
building", 22 Dec 2026). Research only: nothing in the app imports this; no order, no signal.

ALL RULES BELOW, INCLUDING THE FINAL EXAM, were written and committed BEFORE any version was compared.

Market   : trade only on ACTIVE days = last India VIX daily close before the day >= 13. (Chosen after seeing that the known
           rule earned Rs 906 a trade there and Rs 38 on calm days, so it may be partly luck; the exam decides.)
Moment   : each official 1-min NIFTY close 09:45..14:50 with |5-min move| >= the move the ATM straddle implies.
           size = that ratio; fast = realised volatility of the last 15 min / implied. ATM strike, nearest weekly.
Trade    : buy one lot of 65, CE or PE, never sell short; at most 4 a day, one at a time; hold 20 min.
           fade = buy against the move, follow = buy with it.
Fills    : r1 fills (HIGH of second T+2 in, LOW of the exit second out) plus Rs 0.25 a side, Rs 0.10 on expiry days;
           stress Rs 0.40 / 0.25. If no price exists at the exit second: first price in the next 60 s, else the last one.
           Charges always at today's rates (STT 0.15 %), also on old days.
V0       : the known rule. fade when fast >= 1.3.
V1 wide  : fade when fast >= 1.0.
V2 score : two ridge regressions (fade net, follow net, Rs per lot, clipped at +-3,000) on three inputs: size (capped
           at 3), fast (capped at 2.5), expiry day or not. RIDGE = 20, not tuned. Take the side with the higher predicted
           net if it is >= Rs 100, else NO TRADE. Training moments are 21 min apart.
V3 limit : the better of these with a loss limit: when the sale value is Rs 1,500 a lot below cost, sell 2 s later.

BUILD    : the 123 days already used by 0DTE-R1 and NDF-1, active ones only. V2 is walk-forward (trained on earlier days
           only, at least 30). Every version is judged on the same days, after the first 30.
CHOICE   : score = total Rs without its best day. V1 or V2 replaces V0 only if n >= 25, mean >= Rs 100, both halves of the
           days > 0, stress mean > 0 and score > V0's score; the higher score wins. Then the loss limit is added if it
           keeps >= 90 % of the score and makes the worst trade smaller. The winner is frozen (V2 refitted on all
           active build days) in frozen.json and never changed again.
EXAM     : once, when all are downloaded: active NON-expiry days 2024-07-08..2025-05-30 and the active non-expiry days
           before 2026-05-14 already on disk on 22 Dec 2026 (not 1 Nov 2024, an evening session). No build day is in it. V0 and the winner both sit it.
           PASS: n >= 40, mean >= Rs 100, both halves > 0, mean > random side, stress > 0, total without the best day > 0
           and luck p <= 0.025 (two rules, 20,000 day-by-day side flips). n < 40 = INCONCLUSIVE. Else FAIL, closed.
           Big-news days (NEWS) are shown separately, for description only. A PASS leads to paper trading, not money.
DATA WAY : amended 23 Dec 2026 on the owner's yes, before any price of the 156 days of 2024-25 was downloaded: their prices
           come only from the minutes that can hold a signal (`exam_fast`; identical trades on 69 used days). Their clock
           check is pooled by month, and the exam refuses if signals sit too close to that filter. Nothing else changed.
Known    : V0 was found on these build days, so the build numbers flatter it. Parts V, AR and AW (many-input models on moves)
           failed; this one has three inputs because only about 150 fast moves exist.

CLI: python -m ml_pipeline.research.move_reversal check | build | days | exam   (refuses weekdays 09:00-15:45)
"""
import json
import math
import os
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research import exam_fast as ef
from ml_pipeline.research import normal_day_fade as nd
from ml_pipeline.research import zero_dte_scalp1 as r1
from ml_pipeline.research import zero_dte_scalp2 as r2

OUT = r1.PROJECT_ROOT / "data" / "research_move_reversal"
FROZEN = Path(__file__).resolve().parent / "move_reversal_frozen.json"
VIX_MIN, HOLD_S, MAX_DAY, SPACING_M = 13.0, 1200, 4, 21
SLIP = {False: (0.25, 0.40), True: (0.10, 0.25)}                    # expiry day? -> (normal, stress) Rs a side
CHARGE_DAY = "2026-12-22"
RIDGE, CLIP_RS, MIN_PRED, WARMUP = 20.0, 3000.0, 100.0, 30
LOSS_RS = 1500.0
MIN_N_BUILD, MIN_N_EXAM, MIN_RS, MAX_P, KEEP = 25, 40, 100.0, 0.025, 0.90
EVENING_ONLY = ("2024-11-01",)                                       # Diwali: one-hour evening session, no normal trading
OLD_LAST, HIST = "2026-05-13", ("2024-07-08", "2025-05-30")
NEWS = ("2024-07-23", "2024-08-08", "2024-10-09", "2024-11-06", "2024-12-06", "2025-02-01", "2025-02-07",
        "2025-04-07", "2025-04-09", "2026-12-04")                    # Budget, RBI policy, US election, tariff shock


# ─── days ───────────────────────────────────────────────────────────────────────────────────────────────────────
def vix_before() -> Callable[[str], float]:
    with sqlite3.connect(f"file:{r1.DB}?mode=ro", uri=True) as c:
        rows = c.execute("select substr(timestamp,1,10), close from candles where symbol='INDIAVIX' and timeframe in "
                         "('ONE_DAY','DAILY','1D') order by 1").fetchall()
    d, v = np.array([r[0] for r in rows]), np.array([float(r[1]) for r in rows])

    def f(day: str) -> float:
        i = int(np.searchsorted(d, day)) - 1                         # strictly before the day
        return float(v[i]) if i >= 0 else float("nan")
    return f


def build_days() -> List[str]:
    return sorted(list(r1.DAYS) + nd.test_days(nd.calendar()))


def exam_days() -> List[str]:
    """Active non-expiry exam days. The list is frozen by `build` (frozen.json) and never recomputed after that."""
    cal, v = nd.calendar(), vix_before()
    ex = set(cal["expiries"])
    hist = [d for d in cal["days"] if HIST[0] <= d <= HIST[1]]
    old = [p.parent.name for p in nd.DATA.glob("*/_complete") if HIST[1] < p.parent.name <= OLD_LAST]
    return sorted(d for d in set(hist) | set(old) if d not in ex and d not in EVENING_ONLY and v(d) >= VIX_MIN)


def expiry_of(day: str) -> str:
    if ef.done(day):
        return ef.expiry(day).isoformat()
    e = {p.name.split("_")[2][:10] for p in nd.DATA.joinpath(day).glob("[CP]E_*.csv.gz")}
    assert len(e) == 1, (day, e)
    return e.pop()


def load_index(day: str) -> np.ndarray:
    """Official 1-min closes from the DB; for days the DB does not have, Breeze's official 1-min NIFTY bars."""
    px = r1.load_index(day)
    if np.isfinite(px[1:357]).sum() < nd.MIN_INDEX and (ef.INDEX / f"{day}.csv").exists():
        return ef.load_index(day)
    p = nd.DATA / day / "IDX_1m.csv.gz"
    if np.isfinite(px[1:357]).sum() < nd.MIN_INDEX and p.exists():
        px, d = np.full(r1.N_MIN + 1, np.nan), pd.read_csv(p)
        for ts, c in zip(pd.to_datetime(d["datetime"]), pd.to_numeric(d["close"], errors="coerce")):
            m = ts.hour * 60 + ts.minute - 555
            if 0 <= m < r1.N_MIN:
                px[m + 1] = float(c)
    return px


def clock_pairs(px: np.ndarray, book: Dict) -> Dict[int, np.ndarray]:
    """{shift in minutes: pairs of 1-min changes of the index and of the option-implied forward}."""
    F = np.full(len(px), np.nan)
    for m in range(5, 355):
        if np.isfinite(px[m]):
            K = int(math.floor(px[m] / 50 + 0.5)) * 50
            if (K, "CE") in book and (K, "PE") in book:
                F[m] = K + book[(K, "CE")]["close"][m * 60 - 1] - book[(K, "PE")]["close"][m * 60 - 1]
    c = {}
    for s in (-1, 0, 1):
        a, b = np.diff(px[10:340]), np.diff(F[10 + s:340 + s])
        ok = np.isfinite(a) & np.isfinite(b)
        c[s] = np.column_stack([a[ok], b[ok]])
    return c


def same_clock(pairs: List[Dict[int, np.ndarray]]) -> bool:
    c = {}
    for s in (-1, 0, 1):
        x = np.vstack([p[s] for p in pairs])
        c[s] = np.corrcoef(x[:, 0], x[:, 1])[0, 1] if len(x) > 100 else -1.0
    return c[0] == max(c.values()) and c[0] > 0.5


def aligned(px: np.ndarray, book: Dict) -> bool:
    """The index minutes and the option seconds must tell the same time: 1-min changes of the index match the option-
    implied forward best at a shift of zero minutes."""
    return same_clock([clock_pairs(px, book)])


# ─── one day -> one row per sharp-move minute, with the result of both sides ────────────────────────────────────
def _sell(low: np.ndarray, x: int, e: int) -> float:
    w = low[x:x + 61]
    w = w[np.isfinite(w)]
    if len(w):
        return float(w[0])
    w = low[e:x]
    w = w[np.isfinite(w)]
    return float(w[-1]) if len(w) else float("nan")


def trade(o: Dict, e: int, slip: float, loss_rs: Optional[float] = None):
    """(net Rs per lot, exit second) of buying at second e. NaN if there is no price to buy at."""
    buy = o["high"][e] + slip
    if not np.isfinite(buy):
        return float("nan"), e
    x = e + HOLD_S
    if loss_rs is not None:
        with np.errstate(invalid="ignore"):
            hit = np.flatnonzero((o["close"][e + 1:x - 2] - slip - buy) * r1.LOT <= -loss_rs)
        if len(hit):
            x = e + 1 + int(hit[0]) + 2
    sell = max(_sell(o["low"], x, e) - slip, 0.05)
    return float(r1.LOT * (sell - buy - float(costs.charges_per_unit(buy, sell, CHARGE_DAY)))), x


def day_rows(day: str, px: np.ndarray, book: Dict, later: int) -> List[Dict]:
    st = nd.spread_over_trading_time(r1.states(px, book), later)
    slip, stress = SLIP[later == 0]
    rows = []
    for m, s in st.items():
        mv, need = s["mv5"], s["iv"] * math.sqrt(300)
        if not (np.isfinite(mv) and np.isfinite(s["ratio"]) and mv != 0 and abs(mv) >= need):
            continue
        e = m * 60 + r1.DELAY_S
        r = {"day": day, "m": m, "K": s["K"], "expiry": later == 0, "up": mv > 0, "size": abs(mv) / need, "fast": s["ratio"]}
        for tag, side in (("fade", "PE" if mv > 0 else "CE"), ("follow", "CE" if mv > 0 else "PE")):
            o = book[(s["K"], side)]
            r[f"{tag}_side"] = side
            r[f"{tag}_net"], _ = trade(o, e, slip)
            r[f"{tag}_stress"], _ = trade(o, e, stress)
            r[f"{tag}_lim"], r[f"{tag}_lim_x"] = trade(o, e, slip, LOSS_RS)
            r[f"{tag}_lim_stress"], _ = trade(o, e, stress, LOSS_RS)
        if np.isfinite(r["fade_net"]) and np.isfinite(r["follow_net"]):
            rows.append(r)
    return rows


def short_book(day: str) -> Dict:
    return nd.load_book(day, ef.ROOT)[0] if any((ef.ROOT / day).glob("[CP]E_*.csv.gz")) else {}


def check_short(R: pd.DataFrame, days: List[str]) -> Optional[str]:
    """Why the short download cannot be used, or None. Looks at clocks and signal minutes only, never at money."""
    months: Dict[str, List] = {}
    for d in days:
        months.setdefault(d[:7], []).append(clock_pairs(load_index(d), short_book(d)))
    bad = [k for k, x in months.items() if sum(len(p[0]) for p in x) > 100 and not same_clock(x)]
    if bad or not same_clock([p for x in months.values() for p in x]):
        return f"index and option clocks disagree {bad}"
    S = R[R["day"].isin(days) & (R["fast"] >= 1.3)]
    near = sum(ef.near_filter(d, g["m"].tolist()) for d, g in S.groupby("day"))
    if near > ef.EDGE_SHARE * len(S):
        return f"{near} of {len(S)} signal minutes sit close to the download filter: widen it first"
    return None


def _job(a) -> List[Dict]:
    day, later, exam = a
    px = load_index(day) if exam else r1.load_index(day)
    if exam and ef.done(day):                                        # short download: clocks are checked by month in exam()
        return day_rows(day, px, short_book(day), later)
    book = r2.load_book(day) if later == 0 else nd.load_book(day)[0]
    if exam:
        assert aligned(px, book), f"{day}: index and option clocks disagree"
    return day_rows(day, px, book, later)


def rows_for(days: List[str], exam: bool = False) -> pd.DataFrame:
    cal = nd.calendar()["days"]
    jobs = []
    for d in days:
        if d in r1.DAYS:
            jobs.append((d, 0, exam))
        else:
            e = expiry_of(d)
            jobs.append((d, sum(d < x <= e for x in cal), exam))
    with ProcessPoolExecutor(max(1, min(6, (os.cpu_count() or 4) - 2))) as ex:
        return pd.DataFrame([r for p in ex.map(_job, jobs, chunksize=3) for r in p])


# ─── versions ───────────────────────────────────────────────────────────────────────────────────────────────────
def fade_if(fast_min: float) -> Callable[[Dict], Optional[str]]:
    return lambda r: "fade" if r["fast"] >= fast_min else None


def features(R: pd.DataFrame) -> np.ndarray:
    return np.column_stack([np.minimum(R["size"], 3.0) - 1.0, np.minimum(R["fast"], 2.5) - 1.0, R["expiry"].astype(float)])


def spaced(R: pd.DataFrame) -> pd.DataFrame:
    keep, last = [], {}
    for i, d, m in zip(R.index, R["day"], R["m"]):
        if m - last.get(d, -999) >= SPACING_M:
            keep.append(i)
            last[d] = m
    return R.loc[keep]


def fit(R: pd.DataFrame) -> Dict:
    T = spaced(R)
    X = features(T)
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd = np.where(sd > 1e-9, sd, 1.0)
    Z = (X - mu) / sd
    out = {"mu": mu.tolist(), "sd": sd.tolist(), "n": int(len(T))}
    for tag in ("fade", "follow"):
        y = T[f"{tag}_net"].clip(-CLIP_RS, CLIP_RS).to_numpy(float)
        out[tag] = [float(y.mean())] + np.linalg.solve(Z.T @ Z + RIDGE * np.eye(3), Z.T @ (y - y.mean())).tolist()
    return out


def score_with(model: Dict) -> Callable[[Dict], Optional[str]]:
    mu, sd = np.array(model["mu"]), np.array(model["sd"])

    def f(r):
        z = (np.array([min(r["size"], 3.0) - 1.0, min(r["fast"], 2.5) - 1.0, float(r["expiry"])]) - mu) / sd
        p = {t: model[t][0] + float(np.dot(model[t][1:], z)) for t in ("fade", "follow")}
        best = max(p, key=p.get)
        return best if p[best] >= MIN_PRED else None
    return f


def simulate(R: pd.DataFrame, choose: Callable[[Dict], Optional[str]], limit: bool = False) -> pd.DataFrame:
    out, sfx = [], "_lim" if limit else "_net"
    for day, g in R.groupby("day", sort=True):
        free, n = 0, 0
        for r in g.sort_values("m").to_dict("records"):
            if n >= MAX_DAY or r["m"] * 60 < free:
                continue
            t = choose(r)
            if t is None:
                continue
            o = "follow" if t == "fade" else "fade"
            out.append({"day": day, "m": r["m"], "K": r["K"], "how": t, "side": r[f"{t}_side"], "size": r["size"],
                        "fast": r["fast"], "expiry": r["expiry"], "rs": r[f"{t}{sfx}"], "other": r[f"{o}{sfx}"],
                        "stress": r[f"{t}_lim_stress" if limit else f"{t}_stress"]})
            n += 1
            free = r[f"{t}_lim_x"] if limit else r["m"] * 60 + r1.DELAY_S + HOLD_S
    return pd.DataFrame(out, columns=["day", "m", "K", "how", "side", "size", "fast", "expiry", "rs", "other", "stress"])


def walk_forward(R: pd.DataFrame, days: List[str], limit: bool = False) -> pd.DataFrame:
    parts = []
    for i in range(WARMUP, len(days)):
        past, today = R[R["day"].isin(days[:i])], R[R["day"] == days[i]]
        if len(today) and len(past):
            T = simulate(today, score_with(fit(past)), limit)
            if len(T):
                parts.append(T)
    return pd.concat(parts, ignore_index=True) if parts else simulate(R.iloc[:0], lambda r: None)


# ─── judging ────────────────────────────────────────────────────────────────────────────────────────────────────
def measure(T: pd.DataFrame, days: List[str]) -> Dict:
    if not len(T):
        return {"n": 0, "mean": 0.0, "total": 0.0, "score": 0.0}
    m = lambda x: float(x.mean()) if len(x) else float("nan")
    rs, by, h = T["rs"], T.groupby("day")["rs"].sum(), T["day"].isin(days[:(len(days) + 1) // 2])
    c = np.concatenate([[0.0], rs.cumsum().to_numpy()])
    news = T["day"].isin(NEWS)
    return {"n": int(len(T)), "days_traded": int(T["day"].nunique()), "mean": m(rs), "total": float(rs.sum()),
            "score": float(rs.sum() - max(by.max(), 0.0)), "win": m(rs > 0), "half1": m(rs[h]), "half2": m(rs[~h]),
            "random": m((rs + T["other"]) / 2), "stress": m(T["stress"]), "worst": float(rs.min()),
            "drawdown": float((np.maximum.accumulate(c) - c).max()), "fade_share": m(T["how"] == "fade"),
            "without_news_days": m(rs[~news]), "news_trades": int(news.sum())}


def choose_winner(M: Dict[str, Dict]) -> str:
    """M has V0, V1, V2 and each with '+limit'. Applies CHOICE exactly."""
    def ok(k):
        a = M[k]
        return (a["n"] >= MIN_N_BUILD and a["mean"] >= MIN_RS and a["half1"] > 0 and a["half2"] > 0 and a["stress"] > 0
                and a["score"] > M["V0"]["score"])
    good = [k for k in ("V1", "V2") if ok(k)]
    best = max(good, key=lambda k: M[k]["score"]) if good else "V0"
    lim = M[best + "+limit"]
    if M[best]["score"] > 0 and lim["score"] >= KEEP * M[best]["score"] and lim["worst"] > M[best]["worst"]:
        return best + "+limit"
    return best


def exam_verdict(T: pd.DataFrame, days: List[str]) -> Dict:
    a = measure(T, days)
    if a["n"]:
        a["luck_p"] = nd.luck_p(T.rename(columns={"rs": "net"}))
    if a["n"] < MIN_N_EXAM:
        return {"verdict": "INCONCLUSIVE", **a}
    ok = (a["mean"] >= MIN_RS and a["half1"] > 0 and a["half2"] > 0 and a["mean"] > a["random"] and a["stress"] > 0
          and a["score"] > 0 and a["luck_p"] <= MAX_P)
    return {"verdict": "PASS" if ok else "FAIL", **a}


def player(name: str, model: Optional[Dict]) -> Callable[[Dict], Optional[str]]:
    return {"V0": fade_if(1.3), "V1": fade_if(1.0)}.get(name[:2]) or score_with(model)


# ─── commands ───────────────────────────────────────────────────────────────────────────────────────────────────
def build_rows() -> pd.DataFrame:
    p = OUT / "build_rows.pkl"
    if p.exists():
        return pd.read_pickle(p)
    R = rows_for(build_days())
    OUT.mkdir(parents=True, exist_ok=True)
    R.to_pickle(p)
    return R


def check() -> int:
    """V0 on ALL 123 days (calm ones too) must reproduce the 53 known trades. Prints nothing about V1-V3."""
    T = simulate(build_rows(), fade_if(1.3))
    A = pd.read_csv(r1.OUT / "trades.csv")
    K = pd.concat([A[A["version"] == "FADE-5m-FAST-hold20"], pd.read_csv(nd.OUT / "trades.csv")]).sort_values(["day", "m"])
    same = (len(T) == len(K) and (T["day"].values == K["day"].values).all() and (T["m"].values == K["m"].values).all()
            and (T["side"].values == K["side"].values).all() and np.allclose(T["rs"], K["net"] * r1.LOT, atol=1e-6))
    print("known trades", len(K), "reproduced", len(T), "identical:", bool(same), "mean Rs", round(T["rs"].mean(), 2))
    return 0 if same else 1


def build() -> int:
    if FROZEN.exists():
        print("Refused: the versions were already compared and the winner is frozen.")
        return 3
    v, R = vix_before(), build_rows()
    days = [d for d in build_days() if v(d) >= VIX_MIN]
    R, ev = R[R["day"].isin(days)], days[WARMUP:]
    E, M, tr = R[R["day"].isin(ev)], {}, []
    for name in ("V0", "V1", "V2"):
        for lim in (False, True):
            T = walk_forward(R, days, lim) if name == "V2" else simulate(E, player(name, None), lim)
            k = name + ("+limit" if lim else "")
            M[k] = measure(T, ev)
            tr.append(T.assign(version=k))
    win, model, xd = choose_winner(M), fit(R), exam_days()
    out = {"built_at": datetime.now().isoformat(timespec="seconds"), "active_build_days": len(days), "judged_days": len(ev),
           "winner": win, "model": model, "versions": M, "exam_days": xd}
    pd.concat(tr).to_csv(OUT / "build_trades.csv", index=False)
    FROZEN.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("active build days", len(days), "judged on", len(ev), ev[0], ev[-1], "| exam days", len(xd))
    print(pd.DataFrame(M).T.round(2).to_string())
    print("WINNER:", win, "\nmodel:", json.dumps(model))
    return 0


def _ready(d: str) -> bool:
    return ((nd.DATA / d / "_complete").exists() or ef.done(d)) and int(np.isfinite(load_index(d)[1:357]).sum()) >= nd.MIN_INDEX


def exam() -> int:
    f = json.loads(FROZEN.read_text(encoding="utf-8"))
    if (OUT / "exam_report.json").exists():
        print("Refused: the exam was already taken.")
        return 3
    days = f["exam_days"]
    assert not set(days) & set(build_days())
    miss = [d for d in days if not _ready(d)]
    if miss:
        print("Refused: exam days still missing:", len(miss), "of", len(days))
        return 5
    R = rows_for(days, exam=True)
    short = [d for d in days if ef.done(d)]
    why = check_short(R, short) if short else None
    if why:
        print("Refused:", why)
        return 6
    rep, tr = {}, []
    for k in dict.fromkeys(("V0", f["winner"])):
        T = simulate(R, player(k, f["model"]), k.endswith("+limit"))
        rep[k] = exam_verdict(T, days)
        tr.append(T.assign(version=k))
    pd.concat(tr).to_csv(OUT / "exam_trades.csv", index=False)
    (OUT / "exam_report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep, indent=1))
    return 0


def main(argv) -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    if argv[1:] == ["days"]:
        d = exam_days()
        print(len(d), "exam days;", sum(x > HIST[1] for x in d), "after May 2025; ready", sum(map(_ready, d)))
        return 0
    cmd = {"check": check, "build": build, "exam": exam}.get(argv[1] if len(argv) == 2 else "")
    if cmd is None:
        print(__doc__)
        return 1
    return cmd()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
