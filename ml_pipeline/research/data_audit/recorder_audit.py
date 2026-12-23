"""Recorder data-quality audit (engineering check, description only; no model, no trading rule).

For each recorder day in data/flow_1s: index coverage and gaps, duplicates, stale index runs, latency, ATM CE/PE quote
coverage (the contracts the owner trades), crossed / empty quotes, expiry mapping. FUT rows are counted only, never used.
Run after 15:45 or before 09:00:  python -m ml_pipeline.research.data_audit.recorder_audit
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from ml_pipeline.orderflow_features import FLOW_DIR

HERE = Path(__file__).resolve().parent
COLS = ["ts", "token", "kind", "strike", "expiry", "ltp", "best_bid", "best_ask", "exch_ts_ms", "recv_ms"]
N = 22500


def runs(mask: np.ndarray) -> np.ndarray:
    """Lengths of consecutive True runs."""
    m = np.concatenate([[0], mask.astype(int), [0]])
    d = np.diff(m)
    return np.flatnonzero(d == -1) - np.flatnonzero(d == 1)


def audit_day(p: Path) -> dict:
    day = p.name[:10]
    df = pd.read_csv(p, usecols=COLS, dtype={"kind": str, "expiry": str})
    t0 = pd.Timestamp(f"{day} 09:15:00")
    df["s"] = ((pd.to_datetime(df["ts"]) - t0).dt.total_seconds()).astype("Int64")
    out = {"day": day, "rows": int(len(df)), "rows_by_kind": df["kind"].value_counts().to_dict()}
    out["duplicate_ts_token_rows"] = int(df.duplicated(["ts", "token"]).sum())

    idx = df[df["kind"] == "IDX"].dropna(subset=["s"])
    idx = idx[(idx["s"] >= 0) & (idx["s"] < N)]
    x = np.full(N, np.nan)
    x[idx["s"].astype(int).to_numpy()] = pd.to_numeric(idx["ltp"], errors="coerce").to_numpy(float)
    have = np.isfinite(x)
    first = int(np.flatnonzero(have)[0]) if have.any() else None
    gap = runs(~have[first:]) if first is not None else np.array([])
    out["idx"] = {
        "first": str(t0 + pd.Timedelta(seconds=first)) if first is not None else None,
        "coverage_full_session": round(float(have.mean()), 4),
        "coverage_from_first": round(float(have[first:].mean()), 4) if first is not None else 0.0,
        "gaps_over_10s": int((gap > 10).sum()), "gaps_over_60s": int((gap > 60).sum()),
        "longest_gap_s": int(gap.max()) if len(gap) else 0,
    }
    xf = pd.Series(x).ffill().to_numpy()
    same = np.r_[False, xf[1:] == xf[:-1]] & have
    st = runs(same)
    out["idx"]["longest_unchanged_ltp_s"] = int(st.max()) if len(st) else 0
    lat = (pd.to_numeric(idx["recv_ms"], errors="coerce") - pd.to_numeric(idx["exch_ts_ms"], errors="coerce")).dropna()
    out["idx"]["latency_ms_median_p99"] = [float(lat.median()), float(lat.quantile(0.99))] if len(lat) else None

    op = df[df["kind"].isin(["CE", "PE"])].dropna(subset=["s"])
    op = op[(op["s"] >= 0) & (op["s"] < N)]
    bid = pd.to_numeric(op["best_bid"], errors="coerce")
    ask = pd.to_numeric(op["best_ask"], errors="coerce")
    out["options"] = {
        "tokens": int(op["token"].nunique()), "expiries": sorted(op["expiry"].dropna().unique().tolist()),
        "crossed_quote_share": round(float((bid > ask).mean()), 5),
        "zero_bid_share": round(float((bid <= 0).mean()), 5),
    }
    olat = (pd.to_numeric(op["recv_ms"], errors="coerce") - pd.to_numeric(op["exch_ts_ms"], errors="coerce")).dropna()
    out["options"]["latency_ms_median_p99"] = [float(olat.median()), float(olat.quantile(0.99))] if len(olat) else None

    # ATM coverage: at each second with an index value, does the nearest-expiry ATM CE and PE have a two-sided quote
    # seen within the last 10 s?
    near = min(out["options"]["expiries"]) if out["options"]["expiries"] else None
    cov = {}
    if near is not None and have.any():
        q = op[(op["expiry"] == near) & (bid > 0) & (ask > 0)]
        atm = np.round(xf / 50.0) * 50.0
        for side in ("CE", "PE"):
            last = {}
            for k, g in q[q["kind"] == side].groupby("strike"):
                a = np.full(N, np.nan)
                a[g["s"].astype(int).to_numpy()] = g["s"].astype(int).to_numpy()
                last[float(k)] = pd.Series(a).ffill(limit=10).notna().to_numpy()
            secs = np.flatnonzero(have)
            ok = [last.get(float(atm[i]), np.zeros(N, bool))[i] for i in secs]
            cov[side] = round(float(np.mean(ok)), 4) if len(ok) else 0.0
    out["options"]["nearest_expiry"] = near
    out["options"]["atm_two_sided_quote_within_10s"] = cov
    return out


def main(argv) -> int:
    days = sorted(FLOW_DIR.glob("2026-*.csv.gz"))
    rep = [audit_day(p) for p in days]
    (HERE / "recorder_audit.json").write_text(json.dumps(rep, indent=1, default=str))
    for r in rep:
        i, o = r["idx"], r["options"]
        print(r["day"], "first", i["first"][11:] if i["first"] else None, "cov", i["coverage_from_first"],
              "gaps>60", i["gaps_over_60s"], "longest", i["longest_gap_s"], "stale", i["longest_unchanged_ltp_s"],
              "dup", r["duplicate_ts_token_rows"], "ATM", o["atm_two_sided_quote_within_10s"],
              "crossed", o["crossed_quote_share"], "lat", i["latency_ms_median_p99"], o["latency_ms_median_p99"],
              "exp", o["nearest_expiry"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
