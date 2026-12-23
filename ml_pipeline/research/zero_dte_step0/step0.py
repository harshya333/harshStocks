"""0-DTE "Step 0" (descriptive only; Agent 1 cycle 2, docs/agent_reports/2026-12-16_A1_cycle2_0dte.md section 6).

BUY side only. On the three allowed recorder expiry days (1, 8, 15 Dec 2026) it DESCRIBES, for the EXPIRING NIFTY
weekly contract at the nearest-ATM strike to the index each second:
  (a) implied volatility from the ATM CE/PE mid (Black-76 straddle, forward from put-call parity) against the index
      volatility realised over the next 5 / 10 / 20 minutes, by half-hour of the day;
  (b) the net per unit of buying the ATM CE and, separately, the ATM PE at every 5-s decision time (= the expectation of
      a random entry): buy at the ask 1 s after the decision, sell at the bid 2 / 5 / 10 / 20 min later, dated charges
      from ml_pipeline/costs.py, plus a worse-fill check (Rs 0.10 a side);
  (c) the same for ONE long option chosen by A1's draft H0DTE-V rule (side of the last 300-s index move; state
      RV15 / IV >= 1.30), plus a feasibility replay of the draft's sequential rules (12:00-14:50, hold 600 s).
Nothing here is a test, a signal or a trade. No threshold is tuned. No futures rows are read.

Data contract (same selection as ml_pipeline/outcome_ledger.read_session):
  data/flow_1s/<day>.csv.gz; IDX rows give the index (ltp); CE/PE rows of the nearest expiry >= day (on an expiry day:
  the expiring contract); every other kind (FUT, EQ, VIX) is dropped while reading. ATM strike = 50 * round(index / 50)
  at the decision second. Difference from read_session: forward-fill only inside gaps of <= 5 missing seconds; a gap
  longer than that (e.g. the laptop standby about 14:15-14:45) is left entirely missing, and any window touching a
  missing index second is excluded.

CLI (refuses on weekdays 09:00-15:45; refuses if its report exists; one day in memory at a time):
  nice -n 10 python -m ml_pipeline.research.zero_dte_step0.step0 2026-12-01 2026-12-08 2026-12-15
Writes data/research_zero_dte_step0/report.json and summary.md.
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.special import ndtr

from ml_pipeline import costs

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[2]
FLOW_DIR = PROJECT_ROOT / "data" / "flow_1s"
OUT_DIR = PROJECT_ROOT / "data" / "research_zero_dte_step0"
REPORT_NAME, SUMMARY_NAME = "report.json", "summary.md"
VERSION = 1

ALLOWED_DAYS = ("2026-12-01", "2026-12-08", "2026-12-15")
KINDS = ("IDX", "CE", "PE")
RAW_COLS = ["ts", "token", "kind", "strike", "expiry", "ltp", "best_bid", "best_ask"]
CHUNK_ROWS = 400_000

SESSION_START = "09:15:00"
N_SEC = 22501                       # 09:15:00 .. 15:30:00 inclusive, index i = seconds after 09:15:00
EXPIRY_I = 22500                    # 15:30:00
SETTLE_START_I = 20700              # 15:00:00, start of the settlement-average window
SETTLE_EFF_S = 600                  # variance weight of a 30-min average = 1800 / 3 seconds
FFILL_S = 5                         # forward-fill only across <= 5 missing seconds
STRIKE_STEP = 50
DECIDE_FROM_I, DECIDE_TO_I, DECIDE_EVERY_S = 300, 20700, 5      # 09:20:00 .. 14:59:55
ENTRY_DELAY_S = 1
HOLD_MIN = (2, 5, 10, 20)
RV_MIN = (5, 10, 20)
RV_STEP_S = 10                      # path realised variance from 10-s index changes
WORSE_FILL, MIN_SELL = 0.10, 0.05
A1_APPROX = 0.399                   # ATM straddle ~ 2 * 0.399 * sigma_T (A1 section 6 cross-check)

# A1 draft H0DTE-V (section 6), used only in part (c); fixed by A1 before any data, not tuned here
SIZE_RV_WIN_S = 900
SIZE_RATIO = 1.30
SIZE_MOM_S = 300
SIZE_FROM_I, SIZE_TO_I = 9900, 20100            # 12:00:00 .. 14:50:00
SIZE_HOLD_S, SIZE_COOLDOWN_S = 600, 600


class Step0Error(RuntimeError):
    pass


# ─── time helpers ───────────────────────────────────────────────────────────────────────────────────────────────
def clock(i: int) -> str:
    s = 9 * 3600 + 15 * 60 + int(i)
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def bucket_label(i: int) -> str:
    """Clock half-hour of decision second i ('09:20-09:30' for the first, short bucket)."""
    s = 9 * 3600 + 15 * 60 + int(i)
    a = (s // 1800) * 1800
    b = a + 1800
    lo = max(a, 9 * 3600 + 20 * 60)
    return f"{lo // 3600:02d}:{(lo % 3600) // 60:02d}-{b // 3600:02d}:{(b % 3600) // 60:02d}"


# ─── loading ────────────────────────────────────────────────────────────────────────────────────────────────────
def strict_ffill(secs: np.ndarray, vals: np.ndarray, n: int = N_SEC, limit: int = FFILL_S) -> np.ndarray:
    """Place observations (sorted unique seconds `secs`, values `vals`) on a grid of n seconds. A value is carried
    forward only when the next observation is at most `limit` missing seconds away (or, after the last observation,
    for at most `limit` seconds). Inside a longer gap nothing is filled. NaN observations are ignored."""
    out = np.full(n, np.nan)
    secs = np.asarray(secs, dtype=np.int64)
    vals = np.asarray(vals, dtype=float)
    ok = np.isfinite(vals) & (secs >= 0) & (secs < n)
    secs, vals = secs[ok], vals[ok]
    if not len(secs):
        return out
    nxt = np.append(secs[1:], np.int64(min(n, secs[-1] + limit + 1)))
    for s, v, t in zip(secs, vals, nxt):
        end = t if (t - s - 1) <= limit else s + 1
        out[s:end] = v
    return out


def mid(bid: np.ndarray, ask: np.ndarray) -> np.ndarray:
    bid, ask = np.asarray(bid, float), np.asarray(ask, float)
    with np.errstate(invalid="ignore"):
        ok = np.isfinite(bid) & np.isfinite(ask) & (bid > 0) & (ask >= bid)
    return np.where(ok, (bid + ask) / 2.0, np.nan)


def read_raw(path: Path, day: str, chunk_rows: int = CHUNK_ROWS) -> pd.DataFrame:
    """IDX rows and CE/PE rows with expiry >= day inside 09:15:00-15:30:00, read in chunks with compact dtypes (the
    timestamp becomes the integer second after 09:15:00); every other kind (FUT, EQ, VIX) is dropped while reading."""
    t0 = pd.Timestamp(f"{day} {SESSION_START}")
    keep = []
    for ch in pd.read_csv(path, usecols=lambda c: c in RAW_COLS, chunksize=chunk_rows,
                          dtype={"token": str, "kind": str, "expiry": str, "ts": str}):
        ch = ch[ch["kind"].isin(KINDS)]
        ch = ch[(ch["kind"] == "IDX") | (ch["expiry"].astype(str) >= day)]
        sec = (pd.to_datetime(ch["ts"], errors="coerce") - t0).dt.total_seconds().round()
        ch = ch[sec.notna() & (sec >= 0) & (sec < N_SEC)]
        if not len(ch):
            continue
        keep.append(pd.DataFrame({
            "sec": sec[ch.index].astype("int32").to_numpy(),
            "token": ch["token"].astype("category").to_numpy(), "kind": ch["kind"].astype("category").to_numpy(),
            "expiry": ch["expiry"].astype("category").to_numpy(),
            "strike": pd.to_numeric(ch["strike"], errors="coerce").to_numpy(float),
            **{c: pd.to_numeric(ch[c], errors="coerce").to_numpy(float) for c in ("ltp", "best_bid", "best_ask")}}))
    if not keep:
        return pd.DataFrame(columns=["sec", "token", "kind", "expiry", "strike", "ltp", "best_bid", "best_ask"])
    raw = pd.concat(keep, ignore_index=True)
    for c in ("token", "kind", "expiry"):
        raw[c] = raw[c].astype(str).where(raw[c].notna(), None)
    return raw


def load_day(path: Path, day: str, chunk_rows: int = CHUNK_ROWS):
    """Index on the 1-s grid, the CE/PE books of the nearest expiry >= day, that expiry, and the seconds that hold
    an IDX row (for gap detection)."""
    raw = read_raw(path, day, chunk_rows)
    opts = raw[raw["kind"].isin(["CE", "PE"])]
    exps = sorted(str(e) for e in opts["expiry"].dropna().unique() if str(e) >= day and str(e) != "nan")
    expiry = exps[0] if exps else None
    raw = raw[(raw["kind"] == "IDX") | (raw["expiry"] == expiry)]
    raw = raw.sort_values(["token", "sec"], kind="stable").drop_duplicates(["token", "sec"], keep="last")
    ix = np.full(N_SEC, np.nan)
    idx_secs = np.array([], dtype=np.int64)
    book: Dict[Tuple[float, str], Dict[str, np.ndarray]] = {}
    for _, g in raw.groupby("token", sort=False):
        meta = g.iloc[-1]
        secs = g["sec"].to_numpy(np.int64)
        if meta["kind"] == "IDX":
            ltp = g["ltp"].to_numpy(float)
            idx_secs = secs[np.isfinite(ltp)]
            ix = strict_ffill(secs, ltp)
        else:
            bid = strict_ffill(secs, g["best_bid"].to_numpy(float))
            ask = strict_ffill(secs, g["best_ask"].to_numpy(float))
            book[(float(meta["strike"]), str(meta["kind"]))] = {"bid": bid, "ask": ask, "mid": mid(bid, ask)}
    del raw
    return ix, book, expiry, idx_secs


def detect_gaps(present: np.ndarray, n: int = N_SEC, limit: int = FFILL_S) -> List[Dict]:
    """Stretches of more than `limit` consecutive seconds without an observation (leading and trailing included)."""
    p = np.unique(np.asarray(present, dtype=np.int64))
    p = p[(p >= 0) & (p < n)]
    out = []
    edges = np.concatenate([[-1], p, [n]])
    for a, b in zip(edges[:-1], edges[1:]):
        missing = int(b - a - 1)
        if missing > limit:
            out.append({"from": clock(a + 1), "to": clock(b - 1), "seconds": missing})
    return out


# ─── implied volatility (Black-76 on the straddle) ──────────────────────────────────────────────────────────────
def black76_straddle(F, K, s):
    """Undiscounted Black-76 call + put at forward F, strike K, total volatility s = sigma * sqrt(T)."""
    F, K, s = np.asarray(F, float), np.asarray(K, float), np.asarray(s, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        d1 = (np.log(F / K) + 0.5 * s * s) / s
    d2 = d1 - s
    call = F * ndtr(d1) - K * ndtr(d2)
    put = K * ndtr(-d2) - F * ndtr(-d1)
    return call + put


def implied_total_vol(straddle, F, K, lo: float = 1e-7, hi: float = 2.0, iters: int = 80) -> np.ndarray:
    """Total volatility s (= sigma * sqrt(T)) whose Black-76 straddle equals `straddle`; NaN when the price is not
    above intrinsic |F - K| or above the hi bound. Vectorised bisection (the straddle rises with s)."""
    P, F, K = (np.atleast_1d(np.asarray(x, float)) for x in (straddle, F, K))
    P, F, K = np.broadcast_arrays(P, F, K)
    ok = np.isfinite(P) & np.isfinite(F) & np.isfinite(K) & (F > 0) & (K > 0) & (P > np.abs(F - K) + 1e-9)
    ok &= P < black76_straddle(F, K, np.full(P.shape, hi))
    a, b = np.full(P.shape, lo), np.full(P.shape, hi)
    for _ in range(iters):
        m = 0.5 * (a + b)
        up = black76_straddle(F, K, m) < P
        a = np.where(up, m, a)
        b = np.where(up, b, m)
    return np.where(ok, 0.5 * (a + b), np.nan)


def remaining_seconds(i, clock_kind: str = "to_1530"):
    """Trading seconds to expiry from decision second i. 'to_1530': plain clock to 15:30. 'settle_eff': seconds to
    15:00 plus 600 (the variance weight of the 15:00-15:30 settlement average), defined for i <= 15:00."""
    i = np.asarray(i, float)
    if clock_kind == "to_1530":
        return EXPIRY_I - i
    return np.maximum(SETTLE_START_I - i, 0.0) + SETTLE_EFF_S


# ─── per-day table ──────────────────────────────────────────────────────────────────────────────────────────────
def _complete(nanc: np.ndarray, a: int, b: int) -> bool:
    """True if the index is present at every second a..b (inclusive)."""
    if a < 0 or b >= len(nanc) - 1:
        return False
    return nanc[b + 1] - nanc[a] == 0


def _fin(x) -> bool:
    return x is not None and np.isfinite(x)


def trade_fill(o: Optional[Dict[str, np.ndarray]], e: int, x: int, day: str) -> Dict:
    """Buy at the ask of second e, sell at the bid of second x. Net per unit with costs.charges_per_unit dated `day`,
    and a worse-fill version (ask + 0.10 in, bid - 0.10 out, floor 0.05)."""
    nan = float("nan")
    res = {"status": "no_contract", "entry": nan, "exit": nan, "gross": nan, "charges": nan, "net": nan,
           "net_worse": nan, "mid_change": nan}
    if o is None:
        return res
    n = len(o["ask"])
    ask = o["ask"][e] if 0 <= e < n else nan
    if not (np.isfinite(ask) and ask > 0):
        res["status"] = "no_entry"
        return res
    bid = o["bid"][x] if 0 <= x < n else nan
    if not (np.isfinite(bid) and bid > 0):
        res.update(status="no_exit", entry=float(ask))
        return res
    ch = float(costs.charges_per_unit(ask, bid, day))
    wa, wb = ask + WORSE_FILL, max(bid - WORSE_FILL, MIN_SELL)
    res.update(status="ok", entry=float(ask), exit=float(bid), gross=float(bid - ask), charges=ch,
               net=float(bid - ask - ch), net_worse=float(wb - wa - float(costs.charges_per_unit(wa, wb, day))),
               mid_change=float(o["mid"][x] - o["mid"][e]) if np.isfinite(o["mid"][x]) and np.isfinite(o["mid"][e])
               else nan)
    return res


def build_day(day: str, ix: np.ndarray, book: Dict) -> pd.DataFrame:
    """One row per 5-s decision second 09:20:00-14:59:55: ATM strike, implied vol, realised index moves, and the
    CE / PE / momentum-side nets at every holding time. Every number needs a complete (gap-free) index window."""
    nanc = np.concatenate([[0], np.cumsum(~np.isfinite(ix))])
    rows = []
    for i in range(DECIDE_FROM_I, DECIDE_TO_I, DECIDE_EVERY_S):
        r: Dict = {"i": i, "clock": clock(i), "bucket": bucket_label(i)}
        rows.append(r)
        if not np.isfinite(ix[i]):
            r["status"] = "no_index"
            continue
        r["status"] = "ok"
        S = float(ix[i])
        K = float(round(S / STRIKE_STEP) * STRIKE_STEP)
        r["S"], r["K"] = S, K
        c, p = book.get((K, "CE")), book.get((K, "PE"))
        cm = float(c["mid"][i]) if c is not None else np.nan
        pm = float(p["mid"][i]) if p is not None else np.nan
        r["ce_mid"], r["pe_mid"] = cm, pm
        # (a) implied
        if np.isfinite(cm) and np.isfinite(pm):
            F = K + cm - pm
            s = float(implied_total_vol(cm + pm, F, K)[0])
            r["F"], r["s_total"] = F, s
            for ck in ("to_1530", "settle_eff"):
                T = float(remaining_seconds(i, ck))
                r[f"iv_sec_{ck}"] = F * s / math.sqrt(T) if np.isfinite(s) and T > 0 else np.nan
            T = float(remaining_seconds(i))
            r["iv10_a1approx"] = (cm + pm) / (2 * A1_APPROX) * math.sqrt(600.0 / T)
            r["iv_annual_to_1530"] = s / math.sqrt(T / (252 * 22500.0)) if np.isfinite(s) else np.nan
        # (a) realised
        for h in RV_MIN:
            b = i + 60 * h
            if _complete(nanc, i, b):
                r[f"dS_{h}"] = float(ix[b] - ix[i])
                steps = ix[i:b + 1:RV_STEP_S]
                r[f"rvpath_{h}"] = float(np.sqrt(np.sum(np.diff(steps) ** 2)))
        # (c) state: momentum side and RV15 / IV
        if _complete(nanc, i - SIZE_MOM_S, i):
            m = float(ix[i] - ix[i - SIZE_MOM_S])
            r["m300"] = m
            r["mom_side"] = "CE" if m > 0 else ("PE" if m < 0 else None)
        if _complete(nanc, i - SIZE_RV_WIN_S, i) and _fin(r.get("iv_sec_to_1530")):
            st = ix[i - SIZE_RV_WIN_S:i + 1:RV_STEP_S]
            rv_sec = math.sqrt(float(np.sum(np.diff(st) ** 2)) / SIZE_RV_WIN_S)
            r["rv15_sec"] = rv_sec
            r["ratio15"] = rv_sec / r["iv_sec_to_1530"] if r["iv_sec_to_1530"] > 0 else np.nan
        # (b) fills
        e = i + ENTRY_DELAY_S
        for h in HOLD_MIN:
            x = e + 60 * h
            span_ok = _complete(nanc, i, x)
            for side, o in (("ce", c), ("pe", p)):
                if not span_ok:
                    r[f"{side}_{h}_status"] = "gap"
                    continue
                f = trade_fill(o, e, x, day)
                r[f"{side}_{h}_status"] = f["status"]
                for k in ("entry", "gross", "charges", "net", "net_worse", "mid_change"):
                    r[f"{side}_{h}_{k}"] = f[k]
    return pd.DataFrame(rows)


def size_rule_replay(day: str, ix: np.ndarray, book: Dict, tab: pd.DataFrame) -> Dict:
    """Feasibility replay of A1's draft H0DTE-V sequential rules: decisions every 5 s 12:00:00-14:50:00, state
    ratio15 >= 1.30, side = sign of the last 300-s index move, strike 50 * round(F / 50) with F = K + CE mid - PE mid,
    buy at the ask 1 s later, sell at the bid 600 s after entry, next decision >= 600 s after the exit."""
    nanc = np.concatenate([[0], np.cumsum(~np.isfinite(ix))])
    t = tab.set_index("i")
    trades, counts = [], {"decisions": 0, "state_on": 0, "no_side": 0, "no_entry": 0, "unresolved": 0}
    i = SIZE_FROM_I
    while i <= SIZE_TO_I:
        counts["decisions"] += 1
        r = t.loc[i] if i in t.index else None
        on = r is not None and _fin(r.get("ratio15")) and r["ratio15"] >= SIZE_RATIO
        if not on:
            i += DECIDE_EVERY_S
            continue
        counts["state_on"] += 1
        side = r.get("mom_side")
        if side not in ("CE", "PE") or not _fin(r.get("F")):
            counts["no_side"] += 1
            i += DECIDE_EVERY_S
            continue
        K = float(round(r["F"] / STRIKE_STEP) * STRIKE_STEP)
        e = i + ENTRY_DELAY_S
        x = e + SIZE_HOLD_S
        f = trade_fill(book.get((K, side)), e, x, day)
        if f["status"] in ("no_contract", "no_entry"):
            counts["no_entry"] += 1
            i += DECIDE_EVERY_S
            continue
        if f["status"] != "ok" or not _complete(nanc, i, x):
            counts["unresolved"] += 1
            f["status"] = "unresolved"
        trades.append({"decision": clock(i), "side": side, "K": K, "ratio15": float(r["ratio15"]),
                       **{k: f[k] for k in ("status", "entry", "exit", "net", "net_worse")}})
        i = x + SIZE_COOLDOWN_S
        i += (-(i - DECIDE_FROM_I)) % DECIDE_EVERY_S          # back onto the 5-s decision grid
    ok = [tr["net"] for tr in trades if tr["status"] == "ok"]
    okw = [tr["net_worse"] for tr in trades if tr["status"] == "ok"]
    return {"counts": counts, "trades": trades, "net": stats(ok), "net_worse": stats(okw)}


# ─── summaries ──────────────────────────────────────────────────────────────────────────────────────────────────
def stats(x) -> Dict:
    a = np.asarray([v for v in x if v is not None], dtype=float)
    a = a[np.isfinite(a)]
    if not len(a):
        return {"n": 0}
    sd = float(a.std(ddof=1)) if len(a) > 1 else float("nan")
    return {"n": int(len(a)), "mean": round(float(a.mean()), 4), "sd": round(sd, 4),
            "se_naive": round(sd / math.sqrt(len(a)), 4) if len(a) > 1 else None,
            "median": round(float(np.median(a)), 4), "share_pos": round(float((a > 0).mean()), 4)}


def _col(df: pd.DataFrame, c: str) -> pd.Series:
    return df[c] if c in df.columns else pd.Series(np.nan, index=df.index)


def summarize_a(df: pd.DataFrame) -> Dict:
    """Implied vs realised: RV/IV = sqrt(mean dS_h^2) / sqrt(mean implied sigma_h^2) over rows with both."""
    out = {}
    for h in RV_MIN:
        d = {}
        for ck in ("to_1530", "settle_eff"):
            iv_sec, dS = _col(df, f"iv_sec_{ck}"), _col(df, f"dS_{h}")
            ok = np.isfinite(iv_sec) & np.isfinite(dS)
            if not ok.any():
                d[ck] = {"n": 0}
                continue
            iv_h2 = (iv_sec[ok] ** 2) * 60 * h
            iv_h, rv_h = math.sqrt(float(iv_h2.mean())), math.sqrt(float((dS[ok] ** 2).mean()))
            rvp = _col(df, f"rvpath_{h}")[ok]
            d[ck] = {"n": int(ok.sum()), "implied_sd_pts": round(iv_h, 3), "realised_rms_move_pts": round(rv_h, 3),
                     "rv_iv": round(rv_h / iv_h, 4) if iv_h > 0 else None,
                     "realised_path_10s_pts": round(math.sqrt(float((rvp ** 2).mean())), 3),
                     "rvpath_iv": round(math.sqrt(float((rvp ** 2).mean())) / iv_h, 4) if iv_h > 0 else None}
        if h == 10:
            a1 = _col(df, "iv10_a1approx")
            ok = np.isfinite(a1) & np.isfinite(_col(df, "dS_10"))
            d["a1_approx_iv10_pts"] = round(math.sqrt(float((a1[ok] ** 2).mean())), 3) if ok.any() else None
        out[f"{h}min"] = d
    ann = _col(df, "iv_annual_to_1530")
    out["iv_annual_to_1530"] = stats(ann.dropna().tolist())
    return out


def summarize_fills(df: pd.DataFrame, side_cols: Dict[str, str]) -> Dict:
    """side_cols: label -> column prefix ('ce' / 'pe') or a per-row side column name prefixed with '@'."""
    out = {}
    for label, pref in side_cols.items():
        d = {}
        for h in HOLD_MIN:
            if pref.startswith("@"):
                side = df[pref[1:]] if pref[1:] in df.columns else pd.Series(None, index=df.index)
                vals = {}
                for k in ("net", "net_worse", "gross", "charges", "mid_change", "status"):
                    ce, pe = _col(df, f"ce_{h}_{k}"), _col(df, f"pe_{h}_{k}")
                    vals[k] = np.where(side == "CE", ce, np.where(side == "PE", pe, np.nan if k != "status" else None))
                vals = {k: pd.Series(v, index=df.index) for k, v in vals.items()}
            else:
                vals = {k: _col(df, f"{pref}_{h}_{k}") for k in ("net", "net_worse", "gross", "charges",
                                                                   "mid_change", "status")}
            st = vals["status"].dropna().astype(str).value_counts().to_dict()
            d[f"{h}min"] = {"net": stats(vals["net"].tolist()), "net_worse": stats(vals["net_worse"].tolist()),
                            "gross_bid_minus_ask": stats(vals["gross"].tolist()),
                            "mid_change": stats(vals["mid_change"].tolist()),
                            "charges": stats(vals["charges"].tolist()), "status": {k: int(v) for k, v in st.items()}}
        out[label] = d
    return out


def _with_opposite(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    ms = _col(df, "mom_side")
    df["opp_side"] = np.where(ms == "CE", "PE", np.where(ms == "PE", "CE", None))
    return df


def summarize_day(df: pd.DataFrame) -> Dict:
    df = _with_opposite(df)
    by_bucket_a = {b: summarize_a(g) for b, g in df.groupby("bucket", sort=True)}
    fills = {"ce": "ce", "pe": "pe"}
    by_bucket_b = {b: summarize_fills(g, fills) for b, g in df.groupby("bucket", sort=True)}
    ratio = _col(df, "ratio15")
    on = df[np.isfinite(ratio) & (ratio >= SIZE_RATIO)]
    off = df[np.isfinite(ratio) & (ratio < SIZE_RATIO)]
    win = df[(df["i"] >= SIZE_FROM_I) & (df["i"] <= SIZE_TO_I)]
    win_on = win[np.isfinite(_col(win, "ratio15")) & (_col(win, "ratio15") >= SIZE_RATIO)]
    mom = {"momentum_side": "@mom_side", "opposite_side": "@opp_side"}
    return {
        "a_implied_vs_realised": {"all": summarize_a(df), "by_half_hour": by_bucket_a},
        "b_random_entry": {"all": summarize_fills(df, fills), "by_half_hour": by_bucket_b},
        "c_size_rule_side": {"all_times": summarize_fills(df, mom), "state_on": summarize_fills(on, mom),
                             "state_off": summarize_fills(off, mom), "12:00-14:50": summarize_fills(win, mom),
                             "12:00-14:50_state_on": summarize_fills(win_on, mom),
                             "ratio15": stats(ratio.dropna().tolist()),
                             "decisions_with_ratio15": int(np.isfinite(ratio).sum()),
                             "decisions_state_on": int(len(on))},
    }


def gate_facts(pooled_a_by_bucket: Dict, per_day: Dict) -> Dict:
    """Descriptive facts for A1's Step-0 gate (no verdict): half-hours whose 10-min RV/IV >= 1.0 / >= 1.1."""
    def scan(by_bucket, ck):
        ge1, ge11 = [], []
        for b, a in by_bucket.items():
            v = a.get("10min", {}).get(ck, {}).get("rv_iv")
            if v is not None and v >= 1.0:
                ge1.append(b)
            if v is not None and v >= 1.1:
                ge11.append(b)
        return {"rv_iv_ge_1.0": ge1, "rv_iv_ge_1.1": ge11}
    out = {"pooled": {ck: scan(pooled_a_by_bucket, ck) for ck in ("to_1530", "settle_eff")}}
    for day, d in per_day.items():
        if "a_implied_vs_realised" in d:
            out[day] = {ck: scan(d["a_implied_vs_realised"]["by_half_hour"], ck) for ck in ("to_1530", "settle_eff")}
    return out


# ─── run ────────────────────────────────────────────────────────────────────────────────────────────────────────
def check_days(days: List[str]) -> List[str]:
    if not days:
        raise Step0Error("give at least one day")
    bad = [d for d in days if d not in ALLOWED_DAYS]
    if bad:
        raise Step0Error(f"days outside {ALLOWED_DAYS} refused: {bad}")
    if len(set(days)) != len(days):
        raise Step0Error("duplicate days")
    return sorted(days)


def market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def run(days: List[str], flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR, now: Optional[datetime] = None,
        chunk_rows: int = CHUNK_ROWS) -> Dict:
    now = now or datetime.now()
    days = check_days(days)
    report_path, summary_path = Path(out_dir) / REPORT_NAME, Path(out_dir) / SUMMARY_NAME
    if report_path.exists() or summary_path.exists():
        raise Step0Error(f"single run: {report_path} already exists; refusing to run again")
    if market_hours(now):
        raise Step0Error("refused on weekdays 09:00-15:45 (market hours; heavy reads only after the close)")
    missing = [d for d in days if not (Path(flow_dir) / f"{d}.csv.gz").exists()]
    if missing:
        raise Step0Error(f"missing recorder files: {missing}")

    per_day, tables, replay, files = {}, [], {}, {}
    for day in days:                                            # one day in memory at a time
        path = Path(flow_dir) / f"{day}.csv.gz"
        files[day] = {"path": str(path), "bytes": path.stat().st_size}
        ix, book, expiry, idx_secs = load_day(path, day, chunk_rows)
        info = {"expiry_selected": expiry, "is_expiry_day": expiry == day,
                "index_gaps_over_5s": detect_gaps(idx_secs),
                "index_seconds_present": int(np.isfinite(ix).sum()), "contracts": len(book)}
        if expiry != day:
            info["error"] = "nearest expiry is not this day: not a 0-DTE day; skipped"
            per_day[day] = info
            del ix, book
            gc.collect()
            continue
        tab = build_day(day, ix, book)
        tab.insert(0, "day", day)
        info["decisions"] = int(len(tab))
        info["decisions_no_index"] = int((tab["status"] == "no_index").sum())
        info["decisions_no_iv"] = int((~np.isfinite(_col(tab, "iv_sec_to_1530"))).sum())
        info.update(summarize_day(tab))
        replay[day] = size_rule_replay(day, ix, book, tab)
        per_day[day] = info
        tables.append(tab)                                      # ~4,000 rows a day: small
        del ix, book, tab
        gc.collect()

    pooled: Dict = {}
    if tables:
        allt = pd.concat(tables, ignore_index=True)
        pooled = summarize_day(allt)
        pooled["day_means_10min"] = {
            side: {d: per_day[d]["b_random_entry"]["all"][side]["10min"]["net"].get("mean") for d in per_day
                   if "b_random_entry" in per_day[d]} for side in ("ce", "pe")}
        all_trades = [t for d in replay.values() for t in d["trades"] if t["status"] == "ok"]
        pooled["c_size_rule_replay"] = {"net": stats([t["net"] for t in all_trades]),
                                        "net_worse": stats([t["net_worse"] for t in all_trades]),
                                        "trades_per_day": {d: len(v["trades"]) for d, v in replay.items()}}
        del allt
    report = {
        "what": "0-DTE Step 0 (A1 cycle 2 section 6): DESCRIPTIVE only; development data; no test, no signal",
        "version": VERSION, "created_at": now.isoformat(timespec="seconds"), "days": days, "files": files,
        "method": {
            "contract": "nearest expiry >= day (expiring weekly on an expiry day); ATM K = 50*round(index/50) at the "
                        "decision second; same selection as outcome_ledger.read_session",
            "gaps": f"forward-fill only across <= {FFILL_S} missing seconds; longer gaps left missing; any window "
                    "touching a missing index second excluded ('gap')",
            "iv": "Black-76 straddle (undiscounted, r = 0 intraday) at F = K + CE mid - PE mid; total vol s solved by "
                  "bisection; implied sd over h min (points) = F * s * sqrt(60h / T). T clocks: 'to_1530' = seconds to "
                  "15:30; 'settle_eff' = seconds to 15:00 + 600 (variance of the 15:00-15:30 settlement average). "
                  "Uniform intraday variance, no skew, no jumps.",
            "realised": "dS_h = index(t + h) - index(t); rv_iv = sqrt(mean dS_h^2) / sqrt(mean implied sd_h^2) over "
                        "rows with both; rvpath = sqrt(sum of squared 10-s index changes) as a second measure",
            "fills": f"buy at ask of decision + {ENTRY_DELAY_S} s, sell at bid h min later on the SAME strike; "
                     "costs.charges_per_unit dated by the day (STT 0.15 %), 65 units; worse fill = ask + 0.10 / "
                     "bid - 0.10 (floor 0.05)",
            "decisions": "every 5 s 09:20:00-14:59:55; overlapping windows, so n is not independent (se_naive is "
                         "too small)",
            "size_rule": "A1 draft H0DTE-V: side = sign of index(t) - index(t - 300 s); state ratio15 = "
                         "sqrt(sum 10-s squared changes over 900 s / 900) / implied sd per sqrt(second) (to_1530) "
                         ">= 1.30; replay 12:00-14:50, hold 600 s, cooldown 600 s, strike from F",
        },
        "per_day": per_day, "pooled": pooled, "size_rule_replay": replay,
        "gate_facts": gate_facts(pooled.get("a_implied_vs_realised", {}).get("by_half_hour", {}), per_day),
    }
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    with open(report_path, "x", encoding="utf-8") as f:              # 'x': never overwrite
        json.dump(_clean(report), f, indent=1, default=_json_default, allow_nan=False)
    with open(summary_path, "x", encoding="utf-8") as f:
        f.write(render_summary(report))
    return report


def _clean(o):
    """Non-finite floats become None so the report is strict JSON."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return str(o)


def render_summary(rep: Dict) -> str:
    L = [f"# 0-DTE Step 0 (descriptive), created {rep['created_at']}", "",
         "Development data only (recorder expiry days); A1 cycle 2 section 6. Not a test; no verdict here.", ""]
    for d, info in rep["per_day"].items():
        gaps = "; ".join(f"{g['from']}-{g['to']} ({g['seconds']} s)" for g in info.get("index_gaps_over_5s", []))
        L.append(f"- {d}: expiry {info.get('expiry_selected')}, decisions {info.get('decisions')}, "
                 f"index gaps > 5 s: {gaps or 'none'}{'; ' + info['error'] if 'error' in info else ''}")
    p = rep.get("pooled") or {}
    if not p:
        L.append("\nNo usable day.")
        return "\n".join(L) + "\n"
    L += ["", "## (a) Implied vs realised, 10 min, pooled by half-hour", "",
          "| half-hour | n | implied sd (pts) | realised rms (pts) | RV/IV to 15:30 | RV/IV settle-eff |",
          "|---|---|---|---|---|---|"]
    for b, a in p["a_implied_vs_realised"]["by_half_hour"].items():
        x, y = a["10min"].get("to_1530", {}), a["10min"].get("settle_eff", {})
        L.append(f"| {b} | {x.get('n', 0)} | {x.get('implied_sd_pts')} | {x.get('realised_rms_move_pts')} | "
                 f"{x.get('rv_iv')} | {y.get('rv_iv')} |")
    L += ["", "## (b) Random entry, expiring ATM, net Rs per unit (pooled, every 5-s decision)", "",
          "| side | hold | n | mean net | mean net worse fill | mean bid-ask gross | mean mid change |",
          "|---|---|---|---|---|---|---|"]
    for side in ("ce", "pe"):
        for h in HOLD_MIN:
            v = p["b_random_entry"]["all"][side][f"{h}min"]
            L.append(f"| {side.upper()} | {h} min | {v['net'].get('n', 0)} | {v['net'].get('mean')} | "
                     f"{v['net_worse'].get('mean')} | {v['gross_bid_minus_ask'].get('mean')} | "
                     f"{v['mid_change'].get('mean')} |")
    L += ["", "## (c) A1 size rule side (momentum of last 300 s), net Rs per unit, 10 min", "",
          "| selection | n | mean net | mean net worse | opposite side mean net |", "|---|---|---|---|---|"]
    for sel in ("all_times", "state_on", "state_off", "12:00-14:50", "12:00-14:50_state_on"):
        v = p["c_size_rule_side"][sel]
        m, o = v["momentum_side"]["10min"], v["opposite_side"]["10min"]
        L.append(f"| {sel} | {m['net'].get('n', 0)} | {m['net'].get('mean')} | {m['net_worse'].get('mean')} | "
                 f"{o['net'].get('mean')} |")
    r = p["c_size_rule_replay"]
    L += ["", f"Sequential replay of the draft rules: trades per day {r['trades_per_day']}; resolved net "
              f"{r['net']}; worse fill {r['net_worse']}.", "",
          f"Gate facts (10-min RV/IV by half-hour): {json.dumps(rep['gate_facts'].get('pooled'))}", ""]
    return "\n".join(L) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("days", nargs="+", help="any of " + ", ".join(ALLOWED_DAYS))
    args = ap.parse_args(argv)
    try:
        rep = run(args.days)
    except Step0Error as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    print(render_summary(rep))
    print(f"written: {OUT_DIR / REPORT_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
