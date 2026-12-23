"""
V13 research / validation harness.
    python -m ml_pipeline.research_v13 stages      # does each movement stage predict anything?
    python -m ml_pipeline.research_v13 exits       # fixed barrier vs managed exits (T1/T2/T3, trailing)
    python -m ml_pipeline.research_v13 risk        # risk rules: daily loss cap, loss streak stop
    python -m ml_pipeline.research_v13 regimes     # stage edge split by intraday regime
    python -m ml_pipeline.research_v13 events      # volatility on scheduled macro event days
All results: next-bar-open entry, costs subtracted, first half (H1) vs second half (H2) of days.
"""
import sys, io, contextlib, json
import numpy as np
import pandas as pd

from .db_manager import load_candles_with_futures_volume
from .features import build_features
from .labeler import generate_triple_barrier_labels
from .market_state import movement_stages, intraday_regime
from .config import COST_INDEX_PTS


def load():
    df = load_candles_with_futures_volume("NIFTY", "FIVE_MINUTE").reset_index(drop=True)
    X = build_features(df)
    return df, X


def labels(df, t, s, h):
    with contextlib.redirect_stdout(io.StringIO()):
        y, m = generate_triple_barrier_labels(df, target_atr=t, stop_atr=s, horizon=h)
    return y, m


def summarize(r: pd.Series) -> dict:
    r = r.dropna()
    if len(r) == 0:
        return {"n": 0}
    gw, gl = r[r > 0].sum(), -r[r < 0].sum()
    return {"n": int(len(r)), "win": round(float((r > 0).mean()), 3), "avg": round(float(r.mean()), 2),
            "pf": round(float(gw / gl), 2) if gl > 0 else 99.0}


def stages_report(df, X):
    st = movement_stages(X, df)
    days = pd.to_datetime(df["timestamp"]).dt.date
    half = sorted(days.unique())[len(days.unique()) // 2]
    has_vol = X["volume_surge_ratio"].notna()
    rows = []
    for (t, s, h) in [(1.2, 0.7, 6), (2.0, 1.0, 12)]:
        y, m = labels(df, t, s, h)
        valid = m["status"] != "skip"
        for name, side in [("EARLY_UP", "ce"), ("CONFIRMED_UP", "ce"), ("FALSE_BREAK_UP", "pe"), ("EXHAUSTION_UP", "pe"),
                           ("REVERSAL_DN", "pe"), ("EARLY_DN", "pe"), ("CONFIRMED_DN", "pe"), ("FALSE_BREAK_DN", "ce"),
                           ("EXHAUSTION_DN", "ce"), ("REVERSAL_UP", "ce"), ("ALL_BARS", "ce"), ("ALL_BARS", "pe")]:
            mask = (st[name] if name != "ALL_BARS" else pd.Series(True, index=X.index)) & valid
            ret = m[f"ret_{side}_pts"] - COST_INDEX_PTS
            # also: the "naive" direction for traps/exhaustion (buying INTO the move) to show it loses
            row = {"barrier": f"{t}/{s}/{h}", "stage": name, "trade": side.upper(),
                   "H1": summarize(ret[mask & (days < half)]), "H2": summarize(ret[mask & (days >= half)])}
            vm = mask & has_vol & (X["volume_surge_ratio"] >= 1.2)
            row["H2_relvol>=1.2"] = summarize(ret[vm & (days >= half)])
            rows.append(row)
    return rows


def managed_exit_sim(df, X, entries: pd.Series, direction: int, mode: str):
    """Simulate exits for entries at next-bar open. Returns net index points per trade.
    mode='fixed'  : +1.2 ATR target / -0.7 ATR stop / 6 bars (V12 baseline)
    mode='managed': stop 0.7 ATR; T1 1.0 ATR -> book 50% & stop to breakeven;
                    T2 2.0 ATR -> book 25% & trail 1 ATR; T3 3.0 ATR -> exit rest; max 12 bars;
                    early exit if a bar closes beyond EMA9 against the trade after T1."""
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    atr = X["atr_14"].to_numpy(float)
    ema9 = df["close"].ewm(span=9, adjust=False).mean().to_numpy(float)
    day = pd.to_datetime(df["timestamp"]).dt.date.to_numpy()
    mins = (pd.to_datetime(df["timestamp"]).dt.hour * 60 + pd.to_datetime(df["timestamp"]).dt.minute - 555).to_numpy()
    out = {}
    busy = -1
    for i in np.flatnonzero(entries.to_numpy()):
        if i <= busy or i + 1 >= len(df) or day[i + 1] != day[i] or not (5 <= mins[i] <= 325):
            continue
        a, e, d = atr[i], o[i + 1], direction
        stop = e - d * 0.7 * a
        pnl, size, j = 0.0, 1.0, i + 1
        last = i + 1 + (6 if mode == "fixed" else 12)
        t1 = t2 = False
        while j < min(last, len(df)) and day[j] == day[i]:
            adverse = l[j] if d > 0 else h[j]
            fav = h[j] if d > 0 else l[j]
            if (adverse - stop) * d <= 0:                      # stop first (conservative)
                pnl += size * (stop - e) * d; size = 0; break
            if mode == "fixed":
                if (fav - e) * d >= 1.2 * a:
                    pnl += (1.2 * a); size = 0; break
            else:
                if not t1 and (fav - e) * d >= 1.0 * a:
                    pnl += 0.5 * 1.0 * a; size -= 0.5; t1 = True; stop = e
                if t1 and not t2 and (fav - e) * d >= 2.0 * a:
                    pnl += 0.25 * 2.0 * a; size -= 0.25; t2 = True
                if t2:
                    stop = max(stop, fav - a) if d > 0 else min(stop, fav + a)
                    if (fav - e) * d >= 3.0 * a:
                        pnl += size * 3.0 * a; size = 0; break
                if t1 and (c[j] - ema9[j]) * d < 0:            # momentum lost after T1
                    pnl += size * (c[j] - e) * d; size = 0; break
            j += 1
        if size > 0:
            jj = min(j, len(df) - 1) if day[min(j, len(df) - 1)] == day[i] else j - 1
            pnl += size * (c[jj] - e) * d
        out[i] = pnl - COST_INDEX_PTS
        busy = j
    return pd.Series(out, dtype=float)


def exits_report(df, X):
    st = movement_stages(X, df)
    days = pd.to_datetime(df["timestamp"]).dt.date
    half = sorted(days.unique())[len(days.unique()) // 2]
    rows = []
    for name, d in [("EARLY_UP", 1), ("CONFIRMED_UP", 1), ("REVERSAL_UP", 1), ("EARLY_DN", -1), ("CONFIRMED_DN", -1), ("REVERSAL_DN", -1)]:
        for mode in ("fixed", "managed"):
            r = managed_exit_sim(df, X, st[name], d, mode)
            dd = days.iloc[r.index]
            rows.append({"stage": name, "exit": mode, "H1": summarize(r[(dd < half).to_numpy()]),
                         "H2": summarize(r[(dd >= half).to_numpy()])})
    return rows


def regimes_report(df, X):
    st = movement_stages(X, df)
    reg = intraday_regime(X)
    y, m = labels(df, 1.2, 0.7, 6)
    valid = m["status"] != "skip"
    rows = []
    for rg in ["TREND_UP", "TREND_DOWN", "RANGE", "HIGH_VOL", "LOW_VOL"]:
        for name, side in [("EARLY_UP", "ce"), ("EARLY_DN", "pe"), ("CONFIRMED_UP", "ce"), ("CONFIRMED_DN", "pe"), ("ALL", "ce"), ("ALL", "pe")]:
            mask = (st[name] if name != "ALL" else True) & valid & (reg == rg)
            rows.append({"regime": rg, "stage": name, "trade": side.upper(),
                         **summarize(m[f"ret_{side}_pts"][mask] - COST_INDEX_PTS)})
    return rows


def risk_report(df, X):
    """Apply risk rules to the trade stream of EARLY+CONFIRMED (both directions, fixed exits)."""
    st = movement_stages(X, df)
    trades = []
    for name, d in [("EARLY_UP", 1), ("CONFIRMED_UP", 1), ("EARLY_DN", -1), ("CONFIRMED_DN", -1)]:
        r = managed_exit_sim(df, X, st[name], d, "fixed")
        trades += [(i, v) for i, v in r.items()]
    t = pd.DataFrame(trades, columns=["i", "pts"]).sort_values("i").drop_duplicates("i")
    t["day"] = pd.to_datetime(df["timestamp"].iloc[t["i"]]).dt.date.to_numpy()

    def run(daily_cap_pts=None, streak_stop=None):
        kept = []
        for _, g in t.groupby("day"):
            pnl, streak = 0.0, 0
            for v in g["pts"]:
                if daily_cap_pts is not None and pnl <= -daily_cap_pts: break
                if streak_stop is not None and streak >= streak_stop: break
                kept.append(v); pnl += v
                streak = streak + 1 if v < 0 else 0
        k = pd.Series(kept)
        eq = k.cumsum()
        return {**summarize(k), "total": round(float(k.sum()), 1), "max_dd": round(float((eq.cummax() - eq).max()), 1)}
    return {"no_rules": run(), "daily_cap_60pts": run(daily_cap_pts=60), "stop_after_3_losses": run(streak_stop=3),
            "both": run(60, 3)}


# Scheduled macro events with well-established dates (decision days, IST trading session affected)
# FOMC decisions land ~23:30 IST -> impact is the NEXT Indian session (listed here).
EVENT_DAYS = {
    "FOMC (next session)": ["2025-06-19", "2025-07-31", "2025-09-18", "2025-10-30", "2025-12-11",
                            "2026-01-29", "2026-03-19", "2026-04-30", "2026-06-18", "2026-07-30",
                            "2026-09-17", "2026-10-29"],
    "RBI MPC decision":    ["2025-06-06", "2025-08-06", "2025-10-01", "2025-12-05"],
    "Union Budget":        ["2026-02-01"],
}


def events_report(df, X):
    d = pd.to_datetime(df["timestamp"]).dt.date.astype(str)
    daily = df.assign(day=d).groupby("day").agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"))
    daily["range_pct"] = (daily.h - daily.l) / daily.o * 100
    daily["gap_pct"] = (daily.o / daily.c.shift(1) - 1).abs() * 100
    base = {"days": int(len(daily)), "median_range_pct": round(float(daily.range_pct.median()), 2),
            "median_abs_gap_pct": round(float(daily.gap_pct.median()), 2)}
    out = {"all_days": base}
    for k, ds in EVENT_DAYS.items():
        sub = daily.loc[daily.index.isin(ds)]
        out[k] = {"days_found": int(len(sub)), "median_range_pct": round(float(sub.range_pct.median()), 2) if len(sub) else None,
                  "median_abs_gap_pct": round(float(sub.gap_pct.median()), 2) if len(sub) else None}
    return out


if __name__ == "__main__":
    import warnings, logging
    warnings.filterwarnings("ignore"); logging.disable(logging.INFO)
    what = sys.argv[1] if len(sys.argv) > 1 else "stages"
    df, X = load()
    fn = {"stages": stages_report, "exits": exits_report, "regimes": regimes_report,
          "risk": risk_report, "events": events_report, "speed": speed_report}[what]
    res = fn(df, X)
    if isinstance(res, list):
        for r in res: print(json.dumps(r, default=str))
    else:
        print(json.dumps(res, indent=1, default=str))


# ── V13-A: does acting at 1-minute (tick-stream) speed help? ─────────────────
def _sim_1m(m1, start_idx, d, entry, atr, horizon_min=30, cost=None):
    """Exit simulation on 1-min bars from start_idx (the entry bar). Stop first. Same session."""
    cost = COST_INDEX_PTS if cost is None else cost
    stop, tgt = entry - d * 0.7 * atr, entry + d * 1.2 * atr
    day = m1["day"].iat[start_idx]
    j = start_idx
    last = min(start_idx + horizon_min, len(m1))
    while j < last and m1["day"].iat[j] == day:
        h, l = m1["high"].iat[j], m1["low"].iat[j]
        if (l - stop) * d <= 0 if d > 0 else (h - stop) * d <= 0:
            return -0.7 * atr - cost
        if (h - tgt) * d >= 0 if d > 0 else (l - tgt) * d >= 0:
            return 1.2 * atr - cost
        j += 1
    jj = max(start_idx, min(j, len(m1)) - 1)
    return (m1["close"].iat[jj] - entry) * d - cost


def speed_report(df, X):
    from .db_manager import load_candles
    m1 = load_candles("NIFTY", "ONE_MINUTE").reset_index(drop=True)
    m1["ts"] = pd.to_datetime(m1["timestamp"]); m1["day"] = m1["ts"].dt.date
    pos1 = {t: i for i, t in enumerate(m1["ts"])}
    st = movement_stages(X, df)
    ts5 = pd.to_datetime(df["timestamp"])
    day5 = ts5.dt.date
    atr = X["atr_14"]
    first_day = m1["day"].min()
    res = {"A_5min_close": [], "B_1min_trigger": []}
    earlier_min, entry_gain = [], []
    for d, s_early, box_col, run_col in ((1, "EARLY_UP", "box_hi", "run_up_atr_6"), (-1, "EARLY_DN", "box_lo", "run_dn_atr_6")):
        for i in range(7, len(df) - 1):
            if day5.iat[i] < first_day or day5.iat[i] != day5.iat[i - 1]:
                continue
            mins = ts5.iat[i].hour * 60 + ts5.iat[i].minute - 555
            if not (5 <= mins <= 325):
                continue
            a_prev = atr.iat[i - 1]
            box = st[box_col].iat[i]
            lo_box, hi_box = st["box_lo"].iat[i], st["box_hi"].iat[i]
            if not (np.isfinite(a_prev) and np.isfinite(box)) or (hi_box - lo_box) / a_prev >= 2.5 or X[run_col].iat[i - 1] > 1.8:
                continue
            # ---- B: first 1-min close beyond the box inside this 5-min bar
            b_entry_idx, b_min = None, None
            for k in range(5):
                t = ts5.iat[i] + pd.Timedelta(minutes=k)
                p = pos1.get(t)
                if p is None:
                    continue
                c1 = m1["close"].iat[p]
                if (c1 - (box + d * 0.05 * a_prev)) * d > 0:
                    if p + 1 < len(m1) and m1["day"].iat[p + 1] == day5.iat[i]:
                        b_entry_idx, b_min = p + 1, k + 1
                    break
            if b_entry_idx is not None:
                e = m1["open"].iat[b_entry_idx]
                res["B_1min_trigger"].append((day5.iat[i], _sim_1m(m1, b_entry_idx, d, e, a_prev)))
            # ---- A: the 5-min bar closes as EARLY -> enter at next 5-min open (= next 1-min open)
            if bool(st[s_early].iat[i]):
                p = pos1.get(ts5.iat[i] + pd.Timedelta(minutes=5))
                if p is not None:
                    e = m1["open"].iat[p]
                    res["A_5min_close"].append((day5.iat[i], _sim_1m(m1, p, d, e, a_prev)))
                    if b_entry_idx is not None:
                        earlier_min.append(5 - b_min)
                        entry_gain.append((e - m1["open"].iat[b_entry_idx]) * d)
    days = sorted({x[0] for v in res.values() for x in v})
    half = days[len(days) // 2] if days else None
    out = {}
    for k, v in res.items():
        s = pd.Series([x[1] for x in v]); dd = pd.Series([x[0] for x in v])
        out[k] = {"all": summarize(s), "H1": summarize(s[(dd < half).to_numpy()]), "H2": summarize(s[(dd >= half).to_numpy()])}
    out["when_both_fire"] = {"n": len(earlier_min), "median_minutes_earlier": float(np.median(earlier_min)) if earlier_min else None,
                             "median_entry_better_by_pts": round(float(np.median(entry_gain)), 2) if entry_gain else None,
                             "mean_entry_better_by_pts": round(float(np.mean(entry_gain)), 2) if entry_gain else None}
    out["days_with_1min_data"] = len(days)
    return out
