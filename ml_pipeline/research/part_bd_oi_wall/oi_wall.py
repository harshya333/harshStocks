"""Part BD — OI walls decide FOLLOW or FADE after the movement trigger (docs/SCALP_RESEARCH.md, Part BD, 876012f).

Read-only: db/custom.db (ONE_MINUTE NIFTY candles, option_eod) and Breeze files. Writes only part_bd_report.json here.
Reserve-A (1 Sep - 24 Nov 2026) and Reserve-B (1 Jan - 31 Mar 2026) are never read, not even as a previous day.

Run (weekdays only after 15:45):
    PYTHONPATH=ml_env/Lib/site-packages python -m ml_pipeline.research.part_bd_oi_wall.oi_wall
"""
import json
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from ml_pipeline.config import DB_PATH
from ml_pipeline.scalp_research import r2_trigger

HERE = Path(__file__).resolve().parent
REPORT = HERE / "part_bd_report.json"
PROTOCOL = "docs/SCALP_RESEARCH.md Part BD (876012f) + pre-run amendment"

# ── fixed by the pre-registration ───────────────────────────────────────────────────────────────────────────────
DIRECTION_RANGES = [("2025-11-17", "2025-12-31"), ("2026-04-01", "2026-08-31"), ("2026-11-25", "2026-12-09")]
RESERVES = [("2026-01-01", "2026-03-31"), ("2026-09-01", "2026-11-24")]
ECON_RANGE = ("2026-05-14", "2026-08-31")
WINDOW = ("09:30", "15:00")
WALL_RANGE = 1000.0
STATE_ATR = 3.0
DEDUP_MIN = 10
H_MAIN, H_SEC = 10, 5
PASS_SHARE, HALF_SHARE, MIN_N = 0.58, 0.54, 80
N_BOOT, N_SHUFFLE, SEED = 2000, 200, 20261210
HALF_SPREAD = 0.15            # Breeze has no quotes: ask = close + 0.15, bid = close - 0.15 (history_bench convention)
LOT = 65
ECON_MIN_TRADES, ECON_PF = 40, 1.2
HYP = {"APPROACH": "FADE", "BREAK": "FOLLOW"}


def in_ranges(d: str, ranges) -> bool:
    return any(a <= d <= b for a, b in ranges)


def is_reserved(d: str) -> bool:
    return in_ranges(d, RESERVES)


def _ro():
    return sqlite3.connect(f"file:{Path(DB_PATH).as_posix()}?mode=ro", uri=True, timeout=30)


# ── walls ───────────────────────────────────────────────────────────────────────────────────────────────────────
def walls_from_eod(rows: pd.DataFrame, day: str) -> Optional[Dict[str, float]]:
    """rows: one previous day's bhavcopy (expiry, strike, optionType, oi, underlying). Nearest expiry >= day,
    strikes within +-1,000 points of the underlying; largest-OI CE and PE strike."""
    r = rows[rows["expiry"] >= day]
    if r.empty:
        return None
    r = r[r["expiry"] == r["expiry"].min()]
    und = float(r["underlying"].median())
    r = r[(r["strike"] - und).abs() <= WALL_RANGE]
    ce, pe = r[r["optionType"] == "CE"], r[r["optionType"] == "PE"]
    if ce.empty or pe.empty or ce["oi"].max() <= 0 or pe["oi"].max() <= 0:
        return None
    return {"ce": float(ce.loc[ce["oi"].idxmax(), "strike"]), "pe": float(pe.loc[pe["oi"].idxmax(), "strike"]),
            "underlying": und, "expiry": str(r["expiry"].iloc[0])}


def load_walls(days: List[str]) -> Dict[str, Dict]:
    """Walls for each day from the PREVIOUS trading day's bhavcopy; days whose previous trading day is reserved (or
    missing from the bhavcopy calendar) get no walls."""
    c = _ro()
    cal = [r[0] for r in c.execute("SELECT DISTINCT date FROM option_eod ORDER BY date")]
    out = {}
    for d in days:
        prev = [x for x in cal if x < d]
        if not prev:
            continue
        p = prev[-1]
        if is_reserved(p) or (date.fromisoformat(d) - date.fromisoformat(p)).days > 5:
            continue
        rows = pd.read_sql("SELECT expiry, strike, optionType, oi, underlying FROM option_eod WHERE date=?", c, params=(p,))
        w = walls_from_eod(rows, d)
        if w:
            w["prev_day"] = p
            out[d] = w
    c.close()
    return out


# ── index, triggers, states ─────────────────────────────────────────────────────────────────────────────────────
def load_index(days: List[str]) -> Dict[str, pd.DataFrame]:
    """1-minute NIFTY bars, prepared exactly like scalp_research.load_index (ATR 14 incl. bar, EMA 9/21), allowed days only."""
    assert not any(is_reserved(d) for d in days), "reserved day requested"
    c = _ro()
    out = {}
    for d in days:
        g = pd.read_sql("SELECT timestamp, open, high, low, close FROM candles WHERE symbol='NIFTY' AND timeframe='ONE_MINUTE' "
                        "AND timestamp >= ? AND timestamp < ? ORDER BY timestamp", c,
                        params=(f"{d} 09:15:00", f"{d} 15:30:00"))
        g["ts"] = pd.to_datetime(g["timestamp"])
        g = g.drop_duplicates("ts").set_index("ts").sort_index()
        if date.fromisoformat(d).weekday() >= 5 or len(g) < 300:
            continue
        g["atr"] = (g["high"] - g["low"]).rolling(14, min_periods=5).mean()
        g["ema9"] = g["close"].ewm(span=9, adjust=False).mean()
        g["ema21"] = g["close"].ewm(span=21, adjust=False).mean()
        out[d] = g
    c.close()
    return out


def state_of(d: int, wall_path: float, price: float, atr_prev: float) -> Tuple[str, float]:
    x = d * (wall_path - price) / atr_prev
    if 0 < x <= STATE_ATR:
        return "APPROACH", x
    if -STATE_ATR <= x <= 0:
        return "BREAK", x
    return "FAR", x


_trig_cache: Dict[tuple, List[Dict]] = {}


def day_events(g: pd.DataFrame, walls: Dict[str, float]) -> List[Dict]:
    """Counted triggers of one day with their state and outcomes (index points signed by the burst direction).
    Triggers do not depend on the walls, so they are found once per frame and only the state is recomputed."""
    key = (g.index[0], g.index[-1], len(g), float(g["close"].sum()))      # one key per day's frame
    if key not in _trig_cache:
        _trig_cache[key] = _day_triggers(g)
    out = []
    for e in _trig_cache[key]:
        wall = walls["ce"] if e["d"] > 0 else walls["pe"]
        st, x = state_of(e["d"], wall, e["price"], e["atr_prev"])
        out.append({**e, "wall": wall, "x": round(float(x), 3), "state": st})
    return out


def _day_triggers(g: pd.DataFrame) -> List[Dict]:
    hm = g.index.strftime("%H:%M")
    c, h, l = g["close"].to_numpy(float), g["high"].to_numpy(float), g["low"].to_numpy(float)
    atr, e9, e21 = g["atr"].to_numpy(float), g["ema9"].to_numpy(float), g["ema21"].to_numpy(float)
    close_at = dict(zip(g.index, c))
    last_trig = {+1: None, -1: None}
    ev = []
    for i in range(3, len(g)):
        if not (WINDOW[0] <= hm[i] <= WINDOW[1]):
            continue
        sd = r2_trigger(c, atr, e9, e21, None, None, i)
        if not sd:
            continue
        d = 1 if sd == "CE" else -1
        t = g.index[i]
        prev = last_trig[d]
        last_trig[d] = t
        if prev is not None and (t - prev) <= pd.Timedelta(minutes=DEDUP_MIN):
            continue
        if i < 14:
            continue
        atr_prev = float(np.mean(h[i - 14:i] - l[i - 14:i]))
        if not atr_prev > 0:
            continue
        e = {"ts": str(t), "d": d, "price": float(c[i]), "atr_prev": atr_prev}
        for hmin in (H_SEC, H_MAIN):
            cl = close_at.get(t + pd.Timedelta(minutes=hmin))
            e[f"out{hmin}"] = None if cl is None else round(float(d * (cl - c[i])), 2)
        ev.append(e)
    return ev


# ── statistics ──────────────────────────────────────────────────────────────────────────────────────────────────
def hyp_hits(E: pd.DataFrame, state: str, h: int = H_MAIN) -> pd.Series:
    """1 where the hypothesis was right (FADE: not continued, i.e. out <= 0; FOLLOW: continued, out > 0)."""
    s = E[(E["state"] == state) & E[f"out{h}"].notna()]
    cont = s[f"out{h}"] > 0
    return (~cont if HYP[state] == "FADE" else cont).astype(int)


def share(E: pd.DataFrame, state: str, h: int = H_MAIN) -> Tuple[Optional[float], int]:
    x = hyp_hits(E, state, h)
    return (float(x.mean()) if len(x) else None), int(len(x))


def day_bootstrap(E: pd.DataFrame, state: str, rng: np.random.Generator) -> Optional[List[float]]:
    s = E[(E["state"] == state) & E[f"out{H_MAIN}"].notna()].copy()
    if s.empty:
        return None
    s["hit"] = hyp_hits(E, state).to_numpy()
    by = s.groupby("day")["hit"].agg(["sum", "count"])
    sums, cnts = by["sum"].to_numpy(float), by["count"].to_numpy(float)
    draws = []
    for _ in range(N_BOOT):
        k = rng.integers(0, len(by), len(by))
        draws.append(sums[k].sum() / cnts[k].sum())
    return [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]


def shuffled_shares(index: Dict[str, pd.DataFrame], walls: Dict[str, Dict], rng: np.random.Generator) -> Dict[str, List]:
    days = sorted(walls)
    out = {s: [] for s in HYP}
    for _ in range(N_SHUFFLE):
        ev = []
        for d in days:
            o = walls[days[rng.integers(0, len(days))]]
            w = {"ce": walls[d]["underlying"] + (o["ce"] - o["underlying"]),
                 "pe": walls[d]["underlying"] + (o["pe"] - o["underlying"])}
            for e in day_events(index[d], w):
                e["day"] = d
                ev.append(e)
        E = pd.DataFrame(ev)
        for s in HYP:
            v, _n = share(E, s) if len(E) else (None, 0)
            out[s].append(v)
    return out


def direction_stage(index, walls) -> Tuple[Dict, pd.DataFrame]:
    ev = []
    for d in sorted(walls):
        for e in day_events(index[d], walls[d]):
            e["day"] = d
            ev.append(e)
    E = pd.DataFrame(ev)
    days = sorted(walls)
    half = {d: (0 if k < len(days) / 2 else 1) for k, d in enumerate(days)}
    E["half"] = E["day"].map(half)
    rng = np.random.default_rng(SEED)
    shuf = shuffled_shares(index, walls, rng)
    res = {"days": len(days), "first_day": days[0], "last_day": days[-1], "events": int(len(E)),
           "by_state_n": E["state"].value_counts().to_dict(),
           "unconditional_continued_10m": float((E[f"out{H_MAIN}"].dropna() > 0).mean()),
           "states": {}}
    for s in HYP:
        sh, n = share(E, s)
        sh5, n5 = share(E, s, H_SEC)
        halves = [share(E[E["half"] == k], s)[0] for k in (0, 1)]
        ci = day_bootstrap(E, s, rng)
        sv = np.array([v for v in shuf[s] if v is not None], float)
        p95 = float(np.percentile(sv, 95)) if len(sv) else None
        checks = {"share_ge_0.58": sh is not None and sh >= PASS_SHARE, "n_ge_80": n >= MIN_N,
                  "ci_low_gt_0.50": ci is not None and ci[0] > 0.5,
                  "halves_ge_0.54": all(x is not None and x >= HALF_SHARE for x in halves),
                  "beats_shuffle_p95": sh is not None and p95 is not None and sh > p95}
        res["states"][s] = {"hypothesis": HYP[s], "share_10m": sh, "n_10m": n, "share_5m": sh5, "n_5m": n5,
                            "halves_10m": halves, "day_bootstrap_95": ci, "shuffle_mean": float(sv.mean()) if len(sv) else None,
                            "shuffle_p95": p95, "checks": checks, "pass": all(checks.values())}
    far = E[(E["state"] == "FAR") & E[f"out{H_MAIN}"].notna()]
    res["far_continued_10m"] = {"share": float((far[f"out{H_MAIN}"] > 0).mean()) if len(far) else None, "n": int(len(far))}
    return res, E


# ── economics (only for a passing state) ───────────────────────────────────────────────────────────────────────
def charges_total(entry: float, exit_: float, qty: int = LOT) -> float:
    from ml_pipeline.scalp_engine import charges
    return charges(entry, exit_, qty)["total"]


def economics_stage(states: List[str], walls_all: Dict[str, Dict]) -> Dict:
    from ml_pipeline import history_bench as hb
    days = [d for d in hb.breeze_days(last_day=ECON_RANGE[1]) if d >= ECON_RANGE[0] and d in walls_all]
    assert not any(is_reserved(d) for d in days)
    index = load_index(days)
    trades = []
    for d in days:
        if d not in index:
            continue
        calls, puts, expiry = hb.read_day(d)
        grid = pd.date_range(f"{d} 09:15:00", f"{d} 15:30:00", freq="1s")
        pos = {t: k for k, t in enumerate(grid)}
        for e in day_events(index[d], walls_all[d]):
            if e["state"] not in states:
                continue
            follow = HYP[e["state"]] == "FOLLOW"
            up = (e["d"] > 0) == follow
            side = "CE" if up else "PE"
            k = round(e["price"] / 50.0) * 50.0
            series = (calls if side == "CE" else puts).get(k)
            s0 = pos.get(pd.Timestamp(e["ts"]) + pd.Timedelta(seconds=61))
            if series is None or s0 is None or s0 + 600 >= len(series):
                continue
            a, b = series[s0], series[s0 + 600]
            if not (np.isfinite(a) and np.isfinite(b)):
                continue
            entry, exit_ = a + HALF_SPREAD, b - HALF_SPREAD
            net = (exit_ - entry) * LOT - charges_total(entry, exit_)
            trades.append({"day": d, "ts": e["ts"], "state": e["state"], "side": side, "strike": k,
                           "entry": round(entry, 2), "exit": round(exit_, 2), "net_rs": round(net, 2)})
    T = pd.DataFrame(trades)
    out = {"days": len(days), "trades": int(len(T))}
    if T.empty:
        out["go"] = False
        return out
    tdays = sorted(T["day"].unique())
    half = {d: (0 if k < len(tdays) / 2 else 1) for k, d in enumerate(tdays)}
    pos_, neg_ = T.loc[T.net_rs > 0, "net_rs"].sum(), -T.loc[T.net_rs < 0, "net_rs"].sum()
    pf = float(pos_ / neg_) if neg_ > 0 else None
    halves = [float(T[T["day"].map(half) == k]["net_rs"].sum()) for k in (0, 1)]
    out.update({"mean_net_rs": float(T.net_rs.mean()), "total_net_rs": float(T.net_rs.sum()), "profit_factor": pf,
                "win_share": float((T.net_rs > 0).mean()), "halves_net_rs": halves,
                "by_state": T.groupby("state")["net_rs"].agg(["count", "mean", "sum"]).round(2).to_dict("index")})
    out["checks"] = {"trades_ge_40": len(T) >= ECON_MIN_TRADES, "mean_net_gt_0": out["mean_net_rs"] > 0,
                     "pf_ge_1.2": pf is not None and pf >= ECON_PF, "both_halves_gt_0": all(h > 0 for h in halves)}
    out["go"] = all(out["checks"].values())
    return out


# ── run ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def allowed_days() -> List[str]:
    c = _ro()
    ds = [r[0] for r in c.execute("SELECT DISTINCT substr(timestamp,1,10) FROM candles WHERE symbol='NIFTY' "
                                  "AND timeframe='ONE_MINUTE' ORDER BY 1")]
    c.close()
    return [d for d in ds if in_ranges(d, DIRECTION_RANGES) and not is_reserved(d)]


def run(now: Optional[datetime] = None) -> Dict:
    now = now or datetime.now()
    if now.weekday() < 5 and (now.hour, now.minute) < (15, 45):
        raise SystemExit("Refused: Part BD runs after 15:45 on weekdays (or at the weekend).")
    if REPORT.exists():
        raise SystemExit(f"Refused: {REPORT.name} exists (Part BD is a single run).")
    days = allowed_days()
    walls = load_walls(days)
    index = load_index(sorted(walls))
    walls = {d: w for d, w in walls.items() if d in index}
    res, E = direction_stage(index, walls)
    passed = [s for s, v in res["states"].items() if v["pass"]]
    rep = {"protocol": PROTOCOL, "run_at": now.isoformat(timespec="seconds"), "direction": res, "passed_states": passed}
    if passed:
        econ_days = [d for d in allowed_days() if ECON_RANGE[0] <= d <= ECON_RANGE[1]]
        rep["economics"] = economics_stage(passed, load_walls(econ_days))
        rep["verdict"] = "GO (development) — Reserve-A run next, research only" if rep["economics"]["go"] else "NO_GO (economics)"
    else:
        rep["economics"] = None
        rep["verdict"] = "NO_GO (direction stage)"
    REPORT.write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    E.to_csv(HERE / "part_bd_events.csv", index=False)
    return rep


if __name__ == "__main__":
    r = run()
    print(json.dumps({"verdict": r["verdict"], "states": {s: {k: v[k] for k in ("share_10m", "n_10m", "halves_10m",
                      "day_bootstrap_95", "shuffle_p95", "pass")} for s, v in r["direction"]["states"].items()},
                      "unconditional": r["direction"]["unconditional_continued_10m"], "economics": r["economics"]},
                     indent=2, default=str))
