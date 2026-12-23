"""
Part V — meta-labelling of the P1 momentum-burst signal on ICICI Breeze 1-second history (pre-registered in
docs/SCALP_RESEARCH.md Part V, 1 Dec 2026, BEFORE any P1 trade was simulated on Breeze data; coding notes in the
"Part V note" committed before the run). Every number below is fixed by that text; do not change them after results.

P1 trigger (exactly the live engine, scalp_research.r2_trigger) on Angel NIFTY 1-min candles; T = bar start + 60 s.
Trade on Breeze 1-s option trade bars: entry = first bar close in (T+1 s, T+10 s] + Rs0.50; then each second sell value =
bar close - Rs0.50; target +10 / stop -10 / else the last bar at or before entry + 300 s (older than 15 s -> dropped).
Net = sell - entry - charges_per_unit. Live rules: one position at a time, 2-min cooldown, max 10 trades a day. y = net > 0.
18 features known at T. LightGBM and logistic regression x thresholds 0.55 / 0.60 = 4 candidates.
Walk-forward over usable normal Breeze days <= 30 Nov 2026: first 40 days train only; each later day refits on all
earlier days' triggers and filters that day's triggers. Baseline = unfiltered P1 with the same rules.
Runs once, only with >= 130 usable days. Nothing here produces live signals or orders; futures are an input only.

CLI: python -m ml_pipeline.scalp_meta status | run
"""
import json
import logging
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .config import MODELS_DIR
from .orderflow_features import charges_per_unit
from . import scalp_leadlag as L

logger = logging.getLogger("ScalpMeta")
REPORT = MODELS_DIR / "scalp_meta_report.json"

# ── Part V constants (pre-registered) ──
LAST_DAY = "2026-11-30"
MIN_DAYS = 130
TRAIN_ONLY_DAYS = 40
WINDOW = ("09:30", "15:00")            # trigger bar (minute start label, as the live engine's `hm`)
ENTRY_FROM_S, ENTRY_TO_S = 2, 10       # (T+1 s, T+10 s] -> bars labelled T+2 .. T+10
HALF_SPREAD = 0.50
HALF_SPREAD_STRESS = 1.00
TARGET_PTS = STOP_PTS = 10.0
HOLD_S = 300
EXIT_STALE_S = 15
COOLDOWN_S = 120
MAX_TRADES_DAY = 10
FUT_FFILL_S = 5
SEED = 7
LGB = dict(n_estimators=200, learning_rate=0.03, num_leaves=7, min_child_samples=30, subsample=0.8, subsample_freq=1,
           colsample_bytree=0.8, reg_lambda=5.0, random_state=SEED, verbosity=-1)
LR_C = 0.1
CANDIDATES = {"LGB-0.55": ("lgb", 0.55), "LGB-0.60": ("lgb", 0.60), "LR-0.55": ("lr", 0.55), "LR-0.60": ("lr", 0.60)}
N_BOOT = 10_000
BAR = {"min_trades": 150, "low_pct": 1.25, "pf": 1.2}

FEATURES = ["r3_atr", "atr", "ema_gap_atr", "r15_atr", "r60_atr", "day_move_atr", "range_pos", "min_since_open",
            "n_prior_triggers",
            "f_r10", "f_r30", "f_r60",
            "o_d60", "o_d180", "o_trade_secs60", "o_vol60", "o_prem",
            "dte"]


# ─── days ────────────────────────────────────────────────────────────────────
def usable_days(last_day: str = LAST_DAY) -> Tuple[List[str], Dict[str, str]]:
    """Normal complete Breeze days <= last_day (Part Q definition), OLDEST first; plus excluded days with reasons."""
    days, excluded = [], {}
    if not L.BREEZE_DIR.exists():
        return days, excluded
    for p in sorted(q for q in L.BREEZE_DIR.iterdir() if q.is_dir()):
        d = p.name
        if d > last_day or not (p / "_complete").exists():
            continue
        futs = list(p.glob("FUT_*.csv.gz"))
        if not futs:
            excluded[d] = "no future file"
            continue
        f = L._read_bars(futs[0])
        mins = f.index.floor("min")
        hms = mins.strftime("%H:%M:%S")
        mins = mins[(hms >= L.WINDOW[0]) & (hms < L.WINDOW[1])].unique()
        n_min = len(pd.date_range(f"{d} {L.WINDOW[0]}", f"{d} {L.WINDOW[1]}", freq="1min", inclusive="left"))
        if len(mins) < L.NORMAL_MIN_SHARE * n_min:
            excluded[d] = f"not a normal session (future bars in {len(mins)}/{n_min} minutes)"
            continue
        days.append(d)
    return days, excluded


# ─── P1 triggers on 1-min candles ────────────────────────────────────────────
def triggers(g: pd.DataFrame) -> List[Dict]:
    """g: one day's Angel 1-min NIFTY candles (index = minute start; open/high/low/close). Every P1 trigger with its
    nine candle features. ATR/EMA from that day's bars only, as the live engine."""
    from .scalp_research import r2_trigger
    g = g.sort_index()
    c = g["close"].to_numpy(float)
    hi, lo = g["high"].to_numpy(float), g["low"].to_numpy(float)
    atr = (g["high"] - g["low"]).rolling(14, min_periods=5).mean().to_numpy(float)
    e9 = g["close"].ewm(span=9, adjust=False).mean().to_numpy(float)
    e21 = g["close"].ewm(span=21, adjust=False).mean().to_numpy(float)
    hm = g.index.strftime("%H:%M")
    day0 = g.index[0].normalize()
    open0 = float(g["open"].iloc[0])
    out, n_prior = [], 0
    for i in range(len(g)):
        if not (WINDOW[0] <= hm[i] <= WINDOW[1]):
            continue
        side = r2_trigger(c, atr, e9, e21, None, None, i)
        if not side:
            continue
        a = atr[i]
        T = g.index[i] + pd.Timedelta(seconds=60)
        rng = hi[:i + 1].max() - lo[:i + 1].min()
        out.append({"T": T, "side": side, "strike": round(c[i] / 50.0) * 50.0,
                    "r3_atr": (c[i] - c[i - 3]) / a,
                    "atr": a,
                    "ema_gap_atr": (e9[i] - e21[i]) / a,
                    "r15_atr": (c[i] - c[i - 15]) / a if i >= 15 else np.nan,
                    "r60_atr": (c[i] - c[i - 60]) / a if i >= 60 else np.nan,
                    "day_move_atr": (c[i] - open0) / a,
                    "range_pos": (c[i] - lo[:i + 1].min()) / rng if rng > 0 else np.nan,
                    "min_since_open": (T - (day0 + pd.Timedelta(hours=9, minutes=15))).total_seconds() / 60.0,
                    "n_prior_triggers": n_prior})
        n_prior += 1
    return out


# ─── Breeze day ──────────────────────────────────────────────────────────────
def _read_vol_bars(path: Path) -> pd.DataFrame:
    d = pd.read_csv(path, usecols=["datetime", "close", "volume"])
    d["datetime"] = pd.to_datetime(d["datetime"])
    d = d.dropna(subset=["close"]).drop_duplicates("datetime", keep="last").set_index("datetime")
    return d[d["close"] > 0]


class BreezeDay:
    """Lazy per-day access to the future and the option files (grid = 09:15:00 .. 15:30:00, 1 s)."""

    def __init__(self, day: str, root: Path = None):
        self.day = day
        self.dir = (root or L.BREEZE_DIR) / day
        self.grid = L._grid(day)
        self.t0 = self.grid[0]
        futs = list(self.dir.glob("FUT_*.csv.gz"))
        self.F = (L._read_bars(futs[0]).reindex(self.grid).ffill(limit=FUT_FFILL_S).to_numpy(float)
                  if futs else np.full(len(self.grid), np.nan))
        exps = {f.name[:-7].split("_")[2] for f in self.dir.glob("[CP]E_*.csv.gz")}
        self.expiry = min(exps) if exps else None          # the expiry the download used (pick_expiry skip0)
        self._opts: Dict[Tuple[str, float], Optional[Dict]] = {}

    def idx(self, ts: pd.Timestamp) -> int:
        return int((ts - self.t0).total_seconds())

    def opt(self, side: str, strike: float) -> Optional[Dict]:
        key = (side, float(strike))
        if key not in self._opts:
            f = self.dir / f"{side}_{int(strike)}_{self.expiry}.csv.gz"
            if not f.exists():
                self._opts[key] = None
            else:
                b = _read_vol_bars(f)
                c = b["close"].reindex(self.grid).to_numpy(float)
                v = b["volume"].reindex(self.grid).to_numpy(float)
                li, lp = L._last_bar(c)
                self._opts[key] = {"close": c, "bar": np.isfinite(c), "vol": np.nan_to_num(v), "last_idx": li, "last_px": lp}
        return self._opts[key]


def breeze_features(D: BreezeDay, side: str, strike: float, T_i: int, cal=None) -> Dict[str, float]:
    """Futures + option features from bars labelled <= T-1 s (complete by T)."""
    k = T_i - 1
    sgn = 1.0 if side == "CE" else -1.0
    F = D.F
    out = {}
    for w in (10, 30, 60):
        out[f"f_r{w}"] = sgn * (F[k] - F[k - w]) if k - w >= 0 else np.nan
    o = D.opt(side, strike)
    if o is None or k < 0:
        out.update({"o_d60": np.nan, "o_d180": np.nan, "o_trade_secs60": np.nan, "o_vol60": np.nan, "o_prem": np.nan})
    else:
        lp = o["last_px"]
        out["o_d60"] = lp[k] - lp[k - 60] if k >= 60 else np.nan
        out["o_d180"] = lp[k] - lp[k - 180] if k >= 180 else np.nan
        lo_ = max(k - 59, 0)
        out["o_trade_secs60"] = float(o["bar"][lo_:k + 1].sum())
        out["o_vol60"] = float(o["vol"][lo_:k + 1].sum())
        out["o_prem"] = lp[k]
    if cal is not None and D.expiry:
        out["dte"] = float(cal.sessions_between(date.fromisoformat(D.day), date.fromisoformat(D.expiry)))
    else:
        out["dte"] = float(np.busday_count(D.day, D.expiry)) if D.expiry else np.nan
    return out


def simulate_trade(o: Optional[Dict], T_i: int, n: int) -> Dict:
    """One P1 trade on option 1-s trade bars. Returns status 'ok' / 'no_contract' / 'no_fill' / 'dropped' with
    entry/exit bar indices and gross bar prices (costs applied later)."""
    if o is None:
        return {"status": "no_contract"}
    bar, close = o["bar"], o["close"]
    ent = [k for k in range(T_i + ENTRY_FROM_S, min(T_i + ENTRY_TO_S, n - 1) + 1) if bar[k]]
    if not ent:
        return {"status": "no_fill"}
    e = ent[0]
    entry = close[e] + HALF_SPREAD
    end = e + HOLD_S
    for k in range(e + 1, min(end, n - 1) + 1):
        if not bar[k]:
            continue
        sell = close[k] - HALF_SPREAD
        if sell >= entry + TARGET_PTS or sell <= entry - STOP_PTS:
            return {"status": "ok", "e": e, "x": k, "entry_bar": float(close[e]), "exit_bar": float(close[k]),
                    "how": "target" if sell >= entry + TARGET_PTS else "stop", "busy_to": k}
    x = o["last_idx"][min(end, n - 1)]
    if end >= n or x < e or end - x > EXIT_STALE_S:
        return {"status": "dropped", "e": e, "busy_to": end}
    return {"status": "ok", "e": e, "x": int(x), "entry_bar": float(close[e]), "exit_bar": float(close[x]),
            "how": "time", "busy_to": end}


def net(entry_bar, exit_bar, hs: float):
    b = np.asarray(entry_bar, float) + hs
    s = np.maximum(np.asarray(exit_bar, float) - hs, 0.05)
    return s - b - charges_per_unit(b, s)


def day_table(day: str, candles: Optional[pd.DataFrame], cal=None, root: Path = None) -> pd.DataFrame:
    """All P1 triggers of one Breeze day: features, simulated trade, label."""
    cols = ["day", "t", "T_i", "side", "strike", *FEATURES, "status", "e", "busy_to", "entry_bar", "exit_bar", "how",
            "net", "y"]
    if candles is None or candles.empty:
        return pd.DataFrame(columns=cols)
    D = BreezeDay(day, root)
    n = len(D.grid)
    rows = []
    for tr in triggers(candles):
        T_i = D.idx(tr["T"])
        if not (0 < T_i < n):
            continue
        r = {"day": day, "t": tr["T"].strftime("%H:%M:%S"), "T_i": T_i, "side": tr["side"], "strike": tr["strike"],
             **{k: tr[k] for k in FEATURES[:9]}, **breeze_features(D, tr["side"], tr["strike"], T_i, cal)}
        s = simulate_trade(D.opt(tr["side"], tr["strike"]), T_i, n)
        r.update({"status": s["status"], "e": s.get("e", np.nan), "busy_to": s.get("busy_to", np.nan),
                  "entry_bar": s.get("entry_bar", np.nan), "exit_bar": s.get("exit_bar", np.nan), "how": s.get("how")})
        if s["status"] == "ok":
            r["net"] = float(net(s["entry_bar"], s["exit_bar"], HALF_SPREAD))
            r["y"] = int(r["net"] > 0)
        else:
            r["net"], r["y"] = np.nan, np.nan
        rows.append(r)
    return pd.DataFrame(rows, columns=cols)


# ─── live position rules ─────────────────────────────────────────────────────
def apply_rules(t: pd.DataFrame) -> pd.DataFrame:
    """Accepted triggers of ONE day in time order -> the trades the live engine would take: one position at a time,
    2-min cooldown after the exit, max 10 a day. No-fill / no-contract triggers open nothing; a dropped trade holds
    its slot to entry + 300 s and counts toward the 10."""
    taken, free_at = [], -1
    for _, r in t.sort_values("T_i").iterrows():
        if len(taken) >= MAX_TRADES_DAY:
            break
        if r["T_i"] < free_at or r["status"] in ("no_fill", "no_contract"):
            continue
        taken.append(r)
        free_at = int(r["busy_to"]) + COOLDOWN_S
    return pd.DataFrame(taken, columns=t.columns)


# ─── models ──────────────────────────────────────────────────────────────────
def fit(kind: str, X: pd.DataFrame, y: np.ndarray):
    if kind == "lgb":
        import lightgbm as lgb
        return lgb.LGBMClassifier(**LGB).fit(X, y)
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                         LogisticRegression(C=LR_C, max_iter=2000)).fit(X, y)


def walk_forward(tables: Dict[str, pd.DataFrame], days: List[str]) -> Dict[str, pd.DataFrame]:
    """days oldest first. Returns per candidate (plus 'BASE') the trades taken on the test days."""
    test_days = days[TRAIN_ONLY_DAYS:]
    out = {k: [] for k in [*CANDIDATES, "BASE"]}
    for d in test_days:
        te = tables[d]
        if te.empty:
            continue
        base = apply_rules(te)
        out["BASE"].append(base)
        tr = pd.concat([tables[x] for x in days if x < d], ignore_index=True)
        tr = tr[tr["status"] == "ok"]
        if tr.empty or tr["y"].nunique() < 2:
            continue
        p = {}
        for kind in ("lgb", "lr"):
            m = fit(kind, tr[FEATURES].astype(float), tr["y"].astype(int).to_numpy())
            p[kind] = m.predict_proba(te[FEATURES].astype(float))[:, 1]
        for name, (kind, th) in CANDIDATES.items():
            acc = te.assign(p=p[kind])[p[kind] >= th]
            out[name].append(apply_rules(acc))
    return {k: (pd.concat(v, ignore_index=True) if v else pd.DataFrame()) for k, v in out.items()}


# ─── scoring ─────────────────────────────────────────────────────────────────
def _day_stats(T: pd.DataFrame, days: List[str], col: str = "net") -> Tuple[np.ndarray, np.ndarray]:
    ok = T[T["status"] == "ok"] if len(T) else T
    s = np.array([ok.loc[ok["day"] == d, col].sum() if len(ok) else 0.0 for d in days], float)
    c = np.array([(ok["day"] == d).sum() if len(ok) else 0 for d in days], float)
    return s, c


def paired_boot_low(F: pd.DataFrame, B: pd.DataFrame, days: List[str], pct: float, seed: int = SEED) -> float:
    """Day-paired bootstrap of (filtered - unfiltered expectancy): same resampled days for both."""
    fs, fc = _day_stats(F, days)
    bs, bc = _day_stats(B, days)
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(days), size=(N_BOOT, len(days)))
    with np.errstate(invalid="ignore", divide="ignore"):
        diff = fs[pick].sum(1) / fc[pick].sum(1) - bs[pick].sum(1) / bc[pick].sum(1)
    return float(np.nanpercentile(diff, pct))


def score(T: pd.DataFrame, B: pd.DataFrame, test_days: List[str]) -> Dict:
    ok = T[T["status"] == "ok"] if len(T) else pd.DataFrame(columns=["day", "net", "entry_bar", "exit_bar"])
    x = ok["net"].to_numpy(float)
    ids = ok["day"].to_numpy()
    x_st = net(ok["entry_bar"], ok["exit_bar"], HALF_SPREAD_STRESS) if len(ok) else np.array([])
    old, new = test_days[:len(test_days) // 2], test_days[len(test_days) // 2:]

    def _exp(sel):
        m = np.isin(ids, sel)
        return float(x[m].mean()) if m.any() else float("nan")
    r = {"trades": int(len(x)), "dropped": int((T["status"] == "dropped").sum()) if len(T) else 0,
         "expectancy_pts": float(x.mean()) if len(x) else float("nan"),
         "win_rate": float((x > 0).mean()) if len(x) else float("nan"),
         "pf": L._pf(x) if len(x) else float("nan"),
         "boot_low": L._boot_low(ids, x, BAR["low_pct"]) if len(x) else float("nan"),
         "exp_older_half": _exp(old), "exp_newer_half": _exp(new),
         "expectancy_stress_pts": float(np.mean(x_st)) if len(x_st) else float("nan"),
         "per_lot_rs": float(x.mean() * 65) if len(x) else float("nan")}
    if B is not None:
        r["vs_baseline_boot_low"] = paired_boot_low(T, B, test_days, BAR["low_pct"]) if len(x) else float("nan")
    return r


def passes(s: Dict) -> Dict[str, bool]:
    g = lambda k: s.get(k) if s.get(k) is not None and not np.isnan(s.get(k)) else -1e9   # PF may be +inf
    return {"1 >= 150 trades": s["trades"] >= BAR["min_trades"],
            "2 expectancy > 0 and boot 1.25% > 0": g("expectancy_pts") > 0 and g("boot_low") > 0,
            "3 PF >= 1.2": g("pf") >= BAR["pf"],
            "4 both halves > 0": g("exp_older_half") > 0 and g("exp_newer_half") > 0,
            "5 > 0 at Rs1.00 each side": g("expectancy_stress_pts") > 0,
            "6 filter adds value (paired boot 1.25% > 0)": g("vs_baseline_boot_low") > 0}


# ─── run ─────────────────────────────────────────────────────────────────────
def _load_report() -> Dict:
    try:
        return json.loads(REPORT.read_text())
    except Exception:
        return {}


def _save(rep: Dict):
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rep, indent=1, default=str))


def run(force: bool = False, candles_fn: Callable = None, cal=None) -> Dict:
    rep = _load_report()
    if rep.get("verdict") and not force:
        return {"error": "Part V already run (pre-registration: run once)", "verdict": rep["verdict"]}
    days, excluded = usable_days()
    if len(days) < MIN_DAYS:
        return {"status": "NOT_ENOUGH_DAYS", "usable_days": len(days), "needed": MIN_DAYS,
                "message": f"Part V runs only with >= {MIN_DAYS} usable normal Breeze days <= {LAST_DAY}."}
    if candles_fn is None:
        from .scalp_research import load_index
        idx = load_index()
        candles_fn = lambda d: idx.get(date.fromisoformat(d))
    if cal is None:
        from .option_pricing import SessionCalendar
        cal = SessionCalendar()
    tables, no_candles = {}, []
    for d in days:
        g = candles_fn(d)
        if g is None or len(g) == 0:
            no_candles.append(d)
        tables[d] = day_table(d, g, cal)
        logger.info("%s: %d triggers", d, len(tables[d]))
    test_days = days[TRAIN_ONLY_DAYS:]
    res = walk_forward(tables, days)
    B = res["BASE"]
    allt = pd.concat(tables.values(), ignore_index=True)
    cands = {}
    for name in CANDIDATES:
        s = score(res[name], B, test_days)
        s["checks"] = passes(s)
        s["pass"] = all(s["checks"].values())
        cands[name] = s
    passing = [k for k, s in cands.items() if s["pass"]]
    chosen = max(passing, key=lambda k: cands[k]["boot_low"]) if passing else None
    rep = {"run_at": datetime.now().isoformat(timespec="seconds"), "protocol": "docs/SCALP_RESEARCH.md Part V",
           "usable_days": len(days), "days": [days[0], days[-1]], "train_only_days": [days[0], days[TRAIN_ONLY_DAYS - 1]],
           "test_days": [test_days[0], test_days[-1]], "n_test_days": len(test_days), "excluded_days": excluded,
           "days_without_angel_candles": no_candles,
           "triggers": {"all": int(len(allt)), **{k: int(v) for k, v in allt["status"].value_counts().items()}},
           "baseline_unfiltered": score(B, None, test_days), "candidates": cands, "chosen": chosen,
           "verdict": "PASS" if chosen else "FAIL"}
    _save(rep)
    return rep


def status() -> Dict:
    days, excluded = usable_days()
    rep = _load_report()
    return {"usable_days": len(days), "needed": MIN_DAYS, "oldest": days[0] if days else None,
            "newest": days[-1] if days else None, "excluded_days": excluded, "verdict": rep.get("verdict")}


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "run":
        if _market_hours(datetime.now()) and "--force" not in sys.argv:
            sys.exit("Part V runs only after market hours (not 09:00-15:45 on weekdays).")
        r = run()
    else:
        r = status()
    print(json.dumps(r, indent=1, default=str))
