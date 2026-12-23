"""LH-4: which version of "a fast NIFTY move turns back" holds in EVERY recent period? (owner, 23 Dec 2026: "find the best
rule, now find it"). Research only, buyer only; nothing in the app imports this.

RULES, written and committed BEFORE the single run.
Periods : 2022, 2023, Jan-Jun 2024 (LH-1 estimated option prices) and 2026 = the 123 used days 14 May - 15 Dec with REAL
          Breeze 1-s option prices and MR-1 fills. All of these days were used before, and the fade idea itself was found on
          the 2026 days, so this is a SEARCH, never a proof. No MR-1 exam day is read.
Signals : from the index only, the same way in all periods (volatility = previous VIX close x KV, as in LH-1).
Family  : 576 versions. Buy AGAINST a move over 3, 5, 10, 15 min x size >= 1, 1.5 x speed >= 1.0, 1.3, 1.6, 2.0 x exit
          (10 min, or 20 min with the Rs 1,500 loss limit) x one filter:
          none | vix13, vix15 (previous close at least that) | extreme / inside (the price is / is not within 0.1 unit of the
          day's high after a rise, low after a fall) | bank_less / bank_more (BANKNIFTY moved less / more than NIFTY in that
          direction over 5 min) | am / pm (up to / after 11:15). At most 4 trades a day, one at a time, 1 lot.
ELIGIBLE: n >= 60 in 2022-24 and >= 20 in 2026; mean >= Rs 100 in both; each of the four periods > 0; stress > 0 in both;
          mean >= Rs 100 on non-expiry days (the exam has only those); total of all days without the best 5 > 0; and its
          neighbours (one step in window, size or speed, everything else equal) average > 0 in both.
CHOICE  : highest total without the best 5 days (so more trades count, not only a high average). Luck p: 5,000 day-by-day
          side flips against the best total of the whole family; > 0.05 = NO BETTER RULE. MR-1's rule in the same
          index-only form is shown beside it.
NEXT    : the winner is frozen here and sits the same 177 unread exam days as MR-1, once, on real prices, with MR-1's pass
          marks and a stricter luck p <= 0.0125 because it is one more rule. Until then it is not proven.

CLI (once): python -m ml_pipeline.research.best_fade            (refuses weekdays 09:00-15:45)
"""
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research import daily_trade_real as d3
from ml_pipeline.research import long_history as lh
from ml_pipeline.research import move_reversal as mr
from ml_pipeline.research import normal_day_fade as nd
from ml_pipeline.research import zero_dte_scalp1 as r1
from ml_pipeline.research import zero_dte_scalp2 as r2

OUT = lh.PROJECT_ROOT / "data" / "research_best_fade"
FROZEN = Path(__file__).resolve().parent / "best_fade_frozen.json"
W, SIZES, SPEEDS, EXITS = (3, 5, 10, 15), (1.0, 1.5), (1.0, 1.3, 1.6, 2.0), ("10", "lim")
FILTERS = ("none", "vix13", "vix15", "extreme", "inside", "bank_less", "bank_more", "am", "pm")
FAMILY = [dict(w=w, size=s, speed=f, exit=x, filter=g) for w in W for s in SIZES for f in SPEEDS for x in EXITS for g in FILTERS]
MR1 = dict(w=5, size=1.0, speed=1.3, exit="lim", filter="vix13")
FLIPS = 5000


def side_of(T: pd.DataFrame, v: Dict) -> np.ndarray:
    a = T[f"r{v['w']}"].to_numpy()
    on, up, g = (np.abs(a) >= v["size"]) & (T["sp15"].to_numpy() >= v["speed"]), a > 0, v["filter"]
    if g.startswith("vix"):
        on &= T["vix"].to_numpy() >= float(g[3:])
    elif g in ("extreme", "inside"):
        near = np.where(up, T["to_high"], T["to_low"]) <= 0.1
        on &= near if g == "extreme" else ~near
    elif g.startswith("bank"):
        b = np.sign(a) * T["bn5"].to_numpy()
        on &= b < 0 if g == "bank_less" else b > 0
    elif g in ("am", "pm"):
        on &= (T["m"].to_numpy() <= 120) == (g == "am")
    return np.where(on, -np.sign(a), 0).astype(int)


def play(T: pd.DataFrame, side: np.ndarray, key: str) -> pd.DataFrame:
    """At most 4 a day, one at a time; `x..` columns hold the first minute after the exit."""
    i = np.flatnonzero(side)
    day, m, s = T["day"].to_numpy()[i], T["m"].to_numpy()[i], side[i]
    pick = lambda a: np.where(s > 0, T[f"ce{a}"].to_numpy()[i], T[f"pe{a}"].to_numpy()[i])
    own, stress, free_at = pick(key), pick(key + "s"), pick(key + "x")
    oth = np.where(s > 0, T[f"pe{key}"].to_numpy()[i], T[f"ce{key}"].to_numpy()[i])
    keep, cur, free, n = [], None, 0, 0
    for j in range(len(i)):
        if day[j] != cur:
            cur, free, n = day[j], 0, 0
        if n < lh.MAX_DAY and m[j] >= free and np.isfinite(own[j]) and np.isfinite(oth[j]):
            keep.append(j)
            n, free = n + 1, free_at[j]
    k = np.array(keep, int)
    return pd.DataFrame({"day": day[k], "m": m[k], "side": s[k], "rs": own[k], "other": oth[k], "stress": stress[k],
                         "L": T["L"].to_numpy()[i][k], "vix": T["vix"].to_numpy()[i][k]})


# ─── 2026 with real option prices ───────────────────────────────────────────────────────────────────────────────
def real_trade(o: Dict, e: int, hold_s: int, slip: float, loss=None):
    """mr.trade for any holding time: (net Rs, exit second)."""
    buy, x = o["high"][e] + slip, e + hold_s
    if not np.isfinite(buy):
        return float("nan"), e
    if loss is not None:
        with np.errstate(invalid="ignore"):
            hit = np.flatnonzero((o["close"][e + 1:x - 2] - slip - buy) * lh.LOT <= -loss)
        x = e + 3 + int(hit[0]) if len(hit) else x
    sell = max(mr._sell(o["low"], x, e) - slip, 0.05)
    return float(lh.LOT * (sell - buy - float(costs.charges_per_unit(buy, sell, mr.CHARGE_DAY)))), x


def _real_day(job) -> pd.DataFrame:
    day, D = job
    T = lh.day_table(day, D)[["day", "m", "L", "vix"] + [f for f in lh.FEATS if f not in ("m", "L", "vix")]]
    mv = T[[f"r{w}" for w in W]].abs().max(axis=1)
    T = T[(mv >= min(SIZES)) & (T["sp15"] >= min(SPEEDS))].reset_index(drop=True)
    if not len(T):
        return T
    ex = D["L"] == 0
    book, (slip, stress), rows = (r2.load_book(day) if ex else nd.load_book(day)[0]), mr.SLIP[ex], []
    for m in T["m"]:
        K, e, r = int(math.floor(D["c"][m] / 50 + 0.5)) * 50, m * 60 + r1.DELAY_S, {}
        for n, s in (("ce", "CE"), ("pe", "PE")):
            o = book.get((K, s))
            for key, h, loss in (("10", 600, None), ("lim", 1200, mr.LOSS_RS)):
                a, x = real_trade(o, e, h, slip, loss) if o else (np.nan, e)
                r[n + key], r[n + key + "x"] = a, math.ceil(x / 60)
                r[n + key + "s"] = real_trade(o, e, h, stress, loss)[0] if o else np.nan
        rows.append(r)
    return pd.concat([T, pd.DataFrame(rows)], axis=1)


def tables() -> Dict[str, pd.DataFrame]:
    A = lh.table("final").copy()
    A["ce10x"] = A["pe10x"] = A["m"] + 10
    with ProcessPoolExecutor(5) as ex:
        B = pd.concat([t for t in ex.map(_real_day, d3.days_2026().items(), chunksize=5) if len(t)], ignore_index=True)
    return {"A": A, "B": B}


# ─── judging ────────────────────────────────────────────────────────────────────────────────────────────────────
def stats(P: pd.DataFrame) -> Dict:
    y, a, b = P["day"].str[:4], P[P["day"] < "2025"], P[P["day"] > "2025"]
    f = lambda x: float(x.mean()) if len(x) else 0.0
    by = P.groupby("day")["rs"].sum()
    return {"nA": len(a), "nB": len(b), "A": f(a["rs"]), "B": f(b["rs"]), "stressA": f(a["stress"]), "stressB": f(b["stress"]),
            "years": {k: round(f(P["rs"][y == k])) for k in ("2022", "2023", "2024", "2026")}, "normal": f(P["rs"][P["L"] > 0]),
            "win": f(P["rs"] > 0), "total": float(P["rs"].sum()), "less5": float(P["rs"].sum() - by.nlargest(5).clip(lower=0).sum()),
            "days": int(P["day"].nunique())}


def neighbours(v: Dict) -> List[Dict]:
    out = []
    for k, vals in (("w", W), ("size", SIZES), ("speed", SPEEDS)):
        i = vals.index(v[k])
        out += [{**v, k: vals[j]} for j in (i - 1, i + 1) if 0 <= j < len(vals)]
    return out


def eligible(v: Dict, S: Dict[str, Dict]) -> bool:
    a, N = S[json.dumps(v)], [S[json.dumps(n)] for n in neighbours(v)]
    return bool(a["nA"] >= 60 and a["nB"] >= 20 and a["A"] >= 100 and a["B"] >= 100 and all(y > 0 for y in a["years"].values())
                and a["stressA"] > 0 and a["stressB"] > 0 and a["normal"] >= 100 and a["less5"] > 0
                and np.mean([n["A"] for n in N]) > 0 and np.mean([n["B"] for n in N]) > 0)


def family_p(plays: List[pd.DataFrame], real: float, flips: int = FLIPS):
    """(p, median) of the best family total when each day's side is random; `real` = the chosen version's total."""
    days = sorted(set().union(*[P["day"].unique() for P in plays]))
    X = [P.groupby("day")[["rs", "other"]].sum().reindex(days, fill_value=0.0).to_numpy() for P in plays]
    a, b, rng, best = np.stack([x[:, 0] for x in X], 1), np.stack([x[:, 1] for x in X], 1), np.random.default_rng(7), []
    for _ in range(flips // 250):
        f = (rng.random((250, len(days))) < 0.5).astype(float)
        best.append(((1 - f) @ a + f @ b).max(axis=1))
    best = np.concatenate(best)
    return float((1 + (best >= real - 1e-9).sum()) / (1 + len(best))), float(np.median(best))


def line(v: Dict, a: Dict) -> str:
    return (f"{v['w']:2d}m size{v['size']} speed{v['speed']} {v['exit']:3s} {v['filter']:9s} | 22-24 n {a['nA']:4d} Rs {a['A']:5.0f} | "
            f"2026 real n {a['nB']:3d} Rs {a['B']:5.0f} | {a['years']} | normal days {a['normal']:5.0f} | total {a['total']:7.0f} less5 {a['less5']:7.0f}")


def main() -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    if FROZEN.exists():
        print("Refused: this search was already run.")
        return 3
    T = tables()
    P = [pd.concat([play(T[k], side_of(T[k], v), v["exit"]) for k in "AB"], ignore_index=True) for v in FAMILY]
    S = {json.dumps(v): stats(p) for v, p in zip(FAMILY, P)}
    good = [i for i, v in enumerate(FAMILY) if eligible(v, S)]
    top, p, lucky = None, None, None
    if good:
        top = max(good, key=lambda i: S[json.dumps(FAMILY[i])]["less5"])
        p, lucky = family_p(P, S[json.dumps(FAMILY[top])]["total"])
    win = FAMILY[top] if top is not None and p <= 0.05 else None
    OUT.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"tables": T, "plays": P}, OUT / "search.pkl")
    pd.DataFrame([{**v, **S[json.dumps(v)], "eligible": i in good} for i, v in enumerate(FAMILY)]).to_csv(OUT / "versions.csv", index=False)
    FROZEN.write_text(json.dumps({"run_at": now.isoformat(timespec="seconds"), "versions": len(FAMILY), "eligible": len(good),
                                  "best": FAMILY[top] if good else None, "luck_p": p, "best_total_by_luck": lucky, "winner": win,
                                  "stats": S[json.dumps(FAMILY[top])] if good else None, "mr1": S[json.dumps(MR1)]}, indent=1), encoding="utf-8")
    A = list(S.values())
    print("versions", len(FAMILY), "| profit in 2022-24:", sum(a["A"] > 0 for a in A), "| in 2026:", sum(a["B"] > 0 for a in A),
          "| in all four periods:", sum(min(a["years"].values()) > 0 for a in A), "| eligible", len(good))
    print("luck p", p, "best total by luck", lucky, "| WINNER", win)
    for i in sorted(good, key=lambda i: -S[json.dumps(FAMILY[i])]["less5"])[:12]:
        print(line(FAMILY[i], S[json.dumps(FAMILY[i])]))
    print("MR-1 same form:", line(MR1, S[json.dumps(MR1)]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
