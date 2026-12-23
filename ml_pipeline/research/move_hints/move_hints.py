"""Part AT: daily "hint before big moves" check (reporting only; pre-registered in docs/SCALP_RESEARCH.md Part AT).

For each recorder day with an order-flow shadow log: find big index moves (|15-min change| >= 40 points), show what
the shadow model's PE-vs-CE lean was in the 10 minutes before each, and how often the same lean came with no move.
No pass/fail, no rule, no signal. Reads files read-only.
Run:  python -m ml_pipeline.research.move_hints.move_hints
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ml_pipeline.orderflow_features import FLOW_DIR

ROOT = Path(__file__).resolve().parents[3]
SHADOW_DIR = FLOW_DIR.parent / "live_shadow"
OF_REPORT = ROOT / "ml_pipeline" / "models" / "orderflow_model_report.json"
OUT = ROOT / "ml_pipeline" / "models" / "move_hints" / "move_hints_report.json"

N = 22500                  # seconds 09:15:00 .. 15:29:59
FFILL_S = 10
FROZEN_S = 60
MOVE_PTS = 40.0
HORIZON_M = 15
LOOKBACK_M = 10
LEAN_MIN = 0.10
MIN_PAIRS = 20
FIRST_T, LAST_T = 15, 330  # minute starts 09:30 .. 14:45 (minutes after 09:15)
MODELS = ("y15", "y20")
NOTE = ("A lean is only a hint if moves in its direction follow it clearly more often than the base rate and more "
        "often than opposite moves, over many days. Overlapping minutes are not independent; small counts mean "
        "nothing. Reporting only: no rule, signal or trade comes from this report.")


def mask_frozen(x: np.ndarray, limit: int = FROZEN_S) -> np.ndarray:
    """NaN out runs where the value is identical for >= limit seconds (feed freeze)."""
    x = x.copy()
    fin = np.isfinite(x)
    same = np.r_[False, (x[1:] == x[:-1]) & fin[1:] & fin[:-1]]
    i, n = 0, len(x)
    while i < n:
        if same[i]:
            j = i
            while j < n and same[j]:
                j += 1
            if j - i + 1 >= limit:
                x[i - 1:j] = np.nan
            i = j
        else:
            i += 1
    return x


def ffill(x: np.ndarray, limit: int = FFILL_S) -> np.ndarray:
    return pd.Series(x).ffill(limit=limit).to_numpy()


def index_seconds(day: str) -> np.ndarray:
    df = pd.read_csv(FLOW_DIR / f"{day}.csv.gz", usecols=["ts", "kind", "ltp"], dtype={"kind": str})
    df = df[df["kind"] == "IDX"]
    s = ((pd.to_datetime(df["ts"]) - pd.Timestamp(f"{day} 09:15:00")).dt.total_seconds()).to_numpy()
    v = pd.to_numeric(df["ltp"], errors="coerce").to_numpy(float)
    ok = np.isfinite(s) & (s >= 0) & (s < N)
    x = np.full(N, np.nan)
    x[s[ok].astype(int)] = v[ok]
    return x


def minute_values(x: np.ndarray) -> np.ndarray:
    """Index value at each minute close (last grid value of the minute); NaN if missing."""
    x = ffill(mask_frozen(x))
    return x[59::60]          # minute m closes at second 60*m + 59 -> value "at" minute m+1 start


def ret15(mv: np.ndarray) -> np.ndarray:
    """ret15[t] = index(t + 15) - index(t) where index(t) = value at the start of minute t (close of minute t-1)."""
    at = np.r_[np.nan, mv]          # at[t] = value at minute t start
    r = np.full(len(at), np.nan)
    r[:len(at) - HORIZON_M] = at[HORIZON_M:] - at[:len(at) - HORIZON_M]
    return r


def big_moves(r: np.ndarray) -> List[int]:
    cand = [t for t in range(FIRST_T, min(LAST_T, len(r) - 1) + 1) if np.isfinite(r[t]) and abs(r[t]) >= MOVE_PTS]
    cand.sort(key=lambda t: -abs(r[t]))
    chosen: List[int] = []
    for t in cand:
        if all(abs(t - c) >= HORIZON_M for c in chosen):
            chosen.append(t)
    return sorted(chosen)


def shadow_atm(day: str) -> pd.DataFrame:
    d = pd.read_pickle(SHADOW_DIR / f"{day}.pkl")
    d = d[d["atm_off"] == 0]
    if not all(f"p_{m}" in d.columns for m in MODELS):
        return pd.DataFrame()      # model not trained yet that day: no output to check
    sec = pd.to_timedelta(d["t"].astype(str)).dt.total_seconds() - 9 * 3600 - 15 * 60
    d = d.assign(sec=sec.to_numpy())
    p = d.pivot_table(index="sec", columns="side_name", values=[f"p_{m}" for m in MODELS], aggfunc="first")
    p.columns = [f"{a}_{b}" for a, b in p.columns]
    return p.sort_index()


def lean_at(P: pd.DataFrame, t: int, model: str) -> Optional[float]:
    lo, hi = (t - LOOKBACK_M) * 60, t * 60
    w = P[(P.index > lo) & (P.index <= hi)]
    if f"p_{model}_PE" not in w or f"p_{model}_CE" not in w:
        return None
    dlt = (w[f"p_{model}_PE"] - w[f"p_{model}_CE"]).dropna()
    return float(dlt.mean()) if len(dlt) >= MIN_PAIRS else None


def label(v: Optional[float]) -> str:
    if v is None:
        return "missing"
    return "PE" if v >= LEAN_MIN else ("CE" if v <= -LEAN_MIN else "none")


def crossings(P: pd.DataFrame, t: int, model: str, thr: float) -> Dict[str, int]:
    lo, hi = (t - LOOKBACK_M) * 60, t * 60
    w = P[(P.index > lo) & (P.index <= hi)]
    return {s: int((w.get(f"p_{model}_{s}", pd.Series(dtype=float)) >= thr).sum()) for s in ("CE", "PE")}


def hhmm(t: int) -> str:
    m = 9 * 60 + 15 + t
    return f"{m // 60:02d}:{m % 60:02d}"


def day_rows(day: str, x: np.ndarray, P: pd.DataFrame, thr: Dict[str, float]):
    r = ret15(minute_values(x))
    moves = []
    for t in big_moves(r):
        side = "PE" if r[t] < 0 else "CE"
        mv = {"start": hhmm(t), "direction": "DOWN" if r[t] < 0 else "UP", "move_side": side,
              "ret15": round(float(r[t]), 1)}
        for m in MODELS:
            v = lean_at(P, t, m)
            lb = label(v)
            mv[m] = {"lean_pe_minus_ce": None if v is None else round(v, 3), "lean": lb,
                     "verdict": ("no lean" if lb in ("none", "missing") else
                                 "pointed right" if lb == side else "pointed wrong"),
                     "threshold_crossings": crossings(P, t, m, thr[m]) if m in thr else None}
        moves.append(mv)
    minutes = []
    for t in range(FIRST_T, min(LAST_T, len(r) - 1) + 1):
        if not np.isfinite(r[t]):
            continue
        row = {"day": day, "t": t, "ret15": float(r[t])}
        for m in MODELS:
            row[m] = label(lean_at(P, t, m))
        minutes.append(row)
    return moves, minutes


def false_alarm(M: pd.DataFrame) -> Dict:
    out = {}
    if M.empty:
        return out
    dn, up = M["ret15"] <= -MOVE_PTS, M["ret15"] >= MOVE_PTS
    base = {"minutes": int(len(M)), "down_move_share": round(float(dn.mean()), 4),
            "up_move_share": round(float(up.mean()), 4)}
    for m in MODELS:
        o = {"base": base}
        for s, same, opp in (("PE", dn, up), ("CE", up, dn)):
            k = M[m] == s
            n = int(k.sum())
            o[f"{s}_lean"] = {"minutes": n,
                              "same_direction_move": int((k & same).sum()),
                              "same_direction_share": round(float((k & same).sum() / n), 4) if n else None,
                              "opposite_move": int((k & opp).sum()),
                              "opposite_share": round(float((k & opp).sum() / n), 4) if n else None}
        o["no_lean_minutes"] = int((M[m] == "none").sum())
        o["missing_minutes"] = int((M[m] == "missing").sum())
        out[m] = o
    return out


def thresholds() -> Dict[str, float]:
    try:
        c = json.loads(OF_REPORT.read_text())["candidates"]
        return {m: float(c[m]["threshold"]) for m in MODELS if m in c}
    except Exception:
        return {}


def run() -> Dict:
    days = sorted(p.stem for p in SHADOW_DIR.glob("2026-*.pkl") if (FLOW_DIR / f"{p.stem}.csv.gz").exists())
    thr = thresholds()
    per_day, allmin, allmoves, skipped = {}, [], [], []
    for d in list(days):
        P = shadow_atm(d)
        if P.empty:
            skipped.append(d)
            days.remove(d)
            continue
        moves, minutes = day_rows(d, index_seconds(d), P, thr)
        Md = pd.DataFrame(minutes)
        per_day[d] = {"big_moves": moves, "false_alarm": false_alarm(Md)}
        allmin += minutes
        allmoves += [dict(m, day=d) for m in moves]
    summary = {}
    for m in MODELS:
        v = [mv[m]["verdict"] for mv in allmoves]
        summary[m] = {k: v.count(k) for k in ("pointed right", "pointed wrong", "no lean")}
    rep = {"part": "AT", "protocol": "docs/SCALP_RESEARCH.md Part AT", "status": "REPORTING ONLY",
           "generated_at": pd.Timestamp.now().strftime("%Y-%m-%dT%H:%M:%S"), "days": days,
           "skipped_days_no_model_output": skipped, "thresholds": thr,
           "definitions": {"move_pts": MOVE_PTS, "horizon_min": HORIZON_M, "lookback_min": LOOKBACK_M,
                           "lean_min": LEAN_MIN, "frozen_mask_s": FROZEN_S},
           "big_moves_total": len(allmoves), "moves_verdicts": summary,
           "false_alarm_all_days": false_alarm(pd.DataFrame(allmin)), "per_day": per_day, "note": NOTE}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, indent=1))
    return rep


def text(rep: Dict) -> str:
    L = [f"Part AT hint check ({len(rep['days'])} days, {rep['big_moves_total']} big moves) - REPORTING ONLY"]
    for m in MODELS:
        L.append(f"  {m} before big moves: {rep['moves_verdicts'][m]}")
        fa = rep["false_alarm_all_days"].get(m, {})
        if fa:
            b = fa["base"]
            L.append(f"  {m} all minutes={b['minutes']}: base down {b['down_move_share']:.1%}, up {b['up_move_share']:.1%}")
            for s in ("PE", "CE"):
                q = fa[f"{s}_lean"]
                if q["minutes"]:
                    L.append(f"    {s} lean {q['minutes']} min: same-direction move {q['same_direction_share']:.1%}"
                             f" ({q['same_direction_move']}), opposite {q['opposite_share']:.1%} ({q['opposite_move']})")
    for d, v in rep["per_day"].items():
        for mv in v["big_moves"]:
            L.append(f"  {d} {mv['start']} {mv['direction']} {mv['ret15']:+.1f}: y15 {mv['y15']['verdict']}"
                     f" ({mv['y15']['lean_pe_minus_ce']}), y20 {mv['y20']['verdict']} ({mv['y20']['lean_pe_minus_ce']})")
    L.append("  " + rep["note"])
    return "\n".join(L)


if __name__ == "__main__":
    r = run()
    sys.stdout.reconfigure(encoding="utf-8")
    print(text(r))
