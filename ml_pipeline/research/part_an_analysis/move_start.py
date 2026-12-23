"""
Part AN — Move start: what the recorder shows just before a big clean move begins, UP vs DOWN (description only).
Pre-registered in docs/SCALP_RESEARCH.md "Part AN" (9 Dec 2026, a8fe63d), committed BEFORE this script; every number
below is fixed by it. One run; it refuses a second run and 09:00-15:45 on weekdays.

Reads:  data/flow_1s/<day>.csv.gz (IDX last tick per second only) and Part AL's row cache data/trade_gate/<day>.pkl
        (read-only; if a cache is missing or stale the rows are built in memory and NOT written back).
Writes: ml_pipeline/research/part_an_analysis/result.json. No Breeze data. Nothing imports this script.

  python -m ml_pipeline.research.part_an_analysis.move_start
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from ml_pipeline import outcome_ledger as ol
from ml_pipeline import trade_gate as tg

PROTOCOL = "docs/SCALP_RESEARCH.md Part AN (a8fe63d)"
HERE = Path(__file__).resolve().parent
RESULT = HERE / "result.json"

# ── fixed by the pre-registration ──
FIRST_DAY, LAST_DAY = "2026-11-25", "2026-12-09"
HALF_SPLIT = "2026-12-03"                        # halves: 25 Nov - 2 Dec, 3 - 9 Dec
BIG, STOP, WIN = 20.0, 5.0, 600                  # +20 before -5 within 600 s (and the mirror for DOWN)
FIRST_I, LAST_I, STEP = 960, 20700, 5            # 09:31:00 .. 15:00:00 (seconds after 09:15:00), Part AL's 5-s rows
ROW0 = tg.FIRST_I                                # Part AL's rows start at 09:30:00
EPISODE_GAP = 30
CENTRE_S, CENTRE_MIN = 1800, 60
CANDIDATES = ["ofi_opt5", "ofi_opt30", "ofi_opt60", "ofi_opt120", "sv_opt5", "sv_opt30", "sv_opt60", "sv_opt120",
              "ofi_stk5", "ofi_stk30", "ofi_stk60", "ofi_stk120", "lead", "lead_chg5", "lead_chg60", "dep_opt"]
REFERENCE = ["idx_ret5", "idx_ret30", "idx_ret60", "idx_ret120", "stk_ret5", "stk_ret30", "stk_ret60", "stk_ret120"]
MIN_EPISODES = 40
PASS_HIT, LB_FLOOR, MIN_COVER = 0.60, 0.50, 0.80
N_BOOT, SEED = 10000, 7
LB_Q = 0.05 / len(CANDIDATES)


# ─── outcome and episodes (pure) ────────────────────────────────────────────────────────────────────────────────
def start_dir(ix: np.ndarray, i: int, big: float = BIG, stop: float = STOP, win: int = WIN) -> int:
    """+1 if from ix[i] the index gets +big before -stop within win seconds, -1 for the mirror, else 0."""
    s = ix[i]
    if not np.isfinite(s):
        return 0
    path = ix[i + 1:i + 1 + win]
    with np.errstate(invalid="ignore"):
        for sign in (1, -1):
            hit = np.flatnonzero(sign * (path - s) >= big)
            bad = np.flatnonzero(sign * (path - s) <= -stop)
            if len(hit) and (not len(bad) or hit[0] < bad[0]):
                return sign
    return 0


def episode_weights(i_values: np.ndarray, gap: int = EPISODE_GAP) -> Tuple[np.ndarray, np.ndarray]:
    """Episode id and weight 1/size for sorted qualifying rows of one direction in one session."""
    if len(i_values) == 0:
        return np.zeros(0, int), np.zeros(0)
    ep = np.r_[0, np.cumsum(np.diff(i_values) > gap)]
    size = np.bincount(ep)
    return ep, 1.0 / size[ep]


# ─── session table ──────────────────────────────────────────────────────────────────────────────────────────────
def al_rows(day: str) -> pd.DataFrame:
    cache, src = tg.OUT_DIR / f"{day}.pkl", tg.FLOW_DIR / f"{day}.csv.gz"
    if cache.exists() and cache.stat().st_mtime >= src.stat().st_mtime:
        obj = pd.read_pickle(cache)
        if obj.get("version") == tg.TABLE_VERSION:
            return obj["rows"]
    return tg.build_rows(tg.read_flow(src, day), day)            # in memory only; Part AL's cache is not touched


def index_1s(day: str) -> np.ndarray:
    raw = pd.read_csv(tg.FLOW_DIR / f"{day}.csv.gz", usecols=["ts", "kind", "ltp"], dtype={"kind": str})
    raw = raw[raw["kind"] == "IDX"]
    s = raw.assign(ts=pd.to_datetime(raw["ts"])).groupby("ts")["ltp"].last().astype(float)
    return s.reindex(ol.second_grid(day)).ffill(limit=tg.FFILL_S).to_numpy()


def session_table(day: str) -> pd.DataFrame:
    rows = al_rows(day)
    ix = index_1s(day)
    full = rows.set_index("i").reindex(range(ROW0, LAST_I + 1, STEP))
    present = full["S"].notna()
    for base in ("ofi_opt", "sv_opt", "ofi_stk", "stk_ret"):
        full[f"{base}60"] = full[f"{base}5"].rolling(12, min_periods=12).sum()
    ii = full.index.to_numpy()
    full["idx_ret60"] = [ix[i] - ix[i - 60] for i in ii]
    full["lead_chg60"] = full["lead"] - full["lead"].shift(12)
    feats = CANDIDATES + REFERENCE
    for f in feats:                                              # causal centring on [t - 1800 s, t - 5 s]
        m = full[f].shift(1).rolling(CENTRE_S // STEP, min_periods=CENTRE_MIN).median()
        full[f] = full[f] - m
    t = full[present & (full.index >= FIRST_I) & (full.index <= LAST_I)].copy()
    t["dir"] = [start_dir(ix, int(i)) for i in t.index]
    t["w"] = 0.0
    t["ep"] = -1
    for d in (1, -1):
        sel = t.index[t["dir"] == d].to_numpy()
        ep, w = episode_weights(sel)
        t.loc[sel, "w"], t.loc[sel, "ep"] = w, ep
    t["day"] = day
    return t.reset_index()[["day", "i", "dir", "w", "ep"] + feats]


# ─── measures (pure) ────────────────────────────────────────────────────────────────────────────────────────────
def day_sums(T: pd.DataFrame, f: str, days: List[str]) -> np.ndarray:
    """Per day: [UP called-UP weight, UP called weight, DOWN called-DOWN weight, DOWN called weight, start weight]."""
    out = np.zeros((len(days), 5))
    S = T[T["dir"] != 0]
    c = np.sign(S[f].to_numpy(float))
    called = np.isfinite(c) & (c != 0)
    c = np.nan_to_num(c)
    w, d, day = S["w"].to_numpy(float), S["dir"].to_numpy(int), S["day"].to_numpy()
    for k, dd in enumerate(days):
        m = day == dd
        up, dn = m & (d == 1), m & (d == -1)
        out[k] = [np.sum(w[up & called & (c == 1)]), np.sum(w[up & called]),
                  np.sum(w[dn & called & (c == -1)]), np.sum(w[dn & called]), np.sum(w[m])]
    return out


def balanced(s: np.ndarray) -> float:
    """Balanced hit from summed [UPhit, UPcalled, DNhit, DNcalled, ...]; NaN if a side has no call."""
    if s[1] <= 0 or s[3] <= 0:
        return float("nan")
    return 0.5 * (s[0] / s[1] + s[2] / s[3])


def boot_balanced(per_day: np.ndarray, n_boot: int = N_BOOT, seed: int = SEED) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = len(per_day)
    counts = rng.multinomial(n, np.full(n, 1.0 / n), size=n_boot)          # day bootstrap
    tot = counts @ per_day
    with np.errstate(invalid="ignore", divide="ignore"):
        return 0.5 * (tot[:, 0] / tot[:, 1] + tot[:, 2] / tot[:, 3])


def measure(T: pd.DataFrame, f: str, days: List[str]) -> Dict:
    pd_ = day_sums(T, f, days)
    tot = pd_.sum(0)
    h1 = [k for k, d in enumerate(days) if d < HALF_SPLIT]
    h2 = [k for k, d in enumerate(days) if d >= HALF_SPLIT]
    b = boot_balanced(pd_)
    b = b[np.isfinite(b)]
    S = T[T["dir"] != 0]
    w = S["w"].to_numpy(float)
    x = S[f].to_numpy(float)
    neither = T.loc[T["dir"] == 0, f]
    up, dn = S["dir"].to_numpy() == 1, S["dir"].to_numpy() == -1
    fin = np.isfinite(x)
    return {
        "balanced_hit": balanced(tot),
        "hit_up": float(tot[0] / tot[1]) if tot[1] > 0 else None,
        "hit_down": float(tot[2] / tot[3]) if tot[3] > 0 else None,
        "coverage": float((tot[1] + tot[3]) / tot[4]) if tot[4] > 0 else None,
        "boot_lower": float(np.quantile(b, LB_Q)) if len(b) else None,
        "boot_5": float(np.quantile(b, 0.05)) if len(b) else None,
        "boot_95": float(np.quantile(b, 0.95)) if len(b) else None,
        "half1": balanced(pd_[h1].sum(0)), "half2": balanced(pd_[h2].sum(0)),
        "days_above_half": int(sum(1 for k in range(len(days)) if balanced(pd_[k]) > 0.5)),
        "days_with_both_sides": int(sum(1 for k in range(len(days)) if np.isfinite(balanced(pd_[k])))),
        "mean_up": float(np.average(x[up & fin], weights=w[up & fin])) if (up & fin).any() else None,
        "mean_down": float(np.average(x[dn & fin], weights=w[dn & fin])) if (dn & fin).any() else None,
        "mean_neither": float(neither.mean()) if neither.notna().any() else None,
    }


def is_candidate(m: Dict) -> bool:
    return bool(m["balanced_hit"] is not None and np.isfinite(m["balanced_hit"]) and m["balanced_hit"] >= PASS_HIT
                and m["boot_lower"] is not None and m["boot_lower"] > LB_FLOOR
                and m["half1"] > 0.5 and m["half2"] > 0.5
                and m["coverage"] is not None and m["coverage"] >= MIN_COVER)


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return None if not np.isfinite(o) else round(float(o), 4)
    if isinstance(o, np.integer):
        return int(o)
    return o


def main() -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: Part AN runs only after 15:45 on weekdays.")
        return 2
    if RESULT.exists():
        print(f"Refused: Part AN has run once already ({RESULT}).")
        return 2
    days = sorted(p.name[:10] for p in tg.FLOW_DIR.glob("*.csv.gz") if FIRST_DAY <= p.name[:10] <= LAST_DAY)
    T = pd.concat([session_table(d) for d in days], ignore_index=True)
    starts = T[T["dir"] != 0]
    per_day = {d: {"rows": int((T["day"] == d).sum()),
                   "up_rows": int(((T["day"] == d) & (T["dir"] == 1)).sum()),
                   "down_rows": int(((T["day"] == d) & (T["dir"] == -1)).sum()),
                   "up_episodes": int(starts[(starts["day"] == d) & (starts["dir"] == 1)]["ep"].nunique()),
                   "down_episodes": int(starts[(starts["day"] == d) & (starts["dir"] == -1)]["ep"].nunique())}
               for d in days}
    n_up = sum(v["up_episodes"] for v in per_day.values())
    n_dn = sum(v["down_episodes"] for v in per_day.values())
    cand = {f: measure(T, f, days) for f in CANDIDATES}
    ref = {f: measure(T, f, days) for f in REFERENCE}
    if min(n_up, n_dn) < MIN_EPISODES:
        verdict, passed = "TOO_FEW", []
    else:
        passed = [f for f in CANDIDATES if is_candidate(cand[f])]
        verdict = "CANDIDATE" if passed else "NO_CANDIDATE"
    out = {"protocol": PROTOCOL, "generated_at": now.isoformat(timespec="seconds"), "days": days,
           "verdict": verdict, "candidates_passed": passed,
           "episodes": {"up": n_up, "down": n_dn},
           "rows": {"all": int(len(T)), "up": int((T["dir"] == 1).sum()), "down": int((T["dir"] == -1).sum())},
           "base_rate": {"up": float((T["dir"] == 1).mean()), "down": float((T["dir"] == -1).mean())},
           "rule": {"big": BIG, "stop": STOP, "window_s": WIN, "pass_hit": PASS_HIT, "lb_q": LB_Q,
                    "min_cover": MIN_COVER, "min_episodes": MIN_EPISODES, "n_boot": N_BOOT, "seed": SEED},
           "per_day": per_day, "candidates": cand, "reference": ref}
    RESULT.write_text(json.dumps(_clean(out), indent=2), encoding="utf-8")
    print(f"Part AN verdict: {verdict}  passed {passed}")
    print(f"Episodes UP {n_up}, DOWN {n_dn}; rows {len(T)} (UP {out['rows']['up']}, DOWN {out['rows']['down']})")
    print(f"{'input':12s} {'bal_hit':>7s} {'up':>6s} {'down':>6s} {'cover':>6s} {'lower':>6s} {'h1':>6s} {'h2':>6s} days>0.5")
    for name, group in (("candidates", cand), ("reference", ref)):
        print(f"-- {name}")
        for f, m in group.items():
            print(f"{f:12s} {m['balanced_hit']:7.3f} {m['hit_up'] or float('nan'):6.3f} {m['hit_down'] or float('nan'):6.3f}"
                  f" {m['coverage'] or float('nan'):6.3f} {m['boot_lower'] or float('nan'):6.3f} {m['half1']:6.3f}"
                  f" {m['half2']:6.3f} {m['days_above_half']}/{m['days_with_both_sides']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
