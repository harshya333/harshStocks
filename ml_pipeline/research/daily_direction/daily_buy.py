"""Part BN - one-day CE/PE buys on a daily direction rule (trend, month turn). BUY side only.

Pre-registered in docs/SCALP_RESEARCH.md "Part BN" (15 Dec 2026) before any index history was downloaded and before
any 2024-26 number for these rules was computed.

  R-TREND  at each close t: CE if the NIFTY close is above its 200-day simple average (including t), PE if below;
           held to close t+1.
  R-TOM    CE on each turn-of-month day (the last trading day of a month and the first three of the next), entered at
           the previous close and held one day. No trade on other days.

Stage 1 (index history, one run): NIFTY 50 daily closes 17 Sep 2007 - 28 Jun 2024 (Yahoo ^NSEI, fetched only after
  the owner's yes). PASS per rule: hit >= 0.53 (TREND) / 0.55 (TOM); mean >= +0.04 % per trade-day; mean > 0 in at
  least 3 of 4 periods; 20-observation circular block bootstrap (2,000, seed 7) one-sided p <= Holm level (0.025,
  then 0.05).
Stage 2 (real option prices, one run, only for a Stage 1 PASS): option_eod 8 Jul 2024 - 14 Dec 2026. ATM (nearest 50
  to `underlying` at t) of the nearest expiry at least 10 calendar days after the exit day; buy close t + 0.50, sell
  close t+1 - 0.50; dated charges; Rs per 65 units. PASS: mean > 0, both halves > 0, mean > 0 with +-1.00 fills.
  Always-CE / always-PE with the same contracts are description only.

CLI: python -m ml_pipeline.research.daily_direction.daily_buy fetch | stage1 | stage2
"""
import json
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT

HERE = Path(__file__).resolve().parent
HIST = PROJECT_ROOT / "data" / "index_history" / "NIFTY_daily_yahoo.csv"
DB = PROJECT_ROOT / "db" / "custom.db"
REPORT1 = HERE / "part_bn_stage1_report.json"
REPORT2 = HERE / "part_bn_stage2_report.json"
S1 = ("2007-09-17", "2024-06-28")
S2 = ("2024-07-08", "2026-12-14")
HALF_END = "2025-06-30"
PERIODS = (("2008-07-01", "2011-12-31"), ("2012-01-01", "2015-12-31"), ("2016-01-01", "2019-12-31"),
           ("2020-01-01", "2024-06-28"))
HIT_MIN = {"TREND": 0.53, "TOM": 0.55}
MEAN_MIN_PCT = 0.04
HOLM = (0.025, 0.05)
FILL, FILL_HI, Q, MIN_GAP_DAYS = 0.50, 1.00, 65, 10
IST = timezone(timedelta(hours=5, minutes=30))


# --- data ---------------------------------------------------------------------------------------------------------
def fetch(end: str = S2[1]) -> dict:
    """NIFTY 50 daily bars from Yahoo Finance (^NSEI), Sep 2007 .. end. Run only after the owner's yes."""
    import urllib.request
    p1 = int(datetime(2007, 9, 1, tzinfo=timezone.utc).timestamp())
    p2 = int(datetime.fromisoformat(end).replace(tzinfo=timezone.utc).timestamp()) + 2 * 86400
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI"
           f"?period1={p1}&period2={p2}&interval=1d&events=history")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.loads(r.read().decode("utf-8"))["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({"date": [datetime.fromtimestamp(t, IST).date().isoformat() for t in res["timestamp"]],
                       "open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"]})
    df = df.dropna(subset=["close"]).drop_duplicates("date", keep="last").sort_values("date")
    df = df[df["date"] <= end]
    HIST.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(HIST, index=False)
    return {"rows": int(len(df)), "first": df["date"].iloc[0], "last": df["date"].iloc[-1], "file": str(HIST)}


def _load_hist() -> pd.Series:
    df = pd.read_csv(HIST, dtype={"date": str})
    return df.set_index("date")["close"].astype(float).sort_index()


# --- rules --------------------------------------------------------------------------------------------------------
def trend_positions(close: pd.Series) -> pd.Series:
    """+1 (CE) / -1 (PE) decided at each close t from the 200-day simple average including t; NaN before 200 closes."""
    sma = close.rolling(200, min_periods=200).mean()
    return np.sign(close - sma).where(sma.notna())


def tom_days(dates) -> set:
    """Turn-of-month days from a trading-day list: the last trading day of each month and the first three of the next.
    A month's first days count only if the previous month is in the list, and its last day only if the next month is,
    so the list's edges never create false turn days."""
    d = pd.Series(sorted(set(dates)))
    per = pd.PeriodIndex(d, freq="M")
    months = list(dict.fromkeys(per))
    by = {m: d[np.asarray(per == m)].tolist() for m in months}
    out = set()
    for i, m in enumerate(months):
        if i > 0 and months[i - 1] == m - 1:
            out.update(by[m][:3])
        if i + 1 < len(months) and months[i + 1] == m + 1:
            out.add(by[m][-1])
    return out


def directional_returns(close: pd.Series) -> dict:
    """Per rule: position x index return of day d. TREND's position is decided at close d-1; the month turn is known in
    advance (holidays are published a year ahead)."""
    ret = close.pct_change()
    tr = trend_positions(close).shift(1)
    tom = tom_days(close.index)
    pt = pd.Series([1.0 if d in tom else np.nan for d in close.index], index=close.index)
    return {"TREND": (tr * ret).where(tr.notna() & (tr != 0)), "TOM": pt * ret}


# --- statistics ---------------------------------------------------------------------------------------------------
def block_boot_p(x, block: int = 20, n: int = 2000, seed: int = 7) -> float:
    """One-sided bootstrap p for mean > 0: share of circular-block resampled means <= 0."""
    x = np.asarray(x, float)
    m = len(x)
    if m < 2:
        return float("nan")
    rng = np.random.default_rng(seed)
    k = int(np.ceil(m / block))
    starts = rng.integers(0, m, (n, k))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % m
    means = x[idx.reshape(n, -1)[:, :m]].mean(1)
    return float((means <= 0).mean())


def rule_stats(r: pd.Series, name: str) -> dict:
    r = r.dropna()
    nz = r[r != 0]
    per = []
    for a, b in PERIODS:
        x = r[(r.index >= a) & (r.index <= b)]
        per.append({"from": a, "to": b, "n": int(len(x)), "mean_pct": round(float(x.mean()) * 100, 4) if len(x) else None})
    return {"n": int(len(r)), "hit": float((nz > 0).mean()) if len(nz) else None,
            "mean_pct": float(r.mean()) * 100 if len(r) else None, "periods": per,
            "periods_pos": int(sum(1 for p in per if (p["mean_pct"] or 0) > 0)),
            "p_boot": block_boot_p(r.to_numpy()), "hit_min": HIT_MIN[name]}


# --- Stage 1 ------------------------------------------------------------------------------------------------------
def stage1() -> dict:
    assert not REPORT1.exists(), "Part BN Stage 1 already run once"
    close = _load_hist()
    rows = directional_returns(close)
    st = {k: rule_stats(v[(v.index >= S1[0]) & (v.index <= S1[1])], k) for k, v in rows.items()}
    holm_ok = {k: False for k in st}
    for lvl, k in zip(HOLM, sorted(st, key=lambda k: st[k]["p_boot"])):
        if st[k]["p_boot"] <= lvl:
            holm_ok[k] = True
        else:
            break
    for k, s in st.items():
        chk = {"hit": (s["hit"] or 0) >= s["hit_min"], "mean>=0.04%": (s["mean_pct"] or -1) >= MEAN_MIN_PCT,
               "periods>=3of4": s["periods_pos"] >= 3, "holm": holm_ok[k]}
        s["checks"] = chk
        s["verdict"] = "PASS" if all(chk.values()) else "FAIL"
    rep = {"protocol": "SCALP_RESEARCH Part BN Stage 1", "window": S1, "rows_in_file": int(len(close)),
           "file_first": close.index[0], "file_last": close.index[-1], "rules": st}
    REPORT1.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


# --- Stage 2 ------------------------------------------------------------------------------------------------------
def _eod_rows() -> pd.DataFrame:
    c = sqlite3.connect(str(DB))
    cur = c.execute("select date, expiry, strike, optionType, close, volume, underlying from option_eod "
                    "where date between ? and ?", S2)
    df = pd.DataFrame(cur.fetchall(), columns=["date", "expiry", "strike", "type", "close", "volume", "underlying"])
    c.close()
    return df


def trade_net(p0: float, p1: float, day: str, fill: float) -> float:
    """Rs per 65 units: buy at close t + fill, sell at close t+1 - fill (floored at 0.05), dated charges."""
    buy, sell = p0 + fill, max(p1 - fill, 0.05)
    return (sell - buy - float(costs.charges_per_unit(buy, sell, day, Q))) * Q


def pick_expiry(expiries, exit_day: str):
    """Nearest expiry at least MIN_GAP_DAYS calendar days after the exit day, or None."""
    lim = (date.fromisoformat(exit_day) + timedelta(days=MIN_GAP_DAYS)).isoformat()
    ok = sorted(e for e in expiries if e >= lim)
    return ok[0] if ok else None


def _summary(x: pd.DataFrame) -> dict:
    v = x["net"].to_numpy(float)
    if not len(v):
        return {"n": 0}
    h1, h2 = x[x["day"] <= HALF_END]["net"], x[x["day"] > HALF_END]["net"]
    rng = np.random.default_rng(7)
    return {"n": int(len(v)), "mean": float(v.mean()), "median": float(np.median(v)),
            "half1": float(h1.mean()) if len(h1) else None, "half2": float(h2.mean()) if len(h2) else None,
            "mean_fill1": float(x["net_hi"].mean()), "win": float((v > 0).mean()), "total": float(v.sum()),
            "worst": float(v.min()), "best": float(v.max()),
            "boot5": float(np.quantile(v[rng.integers(0, len(v), (2000, len(v)))].mean(1), 0.05)) if len(v) > 1 else None,
            "by_month": {m: round(float(g["net"].mean())) for m, g in x.assign(m=x["day"].str[:7]).groupby("m")}}


def stage2() -> dict:
    assert not REPORT2.exists(), "Part BN Stage 2 already run once"
    s1 = json.loads(REPORT1.read_text(encoding="utf-8"))
    rules = [k for k, v in s1["rules"].items() if v["verdict"] == "PASS"]
    if not rules:
        return {"verdict": "NOT_RUN", "reason": "no rule passed Stage 1"}
    eod = _eod_rows()
    px = {(r.date, r.expiry, float(r.strike), r.type): (float(r.close or 0), float(r.volume or 0))
          for r in eod.itertuples(index=False)}
    days = sorted(eod["date"].unique())
    und = eod.groupby("date")["underlying"].first().astype(float)
    exps = eod.groupby("date")["expiry"].apply(lambda s: sorted(set(s)))
    close = _load_hist()
    pos_tr = trend_positions(close)
    tom = tom_days(sorted(set(close.index) | set(days)))
    mism = [{"day": d, "yahoo": round(float(close[d]), 2), "underlying": round(float(und[d]), 2)}
            for d in days if d in close.index and abs(float(close[d]) / float(und[d]) - 1) > 0.002]
    trades, skipped = [], []
    for i, t in enumerate(days[:-1]):
        t1 = days[i + 1]
        K = float(int(round(float(und[t]) / 50.0) * 50))
        exp = pick_expiry(exps[t], t1)
        cand = {"ALWAYS_CE": "CE", "ALWAYS_PE": "PE"}
        if "TREND" in rules and t in pos_tr.index and pos_tr[t] in (1.0, -1.0):
            cand["TREND"] = "CE" if pos_tr[t] > 0 else "PE"
        if "TOM" in rules and t1 in tom:
            cand["TOM"] = "CE"
        for rule, right in cand.items():
            a, b = px.get((t, exp, K, right)), px.get((t1, exp, K, right))
            if exp is None or a is None or b is None or min(a[0], b[0], a[1], b[1]) <= 0:
                skipped.append({"rule": rule, "day": t})
                continue
            trades.append({"rule": rule, "day": t, "exit": t1, "right": right, "K": K, "expiry": exp, "buy": a[0],
                           "sell": b[0], "net": trade_net(a[0], b[0], t, FILL), "net_hi": trade_net(a[0], b[0], t, FILL_HI)})
    T = pd.DataFrame(trades)
    out = {}
    for rule in rules + ["ALWAYS_CE", "ALWAYS_PE"]:
        st = _summary(T[T["rule"] == rule]) if len(T) else {"n": 0}
        if rule in rules:
            chk = {"mean>0": (st.get("mean") or -1) > 0,
                   "both_halves>0": (st.get("half1") or -1) > 0 and (st.get("half2") or -1) > 0,
                   "fill1>0": (st.get("mean_fill1") or -1) > 0}
            st["checks"] = chk
            st["verdict"] = "PASS" if all(chk.values()) else "FAIL"
        out[rule] = st
    rep = {"protocol": "SCALP_RESEARCH Part BN Stage 2", "window": S2, "rules_from_stage1": rules, "results": out,
           "skipped": pd.DataFrame(skipped).groupby("rule").size().to_dict() if skipped else {},
           "yahoo_vs_underlying_mismatch_over_0.2pct": mism[:50], "mismatch_count": len(mism),
           "trades": T[T["rule"].isin(rules)].round(2).to_dict("records") if len(T) else []}
    REPORT2.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch":
        print(json.dumps(fetch()))
    elif cmd == "stage1":
        r = stage1()
        print(json.dumps({k: {x: r["rules"][k][x] for x in ("n", "hit", "mean_pct", "periods_pos", "p_boot", "checks",
                                                              "verdict")} for k in r["rules"]}, indent=1))
    elif cmd == "stage2":
        r = stage2()
        print(json.dumps({k: v for k, v in r.items() if k != "trades"}, indent=1))
    else:
        print(__doc__)
