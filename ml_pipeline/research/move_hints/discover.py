"""Part AU: discovery scan - what is different before big PE (down) / CE (up) moves (pre-registered, SCALP_RESEARCH Part AU).

Learn days 2,3,4,7,8 Dec; check days 9,10 Dec. Every recorded shadow feature (CE, PE, PE-CE) + index-structure features.
Score per feature: per-day AUC (down vs rest, up vs rest, down vs up among big-move minutes). Rank on learn days by
consistency (days on the same side of 0.5) then median distance from 0.5; report the check-day AUC for the top ones.
Discovery only: no rule, no signal.  Run: python -m ml_pipeline.research.move_hints.discover
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline.research.move_hints import move_hints as mh

LEARN = ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08"]
CHECK = ["2026-12-09", "2026-12-10"]
SKIP = {"day", "t", "i", "side_name", "strike", "expiry", "atm_off", "compute_ms", "side", "p_y10", "p_y15", "p_y20"}
OUT = mh.ROOT / "ml_pipeline" / "models" / "move_hints" / "discover_report.json"


def auc(pos: np.ndarray, neg: np.ndarray):
    pos, neg = pos[np.isfinite(pos)], neg[np.isfinite(neg)]
    if len(pos) < 5 or len(neg) < 5:
        return None
    r = pd.Series(np.r_[pos, neg]).rank().to_numpy()
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def day_table(day: str) -> pd.DataFrame:
    x = mh.index_seconds(day)
    mv = mh.minute_values(x)
    at = np.r_[np.nan, mv]
    r = mh.ret15(mv)
    d = pd.read_pickle(mh.SHADOW_DIR / f"{day}.pkl")
    d = d[d["atm_off"] == 0].copy()
    d["sec"] = pd.to_timedelta(d["t"].astype(str)).dt.total_seconds() - 9 * 3600 - 15 * 60
    num = [c for c in d.columns if c not in SKIP and pd.api.types.is_numeric_dtype(d[c]) and c != "sec"]
    ce = d[d.side_name == "CE"].set_index("sec")[num].sort_index()
    pe = d[d.side_name == "PE"].set_index("sec")[num].sort_index()
    rows = []
    for t in range(mh.FIRST_T, min(mh.LAST_T, len(r) - 1) + 1):
        if not np.isfinite(r[t]):
            continue
        c_ = ce[ce.index <= 60 * t].tail(1)
        p_ = pe[pe.index <= 60 * t].tail(1)
        if c_.empty or p_.empty or 60 * t - c_.index[0] > 30:
            continue
        row = {"day": day, "t": t, "ret15": r[t]}
        for f in num:
            a, b = float(c_[f].iloc[0]), float(p_[f].iloc[0])
            if f.startswith("o_") or f in ("prem", "mny"):
                row[f"CE.{f}"], row[f"PE.{f}"], row[f"PE-CE.{f}"] = a, b, b - a
            else:
                row[f] = a
        # index-structure features (my additions), all from data up to minute t
        past = at[1:t + 1]
        past = past[np.isfinite(past)]
        now = at[t]
        if len(past) >= 5 and np.isfinite(now):
            hi, lo, op = past.max(), past.min(), past[0]
            row["x.pos_in_day_range"] = (now - lo) / (hi - lo) if hi > lo else np.nan
            row["x.from_open"] = now - op
            row["x.from_day_high"] = now - hi
            row["x.from_day_low"] = now - lo
            row["x.min_since_high"] = t - (1 + int(np.nanargmax(at[1:t + 1])))
            row["x.min_since_low"] = t - (1 + int(np.nanargmin(at[1:t + 1])))
            row["x.ret5"] = now - at[t - 5] if t >= 5 else np.nan
            row["x.ret10"] = now - at[t - 10] if t >= 10 else np.nan
            w = at[max(1, t - 10):t + 1]
            row["x.rv10"] = float(np.nansum(np.abs(np.diff(w))))
            row["x.range10"] = float(np.nanmax(w) - np.nanmin(w))
            row["x.dist_round100"] = float(abs(now - 100 * round(now / 100)))
            row["x.above_round50"] = float((now % 50))
        rows.append(row)
    return pd.DataFrame(rows)


def scan(T: pd.DataFrame, days):
    feats = [c for c in T.columns if c not in ("day", "t", "ret15")]
    out = {}
    for f in feats:
        res = {"down": [], "up": [], "dir": []}
        for d in days:
            S = T[T.day == d]
            v, r = S[f].to_numpy(float), S["ret15"].to_numpy(float)
            dn, up = r <= -mh.MOVE_PTS, r >= mh.MOVE_PTS
            res["down"].append(auc(v[dn], v[~dn]))
            res["up"].append(auc(v[up], v[~up]))
            res["dir"].append(auc(v[dn], v[up]))
        out[f] = res
    return out


def summarise(vals):
    v = [a for a in vals if a is not None]
    if len(v) < 3:
        return None
    hi = sum(a > 0.5 for a in v)
    cons = max(hi, len(v) - hi)
    return {"n_days": len(v), "same_side_days": cons, "median": round(float(np.median(v)), 3),
            "per_day": [None if a is None else round(a, 3) for a in vals]}


def main():
    T = pd.concat([day_table(d) for d in LEARN + CHECK], ignore_index=True)
    L, C = scan(T, LEARN), scan(T, CHECK)
    rep = {"part": "AU", "status": "DISCOVERY ONLY", "learn": LEARN, "check": CHECK,
           "minutes": {d: int((T.day == d).sum()) for d in LEARN + CHECK},
           "big_moves_minutes": {d: [int((T[T.day == d].ret15 <= -40).sum()), int((T[T.day == d].ret15 >= 40).sum())]
                                 for d in LEARN + CHECK}, "targets": {}}
    for tgt in ("down", "up", "dir"):
        cand = []
        for f in L:
            s = summarise(L[f][tgt])
            if s and s["same_side_days"] == s["n_days"]:
                cand.append((abs(s["median"] - 0.5), f, s))
        cand.sort(reverse=True)
        top = []
        for _, f, s in cand[:15]:
            chk = [None if a is None else round(a, 3) for a in C[f][tgt]]
            same = [a is not None and ((a > 0.5) == (s["median"] > 0.5)) for a in C[f][tgt]]
            top.append({"feature": f, "learn": s, "check_auc": chk, "check_same_direction": same})
        rep["targets"][tgt] = {"all_days_consistent_count": len(cand), "features_tested": len(L), "top": top}
    OUT.write_text(json.dumps(rep, indent=1))
    sys.stdout.reconfigure(encoding="utf-8")
    print("minutes", rep["minutes"]); print("big-move minutes [down, up]", rep["big_moves_minutes"])
    for tgt, v in rep["targets"].items():
        print(f"\n== {tgt}: {v['all_days_consistent_count']} of {v['features_tested']} features same side on all learn days")
        for e in v["top"]:
            print(f"  {e['feature']:28s} learn med {e['learn']['median']} {e['learn']['per_day']}  check {e['check_auc']} {e['check_same_direction']}")


if __name__ == "__main__":
    main()
