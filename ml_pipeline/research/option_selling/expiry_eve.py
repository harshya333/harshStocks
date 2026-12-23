"""
Part BJ (CANCELLED 14 Dec, owner is a buyer; never run) — sell the ATM straddle on the night before expiry, on NEVER-SEEN data (NSE bhavcopy 8 Jul 2024 - 30 May 2025).
Rules fixed in SCALP_RESEARCH "Part BJ" (commit b0eb0ed) before the data was downloaded. Research only, read-only, ONE run.

Night t qualifies when the next trading day in option_eod, e, is an expiry date of NIFTY options. Sell CE + PE of
expiry e at K = 50-pt strike nearest the NIFTY close on t, at close(t) - 0.25 each; buy back at close(e) + 0.25 each.
Dated charges (costs.py), lot from the row. Skip if a leg's close or volume is 0 on either day.
PASS: mean > 0; bootstrap (2000, seed 7) one-sided 2.5 % > 0; mean > 0 in >= 60 % of months with >= 3 nights;
mean > 0 with +-1.00 fills.
CLI: python -m ml_pipeline.research.option_selling.expiry_eve
"""
import json, sqlite3
import numpy as np, pandas as pd
from ml_pipeline import costs
from .close_to_close import DB, HERE

RANGE = ("2024-07-08", "2025-05-30")
FILL, FILL_HI = 0.25, 1.00


def load():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    return pd.read_sql("select date,expiry,strike,optionType side,close,volume,underlying,lot from option_eod "
                       "where date >= ? and date <= ?", c, params=(RANGE[0], "2025-06-06"))


def nights(df, fill):
    opts = df[df.side.isin(["CE", "PE"])]
    dates = sorted(df.date.unique())
    und = df.groupby("date").underlying.first().astype(float)
    exp_set = set(opts.expiry.unique())
    px = opts.set_index(["date", "expiry", "strike", "side"])[["close", "volume", "lot"]].sort_index()

    def get(d, e, k, s):
        try:
            r = px.loc[(d, e, float(k), s)]
        except KeyError:
            return None
        r = r.iloc[0] if isinstance(r, pd.DataFrame) else r
        return r if (r["close"] > 0 and (r["volume"] or 0) > 0) else None

    out = []
    for t, e in zip(dates[:-1], dates[1:]):
        if not (RANGE[0] <= t <= RANGE[1]) or e not in exp_set:
            continue
        S = float(und[t]); K = round(S / 50) * 50
        legs = {}
        for s in ("CE", "PE"):
            a, b = get(t, e, K, s), get(e, e, K, s)
            if a is None or b is None:
                break
            legs[s] = (float(a["close"]), float(b["close"]), int(a["lot"]))
        if len(legs) < 2:
            out.append({"t": t, "e": e, "skipped": True}); continue
        q = legs["CE"][2]
        net = 0.0
        for p0, p1, _ in legs.values():
            sale, buy = p0 - fill, p1 + fill
            net += (sale - buy) - float(costs.charges_per_unit(buy, sale, t, q))
        out.append({"t": t, "e": e, "skipped": False, "K": K, "S": S, "lot": q,
                    "prem_t": legs["CE"][0] + legs["PE"][0], "prem_e": legs["CE"][1] + legs["PE"][1], "v": net * q})
    return pd.DataFrame(out)


def stats(X):
    v = X["v"].to_numpy(float)
    m = X.groupby(X["t"].str[:7])["v"].agg(["count", "mean"])
    m = m[m["count"] >= 3]
    rng = np.random.default_rng(7)
    boot = v[rng.integers(0, len(v), (2000, len(v)))].mean(1)
    cum = np.cumsum(v)
    return {"nights": int(len(v)), "mean_lot": float(v.mean()), "total_lot": float(v.sum()), "win": float((v > 0).mean()),
            "worst": float(v.min()), "best": float(v.max()), "max_dd": float((np.maximum.accumulate(cum) - cum).max()),
            "boot_2.5": float(np.quantile(boot, 0.025)), "months_pos": int((m["mean"] > 0).sum()), "months": int(len(m)),
            "by_month": {k: round(float(x)) for k, x in m["mean"].items()}}


def run():
    out = HERE / "part_bj_report.json"
    assert not out.exists(), "Part BJ already run once"
    df = load()
    N, Nhi = nights(df, FILL), nights(df, FILL_HI)
    X, Xhi = N[~N.skipped], Nhi[~Nhi.skipped]
    s = stats(X)
    s["mean_lot_fill_1.00"] = float(Xhi["v"].mean())
    chk = {"mean>0": s["mean_lot"] > 0, "boot2.5>0": s["boot_2.5"] > 0,
           "months>=60%": s["months_pos"] >= 0.6 * s["months"], "fill1.00>0": s["mean_lot_fill_1.00"] > 0}
    rep = {"protocol": "SCALP_RESEARCH Part BJ (pre-registered b0eb0ed)", "range": list(RANGE),
           "data_days": int(df.date.nunique()), "skipped_nights": N.loc[N.skipped, "t"].tolist(), "stats": s,
           "checks": chk, "verdict": "PASS" if all(chk.values()) else "FAIL",
           "nights_detail": X[["t", "e", "K", "lot", "prem_t", "prem_e", "v"]].round(2).to_dict("records")}
    out.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    return rep


if __name__ == "__main__":
    r = run(); s = r["stats"]
    print(f"nights {s['nights']} mean/lot {s['mean_lot']:.0f} total {s['total_lot']:.0f} win {s['win']:.0%} worst {s['worst']:.0f} "
          f"DD {s['max_dd']:.0f} boot2.5 {s['boot_2.5']:.0f} months+ {s['months_pos']}/{s['months']} fill1.00 {s['mean_lot_fill_1.00']:.0f}")
    print("by month", s["by_month"]); print("skipped", r["skipped_nights"]); print(r["checks"], r["verdict"])
