"""
Part AR — the "real start" model (research only). Pre-registered in docs/SCALP_RESEARCH.md "Part AR" (10 Dec 2026,
17c4973), committed BEFORE this code; every number below is fixed by it. Nothing imports this script.

At the first seconds of a NIFTY move (a point-in-time start trigger on the 1-s synthetic forward), predict whether it
is a REAL start (+12 points more before -8, within 10 minutes) or a false one, from 21 inputs that exist at that
second. Trade only predicted real starts: ATM CE (up) / PE (down), real Breeze prices +/- Rs 0.15, all charges.

Stages:
  dev       monthly walk-forward on Breeze development days 14 May - 31 Aug 2026 (8 variants); writes dev_result.json
  freeze    refit the chosen variant on all development days (only if the go-condition holds); writes frozen/
  validate  ONE run on the reserved Breeze days 1 Sep - 24 Nov 2026 with the frozen model; writes validation_result.json

Reads (read-only): data/history_bench/<day>.pkl (F), data/breeze_1s/<day>/CE_*/PE_* (FUT never read), db/custom.db
(Angel 1-minute NIFTY candles, INDIAVIX daily). Development never opens a day after 31 Aug 2026.
Refuses 09:00-15:45 on weekdays.
"""
import hashlib
import json
import pickle
import sqlite3
import sys
import warnings
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from ml_pipeline import history_bench as hb
from ml_pipeline import outcome_ledger as ol
from ml_pipeline import scalp_research as sr
from ml_pipeline.config import PROJECT_ROOT
from ml_pipeline.orderflow_features import charges_per_unit

HERE = Path(__file__).resolve().parent
FROZEN = HERE / "frozen"
DEV_RESULT, VAL_RESULT = HERE / "dev_result.json", HERE / "validation_result.json"
EVENTS_DEV = HERE / "events_dev.pkl"
PROTOCOL = "docs/SCALP_RESEARCH.md Part AR (17c4973)"

# ── fixed by the pre-registration ──
DEV_FIRST, DEV_LAST = "2026-05-14", "2026-08-31"
VAL_FIRST, VAL_LAST = "2026-09-01", "2026-11-24"
T_FIRST, T_LAST = 600, 19500            # 09:25:00 and 14:40:00, seconds after 09:15:00
WIN_S, ATR_MULT, FRESH_S = 60, 1.0, 300
ENTRY_DELAY_S = 2
TGT_PTS, STOP_PTS, TSTOP_S = 12.0, 8.0, 600
REACT_S = 1
OR_END_S = 900                          # 09:30:00
INPUTS = ["mv_atr", "mv_secs", "accel", "pullback", "brk_day", "brk_or", "brk_prev", "round_ahead", "squeeze",
          "atr_rel", "range_rel", "vix", "day_align", "trend15", "ema_align", "vol_surge", "dir_vol",
          "straddle_chg", "tod", "dte", "day_fizzle"]
MODELS = ("LR", "LGB")
QS = (0.5, 0.7, 0.8, 0.9)
DEV_MONTHS = ("2026-06", "2026-07", "2026-08")
MIN_DEV_TRADES, MIN_VAL_TRADES = 100, 60
N_BOOT, SEED = 10000, 7
CLIP = 5.0
LGB_PARAMS = dict(n_estimators=200, learning_rate=0.03, num_leaves=7, min_child_samples=50, subsample=0.8,
                  subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0, random_state=7, verbose=-1)


# ─── day data ───────────────────────────────────────────────────────────────────────────────────────────────────
def load_F(day: str) -> np.ndarray:
    obj = pd.read_pickle(hb.OUT_DIR / f"{day}.pkl")
    assert obj.get("version") == hb.TABLE_VERSION and obj["meta"]["day"] == day
    return np.asarray(obj["F"], float)


def vix_closes() -> Dict[str, float]:
    c = sqlite3.connect(f"file:{PROJECT_ROOT / 'db' / 'custom.db'}?mode=ro", uri=True)
    rows = c.execute("SELECT timestamp, close FROM candles WHERE symbol='INDIAVIX' AND timeframe='ONE_DAY' "
                     "ORDER BY timestamp").fetchall()
    c.close()
    return {str(ts)[:10]: float(v) for ts, v in rows}


class Options:
    """CE/PE close (bar of second d placed at d + 1 s, forward-filled <= 10 s, as Part AI) and volume of one day's
    nearest weekly expiry, loaded per strike on demand."""

    def __init__(self, day: str):
        self.day, self.dir = day, hb.BREEZE_DIR / day
        names = [p.name for p in self.dir.glob("*.csv.gz") if p.name.startswith(("CE_", "PE_"))]
        exps = sorted({n[:-7].split("_")[2] for n in names if n[:-7].split("_")[2] >= day})
        self.expiry = exps[0] if exps else None
        self.names, self.cache = set(names), {}
        self.n = hb.grid_len(day)
        self.grid0 = pd.Timestamp(f"{day} 09:15:00")

    def get(self, K: float, side: str) -> Optional[Dict[str, np.ndarray]]:
        key = (float(K), side)
        if key in self.cache:
            return self.cache[key]
        name = f"{side}_{int(K)}_{self.expiry}.csv.gz"
        o = None
        if self.expiry and name in self.names:
            df = pd.read_csv(self.dir / name, usecols=["datetime", "close", "volume"])
            close = hb.bar_series(df, self.day)
            if len(close) == self.n:
                pos = ((pd.to_datetime(df["datetime"]) + pd.Timedelta(seconds=1) - self.grid0).dt.total_seconds()
                       .to_numpy().astype(int))
                vol = np.zeros(self.n)
                ok = (pos >= 0) & (pos < self.n)
                np.add.at(vol, pos[ok], pd.to_numeric(df["volume"], errors="coerce").fillna(0).to_numpy(float)[ok])
                o = {"close": close, "bid": close - hb.HALF_SPREAD, "ask": close + hb.HALF_SPREAD, "vol": vol}
        self.cache[key] = o
        return o


def minute_arrays(g: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Angel 1-minute bars reindexed to minute slots 0..374 (09:15..15:29)."""
    m = ((g.index - g.index[0].normalize() - pd.Timedelta(hours=9, minutes=15)).total_seconds() // 60).astype(int)
    out = {}
    for col in ("close", "high", "low", "atr", "ema9", "ema21"):
        a = np.full(375, np.nan)
        ok = (m >= 0) & (m < 375)
        a[m[ok]] = g[col].to_numpy(float)[ok]
        out[col] = pd.Series(a).ffill().to_numpy()
    return out


# ─── starts, labels, inputs (pure given the arrays) ─────────────────────────────────────────────────────────────
def raw_starts(F: np.ndarray, atr_t: np.ndarray) -> np.ndarray:
    """+1 / -1 / 0 per second: the 60-s move from the window's extreme >= 1.0 x ATR, at a new window extreme."""
    s = pd.Series(F)
    lo = s.rolling(WIN_S + 1, min_periods=WIN_S // 2).min().to_numpy()
    hi = s.rolling(WIN_S + 1, min_periods=WIN_S // 2).max().to_numpy()
    plo = s.shift(1).rolling(WIN_S, min_periods=WIN_S // 2).min().to_numpy()
    phi = s.shift(1).rolling(WIN_S, min_periods=WIN_S // 2).max().to_numpy()
    with np.errstate(invalid="ignore"):
        up = (F - lo >= ATR_MULT * atr_t) & (F >= phi)
        dn = (hi - F >= ATR_MULT * atr_t) & (F <= plo)
    r = np.where(up, 1, np.where(dn, -1, 0))
    r[(np.arange(len(F)) < T_FIRST) | (np.arange(len(F)) > T_LAST)] = 0   # trigger window (freshness uses all)
    return r, up | dn


def fresh_starts(r: np.ndarray, any_raw: np.ndarray) -> List[int]:
    """Starts with no raw start (either side, any time of day) in the previous 300 s."""
    raw_idx = np.flatnonzero(any_raw)
    out = []
    for t in np.flatnonzero(r):
        k = np.searchsorted(raw_idx, t)               # raw starts strictly before t: raw_idx[:k]
        if k > 0 and raw_idx[k - 1] >= t - FRESH_S:
            continue
        out.append(int(t))
    return out


def label(F: np.ndarray, e: int, sg: int) -> Tuple[int, str, int]:
    """y, how ('target' / 'stop' / 'time'), resolution second, on F from F[e]."""
    R = F[e]
    path = F[e + 1:e + TSTOP_S + 1] * sg
    with np.errstate(invalid="ignore"):
        jt = np.flatnonzero(path >= R * sg + TGT_PTS)
        js = np.flatnonzero(path <= R * sg - STOP_PTS)
    t_ = jt[0] if len(jt) else 10 ** 9
    s_ = js[0] if len(js) else 10 ** 9
    if t_ < s_:
        return 1, "target", e + 1 + int(t_)
    if s_ < 10 ** 9:
        return 0, "stop", e + 1 + int(s_)
    return 0, "time", e + TSTOP_S


def option_net(o: Optional[Dict], e: int, how: str, res: int) -> Tuple[str, float]:
    if o is None:
        return "no_contract", float("nan")
    x = res + REACT_S if how != "time" else e + TSTOP_S + REACT_S
    st, _, _, net = ol.fill(o, e, x, stop=(how == "stop"))
    return st, net


def day_events(day: str, F: np.ndarray, g: pd.DataFrame, prev: Optional[pd.DataFrame], vix: Optional[float],
               opts: Options) -> List[Dict]:
    n = len(F)
    M = minute_arrays(g)
    sec = np.arange(n)
    last_bar = np.clip(sec // 60 - 1, -1, 374)
    atr_t = np.where(last_bar >= 0, M["atr"][np.maximum(last_bar, 0)], np.nan)
    r, any_raw = raw_starts(F, atr_t)
    starts = fresh_starts(r, any_raw)
    # basis F - spot at minute ends (bar j's close vs F at 60(j+1))
    ends = np.arange(1, 376) * 60
    basis_m = np.where(ends < n, F[np.minimum(ends, n - 1)] - M["close"], np.nan)
    prev_hi = float(prev["high"].max()) if prev is not None else np.nan
    prev_lo = float(prev["low"].min()) if prev is not None else np.nan
    dte = (date.fromisoformat(opts.expiry) - date.fromisoformat(day)).days if opts.expiry else np.nan
    dF = np.diff(F, prepend=np.nan)
    f0 = int(np.flatnonzero(np.isfinite(F))[0])     # first second with a path (09:15:00 is often empty)
    out = []
    for t in starts:
        sg = int(r[t])
        atr = atr_t[t]
        lb = last_bar[t]
        w = F[t - WIN_S:t + 1]
        if not np.isfinite(atr) or atr <= 0 or not np.isfinite(F[t]):
            continue
        s = t - WIN_S + int((len(w) - 1 - np.nanargmin(w[::-1])) if sg > 0 else (len(w) - 1 - np.nanargmax(w[::-1])))
        move = (F[t] - F[s]) * sg
        if not move > 0:
            continue
        seg = F[s:t + 1] * sg
        runmax = np.fmax.accumulate(np.nan_to_num(seg, nan=-np.inf))
        pull = np.nanmax(runmax - seg) / move
        before = F[:s] if s > 0 else F[:1]
        bas = np.nanmedian(basis_m[max(0, lb - 14):lb + 1]) if lb >= 0 else np.nan
        spot = F[t] - bas
        if sg > 0:
            brk_day = (F[t] - np.nanmax(before)) / atr
            brk_or = (F[t] - np.nanmax(F[:max(1, min(OR_END_S, s))])) / atr
            brk_prev = (spot - prev_hi) / atr
            round_ahead = (np.floor(spot / 100) * 100 + 100 - spot) / atr
        else:
            brk_day = (np.nanmin(before) - F[t]) / atr
            brk_or = (np.nanmin(F[:max(1, min(OR_END_S, s))]) - F[t]) / atr
            brk_prev = (prev_lo - spot) / atr
            round_ahead = (spot - np.ceil(spot / 100) * 100 + 100) / atr
        rv_s = np.nanstd(dF[max(1, s - 300):s + 1])
        rv_l = np.nanstd(dF[max(1, s - 1800):s + 1])
        atr_hist = M["atr"][:lb + 1] if lb >= 0 else np.array([np.nan])
        e = t + ENTRY_DELAY_S
        K = float(np.floor(F[t] / 50 + 0.5) * 50)
        side = "CE" if sg > 0 else "PE"
        oc, op = opts.get(K, "CE"), opts.get(K, "PE")
        o = oc if sg > 0 else op
        if oc is not None and op is not None:
            v60c, v60p = oc["vol"][t - 59:t + 1].sum(), op["vol"][t - 59:t + 1].sum()
            vLc, vLp = oc["vol"][max(0, t - 1799):t + 1].sum(), op["vol"][max(0, t - 1799):t + 1].sum()
            span = min(1800, t + 1)
            vol_surge = (v60c + v60p) / ((vLc + vLp) * 60.0 / span) if vLc + vLp > 0 else np.nan
            d60 = (v60c if sg > 0 else v60p) / (v60c + v60p) if v60c + v60p > 0 else np.nan
            dL = (vLc if sg > 0 else vLp) / (vLc + vLp) if vLc + vLp > 0 else np.nan
            dir_vol = d60 - dL
            straddle_chg = ((oc["close"][t] + op["close"][t]) - (oc["close"][s] + op["close"][s])) / move
        else:
            vol_surge = dir_vol = straddle_chg = np.nan
        y, how, res = label(F, e, sg)
        st, net = option_net(o, e, how, res)
        ema_ok = M["ema9"][lb] > M["ema21"][lb] if lb >= 0 else np.nan
        out.append({
            "day": day, "t": t, "sg": sg, "s": s, "K": K, "side": side, "y": y, "how": how, "res": res,
            "status": st, "net": net,
            "mv_atr": move / atr, "mv_secs": float(t - s),
            "accel": (F[t] - F[t - 10]) * sg / move, "pullback": pull,
            "brk_day": brk_day, "brk_or": brk_or, "brk_prev": brk_prev, "round_ahead": round_ahead,
            "squeeze": rv_s / rv_l if rv_l > 0 else np.nan,
            "atr_rel": atr / np.nanmedian(atr_hist) if np.isfinite(np.nanmedian(atr_hist)) else np.nan,
            "range_rel": (np.nanmax(F[:t + 1]) - np.nanmin(F[:t + 1])) / atr,
            "vix": vix if vix is not None else np.nan,
            "day_align": (F[t] - F[30]) * sg / atr,
            "trend15": (F[s] - F[max(f0, s - 900)]) * sg / atr,
            "ema_align": (1.0 if bool(ema_ok) == (sg > 0) else -1.0) if lb >= 0 else np.nan,
            "vol_surge": vol_surge, "dir_vol": dir_vol, "straddle_chg": straddle_chg,
            "tod": t / 60.0, "dte": float(dte),
        })
    # day memory: earlier starts whose label was known at t
    for i, ev in enumerate(out):
        known = [p["y"] for p in out[:i] if p["res"] < ev["t"]]
        ev["day_fizzle"] = (sum(1 for v in known if v == 0) + 1) / (len(known) + 2)
    return out


def build(days: List[str]) -> pd.DataFrame:
    idx = {str(d): g for d, g in sr.load_index().items()}
    all_days = sorted(idx)
    vix = vix_closes()
    vdays = sorted(vix)
    rows = []
    for day in days:
        F = load_F(day)
        g = idx[day]
        k = all_days.index(day)
        prev = idx[all_days[k - 1]] if k > 0 else None
        vprev = [d for d in vdays if d < day]
        ev = day_events(day, F, g, prev, vix[vprev[-1]] if vprev else None, Options(day))
        rows.extend(ev)
        print(f"  {day} starts {len(ev)}", flush=True)
    return pd.DataFrame(rows)


# ─── models ─────────────────────────────────────────────────────────────────────────────────────────────────────
class Model:
    def __init__(self, kind: str):
        self.kind = kind

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "Model":
        self.med = X.median()
        Z = X.fillna(self.med)
        if self.kind == "LR":
            from sklearn.linear_model import LogisticRegression
            self.mu, self.sd = Z.mean(), Z.std().replace(0, 1.0)
            Zs = ((Z - self.mu) / self.sd).clip(-CLIP, CLIP)
            self.m = LogisticRegression(C=1.0, max_iter=5000).fit(Zs.to_numpy(), y)
        else:
            import lightgbm as lgb
            self.m = lgb.LGBMClassifier(**LGB_PARAMS).fit(Z.to_numpy(), y)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        Z = X.fillna(self.med)
        if self.kind == "LR":
            Z = ((Z - self.mu) / self.sd).clip(-CLIP, CLIP)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return self.m.predict_proba(Z.to_numpy())[:, 1]


def auc(y: np.ndarray, p: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, p)) if len(set(y)) == 2 else float("nan")


def boot_point(per_day: pd.DataFrame, q: float, n_boot: int = N_BOOT, seed: int = SEED) -> float:
    S, n = per_day["s"].to_numpy(float), per_day["n"].to_numpy(float)
    if len(S) < 2 or n.sum() == 0:
        return float("nan")
    rng = np.random.default_rng(seed)
    W = rng.multinomial(len(S), np.full(len(S), 1.0 / len(S)), size=n_boot).astype(float)
    den = W @ n
    with np.errstate(invalid="ignore", divide="ignore"):
        means = np.where(den > 0, (W @ S) / den, np.nan)
    return float(np.nanquantile(means, q))


def summary(T: pd.DataFrame) -> Dict:
    x = T[T["status"] == "ok"]
    if not len(x):
        return {"trades": 0}
    return {"trades": int(len(x)), "mean": round(float(x["net"].mean()), 3), "median": round(float(x["net"].median()), 3),
            "real_start_share": round(float(x["y"].mean()), 3), "win": round(float((x["net"] > 0).mean()), 3),
            "days_pos": f"{int((x.groupby('day')['net'].sum() > 0).sum())}/{x['day'].nunique()}"}


# ─── stages ─────────────────────────────────────────────────────────────────────────────────────────────────────
def guard() -> None:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        sys.exit("refused: weekday 09:00-15:45")


def dev_days() -> List[str]:
    idx = {str(d) for d in sr.load_index()}
    days = [d for d in hb.breeze_days(last_day=DEV_LAST) if DEV_FIRST <= d <= DEV_LAST and d in idx
            and (hb.OUT_DIR / f"{d}.pkl").exists()]
    assert all(d <= DEV_LAST for d in days)
    return days


def run_dev() -> int:
    days = dev_days()
    print(f"development days {len(days)} ({days[0]}..{days[-1]})", flush=True)
    E = build(days)
    E.to_pickle(EVENTS_DEV)
    E["month"] = E["day"].str[:7]
    res = {"protocol": PROTOCOL, "run_at": datetime.now().isoformat(timespec="seconds"), "days": len(days),
           "starts": int(len(E)), "starts_per_day": round(len(E) / len(days), 2),
           "status": E["status"].value_counts().to_dict(), "label_how": E["how"].value_counts().to_dict(),
           "real_start_share_all": round(float(E["y"].mean()), 3)}
    res["baseline"] = {"all": summary(E[E["month"].isin(DEV_MONTHS)]),
                       **{m: summary(E[E["month"] == m]) for m in DEV_MONTHS}}
    res["input_auc_dev_all"] = {c: round(auc(E["y"].to_numpy(), E[c].fillna(E[c].median()).to_numpy()), 3)
                                for c in INPUTS}
    variants = {}
    oos = {k: [] for k in MODELS}
    for m in DEV_MONTHS:
        tr, te = E[E["month"] < m], E[E["month"] == m]
        for kind in MODELS:
            mod = Model(kind).fit(tr[INPUTS], tr["y"].to_numpy())
            p_tr, p_te = mod.predict(tr[INPUTS]), mod.predict(te[INPUTS])
            te = te.copy()
            te["p"] = p_te
            for q in QS:
                te[f"thr{q}"] = float(np.quantile(p_tr, q))
            oos[kind].append(te)
    for kind in MODELS:
        O = pd.concat(oos[kind])
        res.setdefault("oos_auc", {})[kind] = {"all": round(auc(O["y"].to_numpy(), O["p"].to_numpy()), 3),
                                               **{m: round(auc(O[O.month == m]["y"].to_numpy(), O[O.month == m]["p"].to_numpy()), 3)
                                                  for m in DEV_MONTHS}}
        for q in QS:
            sel = O[O["p"] >= O[f"thr{q}"]]
            v = {"all": summary(sel), **{m: summary(sel[sel["month"] == m]) for m in DEV_MONTHS}}
            base = res["baseline"]["all"].get("mean", float("nan"))
            v["go"] = bool(v["all"].get("trades", 0) >= MIN_DEV_TRADES and v["all"].get("mean", -1) > 0
                           and all(v[m].get("mean", -1) > 0 for m in DEV_MONTHS) and v["all"].get("mean", -1) > base)
            variants[f"{kind}_q{q}"] = v
    res["variants"] = variants
    go = [k for k, v in variants.items() if v["go"]]
    res["go_variants"] = go
    res["chosen"] = max(go, key=lambda k: variants[k]["all"]["mean"]) if go else None
    res["verdict"] = "GO" if go else "NO_GO"
    DEV_RESULT.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: res[k] for k in ("days", "starts", "starts_per_day", "real_start_share_all", "baseline",
                                          "oos_auc", "go_variants", "chosen", "verdict")}, indent=1, default=str))
    for k, v in variants.items():
        print(k, v["all"], {m: v[m].get("mean") for m in DEV_MONTHS})
    return 0


def run_freeze() -> int:
    dev = json.loads(DEV_RESULT.read_text())
    if dev.get("verdict") != "GO":
        sys.exit("refused: development verdict is not GO")
    kind, q = dev["chosen"].split("_q")
    E = pd.read_pickle(EVENTS_DEV)
    mod = Model(kind).fit(E[INPUTS], E["y"].to_numpy())
    thr = float(np.quantile(mod.predict(E[INPUTS]), float(q)))
    FROZEN.mkdir(exist_ok=True)
    blob = pickle.dumps({"model": mod, "kind": kind, "q": float(q), "thr": thr, "inputs": INPUTS})
    (FROZEN / "model.pkl").write_bytes(blob)
    meta = {"chosen": dev["chosen"], "thr": thr, "sha256": hashlib.sha256(blob).hexdigest(),
            "trained_on": f"{len(E)} starts, {E['day'].nunique()} development days"}
    (FROZEN / "frozen.json").write_text(json.dumps(meta, indent=1))
    print(meta)
    return 0


def run_validate() -> int:
    if VAL_RESULT.exists():
        sys.exit("refused: validation_result.json exists (one run)")
    meta = json.loads((FROZEN / "frozen.json").read_text())
    blob = (FROZEN / "model.pkl").read_bytes()
    assert hashlib.sha256(blob).hexdigest() == meta["sha256"], "frozen model changed"
    fz = pickle.loads(blob)
    idx = {str(d) for d in sr.load_index()}
    days = [d for d in hb.breeze_days(last_day=VAL_LAST) if VAL_FIRST <= d <= VAL_LAST and d in idx
            and (hb.OUT_DIR / f"{d}.pkl").exists()]
    print(f"validation days {len(days)} ({days[0]}..{days[-1]})", flush=True)
    E = build(days)
    E["p"] = fz["model"].predict(E[fz["inputs"]])
    sel = E[E["p"] >= fz["thr"]]
    x = sel[sel["status"] == "ok"]
    half = sorted(days)[:(len(days) + 1) // 2]
    base = summary(E)
    res = {"protocol": PROTOCOL, "run_at": datetime.now().isoformat(timespec="seconds"), "frozen": meta,
           "days": len(days), "starts": int(len(E)), "auc": round(auc(E["y"].to_numpy(), E["p"].to_numpy()), 3),
           "baseline_all_starts": base, "model": summary(sel)}
    if len(x):
        pdays = x.groupby("day")["net"].agg(s="sum", n="size").reindex(sorted(days)).fillna(0.0)
        res["boot_2.5pct"] = round(boot_point(pdays, 0.025), 3)
        res["half1"] = round(float(x[x["day"].isin(half)]["net"].mean()), 3) if x["day"].isin(half).any() else None
        res["half2"] = round(float(x[~x["day"].isin(half)]["net"].mean()), 3) if (~x["day"].isin(half)).any() else None
        m = res["model"]
        res["verdict"] = "PASS" if (m["trades"] >= MIN_VAL_TRADES and m["mean"] > 0 and res["boot_2.5pct"] > 0
                                    and (res["half1"] or -1) > 0 and (res["half2"] or -1) > 0
                                    and m["mean"] > base.get("mean", float("inf"))) else "FAIL"
    else:
        res["verdict"] = "FAIL"
    VAL_RESULT.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    return 0


def main(argv: List[str]) -> int:
    guard()
    stage = argv[0] if argv else ""
    return {"dev": run_dev, "freeze": run_freeze, "validate": run_validate}.get(stage, lambda: sys.exit(
        "usage: dev | freeze | validate"))()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
