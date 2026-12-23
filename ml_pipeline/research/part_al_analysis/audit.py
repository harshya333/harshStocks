"""Phase A — can the recorder tell aggressive buying from aggressive selling? (all recorder sessions, read-only)"""
import sys, glob, numpy as np, pandas as pd
FLOW = "C:/Users/HarshadP/Downloads/Stock/optionscorrectworking2/data/flow_1s"
COLS = ["ts", "token", "kind", "symbol", "strike", "expiry", "ltp", "best_bid", "best_ask", "bid_qty1", "ask_qty1",
        "volume", "ltq", "tot_buy_qty", "tot_sell_qty"]
out = []
for p in sorted(glob.glob(f"{FLOW}/*.csv.gz")):
    day = p[-17:-7]
    df = pd.read_csv(p, usecols=COLS, dtype={"token": str, "kind": str, "expiry": str})
    df = df[df.kind.isin(["IDX", "CE", "PE", "EQ"])]
    df["ts"] = pd.to_datetime(df.ts)
    df = df[(df.ts.dt.strftime("%H:%M:%S") >= "09:20:00") & (df.ts.dt.strftime("%H:%M:%S") <= "15:20:00")]
    ix = df[df.kind == "IDX"].set_index("ts").ltp
    exps = sorted(e for e in df.loc[df.kind == "CE", "expiry"].dropna().unique() if e >= day)
    near = df[(df.kind.isin(["CE", "PE"])) & (df.expiry == exps[0])].copy()
    near["S"] = ix.reindex(near.ts).to_numpy()
    near = near[(near.strike - near.S).abs() <= 100]                     # strikes within 100 points of the index
    for grp, g0 in (("option_near_atm", near), ("heavy_stock", df[df.kind == "EQ"])):
        g0 = g0.sort_values(["token", "ts"]).copy()
        f = g0.groupby("token")
        g0["dv"] = f.volume.diff()
        g0["pbid"], g0["pask"] = f.best_bid.shift(1), f.best_ask.shift(1)
        g0["dt"] = f.ts.diff().dt.total_seconds()
        g = g0[(g0.dt == 1) & (g0.dv > 0) & (g0.best_bid > 0) & (g0.best_ask >= g0.best_bid) & (g0.pbid > 0)]
        tick = 0.05
        at_ask = g.ltp >= g.pask - 1e-9; at_bid = g.ltp <= g.pbid + 1e-9
        out_now = (g.ltp > g.best_ask + tick / 2) | (g.ltp < g.best_bid - tick / 2)
        lot = 65 if grp.startswith("option") else 1
        out.append({"day": day, "group": grp, "active_seconds": len(g),
                    "vol_per_sec_in_last_trade_units": float((g.dv / g.ltq.clip(lower=1)).median()),
                    "vol_per_sec_lots_or_shares": float((g.dv / lot).median()),
                    "ltp_outside_same_second_quote": float(out_now.mean()),
                    "classified_buy": float(at_ask.mean()), "classified_sell": float(at_bid.mean()),
                    "ambiguous_inside": float((~at_ask & ~at_bid).mean()),
                    "tot_buy_over_tot_sell_median": float((g.tot_buy_qty / g.tot_sell_qty.replace(0, np.nan)).median())})
A = pd.DataFrame(out)
pd.set_option("display.width", 220); pd.set_option("display.precision", 3)
print(A.groupby("group").mean(numeric_only=True).T.to_string())
print()
print(A[A.group == "option_near_atm"].set_index("day").drop(columns="group").to_string())
A.to_pickle("audit.pkl")
