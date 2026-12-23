"""Part AY: volatility-burst ATM buy, 15-min hold, no stop (pre-registered, SCALP_RESEARCH Part AY).
Run: python -m ml_pipeline.research.model_v2.vol_burst dev | validate
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline.research.model_v2 import model_v2 as mv
from ml_pipeline.research.model_v2.premium_paths import add_labels

H = 15
MIN_DAYS = 10
DEV_OUT = mv.HERE / "vol_burst_dev.json"
VAL_OUT = mv.HERE / "vol_burst_validate.json"


def rows(days):
    B = mv.build(days)
    return pd.concat([add_labels(d, B[B.day == d]) for d in days], ignore_index=True)


def trades(D: pd.DataFrame, h: int = H) -> pd.DataFrame:
    """Causal expanding threshold (90th pct of rv300 over all earlier days, >= MIN_DAYS), non-overlapping trades."""
    out = []
    days = sorted(D.day.unique())
    for k, d in enumerate(days):
        if k < MIN_DAYS:
            continue
        q = float(np.nanquantile(D[D.day.isin(days[:k])].rv300, 0.9))
        S = D[D.day == d].sort_values("i")
        busy_until = -1
        for r in S.itertuples(index=False):
            if r.i < busy_until or not np.isfinite(r.rv300) or r.rv300 < q:
                continue
            c, p = getattr(r, f"ce{h}"), getattr(r, f"pe{h}")
            if not (np.isfinite(c) and np.isfinite(p)):
                continue
            out.append({"day": d, "month": d[:7], "i": r.i, "thr": q, "rv300": r.rv300, "c5": r.c5,
                        "ce": c, "pe": p, "avg": (c + p) / 2,
                        "mom": c if (r.c5 or 0) > 0 else p, "rev": p if (r.c5 or 0) > 0 else c})
            busy_until = r.i + 60 * h
    return pd.DataFrame(out)


def boot5(T, col="avg"):
    rng = np.random.default_rng(mv.SEED)
    ud = T.day.unique()
    by = {d: T[T.day == d][col].to_numpy() for d in ud}
    ms = [np.concatenate([by[d] for d in rng.choice(ud, len(ud))]).mean() for _ in range(mv.N_BOOT)]
    return float(np.quantile(ms, 0.05))


def summary(T: pd.DataFrame) -> dict:
    if T.empty:
        return {"trades": 0}
    s = {"trades": int(len(T)), "days": int(T.day.nunique()),
         **{c: round(float(T[c].mean()), 3) for c in ("avg", "ce", "pe", "mom", "rev")},
         "win_avg": round(float((T.avg > 0).mean()), 3), "boot5_avg": round(boot5(T), 3),
         "by_month": {m: {"n": int(len(G)), "avg": round(float(G.avg.mean()), 3)} for m, G in T.groupby("month")}}
    top = T.groupby("day").avg.sum().sort_values(ascending=False).index[:3]
    s["avg_without_best3_days"] = round(float(T[~T.day.isin(top)].avg.mean()), 3)
    s["per_day_sum"] = {d: round(float(v), 2) for d, v in T.groupby("day").avg.sum().items()}
    return s


def stage_dev():
    days = [d for d in mv.all_days() if d <= mv.DEV_LAST]
    D = rows(days)
    rep = {"part": "AY", "stage": "dev"}
    for h in (10, 15, 20):
        rep[f"h{h}"] = summary(trades(D, h))
    s = rep["h15"]
    months_ok = [v["avg"] > 0 for v in s.get("by_month", {}).values() if v["n"] >= 5]
    checks = {"trades>=40": s["trades"] >= 40, "mean>0": s.get("avg", -1) > 0,
              "3of4_months>0": sum(months_ok) >= 3, "without_best3>0": s.get("avg_without_best3_days", -1) > 0}
    rep["stage1_checks"], rep["stage1"] = checks, ("PASS" if all(checks.values()) else "FAIL")
    DEV_OUT.write_text(json.dumps(rep, indent=1))
    return rep


def stage_validate():
    if VAL_OUT.exists():
        raise SystemExit("Refused: the reserved days were already used once.")
    if json.loads(DEV_OUT.read_text()).get("stage1") != "PASS":
        raise SystemExit("Refused: stage 1 did not pass.")
    days = [d for d in mv.all_days() if d <= mv.RES_LAST]
    D = rows(days)
    T = trades(D, H)
    T = T[(T.day >= mv.RES_FIRST) & (T.day <= mv.RES_LAST)]
    rep = {"part": "AY", "stage": "validate", "h15": summary(T)}
    for h in (10, 20):
        Th = trades(D, h)
        rep[f"h{h}"] = summary(Th[(Th.day >= mv.RES_FIRST) & (Th.day <= mv.RES_LAST)])
    s = rep["h15"]
    mok = [v["avg"] > 0 for v in s.get("by_month", {}).values()]
    checks = {"trades>=30": s["trades"] >= 30, "mean>0": s.get("avg", -1) > 0, "boot5>0": s.get("boot5_avg", -1) > 0,
              "2of3_months>0": sum(mok) >= 2}
    rep["checks"], rep["verdict"] = checks, ("GO" if all(checks.values()) else "NO_GO")
    VAL_OUT.write_text(json.dumps(rep, indent=1))
    return rep


if __name__ == "__main__":
    r = {"dev": stage_dev, "validate": stage_validate}[sys.argv[1]]()
    sys.stdout.reconfigure(encoding="utf-8")
    for k, v in r.items():
        if isinstance(v, dict):
            v = {a: b for a, b in v.items() if a != "per_day_sum"}
        print(k, json.dumps(v))
