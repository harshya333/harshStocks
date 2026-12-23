"""
Part AQ — early confirmation entry (research only). Pre-registered in docs/SCALP_RESEARCH.md "Part AQ" (10 Dec 2026,
85074ce), committed BEFORE this code; every number below is fixed by it. One run. Nothing imports this script.

Question: if we wait 1 or 2 minutes for a move to "confirm" (point-in-time triggers on Angel 1-minute index candles)
and then buy the nearest ATM CE (up) or PE (down), is there still enough move left to make money after real prices
and all charges, with holds of 2-20 minutes? P1 (3 minutes, 2 x ATR) is the reference.

Reads (read-only):
  db/custom.db 1-minute NIFTY candles (scalp_research.load_index)
  data/breeze_1s/<day>/CE_*/PE_* for DEVELOPMENT days <= 2026-08-31 only (FUT files never read; the reserved days
      1 Sep - 24 Nov 2026 are never read)
  data/flow_1s/<day>.csv.gz for recorder days 25 Nov - 9 Dec 2026 (outcome_ledger.read_session: FUT/EQ/VIX dropped)
Writes: ml_pipeline/research/part_aq_analysis/result.json (and dry_check.json with --dry). No signal, no order.

Run from the project root, after 15:45 or before 09:00 on weekdays:
  python -m ml_pipeline.research.part_aq_analysis.early_confirm --dry   # counts only: no outcome, net or hit
  python -m ml_pipeline.research.part_aq_analysis.early_confirm         # the single run
"""
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from ml_pipeline import history_bench as hb
from ml_pipeline import outcome_ledger as ol
from ml_pipeline import scalp_research as sr
from ml_pipeline.orderflow_features import FLOW_DIR, charges_per_unit

HERE = Path(__file__).resolve().parent
RESULT = HERE / "result.json"
DRY = HERE / "dry_check.json"
PROTOCOL = "docs/SCALP_RESEARCH.md Part AQ (85074ce)"

# ── fixed by the pre-registration ──
DEV_LAST = "2026-08-31"                 # index development split and the last Breeze day read
VAL_FIRST, VAL_LAST = "2026-09-01", "2026-12-09"
RESERVED = ("2026-09-01", "2026-11-24")  # Breeze days never read
REC_FIRST, REC_LAST = "2026-11-25", "2026-12-09"
CELLS = (("k1_m1.0", 1, 1.0), ("k1_m1.5", 1, 1.5), ("k1_m2.0", 1, 2.0),
         ("k2_m1.0", 2, 1.0), ("k2_m1.5", 2, 1.5), ("k2_m2.0", 2, 2.0),
         ("P1", 3, 2.0))
WINDOW = ("09:30", "14:40")
FRESH = 5                               # no trigger of the same cell in bars i-5 .. i-1
HS = (2, 5, 10, 20)                     # minutes
EXC = 20                                # bars for the favourable / adverse excursion
ENTRY_DELAY_S = 5
TARGET_RS, STOP_RS = 20.0, 7.5          # FLEX (Part AO's exits) ...
FLEX_S = 1200                           # ... with a 20-minute time stop
BEST_FROM_S, BEST_TO_S = 120, 1200      # BEST: highest bid 2-20 minutes after entry (upper bound, not tradable)
EXITS = ("H2", "H5", "H10", "H20", "FLEX")
N_COMBOS = len(CELLS) * len(EXITS)      # 35
ALPHA = 0.025 / N_COMBOS                # 0.07 %
N_BOOT, SEED = 20000, 7
MIN_TRADES = 100


# ─── signals (point-in-time) ────────────────────────────────────────────────────────────────────────────────────
def trig(c: np.ndarray, atr: np.ndarray, e9: np.ndarray, e21: np.ndarray, i: int, k: int, m: float) -> int:
    """+1 / -1 / 0. P1's rule with k and m changed; uses bars <= i only."""
    if i < k or not np.isfinite(atr[i]) or atr[i] <= 0:
        return 0
    r = c[i] - c[i - k]
    if abs(r) < m * atr[i]:
        return 0
    up = r > 0
    if (e9[i] > e21[i]) != up:
        return 0
    return 1 if up else -1


def day_events(g: pd.DataFrame, k: int, m: float) -> List[Tuple[int, int]]:
    hm = g.index.strftime("%H:%M")
    c, atr = g["close"].to_numpy(float), g["atr"].to_numpy(float)
    e9, e21 = g["ema9"].to_numpy(float), g["ema21"].to_numpy(float)
    s = np.array([trig(c, atr, e9, e21, i, k, m) for i in range(len(g))])
    out = []
    for i in np.flatnonzero(s):
        if not (WINDOW[0] <= hm[i] <= WINDOW[1]):
            continue
        if np.any(s[max(0, i - FRESH):i] != 0):
            continue
        out.append((int(i), int(s[i])))
    return out


def index_outcomes(g: pd.DataFrame, i: int, sg: int) -> Dict:
    c, hi, lo = g["close"].to_numpy(float), g["high"].to_numpy(float), g["low"].to_numpy(float)
    r = {}
    for h in HS:
        r[f"f{h}"] = float((c[i + h] - c[i]) * sg) if i + h < len(c) else np.nan
    if i + EXC < len(c):
        H, L = hi[i + 1:i + EXC + 1].max(), lo[i + 1:i + EXC + 1].min()
        r["mfe"] = float(H - c[i]) if sg > 0 else float(c[i] - L)
        r["mae"] = float(c[i] - L) if sg > 0 else float(H - c[i])
    else:
        r["mfe"] = r["mae"] = np.nan
    return r


def became_burst(g: pd.DataFrame, i: int, sg: int) -> bool:
    """LOOK-AHEAD (illustration only): a same-side P1 trigger in bars i+1 or i+2."""
    c, atr = g["close"].to_numpy(float), g["atr"].to_numpy(float)
    e9, e21 = g["ema9"].to_numpy(float), g["ema21"].to_numpy(float)
    side = "CE" if sg > 0 else "PE"
    return any(j < len(c) and sr.r2_trigger(c, atr, e9, e21, None, None, j) == side for j in (i + 1, i + 2))


# ─── option trades (pure given a book) ──────────────────────────────────────────────────────────────────────────
def entry_second(bar_start: pd.Timestamp) -> int:
    t = bar_start + pd.Timedelta(seconds=60 + ENTRY_DELAY_S)
    return int((t - t.normalize() - pd.Timedelta(hours=9, minutes=15)).total_seconds())


def trade(o: Optional[Dict[str, np.ndarray]], e: int) -> Dict:
    """Nets per unit for every exit; status 'no_contract' / 'no_entry' / 'ok'."""
    nan = float("nan")
    out = {x: nan for x in EXITS + ("BEST",)}
    if o is None:
        out["status"] = "no_contract"
        return out
    ask_a, bid = o["ask"], o["bid"]
    ask = ask_a[e] if e < len(ask_a) else nan
    if not (np.isfinite(ask) and ask > 0):
        out["status"] = "no_entry"
        return out
    out["status"], out["ask"] = "ok", float(ask)
    for h in HS:
        st, _, _, net = ol.fill(o, e, e + 60 * h, stop=False)
        out[f"H{h}"] = net if st == "ok" else nan
    seg = bid[e + 1:e + FLEX_S + 1]
    with np.errstate(invalid="ignore"):
        hit_t = np.flatnonzero(seg >= ask + TARGET_RS)
        hit_s = np.flatnonzero((seg <= ask - STOP_RS) & (seg > 0))
    jt = hit_t[0] if len(hit_t) else None
    js = hit_s[0] if len(hit_s) else None
    if jt is not None and (js is None or jt < js):
        st, _, _, net = ol.fill(o, e, e + 1 + jt + 1, stop=False)
        out["flex_how"] = "target"
    elif js is not None:
        st, _, _, net = ol.fill(o, e, e + 1 + js + 1, stop=True)
        out["flex_how"] = "stop"
    else:
        st, _, _, net = ol.fill(o, e, e + FLEX_S, stop=False)
        out["flex_how"] = "time"
    out["FLEX"] = net if st == "ok" else nan
    best = bid[e + BEST_FROM_S:e + BEST_TO_S + 1]
    best = best[np.isfinite(best) & (best > 0)]
    if len(best):
        b = float(best.max())
        out["BEST"] = float(b - ask - float(charges_per_unit(ask, b)))
    return out


# ─── statistics ─────────────────────────────────────────────────────────────────────────────────────────────────
def boot_point(per_day: pd.DataFrame, q: float, n_boot: int = N_BOOT, seed: int = SEED) -> float:
    """Day bootstrap of the pooled mean net (sum / count), multinomial day weights; the q quantile."""
    S, n = per_day["s"].to_numpy(float), per_day["n"].to_numpy(float)
    if len(S) < 2 or n.sum() == 0:
        return float("nan")
    rng = np.random.default_rng(seed)
    W = rng.multinomial(len(S), np.full(len(S), 1.0 / len(S)), size=n_boot).astype(float)
    den = W @ n
    with np.errstate(invalid="ignore", divide="ignore"):
        means = np.where(den > 0, (W @ S) / den, np.nan)
    return float(np.nanquantile(means, q))


def net_stats(T: pd.DataFrame, col: str, days: List[str], gate: bool = False) -> Dict:
    x = T[["day", col]].dropna()
    r = {"trades": int(len(x))}
    if not len(x):
        return r
    v = x[col]
    r.update(mean=round(float(v.mean()), 3), median=round(float(v.median()), 3), win=round(float((v > 0).mean()), 3),
             days_pos=f"{int((x.groupby('day')[col].sum() > 0).sum())}/{x['day'].nunique()}")
    half = sorted(days)[:(len(days) + 1) // 2]
    a, b = x[x["day"].isin(half)][col], x[~x["day"].isin(half)][col]
    r["half1"] = round(float(a.mean()), 3) if len(a) else None
    r["half2"] = round(float(b.mean()), 3) if len(b) else None
    if gate:
        pd_ = x.groupby("day")[col].agg(s="sum", n="size").reindex(sorted(days)).fillna(0.0)
        r["boot_point"] = round(boot_point(pd_, ALPHA), 3)
        r["candidate"] = bool(r["trades"] >= MIN_TRADES and r["mean"] > 0 and r["boot_point"] > 0
                              and r["half1"] is not None and r["half1"] > 0
                              and r["half2"] is not None and r["half2"] > 0)
    return r


def index_stats(E: pd.DataFrame, n_days: int) -> Dict:
    r = {"events": int(len(E)), "per_day": round(len(E) / max(n_days, 1), 2)}
    if not len(E):
        return r
    for h in HS:
        x = E[f"f{h}"].dropna()
        r[f"{h}m"] = {"continue": round(float((x > 0).mean()), 3), "mean_pts": round(float(x.mean()), 2),
                      "median_pts": round(float(x.median()), 2)}
    r["mfe20_median"] = round(float(E["mfe"].median()), 2)
    r["mae20_median"] = round(float(E["mae"].median()), 2)
    r["move_at_entry_median"] = round(float(E["move"].median()), 2)
    return r


# ─── data ───────────────────────────────────────────────────────────────────────────────────────────────────────
class BreezeDay:
    """Lazy CE/PE books of one development day's nearest weekly expiry (bar close -/+ Rs 0.15, as in Part AI)."""

    def __init__(self, day: str):
        assert day <= DEV_LAST and not (RESERVED[0] <= day <= RESERVED[1]), day
        self.day, self.dir = day, hb.BREEZE_DIR / day
        names = [p.name for p in self.dir.glob("*.csv.gz") if p.name.startswith(("CE_", "PE_"))]
        exps = sorted({n[:-7].split("_")[2] for n in names if n[:-7].split("_")[2] >= day})
        self.expiry = exps[0] if exps else None
        self.names, self.cache = set(names), {}

    def book(self, K: float, side: str) -> Optional[Dict[str, np.ndarray]]:
        key = (K, side)
        if key not in self.cache:
            name = f"{side}_{int(K)}_{self.expiry}.csv.gz"
            o = None
            if self.expiry and name in self.names:
                x = hb.bar_series(pd.read_csv(self.dir / name, usecols=["datetime", "close"]), self.day)
                if len(x) == hb.grid_len(self.day):
                    o = {"bid": x - hb.HALF_SPREAD, "ask": x + hb.HALF_SPREAD}
            self.cache[key] = o
        return self.cache[key]


def guard(dry: bool) -> None:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        sys.exit("refused: weekday 09:00-15:45 (heavy research runs only outside market hours)")
    if not dry and RESULT.exists():
        sys.exit("refused: result.json exists (Part AQ runs once)")


def main(argv: List[str]) -> int:
    dry = "--dry" in argv
    guard(dry)
    idx = {str(d): g for d, g in sr.load_index().items()}
    dev_days = sorted(d for d in idx if d <= DEV_LAST)
    val_days = sorted(d for d in idx if VAL_FIRST <= d <= VAL_LAST)
    bz_days = [d for d in hb.breeze_days(last_day=DEV_LAST) if d in idx]
    assert all(d <= DEV_LAST for d in bz_days)
    rec_days = sorted(d for d in (p.name[:10] for p in FLOW_DIR.glob("*.csv.gz")) if REC_FIRST <= d <= REC_LAST and d in idx)
    print(f"index dev {len(dev_days)} ({dev_days[0]}..{dev_days[-1]}), val {len(val_days)} ({val_days[0]}..{val_days[-1]}); "
          f"Breeze dev {len(bz_days)} ({bz_days[0]}..{bz_days[-1]}); recorder {len(rec_days)}", flush=True)

    # P1 cell must equal the live trigger
    g0 = idx[dev_days[-1]]
    c, atr, e9, e21 = (g0[k].to_numpy(float) for k in ("close", "atr", "ema9", "ema21"))
    for i in range(len(g0)):
        a = trig(c, atr, e9, e21, i, 3, 2.0)
        b = sr.r2_trigger(c, atr, e9, e21, None, None, i)
        assert a == (0 if b is None else (1 if b == "CE" else -1)), i

    # events (all index days used by any part)
    rows = []
    for d in sorted(set(dev_days) | set(val_days)):
        g = idx[d]
        c = g["close"].to_numpy(float)
        for name, k, m in CELLS:
            for i, sg in day_events(g, k, m):
                r = {"day": d, "cell": name, "i": i, "sg": sg, "bar": g.index[i], "K": float(np.floor(c[i] / 50 + 0.5) * 50),
                     "move": float((c[i] - c[i - k]) * sg)}
                if not dry:
                    r.update(index_outcomes(g, i, sg))
                    if name in ("k1_m1.0", "k2_m1.0"):
                        r["became_burst"] = became_burst(g, i, sg)
                rows.append(r)
    E = pd.DataFrame(rows)
    E["split"] = np.where(E["day"] <= DEV_LAST, "dev", "val")

    # option trades
    def run_options(days: List[str], loader) -> pd.DataFrame:
        out = []
        for d in days:
            ev = E[E["day"] == d]
            if not len(ev):
                continue
            src = loader(d)
            for _, r in ev.iterrows():
                side = "CE" if r["sg"] > 0 else "PE"
                o = src(r["K"], side)
                e = entry_second(r["bar"])
                if dry:
                    ok = o is not None and np.isfinite(o["ask"][e]) and o["ask"][e] > 0
                    t = {"status": "ok" if ok else ("no_contract" if o is None else "no_entry")}
                else:
                    t = trade(o, e)
                out.append({"day": d, "cell": r["cell"], "i": r["i"], "sg": r["sg"], **t})
            print("  ", d, len(ev), flush=True)
        return pd.DataFrame(out)

    def bz_loader(d):
        return BreezeDay(d).book

    def rec_loader(d):
        ix, book, expiry = ol.read_session(FLOW_DIR / f"{d}.csv.gz", d)
        return lambda K, side: book.get((K, side))

    print("Breeze development options", flush=True)
    TB = run_options(bz_days, bz_loader)
    print("recorder options", flush=True)
    TR = run_options(rec_days, rec_loader)

    res: Dict = {"protocol": PROTOCOL, "run_at": datetime.now().isoformat(timespec="seconds"), "dry": dry,
                 "days": {"index_dev": len(dev_days), "index_val": len(val_days), "breeze_dev": len(bz_days),
                          "breeze_first": bz_days[0], "breeze_last": bz_days[-1], "recorder": rec_days}}
    cov = {}
    for lab, T in (("breeze_dev", TB), ("recorder", TR)):
        cov[lab] = {c: T[T["cell"] == c]["status"].value_counts().to_dict() for c, _, _ in CELLS} if len(T) else {}
    res["coverage"] = cov
    res["events"] = {c: {s: int(((E["cell"] == c) & (E["split"] == s)).sum()) for s in ("dev", "val")} for c, _, _ in CELLS}
    if dry:
        DRY.write_text(json.dumps(res, indent=1, default=str))
        print(json.dumps(res, indent=1, default=str))
        return 0

    # index (questions 1, 2, 5)
    res["index"] = {}
    for c, _, _ in CELLS:
        res["index"][c] = {s: index_stats(E[(E["cell"] == c) & (E["split"] == s)], len(dev_days if s == "dev" else val_days))
                           for s in ("dev", "val")}
    res["lookahead_illustration"] = {}
    for c in ("k1_m1.0", "k2_m1.0"):
        x = E[(E["cell"] == c) & (E["split"] == "dev")]
        res["lookahead_illustration"][c] = {
            "became_burst_share": round(float(x["became_burst"].mean()), 3),
            "became_burst": index_stats(x[x["became_burst"] == True], len(dev_days)),
            "did_not": index_stats(x[x["became_burst"] == False], len(dev_days))}

    # options (questions 3, 4, 5, 6) and the gate
    res["options"] = {"breeze_dev": {}, "recorder": {}}
    cands = []
    for c, _, _ in CELLS:
        tb, tr = TB[TB["cell"] == c], TR[TR["cell"] == c]
        res["options"]["breeze_dev"][c] = {x: net_stats(tb, x, bz_days, gate=(x != "BEST")) for x in EXITS + ("BEST",)}
        res["options"]["recorder"][c] = {x: net_stats(tr, x, rec_days) for x in EXITS + ("BEST",)}
        if "flex_how" in tb:
            res["options"]["breeze_dev"][c]["flex_how"] = tb["flex_how"].value_counts().to_dict()
        if "ask" in tb:
            res["options"]["breeze_dev"][c]["entry_ask_median"] = round(float(tb["ask"].median()), 2)
        for x in EXITS:
            if res["options"]["breeze_dev"][c][x].get("candidate"):
                cands.append(f"{c}/{x}")
    res["candidates"] = cands
    res["verdict"] = "CANDIDATE" if cands else "NO_EDGE"
    RESULT.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: res[k] for k in ("days", "events", "candidates", "verdict")}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
