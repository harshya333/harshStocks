"""
Part AP — pre-burst direction: data audit plus a chronological development test (research only).
Pre-registered in docs/SCALP_RESEARCH.md "Part AP" (9 Dec 2026, 3530088), committed BEFORE this script; every number
below is fixed by it. One run; it refuses a second run and 09:00-15:45 on weekdays.

Reads:  data/flow_1s/<day>.csv.gz (IDX / CE / PE / EQ rows; FUT and VIX dropped on load), the 1-minute index candles
        (scalp_research.load_index) for the P1 bursts, and Part AL's row cache (nets) read-only via Part AN's loader.
Writes: ml_pipeline/research/part_ap_analysis/result.json. No Breeze data. Nothing imports this script.

  python -m ml_pipeline.research.part_ap_analysis.pre_burst
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from ml_pipeline import outcome_ledger as ol
from ml_pipeline import scalp_research as sr
from ml_pipeline import trade_gate as tg
from ml_pipeline.research.part_an_analysis import move_start as an

PROTOCOL = "docs/SCALP_RESEARCH.md Part AP (3530088)"
HERE = Path(__file__).resolve().parent
RESULT = HERE / "result.json"

# ── fixed by the pre-registration ──
AUDIT_FIRST, DEV_FIRST, LAST_DAY = "2026-11-25", "2026-11-30", "2026-12-09"
FIRST_TEST = 3                                   # test sessions: the 4th to the 8th development session
KINDS = ("IDX", "CE", "PE", "EQ")
FFILL_S = 10
NORM_S, NORM_MIN = 1800, 300
WINS = (30, 120)
STEP, ROW_FIRST, ROW_LAST = 5, 300, 20700        # feature rows 09:20:00 .. 15:00:00 (centring history from 09:20)
LABEL_FIRST = 960                                # LR training labels: Part AN's rows, 09:31:00 .. 15:00:00
CENTRE_ROWS, CENTRE_MIN = 360, 60
P1_WINDOW = ("09:30", "15:00")
BURST_JOIN = 5
OFFSETS = (-60, -30, 0, 60, 120, 180)
TRADE_Q, TRADE_GAP, MIN_TRADES = 0.90, 300, 30
G1_HIT, G1_LB, LB_Q = 0.58, 0.50, 0.025
N_BOOT, SEED = 10000, 7
LEVELS = 5
INPUTS = [f"{b}{w}" for b in ("stk_flow", "stk_mlofi", "stk_cancel", "opt_flow", "opt_mlofi", "opt_cancel")
          for w in WINS] + ["stk_persist", "opt_persist"]
COLS = (["ts", "token", "kind", "strike", "expiry", "ltp", "ltq", "volume", "best_bid", "best_ask", "bid_qty1",
         "ask_qty1", "exch_ts_ms"]
        + [f"{s}_{f}{k}" for s in ("bid", "ask") for k in range(2, LEVELS + 1) for f in ("px", "q")])


# ─── reading ────────────────────────────────────────────────────────────────────────────────────────────────────
def read_day(day: str) -> pd.DataFrame:
    raw = pd.read_csv(tg.FLOW_DIR / f"{day}.csv.gz", usecols=lambda c: c in COLS,
                      dtype={"token": str, "kind": str, "expiry": str})
    raw = raw[raw["kind"].isin(KINDS)].copy()                    # FUT and VIX rows dropped before anything else
    raw["ts"] = pd.to_datetime(raw["ts"])
    grid = ol.second_grid(day)
    raw = raw[(raw["ts"] >= grid[0]) & (raw["ts"] <= grid[-1])]
    return raw.sort_values(["token", "ts"]).drop_duplicates(["token", "ts"], keep="last")


def _ff(s: pd.Series, grid: pd.DatetimeIndex, limit=FFILL_S) -> np.ndarray:
    return s.reindex(grid).ffill(limit=limit).to_numpy(float)


def _prev(x: np.ndarray) -> np.ndarray:
    return np.r_[np.nan, x[:-1]]


def _norm(x: np.ndarray) -> np.ndarray:
    """x divided by its own mean |x| over the previous 1,800 s (at least 300 s); NaN where that is not available."""
    den = pd.Series(np.abs(x)).rolling(NORM_S, min_periods=NORM_MIN).mean().shift(1).to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, x / den, np.nan)


def token_series(g: pd.DataFrame, grid: pd.DatetimeIndex) -> Dict[str, np.ndarray]:
    """One instrument on the 1-s grid: executed signed volume, MLOFI (levels 1-5), identifiable level-1 cancellation
    imbalance, and the audit flags."""
    g = g.set_index("ts")
    new = grid.isin(g.index)
    ltp, ltq = _ff(g["ltp"], grid), g["ltq"].reindex(grid).to_numpy(float)
    vol = g["volume"].astype(float).reindex(grid).ffill().to_numpy()
    dv = np.clip(np.nan_to_num(np.diff(vol, prepend=vol[0] if len(vol) else np.nan)), 0, None)
    dv[~new] = 0.0
    last_new = np.maximum.accumulate(np.where(new, np.arange(len(grid)), -10 ** 9))
    gap = np.arange(len(grid)) - _prev(last_new.astype(float))
    dv[new & ~(gap <= FFILL_S)] = 0.0                            # volume piled up over a recording gap is not a flow
    bid, ask = _ff(g["best_bid"], grid), _ff(g["best_ask"], grid)
    qb, qa = _ff(g["bid_qty1"], grid), _ff(g["ask_qty1"], grid)
    pb, pa, pl, pqb, pqa = _prev(bid), _prev(ask), _prev(ltp), _prev(qb), _prev(qa)
    with np.errstate(invalid="ignore"):
        buy, sell = ltp >= pa, ltp <= pb
        tick = np.sign(np.nan_to_num(ltp - pl))
        side = np.where(buy, 1.0, np.where(sell, -1.0, tick))
        flow = dv * side
        # level-1 cancellations, the identifiable (no volume) case only
        same_b, same_a = new & (bid == pb), new & (ask == pa)
        fall_b, fall_a = same_b & (qb < pqb), same_a & (qa < pqa)
        canc_b = np.where(fall_b & (dv == 0), pqb - qb, 0.0)
        canc_a = np.where(fall_a & (dv == 0), pqa - qa, 0.0)
    mlofi = tg.ofi(bid, ask, qb, qa)
    for k in range(2, LEVELS + 1):
        if f"bid_px{k}" in g.columns and g[f"bid_px{k}"].notna().any():
            mlofi = mlofi + tg.ofi(_ff(g[f"bid_px{k}"], grid), _ff(g[f"ask_px{k}"], grid),
                                   _ff(g[f"bid_q{k}"], grid), _ff(g[f"ask_q{k}"], grid))
    traded = dv > 0
    with np.errstate(invalid="ignore"):
        quoted = traded & np.isfinite(pa) & np.isfinite(pb)
        audit = {"new": new, "traded": traded, "multi": traded & np.isfinite(ltq) & (dv > ltq),
                 "ratio": np.where(traded & (ltq > 0), dv / ltq, np.nan),
                 "a_buy": quoted & buy, "a_sell": quoted & sell, "a_mid": quoted & ~buy & ~sell,
                 "c_pure": (fall_b & (dv == 0)).astype(int) + (fall_a & (dv == 0)).astype(int),
                 "c_mixed": (fall_b & (dv > 0)).astype(int) + (fall_a & (dv > 0)).astype(int)}
    return {"flow": _norm(flow), "mlofi": _norm(mlofi), "cancel": _norm(canc_a - canc_b), "raw_flow": flow,
            "audit": audit}


# ─── one session ────────────────────────────────────────────────────────────────────────────────────────────────
def session(day: str) -> Dict:
    raw = read_day(day)
    grid = ol.second_grid(day)
    n = len(grid)
    idx = raw[raw["kind"] == "IDX"]
    ix = idx.set_index("ts")["ltp"].astype(float).reindex(grid).ffill(limit=FFILL_S).to_numpy()
    stocks = {t: token_series(g, grid) for t, g in raw[raw["kind"] == "EQ"].groupby("token")}
    opts = raw[raw["kind"].isin(["CE", "PE"])]
    exps = sorted(str(e) for e in opts["expiry"].dropna().unique() if str(e) >= day)
    expiry = exps[0] if exps else None
    ob: Dict[Tuple[float, str], Dict] = {}
    for (k, side), g in opts[opts["expiry"] == expiry].groupby(["strike", "kind"]):
        ob[(float(k), str(side))] = token_series(g, grid)
    strikes = sorted({k for k, _ in ob})
    K = np.floor(ix / tg.STRIKE_STEP + 0.5) * tg.STRIKE_STEP
    kpos = np.array([strikes.index(k) if np.isfinite(k) and k in strikes else -1 for k in K])
    ok = kpos >= 0
    cols = np.arange(n)

    def atm(name: str, side: str) -> np.ndarray:
        M = np.vstack([ob[(k, side)][name] if (k, side) in ob else np.full(n, np.nan) for k in strikes]) \
            if strikes else np.full((1, n), np.nan)
        out = np.full(n, np.nan)
        out[ok] = M[kpos[ok], cols[ok]]
        return out

    def atm_audit(name: str) -> np.ndarray:
        vals = []
        for side in ("CE", "PE"):
            M = np.vstack([np.asarray(ob[(k, side)]["audit"][name], float) if (k, side) in ob else np.full(n, np.nan)
                           for k in strikes])
            v = np.full(n, np.nan)
            v[ok] = M[kpos[ok], cols[ok]]
            vals.append(v)
        return np.concatenate(vals)

    with np.errstate(invalid="ignore"):
        ser = {f"stk_{b}": np.nanmean(np.vstack([s[b] for s in stocks.values()]), axis=0) if stocks
               else np.full(n, np.nan) for b in ("flow", "mlofi", "cancel")}
    for b in ("flow", "mlofi", "cancel"):
        ser[f"opt_{b}"] = atm(b, "CE") - atm(b, "PE")
    raw_stk = np.nansum(np.vstack([s["raw_flow"] for s in stocks.values()]), axis=0) if stocks else np.zeros(n)
    audit = {"EQ": {k: np.concatenate([np.asarray(s["audit"][k], float) for s in stocks.values()])
                    for k in stocks[next(iter(stocks))]["audit"]} if stocks else {},
             "OPT": {k: atm_audit(k) for k in ("new", "traded", "multi", "ratio", "a_buy", "a_sell", "a_mid",
                                               "c_pure", "c_mixed")} if strikes else {}}
    exch = pd.to_numeric(raw["exch_ts_ms"], errors="coerce").dropna()
    return {"day": day, "ix": ix, "ser": ser, "stk_norm_flow": ser["stk_flow"], "raw_stk": raw_stk, "audit": audit,
            "exch_whole_s": float((exch % 1000 == 0).mean()) if len(exch) else None,
            "max_rows_per_sec": int(raw.groupby(["token", "ts"]).size().max()) if len(raw) else 0}


def _csum(x: np.ndarray) -> np.ndarray:
    return np.r_[0.0, np.cumsum(np.nan_to_num(x))]


def feature_rows(S: Dict) -> pd.DataFrame:
    """5-s rows 09:20-15:00: the 14 inputs (window sums ending at i, inclusive), centred causally."""
    rows = np.arange(ROW_FIRST, ROW_LAST + 1, STEP)
    F = pd.DataFrame({"i": rows})
    for b in ("stk_flow", "stk_mlofi", "stk_cancel", "opt_flow", "opt_mlofi", "opt_cancel"):
        C = _csum(S["ser"][b])
        for w in WINS:
            F[f"{b}{w}"] = C[rows + 1] - C[rows + 1 - w]
    for b, name in (("stk_flow", "stk_persist"), ("opt_flow", "opt_persist")):
        C = _csum(S["ser"][b])
        num = C[rows + 1] - C[rows + 1 - 120]
        den = sum(np.abs(C[rows + 1 - 120 + 5 * (j + 1)] - C[rows + 1 - 120 + 5 * j]) for j in range(24))
        with np.errstate(invalid="ignore", divide="ignore"):
            F[name] = np.where(den > 0, num / den, 0.0)
    for f in INPUTS:
        m = F[f].shift(1).rolling(CENTRE_ROWS, min_periods=CENTRE_MIN).median()
        F[f] = F[f] - m
    return F


# ─── anchors (P1 bursts) ───────────────────────────────────────────────────────────────────────────────────────
def bursts(day: str, candles: pd.DataFrame) -> List[Dict]:
    g = candles
    hm = g.index.strftime("%H:%M")
    c, atr = g["close"].to_numpy(float), g["atr"].to_numpy(float)
    e9, e21 = g["ema9"].to_numpy(float), g["ema21"].to_numpy(float)
    out, last = [], None
    for i in range(3, len(g)):
        if not (P1_WINDOW[0] <= hm[i] <= P1_WINDOW[1]):
            continue
        s = sr.r2_trigger(c, atr, e9, e21, None, None, i)
        if s is None:
            continue
        d = 1 if s == "CE" else -1
        if last is not None and last[1] == d and i - last[0] <= BURST_JOIN:
            last = (i, d)                                       # same burst: chain on
            continue
        last = (i, d)
        t0 = g.index[i] - pd.Timedelta(seconds=120)
        out.append({"day": day, "bar": hm[i], "dir": d,
                    "t0": int((t0 - pd.Timestamp(f"{day} 09:15:00")).total_seconds())})
    return out


# ─── measures ───────────────────────────────────────────────────────────────────────────────────────────────────
def per_day_hits(A: pd.DataFrame, col: str, days: List[str]) -> np.ndarray:
    out = np.zeros((len(days), 4))
    for k, d in enumerate(days):
        a = A[A["day"] == d]
        c = np.sign(a[col].to_numpy(float))
        called = np.isfinite(c) & (c != 0)
        y = a["dir"].to_numpy(int)
        out[k] = [np.sum(called & (y == 1) & (c == 1)), np.sum(called & (y == 1)),
                  np.sum(called & (y == -1) & (c == -1)), np.sum(called & (y == -1))]
    return out


def g1(A: pd.DataFrame, col: str, days: List[str]) -> Dict:
    pdh = per_day_hits(A, col, days)
    b = an.boot_balanced(pdh, N_BOOT, SEED)
    b = b[np.isfinite(b)]
    tot = pdh.sum(0)
    return {"anchors": int(len(A)), "called": int(tot[1] + tot[3]), "balanced_hit": an.balanced(tot),
            "hit_up": float(tot[0] / tot[1]) if tot[1] else None, "hit_down": float(tot[2] / tot[3]) if tot[3] else None,
            "lower_2_5": float(np.quantile(b, LB_Q)) if len(b) else None}


def trades(R: pd.DataFrame, score: str, thr: float) -> pd.DataFrame:
    out = []
    for d, g in R.groupby("day", sort=True):
        nxt = -1
        for r in g.sort_values("i").itertuples(index=False):
            s = getattr(r, score)
            if r.i < nxt or not np.isfinite(s) or abs(s) < thr or s == 0:
                continue
            side = "ce" if s > 0 else "pe"
            net = getattr(r, f"{side}300")
            if not np.isfinite(net):
                continue
            out.append({"day": d, "i": r.i, "side": side, "net300": net, "net120": getattr(r, f"{side}120")})
            nxt = r.i + TRADE_GAP
    return pd.DataFrame(out, columns=["day", "i", "side", "net300", "net120"])


def g2(T: pd.DataFrame) -> Dict:
    if T.empty:
        return {"trades": 0, "mean_net300": None, "mean_net120": None, "days_pos300": 0, "days": 0}
    pdm = T.groupby("day")["net300"].mean()
    return {"trades": int(len(T)), "mean_net300": float(T["net300"].mean()), "mean_net120": float(T["net120"].mean()),
            "win300": float((T["net300"] > 0).mean()), "days_pos300": int((pdm > 0).sum()), "days": int(len(pdm)),
            "rs_per_lot300": float(T["net300"].mean() * ol.LOT_SIZE_NIFTY)}


def composite(F: pd.DataFrame) -> np.ndarray:
    s = np.sign(F[INPUTS].to_numpy(float))
    fin = np.isfinite(s).sum(1)
    with np.errstate(invalid="ignore"):
        return np.where(fin >= 10, np.nanmean(s, axis=1), np.nan)


def _clean(o):
    return an._clean(o)


# ─── audit summary ──────────────────────────────────────────────────────────────────────────────────────────────
def audit_summary(sessions: List[Dict]) -> Dict:
    out = {}
    for kind in ("EQ", "OPT"):
        def cat(k):
            return np.concatenate([s["audit"][kind][k] for s in sessions if s["audit"].get(kind)])
        new, traded, multi, ratio = cat("new"), cat("traded"), cat("multi"), cat("ratio")
        ab, asl, am = cat("a_buy"), cat("a_sell"), cat("a_mid")
        cp, cm = cat("c_pure"), cat("c_mixed")
        nt = np.nansum(traded)
        q = np.nansum(ab) + np.nansum(asl) + np.nansum(am)
        out[kind] = {"share_seconds_with_new_row": float(np.nanmean(new)),
                     "share_seconds_traded": float(np.nanmean(traded)),
                     "A2_share_traded_seconds_with_more_than_one_trade": float(np.nansum(multi) / nt) if nt else None,
                     "A2_median_volume_rise_over_ltq": float(np.nanmedian(ratio)),
                     "A3_buy_at_or_above_prev_ask": float(np.nansum(ab) / q) if q else None,
                     "A3_sell_at_or_below_prev_bid": float(np.nansum(asl) / q) if q else None,
                     "A3_ambiguous_inside": float(np.nansum(am) / q) if q else None,
                     "A4_queue_falls": int(np.nansum(cp) + np.nansum(cm)),
                     "A4_identifiable_pure_cancel": float(np.nansum(cp) / (np.nansum(cp) + np.nansum(cm)))
                     if (np.nansum(cp) + np.nansum(cm)) else None}
    out["A1_max_rows_per_instrument_second"] = max(s["max_rows_per_sec"] for s in sessions)
    out["A5_exch_ts_whole_second_share"] = float(np.mean([s["exch_whole_s"] for s in sessions if s["exch_whole_s"] is not None]))
    imp = {}
    for s in sessions:                                           # A6: price impact and persistence, per session
        rows = np.arange(ROW_FIRST, ROW_LAST + 1, STEP)
        C = _csum(s["stk_norm_flow"])
        f5 = C[rows + 1] - C[rows + 1 - 5]
        dx = s["ix"][rows] - s["ix"][rows - 5]
        m = np.isfinite(f5) & np.isfinite(dx)
        slope = r2 = None
        if m.sum() > 100 and np.std(f5[m]) > 0:
            slope = float(np.polyfit(f5[m], dx[m], 1)[0])
            r2 = float(np.corrcoef(f5[m], dx[m])[0, 1] ** 2)
        f30 = pd.Series(C[rows + 1] - C[rows + 1 - 30])
        imp[s["day"]] = {"slope_pts_per_unit_flow": slope, "r2": r2,
                         **{f"autocorr30_lag{L}": float(f30.corr(f30.shift(L // STEP))) for L in (30, 60, 120)}}
    out["A6_by_session"] = imp
    return out


def main() -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: Part AP runs only after 15:45 on weekdays.")
        return 2
    if RESULT.exists():
        print(f"Refused: Part AP has run once already ({RESULT}).")
        return 2
    all_days = sorted(p.name[:10] for p in tg.FLOW_DIR.glob("*.csv.gz") if AUDIT_FIRST <= p.name[:10] <= LAST_DAY)
    dev_days = [d for d in all_days if d >= DEV_FIRST]
    candles = {str(k): v for k, v in sr.load_index().items()}
    sessions, feats, anchors = [], {}, []
    for d in all_days:
        S = session(d)
        sessions.append({k: S[k] for k in ("day", "audit", "exch_whole_s", "max_rows_per_sec", "ix", "stk_norm_flow")})
        if d in dev_days:
            F = feature_rows(S)
            F["day"] = d
            F["label"] = [an.start_dir(S["ix"], int(i)) if LABEL_FIRST <= i <= ROW_LAST else 0 for i in F["i"]]
            F["comp"] = composite(F)
            nets = an.al_rows(d)[["i", "ce300", "pe300", "ce120", "pe120"]]
            feats[d] = F.merge(nets, on="i", how="left")
            anchors += bursts(d, candles[d]) if d in candles else []
        print("read", d, flush=True)
    audit = audit_summary(sessions)

    A = pd.DataFrame(anchors)
    D = pd.concat(feats.values(), ignore_index=True).set_index(["day", "i"])
    for off in OFFSETS:                                          # COMPOSITE at offsets around T0 (all 8 sessions)
        A[f"comp{off}"] = [D["comp"].get((r.day, r.t0 + off), np.nan) for r in A.itertuples()]
    for f in INPUTS:
        A[f] = [D[f].get((r.day, r.t0), np.nan) for r in A.itertuples()]
    timing = {str(off): g1(A, f"comp{off}", dev_days) for off in OFFSETS}
    per_input = {f: g1(A, f, dev_days) for f in INPUTS}

    # walk-forward: test sessions 4..8
    test_days = dev_days[FIRST_TEST:]
    lr_rows, comp_rows, A_test = [], [], []
    for k in range(FIRST_TEST, len(dev_days)):
        tr = pd.concat([feats[d] for d in dev_days[:k]], ignore_index=True)
        te = feats[dev_days[k]].copy()
        lab = tr[(tr["label"] != 0)].dropna(subset=INPUTS)
        mu, sd = lab[INPUTS].mean(), lab[INPUTS].std().replace(0, 1).fillna(1)
        model = LogisticRegression(C=1.0, max_iter=2000).fit(((lab[INPUTS] - mu) / sd).clip(-5, 5).to_numpy(),
                                                             (lab["label"] == 1).astype(int).to_numpy())

        def score(df):
            X = df[INPUTS]
            ok = X.notna().all(1).to_numpy()
            p = np.full(len(df), np.nan)
            if ok.any():
                p[ok] = model.predict_proba(((X[ok] - mu) / sd).clip(-5, 5).to_numpy())[:, 1] - 0.5
            return p
        tr_lr = score(tr)
        te["lr"] = score(te)
        thr_lr = float(np.nanquantile(np.abs(tr_lr), TRADE_Q))
        thr_c = float(np.nanquantile(np.abs(tr["comp"].to_numpy(float)), TRADE_Q))
        lr_rows.append(trades(te.assign(day=dev_days[k]), "lr", thr_lr).assign(thr=thr_lr))
        comp_rows.append(trades(te.assign(day=dev_days[k]), "comp", thr_c).assign(thr=thr_c))
        a = A[A["day"] == dev_days[k]].copy()
        tei = te.set_index("i")
        a["lr_t0"] = [tei["lr"].get(t, np.nan) for t in a["t0"]]
        a["comp_t0"] = [tei["comp"].get(t, np.nan) for t in a["t0"]]
        A_test.append(a)
    At = pd.concat(A_test, ignore_index=True) if A_test else pd.DataFrame(columns=["day", "dir", "lr_t0", "comp_t0"])
    LT, CT = pd.concat(lr_rows, ignore_index=True), pd.concat(comp_rows, ignore_index=True)
    res = {}
    for name, col, TT in (("LR", "lr_t0", LT), ("COMPOSITE", "comp_t0", CT)):
        G1, G2 = g1(At, col, test_days), g2(TT)
        passed = bool(G1["balanced_hit"] is not None and np.isfinite(G1["balanced_hit"])
                      and G1["balanced_hit"] >= G1_HIT and G1["lower_2_5"] is not None and G1["lower_2_5"] > G1_LB
                      and G2["trades"] >= MIN_TRADES and G2["mean_net300"] is not None and G2["mean_net300"] > 0)
        res[name] = {"G1_anchors": G1, "G2_trades": G2, "passes_gate": passed}
    forward = [k for k, v in res.items() if v["passes_gate"]]
    verdict = "FORWARD" if forward else "NO_PREDICTIVE_VALUE"
    out = {"protocol": PROTOCOL, "generated_at": now.isoformat(timespec="seconds"), "verdict": verdict,
           "forward_predictors": forward, "audit_days": all_days, "dev_days": dev_days, "test_days": test_days,
           "bursts": {"all": int(len(A)), "up": int((A["dir"] == 1).sum()), "down": int((A["dir"] == -1).sum()),
                      "by_day": A.groupby("day").size().to_dict(), "test": int(len(At))},
           "audit": audit, "gate": res, "timing_composite_all_sessions": timing, "per_input_t0_all_sessions": per_input}
    RESULT.write_text(json.dumps(_clean(out), indent=2, default=str), encoding="utf-8")
    print(json.dumps(_clean({"verdict": verdict, "bursts": out["bursts"], "gate": res}), indent=1, default=str))
    print("timing (COMPOSITE balanced hit by offset from T0):",
          {k: (round(v["balanced_hit"], 3) if v["balanced_hit"] == v["balanced_hit"] else None, v["called"])
           for k, v in timing.items()})
    print("per input at T0:", {k: round(v["balanced_hit"], 3) for k, v in per_input.items()
                               if v["balanced_hit"] == v["balanced_hit"]})
    print("audit:", json.dumps(_clean({k: v for k, v in audit.items() if k != "A6_by_session"}), indent=1))
    print("A6:", json.dumps(_clean(audit["A6_by_session"]), indent=0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
