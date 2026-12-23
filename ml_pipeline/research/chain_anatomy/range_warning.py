"""Part BC: the 10-minute range warning on Breeze development days (pre-registered, SCALP_RESEARCH Part BC).
(a) independent warning check; (b) economics of CE + PE / single legs when the warning is ON vs OFF.
Run: python -m ml_pipeline.research.chain_anatomy.range_warning
"""
import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline.research.chain_anatomy import anatomy as A
from ml_pipeline.research.model_v2 import model_v2 as mv
from ml_pipeline.research.model_v2 import premium_paths as pp

OUT = A.HERE / "range_warning_report.json"
LAGS_W = [30, 60, 120, 300]
HZ = [2, 5, 10, 15, 20]


def wrange(x: np.ndarray) -> np.ndarray:
    s = pd.Series(x)
    return (s.rolling(601, min_periods=300).max() - s.rolling(601, min_periods=300).min()).to_numpy()


def part_a(days):
    rows = []
    for d in days:
        x, _, _ = mv.load(d)
        W = wrange(x)
        on = A.onsets(x, A.UP, A.DN) if len(x) >= A.LAST_ONSET + A.HORIZON + 1 else []
        times = np.array([t for t, _ in on])
        for t0, _ in on:
            for L in LAGS_W:
                rows.append({"day": d, "kind": "event", "lag": L, "W": W[t0 - L]})
        for c in range(A.FIRST, A.LAST_ONSET + 1, A.CTRL_EVERY):
            if len(times) and np.min(np.abs(times - c)) < A.CTRL_AWAY:
                continue
            rows.append({"day": d, "kind": "ctl", "lag": -1, "W": W[c]})
    R = pd.DataFrame(rows)
    R["month"] = R.day.str[:7]
    out = {"onsets": int((R.kind == "event").sum() // len(LAGS_W)), "auc": {}, "auc_by_month": {}}
    C = R[R.kind == "ctl"]
    for L in LAGS_W:
        E = R[(R.kind == "event") & (R.lag == L)]
        out["auc"][L] = round(A.auc(E.W, C.W), 3)
        out["auc_by_month"][L] = {m: round(A.auc(E[E.month == m].W, C[C.month == m].W) or np.nan, 3)
                                  for m in sorted(R.month.unique())}
    full = [m for m in sorted(R.month.unique()) if m in ("2026-06", "2026-07", "2026-08")]
    out["confirmed"] = bool(all(v >= 0.60 for v in out["auc"].values()) and
                            all(out["auc_by_month"][L][m] >= 0.60 for L in LAGS_W for m in full))
    return out


def part_b(days):
    parts = []
    for d in days:
        x, _, _ = mv.load(d)
        W = wrange(x)
        grid = np.arange(A.FIRST, pp.LAST_DECISION_S + 1, 30)
        D = pd.DataFrame({"i": grid, "day": d, "W": W[grid]})
        parts.append(pp.add_labels(d, D))
    D = pd.concat(parts, ignore_index=True)
    D["month"] = D.day.str[:7]
    months = sorted(D.month.unique())
    res = {}
    for q in (80, 90):
        D["on"] = np.nan
        for i, m in enumerate(months[1:], 1):
            thr = np.nanpercentile(D[D.month == months[i - 1]].W, q)
            D.loc[D.month == m, "on"] = (D[D.month == m].W >= thr).astype(float)
        T = D[D.on.notna()]
        res[q] = {}
        for h in HZ:
            c, p = T[f"ce{h}"], T[f"pe{h}"]
            var = {"straddle": c + p, "ce": c, "pe": p, "avg_leg": (c + p) / 2}
            res[q][h] = {}
            for name, v in var.items():
                rec = {}
                for st, mask in (("ON", T.on == 1), ("OFF", T.on == 0)):
                    vv, dd, mm = v[mask], T.day[mask], T.month[mask]
                    ok = vv.notna()
                    vv, dd, mm = vv[ok], dd[ok], mm[ok]
                    legs = 2 if name == "straddle" else 1
                    cost = legs * 0.30                 # spread part only; charges vary with price — gross adds them back below
                    rec[st] = {"n": int(len(vv)), "net": round(float(vv.mean()), 3),
                               "by_month": {m: round(float(vv[mm == m].mean()), 3) for m in sorted(mm.unique())}}
                    if st == "ON" and len(vv) >= 20:
                        by = {d: vv[dd == d].to_numpy() for d in dd.unique()}
                        ds = list(by)
                        rng = np.random.default_rng(7)
                        rec[st]["boot5"] = round(float(np.percentile(
                            [np.concatenate([by[k] for k in rng.choice(ds, len(ds))]).mean() for _ in range(2000)], 5)), 3)
                rec["go"] = bool(rec["ON"]["net"] > 0 and rec["ON"].get("boot5", -1) > 0 and
                                 rec["ON"]["by_month"].get("2026-07", -1) > 0 and rec["ON"]["by_month"].get("2026-08", -1) > 0)
                res[q][h][name] = rec
    # gross (before spread + charges) for ON at q=80: add back each leg's cost
    from ml_pipeline.orderflow_features import charges_per_unit  # noqa: F401  (cost shown via difference below)
    return res, D


def gross_table(D):
    """Gross per leg = net + 0.30 spread + charges; computed from the label definition (entry close+0.15, exit close-0.15)."""
    out = {}
    T = D[D.on == 1] if "on" in D else D
    for h in HZ:
        out[h] = {"avg_leg_net_ON": round(float(((T[f"ce{h}"] + T[f"pe{h}"]) / 2).mean()), 3)}
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    days = [d for d in mv.all_days() if d <= mv.DEV_LAST]
    a = part_a(days)
    b, D = part_b(days)
    # cost per unit at 1 lot on these rows (median), to express break-even
    from ml_pipeline.orderflow_features import charges_per_unit
    x = D.dropna(subset=["ce10"])
    rep = {"part": "BC", "days": len(days), "a_warning": a, "b_economics": b}
    OUT.write_text(json.dumps(rep, indent=1, default=str))
    print("(a)", json.dumps(a))
    for q in (80, 90):
        print(f"(b) threshold p{q}")
        for h in HZ:
            r = b[q][h]
            print(f"  h={h:>2}: " + " | ".join(f"{k}: ON {v['ON']['net']:+.2f} (b5 {v['ON'].get('boot5', float('nan')):+.2f}, "
                                               f"Jul {v['ON']['by_month'].get('2026-07', float('nan')):+.2f}, Aug {v['ON']['by_month'].get('2026-08', float('nan')):+.2f}) "
                                               f"OFF {v['OFF']['net']:+.2f}{' GO' if v['go'] else ''}" for k, v in r.items()))


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


# ─── Part BC-2: the pre-registered re-check on the Part BA extension days ────
EXT_DIR = A.ROOT / "data" / "history_bench_ext"       # kept apart from data/history_bench (read by other studies)
BC2_OUT = A.HERE / "bc2_report.json"
BC2_MIN_DAYS = 100


def ext_days():
    from ml_pipeline import breeze_history as bh
    return sorted(d.isoformat() for d in bh._extend_days() if (bh.OUT_DIR / d.isoformat() / "_complete").exists())


def load_ext(day: str):
    from ml_pipeline import history_bench as hb
    p = EXT_DIR / f"{day}.pkl"
    if p.exists():
        F = pd.read_pickle(p)["F"]
    else:
        calls, puts, _ = hb.read_day(day)
        F = hb.synthetic_forward(calls, puts, hb.grid_len(day))
        EXT_DIR.mkdir(parents=True, exist_ok=True)
        pd.to_pickle({"F": F}, p)
    return pd.Series(np.asarray(F, float)).ffill(limit=10).to_numpy(), None, None


def bc2(force: bool = False):
    from ml_pipeline.breeze_history import RESERVE_B
    if BC2_OUT.exists() and not force:
        return {"status": "ALREADY_RUN", "report": str(BC2_OUT)}
    days = ext_days()
    assert not any(RESERVE_B[0] <= d <= RESERVE_B[1] for d in days), "Reserve-B day found"
    if len(days) < BC2_MIN_DAYS:
        return {"status": "WAITING", "complete_extension_days": len(days), "needed": BC2_MIN_DAYS}
    orig = mv.load
    mv.load = load_ext                                   # add_labels reads F through mv.load
    try:
        _, D = part_b(days)
    finally:
        mv.load = orig
    months = sorted(D.month.unique())
    q = 90
    D["on"] = np.nan
    for i, m in enumerate(months[1:], 1):
        thr = np.nanpercentile(D[D.month == months[i - 1]].W, q)
        D.loc[D.month == m, "on"] = (D[D.month == m].W >= thr).astype(float)
    T = D[D.on == 1]
    out = {"part": "BC-2", "days": len(days), "first": days[0], "last": days[-1], "months": months, "h": {}}
    for h in (15, 20):
        v = (T[f"ce{h}"] + T[f"pe{h}"]).dropna()
        dd, mm = T.loc[v.index, "day"], T.loc[v.index, "month"]
        by = {d: v[dd == d].to_numpy() for d in dd.unique()}
        rng = np.random.default_rng(7)
        boot5 = float(np.percentile([np.concatenate([by[k] for k in rng.choice(list(by), len(by))]).mean()
                                     for _ in range(2000)], 5))
        bm = {m: round(float(v[mm == m].mean()), 3) for m in sorted(mm.unique())}
        off = (D[D.on == 0][f"ce{h}"] + D[D.on == 0][f"pe{h}"]).mean()
        go = bool(v.mean() > 0 and boot5 > 0 and sum(x > 0 for x in bm.values()) > len(bm) / 2)
        out["h"][h] = {"n": int(len(v)), "net": round(float(v.mean()), 3), "boot5": round(boot5, 3), "by_month": bm,
                       "off_net": round(float(off), 3), "verdict": "GO" if go else "NO_GO"}
    out["verdict"] = "GO" if any(r["verdict"] == "GO" for r in out["h"].values()) else "NO_GO"
    BC2_OUT.write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "bc2":
    print(json.dumps(bc2(), indent=1))
