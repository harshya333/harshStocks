"""
Part AL — Trade Gate: NO TRADE by default; a direction call is allowed only where calls of that kind have made money
after costs on days the model had not seen (research only).
Pre-registered in docs/SCALP_RESEARCH.md "Part AL" (9 Dec 2026, 90eb3a1), committed BEFORE this code; every number
below is fixed by it. The walk-forward runs once.

Why: the recorder's direction information is real but lasts seconds to a couple of minutes, and an ATM CE/PE round
trip costs Rs 1.3-1.7 per unit. The gate does not ask "UP or DOWN?"; it asks "has a call like this one paid, out of
sample, after real spread and charges?" and says NO TRADE unless the answer is a reliable yes.

Reads:  data/flow_1s/<day>.csv.gz, IDX / CE / PE / EQ rows only (FUT and VIX rows are dropped on load).
Writes: data/trade_gate/<day>.pkl, ml_pipeline/models/trade_gate/walkforward_report.json (once) and running.json.
Nothing imports this module. No signal, no order.

CLI (walkforward and forward refuse 09:00-15:45 on weekdays):
  python -m ml_pipeline.trade_gate walkforward   # once: sessions 4.. of the recorder, verdict fixed by Part AL
  python -m ml_pipeline.trade_gate forward       # same rule over every session recorded so far -> running.json
  python -m ml_pipeline.trade_gate status
"""
import hashlib
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import outcome_ledger as ol
from .config import MODELS_DIR, PROJECT_ROOT

logger = logging.getLogger("TradeGate")

FLOW_DIR = ol.FLOW_DIR
OUT_DIR = PROJECT_ROOT / "data" / "trade_gate"
REPORT_DIR = MODELS_DIR / "trade_gate"
REPORT = REPORT_DIR / "walkforward_report.json"
RUNNING = REPORT_DIR / "running.json"
PROTOCOL = "docs/SCALP_RESEARCH.md Part AL (90eb3a1)"
TABLE_VERSION = 1

# ── fixed by the pre-registration ──
KINDS = ("IDX", "CE", "PE", "EQ")
FIRST_I, LAST_I, STEP = 900, 20700, 5           # 09:30:00 .. 15:00:00 every 5 s (seconds after 09:15:00)
LAG = 5                                         # react 5 s after the row
HORIZONS = (30, 60, 120, 300)
WINDOWS = (5, 30, 120)
FFILL_S = 10
STRIKE_STEP = 50
FEATURES = ["idx_ret5", "idx_ret30", "idx_ret120", "stk_ret5", "stk_ret30", "stk_ret120", "ofi_opt5", "ofi_opt30",
            "ofi_opt120", "sv_opt5", "sv_opt30", "sv_opt120", "ofi_stk5", "ofi_stk30", "ofi_stk120", "lead",
            "lead_chg5", "dep_opt"]
ALPHA = 1.0
N_Q = 5
MIN_ROWS, MIN_DAYS = 200, 3
LB_Q = 0.05                                     # one-sided 95 % lower bound
FIRST_TEST = 3                                  # walk-forward starts at the 4th session
MIN_TRADES = 30
WALKFORWARD_LAST_DAY = "2026-12-09"             # the walk-forward's sessions: the recorder's, up to Part AL's day
N_BOOT, SEED = 2000, 7

assert OUT_DIR.name == REPORT_DIR.name == "trade_gate"


# ─── row building (pure helpers) ────────────────────────────────────────────────────────────────────────────────
def ofi(b: np.ndarray, a: np.ndarray, qb: np.ndarray, qa: np.ndarray) -> np.ndarray:
    """Level-1 order-flow imbalance per second (Cont, Kukanov and Stoikov): bid-side additions minus ask-side."""
    e = np.zeros(len(b))
    pb, pa, pqb, pqa = b[:-1], a[:-1], qb[:-1], qa[:-1]
    cb, ca, cqb, cqa = b[1:], a[1:], qb[1:], qa[1:]
    with np.errstate(invalid="ignore"):
        e[1:] = (np.where(cb >= pb, cqb, 0) - np.where(cb <= pb, pqb, 0)
                 - np.where(ca <= pa, cqa, 0) + np.where(ca >= pa, pqa, 0))
    return np.nan_to_num(e)


def wsum(x: np.ndarray, i: int, w: int) -> float:
    """Sum of x over seconds i-w+1 .. i."""
    lo = max(i - w + 1, 0)
    return float(np.nansum(x[lo:i + 1]))


def nearest_strike(x: float) -> float:
    return float(np.floor(x / STRIKE_STEP + 0.5) * STRIKE_STEP)


def _series(g: pd.DataFrame, col: str, grid: pd.DatetimeIndex) -> np.ndarray:
    return g.set_index("ts")[col].astype(float).reindex(grid).ffill(limit=FFILL_S).to_numpy()


def read_flow(path: Path, day: str) -> pd.DataFrame:
    cols = ["ts", "token", "kind", "strike", "expiry", "ltp", "best_bid", "best_ask", "bid_qty1", "ask_qty1",
            "bid_qty5", "ask_qty5", "volume"]
    raw = pd.read_csv(path, usecols=lambda c: c in cols, dtype={"token": str, "kind": str, "expiry": str})
    raw = raw[raw["kind"].isin(KINDS)].copy()                    # FUT and VIX rows dropped before anything else
    raw["ts"] = pd.to_datetime(raw["ts"])
    grid = ol.second_grid(day)
    raw = raw[(raw["ts"] >= grid[0]) & (raw["ts"] <= grid[-1])]
    return raw.sort_values(["token", "ts"]).drop_duplicates(["token", "ts"], keep="last")


def build_rows(raw: pd.DataFrame, day: str) -> pd.DataFrame:
    """Rows every 5 s (09:30-15:00): the 18 features, the index move from t+5 to t+5+h, and the executable ATM CE / PE
    nets (ask at t+5, bid at t+5+h, full charges, 1 lot) for each horizon."""
    grid = ol.second_grid(day)
    n = len(grid)
    idx = raw[raw["kind"] == "IDX"]
    ix = _series(idx, "ltp", grid) if len(idx) else np.full(n, np.nan)
    opts = raw[raw["kind"].isin(["CE", "PE"])]
    exps = sorted(str(e) for e in opts["expiry"].dropna().unique() if str(e) >= day)
    expiry = exps[0] if exps else None
    book: Dict[Tuple[float, str], Dict] = {}
    for (k, side), g in opts[opts["expiry"] == expiry].groupby(["strike", "kind"]):
        bid, ask = _series(g, "best_bid", grid), _series(g, "best_ask", grid)
        bad = ~((bid > 0) & (ask >= bid))
        bid[bad], ask[bad] = np.nan, np.nan
        qb, qa = _series(g, "bid_qty1", grid), _series(g, "ask_qty1", grid)
        q5b, q5a = _series(g, "bid_qty5", grid), _series(g, "ask_qty5", grid)
        ltp, vol = _series(g, "ltp", grid), _series(g, "volume", grid)
        dv = np.r_[0.0, np.clip(np.nan_to_num(np.diff(vol)), 0, None)]
        pb, pa = np.r_[np.nan, bid[:-1]], np.r_[np.nan, ask[:-1]]
        with np.errstate(invalid="ignore"):
            sv = dv * np.where(ltp >= pa, 1, np.where(ltp <= pb, -1, 0))
            dep = (qb + q5b - qa - q5a) / (qb + q5b + qa + q5a)
        book[(float(k), str(side))] = {"bid": bid, "ask": ask, "mid": (bid + ask) / 2, "ofi": ofi(bid, ask, qb, qa),
                                       "sv": np.nan_to_num(sv), "dep": dep,
                                       "depth": float(np.nanmedian(qb + qa)) if np.isfinite(qb + qa).any() else 0.0}
    smid, sofi = [], []
    for _, g in raw[raw["kind"] == "EQ"].groupby("token"):
        b, a = _series(g, "best_bid", grid), _series(g, "best_ask", grid)
        with np.errstate(invalid="ignore", divide="ignore"):
            smid.append(np.log((b + a) / 2))
        qb, qa = _series(g, "bid_qty1", grid), _series(g, "ask_qty1", grid)
        sofi.append(ofi(b, a, qb, qa) / (np.nanmedian(qb + qa) + 1 if np.isfinite(qb + qa).any() else 1))
    smid_a = np.vstack(smid) if smid else np.full((1, n), np.nan)
    sofi_a = np.vstack(sofi) if sofi else np.full((1, n), np.nan)
    rows = []
    for i in range(FIRST_I, LAST_I + 1, STEP):
        S = ix[i]
        if not np.isfinite(S):
            continue
        K = nearest_strike(S)
        ce, pe = book.get((K, "CE")), book.get((K, "PE"))
        if ce is None or pe is None or not (np.isfinite(ce["mid"][i]) and np.isfinite(pe["mid"][i])):
            continue
        dsum = ce["depth"] + pe["depth"] + 1.0
        r = {"day": day, "i": i, "S": float(S), "expiry_day": expiry == day}
        for w in WINDOWS:
            r[f"idx_ret{w}"] = float(S - ix[i - w])
            with np.errstate(invalid="ignore"):
                r[f"stk_ret{w}"] = float(np.nanmean(smid_a[:, i] - smid_a[:, i - w]) * 1e4) \
                    if np.isfinite(smid_a[:, i] - smid_a[:, i - w]).any() else np.nan
            r[f"ofi_opt{w}"] = (wsum(ce["ofi"], i, w) - wsum(pe["ofi"], i, w)) / dsum
            r[f"sv_opt{w}"] = (wsum(ce["sv"], i, w) - wsum(pe["sv"], i, w)) / dsum
            r[f"ofi_stk{w}"] = float(np.nansum(sofi_a[:, i - w + 1:i + 1]))
        r["lead"] = float(K + ce["mid"][i] - pe["mid"][i] - S)
        r["lead_chg5"] = float(r["lead"] - (K + ce["mid"][i - 5] - pe["mid"][i - 5] - ix[i - 5]))
        r["dep_opt"] = float(ce["dep"][i] - pe["dep"][i])
        a = i + LAG
        for h in HORIZONS:
            b = a + h
            r[f"y{h}"] = float(ix[b] - ix[a]) if b < n else np.nan
            for side, bk in (("ce", ce), ("pe", pe)):
                buy, sell = (bk["ask"][a], bk["bid"][b]) if b < n else (np.nan, np.nan)
                r[f"{side}{h}"] = (float(sell - buy - float(ol.charges_per_unit(buy, sell)))
                                   if np.isfinite(buy) and np.isfinite(sell) else np.nan)
        rows.append(r)
    return pd.DataFrame(rows)


def session_rows(day: str, flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR) -> pd.DataFrame:
    cache = Path(out_dir) / f"{day}.pkl"
    src = Path(flow_dir) / f"{day}.csv.gz"
    if cache.exists() and cache.stat().st_mtime >= src.stat().st_mtime:
        obj = pd.read_pickle(cache)
        if obj.get("version") == TABLE_VERSION:
            return obj["rows"]
    rows = build_rows(read_flow(src, day), day)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "rows": rows}, cache)
    return rows


# ─── model, cells and evidence (pure) ───────────────────────────────────────────────────────────────────────────
def fit(train: pd.DataFrame, h: int) -> Dict:
    d = train.dropna(subset=[f"y{h}"])
    X = d[FEATURES]
    mu, sd = X.mean(), X.std().replace(0, 1).fillna(1)
    Z = ((X - mu) / sd).fillna(0).clip(-5, 5).to_numpy()
    y = d[f"y{h}"].to_numpy(float)
    ys = y.std() if y.std() > 0 else 1.0
    beta = np.linalg.solve(Z.T @ Z + ALPHA * np.eye(Z.shape[1]), Z.T @ (y / ys))
    m = {"mu": mu, "sd": sd, "beta": beta}
    p_in = predict(m, d)
    m["move_edges"] = quintile_edges(d["idx_ret30"].abs().to_numpy(float))
    m["pred_edges"] = quintile_edges(np.abs(p_in))
    return m


def predict(m: Dict, rows: pd.DataFrame) -> np.ndarray:
    Z = ((rows[FEATURES] - m["mu"]) / m["sd"]).fillna(0).clip(-5, 5).to_numpy()
    return Z @ m["beta"]


def quintile_edges(v: np.ndarray) -> np.ndarray:
    v = v[np.isfinite(v)]
    return np.quantile(v, [0.2, 0.4, 0.6, 0.8]) if len(v) else np.zeros(N_Q - 1)


def cell_of(v: np.ndarray, edges: np.ndarray) -> np.ndarray:
    return np.searchsorted(edges, np.nan_to_num(np.asarray(v, float)), side="right")


def model_net(rows: pd.DataFrame, pred: np.ndarray, h: int) -> np.ndarray:
    """Net per unit of the side the prediction picks (CE if > 0, PE if < 0; NaN if exactly 0)."""
    ce, pe = rows[f"ce{h}"].to_numpy(float), rows[f"pe{h}"].to_numpy(float)
    return np.where(pred > 0, ce, np.where(pred < 0, pe, np.nan))


def boot_quantiles(days: np.ndarray, vals: np.ndarray, qs: Sequence[float], n_boot: int = N_BOOT,
                   seed: int = SEED) -> List[Optional[float]]:
    """Quantiles of the row-weighted mean, resampling whole days with replacement."""
    vals = np.asarray(vals, float)
    ok = np.isfinite(vals)
    days, vals = np.asarray(days)[ok], vals[ok]
    if not len(vals):
        return [None] * len(qs)
    _, inv = np.unique(days, return_inverse=True)
    sums, cnts = np.bincount(inv, weights=vals), np.bincount(inv).astype(float)
    idx = np.random.default_rng(seed).integers(0, len(sums), size=(n_boot, len(sums)))
    means = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    return [float(v) for v in np.quantile(means, list(qs))]


def open_cells(evidence: pd.DataFrame, n_boot: int = N_BOOT) -> Dict[Tuple[int, int, int], float]:
    """(h, move cell, prediction cell) -> lower bound, for every cell that passes the opening rule."""
    out: Dict[Tuple[int, int, int], float] = {}
    if not len(evidence):
        return out
    ev = evidence[np.isfinite(evidence["net"].to_numpy(float))]
    for key, g in ev.groupby(["h", "mc", "pc"]):
        if len(g) < MIN_ROWS or g["day"].nunique() < MIN_DAYS:
            continue
        lb = boot_quantiles(g["day"].to_numpy(), g["net"].to_numpy(float), (LB_Q,), n_boot)[0]
        if lb is not None and lb > 0:
            out[(int(key[0]), int(key[1]), int(key[2]))] = float(lb)
    return out


def gate_day(rows: pd.DataFrame, models: Dict[int, Dict], opened: Dict[Tuple[int, int, int], float]
             ) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Run the gate through one day. Returns (decisions, the day's evidence rows for later days)."""
    rows = rows.sort_values("i").reset_index(drop=True)
    per_h = {}
    ev_parts = []
    for h, m in models.items():
        p = predict(m, rows)
        mc = cell_of(rows["idx_ret30"].abs().to_numpy(float), m["move_edges"])
        pc = cell_of(np.abs(p), m["pred_edges"])
        net = model_net(rows, p, h)
        per_h[h] = (p, mc, pc, net)
        ev_parts.append(pd.DataFrame({"day": rows["day"], "h": h, "mc": mc, "pc": pc, "net": net}))
    dec = []
    next_ok = -1
    for j, i in enumerate(rows["i"].to_numpy()):
        if i < next_ok:
            dec.append({"i": int(i), "decision": "IN_TRADE"})
            continue
        best = None
        for h, (p, mc, pc, net) in per_h.items():
            lb = opened.get((h, int(mc[j]), int(pc[j])))
            if lb is not None and p[j] != 0 and (best is None or lb > best[1]):
                best = (h, lb)
        rec = {"i": int(i), **{f"cf{h}": float(per_h[h][3][j]) for h in per_h}}
        if best is None:
            dec.append({**rec, "decision": "NO_TRADE"})
        else:
            h = best[0]
            dec.append({**rec, "decision": "TRADE", "h": h, "side": "CE" if per_h[h][0][j] > 0 else "PE",
                        "net": float(per_h[h][3][j]), "lb": best[1]})
            next_ok = int(i) + LAG + h
    D = pd.DataFrame(dec)
    D.insert(0, "day", rows["day"].iloc[0] if len(rows) else None)
    D["expiry_day"] = bool(rows["expiry_day"].iloc[0]) if len(rows) else False
    return D, pd.concat(ev_parts, ignore_index=True)


def walk(days: Sequence[str], tables: Dict[str, pd.DataFrame], n_boot: int = N_BOOT) -> Tuple[pd.DataFrame, Dict]:
    evidence: List[pd.DataFrame] = []
    decisions, per_day = [], {}
    for k in range(FIRST_TEST, len(days)):
        train = pd.concat([tables[d] for d in days[:k]], ignore_index=True)
        models = {h: fit(train, h) for h in HORIZONS}
        opened = open_cells(pd.concat(evidence, ignore_index=True) if evidence else pd.DataFrame(), n_boot)
        D, ev = gate_day(tables[days[k]], models, opened)
        decisions.append(D)
        per_day[days[k]] = {"open_cells": len(opened), "trades": int((D["decision"] == "TRADE").sum()),
                            "no_trade_rows": int((D["decision"] == "NO_TRADE").sum())}
        evidence.append(ev)
    return (pd.concat(decisions, ignore_index=True) if decisions else pd.DataFrame()), per_day


def summarise(D: pd.DataFrame, n_boot: int = N_BOOT) -> Dict:
    T = D[D["decision"] == "TRADE"] if len(D) else D
    N = D[D["decision"] == "NO_TRADE"] if len(D) else D
    out: Dict = {"trades": int(len(T)), "no_trade_rows": int(len(N))}
    if len(T):
        lo5 = boot_quantiles(T["day"].to_numpy(), T["net"].to_numpy(float), (0.05,), n_boot)[0]
        out.update({"trade_mean_net": float(T["net"].mean()), "trade_hit": float((T["net"] > 0).mean()),
                    "trade_boot_5pct": lo5,
                    "trades_by_h": {int(h): {"n": int(len(g)), "mean_net": float(g["net"].mean())}
                                    for h, g in T.groupby("h")}})
    cf = {}
    for h in HORIZONS:
        c = f"cf{h}"
        if not len(N) or c not in N:
            continue
        v = N[c].to_numpy(float)
        ok = np.isfinite(v)
        lo, hi = boot_quantiles(N["day"].to_numpy()[ok], v[ok], (0.05, 0.95), n_boot)
        cf[h] = {"n": int(ok.sum()), "mean_net": float(v[ok].mean()) if ok.any() else None,
                 "boot_5pct": lo, "boot_95pct": hi, "share_positive": float((v[ok] > 0).mean()) if ok.any() else None}
    out["no_trade_counterfactual"] = cf
    out["by_expiry"] = {k: {"rows": int(len(g)), "trades": int((g["decision"] == "TRADE").sum()),
                            "cf60_mean": float(g.loc[g["decision"] == "NO_TRADE", "cf60"].mean())
                            if (g["decision"] == "NO_TRADE").any() else None}
                        for k, g in D.groupby(D["expiry_day"].map({True: "expiry", False: "other"}))} if len(D) else {}
    return out


def verdict(s: Dict) -> str:
    def pos(v):
        return v is not None and np.isfinite(v) and v > 0

    if s["trades"] >= MIN_TRADES and pos(s.get("trade_mean_net")) and pos(s.get("trade_boot_5pct")):
        return "EDGE_FOUND"
    cf = s["no_trade_counterfactual"]
    reliable = all(h in cf and cf[h]["boot_95pct"] is not None and cf[h]["boot_95pct"] < 0 for h in (60, 300))
    return "NO_TRADE_CONFIRMED" if reliable else "INCONCLUSIVE"


# ─── guards and commands ────────────────────────────────────────────────────────────────────────────────────────
def fingerprint_files(models_dir: Path = MODELS_DIR) -> List[Path]:
    m = Path(models_dir)
    own = (m / REPORT_DIR.name).resolve()
    return [p for p in sorted(m.glob("*")) + sorted(m.glob("*/*")) if p.is_file() and p.parent.resolve() != own]


def fingerprints(paths: Sequence[Path]) -> Dict[str, Optional[str]]:
    return {str(p): (hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None) for p in paths}


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def recorder_days(flow_dir: Path = FLOW_DIR, last_day: Optional[str] = None) -> List[str]:
    ds = sorted(p.name[:10] for p in Path(flow_dir).glob("*.csv.gz"))
    return [d for d in ds if last_day is None or d <= last_day]


def run(report: Path, days: Sequence[str], flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR, n_boot: int = N_BOOT,
        files: Optional[Sequence[Path]] = None, once: bool = True) -> Dict:
    report = Path(report)
    if once and report.exists():
        raise FileExistsError(f"{report} exists: Part AL's walk-forward runs once")
    files = fingerprint_files() if files is None else list(files)
    before = fingerprints(files)
    started = datetime.now()
    tables = {d: session_rows(d, flow_dir, out_dir) for d in days}
    days = [d for d in days if len(tables[d])]
    D, per_day = walk(days, tables, n_boot)
    s = summarise(D, n_boot)
    rep = {"protocol": PROTOCOL, "generated_at": started.isoformat(timespec="seconds"), "sessions": list(days),
           "train_only": list(days[:FIRST_TEST]), "test_sessions": list(days[FIRST_TEST:]),
           "rule": {"lag_s": LAG, "horizons": list(HORIZONS), "lots": 1, "min_rows": MIN_ROWS, "min_days": MIN_DAYS,
                    "lower_bound_q": LB_Q},
           "verdict": verdict(s), **s, "per_day": per_day,
           "trade_list": D[D["decision"] == "TRADE"].to_dict("records") if len(D) else []}
    after = fingerprints(files)
    rep.update({"seconds": round((datetime.now() - started).total_seconds(), 1),
                "fingerprints_unchanged": before == after,
                "fingerprints_changed": [k for k in before if before[k] != after.get(k)]})
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(ol._clean(rep), indent=2), encoding="utf-8")
    return rep


def print_summary(rep: Dict) -> None:
    print(f"Part AL verdict: {rep['verdict']}")
    print(f"Sessions {len(rep['sessions'])} (train only {rep['train_only']}); test {len(rep['test_sessions'])}")
    print(f"TRADEs {rep['trades']}, mean net {rep.get('trade_mean_net')}, hit {rep.get('trade_hit')}, "
          f"5% point {rep.get('trade_boot_5pct')}, by h {rep.get('trades_by_h')}")
    print(f"NO-TRADE rows {rep['no_trade_rows']}; counterfactual: {json.dumps(ol._clean(rep['no_trade_counterfactual']))}")
    print(f"By expiry: {json.dumps(ol._clean(rep['by_expiry']))}")
    print(f"Per day: {json.dumps(ol._clean(rep['per_day']))}")
    print("Fingerprints unchanged:", rep["fingerprints_unchanged"])


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd in ("walkforward", "forward") and _market_hours(datetime.now()):
        print("Refused: Part AL reads every recorded session; run it after 15:45 on weekdays.")
        return 2
    if cmd == "walkforward":
        try:
            print_summary(run(REPORT, recorder_days(last_day=WALKFORWARD_LAST_DAY)))
        except FileExistsError as exc:
            print(f"Refused: {exc}")
            return 3
        return 0
    if cmd == "forward":
        print_summary(run(RUNNING, recorder_days(), once=False))
        return 0
    if cmd == "status":
        for p in (REPORT, RUNNING):
            if p.exists():
                print(f"--- {p.name}")
                print_summary(json.loads(p.read_text(encoding="utf-8")))
        if not REPORT.exists():
            print("Not run yet. After 15:45: python -m ml_pipeline.trade_gate walkforward")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
