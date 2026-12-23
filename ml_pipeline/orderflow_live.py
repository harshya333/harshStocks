"""
Part U — live order-flow engine (docs/SCALP_RESEARCH.md Part U).

Modes
  SHADOW  (default): every 5 s from 09:20 to 15:00 the ATM CE/PE features are computed with the SAME code as the
          end-of-day build (orderflow_features.rows_for on the last 1,200 s) and scored by the day's models. Saved to
          data/live_shadow/YYYY-MM-DD.pkl. Nothing is shown as a signal, nothing is traded.
  SIGNALS : only if BOTH the latest walk-forward report passes (pass = true, chosen candidate) AND the owner created
          the file ORDERFLOW_SIGNALS_ON in the project folder. Paper trades only (source ORDERFLOW).

After the close (EOD job): save the shadow rows, run the parity check against the end-of-day build, and train the
next session's models (= the walk-forward model for that session). Models are never trained during 09:15-15:30.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import pickle
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from . import orderflow_features as of
from .config import MODELS_DIR, PROJECT_ROOT

logger = logging.getLogger("OrderflowLive")

WINDOW_S = 1200                     # trailing window; longest look-back used by any feature is 960 s
SETTLE_S = 0.6                      # wait after the decision second so the recorder has stored it
SHADOW_DIR = PROJECT_ROOT / "data" / "live_shadow"
MODEL_DIR = MODELS_DIR / "orderflow_live"
PARITY = MODELS_DIR / "orderflow_live_parity.json"
SWITCH = PROJECT_ROOT / "ORDERFLOW_SIGNALS_ON"
SAVE_EVERY_S = 600

_lock = threading.Lock()
_thread: Optional[threading.Thread] = None
_S: Dict[str, Any] = {"day": None, "state": None, "models": {}, "model_note": None, "rows": [], "last": None,
                      "decisions": 0, "errors": 0, "last_error": None, "ms": [], "last_save": 0.0, "signals": [],
                      "last_signal_refusal": None, "running": False}


# ─── helpers ──────────────────────────────────────────────────────────────────
def _text(rows) -> io.StringIO:
    """Rows -> the same CSV text the recorder writes to the daily file (so the same parser reads both)."""
    from .flow_recorder import SEC_COLS
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(SEC_COLS)
    w.writerows(rows)
    buf.seek(0)
    return buf


def _today_raw(upto: pd.Timestamp) -> pd.DataFrame:
    """All of today's rows up to `upto`: the daily file plus rows still in memory (duplicates are dropped later)."""
    from .flow_recorder import recent_rows
    day = upto.strftime("%Y-%m-%d")
    parts = []
    path = of.FLOW_DIR / f"{day}.csv.gz"
    if path.exists():
        parts.append(of.read_raw(path))
    mem = recent_rows(f"{day}T09:15:00")
    if mem:
        parts.append(of.read_raw(_text(mem)))
    if not parts:
        return pd.DataFrame()
    raw = pd.concat(parts, ignore_index=True)
    raw = raw[raw["ts"] <= upto]
    return raw.drop_duplicates()


def session_state(day: str, upto: pd.Timestamp, raw: Optional[pd.DataFrame] = None) -> Optional[Dict]:
    """Open, high/low and first 09:20+ ATM IV of the session up to `upto`, with the full-day code path."""
    raw = _today_raw(upto) if raw is None else raw[raw["ts"] <= upto]
    if raw is None or raw.empty:
        return None
    grid = pd.date_range(f"{day} 09:15:00", upto, freq="1s")
    return of.day_state(grid, of.frames(raw, grid), day)


def live_rows(day: str, raw_window: pd.DataFrame, t: pd.Timestamp, state: Dict) -> pd.DataFrame:
    """ATM CE/PE feature rows at decision second t, from the trailing window (Part U1)."""
    start = max(t - pd.Timedelta(seconds=WINDOW_S - 1), pd.Timestamp(f"{day} 09:15:00"))
    grid = pd.date_range(start, t, freq="1s")
    w = raw_window[(raw_window["ts"] >= start) & (raw_window["ts"] <= t)]
    if w.empty:
        return pd.DataFrame()
    w = _needed(w, day, t)
    return of.rows_for(day, grid, of.frames(w, grid), only_last=True, labels=False, offsets=(0,), state=state)


def _needed(w: pd.DataFrame, day: str, t: pd.Timestamp) -> pd.DataFrame:
    """Speed only: drop option contracts that cannot enter the last second's features. Kept: every non-option
    row and the nearest expiry's strikes ATM ±2 at t and the ATM strike at t-900 s (features use ATM ±2 at t,
    and ATM IV at t and t-900). Which expiry is 'nearest' is decided on the full window, as in the build."""
    is_opt = w["kind"].isin(("CE", "PE"))
    opt = w[is_opt & (w["expiry"] >= day)]
    if opt.empty:
        return w
    expiry = opt["expiry"].min()
    idx = w[w["kind"] == "IDX"]
    strikes = set()
    for when, reach in ((t, 2), (t - pd.Timedelta(seconds=900), 0)):
        v = idx[idx["ts"] <= when]["ltp"].dropna()
        if len(v):
            atm = round(float(v.iloc[-1]) / 50.0) * 50.0
            strikes |= {atm + 50.0 * k for k in range(-reach, reach + 1)}
    keep = ~is_opt | ((w["expiry"] == expiry) & w["strike"].astype(float).isin(strikes))
    return w[keep]


def _advance_state(state: Dict, D: pd.DataFrame, raw_window: pd.DataFrame, t: pd.Timestamp) -> None:
    idx = raw_window[(raw_window["kind"] == "IDX") & (raw_window["ts"] <= t)]["ltp"].to_numpy(float)
    idx = idx[np.isfinite(idx)]
    if len(idx):
        state["hi"], state["lo"] = max(state["hi"], float(idx.max())), min(state["lo"], float(idx.min()))
    if not np.isfinite(state["iv_open"]) and len(D) and t.strftime("%H:%M:%S") >= "09:20:00":
        v = D["iv_atm"].dropna()
        if len(v):
            state["iv_open"] = float(v.iloc[0])
    state["until"] = t


# ─── models ───────────────────────────────────────────────────────────────────
def _trainable_before(day: str) -> tuple:
    return tuple(d for d in of.sessions() if d < day and of._session_trainable(d))


def train_next(after_day: str) -> Dict:
    """EOD: train one model per candidate on all trainable sessions <= after_day (ATM +/-2), as the walk-forward fold
    for the next session does. Refuses to run during market hours."""
    now = datetime.now()
    if now.weekday() < 5 and "09:15" <= now.strftime("%H:%M") <= "15:30":
        return {"ok": False, "error": "not trained during market hours"}
    train_days = tuple(d for d in of.sessions() if d <= after_day and of._session_trainable(d))
    if len(train_days) < of.MIN_TRAIN_SESSIONS:
        return {"ok": False, "error": f"{len(train_days)} trainable sessions; {of.MIN_TRAIN_SESSIONS} needed"}
    import lightgbm as lgb
    D = of.dataset()
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    out = {}
    for lab in of.CANDIDATES:
        tr = D[D[lab].notna() & D.day.isin(train_days)]
        if tr[lab].nunique() < 2:
            continue
        m = lgb.LGBMClassifier(**of.LGB_PARAMS).fit(tr[of.FEATURES], tr[lab].astype(int))
        meta = {"label": lab, "train_days": list(train_days), "fv": of.FEATURE_VERSION, "rows": int(len(tr)),
                "trained_at": datetime.now().isoformat(timespec="seconds")}
        with open(MODEL_DIR / f"{lab}.pkl", "wb") as f:
            pickle.dump({"model": m, "meta": meta}, f)
        out[lab] = meta
    logger.info("order-flow live: trained next-session models on %d sessions (%s)", len(train_days), list(out))
    return {"ok": True, "models": out}


def _load_models(day: str) -> None:
    want = _trainable_before(day)
    models, note = {}, None
    for lab in of.CANDIDATES:
        p = MODEL_DIR / f"{lab}.pkl"
        if not p.exists():
            continue
        try:
            with open(p, "rb") as f:
                obj = pickle.load(f)
            meta = obj["meta"]
            if meta.get("fv") == of.FEATURE_VERSION and tuple(meta.get("train_days", ())) == want:
                models[lab] = obj["model"]
            else:
                note = "saved model does not match the sessions before today (it is retrained after the close)"
        except Exception as e:
            note = f"model load failed: {e}"
    if not models and note is None:
        note = (f"no model yet: {len(want)} trainable sessions before today, {of.MIN_TRAIN_SESSIONS} needed"
                if len(want) < of.MIN_TRAIN_SESSIONS else "no saved model for today")
    _S["models"], _S["model_note"] = models, note


# ─── signal gate (Part U3) ────────────────────────────────────────────────────
def _report() -> Dict:
    try:
        return json.loads(of.REPORT.read_text())
    except Exception:
        return {}


def gate() -> Dict:
    rep = _report()
    passed = bool(rep.get("pass")) and rep.get("chosen") in of.CANDIDATES
    switch = SWITCH.exists()
    return {"model_passed": passed, "chosen": rep.get("chosen") if passed else None, "owner_switch": switch,
            "mode": "SIGNALS" if (passed and switch) else "SHADOW", "report_status": rep.get("status")}


def signals_allowed() -> bool:
    return gate()["mode"] == "SIGNALS"


def _maybe_signal(D: pd.DataFrame, probs: Dict[str, np.ndarray], t: pd.Timestamp, raw_w: pd.DataFrame) -> None:
    g = gate()
    if g["mode"] != "SIGNALS":
        return
    lab = g["chosen"]
    if lab not in probs:
        return
    from .scalp_engine import _rows, open_paper
    day = t.strftime("%Y-%m-%d")
    mine = _rows("SELECT * FROM scalp_paper_trades WHERE source='ORDERFLOW' AND opened_at >= ?", (f"{day}T00:00:00",))
    if any(r["status"] == "OPEN" for r in mine) or len(mine) >= of.MAX_TRADES_SESSION:
        return
    last_close = max((r["closed_at"] for r in mine if r.get("closed_at")), default=None)
    if last_close and (t - pd.Timestamp(last_close)).total_seconds() < of.COOLDOWN_S:
        return
    thr = of.CANDIDATES[lab]["threshold"]
    p = probs[lab]
    k = int(np.nanargmax(p)) if np.isfinite(p).any() else None
    if k is None or p[k] < thr:
        return
    r = D.iloc[k]
    T, S, N = of.LABELS[lab]
    m = raw_w[(raw_w["kind"] == r["side_name"]) & (raw_w["strike"].astype(float) == float(r["strike"]))
              & (raw_w["expiry"] == r["expiry"])]
    tok = str(m["token"].iloc[-1]) if len(m) else None
    if tok is None:
        _S["last_signal_refusal"] = f"{t:%H:%M:%S} no live token for {r['strike']:.0f} {r['side_name']}"
        return
    res = open_paper(tok, 1, target_pts=T, stop_pts=S, hold_min=int(N // 60), source="ORDERFLOW", strategy=lab,
                     note=f"order-flow {lab} p={p[k]:.3f} at {t:%H:%M:%S}")
    _S["signals"].append({"t": t.isoformat(), "label": lab, "side": r["side_name"], "strike": float(r["strike"]),
                          "p": float(p[k]), "result": res})
    if not res.get("ok"):
        _S["last_signal_refusal"] = f"{t:%H:%M:%S} {res.get('error')}"


# ─── one decision ─────────────────────────────────────────────────────────────
def decide(t: pd.Timestamp) -> Optional[Dict]:
    from .flow_recorder import recent_rows
    day = t.strftime("%Y-%m-%d")
    if _S["day"] != day:
        _flush_rows()
        _S.update(day=day, state=None, rows=[], decisions=0, signals=[], last=None)
        _load_models(day)
    t0 = time.perf_counter()
    since = max(t - pd.Timedelta(seconds=WINDOW_S - 1), pd.Timestamp(f"{day} 09:15:00"))
    # parse only rows not parsed before (same parser), then keep the window
    cache = _S.get("raw")
    if cache is None or cache.empty or _S.get("raw_day") != day or cache["ts"].iloc[-1] < since:
        mem = recent_rows(since.isoformat())
        raw_w = of.read_raw(_text(mem)) if mem else pd.DataFrame()
    else:
        nxt = (cache["ts"].iloc[-1] + pd.Timedelta(seconds=1)).isoformat()
        mem = [r for r in recent_rows(nxt) if r[0] <= t.isoformat()]
        raw_w = pd.concat([cache[cache["ts"] >= since], of.read_raw(_text(mem))], ignore_index=True) if mem \
            else cache[cache["ts"] >= since].reset_index(drop=True)
    _S["raw"], _S["raw_day"] = raw_w, day
    st = _S["state"]
    gap = (t - st["until"]).total_seconds() if st is not None else None
    # rebuild the session values from all of today's rows after a start, a long pause, or a skipped decision
    # while the session's first 09:20+ IV is still unknown (it must be the FIRST finite one, as in the build)
    if st is None or gap > WINDOW_S - 60 or (not np.isfinite(st["iv_open"]) and gap > of.DECISION_EVERY_S):
        st = session_state(day, t - pd.Timedelta(seconds=1))      # everything before this decision
        if st is None:                                             # nothing recorded before this second
            st = {"open_px": np.nan, "hi": -np.inf, "lo": np.inf, "iv_open": np.nan, "until": t}
        _S["state"] = st
    if raw_w.empty:
        return None
    if not np.isfinite(st["open_px"]):
        ix = raw_w[raw_w["kind"] == "IDX"].sort_values("ts")["ltp"].to_numpy(float)
        ix = ix[np.isfinite(ix)]
        if not len(ix):
            return None
        st["open_px"] = float(ix[0])
    D = live_rows(day, raw_w, t, st)
    _advance_state(st, D, raw_w, t)
    if D.empty:
        return None
    probs = {lab: m.predict_proba(D[of.FEATURES])[:, 1] for lab, m in _S["models"].items()}
    ms = 1000 * (time.perf_counter() - t0)
    _S["ms"] = (_S["ms"] + [ms])[-200:]
    for k in range(len(D)):
        row = D.iloc[k].to_dict()
        for lab, p in probs.items():
            row[f"p_{lab}"] = float(p[k])
        row["compute_ms"] = round(ms, 1)
        _S["rows"].append(row)
    _S["decisions"] += 1
    _S["last"] = {"t": t.isoformat(), "rows": [{"side": D.iloc[k]["side_name"], "strike": float(D.iloc[k]["strike"]),
                                                 **{f"p_{lab}": round(float(p[k]), 4) for lab, p in probs.items()}}
                                                for k in range(len(D))], "compute_ms": round(ms, 1)}
    _maybe_signal(D, probs, t, raw_w)
    if time.time() - _S["last_save"] > SAVE_EVERY_S:
        _flush_rows()
    return _S["last"]


def _flush_rows() -> None:
    if not _S["rows"] or not _S["day"]:
        return
    try:
        SHADOW_DIR.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(_S["rows"]).to_pickle(SHADOW_DIR / f"{_S['day']}.pkl")
        _S["last_save"] = time.time()
    except Exception as e:
        logger.warning("shadow save failed: %s", e)


# ─── loop ─────────────────────────────────────────────────────────────────────
def _next_decision(now: datetime) -> datetime:
    base = now.replace(hour=9, minute=15, second=0, microsecond=0)
    k = int((now - base).total_seconds() // of.DECISION_EVERY_S) + 1
    return base + timedelta(seconds=k * of.DECISION_EVERY_S)


def _loop() -> None:
    from .flow_recorder import last_recorded_second
    _S["running"] = True
    while _S["running"]:
        try:
            now = datetime.now()
            if now.weekday() >= 5 or not ("09:19:55" <= now.strftime("%H:%M:%S") <= "15:00:01"):
                if _S["rows"] and now.strftime("%H:%M") > "15:00":
                    _flush_rows()
                time.sleep(5)
                continue
            nxt = _next_decision(now)
            time.sleep(max(0.0, (nxt - datetime.now()).total_seconds() + SETTLE_S))
            hms = nxt.strftime("%H:%M:%S")
            if not (of.DECISION_WINDOW[0] <= hms <= of.DECISION_WINDOW[1]):
                continue
            # the recorder must have stored second `nxt` (it runs ~5x a second); wait up to 2 s more
            for _ in range(20):
                if (last_recorded_second() or 0) >= int(nxt.timestamp()):
                    break
                time.sleep(0.1)
            if (datetime.now() - nxt).total_seconds() > 4:
                continue                         # we fell behind (e.g. the PC woke from sleep): skip, never guess
            with _lock:
                decide(pd.Timestamp(nxt))
        except Exception as e:
            _S["errors"] += 1
            _S["last_error"] = f"{datetime.now():%H:%M:%S} {str(e)[:200]}"
            logger.warning("order-flow live decision failed: %s", e)
            time.sleep(1)


def start() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _thread = threading.Thread(target=_loop, name="orderflow-live", daemon=True)
    _thread.start()
    logger.info("order-flow live engine started (mode %s)", gate()["mode"])


# ─── EOD: parity check (Part U4) ──────────────────────────────────────────────
def parity(day: str) -> Dict:
    p = SHADOW_DIR / f"{day}.pkl"
    e = of.FEAT_DIR / f"{day}.pkl"
    out: Dict[str, Any] = {"day": day, "checked_at": datetime.now().isoformat(timespec="seconds")}
    if not p.exists() or not e.exists():
        out["status"] = "NO_DATA"
        out["note"] = "no live shadow rows" if not p.exists() else "no end-of-day build"
        return out
    L, E = pd.read_pickle(p), pd.read_pickle(e)
    E = E[E["atm_off"] == 0]
    key = ["t", "strike", "side_name"]
    J = L.merge(E, on=key, how="outer", suffixes=("_l", "_e"), indicator=True)
    both = J[J["_merge"] == "both"]
    out["live_rows"], out["eod_rows"], out["compared"] = int(len(L)), int(len(E)), int(len(both))
    out["missing_live"] = int((J["_merge"] == "right_only").sum())
    out["extra_live"] = int((J["_merge"] == "left_only").sum())
    bad = {}
    ok_all = np.ones(len(both), bool)
    for f in of.FEATURES:
        a, b = both[f"{f}_l"].to_numpy(float), both[f"{f}_e"].to_numpy(float)
        eq = np.isclose(a, b, rtol=1e-9, atol=1e-12, equal_nan=True)
        ok_all &= eq
        if (~eq).any():
            bad[f] = int((~eq).sum())
    out["all_features_equal_pct"] = round(100 * float(ok_all.mean()), 3) if len(both) else None
    out["feature_mismatches"] = dict(sorted(bad.items(), key=lambda kv: -kv[1]))
    # model parity: live p vs the walk-forward fold's p on the same rows (test sessions only)
    cache = of._fold_cache()
    dp = {}
    for lab in of.CANDIDATES:
        hit = cache.get(f"{day}|{lab}")
        col = f"p_{lab}"
        if hit is None or col not in L.columns:
            continue
        te = pd.read_pickle(e)
        te = te[te[lab].notna() & (te["atm_off"] == 0)][key].reset_index(drop=True)
        te["p_wf"] = hit["preds"]["p"].to_numpy()
        m = te.merge(L[key + [col]], on=key)
        if len(m):
            dp[lab] = {"rows": int(len(m)), "max_abs_diff": float(np.abs(m["p_wf"] - m[col]).max())}
    out["model_parity"] = dp
    out["compute_ms_p95"] = float(np.percentile(L["compute_ms"], 95)) if "compute_ms" in L.columns and len(L) else None
    good = len(both) > 0 and out["all_features_equal_pct"] == 100.0 and all(v["max_abs_diff"] < 1e-9 for v in dp.values())
    out["status"] = "OK" if good else "MISMATCH"
    return out


def eod(day: str) -> Dict:
    """After the 15:35 build: save shadow rows, parity check, train the next session's models."""
    with _lock:
        if _S["day"] == day:
            _flush_rows()
    res = {"parity": parity(day), "train": train_next(day)}
    try:
        hist = json.loads(PARITY.read_text()) if PARITY.exists() else {}
    except Exception:
        hist = {}
    hist[day] = res["parity"]
    PARITY.write_text(json.dumps(dict(sorted(hist.items())[-60:]), indent=1, default=str))
    logger.info("order-flow live EOD %s: parity %s, train %s", day, res["parity"].get("status"), res["train"].get("ok"))
    return res


def status() -> Dict:
    g = gate()
    ms = _S["ms"]
    try:
        hist = json.loads(PARITY.read_text()) if PARITY.exists() else {}
    except Exception:
        hist = {}
    last_par = hist[max(hist)] if hist else None
    return {"mode": g["mode"], "gate": g, "running": bool(_thread and _thread.is_alive()), "day": _S["day"],
            "models": sorted(_S["models"]), "model_note": _S["model_note"], "decisions_today": _S["decisions"],
            "last": _S["last"], "errors": _S["errors"], "last_error": _S["last_error"],
            "compute_ms_p95": round(float(np.percentile(ms, 95)), 1) if ms else None,
            "signals_today": _S["signals"][-10:], "last_signal_refusal": _S["last_signal_refusal"],
            "last_parity": last_par}
