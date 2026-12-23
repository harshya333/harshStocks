"""MOM-1: an algorithm that learns when a rising (or falling) NIFTY keeps going, 2-3 paper trades a day (owner, 23 Dec 2026:
"at least 2 to 3 trades ... make the algorithm by yourself by studying the data on catching the rising momentum of nifty").
Research only, buyer only; nothing in the app imports this. ALL RULES were written and committed BEFORE any result.

Why it is not a repeat: LH-1, LH-2 and Part AW learned from the index alone and failed. This one also sees what the ten heavy
stocks do, minute by minute, over years: how many go the same way, whether they run ahead of NIFTY, and in which direction
their traded money flows. The stock candles were not opened when this was written.

Model  : predicts the net Rs of buying the ATM call for one lot; a put is the same function on the mirrored market.
         Inputs known at the minute close: the 18 LH-1 index inputs + 17 stock inputs (STOCK below).
Trade  : WITH = a call only while NIFTY is up over both 5 and 15 min, a put only while it is down over both (the owner's
         request); FREE = the model may take either side (comparison). At most 4 a day, one at a time, 09:45..14:50.
Level  : the lowest prediction worth trading is set so that the last half-year BEFORE the test gave 3 trades a day.
Learning: refitted every half-year on the three years before it, never on later days.
Family : 8 versions = ridge (R) / LightGBM (L) x WITH / FREE x exit 10 min / 20 min with the Rs 1,500 loss limit.
DEV    : 2022 H1, 2022 H2, 2023 H1. Eligible = at least 2 trades a day, mean >= Rs 50 after all charges, each half > 0,
         stress > 0, total without the best 5 days > 0, and better than the same version without the stock inputs.
         A WITH version is chosen before a FREE one; then the highest total without its best 5 days. None = NO RULE, FINAL
         stays closed.
FINAL  : once. (A) Jul 2023 - Jun 2024, estimated option prices; (B) the used 2026 days with REAL Breeze prices, learned on
         Jul 2021 - Jun 2024. PASS: in BOTH parts at least 2 trades a day, mean >= Rs 50, stress > 0; together total without
         the best 5 days > 0, better than random sides, luck p <= 0.01. Else FAIL, closed, not re-tuned.
Honest odds: low. Rules forced to trade every day lost about Rs 129 a trade before (LH-2); every trade starts about Rs 180
         behind. The index side of these days was seen before, the stocks were not. Jul 2024 - 13 May 2026 is never requested.
After  : even a PASS goes to the app only as paper signals and only with the owner's yes.

CLI: python -m ml_pipeline.research.momentum download | dev | final        (refuses weekdays 09:00-15:45)
"""
import json
import logging
import math
import sys
import warnings
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Dict, List, Tuple

import numpy as np
import pandas as pd

from ml_pipeline.research import best_fade as bf
from ml_pipeline.research import big_stocks as bs
from ml_pipeline.research import long_history as lh
from ml_pipeline.research import move_reversal as mr

OLD = lh.PROJECT_ROOT / "data" / "angel_stocks_old"
OLD_SPAN = ((date(2018, 12, 15), date(2021, 12, 14)),)
OUT = lh.PROJECT_ROOT / "data" / "research_momentum"
FROZEN = Path(__file__).resolve().parent / "momentum_frozen.json"
BANKS = ("HDFCBANK", "ICICIBANK", "AXISBANK", "SBIN")
WS, FW = (1, 3, 5, 15), (5, 15, 30)
S_SIGNED = [f"br{w}" for w in WS] + [f"ld{w}" for w in WS] + [f"bk{w}" for w in (5, 15)] + [f"fl{w}" for w in FW]
S_EVEN = [f"vr{w}" for w in FW] + ["disp"]
STOCK = S_SIGNED + S_EVEN
INDEX = list(lh.FEATS)
SIGNED = lh.SIGNED + S_SIGNED
PER_DAY, MIN_PER_DAY, MIN_RS = 3.0, 2.0, 50.0
FAMILY = [dict(kind=k, side=s, exit=x) for s in ("with", "free") for k in ("R", "L") for x in ("10", "lim")]
DEV = ("2022-01-01", "2022-07-01", "2023-01-01", "2023-07-01")
FIN = ("2023-07-01", "2024-01-01", "2024-07-01")


def old_ok(d: str) -> bool:
    return OLD_SPAN[0][0].isoformat() <= d <= OLD_SPAN[0][1].isoformat()


# ─── stock inputs ───────────────────────────────────────────────────────────────────────────────────────────────
def grid(d: pd.DataFrame) -> Dict[str, Tuple[np.ndarray, np.ndarray]]:
    """{day: (c, v)}; c[m] = last price known m minutes after 09:15, v[m] = shares traded in the minute that ended at m."""
    d = d.drop_duplicates("ts").sort_values("ts")
    d = d.assign(day=d["ts"].str[:10], k=d["ts"].str[11:13].astype(int) * 60 + d["ts"].str[14:16].astype(int) - 555)
    d, out = d[(d["k"] >= 0) & (d["k"] < lh.NMIN)], {}
    for day, g in d.groupby("day", sort=True):
        if len(g) >= 300:
            c, v, k = np.full(lh.NMIN + 1, np.nan), np.zeros(lh.NMIN + 1), g["k"].to_numpy() + 1
            c[k], v[k] = g["close"], g["volume"]
            out[day] = (pd.Series(c).ffill().to_numpy(), v)
    return out


def back(x: np.ndarray, w: int) -> np.ndarray:
    """Sum of the last w minutes up to m along the last axis (first w minutes: what there is)."""
    s = np.cumsum(x, axis=-1)
    s[..., w:] = s[..., w:] - s[..., :-w].copy()
    return s


def stock_table(G: Dict[str, Dict], ix: Dict[str, Dict]) -> pd.DataFrame:
    """The stock inputs for every minute of every day in ix = {day: {c, vix, L}}; only today up to m and earlier days."""
    names, m, parts, money = list(G), lh.MS, [], {}
    for day in sorted(set().union(*G.values())):
        S = [n for n in names if day in G[n]]
        if len(S) < bs.MIN_STOCKS:
            continue
        C, V = np.stack([G[n][day][0] for n in S]), np.stack([G[n][day][1] for n in S])
        with np.errstate(invalid="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            lr = np.log(C)
            rs = np.nan_to_num(V * C)
            tot = np.stack([back(rs.sum(axis=0), w) for w in FW])
            past = [money[d] for d in list(money)[-bs.BASE_DAYS:] if (date.fromisoformat(day) - date.fromisoformat(d)).days <= bs.BASE_AGE]
            money[day] = tot
            if len(past) < bs.BASE_MIN or day not in ix:
                continue
            D, base = ix[day], np.mean(past, axis=0)
            v = D["vix"] / 100 / math.sqrt(252 * lh.DAY_SEC) * lh.KV[D["L"]]
            li, bank = np.log(D["c"]), np.array([n in BANKS for n in S])
            step = np.sign(np.nan_to_num(np.diff(lr, axis=1, prepend=np.nan)))
            r, f = {"day": day, "m": m}, (step * rs).sum(axis=0)
            for w in WS:
                q, u = lr[:, m] - lr[:, m - w], v * math.sqrt(60 * w)
                r[f"br{w}"] = np.nanmean(np.sign(q), axis=0)
                r[f"ld{w}"] = (np.nanmean(q, axis=0) - (li[m] - li[m - w])) / u
                if w in (5, 15):
                    r[f"bk{w}"] = (np.nanmean(q[bank], axis=0) - np.nanmean(q[~bank], axis=0)) / u
                if w == 5:
                    r["disp"] = np.nanstd(q, axis=0) / u
            for i, w in enumerate(FW):
                r[f"fl{w}"], r[f"vr{w}"] = back(f, w)[m] / base[i][m], tot[i][m] / base[i][m]
        parts.append(pd.DataFrame(r))
    return pd.concat(parts, ignore_index=True).replace([np.inf, -np.inf], np.nan)


def load_stocks(folders: List[Path]) -> Dict[str, Dict]:
    names = sorted({p.name.split("_")[0] for p in bs.SRC.glob("*.pkl")})
    assert len(names) == 10
    return {n: grid(pd.concat([pd.read_pickle(p) for f in folders for p in sorted(f.glob(f"{n}_*.pkl"))], ignore_index=True)) for n in names}


# ─── learning ───────────────────────────────────────────────────────────────────────────────────────────────────
def mirror(X: pd.DataFrame) -> pd.DataFrame:
    Y, s = X.copy(), [c for c in X.columns if c in SIGNED]
    Y[s] = -X[s]
    Y["to_high"], Y["to_low"] = X["to_low"], X["to_high"]
    return Y


def expand(X: pd.DataFrame) -> np.ndarray:
    s = [c for c in X.columns if c in SIGNED]
    A = np.hstack([X[s].clip(-3, 3).to_numpy(), (X["to_low"] - X["to_high"]).clip(-4, 4).to_numpy()[:, None]])
    e = X[[c for c in X.columns if c not in s]].clip(upper=4).assign(vix=X["vix"].clip(upper=40), m=X["m"])
    return np.hstack([A, A * (X["sp15"].clip(0.3, 2.5).to_numpy()[:, None] - 1), e.to_numpy(float)])


def fit(T: pd.DataFrame, kind: str, key: str, cols: List[str]) -> Callable:
    S = T[T["m"] % 3 == 0]
    X = pd.concat([S[cols], mirror(S[cols])], ignore_index=True)
    y = np.clip(np.concatenate([S[f"ce{key}"], S[f"pe{key}"]]), -3000, 3000)
    if kind == "R":
        Z = expand(X)
        mu, sd = Z.mean(axis=0), Z.std(axis=0) + 1e-9
        Z = (Z - mu) / sd
        w = np.linalg.solve(Z.T @ Z + 0.01 * len(Z) * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
        return lambda A: y.mean() + ((expand(A) - mu) / sd) @ w
    import lightgbm as lgb
    b = lgb.train(dict(objective="regression", num_leaves=15, learning_rate=0.03, min_data_in_leaf=1500, lambda_l2=10.0,
                       feature_fraction=0.7, bagging_fraction=0.7, bagging_freq=1, seed=7, deterministic=True,
                       force_row_wise=True, num_threads=3, verbose=-1), lgb.Dataset(X, y), 300)
    return lambda A: b.predict(A, num_threads=3)


def score(f: Callable, T: pd.DataFrame, side: str, cols: List[str]) -> Tuple[np.ndarray, np.ndarray]:
    """(best prediction, its side); minus infinity where the version may not trade."""
    c, p = f(T[cols]), f(mirror(T[cols]))
    if side == "with":
        c = np.where((T["r5"] > 0) & (T["r15"] > 0), c, -np.inf)
        p = np.where((T["r5"] < 0) & (T["r15"] < 0), p, -np.inf)
    return np.maximum(c, p), np.where(c >= p, 1, -1)


def level_for(T: pd.DataFrame, best: np.ndarray, s: np.ndarray, key: str) -> float:
    """The highest level that gives PER_DAY trades a day on these (already past) days."""
    ok, days = best[np.isfinite(best)], T["day"].nunique()
    for q in np.linspace(0.995, 0.0, 200):
        lev = float(np.quantile(ok, q))
        if len(lh.play(T, np.where(best >= lev, s, 0), key)) >= PER_DAY * days:
            return lev
    return float(ok.min())


def learn(T: pd.DataFrame, start: str, v: Dict, cols: List[str]) -> Tuple[Callable, float]:
    """Model and level for days from `start` on, from the three years before it."""
    y, md = int(start[:4]), start[4:]
    val0 = f"{y - 1}-07-01" if md == "-01-01" else f"{y}-01-01"
    A = T[(T["day"] >= f"{y - 3}{md}") & (T["day"] < start)]
    P, Q = A[A["day"] < val0], A[A["day"] >= val0].reset_index(drop=True)
    lev = level_for(Q, *score(fit(P, v["kind"], v["exit"], cols), Q, v["side"], cols), v["exit"])
    return fit(A, v["kind"], v["exit"], cols), lev


def walk(T: pd.DataFrame, v: Dict, edges, cols: List[str]) -> pd.DataFrame:
    parts = []
    for a, b in zip(edges[:-1], edges[1:]):
        f, lev = learn(T, a, v, cols)
        N = T[(T["day"] >= a) & (T["day"] < b)].reset_index(drop=True)
        best, s = score(f, N, v["side"], cols)
        parts.append(lh.play(N, np.where(best >= lev, s, 0), v["exit"]))
    return pd.concat(parts, ignore_index=True)


def stats(P: pd.DataFrame, days: int) -> Dict:
    return {**bs.stats(P), "per_day": len(P) / max(days, 1), "days": days}


def eligible(a: Dict, plain: Dict) -> bool:
    return bool(a["per_day"] >= MIN_PER_DAY and a["mean"] >= MIN_RS and len(a["halves"]) == 3 and all(x[1] > 0 for x in a["halves"].values())
                and a["stress"] > 0 and a["less5"] > 0 and a["mean"] > plain["mean"])


def verdict(A: pd.DataFrame, nA: int, B: pd.DataFrame, nB: int) -> Dict:
    a, b, P = stats(A, nA), stats(B, nB), pd.concat([A, B], ignore_index=True)
    t, p = stats(P, nA + nB), lh.luck_p(P) if len(P) else 1.0
    ok = (min(a["per_day"], b["per_day"]) >= MIN_PER_DAY and min(a["mean"], b["mean"]) >= MIN_RS and min(a["stress"], b["stress"]) > 0
          and t["less5"] > 0 and t["mean"] > t["random"] and p <= 0.01)
    return {"verdict": "PASS" if ok else "FAIL", "luck_p": p, "2023-24": a, "2026 real": b, "together": t}


# ─── tables and real prices ─────────────────────────────────────────────────────────────────────────────────────
def table() -> pd.DataFrame:
    """2019 - Jun 2024: index inputs, estimated money, stock inputs."""
    p = OUT / "table.pkl"
    if p.exists():
        return pd.read_pickle(p)
    I = pd.concat([lh.table("dev"), lh.table("final")], ignore_index=True)
    I = I[I["day"] >= "2019-01-01"]
    S = stock_table(load_stocks([OLD, bs.SRC]), {d: x for k in ("dev", "final") for d, x in lh.load(k).items() if d >= "2019-01-01"})
    T = I.merge(S, on=["day", "m"], how="inner").dropna().reset_index(drop=True)
    OUT.mkdir(parents=True, exist_ok=True)
    T.to_pickle(p)
    return T


def real_play(day: str, D: Dict, m: np.ndarray, side: np.ndarray, key: str) -> List[Dict]:
    """Trades of one 2026 day at real option prices, with MR-1 fills."""
    ex, out, free = D["L"] == 0, [], 0
    book, (slip, stress) = (bf.r2.load_book(day) if ex else bf.nd.load_book(day)[0]), mr.SLIP[ex]
    hold, loss = (600, None) if key == "10" else (1200, mr.LOSS_RS)
    for t, s in zip(m, side):
        if s == 0 or t < free or len(out) >= lh.MAX_DAY:
            continue
        K, e = int(math.floor(D["c"][t] / 50 + 0.5)) * 50, int(t) * 60 + bf.r1.DELAY_S
        o, q = book.get((K, "CE" if s > 0 else "PE")), book.get((K, "PE" if s > 0 else "CE"))
        if o is None or q is None:
            continue
        rs, x = bf.real_trade(o, e, hold, slip, loss)
        oth = bf.real_trade(q, e, hold, slip, loss)[0]
        if np.isfinite(rs) and np.isfinite(oth):
            out.append({"day": day, "m": int(t), "side": int(s), "rs": rs, "other": oth, "stress": bf.real_trade(o, e, hold, stress, loss)[0]})
            free = math.ceil(x / 60)
    return out


def part_b(T: pd.DataFrame, v: Dict, cols: List[str]) -> Tuple[pd.DataFrame, int]:
    D = bf.d3.days_2026()
    S = stock_table(load_stocks([bs.SRC]), D)
    f, lev = learn(T, "2024-07-01", v, cols)
    rows, n = [], 0
    for day, g in S.groupby("day", sort=True):
        X = lh.day_table(day, D[day]).merge(g, on=["day", "m"]).dropna(subset=cols + ["r5", "r15"]).reset_index(drop=True)
        if len(X) < 200:
            continue
        best, s = score(f, X, v["side"], cols)
        rows += real_play(day, D[day], X["m"].to_numpy(), np.where(best >= lev, s, 0), v["exit"])
        n += 1
    return pd.DataFrame(rows, columns=["day", "m", "side", "rs", "other", "stress"]), n


# ─── commands ───────────────────────────────────────────────────────────────────────────────────────────────────
def dev() -> int:
    if FROZEN.exists():
        print("Refused: the search was already run.")
        return 3
    T = table()
    n = T.loc[(T["day"] >= DEV[0]) & (T["day"] < DEV[-1]), "day"].nunique()
    if T["day"].min() > "2019-03-31" or n < 330:
        print("STOP: not enough stock history", T["day"].min(), n)
        return 4
    out = []
    for v in FAMILY:
        P = walk(T, v, DEV, INDEX + STOCK)
        a, b = stats(P, n), stats(walk(T, v, DEV, INDEX), n)
        out.append({"version": v, **a, "plain_mean": b["mean"], "eligible": eligible(a, b)})
        print("*" if out[-1]["eligible"] else " ", list(v.values()), "a day", round(a["per_day"], 2), "n", a["n"], "mean", round(a["mean"]),
              "win", round(a["win"], 2), "without stocks", round(b["mean"]), "less5", round(a["less5"]), a["halves"], flush=True)
    good = [r for r in out if r["eligible"]]
    win = max(good, key=lambda r: (r["version"]["side"] == "with", r["less5"])) if good else None
    FROZEN.write_text(json.dumps({"run_at": datetime.now().isoformat(timespec="seconds"), "versions": out,
                                  "winner": win["version"] if win else None}, indent=1), encoding="utf-8")
    print("eligible", len(good), "| WINNER", win["version"] if win else None)
    return 0


def final() -> int:
    p, v = OUT / "final_report.json", json.loads(FROZEN.read_text(encoding="utf-8"))["winner"]
    if p.exists() or not v:
        print("Refused: already run, or no winner.")
        return 3
    T, cols = table(), INDEX + STOCK
    A = walk(T, v, FIN, cols)
    B, nB = part_b(T, v, cols)
    rep = {"version": v, **verdict(A, T.loc[(T["day"] >= FIN[0]) & (T["day"] < FIN[-1]), "day"].nunique(), B, nB)}
    p.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    pd.concat([A, B]).to_csv(OUT / "final_trades.csv", index=False)
    print(json.dumps(rep, indent=1))
    return 0


def main(argv) -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    logging.disable(logging.INFO)
    f = {"download": lambda: bs.download(OLD, OLD_SPAN, old_ok), "dev": dev, "final": final}.get(argv[1] if len(argv) > 1 else "")
    if f is None:
        print(__doc__)
        return 1
    return f()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
