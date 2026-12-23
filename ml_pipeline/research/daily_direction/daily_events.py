"""Part BO - one-day CE buys after panic days, losing streaks and before holidays. BUY side only.

Pre-registered in docs/SCALP_RESEARCH.md "Part BO" (15 Dec 2026) before any number for these rules was computed.

  R-DROP    CE at close t if day t's return <= -1.5 x the sd of the 20 daily returns before day t.
  R-STREAK  CE at close t if day t is at least the 4th down close in a row.
  R-PREHOL  CE at close t if day t+1 is the last trading day before a weekday market holiday.
Each held to close t+1.

Stage 1: Yahoo ^NSEI, entries 17 Sep 2007 - 27 Jun 2024. PASS per rule: hit >= 0.55, mean >= +0.06 %, mean > 0 in
  >= 3 of 4 periods, 20-observation block bootstrap one-sided p <= Holm level for three rules.
Stage 2 (Stage 1 passers only): option_eod 8 Jul 2024 - 14 Dec 2026 with Part BN's contracts and costs. PASS: >= 20
  trades, mean > 0, both halves > 0, mean > 0 with +-1.00 fills.

CLI: python -m ml_pipeline.research.daily_direction.daily_events stage1 | stage2
"""
import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline.research.daily_direction import daily_buy as bn

REPORT1 = bn.HERE / "part_bo_stage1_report.json"
REPORT2 = bn.HERE / "part_bo_stage2_report.json"
HIT_MIN, MEAN_MIN_PCT, MIN_TRADES = 0.55, 0.06, 20
HOLM = (0.05 / 3, 0.05 / 2, 0.05)


def signal_days(close: pd.Series, calendar=None) -> dict:
    """Per rule, the entry days t (decided at close t; the trade is close t -> next trading day's close)."""
    cal = sorted(set(calendar if calendar is not None else close.index))
    ret = close.pct_change()
    sd = ret.shift(1).rolling(20, min_periods=20).std()
    drop = set(ret.index[(ret <= -1.5 * sd) & sd.notna()])
    down = (ret < 0).astype(int)
    run = down.groupby((down != down.shift()).cumsum()).cumsum() * down
    streak = set(run.index[run >= 4])
    nxt = dict(zip(cal[:-1], cal[1:]))
    pre = set()
    for a, b in nxt.items():            # b = the day after a; pre-holiday if a weekday is missing between b and its next
        c = nxt.get(b)
        if c is not None and any(b < d < c for d in pd.bdate_range(b, c).strftime("%Y-%m-%d")):
            pre.add(a)
    return {"DROP": drop, "STREAK": streak, "PREHOL": pre}


def next_day_returns(close: pd.Series, calendar=None) -> dict:
    """Per rule, the close t -> next close return for each entry day t (indexed by t)."""
    sig = signal_days(close, calendar)
    nr = close.pct_change().shift(-1)
    return {k: nr[nr.index.isin(v)].dropna() for k, v in sig.items()}


def stats(r: pd.Series) -> dict:
    nz = r[r != 0]
    per = []
    for a, b in bn.PERIODS:
        x = r[(r.index >= a) & (r.index <= b)]
        per.append({"from": a, "to": b, "n": int(len(x)), "mean_pct": round(float(x.mean()) * 100, 4) if len(x) else None})
    return {"n": int(len(r)), "hit": float((nz > 0).mean()) if len(nz) else None,
            "mean_pct": float(r.mean()) * 100 if len(r) else None, "periods": per,
            "periods_pos": int(sum(1 for p in per if (p["mean_pct"] or 0) > 0)),
            "p_boot": bn.block_boot_p(r.to_numpy())}


def stage1() -> dict:
    assert not REPORT1.exists(), "Part BO Stage 1 already run once"
    close = bn._load_hist()
    st = {k: stats(v[(v.index >= bn.S1[0]) & (v.index < bn.S1[1])]) for k, v in next_day_returns(close).items()}
    holm = {k: False for k in st}
    for lvl, k in zip(HOLM, sorted(st, key=lambda k: st[k]["p_boot"])):
        if st[k]["p_boot"] <= lvl:
            holm[k] = True
        else:
            break
    for k, s in st.items():
        chk = {"hit>=0.55": (s["hit"] or 0) >= HIT_MIN, "mean>=0.06%": (s["mean_pct"] or -1) >= MEAN_MIN_PCT,
               "periods>=3of4": s["periods_pos"] >= 3, "holm": holm[k]}
        s["checks"] = chk
        s["verdict"] = "PASS" if all(chk.values()) else "FAIL"
    rep = {"protocol": "SCALP_RESEARCH Part BO Stage 1", "entries": [bn.S1[0], "2024-06-27"], "rules": st}
    REPORT1.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


def stage2() -> dict:
    assert not REPORT2.exists(), "Part BO Stage 2 already run once"
    s1 = json.loads(REPORT1.read_text(encoding="utf-8"))
    rules = [k for k, v in s1["rules"].items() if v["verdict"] == "PASS"]
    if not rules:
        return {"verdict": "NOT_RUN", "reason": "no rule passed Stage 1"}
    eod = bn._eod_rows()
    px = {(r.date, r.expiry, float(r.strike), r.type): (float(r.close or 0), float(r.volume or 0))
          for r in eod.itertuples(index=False)}
    days = sorted(eod["date"].unique())
    und = eod.groupby("date")["underlying"].first().astype(float)
    exps = eod.groupby("date")["expiry"].apply(lambda s: sorted(set(s)))
    y = bn._load_hist()
    idx = pd.concat([y[y.index < days[0]], und]).sort_index()
    idx = idx[~idx.index.duplicated(keep="last")]
    sig = signal_days(idx, list(idx.index))
    trades, skipped = [], 0
    for i, t in enumerate(days[:-1]):
        t1 = days[i + 1]
        for rule in rules:
            if t not in sig[rule]:
                continue
            K = float(int(round(float(und[t]) / 50.0) * 50))
            exp = bn.pick_expiry(exps[t], t1)
            a, b = px.get((t, exp, K, "CE")), px.get((t1, exp, K, "CE"))
            if exp is None or a is None or b is None or min(a[0], b[0], a[1], b[1]) <= 0:
                skipped += 1
                continue
            trades.append({"rule": rule, "day": t, "exit": t1, "K": K, "expiry": exp, "buy": a[0], "sell": b[0],
                           "idx_ret_pct": round((float(und[t1]) / float(und[t]) - 1) * 100, 3),
                           "net": bn.trade_net(a[0], b[0], t, bn.FILL), "net_hi": bn.trade_net(a[0], b[0], t, bn.FILL_HI)})
    T = pd.DataFrame(trades)
    out = {}
    for rule in rules:
        x = T[T["rule"] == rule] if len(T) else T
        st = bn._summary(x) if len(x) else {"n": 0}
        chk = {"n>=20": st.get("n", 0) >= MIN_TRADES, "mean>0": (st.get("mean") or -1) > 0,
               "both_halves>0": (st.get("half1") or -1) > 0 and (st.get("half2") or -1) > 0,
               "fill1>0": (st.get("mean_fill1") or -1) > 0}
        st["checks"] = chk
        st["verdict"] = "PASS" if all(chk.values()) else ("TOO_FEW" if not chk["n>=20"] else "FAIL")
        out[rule] = st
    rep = {"protocol": "SCALP_RESEARCH Part BO Stage 2", "window": bn.S2, "rules_from_stage1": rules, "results": out,
           "skipped": skipped, "trades": T.round(2).to_dict("records") if len(T) else []}
    REPORT2.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "stage1":
        r = stage1()
        print(json.dumps({k: {x: r["rules"][k][x] for x in ("n", "hit", "mean_pct", "periods_pos", "p_boot", "checks",
                                                              "verdict")} for k in r["rules"]}, indent=1))
    elif cmd == "stage2":
        r = stage2()
        print(json.dumps({k: v for k, v in r.items() if k != "trades"}, indent=1))
    else:
        print(__doc__)
