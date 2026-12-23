"""
Part BM — expiry-day close momentum, BUY side (pre-registered in SCALP_RESEARCH "Part BM" before any holdout data was
downloaded). Research only. Mechanism: option sellers are short gamma and hedge in the direction of the move, most of
all on expiry day, so the day's move tends to continue into the close (Baltussen, Da, Lammers and Martens 2021, JFE;
Gao, Han, Li and Zhou 2018, JFE; an India-specific study of the same effect).

Rule (fixed): on a NIFTY option expiry day, at 15:00 compare the index with the day's open (first 1-minute bar).
  Up -> buy the ATM CE, down -> buy the ATM PE (K = nearest 50 to the index at 15:00) of the NEXT weekly expiry.
  Entry = first 1-s close in 15:00:00-15:00:30 + Rs 0.25; exit = last 1-s close in 15:24:30-15:25:00 - Rs 0.25.
  Dated charges (costs.py) for 65 units; result in Rs per 65 units. The expiring (0-DTE) contract is reported only.
Holdout (one run): the 47 expiry days 11 Jul 2024 - 29 May 2025 (never used in this project), fetched from free
  Breeze: one NIFTY 1-minute index call + 1-second 15:00-15:25 for CE/PE at K of both contracts (about 9 calls a day).
PASS: index-direction hit >= 0.55; mean net > 0; bootstrap (2000, seed 7) one-sided 10 % point > 0 (n ~ 47, stated in
  advance); mean net > 0 with Rs 0.75 fills. A PASS means "worth a paper forward test", not proof.
CLI: python -m ml_pipeline.research.expiry_momentum.close_momentum fetch | evaluate
"""
import gzip, json, logging, sqlite3, sys
from datetime import date
from pathlib import Path
import numpy as np, pandas as pd
from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT

HERE = Path(__file__).resolve().parent
DB = PROJECT_ROOT / "db" / "custom.db"
BM_DIR = PROJECT_ROOT / "data" / "breeze_bm"          # kept apart from data/breeze_1s (whole-day folders)
REPORT = HERE / "part_bm_holdout_report.json"
HOLD = ("2024-07-08", "2025-05-30")
FILL, FILL_HI, Q = 0.25, 0.75, 65
logger = logging.getLogger(__name__)


def holdout_days():
    """[(day, next_weekly_expiry)] for every NIFTY option expiry date in HOLD that is itself a trading day."""
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    days = {r[0] for r in c.execute("SELECT DISTINCT date FROM option_eod WHERE date BETWEEN ? AND ?", HOLD)}
    out = []
    for (e,) in c.execute("SELECT DISTINCT expiry FROM option_eod WHERE optionType IN ('CE','PE') AND expiry BETWEEN ? AND ? "
                          "ORDER BY expiry", HOLD).fetchall():
        if e not in days:
            continue
        nxt = c.execute("SELECT MIN(expiry) FROM option_eod WHERE date = ? AND expiry > ? AND optionType IN ('CE','PE')",
                        (e, e)).fetchone()[0]
        if nxt:
            out.append((e, nxt))
    c.close()
    return out


def _idx_path(day):
    from ml_pipeline import breeze_history as bh
    return bh.OUT_DIR / day / "IDX_1m.csv.gz"           # same cache the history download uses (no second call later)


def _save(df, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        df.to_csv(f, index=False)


def idx_levels(idx: pd.DataFrame):
    """(open, price at 15:00, price at 15:25) from 1-minute index bars, or None."""
    t = idx["datetime"].astype(str).str[11:16]
    o = idx.loc[t == "09:15", "open"]; a = idx.loc[t == "14:59", "close"]; b = idx.loc[t == "15:24", "close"]
    if o.empty or a.empty or b.empty:
        return None
    return float(o.iloc[0]), float(a.iloc[0]), float(b.iloc[0])


def fetch():
    from ml_pipeline import breeze_history as bh
    b = bh.connect()
    stats = {"days": 0, "files": 0, "empty": 0, "stopped": None}
    for day, nxt in holdout_days():
        d = date.fromisoformat(day)
        p = _idx_path(day)
        if not p.exists():
            df, st = bh.fetch(b, {"name": "IDX", "exch": "NSE", "product": "cash"}, d, "09:15:00", "15:30:00", "1minute")
            if df is None:
                stats["stopped"] = f"{day} IDX: {st}"; break
            if df.empty:
                stats["empty"] += 1; continue
            _save(df, p)
        lv = idx_levels(pd.read_csv(p))
        if lv is None:
            stats["empty"] += 1; continue
        K = int(round(lv[1] / 50.0) * 50)
        for exp in (nxt, day):
            for right, s in (("call", "CE"), ("put", "PE")):
                out = BM_DIR / day / f"{s}_{K}_{exp}.csv.gz"
                if out.exists() or out.with_suffix(".empty").exists():
                    continue
                inst = {"name": out.name, "exch": "NFO", "product": "options", "expiry": date.fromisoformat(exp),
                        "right": right, "strike": K}
                parts = []
                for t0, t1 in (("15:00:00", "15:16:39"), ("15:16:40", "15:25:00")):
                    df, st = bh.fetch(b, inst, d, t0, t1, "1second")
                    if df is None:
                        stats["stopped"] = f"{day} {out.name}: {st}"; break
                    parts.append(df)
                if stats["stopped"]:
                    break
                df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
                if df.empty:
                    out.parent.mkdir(parents=True, exist_ok=True); out.with_suffix(".empty").write_text("EMPTY")
                    stats["empty"] += 1
                else:
                    _save(df, out); stats["files"] += 1
            if stats["stopped"]:
                break
        if stats["stopped"]:
            break
        stats["days"] += 1
    return stats


def leg_net(opt: pd.DataFrame, day: str, fill: float = FILL):
    """Rs per 65 units for a buy at 15:00 and a sale at 15:25 (rules in the module text), or NaN."""
    if opt is None or opt.empty:
        return np.nan
    t = opt["datetime"].astype(str).str[11:19]; px = pd.to_numeric(opt["close"], errors="coerce")
    a = px[(t >= "15:00:00") & (t <= "15:00:30")].dropna(); z = px[(t >= "15:24:30") & (t <= "15:25:00")].dropna()
    if a.empty or z.empty:
        return np.nan
    buy, sell = float(a.iloc[0]) + fill, max(float(z.iloc[-1]) - fill, 0.05)
    return (sell - buy - float(costs.charges_per_unit(buy, sell, day, Q))) * Q


def evaluate():
    assert not REPORT.exists(), "Part BM holdout already evaluated once"
    rows = []
    for day, nxt in holdout_days():
        p = _idx_path(day)
        lv = idx_levels(pd.read_csv(p)) if p.exists() else None
        if lv is None:
            rows.append({"day": day, "status": "NO_INDEX"}); continue
        o, a, z = lv; rest, last = a - o, z - a
        if rest == 0:
            rows.append({"day": day, "status": "FLAT"}); continue
        K = int(round(a / 50.0) * 50); s = "CE" if rest > 0 else "PE"
        rd = lambda e, fill=FILL: leg_net(pd.read_csv(f) if (f := BM_DIR / day / f"{s}_{K}_{e}.csv.gz").exists() else None, day, fill)
        rows.append({"day": day, "status": "OK", "side": s, "K": K, "rest": round(rest, 1), "last": round(last, 1),
                     "hit": bool(np.sign(rest) == np.sign(last)) if last != 0 else None,
                     "net_next": rd(nxt), "net_next_fill075": rd(nxt, FILL_HI), "net_0dte": rd(day)})
    R = pd.DataFrame(rows)
    T = R[R.status == "OK"]
    v = T["net_next"].dropna().to_numpy(float)
    rng = np.random.default_rng(7)
    boot10 = float(np.quantile(v[rng.integers(0, len(v), (2000, len(v)))].mean(1), 0.10)) if len(v) > 1 else float("nan")
    hits = T["hit"].dropna().astype(bool)
    z0 = T["net_0dte"].dropna()
    s = {"days": int(len(R)), "traded": int(len(T)), "priced": int(len(v)), "hit": float(hits.mean()) if len(hits) else None,
         "mean": float(v.mean()) if len(v) else None, "median": float(np.median(v)) if len(v) else None,
         "win": float((v > 0).mean()) if len(v) else None, "total": float(v.sum()), "worst": float(v.min()) if len(v) else None,
         "best": float(v.max()) if len(v) else None, "boot10": boot10,
         "mean_fill075": float(T["net_next_fill075"].dropna().mean()) if len(v) else None,
         "zero_dte_description": {"n": int(len(z0)), "mean": float(z0.mean()) if len(z0) else None,
                                  "win": float((z0 > 0).mean()) if len(z0) else None},
         "by_quarter": {k: round(float(x["net_next"].mean())) for k, x in T.assign(q=pd.PeriodIndex(T["day"], freq="Q").astype(str)).groupby("q")}}
    chk = {"hit>=0.55": (s["hit"] or 0) >= 0.55, "mean>0": (s["mean"] or -1) > 0, "boot10>0": boot10 > 0,
           "fill0.75>0": (s["mean_fill075"] or -1) > 0}
    rep = {"protocol": "SCALP_RESEARCH Part BM", "stats": s, "checks": chk, "verdict": "PASS" if all(chk.values()) else "FAIL",
           "skipped": R[R.status != "OK"][["day", "status"]].to_dict("records"),
           "trades": T.round(1).replace({np.nan: None}).to_dict("records")}
    REPORT.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch":
        print(json.dumps(fetch()))
    elif cmd == "evaluate":
        r = evaluate(); print(json.dumps({k: r[k] for k in ("stats", "checks", "verdict", "skipped")}, indent=1))
    else:
        print(__doc__)
