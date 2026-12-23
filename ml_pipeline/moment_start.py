"""
Part X — "moment-start" model: does the recorded order book show a NIFTY 40-point move (within 5 min, without first
going 15 points against) before it happens?  Protocol pre-registered in docs/SCALP_RESEARCH.md Part X (6b76400) —
do not change labels, features, model settings, signal rules or pass rules after seeing results.
====================================================================================================================
Reads (never writes): data/flow_1s/<day>.csv.gz, data/flow_features/<day>.pkl  (the order-flow test's files)
Writes only:          data/moment_start/<day>.pkl, data/moment_start/wf_cache.pkl,
                      ml_pipeline/models/moment_start/moment_start_report.json
It is a separate program. It does not touch the ML server, the recorder, the 15:35 EOD job or any orderflow_* file.
Nothing here produces live signals or orders.

CLI: python -m ml_pipeline.moment_start run [--force] | status
"""
import json
import logging
import sys
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from . import orderflow_features as of

logger = logging.getLogger("MomentStart")

DATA_DIR = of.PROJECT_ROOT / "data" / "moment_start"
OUT_DIR = of.MODELS_DIR / "moment_start"
REPORT = OUT_DIR / "moment_start_report.json"
CACHE = DATA_DIR / "wf_cache.pkl"
VERSION = 1                                  # Part X as committed in 6b76400

UP_PTS, STOP_PTS, HORIZON_S = 40.0, 15.0, 300
SPACING_S, MAX_SIGNALS, TARGET_PER_DAY = 300, 5, 4.0
LOOKS = (10, 20, 30)
MIN_SIGNALS, PASS_RATE = 30, 0.45
SEED = 7
NEW_FEATURES = ["i_r120", "i_r300", "i_r900", "rv60", "rv300", "sq_ratio", "d_hi", "d_lo", "f_vol60_rel"]
FEATURES = list(of.FEATURES) + NEW_FEATURES

for _p in (DATA_DIR, OUT_DIR):               # isolation: never write into the order-flow test's folders
    assert _p.resolve() != of.FEAT_DIR.resolve() and _p.resolve() != of.FLOW_DIR.resolve()


# ─── labels and new features (pure functions; arrays on the 1-s grid that starts 09:15:00) ─────────────────────
def _first(mask: np.ndarray) -> int:
    k = np.flatnonzero(mask)
    return int(k[0]) if len(k) else 10 ** 9


def move_labels(ix: np.ndarray, decisions: np.ndarray) -> pd.DataFrame:
    """UP / DOWN labels, the points result of each side and the earliness of each side, per decision second."""
    n = len(ix)
    cols = {k: np.full(len(decisions), np.nan) for k in ("up", "dn", "pts_up", "pts_dn", "early_up", "early_dn")}
    for k, i in enumerate(decisions):
        r = i + of.FILL_DELAY_S
        if r + HORIZON_S >= n or not np.isfinite(ix[r]):
            continue
        R = ix[r]
        path = ix[r + 1:r + 1 + HORIZON_S]
        if len(path) < HORIZON_S or np.isnan(path).any():
            continue
        tu, su = _first(path >= R + UP_PTS), _first(path <= R - STOP_PTS)
        td, sd = _first(path <= R - UP_PTS), _first(path >= R + STOP_PTS)
        up, dn = int(tu < su), int(td < sd)
        cols["up"][k], cols["dn"][k] = up, dn
        cols["pts_up"][k] = UP_PTS if up else (-STOP_PTS if su < 10 ** 9 else path[-1] - R)
        cols["pts_dn"][k] = UP_PTS if dn else (-STOP_PTS if sd < 10 ** 9 else R - path[-1])
        prev = ix[max(0, i - HORIZON_S):i + 1]
        prev = prev[np.isfinite(prev)]
        if len(prev):
            lo, hi, mx, mn = prev.min(), prev.max(), path.max(), path.min()
            if up and mx > lo:
                cols["early_up"][k] = (ix[i] - lo) / (mx - lo)
            if dn and hi > mn:
                cols["early_dn"][k] = (hi - ix[i]) / (hi - mn)
    out = pd.DataFrame(cols)
    out["move"] = np.where(out["up"].isna(), np.nan, np.maximum(out["up"], out["dn"]))
    return out


def new_features(ix: np.ndarray, fut_volume: np.ndarray) -> Dict[str, np.ndarray]:
    s = pd.Series(ix, dtype=float)
    d1 = s.diff()
    rv60 = d1.rolling(60, min_periods=30).std().to_numpy()
    rv300 = d1.rolling(300, min_periods=150).std().to_numpy()
    rv900 = d1.rolling(900, min_periods=450).std().to_numpy()
    fv60 = of._diff(np.asarray(fut_volume, float), 60)
    fv_avg = pd.Series(fv60).rolling(900, min_periods=120).mean().to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        sq = rv60 / np.where(rv900 > 0, rv900, np.nan)
        rel = fv60 / np.where(fv_avg > 0, fv_avg, np.nan)
    return {"i_r120": of._diff(ix, 120), "i_r300": of._diff(ix, 300), "i_r900": of._diff(ix, 900),
            "rv60": rv60, "rv300": rv300, "sq_ratio": sq,
            "d_hi": s.cummax().to_numpy() - ix, "d_lo": ix - s.cummin().to_numpy(), "f_vol60_rel": rel}


# ─── per-day table ──────────────────────────────────────────────────────────────────────────────────────────────
def build_day(day: str) -> pd.DataFrame:
    src_feat, src_flow = of.FEAT_DIR / f"{day}.pkl", of.FLOW_DIR / f"{day}.csv.gz"
    out = DATA_DIR / f"{day}.pkl"
    if out.exists() and out.stat().st_mtime >= max(src_feat.stat().st_mtime, src_flow.stat().st_mtime):
        D = pd.read_pickle(out)
        if "msv" in D.columns and (len(D) == 0 or int(D["msv"].iloc[0]) == VERSION):
            return D
    F = pd.read_pickle(src_feat)
    F = F[(F["atm_off"] == 0) & (F["side_name"] == "CE")][["day", "t", "i"] + list(of.FEATURES)]
    F = F.sort_values("i").drop_duplicates("i").reset_index(drop=True)
    grid, inst = of.load_day(day)
    idx = next((v for v in inst.values() if v["kind"] == "IDX"), None)
    fut = next((v for v in inst.values() if v["kind"] == "FUT"), None)
    if idx is None or fut is None or F.empty:
        D = pd.DataFrame(columns=["day", "t", "i"] + FEATURES)
    else:
        ix = idx["f"]["ltp"].to_numpy(float)
        nf = new_features(ix, fut["f"]["volume"].to_numpy(float))
        pos = F["i"].astype(int).to_numpy()
        for k, a in nf.items():
            F[k] = a[pos]
        D = pd.concat([F, move_labels(ix, pos)], axis=1)
    D["msv"] = VERSION
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    D.to_pickle(out)
    return D


# ─── model, threshold, signals ──────────────────────────────────────────────────────────────────────────────────
def _fit(X: pd.DataFrame, y: pd.Series):
    import lightgbm as lgb
    if y.nunique() < 2:
        return None
    return lgb.LGBMClassifier(**{**of.LGB_PARAMS, "random_state": SEED}).fit(X[FEATURES], y.astype(int))


def fit_models(train: pd.DataFrame):
    lab = train[train["move"].notna()]
    a = _fit(lab, lab["move"])
    mv = lab[lab["move"] == 1]
    b = _fit(mv, mv["up"])
    return a, b


def predict(models, rows: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
    a, b = models
    if a is None or b is None or rows.empty:
        z = np.zeros(len(rows))
        return z, z
    pa = a.predict_proba(rows[FEATURES])[:, 1]
    pb = b.predict_proba(rows[FEATURES])[:, 1]
    return pa * pb, pa * (1 - pb)


def _pick(i_arr: np.ndarray, m_arr: np.ndarray, t: float) -> List[int]:
    """Positions (in time order) chosen by the signal rule: m >= t, 300 s spacing, at most 5."""
    out, last = [], -10 ** 9
    for k in np.flatnonzero(m_arr >= t):
        if i_arr[k] >= last + SPACING_S:
            out.append(int(k))
            last = i_arr[k]
            if len(out) >= MAX_SIGNALS:
                break
    return out


def signals(rows: pd.DataFrame, p_up, p_dn, t: float) -> pd.DataFrame:
    """Signal rule (Part X): max(P_up, P_down) >= t; 300 s spacing; at most 5 a session. rows = one session."""
    cols = ["day", "t", "i", "side", "p", "y", "pts", "early"]
    if rows.empty:
        return pd.DataFrame(columns=cols)
    R = rows.assign(p_up=np.asarray(p_up, float), p_dn=np.asarray(p_dn, float)).sort_values("i").reset_index(drop=True)
    m = np.maximum(R["p_up"].to_numpy(), R["p_dn"].to_numpy())
    out = []
    for k in _pick(R["i"].to_numpy(), m, t):
        r = R.iloc[k]
        up = r["p_up"] >= r["p_dn"]
        lab, early = (r["up"], r["early_up"]) if up else (r["dn"], r["early_dn"])
        out.append({"day": r["day"], "t": r["t"], "i": int(r["i"]), "side": "CE" if up else "PE", "p": float(m[k]),
                    "y": None if pd.isna(lab) else int(lab),
                    "pts": None if pd.isna(lab) else float(r["pts_up"] if up else r["pts_dn"]),
                    "early": None if pd.isna(early) else float(early)})
    return pd.DataFrame(out, columns=cols)


def choose_threshold(oof: Dict[str, Tuple[pd.DataFrame, np.ndarray, np.ndarray]]) -> Optional[float]:
    """t giving on average TARGET_PER_DAY signals a training day (out-of-fold P), ties -> the higher t."""
    if not oof:
        return None
    allm = np.concatenate([np.maximum(pu, pd_) for _, pu, pd_ in oof.values()])
    allm = allm[np.isfinite(allm)]
    if not len(allm):
        return None
    cands = np.unique(np.quantile(allm, np.linspace(0.90, 0.9999, 400)))
    days = []
    for rows, pu, pd_ in oof.values():
        o = np.argsort(rows["i"].to_numpy(), kind="stable")
        days.append((rows["i"].to_numpy()[o], np.maximum(np.asarray(pu, float), np.asarray(pd_, float))[o]))
    best, best_err = None, None
    for t in cands:
        n = np.mean([len(_pick(i_arr, m_arr, t)) for i_arr, m_arr in days])
        err = abs(n - TARGET_PER_DAY)
        if best_err is None or err < best_err - 1e-12 or (abs(err - best_err) <= 1e-12 and t > best):
            best, best_err = float(t), err
    return best


def _fold(test_day: str, train_days: List[str], tables: Dict[str, pd.DataFrame]) -> Dict:
    oof = {}
    for d in train_days:
        others = [x for x in train_days if x != d]
        m = fit_models(pd.concat([tables[x] for x in others], ignore_index=True))
        pu, pd_ = predict(m, tables[d])
        oof[d] = (tables[d], pu, pd_)
    t = choose_threshold(oof)
    m = fit_models(pd.concat([tables[x] for x in train_days], ignore_index=True))
    test = tables[test_day]
    pu, pd_ = predict(m, test)
    S = signals(test, pu, pd_, t) if t is not None else signals(test.iloc[:0], [], [], np.inf)
    moves = _move_episodes(test)
    hit = 0
    for side, a, b in moves:
        if len(S) and ((S["side"] == side) & (S["y"] == 1) & (S["i"] >= a) & (S["i"] <= b)).any():
            hit += 1
    return {"train_days": tuple(train_days), "t": t, "signals": S, "moves": len(moves), "moves_signalled": hit,
            "rows": int(len(test)), "rows_nan_label": int(test["move"].isna().sum()),
            "auc_move": _auc(test["move"], np.asarray(pu) + np.asarray(pd_))}


def _move_episodes(D: pd.DataFrame) -> List[Tuple[str, int, int]]:
    """Runs of consecutive decisions (5 s apart) with UP = 1 (or DOWN = 1) — one 'good move' each (information only)."""
    out = []
    for side, col in (("CE", "up"), ("PE", "dn")):
        ii = D.loc[D[col] == 1, "i"].astype(int).sort_values().to_numpy()
        if not len(ii):
            continue
        start = prev = ii[0]
        for x in ii[1:]:
            if x - prev > of.DECISION_EVERY_S:
                out.append((side, start, prev))
                start = x
            prev = x
        out.append((side, start, prev))
    return out


def _auc(y, p) -> Optional[float]:
    from sklearn.metrics import roc_auc_score
    y = pd.Series(y)
    ok = y.notna().to_numpy()
    if ok.sum() < 2 or y[ok].nunique() < 2:
        return None
    return round(float(roc_auc_score(y[ok].astype(int), np.asarray(p)[ok])), 4)


# ─── evaluation (pass rules, Part X) ────────────────────────────────────────────────────────────────────────────
def halves(days: List[str]) -> Tuple[List[str], List[str]]:
    k = (len(days) + 1) // 2                 # middle session goes to the older half when the count is odd
    return days[:k], days[k:]


def evaluate(S: pd.DataFrame, days: List[str], is_look: bool) -> Dict:
    S = S[S["day"].isin(days)]
    ok = S[S["y"].notna()]
    rate = lambda x: round(float(x["y"].astype(int).mean()), 4) if len(x) else None
    old, new = halves(days)
    r = {"test_sessions": len(days), "first": days[0] if days else None, "last": days[-1] if days else None,
         "signals": int(len(S)), "dropped_nan_label": int(len(S) - len(ok)), "success_rate": rate(ok),
         "older_half_rate": rate(ok[ok["day"].isin(old)]), "newer_half_rate": rate(ok[ok["day"].isin(new)]),
         "signals_per_session": round(len(S) / len(days), 2) if days else None,
         "avg_points": round(float(ok["pts"].astype(float).mean()), 2) if len(ok) else None,
         "median_earliness_of_wins": (round(float(ok.loc[ok["y"] == 1, "early"].dropna().median()), 3)
                                      if (ok["y"] == 1).any() and ok.loc[ok["y"] == 1, "early"].notna().any() else None)}
    if is_look:
        c = {f">= {MIN_SIGNALS} signals": len(ok) >= MIN_SIGNALS,
             f"success >= {PASS_RATE:.0%}": (r["success_rate"] or 0) >= PASS_RATE,
             f"both halves >= {PASS_RATE:.0%}": (r["older_half_rate"] or 0) >= PASS_RATE and (r["newer_half_rate"] or 0) >= PASS_RATE}
        r["checks"], r["pass"] = c, all(c.values())
        r["verdict_possible"] = len(ok) >= MIN_SIGNALS
    return r


def _cache() -> Dict:
    try:
        c = pd.read_pickle(CACHE) if CACHE.exists() else {}
        return c if isinstance(c, dict) and c.get("msv") == VERSION else {"msv": VERSION}
    except Exception:
        return {"msv": VERSION}


def run() -> Dict:
    days = of.sessions()
    full = [d for d in days if not of._session_partial(d)]
    trainable = [d for d in days if of._session_trainable(d)]
    tests = [d for d in full if sum(1 for x in trainable if x < d) >= of.MIN_TRAIN_SESSIONS]
    rep = {"generated_at": datetime.now().isoformat(timespec="seconds"), "protocol": "docs/SCALP_RESEARCH.md Part X",
           "good_move": f"NIFTY +/-{UP_PTS:g} pts within {HORIZON_S} s before {STOP_PTS:g} pts against",
           "features": len(FEATURES), "sessions_recorded": len(days), "full_sessions": len(full),
           "trainable_sessions": len(trainable), "test_sessions": len(tests), "looks_at_test_sessions": list(LOOKS)}
    tables = {d: build_day(d) for d in sorted(set(full) | set(trainable))}
    cache = _cache()
    per_day, allS = [], []
    for test_day in tests:
        train_days = [d for d in trainable if d < test_day]
        hit = cache.get(test_day)
        if hit is None or hit["train_days"] != tuple(train_days):
            logger.info("fold %s (train %d sessions)", test_day, len(train_days))
            hit = _fold(test_day, train_days, tables)
            cache[test_day] = hit
        S = hit["signals"]
        allS.append(S)
        ok = S[S["y"].notna()]
        per_day.append({"day": test_day, "train_sessions": len(train_days),
                        "t": None if hit["t"] is None else round(hit["t"], 4), "signals": int(len(S)),
                        "wins": int((ok["y"] == 1).sum()), "points": round(float(ok["pts"].astype(float).sum()), 1) if len(ok) else 0.0,
                        "good_moves": hit["moves"], "good_moves_signalled": hit["moves_signalled"], "auc_move": hit["auc_move"],
                        "rows": hit["rows"], "rows_nan_label": hit["rows_nan_label"],
                        "list": S.drop(columns=["i"]).to_dict("records")})
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(cache, CACHE)
    S = pd.concat(allS, ignore_index=True) if allS else pd.DataFrame(columns=["day", "t", "i", "side", "p", "y", "pts", "early"])
    rep["per_session"] = per_day
    rep["all_test_sessions"] = evaluate(S, tests, is_look=False) if tests else None
    looks = {str(n): evaluate(S, tests[:n], is_look=True) for n in LOOKS if len(tests) >= n}
    rep["looks"] = looks
    passed = [n for n, v in looks.items() if v["pass"]]
    if passed:
        rep["status"], rep["message"] = "PASS", f"passed at the {passed[0]}-session look"
    elif str(LOOKS[-1]) in looks:
        rep["status"], rep["message"] = "FAIL", f"not passed by {LOOKS[-1]} test sessions"
    else:
        rep["status"] = "NOT_ENOUGH_TEST_SESSIONS"
        rep["message"] = f"{len(tests)} test sessions; first look after {LOOKS[0]}. Information only until then."
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rep, indent=1, default=str))
    return rep


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "run":
        if _market_hours(datetime.now()) and "--force" not in sys.argv:
            sys.exit("Part X runs only after the 15:35 EOD job (not 09:00-15:45 on weekdays).")
        r = run()
        print(json.dumps({k: v for k, v in r.items() if k != "per_session"}, indent=1, default=str))
    else:
        print(REPORT.read_text() if REPORT.exists() else "no report yet")
