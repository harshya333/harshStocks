"""
Part BG — the app sells the nearest-expiry ATM straddle at the close and buys it back at the next open (research only).
Pre-registered in docs/SCALP_RESEARCH.md "Part BG" (42f39b2), committed BEFORE this code. Owner's goal, 14 Dec 2026:
"baba tu na application la profit denara banav".

Reads db/custom.db `option_eod` (NSE bhavcopy) read-only. Writes only data/research_part_bg/ and the two report files
beside this module (each once). No signal, no order; the live app is untouched.

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.research.short_straddle.overnight dev
  python -m ml_pipeline.research.short_straddle.overnight validate     # only after a dev pass
"""
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline import outcome_ledger as ol
from ml_pipeline.config import PROJECT_ROOT
from ml_pipeline.research.short_straddle.short_straddle import boot_low, drawdown, longest_losing

PROTOCOL = "docs/SCALP_RESEARCH.md Part BG (42f39b2)"
HERE = Path(__file__).resolve().parent
DB = PROJECT_ROOT / "db" / "custom.db"
OUT_DIR = PROJECT_ROOT / "data" / "research_part_bg"
DEV_REPORT = HERE / "part_bg_dev_report.json"
VAL_REPORT = HERE / "part_bg_validation_report.json"

# ── fixed by the pre-registration ──
DEV_FIRST, DEV_LAST = "2025-06-02", "2025-12-31"
VAL_FIRST = "2026-01-01"
SELL_COST, BUY_COST, BUY_COST_HI, CLOSE_COST = 0.25, 1.00, 2.00, 0.25
ALPHA = 0.025
DEV_MIN_MONTHS, VAL_MIN_MONTHS, VAL_MONTH_MIN_NIGHTS = 5, 7, 10


def load(db: Path = DB) -> pd.DataFrame:
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c:
        df = pd.read_sql_query("select date, expiry, strike, optionType as side, open, close, volume, underlying, lot "
                               "from option_eod", c)
    df["strike"] = df["strike"].astype(float)
    return df


def nights(df: pd.DataFrame, buy_cost: float = BUY_COST, to_close: bool = False) -> List[Dict]:
    dates = sorted(df["date"].unique())
    idx = df.set_index(["date", "expiry", "strike", "side"]).sort_index()
    out: List[Dict] = []
    for t, t1 in zip(dates[:-1], dates[1:]):
        D = df[df["date"] == t]
        exps = sorted(e for e in D["expiry"].unique() if e > t)
        und = pd.to_numeric(D["underlying"], errors="coerce").dropna()
        if not exps or und.empty:
            out.append({"t": t, "t1": t1, "ok": False, "why": "no expiry/underlying"}); continue
        exp, u = exps[0], float(und.iloc[0])
        K = float(round(u / 50.0) * 50)
        r = {"t": t, "t1": t1, "expiry": exp, "strike": K, "ok": True, "expiry_eve": exp == t1,
             "weekend": (pd.Timestamp(t1) - pd.Timestamp(t)).days > 1}
        net = 0.0
        for side in ("CE", "PE"):
            try:
                a, b = idx.loc[(t, exp, K, side)], idx.loc[(t1, exp, K, side)]
            except KeyError:
                r.update(ok=False, why=f"{side} {K:.0f} missing"); break
            a = a.iloc[0] if isinstance(a, pd.DataFrame) else a
            b = b.iloc[0] if isinstance(b, pd.DataFrame) else b
            c0 = float(a["close"]); px1 = float(b["close"] if to_close else b["open"])
            if not (c0 > 0 and px1 > 0 and float(b["volume"] or 0) > 0):
                r.update(ok=False, why=f"{side} zero price/volume"); break
            sale = c0 - SELL_COST
            buy = px1 + (CLOSE_COST if to_close else buy_cost)
            lot = int(a["lot"]) if pd.notna(a["lot"]) and a["lot"] else 65
            ch = float(costs.charges_per_unit(buy, sale, t, lot))
            net += sale - buy - ch
            r[f"{side.lower()}_sale"], r[f"{side.lower()}_buy"], r["lot"] = sale, buy, lot
        if r["ok"]:
            r["net_unit"], r["net_lot"] = net, net * r["lot"]
        out.append(r)
    return out


def summarise(rows: List[Dict], min_nights_month: int = 1) -> Dict:
    R = pd.DataFrame([r for r in rows if r.get("ok")])
    if R.empty:
        return {"nights": 0}
    R["month"] = R["t"].str[:7]
    months = {m: {"nights": int(len(g)), "mean_net_unit": float(g["net_unit"].mean())} for m, g in R.groupby("month")}
    big = {m: v for m, v in months.items() if v["nights"] >= min_nights_month}
    return {"nights": int(len(R)), "mean_net_unit": float(R["net_unit"].mean()), "mean_net_lot": float(R["net_lot"].mean()),
            "boot_low_2.5pct": boot_low(R["net_unit"], ALPHA), "months": months,
            "months_counted": len(big), "months_positive": int(sum(v["mean_net_unit"] > 0 for v in big.values())),
            "win_share": float((R["net_unit"] > 0).mean()), "worst_night_lot": float(R["net_lot"].min()),
            "best_night_lot": float(R["net_lot"].max()), "max_drawdown_lot": drawdown(R["net_lot"]),
            "longest_losing_nights": longest_losing(R["net_unit"])}


def _subset(rows, key, val):
    return summarise([r for r in rows if r.get("ok") and r.get(key) == val]).get("mean_net_unit")


def _evaluate(df: pd.DataFrame, first: str, last: Optional[str], min_months: int, min_nights_month: int) -> Dict:
    sel = lambda rows: [r for r in rows if r["t"] >= first and (last is None or r["t"] <= last)]
    main_rows = sel(nights(df))
    hi_rows = sel(nights(df, BUY_COST_HI))
    cc_rows = sel(nights(df, to_close=True))
    prim, hi = summarise(main_rows, min_nights_month), summarise(hi_rows, min_nights_month)
    checks = {"mean_above_0": prim.get("mean_net_unit", -1) > 0,
              "bootstrap_2.5pct_above_0": np.isfinite(prim.get("boot_low_2.5pct", np.nan)) and prim["boot_low_2.5pct"] > 0,
              f"months_positive_at_least_{min_months}": prim.get("months_positive", 0) >= min_months,
              "mean_above_0_at_buy_cost_2": hi.get("mean_net_unit", -1) > 0}
    return {"primary": prim, "at_buy_cost_2": {"mean_net_unit": hi.get("mean_net_unit")},
            "description": {"close_to_next_close": summarise(cc_rows).get("mean_net_unit"),
                            "expiry_eve_nights": _subset(main_rows, "expiry_eve", True),
                            "other_nights": _subset(main_rows, "expiry_eve", False),
                            "weekend_nights": _subset(main_rows, "weekend", True),
                            "weekday_nights": _subset(main_rows, "weekend", False)},
            "skipped": [{"t": r["t"], "why": r.get("why")} for r in main_rows if not r.get("ok")],
            "checks": checks, "rows": main_rows}


def run(stage: str, df: Optional[pd.DataFrame] = None, report: Optional[Path] = None, dev_report: Path = DEV_REPORT,
        out_dir: Path = OUT_DIR) -> Dict:
    report = Path(report or (DEV_REPORT if stage == "dev" else VAL_REPORT))
    if report.exists():
        raise SystemExit(f"Refused: {report} exists (each stage runs once).")
    if stage == "validate":
        if not Path(dev_report).exists() or json.loads(Path(dev_report).read_text(encoding="utf-8")).get("verdict") != "GO_TO_VALIDATION":
            raise SystemExit("Refused: Stage 1 has not passed; Stage 2 never runs.")
    df = load() if df is None else df
    if stage == "dev":
        df = df[df["date"] <= "2026-01-05"]                       # Stage 1 never reads beyond its last exit day
        ev = _evaluate(df, DEV_FIRST, DEV_LAST, DEV_MIN_MONTHS, 1)
    else:
        ev = _evaluate(df, VAL_FIRST, None, VAL_MIN_MONTHS, VAL_MONTH_MIN_NIGHTS)
    rows = ev.pop("rows")
    passed = all(ev["checks"].values())
    res = {"protocol": PROTOCOL, "stage": stage, "generated_at": datetime.now().isoformat(timespec="seconds"), **ev,
           "verdict": ("GO_TO_VALIDATION" if passed else "NO_GO") if stage == "dev" else ("PASS" if passed else "FAIL")}
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / f"{stage}_nights.csv", index=False)
    report.write_text(json.dumps(ol._clean(res), indent=2), encoding="utf-8")
    return res


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd not in ("dev", "validate"):
        print(__doc__); return 1
    if _market_hours(datetime.now()):
        print("Refused: Part BG runs after 15:45 on weekdays (or at the weekend)."); return 2
    print(json.dumps(ol._clean(run(cmd)), indent=2)[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
