"""
Part Q — futures -> option lead-lag scalp on ICICI Breeze 1-second history (pre-registered in docs/SCALP_RESEARCH.md
Part Q, commit 4032b0e, BEFORE any Breeze price data was analysed). Every number below is fixed by that text;
do not change them after seeing results.

Rule: at second t (09:20:00-15:00:00) let dF = F(t) - F(t-10 s) on the near-month NIFTY future.
  dF >= +theta -> buy the ATM CE; dF <= -theta -> buy the ATM PE (ATM from the previous complete Angel 1-min NIFTY close),
  only if the option still lags: O(t) - O(t-10 s) <= 0.25*|dF| (both option prices fresh, last trade <= 3 s old).
  Entry = first option bar close in (t+2, t+7]; exit = last bar close in [X-5, X] with X = t+2+H, else the last
  close before (dropped if older than 15 s). One position at a time, 30 s cooldown, max 15 trades a day.
  Costs: +/- Rs 0.50 per side on trade prices (stress test Rs 1.00) + charges_per_unit.
Candidates: theta in {8, 12} points x H in {30, 60} s.

Stage 1: the 60 most recent usable days up to 23 Nov 2026 (run once).  Stage 2: the next 60 older days, chosen candidate.
Stage 3: replay on Angel per-second recordings with real bid/ask (buy at ask, sell at bid), >= 10 sessions.
Nothing here produces live signals or orders. Futures data is an input only.

CLI: python -m ml_pipeline.scalp_leadlag status | stage1 | stage2 | stage3
"""
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .config import PROJECT_ROOT, MODELS_DIR
from .orderflow_features import charges_per_unit

logger = logging.getLogger("LeadLag")
BREEZE_DIR = PROJECT_ROOT / "data" / "breeze_1s"
FLOW_DIR = PROJECT_ROOT / "data" / "flow_1s"
REPORT = MODELS_DIR / "scalp_leadlag_report.json"

# ── Part Q constants (pre-registered) ──
LAST_DAY = "2026-11-23"
WINDOW = ("09:20:00", "15:00:00")
LOOKBACK_S = 10
LAG_FRAC = 0.25
FUT_FFILL_S = 5
FRESH_S = 3
ENTRY_DELAY_S = 2
ENTRY_WIN_S = 5
EXIT_WIN_S = 5
EXIT_STALE_S = 15
COOLDOWN_S = 30
MAX_TRADES_DAY = 15
HALF_SPREAD = 0.50
HALF_SPREAD_STRESS = 1.00
CANDIDATES = {"T8_H30": (8.0, 30), "T8_H60": (8.0, 60), "T12_H30": (12.0, 30), "T12_H60": (12.0, 60)}
STAGE_DAYS = 60
N_BOOT = 10_000
STAGE1 = {"min_trades": 150, "low_pct": 1.25, "pf": 1.2}
STAGE2 = {"min_trades": 150, "low_pct": 5.0, "pf": 1.15}
STAGE3_MIN_SESSIONS = 10
# Part Q note (committed before running): a day counts only if it is a normal session -
# future bars in >= 90 % of the minutes 09:20-15:00 (special sessions such as Muhurat trading are excluded and listed).
NORMAL_MIN_SHARE = 0.90


def _grid(day: str) -> pd.DatetimeIndex:
    return pd.date_range(f"{day} 09:15:00", f"{day} 15:30:00", freq="1s")


# ─── data ────────────────────────────────────────────────────────────────────
def _read_bars(path: Path) -> pd.Series:
    """close by second (only seconds with a bar)."""
    d = pd.read_csv(path, usecols=["datetime", "close"])
    d["datetime"] = pd.to_datetime(d["datetime"])
    d = d.dropna().drop_duplicates("datetime", keep="last").set_index("datetime")["close"].astype(float)
    return d[d > 0]


def _last_bar(close_on_grid: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """For each second: index of the last bar at or before it (-1 = none) and that bar's close."""
    n = len(close_on_grid)
    has = np.isfinite(close_on_grid)
    idx = np.where(has, np.arange(n), -1)
    idx = np.maximum.accumulate(idx)
    px = np.where(idx >= 0, close_on_grid[np.clip(idx, 0, None)], np.nan)
    return idx, px


def _angel_atm(day: str, grid: pd.DatetimeIndex) -> np.ndarray:
    """ATM per second from the previous COMPLETE Angel 1-min NIFTY candle (no look-ahead)."""
    from .db_manager import get_connection
    conn = get_connection()
    rows = conn.execute("SELECT timestamp, close FROM candles WHERE symbol='NIFTY' AND timeframe='ONE_MINUTE' "
                        "AND substr(timestamp,1,10)=? ORDER BY timestamp", (day,)).fetchall()
    conn.close()
    if not rows:
        return np.full(len(grid), np.nan)
    m = pd.Series([float(r[1]) for r in rows], index=pd.to_datetime([str(r[0])[:19] for r in rows]))
    m = m[~m.index.duplicated(keep="last")]
    # candle starting at minute s is complete at s+60 s -> usable for seconds in [s+60, s+120)
    avail = m.copy()
    avail.index = avail.index + pd.Timedelta(seconds=60)
    close = avail.reindex(grid, method="ffill").to_numpy(float)
    return np.round(close / 50.0) * 50.0


def usable_days() -> Tuple[List[str], Dict[str, str]]:
    """Complete Breeze days <= LAST_DAY that are normal sessions, newest first; plus excluded days with the reason."""
    days, excluded = [], {}
    if not BREEZE_DIR.exists():
        return days, excluded
    for p in sorted((q for q in BREEZE_DIR.iterdir() if q.is_dir()), reverse=True):
        d = p.name
        if d > LAST_DAY or not (p / "_complete").exists():
            continue
        futs = list(p.glob("FUT_*.csv.gz"))
        if not futs:
            excluded[d] = "no future file"
            continue
        f = _read_bars(futs[0])
        mins = f.index.floor("min")
        mins = mins[(mins.strftime("%H:%M:%S") >= WINDOW[0]) & (mins.strftime("%H:%M:%S") < WINDOW[1])].unique()
        n_min = len(pd.date_range(f"{d} {WINDOW[0]}", f"{d} {WINDOW[1]}", freq="1min", inclusive="left"))
        if len(mins) < NORMAL_MIN_SHARE * n_min:
            excluded[d] = f"not a normal session (future bars in {len(mins)}/{n_min} minutes)"
            continue
        days.append(d)
    return days, excluded


def load_breeze_day(day: str, atm_fn: Callable = _angel_atm) -> Optional[Dict]:
    p = BREEZE_DIR / day
    futs = list(p.glob("FUT_*.csv.gz"))
    if not futs:
        return None
    grid = _grid(day)
    F = _read_bars(futs[0]).reindex(grid).ffill(limit=FUT_FFILL_S).to_numpy(float)
    opts = {}
    for f in p.glob("[CP]E_*.csv.gz"):
        kind, strike, _exp = f.name[:-7].split("_")
        c = _read_bars(f).reindex(grid).to_numpy(float)
        idx, px = _last_bar(c)
        opts[(kind, float(strike))] = {"bar": np.isfinite(c), "close": c, "last_idx": idx, "last_px": px}
    return {"day": day, "grid": grid, "F": F, "atm": atm_fn(day, grid), "opts": opts}


# ─── simulation ──────────────────────────────────────────────────────────────
def simulate_day(D: Dict, theta: float, hold: int) -> Tuple[List[dict], int]:
    """Returns (trades with gross entry/exit trade prices, dropped count)."""
    grid, F, atm, opts = D["grid"], D["F"], D["atm"], D["opts"]
    hms = grid.strftime("%H:%M:%S")
    n = len(grid)
    trades, dropped, n_pos, free_at = [], 0, 0, 0
    for t in range(LOOKBACK_S, n):
        if n_pos >= MAX_TRADES_DAY:
            break
        if t < free_at or not (WINDOW[0] <= hms[t] <= WINDOW[1]):
            continue
        f0, f1 = F[t - LOOKBACK_S], F[t]
        if not (np.isfinite(f0) and np.isfinite(f1)):
            continue
        dF = f1 - f0
        if abs(dF) < theta or not np.isfinite(atm[t]):
            continue
        side = "CE" if dF > 0 else "PE"
        o = opts.get((side, float(atm[t])))
        if o is None:
            continue
        li, lp = o["last_idx"], o["last_px"]
        t0 = t - LOOKBACK_S
        if li[t] < 0 or li[t0] < 0 or t - li[t] > FRESH_S or t0 - li[t0] > FRESH_S:
            continue
        if lp[t] - lp[t0] > LAG_FRAC * abs(dF):
            continue
        ent = [k for k in range(t + ENTRY_DELAY_S + 1, min(t + ENTRY_DELAY_S + ENTRY_WIN_S, n - 1) + 1) if o["bar"][k]]
        if not ent:
            continue                                          # no fill -> no trade, keep scanning
        e_i = ent[0]
        X = t + ENTRY_DELAY_S + hold
        n_pos += 1
        free_at = X + COOLDOWN_S + 1
        if X >= n:
            dropped += 1
            continue
        x_i = li[X]
        if x_i < e_i or X - x_i > EXIT_STALE_S:
            dropped += 1
            continue
        trades.append({"day": D["day"], "t": hms[t], "side": side, "strike": float(atm[t]), "dF": float(dF),
                       "entry_px": float(o["close"][e_i]), "exit_px": float(o["close"][x_i]),
                       "entry_s": int(e_i - t), "exit_s": int(x_i - t)})
    return trades, dropped


def net_pnl(trades: List[dict], half_spread: float) -> np.ndarray:
    if not trades:
        return np.array([])
    b = np.array([x["entry_px"] for x in trades]) + half_spread
    s = np.maximum(np.array([x["exit_px"] for x in trades]) - half_spread, 0.05)
    return s - b - charges_per_unit(b, s)


def _pf(x: np.ndarray) -> float:
    loss = -x[x < 0].sum()
    return float(x[x > 0].sum() / loss) if loss > 0 else float("inf")


def _boot_low(day_ids: np.ndarray, x: np.ndarray, pct: float, seed: int = 7) -> float:
    days = np.unique(day_ids)
    if len(days) == 0:
        return float("nan")
    sums = np.array([x[day_ids == d].sum() for d in days])
    cnts = np.array([(day_ids == d).sum() for d in days])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(days), size=(N_BOOT, len(days)))
    s, c = sums[pick].sum(1), cnts[pick].sum(1)
    means = np.where(c > 0, s / np.maximum(c, 1), np.nan)
    return float(np.nanpercentile(means, pct))


def score(trades: List[dict], dropped: int, days: List[str], bars: Dict) -> Dict:
    x = net_pnl(trades, HALF_SPREAD)
    x_st = net_pnl(trades, HALF_SPREAD_STRESS)
    ids = np.array([t["day"] for t in trades])
    old_half, new_half = sorted(days)[:len(days) // 2], sorted(days)[len(days) // 2:]
    def _exp(sel):
        m = np.isin(ids, sel)
        return float(x[m].mean()) if m.any() else float("nan")
    r = {"days": len(days), "trades": int(len(x)), "dropped": int(dropped),
         "expectancy_pts": float(x.mean()) if len(x) else float("nan"),
         "win_rate": float((x > 0).mean()) if len(x) else float("nan"),
         "pf": _pf(x) if len(x) else float("nan"),
         "boot_low": _boot_low(ids, x, bars["low_pct"]) if len(x) else float("nan"),
         "boot_low_pct": bars["low_pct"],
         "exp_older_half": _exp(old_half), "exp_newer_half": _exp(new_half),
         "expectancy_stress_pts": float(x_st.mean()) if len(x_st) else float("nan"),
         "per_lot_rs": float(x.mean() * 65) if len(x) else float("nan")}
    return r


def _run(days: List[str], names: List[str], atm_fn: Callable = _angel_atm) -> Dict[str, Tuple[List[dict], int]]:
    out = {k: ([], 0) for k in names}
    for d in days:
        D = load_breeze_day(d, atm_fn)
        if D is None:
            continue
        for k in names:
            th, h = CANDIDATES[k]
            tr, dr = simulate_day(D, th, h)
            out[k] = (out[k][0] + tr, out[k][1] + dr)
    return out


def _load_report() -> Dict:
    try:
        return json.loads(REPORT.read_text())
    except Exception:
        return {}


def _save(rep: Dict):
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rep, indent=1, default=str))


# ─── stages ──────────────────────────────────────────────────────────────────
def stage1(force: bool = False) -> Dict:
    rep = _load_report()
    if rep.get("stage1") and not force:
        return {"error": "Stage 1 already run (pre-registration: run once)", "stage1": rep["stage1"]}
    days, excluded = usable_days()
    if len(days) < STAGE_DAYS:
        return {"status": "NOT_ENOUGH_DAYS", "usable_days": len(days), "needed": STAGE_DAYS}
    sel = days[:STAGE_DAYS]
    res = _run(sel, list(CANDIDATES))
    cands = {}
    for k, (tr, dr) in res.items():
        s = score(tr, dr, sel, STAGE1)
        s["pass"] = bool(s["trades"] >= STAGE1["min_trades"] and s["boot_low"] > 0 and s["pf"] >= STAGE1["pf"]
                         and s["exp_older_half"] > 0 and s["exp_newer_half"] > 0 and s["expectancy_stress_pts"] > 0)
        cands[k] = s
    passing = [k for k, s in cands.items() if s["pass"]]
    chosen = max(passing, key=lambda k: cands[k]["boot_low"]) if passing else None
    rep["stage1"] = {"run_at": datetime.now().isoformat(timespec="seconds"), "days": [sel[-1], sel[0]],
                     "excluded_days": excluded, "candidates": cands, "chosen": chosen,
                     "verdict": "PASS" if chosen else "FAIL"}
    _save(rep)
    return rep["stage1"]


def stage2() -> Dict:
    rep = _load_report()
    s1 = rep.get("stage1")
    if not s1 or s1.get("verdict") != "PASS":
        return {"error": "Stage 2 runs only after a Stage 1 PASS"}
    if rep.get("stage2"):
        return {"error": "Stage 2 already run", "stage2": rep["stage2"]}
    days, _ = usable_days()
    if len(days) < 2 * STAGE_DAYS:
        return {"status": "NOT_ENOUGH_DAYS", "usable_days": len(days), "needed": 2 * STAGE_DAYS}
    sel = days[STAGE_DAYS:2 * STAGE_DAYS]
    k = s1["chosen"]
    tr, dr = _run(sel, [k])[k]
    s = score(tr, dr, sel, STAGE2)
    s["pass"] = bool(s["trades"] >= STAGE2["min_trades"] and s["boot_low"] > 0 and s["pf"] >= STAGE2["pf"])
    rep["stage2"] = {"run_at": datetime.now().isoformat(timespec="seconds"), "days": [sel[-1], sel[0]],
                     "candidate": k, **s, "verdict": "PASS" if s["pass"] else "FAIL"}
    _save(rep)
    return rep["stage2"]


def _angel_day(day: str) -> Optional[Dict]:
    """Angel per-second recording -> future mid, option LTP freshness, real bid/ask."""
    p = FLOW_DIR / f"{day}.csv.gz"
    if not p.exists():
        return None
    raw = pd.read_csv(p, dtype={"token": str, "expiry": str, "symbol": str})
    raw["ts"] = pd.to_datetime(raw["ts"]).dt.floor("s")
    raw = raw.sort_values("ts").drop_duplicates(["token", "ts"], keep="last")
    grid = _grid(day)
    fut = raw[raw["kind"] == "FUT"]
    if fut.empty:
        return None
    if fut["expiry"].notna().any():                     # the recorder stores the FUT row without an expiry
        fut = fut[fut["expiry"] == fut["expiry"].min()]
    fut = fut.set_index("ts")
    F = ((fut["best_bid"] + fut["best_ask"]) / 2).reindex(grid).ffill(limit=FUT_FFILL_S).to_numpy(float)
    opt = raw[raw["kind"].isin(["CE", "PE"]) & (raw["expiry"].astype(str) >= day)]
    if opt.empty:
        return None
    exp = opt["expiry"].min()
    opts = {}
    for (kind, k), g in opt[opt["expiry"] == exp].groupby(["kind", "strike"]):
        g = g.set_index("ts")
        ltp = g["ltp"].reindex(grid).to_numpy(float)
        idx, px = _last_bar(ltp)
        opts[(kind, float(k))] = {"last_idx": idx, "last_px": px,
                                  "bid": g["best_bid"].reindex(grid).to_numpy(float),
                                  "ask": g["best_ask"].reindex(grid).to_numpy(float)}
    return {"day": day, "grid": grid, "F": F, "atm": _angel_atm(day, grid), "opts": opts}


def stage3() -> Dict:
    """Same signal; buy at the ask (first second in (t+2, t+7] with a quote), sell at the bid at X (last quote in [X-5, X])."""
    rep = _load_report()
    s2 = rep.get("stage2")
    if not s2 or s2.get("verdict") != "PASS":
        return {"error": "Stage 3 runs only after a Stage 2 PASS"}
    th, hold = CANDIDATES[s2["candidate"]]
    nets, sessions = [], 0
    for p in sorted(FLOW_DIR.glob("*.csv.gz")):
        D = _angel_day(p.name[:10])
        if D is None:
            continue
        sessions += 1
        for o in D["opts"].values():                       # simulate_day needs "bar"/"close": use quote availability
            o["bar"] = np.isfinite(o["ask"])
            o["close"] = o["ask"]
        tr, _ = simulate_day(D, th, hold)
        for x in tr:
            o = D["opts"][(x["side"], x["strike"])]
            t = int(np.flatnonzero(D["grid"].strftime("%H:%M:%S") == x["t"])[0])
            X = t + ENTRY_DELAY_S + hold
            q = [k for k in range(X - EXIT_WIN_S, X + 1) if np.isfinite(o["bid"][k])]
            if not q:
                continue
            b, s = x["entry_px"], max(float(o["bid"][q[-1]]), 0.05)
            nets.append(float(s - b - charges_per_unit(b, s)))
    x = np.array(nets)
    res = {"run_at": datetime.now().isoformat(timespec="seconds"), "candidate": s2["candidate"], "sessions": sessions,
           "trades": int(len(x)), "expectancy_pts": float(x.mean()) if len(x) else float("nan")}
    res["verdict"] = ("NOT_ENOUGH_SESSIONS" if sessions < STAGE3_MIN_SESSIONS
                      else "PASS" if len(x) and res["expectancy_pts"] > 0 else "FAIL")
    rep["stage3"] = res
    _save(rep)
    return res


def status() -> Dict:
    days, excluded = usable_days()
    rep = _load_report()
    return {"usable_days": len(days), "newest": days[0] if days else None, "oldest": days[-1] if days else None,
            "needed_stage1": STAGE_DAYS, "needed_stage2": 2 * STAGE_DAYS, "excluded_days": excluded,
            "stage1": (rep.get("stage1") or {}).get("verdict"), "stage2": (rep.get("stage2") or {}).get("verdict"),
            "stage3": (rep.get("stage3") or {}).get("verdict")}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    fn = {"status": status, "stage1": stage1, "stage2": stage2, "stage3": stage3}[cmd]
    print(json.dumps(fn(), indent=1, default=str))
