"""Part AW: Model v2 - predict the net of buying the ATM CE and the ATM PE directly (pre-registered in
docs/SCALP_RESEARCH.md Part AW). Stages:
  dev       walk-forward on Breeze dev days (<= 31 Aug); GO / NO-GO by the fixed rule
  freeze    train on all dev days, save model + hash (only after GO)
  validate  one run on the reserved days 1 Sep - 24 Nov (only after freeze)
Run: python -m ml_pipeline.research.model_v2.model_v2 <stage>
"""
from __future__ import annotations

import hashlib
import json
import pickle
import sys
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ml_pipeline.research.part_as_analysis.candle_size import BENCH_DIR

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODEL_DIR = ROOT / "ml_pipeline" / "models" / "model_v2"
DEV_LAST = "2026-08-31"
RES_FIRST, RES_LAST = "2026-09-01", "2026-11-24"
N = 22501
BIG = 40.0
SEED, N_BOOT = 7, 2000
LGB = dict(n_estimators=200, learning_rate=0.03, num_leaves=31, min_child_samples=100, colsample_bytree=0.8,
           subsample=0.8, subsample_freq=1, random_state=SEED, verbose=-1)
TEST_MONTHS = ["2026-06", "2026-07", "2026-08"]
PRIMARY = ["2026-07", "2026-08"]


def all_days() -> List[str]:
    return sorted(p.stem for p in BENCH_DIR.glob("2026-*.pkl"))


def load(day: str):
    b = pd.read_pickle(BENCH_DIR / f"{day}.pkl")
    x = pd.Series(np.asarray(b["F"], float)).ffill(limit=10).to_numpy()
    return x, b["table"], b["meta"]


# ─── features (pure, causal: only x[0..s]) ──────────────────────────────────────────────────────────────────────
def _chg(x, s, w):
    return x[s] - x[s - w] if s - w >= 0 and np.isfinite(x[s - w]) else np.nan


def _path(x, s, w):
    if s - w < 0:
        return np.nan
    g = x[s - w:s + 1]
    g = g[np.isfinite(g)]
    return float(np.abs(np.diff(g)).sum()) if len(g) > 2 else np.nan


def _er(x, s, w):
    if s - w < 0:
        return np.nan
    g = x[s - w:s + 1:60]
    g = g[np.isfinite(g)]
    p = np.abs(np.diff(g)).sum() if len(g) > 3 else 0
    return float(abs(g[-1] - g[0]) / p) if p > 0 else np.nan


def _rng(x, s, w):
    g = x[max(0, s - w):s + 1]
    return float(np.nanmax(g) - np.nanmin(g)) if np.isfinite(g).any() else np.nan


def candle_inputs(x, s, size=180):
    k = s // size
    rs = []
    for j in range(k):
        g = x[j * size:(j + 1) * size]
        if np.isfinite(g).mean() >= 0.8:
            rs.append(max(float(np.nanmax(g) - np.nanmin(g)), 0.5))
    if len(rs) < 3:
        return np.nan, np.nan
    return float(np.log(np.mean(rs[-3:]))), float(np.log(np.mean(rs)))


def fade_memory(x, s):
    """Big moves (|15-min change| >= 40, minute starts) that ended by s: count and share that went back toward the open."""
    at = x[0:s + 1:60]
    if len(at) < 17 or not np.isfinite(at[0]):
        return 0, np.nan
    op = at[0]
    n = f = 0
    last = -99
    for t in range(1, len(at) - 15):
        a, b = at[t], at[t + 15]
        if not (np.isfinite(a) and np.isfinite(b)) or abs(b - a) < BIG or t - last < 15:
            continue
        last = t
        n += 1
        f += int(np.sign(b - a) == -np.sign(a - op)) if a != op else 0
    return n, (f / n if n >= 3 else np.nan)


def day_features(day: str, prev: Optional[np.ndarray]) -> pd.DataFrame:
    x, T, meta = load(day)
    T = T[(T["decision"] == True) & (T["i"] % 60 == 0)].dropna(subset=["ce_net", "pe_net"])
    dte = (pd.Timestamp(meta["expiry"]) - pd.Timestamp(day)).days
    op = x[np.isfinite(x)][0] if np.isfinite(x).any() else np.nan
    o15 = x[:901]
    pv = prev[np.isfinite(prev)] if prev is not None else None
    ctx = {"gap": (op - pv[-1]) if pv is not None and len(pv) else np.nan,
           "prev_move": (pv[-1] - pv[0]) if pv is not None and len(pv) else np.nan,
           "prev_range": (pv.max() - pv.min()) if pv is not None and len(pv) else np.nan}
    s930 = None
    rows = []
    for r in T.itertuples(index=False):
        s = int(r.i)
        if not np.isfinite(x[s]):
            continue
        past = x[:s + 1]
        hi, lo = np.nanmax(past), np.nanmin(past)
        strad = float(r.ce_entry + r.pe_entry)
        ivp = strad / x[s] / np.sqrt(max(dte, 0) + 0.3) * 1e4
        if s >= 900 and s930 is None:
            s930 = ivp
        cl, cd = candle_inputs(x, s)
        nb, fs = fade_memory(x, s)
        f = {"day": day, "month": day[:7], "i": s, "ce_net": float(r.ce_net), "pe_net": float(r.pe_net),
             "rv300": float(r.rv300) if np.isfinite(r.rv300) else np.nan,
             "tod": s, "dte": dte, "expiry_day": int(bool(meta.get("expiry_day"))),
             "c30s": _chg(x, s, 30), "c1": _chg(x, s, 60), "c3": _chg(x, s, 180), "c5": _chg(x, s, 300),
             "c15": _chg(x, s, 900), "c30": _chg(x, s, 1800),
             "p1": _path(x, s, 60), "p5": _path(x, s, 300), "p15": _path(x, s, 900),
             "r5": _rng(x, s, 300), "r15": _rng(x, s, 900), "er10": _er(x, s, 600), "er30": _er(x, s, 1800),
             "from_open": x[s] - op, "from_high": x[s] - hi, "from_low": x[s] - lo,
             "pos": (x[s] - lo) / (hi - lo) if hi > lo else np.nan,
             "min_since_high": (s - int(np.nanargmax(past))) / 60, "min_since_low": (s - int(np.nanargmin(past))) / 60,
             "cand_last": cl, "cand_day": cd, "n_big": nb, "fade_share": fs,
             "o15_move": (o15[np.isfinite(o15)][-1] - op) if s >= 900 and np.isfinite(o15).any() else np.nan,
             "o15_range": (np.nanmax(o15) - np.nanmin(o15)) if s >= 900 else np.nan,
             "ivp": ivp, "ivp_chg": (ivp - s930) if s930 is not None else np.nan,
             "fut15": (x[s + 900] - x[s]) if s + 900 < len(x) and np.isfinite(x[s + 900]) else np.nan}
        f.update(ctx)
        rows.append(f)
    return pd.DataFrame(rows), x


FEATS = ["tod", "dte", "expiry_day", "rv300", "c30s", "c1", "c3", "c5", "c15", "c30", "p1", "p5", "p15", "r5", "r15",
         "er10", "er30", "from_open", "from_high", "from_low", "pos", "min_since_high", "min_since_low", "cand_last",
         "cand_day", "n_big", "fade_share", "o15_move", "o15_range", "ivp", "ivp_chg", "gap", "prev_move", "prev_range"]


def build(days: List[str]) -> pd.DataFrame:
    out, prev, prev_day = [], None, None
    for d in days:
        D, x = day_features(d, prev if prev_day and (pd.Timestamp(d) - pd.Timestamp(prev_day)).days <= 4 else None)
        out.append(D)
        prev, prev_day = x, d
    return pd.concat(out, ignore_index=True)


# ─── evaluation ─────────────────────────────────────────────────────────────────────────────────────────────────
def boot5(days: np.ndarray, v: np.ndarray) -> Optional[float]:
    if len(v) < 5:
        return None
    rng = np.random.default_rng(SEED)
    ud = np.unique(days)
    by = {d: v[days == d] for d in ud}
    ms = []
    for _ in range(N_BOOT):
        pick = rng.choice(ud, len(ud))
        a = np.concatenate([by[d] for d in pick])
        ms.append(a.mean() if len(a) else 0.0)
    return float(np.quantile(ms, 0.05))


def summ(S: pd.DataFrame, side: np.ndarray) -> Dict:
    m = side != 0
    if m.sum() == 0:
        return {"trades": 0}
    net = np.where(side[m] > 0, S.ce_net.to_numpy()[m], S.pe_net.to_numpy()[m])
    rnd = ((S.ce_net + S.pe_net) / 2).to_numpy()[m]
    days = S.day.to_numpy()[m]
    return {"trades": int(m.sum()), "days": int(len(np.unique(days))), "mean_net": round(float(net.mean()), 3),
            "win": round(float((net > 0).mean()), 3), "boot5": None if boot5(days, net) is None else round(boot5(days, net), 3),
            "random_same_rows": round(float(rnd.mean()), 3), "edge_vs_random": round(float((net - rnd).mean()), 3),
            "ce_share": round(float((side[m] > 0).mean()), 3),
            "by_month": {mo: round(float(net[S.month.to_numpy()[m] == mo].mean()), 3)
                         for mo in sorted(set(S.month.to_numpy()[m]))}}


def baselines(S: pd.DataFrame, train: pd.DataFrame) -> Dict[str, np.ndarray]:
    n = len(S)
    rng = np.random.default_rng(SEED)
    c5 = S.c5.fillna(0).to_numpy()
    fo = S.from_open.fillna(0).to_numpy()
    q90 = np.nanquantile(train.rv300, 0.9)
    return {"RANDOM": rng.choice([-1, 1], n), "CE": np.ones(n, int), "PE": -np.ones(n, int),
            "MOM5": np.sign(c5).astype(int), "REV5": -np.sign(c5).astype(int),
            "FADE_STRETCH": np.where(np.abs(fo) >= 40, -np.sign(fo), 0).astype(int),
            "RV_HIGH_RANDOM": np.where(S.rv300.to_numpy() >= q90, rng.choice([-1, 1], n), 0)}


def fit(train: pd.DataFrame):
    import lightgbm as lgb
    X = train[FEATS]
    mc = lgb.LGBMRegressor(**LGB).fit(X, train.ce_net)
    mp = lgb.LGBMRegressor(**LGB).fit(X, train.pe_net)
    return mc, mp


def decide(mc, mp, S: pd.DataFrame, thr: float = 0.0):
    pc, pp = mc.predict(S[FEATS]), mp.predict(S[FEATS])
    best = np.maximum(pc, pp)
    side = np.where(best > thr, np.where(pc >= pp, 1, -1), 0)
    return side, best


def inner_thr(train: pd.DataFrame) -> float:
    """90th percentile of out-of-fold best predictions (walk-forward by month inside the training data)."""
    months = sorted(train.month.unique())
    oof = []
    for k in range(1, len(months)):
        tr, te = train[train.month.isin(months[:k])], train[train.month == months[k]]
        if len(tr) < 500 or not len(te):
            continue
        mc, mp = fit(tr)
        oof.append(decide(mc, mp, te)[1])
    return float(np.quantile(np.concatenate(oof), 0.9)) if oof else np.inf


def diag(train: pd.DataFrame, S: pd.DataFrame) -> Dict:
    import lightgbm as lgb
    from sklearn.metrics import roc_auc_score
    out = {}
    tr, te = train.dropna(subset=["fut15"]), S.dropna(subset=["fut15"])
    yb, yt = (tr.fut15.abs() >= BIG).astype(int), (te.fut15.abs() >= BIG).astype(int)
    if yt.nunique() == 2:
        m = lgb.LGBMClassifier(**LGB).fit(tr[FEATS], yb)
        out["move_auc"] = round(float(roc_auc_score(yt, m.predict_proba(te[FEATS])[:, 1])), 3)
    trb, teb = tr[tr.fut15.abs() >= BIG], te[te.fut15.abs() >= BIG]
    if len(trb) > 200 and (teb.fut15 > 0).nunique() == 2:
        m = lgb.LGBMClassifier(**LGB).fit(trb[FEATS], (trb.fut15 > 0).astype(int))
        out["direction_auc_given_move"] = round(float(roc_auc_score((teb.fut15 > 0).astype(int), m.predict_proba(teb[FEATS])[:, 1])), 3)
        out["big_move_rows_test"] = int(len(teb))
    return out


def stage_dev() -> Dict:
    days = [d for d in all_days() if d <= DEV_LAST]
    D = build(days)
    rep = {"part": "AW", "stage": "dev", "days": len(days), "rows": int(len(D)), "folds": {}}
    sides_all = {}
    for mo in TEST_MONTHS:
        train, S = D[D.month < mo], D[D.month == mo]
        mc, mp = fit(train)
        side, best = decide(mc, mp, S)
        thr = inner_thr(train)
        side_top, _ = decide(mc, mp, S, thr)
        res = {"train_days": int(train.day.nunique()), "test_days": int(S.day.nunique()),
               "M1": summ(S, side), "M1_top": summ(S, side_top), "top_threshold": round(thr, 3),
               "diag": diag(train, S)}
        for k, v in baselines(S, train).items():
            res[k] = summ(S, v)
        rep["folds"][mo] = res
        sides_all[mo] = (S, side, side_top, baselines(S, train))
    P = pd.concat([sides_all[m][0] for m in PRIMARY])
    rep["primary_jul_aug"] = {"M1": summ(P, np.concatenate([sides_all[m][1] for m in PRIMARY])),
                              "M1_top": summ(P, np.concatenate([sides_all[m][2] for m in PRIMARY]))}
    for k in sides_all[PRIMARY[0]][3]:
        rep["primary_jul_aug"][k] = summ(P, np.concatenate([sides_all[m][3][k] for m in PRIMARY]))
    g = rep["primary_jul_aug"]["M1"]
    rnd = rep["primary_jul_aug"]["RANDOM"]
    checks = {"trades>=100": g.get("trades", 0) >= 100, "mean>0": g.get("mean_net", -1) > 0,
              "boot5>0": (g.get("boot5") or -1) > 0,
              "jul>0": rep["folds"]["2026-07"]["M1"].get("mean_net", -1) > 0,
              "aug>0": rep["folds"]["2026-08"]["M1"].get("mean_net", -1) > 0,
              "beats_random_same_rows": g.get("edge_vs_random", -1) > 0}
    rep["go_checks"], rep["verdict"] = checks, ("GO" if all(checks.values()) else "NO_GO")
    (HERE / "dev_result.json").write_text(json.dumps(rep, indent=1))
    return rep


def stage_freeze() -> Dict:
    dev = json.loads((HERE / "dev_result.json").read_text())
    if dev.get("verdict") != "GO":
        raise SystemExit("Refused: development verdict is not GO.")
    D = build([d for d in all_days() if d <= DEV_LAST])
    mc, mp = fit(D)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    blob = pickle.dumps({"ce": mc, "pe": mp, "feats": FEATS})
    (MODEL_DIR / "model_v2.pkl").write_bytes(blob)
    h = hashlib.sha256(blob).hexdigest()
    (MODEL_DIR / "freeze.json").write_text(json.dumps({"sha256": h, "days": int(D.day.nunique())}, indent=1))
    return {"sha256": h}


def stage_validate() -> Dict:
    out = HERE / "validate_result.json"
    if out.exists():
        raise SystemExit("Refused: the reserved days were already used once.")
    fz = json.loads((MODEL_DIR / "freeze.json").read_text())
    blob = (MODEL_DIR / "model_v2.pkl").read_bytes()
    assert hashlib.sha256(blob).hexdigest() == fz["sha256"]
    m = pickle.loads(blob)
    days = [d for d in all_days() if d <= RES_LAST]
    D = build(days)
    D = D[(D.day >= RES_FIRST) & (D.day <= RES_LAST)]
    side, _ = decide(m["ce"], m["pe"], D)
    rep = {"part": "AW", "stage": "validate", "M1": summ(D, side)}
    for k, v in baselines(D, D).items():
        if k in ("RANDOM", "CE", "PE"):
            rep[k] = summ(D, v)
    g = rep["M1"]
    rep["pass"] = bool(g.get("trades", 0) >= 100 and g.get("mean_net", -1) > 0 and (g.get("boot5") or -1) > 0)
    out.write_text(json.dumps(rep, indent=1))
    return rep


if __name__ == "__main__":
    st = sys.argv[1] if len(sys.argv) > 1 else "dev"
    r = {"dev": stage_dev, "freeze": stage_freeze, "validate": stage_validate}[st]()
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(r, indent=1)[:12000])
