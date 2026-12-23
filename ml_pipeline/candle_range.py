"""Part AS: size (high - low) forecast for the next clock-aligned 3-minute / 5-minute NIFTY candle.

Pre-registered in docs/SCALP_RESEARCH.md (Part AS). Size only: the candle's colour (direction) is NOT forecast.
Everything here is causal: the forecast for a candle uses only seconds before that candle's open.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional

import numpy as np

GRID_N = 22501            # 1-s grid from 09:15:00 (same grid as the Breeze bench cache and P2)
SESSION_S = 22500         # 09:15:00 .. 15:30:00
SIZES = {"3m": 180, "5m": 300}
FIRST_OPEN_S = 15 * 60    # forecasts for candles opening from 09:30
MIN_COVER = 0.80          # a candle counts only if >= 80 % of its seconds are finite
N_LAST = 3
FLOOR = 0.5               # points; keeps log() finite on a flat candle
MODEL_PATH = Path(__file__).resolve().parent / "models" / "candle_range_model.json"


def ffill(x: np.ndarray, limit: int = 10) -> np.ndarray:
    """Forward-fill NaN at most `limit` seconds (Part Z's reader)."""
    y = np.asarray(x, float).copy()
    last, age = np.nan, 0
    for i in range(len(y)):
        if np.isfinite(y[i]):
            last, age = y[i], 0
        else:
            age += 1
            if np.isfinite(last) and age <= limit:
                y[i] = last
    return y


def candles(x: np.ndarray, size_s: int, upto_s: Optional[int] = None) -> Dict[str, np.ndarray]:
    """Range, open, close and validity of every clock-aligned candle that is COMPLETE before `upto_s`."""
    x = np.asarray(x, float)
    n = SESSION_S // size_s
    if upto_s is not None:
        n = min(n, int(upto_s) // size_s)
    rng = np.full(n, np.nan)
    op = np.full(n, np.nan)
    cl = np.full(n, np.nan)
    for k in range(n):
        seg = x[k * size_s:(k + 1) * size_s]
        ok = np.isfinite(seg)
        if ok.mean() < MIN_COVER:
            continue
        v = seg[ok]
        rng[k] = max(float(v.max() - v.min()), FLOOR)
        op[k], cl[k] = v[0], v[-1]
    return {"range": rng, "open": op, "close": cl}


def inputs(rng: np.ndarray, k: int) -> Optional[Dict[str, float]]:
    """r_last / r_day for candle k from complete candles 0..k-1 of the same day (log scale)."""
    prev = rng[:k]
    prev = prev[np.isfinite(prev)]
    if len(prev) < N_LAST:
        return None
    return {"r_last": float(np.log(prev[-N_LAST:].mean())), "r_day": float(np.log(prev.mean()))}


def predict_log(model: Dict, size: str, k: int, inp: Dict[str, float]) -> float:
    m = model[size]
    tod = m["tod"][k]
    return float(m["b0"] + m["b_last"] * inp["r_last"] + m["b_day"] * inp["r_day"] + m["b_tod"] * tod)


def load_model(path: Path = MODEL_PATH) -> Optional[Dict]:
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return None


def forecast_for(x: np.ndarray, size: str, k: int, model: Dict) -> Optional[Dict]:
    """Forecast for candle k of `size`, from seconds before its open only (x already forward-filled)."""
    s = SIZES[size]
    if size not in model or k * s < FIRST_OPEN_S or k >= SESSION_S // s:
        return None
    inp = inputs(candles(x[:k * s], s, upto_s=k * s)["range"], k)
    if inp is None:
        return None
    m = model[size]
    f = float(np.exp(predict_log(model, size, k, inp)))
    typ = float(np.exp(m["tod"][k]))
    ratio = f / typ
    return {"forecast_pts": round(f, 1), "band_lo": round(f * float(np.exp(m["q20"])), 1),
            "band_hi": round(f * float(np.exp(m["q80"])), 1), "typical_pts": round(typ, 1),
            "label": "active" if ratio >= 1.25 else ("quiet" if ratio <= 0.80 else "normal")}


def live_view(x: np.ndarray, now_s: int, model: Optional[Dict] = None) -> Dict:
    """Panel data for the candle in progress at `now_s` (seconds since 09:15), per size. Causal: the forecast for the
    candle in progress uses only seconds before its open."""
    model = model if model is not None else load_model()
    if model is None:
        return {"ok": False, "reason": "model file missing"}
    now_s = int(now_s)
    x = ffill(np.asarray(x, float)[:max(0, min(now_s, SESSION_S))])
    out: Dict = {"ok": True, "direction": "not forecast (about 50/50)"}
    for size, s in SIZES.items():
        k = now_s // s
        d: Dict = {"candle_open_s": k * s, "seconds_left": (k + 1) * s - now_s}
        if now_s < FIRST_OPEN_S or k >= SESSION_S // s:
            d["status"] = "no forecast (before 09:30 or after the close)"
        else:
            f = forecast_for(x, size, k, model)
            if f is None:
                d["status"] = "not enough complete candles today"
            else:
                seg = x[k * s:now_s]
                seg = seg[np.isfinite(seg)]
                d.update(status="ok", **f, so_far_pts=round(float(seg.max() - seg.min()), 1) if len(seg) else None)
        out[size] = d
    return out
