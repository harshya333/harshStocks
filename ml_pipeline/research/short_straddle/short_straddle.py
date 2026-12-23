"""
Part BF — the app SELLS the nearest-weekly ATM straddle at 09:20 and buys it back by 15:15, with a stop on each leg
(research only). Pre-registered in docs/SCALP_RESEARCH.md "Part BF" (07b6df9), committed BEFORE this code. Owner's
goal, 14 Dec 2026: "baba tu na application la profit denara banav".

Stage 1 (dev): Breeze 1-s days 14 May - 31 Aug 2026 (`_complete`). Part BA extension days (<= 12 May 2026),
Reserve-A (1 Sep - 24 Nov 2026) and Reserve-B are NOT read in Stage 1. Stage 2 (validation, Reserve-A) runs only after a
Stage 1 pass, once. Reads Breeze through history_bench.read_day (FUT files never opened). Writes only
data/research_part_bf/ and the two report files next to this module. No signal, no order; the live app is untouched.

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.research.short_straddle.short_straddle dev
  python -m ml_pipeline.research.short_straddle.short_straddle validate     # only after a dev pass
"""
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline import history_bench as hb
from ml_pipeline import outcome_ledger as ol
from ml_pipeline.config import PROJECT_ROOT

PROTOCOL = "docs/SCALP_RESEARCH.md Part BF (07b6df9)"
HERE = Path(__file__).resolve().parent
OUT_DIR = PROJECT_ROOT / "data" / "research_part_bf"
DEV_REPORT = HERE / "part_bf_dev_report.json"
VAL_REPORT = HERE / "part_bf_validation_report.json"

# ── fixed by the pre-registration ──
DEV_FIRST, DEV_LAST = "2026-05-14", "2026-08-31"
RES_A_FIRST, RES_A_LAST = "2026-09-01", "2026-11-24"
ENTRY, EXIT = "09:20:00", "15:15:00"
LOT = 65
HALF_SPREAD, HALF_SPREAD_HI, STOP_SLIP = 0.15, 0.30, 0.50
STOPS = {"SL25": 0.25, "SL50": 0.50}              # primary variants
N_BOOT, SEED = 2000, 7
DEV_ALPHA, VAL_ALPHA = 0.0125, 0.025              # one-sided (Bonferroni for two in dev)


def _idx(day: str, hhmmss: str) -> int:
    g = ol.second_grid(day)
    return int(g.get_loc(pd.Timestamp(f"{day} {hhmmss}")))


def _last_finite(x: np.ndarray, i: int) -> float:
    seg = x[: i + 1]
    ok = np.flatnonzero(np.isfinite(seg))
    return float(seg[ok[-1]]) if len(ok) else float("nan")


def leg_trade(px: np.ndarray, i0: int, i1: int, s: Optional[float], half: float) -> Dict:
    """Short one leg: sell at px[i0] - half; buy back at the first close >= sale*(1+s) (+ half + slip), else at i1's
    close + half (last finite close at or before i1). Returns sale, buy-back, stopped, time of exit index."""
    c0 = px[i0]
    if not np.isfinite(c0) or c0 <= 0:
        return {"ok": False}
    sale = c0 - half
    if s is not None:
        lvl = sale * (1.0 + s)
        path = px[i0 + 1: i1 + 1]
        with np.errstate(invalid="ignore"):
            hit = np.flatnonzero(np.isfinite(path) & (path >= lvl))
        if len(hit):
            j = i0 + 1 + int(hit[0])
            return {"ok": True, "sale": sale, "buy": float(px[j]) + half + STOP_SLIP, "stopped": True, "exit_i": j}
    c1 = _last_finite(px, i1)
    return {"ok": True, "sale": sale, "buy": c1 + half, "stopped": False, "exit_i": i1}


def day_trade(calls: Dict[float, np.ndarray], puts: Dict[float, np.ndarray], day: str, s: Optional[float],
              half: float = HALF_SPREAD) -> Dict:
    n = hb.grid_len(day)
    i0, i1 = _idx(day, ENTRY), _idx(day, EXIT)
    F = hb.synthetic_forward(calls, puts, n)
    f0 = F[i0]
    if not np.isfinite(f0):
        return {"day": day, "ok": False, "why": "no forward at 09:20"}
    K = float(round(f0 / 50.0) * 50)
    if K not in calls or K not in puts:
        return {"day": day, "ok": False, "why": f"strike {K:.0f} missing"}
    legs = {"CE": leg_trade(calls[K], i0, i1, s, half), "PE": leg_trade(puts[K], i0, i1, s, half)}
    if not all(l["ok"] for l in legs.values()):
        return {"day": day, "ok": False, "why": "no price at 09:20"}
    net = 0.0
    for l in legs.values():                        # charges per leg: buy = buy-back, sell = sale (dated STT)
        l["charges_unit"] = float(costs.charges_per_unit(l["buy"], l["sale"], day, LOT))
        l["net_unit"] = l["sale"] - l["buy"] - l["charges_unit"]
        net += l["net_unit"]
    return {"day": day, "ok": True, "strike": K, "net_unit": net, "net_lot": net * LOT,
            "ce_stopped": legs["CE"]["stopped"], "pe_stopped": legs["PE"]["stopped"],
            "credit_unit": legs["CE"]["sale"] + legs["PE"]["sale"],
            }


# ─── statistics ─────────────────────────────────────────────────────────────────────────────────────────────────
def boot_low(vals: Sequence[float], alpha: float, n_boot: int = N_BOOT, seed: int = SEED) -> float:
    """One-sided lower `alpha` point of the mean, resampling days (one value per day)."""
    v = np.asarray(vals, float)
    v = v[np.isfinite(v)]
    if len(v) < 2:
        return float("nan")
    idx = np.random.default_rng(seed).integers(0, len(v), size=(n_boot, len(v)))
    return float(np.quantile(v[idx].mean(axis=1), alpha))


def drawdown(vals: Sequence[float]) -> float:
    c = np.cumsum(np.asarray(vals, float))
    return float((np.maximum.accumulate(np.concatenate([[0.0], c]))[1:] - c).max()) if len(c) else 0.0


def longest_losing(vals: Sequence[float]) -> int:
    best = cur = 0
    for x in vals:
        cur = cur + 1 if x < 0 else 0
        best = max(best, cur)
    return best


def summarise(rows: List[Dict], alpha: float) -> Dict:
    R = pd.DataFrame([r for r in rows if r["ok"]])
    if R.empty:
        return {"days": 0}
    R["month"] = R["day"].str[:7]
    by_m = {m: {"days": int(len(g)), "mean_net_unit": float(g["net_unit"].mean())} for m, g in R.groupby("month")}
    return {
        "days": int(len(R)), "mean_net_unit": float(R["net_unit"].mean()), "mean_net_lot": float(R["net_lot"].mean()),
        "boot_low": boot_low(R["net_unit"], alpha), "alpha": alpha,
        "months": by_m, "months_positive": int(sum(v["mean_net_unit"] > 0 for v in by_m.values())),
        "win_days_share": float((R["net_unit"] > 0).mean()),
        "share_days_a_leg_stopped": float((R["ce_stopped"] | R["pe_stopped"]).mean()),
        "share_days_both_stopped": float((R["ce_stopped"] & R["pe_stopped"]).mean()),
        "worst_day_lot": float(R["net_lot"].min()), "best_day_lot": float(R["net_lot"].max()),
        "max_drawdown_lot": drawdown(R["net_lot"]), "longest_losing_days": longest_losing(R["net_unit"]),
        "mean_credit_unit": float(R["credit_unit"].mean()),
    }


def passes(primary: Dict, wide: Dict, min_months: int) -> Dict[str, bool]:
    return {"mean_above_0": primary.get("mean_net_unit", -1) > 0,
            "bootstrap_low_above_0": np.isfinite(primary.get("boot_low", np.nan)) and primary["boot_low"] > 0,
            f"months_positive_at_least_{min_months}": primary.get("months_positive", 0) >= min_months,
            "mean_above_0_at_wide_spread": wide.get("mean_net_unit", -1) > 0}


# ─── runs ───────────────────────────────────────────────────────────────────────────────────────────────────────
def days_between(first: str, last: str, root: Path = hb.BREEZE_DIR) -> List[str]:
    return [d for d in hb.breeze_days(root, last_day=last) if d >= first]


def evaluate(days: Sequence[str], variants: Dict[str, Optional[float]], root: Path = hb.BREEZE_DIR) -> Dict:
    rows: Dict[str, List[Dict]] = {}
    skipped: List[Dict] = []
    for d in days:
        calls, puts, expiry = hb.read_day(d, root)
        for name, s in variants.items():
            r = day_trade(calls, puts, d, s)
            r["expiry_day"] = expiry == d
            rows.setdefault(name, []).append(r)
            rw = day_trade(calls, puts, d, s, HALF_SPREAD_HI)
            rows.setdefault(name + "_wide", []).append(rw)
            if not r["ok"] and name == next(iter(variants)):
                skipped.append({"day": d, "why": r.get("why")})
    return {"rows": rows, "skipped": skipped}


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def run_dev(root: Path = hb.BREEZE_DIR, report: Path = DEV_REPORT, out_dir: Path = OUT_DIR) -> Dict:
    if Path(report).exists():
        raise SystemExit(f"Refused: {report} exists (Stage 1 runs once).")
    days = days_between(DEV_FIRST, DEV_LAST, root)
    assert all(DEV_FIRST <= d <= DEV_LAST for d in days)
    variants = {**STOPS, "NO_STOP": None}
    ev = evaluate(days, variants, root)
    res: Dict = {"protocol": PROTOCOL, "stage": "dev", "generated_at": datetime.now().isoformat(timespec="seconds"),
                 "days_read": len(days), "first": days[0] if days else None, "last": days[-1] if days else None,
                 "skipped": ev["skipped"], "variants": {}}
    for name in variants:
        prim = summarise(ev["rows"][name], DEV_ALPHA)
        wide = summarise(ev["rows"][name + "_wide"], DEV_ALPHA)
        ok = [r for r in ev["rows"][name] if r["ok"]]
        res["variants"][name] = {
            "primary": prim, "wide_spread": {"mean_net_unit": wide.get("mean_net_unit")},
            "expiry_days": summarise([r for r in ok if r["expiry_day"]], DEV_ALPHA).get("mean_net_unit"),
            "other_days": summarise([r for r in ok if not r["expiry_day"]], DEV_ALPHA).get("mean_net_unit"),
        }
        if name in STOPS:
            checks = passes(prim, wide, 3)
            res["variants"][name]["checks"] = checks
            res["variants"][name]["dev_pass"] = all(checks.values())
    passed = [n for n in STOPS if res["variants"][n]["dev_pass"]]
    res["chosen"] = max(passed, key=lambda n: res["variants"][n]["primary"]["mean_net_unit"]) if passed else None
    res["verdict"] = "GO_TO_VALIDATION" if passed else "NO_GO"
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([dict(r, variant=n) for n, rr in ev["rows"].items() for r in rr]).to_csv(out / "dev_days.csv", index=False)
    Path(report).write_text(json.dumps(ol._clean(res), indent=2), encoding="utf-8")
    return res


def run_validation(root: Path = hb.BREEZE_DIR, dev_report: Path = DEV_REPORT, report: Path = VAL_REPORT,
                   out_dir: Path = OUT_DIR) -> Dict:
    if Path(report).exists():
        raise SystemExit(f"Refused: {report} exists (Stage 2 runs once).")
    if not Path(dev_report).exists():
        raise SystemExit("Refused: Stage 1 has not run.")
    dev = json.loads(Path(dev_report).read_text(encoding="utf-8"))
    if dev.get("verdict") != "GO_TO_VALIDATION" or not dev.get("chosen"):
        raise SystemExit("Refused: Stage 1 did not pass; Reserve-A stays unopened.")
    name = dev["chosen"]
    days = days_between(RES_A_FIRST, RES_A_LAST, root)
    ev = evaluate(days, {name: STOPS[name]}, root)
    prim = summarise(ev["rows"][name], VAL_ALPHA)
    wide = summarise(ev["rows"][name + "_wide"], VAL_ALPHA)
    checks = passes(prim, wide, 2)
    res = {"protocol": PROTOCOL, "stage": "validation", "generated_at": datetime.now().isoformat(timespec="seconds"),
           "variant": name, "days_read": len(days), "skipped": ev["skipped"], "primary": prim,
           "wide_spread": {"mean_net_unit": wide.get("mean_net_unit")}, "checks": checks,
           "verdict": "PASS" if all(checks.values()) else "FAIL"}
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([dict(r, variant=n) for n, rr in ev["rows"].items() for r in rr]).to_csv(out / "validation_days.csv", index=False)
    Path(report).write_text(json.dumps(ol._clean(res), indent=2), encoding="utf-8")
    return res


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd not in ("dev", "validate"):
        print(__doc__); return 1
    if _market_hours(datetime.now()):
        print("Refused: Part BF runs after 15:45 on weekdays (or at the weekend)."); return 2
    res = run_dev() if cmd == "dev" else run_validation()
    print(json.dumps(ol._clean(res), indent=2)[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
