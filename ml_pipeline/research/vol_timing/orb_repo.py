"""
ORB-J — the opening-range breakout rule of github.com/jakeschincariol/day-trader-skill (trader-scanner / entry / exit
SKILL.md), translated to NIFTY and tested as the owner asked (17 Dec 2026). Frozen in docs/EXPERIMENT_REGISTRY.md (row
ORB-J) before any number was computed. Research only, read-only.

Repo rule (US, long only): opening range = first 15 min (three 5-min bars); trigger = first completed 5-min bar that
  CLOSES above the range high; no entries in the first 15 min or after 15:30 ET; stop = range midpoint; target = 2R;
  flat by 15:55; refuse if risk < 0.05 % of price.
NIFTY translation: range = 09:15/09:20/09:25 bars; trigger bars start 09:30..15:10; flat at 15:20; stop/target hit
  checked on 1-min bars after entry (both in one bar -> stop, conservative). LONG -> buy ATM CE (primary, as the repo).
  Mirror SHORT (close below the range low -> buy ATM PE, stop mid, 2R) is reported, descriptive only.
Stage 1 (index, R multiples): DB NIFTY FIVE_MINUTE + ONE_MINUTE where available, dates <= 2026-12-15.
Stage 2 (real option prices): Breeze 1-s ATM CE (PE for the mirror) of the day's folder, dev days 2026-05-14..2026-12-04;
  K = 50-pt strike nearest the entry close; buy at the last print <= 10 s old at bar end + 1 s, plus half-spread 0.215
  (A2 engine contract, ATM CE; PE 0.178); sell the same way at the exit minute end + 1 s; dated charges, 65 units.
PASS = Stage 1 LONG mean R > 0 with t >= 1.65 AND Stage 2 LONG mean net > 0 with t >= 1.65 AND both date-halves > 0.
CLI: python -m ml_pipeline.research.vol_timing.orb_repo
"""
import json, math, sqlite3
import numpy as np, pandas as pd
from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT

DB = PROJECT_ROOT / "db" / "custom.db"
BREEZE = PROJECT_ROOT / "data" / "breeze_1s"
OUT = PROJECT_ROOT / "data" / "research_orbj"
CAP, D1_LO, D1_HI = "2026-12-15", "2026-05-14", "2026-12-04"
HS = {"CE": 0.215, "PE": 0.178}; Q = 65


def candles(tf):
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    df = pd.read_sql("select timestamp ts, open, high, low, close from candles where symbol='NIFTY' and timeframe=? "
                     "and timestamp < ? order by timestamp", c, params=(tf, "2026-12-16"))
    df["ts"] = pd.to_datetime(df.ts); df["day"] = df.ts.dt.strftime("%Y-%m-%d"); df["hm"] = df.ts.dt.strftime("%H:%M")
    assert df.day.max() <= CAP
    return df


def signals(m5, m1):
    out = []
    m1d = {d: g for d, g in m1.groupby("day")}
    for day, g in m5.groupby("day"):
        rng = g[g.hm.isin(["09:15", "09:20", "09:25"])]
        if len(rng) < 3: continue
        hi, lo = rng.high.max(), rng.low.min(); mid = (hi + lo) / 2
        bars = g[(g.hm >= "09:30") & (g.hm <= "15:10")]
        for side in ("CE", "PE"):
            trig = bars[bars.close > hi] if side == "CE" else bars[bars.close < lo]
            if trig.empty: continue
            b = trig.iloc[0]; e = float(b.close); risk = abs(e - mid)
            if risk < 0.0005 * e: continue
            tgt = e + 2 * risk if side == "CE" else e - 2 * risk
            t_entry = b.ts + pd.Timedelta(minutes=5)
            # walk 1-min bars (fall back to 5-min where no 1-min data)
            path = m1d.get(day); res, t_exit, px = None, None, None
            src = "1m" if path is not None else "5m"
            path = (path if path is not None else g); step = 1 if src == "1m" else 5
            for r in path[(path.ts >= t_entry) & (path.hm < "15:20")].itertuples():
                hit_stop = r.low <= mid if side == "CE" else r.high >= mid
                hit_tgt = r.high >= tgt if side == "CE" else r.low <= tgt
                if hit_stop: res, px = -1.0, mid
                elif hit_tgt: res, px = 2.0, tgt
                if res is not None:
                    t_exit = r.ts + pd.Timedelta(minutes=step); break
            if res is None:
                last = path[(path.ts >= t_entry) & (path.hm < "15:20")]
                if last.empty: continue
                r = last.iloc[-1]; px = float(r.close); t_exit = r.ts + pd.Timedelta(minutes=step)
                res = ((px - e) if side == "CE" else (e - px)) / risk
            out.append(dict(day=day, side=side, entry_ts=t_entry, exit_ts=t_exit, entry=e, stop=mid, target=tgt,
                            risk=risk, R=res, src=src, idx_pts=(px - e) if side == "CE" else (e - px)))
    return pd.DataFrame(out)


def opt_price(day, side, K, ts):
    d = BREEZE / day
    f = sorted(d.glob(f"{side}_{int(K)}_*.csv.gz")) if d.is_dir() else []
    if not f: return None
    s = pd.read_csv(f[0], usecols=["datetime", "close"], parse_dates=["datetime"]).set_index("datetime").close
    t = ts + pd.Timedelta(seconds=1)
    w = s[(s.index <= t) & (s.index > t - pd.Timedelta(seconds=10))]
    return float(w.iloc[-1]) if len(w) and w.iloc[-1] > 0 else None


def tstat(v):
    v = np.asarray(v, float)
    return round(v.mean() / (v.std(ddof=1) / math.sqrt(len(v))), 2) if len(v) > 1 and v.std() > 0 else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sig = signals(candles("FIVE_MINUTE"), candles("ONE_MINUTE"))
    rep = dict(created_at=pd.Timestamp.now().isoformat(timespec="seconds"), stage1={}, stage2={})
    for side in ("CE", "PE"):
        s = sig[sig.side == side]
        rep["stage1"][side] = dict(n=len(s), days=int(sig.day.nunique()), mean_R=round(s.R.mean(), 3), t=tstat(s.R),
                                   target_share=round((s.R == 2).mean(), 3), stop_share=round((s.R == -1).mean(), 3),
                                   eod_share=round(((s.R != 2) & (s.R != -1)).mean(), 3),
                                   mean_idx_pts=round(s.idx_pts.mean(), 1), median_risk_pts=round(s.risk.median(), 1),
                                   src_1m_share=round((s.src == "1m").mean(), 3))
    rows, miss = [], 0
    d1 = sig[(sig.day >= D1_LO) & (sig.day <= D1_HI)]
    for r in d1.itertuples():
        K = round(r.entry / 50) * 50
        b, s = opt_price(r.day, r.side, K, r.entry_ts), opt_price(r.day, r.side, K, r.exit_ts)
        if b is None or s is None:
            miss += 1; continue
        buy, sell = b + HS[r.side], max(s - HS[r.side], 0.05)
        net1 = sell - buy - float(costs.charges_per_unit(buy, sell, r.day, q=Q))
        buy2, sell2 = b + 2 * HS[r.side], max(s - 2 * HS[r.side], 0.05)
        net2 = sell2 - buy2 - float(costs.charges_per_unit(buy2, sell2, r.day, q=Q))
        rows.append(dict(day=r.day, side=r.side, K=K, R=r.R, opt_in=b, opt_out=s, gross=s - b, net1=net1, net2=net2,
                         mins=(r.exit_ts - r.entry_ts).total_seconds() / 60))
    t2 = pd.DataFrame(rows); t2.to_csv(OUT / "stage2_trades.csv", index=False); sig.to_csv(OUT / "signals.csv", index=False)
    for side in ("CE", "PE"):
        s = t2[t2.side == side]
        if s.empty: continue
        mid = s.day.iloc[len(s) // 2]
        rep["stage2"][side] = dict(n=len(s), mean_R=round(s.R.mean(), 3), gross_unit=round(s.gross.mean(), 2),
                                   net_unit=round(s.net1.mean(), 2), net_lot=round(s.net1.mean() * Q),
                                   total_lot=round(s.net1.sum() * Q), t=tstat(s.net1), win=round((s.net1 > 0).mean(), 3),
                                   net2_lot=round(s.net2.mean() * Q), median_mins=round(s.mins.median(), 1),
                                   first_half_lot=round(s[s.day < mid].net1.mean() * Q),
                                   second_half_lot=round(s[s.day >= mid].net1.mean() * Q))
    rep["stage2_missing_price"] = miss
    s1, s2 = rep["stage1"]["CE"], rep["stage2"].get("CE", {})
    g = dict(G1_stage1=s1["mean_R"] > 0 and (s1["t"] or 0) >= 1.65,
             G2_stage2=s2.get("net_unit", -1) > 0 and (s2.get("t") or 0) >= 1.65,
             G3_halves=s2.get("first_half_lot", -1) > 0 and s2.get("second_half_lot", -1) > 0)
    g["verdict"] = "PASS" if all(g.values()) else "FAIL"; rep["gates"] = g
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    main()
