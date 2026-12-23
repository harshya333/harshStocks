"""Part AS: next 3-min / 5-min candle SIZE forecast (pre-registered in docs/SCALP_RESEARCH.md, Part AS).

Stages:
  dev       walk-forward on Breeze 14 May - 31 Aug (synthetic forward F from the history_bench cache)
  freeze    refit Model B on all development days -> ml_pipeline/models/candle_range_model.json
  validate  one time, recorder days 25 Nov - 9 Dec, index LTP (kind == IDX); frozen model
  forward   description: the live panel's rows from 10 Dec (data/candle_range), in-band share and rank correlation
The reserved Breeze days (1 Sep - 24 Nov 2026) are never read: dev_days() stops at 31 Aug.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from ml_pipeline import candle_range as cr
from ml_pipeline.history_bench import OUT_DIR as BENCH_DIR
from ml_pipeline.orderflow_features import FLOW_DIR

HERE = Path(__file__).resolve().parent
DEV_LAST = "2026-08-31"
VAL_FIRST, VAL_LAST = "2026-11-25", "2026-12-09"
TEST_MONTHS = ["2026-06", "2026-07", "2026-08"]


def dev_days() -> List[str]:
    days = sorted(p.stem for p in BENCH_DIR.glob("2026-*.pkl"))
    return [d for d in days if d <= DEV_LAST]


def dev_series(day: str) -> np.ndarray:
    return cr.ffill(np.asarray(pd.read_pickle(BENCH_DIR / f"{day}.pkl")["F"], float))


def recorder_series(day: str) -> np.ndarray:
    df = pd.read_csv(FLOW_DIR / f"{day}.csv.gz", usecols=["ts", "kind", "ltp"], dtype={"kind": str})
    df = df[df["kind"] == "IDX"]                      # FUT and everything else dropped on load
    x = np.full(cr.GRID_N, np.nan)
    s = ((pd.to_datetime(df["ts"]) - pd.Timestamp(f"{day} 09:15:00")).dt.total_seconds()).to_numpy()
    v = pd.to_numeric(df["ltp"], errors="coerce").to_numpy(float)
    ok = np.isfinite(s) & np.isfinite(v) & (s >= 0) & (s < cr.GRID_N)
    x[s[ok].astype(int)] = v[ok]
    return cr.ffill(x)


def day_candles(series: Dict[str, np.ndarray]) -> Dict[str, Dict[str, Dict[str, np.ndarray]]]:
    return {d: {sz: cr.candles(x, s) for sz, s in cr.SIZES.items()} for d, x in series.items()}


def rows(C: Dict, size: str) -> pd.DataFrame:
    s = cr.SIZES[size]
    out = []
    for d, cs in C.items():
        c = cs[size]
        for k in range(cr.FIRST_OPEN_S // s, len(c["range"])):
            if not np.isfinite(c["range"][k]):
                continue
            inp = cr.inputs(c["range"], k)
            if inp is None:
                continue
            out.append({"day": d, "month": d[:7], "k": k, "y": float(np.log(c["range"][k])),
                        "green": float(c["close"][k] > c["open"][k]), **inp})
    return pd.DataFrame(out)


def tod_table(C: Dict, size: str, days: List[str]) -> List[float]:
    M = np.vstack([C[d][size]["range"] for d in days])
    with np.errstate(all="ignore"):
        med = np.nanmedian(M, axis=0)
    fill = float(np.nanmedian(M))
    return [float(np.log(v if np.isfinite(v) else fill)) for v in med]


def fit(C: Dict, R: pd.DataFrame, size: str, days: List[str]) -> Dict:
    tod = tod_table(C, size, days)
    T = R[R["day"].isin(days)].copy()
    T["tod"] = [tod[k] for k in T["k"]]
    X = np.column_stack([np.ones(len(T)), T["r_last"], T["r_day"], T["tod"]])
    b, *_ = np.linalg.lstsq(X, T["y"].to_numpy(), rcond=None)
    res = T["y"].to_numpy() - X @ b
    return {"b0": float(b[0]), "b_last": float(b[1]), "b_day": float(b[2]), "b_tod": float(b[3]),
            "q20": float(np.quantile(res, 0.2)), "q80": float(np.quantile(res, 0.8)),
            "a_const": float((T["y"] - T["r_last"]).mean()), "tod": tod, "n_train": int(len(T))}


def score(m: Dict, R: pd.DataFrame) -> pd.DataFrame:
    R = R.copy()
    R["base"] = [m["tod"][k] for k in R["k"]]
    R["B"] = m["b0"] + m["b_last"] * R["r_last"] + m["b_day"] * R["r_day"] + m["b_tod"] * R["base"]
    R["A"] = R["r_last"] + m["a_const"]
    R["inband"] = ((R["y"] >= R["B"] + m["q20"]) & (R["y"] <= R["B"] + m["q80"])).astype(float)
    return R


def measures(S: pd.DataFrame) -> Dict:
    def skill(col):
        return float(1 - np.abs(S["y"] - S[col]).mean() / np.abs(S["y"] - S["base"]).mean())
    q = S["B"].quantile([1 / 3, 2 / 3]).to_numpy()
    top, bot = np.exp(S.loc[S["B"] >= q[1], "y"]).mean(), np.exp(S.loc[S["B"] <= q[0], "y"]).mean()
    return {"n": int(len(S)), "days": int(S["day"].nunique()),
            "rho_B": float(spearmanr(S["B"], S["y"])[0]), "rho_A": float(spearmanr(S["A"], S["y"])[0]),
            "rho_base": float(spearmanr(S["base"], S["y"])[0]),
            "coverage_B": float(S["inband"].mean()), "skill_B": skill("B"), "skill_A": skill("A"),
            "top_vs_bottom_third": float(top / bot), "mean_range_pts": float(np.exp(S["y"]).mean()),
            "median_range_pts": float(np.exp(S["y"]).median()), "green_share": float(S["green"].mean())}


def go(m: Dict, months: Dict = None) -> bool:
    ok = m["rho_B"] >= 0.40 and 0.50 <= m["coverage_B"] <= 0.70 and m["skill_B"] >= 0.10
    if months is not None:
        ok = ok and all(v["skill_B"] > 0 for v in months.values())
    return bool(ok)


def stage_dev() -> Dict:
    days = dev_days()
    C = day_candles({d: dev_series(d) for d in days})
    rep: Dict = {"stage": "dev", "days": len(days), "first": days[0], "last": days[-1]}
    for size in cr.SIZES:
        R = rows(C, size)
        parts, months = [], {}
        for mo in TEST_MONTHS:
            train = [d for d in days if d < f"{mo}-01"]
            m = fit(C, R, size, train)
            S = score(m, R[R["month"] == mo])
            parts.append(S)
            months[mo] = {**measures(S), "n_train": m["n_train"],
                          "coef": {k: round(m[k], 3) for k in ("b0", "b_last", "b_day", "b_tod", "q20", "q80")}}
        pooled = measures(pd.concat(parts))
        rep[size] = {"pooled": pooled, "months": months, "GO": go(pooled, months)}
    rep["GO_all"] = all(rep[s]["GO"] for s in cr.SIZES)
    (HERE / "dev_result.json").write_text(json.dumps(rep, indent=2))
    return rep


def stage_freeze() -> Dict:
    dev = json.loads((HERE / "dev_result.json").read_text())
    days = dev_days()
    C = day_candles({d: dev_series(d) for d in days})
    model: Dict = {"part": "AS", "fitted_on": f"{days[0]}..{days[-1]} (Breeze synthetic forward)",
                   "sizes": cr.SIZES, "dev_go": {s: dev[s]["GO"] for s in cr.SIZES}}
    for size in cr.SIZES:
        if not dev[size]["GO"]:
            continue
        model[size] = fit(C, rows(C, size), size, days)
    cr.MODEL_PATH.write_text(json.dumps(model, indent=1))
    return model


def stage_validate() -> Dict:
    model = cr.load_model()
    days = sorted(p.name[:10] for p in FLOW_DIR.glob("2026-*.csv.gz") if VAL_FIRST <= p.name[:10] <= VAL_LAST)
    C = day_candles({d: recorder_series(d) for d in days})
    rep: Dict = {"stage": "validate", "days": days}
    for size in cr.SIZES:
        if size not in model:
            rep[size] = {"skipped": "failed development"}
            continue
        S = score(model[size], rows(C, size))
        m = measures(S)
        rep[size] = {"pooled": m, "GO": go(m),
                     "by_day": {d: {"n": int(len(g)), "coverage_B": float(g["inband"].mean()),
                                    "median_range_pts": float(np.exp(g["y"]).median())}
                                for d, g in S.groupby("day")}}
    (HERE / "validate_result.json").write_text(json.dumps(rep, indent=2))
    return rep


def stage_forward() -> Dict:
    """Forward check (description): the live panel's own rows in data/candle_range/<day>.csv from 10 Dec 2026."""
    d = FLOW_DIR.parent / "candle_range"
    files = sorted(p for p in d.glob("2026-*.csv") if p.stem >= "2026-12-10") if d.exists() else []
    rep: Dict = {"stage": "forward", "days": [p.stem for p in files]}
    if not files:
        rep["note"] = "no forward days yet"
        return rep
    R = pd.concat([pd.read_csv(p).assign(day=p.stem) for p in files])
    for size, g in R.groupby("size"):
        rep[size] = {"candles": int(len(g)), "in_band": round(float(g["in_band"].mean()), 3),
                     "rho": round(float(spearmanr(g["forecast_pts"], g["actual_pts"])[0]), 3) if len(g) > 5 else None,
                     "green_share": round(float(g["green"].mean()), 3),
                     "by_day": {k: {"n": int(len(v)), "in_band": round(float(v["in_band"].mean()), 3)}
                                for k, v in g.groupby("day")}}
    (HERE / "forward_result.json").write_text(json.dumps(rep, indent=2))
    return rep


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "dev"
    r = {"dev": stage_dev, "freeze": stage_freeze, "validate": stage_validate, "forward": stage_forward}[stage]()
    print(json.dumps({k: (v if k not in cr.SIZES else {kk: vv for kk, vv in v.items() if kk != "by_day"})
                      for k, v in r.items() if k != "tod"}, indent=1, default=str)[:6000])
