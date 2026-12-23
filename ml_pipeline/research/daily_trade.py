"""LH-2: is there a buy-only 10-20 min rule that trades (almost) EVERY day? (owner, 23 Dec 2026: "find some thing more which
can give me atleast one trade a day"). Research only; nothing in the app imports this.

RULES, written and committed BEFORE the single run.
Data   : 2022-01-01..2024-06-30 from LH-1 (`long_history`), same estimated option prices, fills and charges. These days were
         already used by LH-1, so this is a SEARCH, never a proof. Only recent years are scored, because fast moves behaved
         the opposite way before 2022. No day after 30 Jun 2024 is read.
Search : 452 versions, 1 lot, one trade at a time.
  A 288: fade / follow x move window 5, 10, 15, 30 min x size >= 0.5, 0.75, 1 x speed >= 0, 0.8, 1 x hold 10, 20 x at most 1
         or 4 trades a day.
  B 160: one trade a day at a fixed time, 10:00, 10:30 .. 14:30: with / against the last 5, 15, 30, 60 min, hold 10, 20.
  C   4: ridge / LightGBM (LH-1 inputs), hold 10, 20, refitted every half-year on the three years before it. It takes the
         first moment of the day whose prediction beats the level that 90 % of the training days reached.
LEAD   : trades on >= 80 % of the days, mean >= Rs 100, 2022, 2023 and 2024 each > 0, stress > 0, total without the best 5
         days > 0, AND luck p <= 0.05, where luck is priced for ALL the versions that trade on >= 80 % of days: 5,000
         day-by-day side flips, each time comparing the best mean of the whole family.
         The highest mean wins. No version = NO DAILY RULE; the versions are then closed, not re-tuned.
A LEAD only leads to one test on days nobody has opened, with the owner's yes.

CLI (once): python -m ml_pipeline.research.daily_trade            (refuses weekdays 09:00-15:45)
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from typing import Dict, List

import numpy as np
import pandas as pd

from ml_pipeline.research import long_history as lh

OUT = lh.PROJECT_ROOT / "data" / "research_daily_trade"
LO, MIN_DAYS, FLIPS = "2022-01-01", 0.80, 5000
HALVES = ("2022-01-01", "2022-07-01", "2023-01-01", "2023-07-01", "2024-01-01", "2024-07-01")
A = [dict(kind="A", how=h, w=w, size=s, speed=f, hold=x, cap=c) for h in ("fade", "follow") for w in (5, 10, 15, 30)
     for s in (0.5, 0.75, 1.0) for f in (0.0, 0.8, 1.0) for x in lh.HOLDS for c in (1, 4)]
B = [dict(kind="B", how=h, w=w, at=m, hold=x, cap=1) for h in ("fade", "follow") for w in (5, 15, 30, 60)
     for m in range(45, 316, 30) for x in lh.HOLDS]
C = [dict(kind="C", how=k, hold=x, cap=1) for k in ("R", "L") for x in lh.HOLDS]


def play(T: pd.DataFrame, side: np.ndarray, hold: int, cap: int) -> pd.DataFrame:
    """Like lh.play with a time exit, but with its own daily cap; jumps from trade to trade."""
    day, m = T["day"].to_numpy(), T["m"].to_numpy()
    i = np.flatnonzero(side)
    if not len(i):
        return pd.DataFrame(columns=["day", "m", "side", "rs", "other", "stress"])
    cut = np.flatnonzero(day[i][1:] != day[i][:-1]) + 1
    keep = []
    for g in np.split(i, cut):
        t, j = m[g], 0
        for _ in range(cap):
            if j >= len(g):
                break
            keep.append(g[j])
            j = int(np.searchsorted(t, t[j] + hold))
    k = np.array(keep)
    s, ce, pe = side[k], T[f"ce{hold}"].to_numpy()[k], T[f"pe{hold}"].to_numpy()[k]
    st = np.where(s > 0, T[f"ce{hold}s"].to_numpy()[k], T[f"pe{hold}s"].to_numpy()[k])
    return pd.DataFrame({"day": day[k], "m": m[k], "side": s, "rs": np.where(s > 0, ce, pe),
                         "other": np.where(s > 0, pe, ce), "stress": st})


def side_of(T: pd.DataFrame, v: Dict) -> np.ndarray:
    a = T[f"r{v['w']}"].to_numpy()
    on = (T["m"].to_numpy() == v["at"]) if v["kind"] == "B" else (np.abs(a) >= v["size"]) & (T["sp15"].to_numpy() >= v["speed"])
    return np.where(on, np.sign(a) * (1 if v["how"] == "follow" else -1), 0).astype(int)


def learn(job) -> List[pd.DataFrame]:
    v, a, b = job
    T = pd.concat([lh.table("dev"), lh.table("final")], ignore_index=True)
    lo = f"{int(a[:4]) - 3}{a[4:]}"
    tr, te = T[(T["day"] >= lo) & (T["day"] < a)], T[(T["day"] >= a) & (T["day"] < b)].reset_index(drop=True)
    f = lh.fit(tr, v["how"], v["hold"])
    best = np.maximum(f(tr[lh.FEATS]), f(lh.mirror(tr[lh.FEATS])))
    q = float(pd.Series(best).groupby(tr["day"].to_numpy()).max().quantile(0.10))
    c, p = f(te[lh.FEATS]), f(lh.mirror(te[lh.FEATS]))
    side = np.where(np.maximum(c, p) < q, 0, np.where(c >= p, 1, -1)).astype(int)
    return play(te, side, v["hold"], v["cap"])


def family_p(plays: List[pd.DataFrame], days: List[str], flips: int = FLIPS):
    """(p of the best mean, median best mean when every day's side is random) over the whole family."""
    X = [P.groupby("day")[["rs", "other"]].sum().reindex(days, fill_value=0.0).to_numpy() for P in plays]
    a, b, n = np.stack([x[:, 0] for x in X], 1), np.stack([x[:, 1] for x in X], 1), np.array([len(P) for P in plays], float)
    real, rng, best = (a.sum(0) / n).max(), np.random.default_rng(7), []
    for _ in range(flips // 250):
        f = (rng.random((250, len(days))) < 0.5).astype(float)
        best.append((((1 - f) @ a + f @ b) / n).max(axis=1))
    best = np.concatenate(best)
    return float((1 + (best >= real - 1e-9).sum()) / (1 + len(best))), float(np.median(best))


def judge(a: Dict, share: float) -> bool:
    return bool(share >= MIN_DAYS and a["mean"] >= 100 and len(a["years"]) == 3 and all(y[1] > 0 for y in a["years"].values())
                and a["stress"] > 0 and a["less5"] > 0)


def main() -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    if (OUT / "report.json").exists():
        print("Refused: this search was already run.")
        return 3
    T = lh.table("final")
    days = sorted(T["day"].unique())
    assert days[0] >= LO and days[-1] <= lh.FINAL_END
    plays = [play(T, side_of(T, v), v["hold"], v["cap"]) for v in A + B]
    jobs = [(v, a, b) for v in C for a, b in zip(HALVES[:-1], HALVES[1:])]
    with ProcessPoolExecutor(3) as ex:
        parts = list(ex.map(learn, jobs))
    k = len(HALVES) - 1
    plays += [pd.concat(parts[i * k:(i + 1) * k], ignore_index=True) for i in range(len(C))]
    rows = []
    for v, P in zip(A + B + C, plays):
        s = P["day"].nunique() / len(days)
        a = lh.measure(P)
        rows.append({"version": v, "days_share": round(s, 3), **a, "all_but_luck": judge(a, s)})
    daily = [i for i, r in enumerate(rows) if r["days_share"] >= MIN_DAYS]
    p, lucky = family_p([plays[i] for i in daily], days)
    good = [rows[i] for i in daily if rows[i]["all_but_luck"]]
    best = max(good, key=lambda r: r["mean"]) if good and p <= 0.05 else None
    rep = {"run_at": now.isoformat(timespec="seconds"), "days": len(days), "versions": len(rows), "daily_versions": len(daily),
           "luck_p": p, "best_mean_by_pure_luck": lucky, "verdict": "LEAD" if best else "NO DAILY RULE", "lead": best, "rows": rows}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    pd.to_pickle(plays, OUT / "plays.pkl")
    d = [rows[i] for i in daily]
    print("days", len(days), "versions", len(rows), "daily", len(d), "daily with profit", sum(r["mean"] > 0 for r in d),
          "daily average of all", round(np.mean([r["mean"] for r in d])))
    print("luck p", round(p, 4), "best mean by pure luck", round(lucky), "| all but luck:", len(good), "| VERDICT", rep["verdict"])
    for r in sorted(d, key=lambda r: -r["mean"])[:8]:
        lh.show(" ".join(map(str, r["version"].values())) + f" days {r['days_share']:.0%}", r)
    for r in rows[-len(C):]:
        lh.show(" ".join(map(str, r["version"].values())) + f" days {r['days_share']:.0%}", r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
