"""
NIFTY option pricing + calibration from REAL premiums (Step 1).
================================================================
Why: a NIFTY direction call only pays an option buyer if the premium moves enough to beat theta, IV
changes and costs. Earlier backtests used "0.5 x index points − 5" — measured to overstate wins by
~3.4 pts and understate losses by ~3.5 pts per trade. This module prices options the way the market does,
with parameters measured from real premiums:

* Black-76 on the synthetic FORWARD (from put-call parity), so interest/dividend carry is handled.
* Time to expiry in TRADING-DAY units with a session-theta share `s`:
      T = (s * minutes_left_in_session/375 + sessions_after_today_until_expiry) / 252
  s = 1  -> all decay happens during market hours (worst case for intraday buyers)
  s ≈ .26-> decay spread over the calendar day (overnight decay shows up in the opening price)
  `s` is FITTED from 1-minute option candles (option_history.option_candles): the value of s that makes
  implied volatility show no systematic intraday or overnight drift.
* IV = India VIX (prior close) x ratio(days-to-expiry) x skew(moneyness), ratios fitted from NSE bhavcopy.

CLI: python -m ml_pipeline.option_pricing calibrate      -> models/option_calibration.json + report
"""
import json
import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy.special import ndtr
from scipy.stats import norm

from .config import PROJECT_ROOT, MODELS_DIR
from .db_manager import get_connection

logger = logging.getLogger("OptionPricing")
CAL_PATH = MODELS_DIR / "option_calibration.json"
SESSION_MIN = 375.0
YEAR_SESSIONS = 252.0
VIX_TOKEN = "99926017"

DEFAULT_CAL = {"session_theta_share": 1.0, "iv_ratio_by_dte": {}, "skew": {}, "carry_annual": 0.06,
               "half_spread_pts": 0.5, "calibrated": False}


# ─── Black-76 ───────────────────────────────────────────────────────────────
def b76(F, K, T, sigma, cp):
    """cp: +1 call, -1 put. Arrays OK. Undiscounted (weekly options: discounting < 0.1%)."""
    F, K, T, sigma, cp = map(np.asarray, (F, K, T, sigma, cp))
    T = np.maximum(T, 1e-8)
    sig = np.maximum(sigma, 1e-4)
    v = sig * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * v * v) / v
    d2 = d1 - v
    # ndtr is the function scipy's norm.cdf evaluates (bit-identical results), without norm.cdf's per-call
    # argument handling (~40 us). implied_vol calls b76 60 times per option, and the /scalping page's option board
    # solved 20 IVs every second: 0.12 s of CPU per poll inside the live server (review 10 Dec).
    call = F * ndtr(d1) - K * ndtr(d2)
    put = K * ndtr(-d2) - F * ndtr(-d1)
    return np.where(cp > 0, call, put)


def b76_greeks(F, K, T, sigma, cp):
    T = max(float(T), 1e-8)
    v = max(float(sigma), 1e-4) * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * v * v) / v
    delta = norm.cdf(d1) if cp > 0 else norm.cdf(d1) - 1
    gamma = norm.pdf(d1) / (F * v)
    vega = F * norm.pdf(d1) * np.sqrt(T) / 100            # per 1 vol point
    theta_day = -F * norm.pdf(d1) * sigma / (2 * np.sqrt(T)) / YEAR_SESSIONS   # per trading session
    return {"delta": float(delta), "gamma": float(gamma), "vega": float(vega), "theta_session": float(theta_day)}


def implied_vol(price, F, K, T, cp, lo=0.01, hi=3.0, it=60):
    """Vectorised bisection. NaN where price is outside no-arbitrage bounds."""
    price, F, K, T, cp = map(lambda a: np.asarray(a, float), (price, F, K, T, cp))
    intrinsic = np.where(cp > 0, np.maximum(F - K, 0), np.maximum(K - F, 0))
    a = np.full(np.broadcast(price, F).shape, lo)
    b = np.full_like(a, hi)
    for _ in range(it):
        m = 0.5 * (a + b)
        too_high = b76(F, K, T, m, cp) > price
        b = np.where(too_high, m, b)
        a = np.where(too_high, a, m)
    iv = 0.5 * (a + b)
    bad = (price <= intrinsic + 0.05) | (iv >= hi * 0.999) | (iv <= lo * 1.001) | ~np.isfinite(price)
    return np.where(bad, np.nan, iv)


# ─── calendar of sessions ───────────────────────────────────────────────────
class SessionCalendar:
    """Trading sessions: past = days with NIFTY candles; future = weekdays minus NSE holidays known
    from the event calendar (if any)."""

    def __init__(self):
        conn = get_connection()
        days = [r[0] for r in conn.execute("SELECT DISTINCT substr(timestamp,1,10) FROM candles "
                                           "WHERE symbol='NIFTY' AND timeframe='FIVE_MINUTE'").fetchall()]
        conn.close()
        self.past = sorted(date.fromisoformat(d) for d in days)
        self.last = self.past[-1] if self.past else date.today()
        self.set = set(self.past)

    def is_session(self, d: date) -> bool:
        if d <= self.last:
            return d in self.set
        return d.weekday() < 5

    def sessions_between(self, d0: date, d1: date) -> int:
        """Number of sessions s with d0 < s <= d1."""
        if d1 <= d0:
            return 0
        n, d = 0, d0 + timedelta(days=1)
        while d <= d1:
            n += self.is_session(d)
            d += timedelta(days=1)
        return n


def tau(ts: datetime, expiry: date, cal: SessionCalendar, s: float) -> float:
    """Time to expiry (years, trading-day units) at timestamp ts with session-theta share s."""
    if ts.date() > expiry:
        return 0.0
    close = ts.replace(hour=15, minute=30, second=0, microsecond=0)
    mins_left = min(max((close - ts).total_seconds() / 60.0, 0.0), SESSION_MIN)
    n_after = cal.sessions_between(ts.date(), expiry)
    return (s * mins_left / SESSION_MIN + n_after) / YEAR_SESSIONS


# ─── data helpers ───────────────────────────────────────────────────────────
def ensure_vix_history(client=None) -> pd.Series:
    """India VIX daily closes from Angel (token 99926017), cached in candles(symbol='INDIAVIX', 'ONE_DAY')."""
    conn = get_connection()
    rows = conn.execute("SELECT timestamp, close FROM candles WHERE symbol='INDIAVIX' AND timeframe='ONE_DAY' ORDER BY 1").fetchall()
    conn.close()
    have = pd.Series({pd.Timestamp(t).normalize(): c for t, c in rows}, dtype=float)
    if len(have) and have.index[-1].date() >= date.today() - timedelta(days=4):
        return have
    from .option_history import _post
    if client is None:
        from .live_data_feeder import _get_client
        client = _get_client()
    if client is None:
        return have
    data = _post(client, "getCandleData", {"exchange": "NSE", "symboltoken": VIX_TOKEN, "interval": "ONE_DAY",
                                           "fromdate": "2024-01-01 09:15", "todate": date.today().strftime("%Y-%m-%d 15:30")})
    if not data:
        return have
    df = pd.DataFrame([r[:6] for r in data], columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"]).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None).dt.normalize()
    from .db_manager import save_candles
    save_candles(df, symbol="INDIAVIX", timeframe="ONE_DAY")
    return df.set_index("timestamp")["close"].astype(float)


def load_eod(d0: Optional[str] = None) -> pd.DataFrame:
    conn = get_connection()
    q = "SELECT * FROM option_eod WHERE optionType IN ('CE','PE')" + (f" AND date >= '{d0}'" if d0 else "")
    df = pd.read_sql(q, conn)
    conn.close()
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df["expiry"] = pd.to_datetime(df["expiry"]).dt.date
    return df


def parity_forward(chain: pd.DataFrame, price_col: str = "close") -> Optional[float]:
    """Synthetic forward from the strike where |C-P| is smallest:  F = K + C - P."""
    p = chain.pivot_table(index="strike", columns="optionType", values=price_col, aggfunc="last").dropna()
    p = p[(p.get("CE", 0) > 0.5) & (p.get("PE", 0) > 0.5)] if {"CE", "PE"} <= set(p.columns) else p.iloc[0:0]
    if p.empty:
        return None
    k = (p["CE"] - p["PE"]).abs().idxmin()
    return float(k + p.loc[k, "CE"] - p.loc[k, "PE"])


# ─── calibration 1: IV vs VIX by days-to-expiry, skew, carry (bhavcopy closes; convention-free) ──
def calibrate_eod(vix: pd.Series, cal: SessionCalendar) -> Dict:
    eod = load_eod()
    eod = eod[(eod["close"] > 0) & (eod["volume"] > 0)]
    out_rows, skew_rows, carry = [], [], []
    for (d, e), ch in eod.groupby(["date", "expiry"]):
        n = cal.sessions_between(d, e)
        if n < 1 or n > 25:
            continue
        F = parity_forward(ch)
        S = float(ch["underlying"].iloc[0])
        if F is None or not np.isfinite(S) or S <= 0:
            continue
        T = n / YEAR_SESSIONS
        carry.append(np.log(F / S) / max((e - d).days / 365.0, 1 / 365))
        atm = ch.iloc[(ch["strike"] - F).abs().argsort()[:4]]
        ivs = implied_vol(atm["close"], F, atm["strike"], T, np.where(atm["optionType"] == "CE", 1, -1))
        iv_atm = float(np.nanmean(ivs)) if np.isfinite(ivs).any() else np.nan
        v = vix.get(pd.Timestamp(d))
        if not np.isfinite(iv_atm) or v is None or not np.isfinite(v):
            continue
        out_rows.append({"date": d, "expiry": e, "dte": n, "iv_atm": iv_atm, "vix": v / 100.0})
        # skew: OTM strikes 1..6 steps away (50 pts), CE above F and PE below F
        for side, sgn in (("CE", 1), ("PE", -1)):
            o = ch[(ch["optionType"] == side) & ((ch["strike"] - F) * sgn > 0)].copy()
            o["steps"] = ((o["strike"] - F).abs() / 50.0).round().astype(int)
            o = o[(o["steps"] >= 1) & (o["steps"] <= 6)]
            if o.empty:
                continue
            iv = implied_vol(o["close"], F, o["strike"], T, sgn)
            for st, x in zip(o["steps"], iv):
                if np.isfinite(x):
                    skew_rows.append({"dte": n, "side": side, "steps": int(st), "ratio": x / iv_atm})
    r = pd.DataFrame(out_rows)
    r["ratio"] = r["iv_atm"] / r["vix"]
    r["dte_b"] = r["dte"].clip(upper=10)
    by_dte = r.groupby("dte_b")["ratio"].median()
    sk = pd.DataFrame(skew_rows)
    sk["dte_b"] = np.where(sk["dte"] <= 1, "1", np.where(sk["dte"] <= 3, "2-3", "4+"))
    skew = sk.groupby(["dte_b", "side", "steps"])["ratio"].median()
    return {"iv_ratio_by_dte": {str(int(k)): round(float(v), 4) for k, v in by_dte.items()},
            "iv_ratio_n": {str(int(k)): int(v) for k, v in r.groupby("dte_b").size().items()},
            "iv_ratio_iqr": {str(int(k)): [round(float(a), 3), round(float(b), 3)] for k, (a, b) in
                             r.groupby("dte_b")["ratio"].quantile([.25, .75]).unstack().iterrows()},
            "skew": {f"{a}|{b}|{c}": round(float(v), 4) for (a, b, c), v in skew.items()},
            "carry_annual": round(float(np.nanmedian(carry)), 4),
            "eod_days": int(r["date"].nunique())}


def calibrate_side_iv(vix: pd.Series, cal: SessionCalendar, carry: float) -> Dict:
    """IV ratio to VIX for the ATM-by-SPOT strike, separately for CE and PE, using exactly the forward the
    Pricer uses (spot x carry). Real NIFTY puts trade richer than calls; one shared ratio under-priced ATM
    PE by ~14 pts on real 1-min premiums."""
    eod = load_eod()
    eod = eod[(eod["close"] > 0) & (eod["volume"] > 0)]
    rows = []
    for (d, e), ch in eod.groupby(["date", "expiry"]):
        n = cal.sessions_between(d, e)
        if n < 1 or n > 25:
            continue
        S = float(ch["underlying"].iloc[0])
        v = vix.get(pd.Timestamp(d))
        if not np.isfinite(S) or S <= 0 or v is None or not np.isfinite(v):
            continue
        K = round(S / 50) * 50
        F = S * np.exp(carry * max((e - d).days, 0) / 365.0)
        for side, cp in (("CE", 1), ("PE", -1)):
            r = ch[(ch["strike"] == K) & (ch["optionType"] == side)]
            if r.empty:
                continue
            iv = implied_vol(r["close"].iloc[0], F, K, n / YEAR_SESSIONS, cp)
            if np.isfinite(iv):
                rows.append({"side": side, "dte": min(n, 10), "ratio": float(iv) / (v / 100.0)})
    r = pd.DataFrame(rows)
    out = {}
    for side, g in r.groupby("side"):
        out[side] = {str(int(k)): round(float(x), 4) for k, x in g.groupby("dte")["ratio"].median().items()}
    return out


# ─── calibration 2: session-theta share s from 1-minute option candles ───────
def _minute_panel() -> pd.DataFrame:
    conn = get_connection()
    oc = pd.read_sql("SELECT timestamp, expiry, strike, optionType, close, volume FROM option_candles", conn)
    idx = pd.read_sql("SELECT timestamp, close AS spot FROM candles WHERE symbol='NIFTY' AND timeframe='ONE_MINUTE'", conn)
    conn.close()
    oc["timestamp"] = pd.to_datetime(oc["timestamp"])
    idx["timestamp"] = pd.to_datetime(idx["timestamp"])
    oc["expiry"] = pd.to_datetime(oc["expiry"]).dt.date
    return oc.merge(idx, on="timestamp", how="inner")


def straddle_points(panel: pd.DataFrame, times=("09:20", "10:30", "12:00", "13:30", "15:25")) -> pd.DataFrame:
    """For each expiry/day/time: ATM straddle (strike nearest spot at that minute, both legs traded),
    forward from parity, and the minute's spot."""
    p = panel[panel["timestamp"].dt.strftime("%H:%M").isin(times)].copy()
    rows = []
    for (ts, e), g in p.groupby(["timestamp", "expiry"]):
        piv = g.pivot_table(index="strike", columns="optionType", values="close", aggfunc="last").dropna()
        if not {"CE", "PE"} <= set(piv.columns) or piv.empty:
            continue
        spot = float(g["spot"].iloc[0])
        k = piv.index[np.argmin(np.abs(piv.index - spot))]
        if abs(k - spot) > 60:
            continue
        c, pp = float(piv.loc[k, "CE"]), float(piv.loc[k, "PE"])
        rows.append({"ts": ts, "expiry": e, "K": float(k), "C": c, "P": pp, "F": k + c - pp, "spot": spot})
    return pd.DataFrame(rows)


def fit_session_share(cal: SessionCalendar, grid=np.round(np.arange(0.0, 1.01, 0.05), 2)) -> Dict:
    """For each s: implied vol of the ATM straddle at 09:20 and 15:25 each day, and next morning.
    True s => no SYSTEMATIC intraday or overnight IV drift. Reports drift per s and the minimiser."""
    panel = _minute_panel()
    if panel.empty:
        return {"error": "no option_candles joined with NIFTY 1-min candles"}
    sp = straddle_points(panel, times=("09:20", "15:14"))   # NSE closing session (15:15-15:27) has no 1-min index bars
    if sp.empty:
        return {"error": "no ATM straddles"}
    sp["day"] = sp["ts"].dt.date
    sp["hm"] = sp["ts"].dt.strftime("%H:%M")
    sp["n"] = [cal.sessions_between(d, e) for d, e in zip(sp["day"], sp["expiry"])]
    res = []
    for s in grid:
        T = np.array([tau(t.to_pydatetime(), e, cal, s) for t, e in zip(sp["ts"], sp["expiry"])])
        ivc = implied_vol(sp["C"], sp["F"], sp["K"], T, 1)
        ivp = implied_vol(sp["P"], sp["F"], sp["K"], T, -1)
        sp[f"iv_{s}"] = np.nanmean(np.vstack([ivc, ivp]), axis=0)
    out = {}
    keys = sp.set_index(["expiry", "day", "hm"])
    days = sorted(sp["day"].unique())
    for s in grid:
        col = f"iv_{s}"
        intr, ovn = [], []
        for e in sp["expiry"].unique():
            for i, d in enumerate(days):
                try:
                    a = keys.loc[(e, d, "09:20"), col]
                    b = keys.loc[(e, d, "15:14"), col]
                    intr.append(b - a)
                    if i + 1 < len(days) and days[i + 1] <= e:
                        c = keys.loc[(e, days[i + 1], "09:20"), col]
                        ovn.append(c - b)
                except KeyError:
                    continue
        intr, ovn = np.array(intr, float), np.array(ovn, float)
        intr, ovn = intr[np.isfinite(intr)], ovn[np.isfinite(ovn)]
        out[float(s)] = {"intraday_iv_drift": float(np.mean(intr)) if len(intr) else np.nan,
                         "overnight_iv_drift": float(np.mean(ovn)) if len(ovn) else np.nan,
                         "n_intraday": int(len(intr)), "n_overnight": int(len(ovn))}
    # minimise squared mean drifts (both should be ~0 under the right convention)
    best = min(out, key=lambda s: (out[s]["intraday_iv_drift"] or 0) ** 2 + (out[s]["overnight_iv_drift"] or 0) ** 2
               if np.isfinite(out[s]["intraday_iv_drift"]) and np.isfinite(out[s]["overnight_iv_drift"]) else 1e9)
    by_dte = {}
    for s in (1.0, round(best, 2)):
        col = f"iv_{s}"
        g = sp[sp["hm"] == "09:20"][["expiry", "day", "n", col]].merge(
            sp[sp["hm"] == "15:14"][["expiry", "day", col]], on=["expiry", "day"], suffixes=("_am", "_pm"))
        g["drift"] = g[f"{col}_pm"] - g[f"{col}_am"]
        by_dte[str(s)] = g.groupby(g["n"].clip(upper=6))["drift"].agg(["mean", "count"]).round(4).to_dict("index")
    return {"grid": out, "best_s": float(best), "intraday_drift_by_dte": by_dte,
            "days": [str(d) for d in days], "expiries": sorted(str(e) for e in sp["expiry"].unique())}


# ─── calibrated pricer used by the backtester ───────────────────────────────
class Pricer:
    def __init__(self, calib: Optional[Dict] = None, cal: Optional[SessionCalendar] = None, vix: Optional[pd.Series] = None):
        self.c = calib or load_calibration()
        self.cal = cal or SessionCalendar()
        self.vix = vix if vix is not None else ensure_vix_history()
        self.s = float(self.c.get("session_theta_share", 1.0))

    def iv(self, day: date, dte: int, moneyness_steps: int, side: str) -> float:
        prev = self.vix[self.vix.index < pd.Timestamp(day)]
        v = float(prev.iloc[-1]) / 100.0 if len(prev) else 0.14
        key = str(int(min(max(dte, 1), 10)))
        ratio = (self.c.get("iv_ratio_side", {}).get(side, {}).get(key)
                 or self.c.get("iv_ratio_by_dte", {}).get(key, 1.0))
        b = "1" if dte <= 1 else ("2-3" if dte <= 3 else "4+")
        sk = 1.0
        if moneyness_steps > 0:     # OTM
            sk = self.c.get("skew", {}).get(f"{b}|{side}|{min(moneyness_steps, 6)}", 1.0)
        return v * ratio * sk

    def price(self, ts: datetime, spot: float, K: float, expiry: date, side: str, iv: float) -> float:
        T = tau(ts, expiry, self.cal, self.s)
        if T <= 0:
            return max(spot - K, 0) if side == "CE" else max(K - spot, 0)
        F = spot * np.exp(self.c.get("carry_annual", 0.06) * max((expiry - ts.date()).days, 0) / 365.0)
        return float(b76(F, K, T, iv, 1 if side == "CE" else -1))


def load_calibration() -> Dict:
    if CAL_PATH.exists():
        return {**DEFAULT_CAL, **json.loads(CAL_PATH.read_text())}
    return dict(DEFAULT_CAL)


def calibrate() -> Dict:
    cal = SessionCalendar()
    vix = ensure_vix_history()
    eod = calibrate_eod(vix, cal)
    eod["iv_ratio_side"] = calibrate_side_iv(vix, cal, eod.get("carry_annual", 0.06))
    sess = fit_session_share(cal)
    out = {**DEFAULT_CAL, **eod, "session_fit": sess, "calibrated": True,
           "calibrated_at": datetime.now().isoformat(timespec="seconds")}
    if "best_s" in sess:
        out["session_theta_share"] = sess["best_s"]
    CAL_PATH.parent.mkdir(exist_ok=True)
    CAL_PATH.write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")
    if (sys.argv[1] if len(sys.argv) > 1 else "") == "calibrate":
        r = calibrate()
        print(json.dumps({k: v for k, v in r.items() if k not in ("skew",)}, indent=1, default=str))
