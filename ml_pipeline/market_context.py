"""
Market Context (V13) — why is the market moving?
================================================
Free sources only, every value tagged with source, as-of time and freshness:
  LIVE      broker quote (Angel One Market Quote API), seconds old
  DELAYED   third-party quote (Yahoo Finance ~15 min delay) — never shown as live
  EOD       end-of-day data (NSE FII/DII cash flows)
  STALE     older than its allowed age -> ignored by the decision engine

Sections: indices & sectors (+ rotation), India VIX, NIFTY 50 breadth,
global markets (S&P/Nasdaq futures, DXY, USD/INR, Brent, gold, US 10Y, Asia),
FII/DII flows, and a composite risk-on / risk-off read.

NOTE: the risk-on/off score and sector rotation are CONTEXT. They could not be
validated historically (no free intraday history for these series), so the
decision engine uses them only to explain and to veto (NO TRADE), never to
trigger a trade.
"""

import io
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import requests

from .config import PROJECT_ROOT, BASE_URL

logger = logging.getLogger("MarketContext")

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125 Safari/537.36",
      "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9"}

INDEX_TOKENS = {  # Angel One NSE index tokens (from ScripMaster AMXIDX)
    "NIFTY": "99926000", "BANKNIFTY": "99926009", "FINNIFTY": "99926037", "INDIA VIX": "99926017",
    "NIFTY IT": "99926008", "NIFTY AUTO": "99926029", "NIFTY PHARMA": "99926023", "NIFTY METAL": "99926030",
    "NIFTY FMCG": "99926021", "NIFTY ENERGY": "99926020", "NIFTY REALTY": "99926018",
    "NIFTY PSU BANK": "99926025", "NIFTY PVT BANK": "99926047", "NIFTY MEDIA": "99926031",
    "MIDCAP 100": "99926011", "SMLCAP 100": "99926032",
}
SECTORS = ["BANKNIFTY", "NIFTY IT", "NIFTY AUTO", "NIFTY PHARMA", "NIFTY METAL", "NIFTY FMCG", "NIFTY ENERGY",
           "NIFTY REALTY", "NIFTY PSU BANK", "NIFTY PVT BANK", "NIFTY MEDIA"]

GLOBAL = {  # Yahoo symbols (delayed)
    "S&P 500 fut": "ES=F", "Nasdaq fut": "NQ=F", "Dollar Index": "DX-Y.NYB", "USD/INR": "USDINR=X",
    "Brent crude": "BZ=F", "Gold": "GC=F", "US 10Y yield": "^TNX", "Nikkei": "^N225", "Hang Seng": "^HSI",
}

# Approx. NIFTY 50 heavyweights (weights change; used only to rank breadth contributors)
HEAVYWEIGHTS = {"HDFCBANK": 13, "ICICIBANK": 9, "RELIANCE": 8, "INFY": 5, "BHARTIARTL": 5, "LT": 4,
                "ITC": 3.5, "TCS": 3, "SBIN": 3, "AXISBANK": 3, "KOTAKBANK": 2.7, "M&M": 2.5}

_cache: Dict[str, Dict[str, Any]] = {}
_lock = threading.Lock()
_nse = requests.Session()
_nse.headers.update(UA)
_nse_cookie_ts = 0.0


def _cached(key: str, ttl: float, fn):
    with _lock:
        c = _cache.get(key)
        if c and time.time() - c["t"] < ttl:
            return c["v"]
    try:
        v = fn()
    except Exception as e:
        logger.warning("context %s failed: %s", key, e)
        v = {"error": str(e)[:120]}
        with _lock:
            old = _cache.get(key)
        if old:   # keep last good value but mark it stale
            v = {**old["v"], "error": str(e)[:120], "freshness": "STALE"}
    with _lock:
        _cache[key] = {"t": time.time(), "v": v}
    return v


def _angel():
    from .live_data_feeder import _get_client
    return _get_client()


def _quote(tokens: Dict[str, List[str]]) -> Dict[str, dict]:
    cl = _angel()
    if cl is None:
        raise RuntimeError("Angel One login failed")
    r = requests.post(f"{BASE_URL}/rest/secure/angelbroking/market/v1/quote/", headers=cl.get_auth_headers(),
                      json={"mode": "FULL", "exchangeTokens": tokens}, timeout=10)
    js = r.json()
    if not js.get("status"):
        raise RuntimeError(js.get("message") or f"HTTP {r.status_code}")
    return {str(f["symbolToken"]): f for f in js["data"].get("fetched", [])}


def _feed_age_min(f: dict) -> Optional[float]:
    try:
        t = datetime.strptime(f.get("exchFeedTime", ""), "%d-%b-%Y %H:%M:%S")
        return (datetime.now() - t).total_seconds() / 60
    except Exception:
        return None


def _nse_get(url: str):
    global _nse_cookie_ts
    if time.time() - _nse_cookie_ts > 600:
        _nse.get("https://www.nseindia.com", timeout=15)
        _nse_cookie_ts = time.time()
    r = _nse.get(url, timeout=15)
    if r.status_code in (401, 403):
        _nse.get("https://www.nseindia.com", timeout=15)
        _nse_cookie_ts = time.time()
        r = _nse.get(url, timeout=15)
    r.raise_for_status()
    return r.json()


# ── sections ──────────────────────────────────────────────────────────────────

def indices_and_sectors() -> Dict[str, Any]:
    def fetch():
        q = _quote({"NSE": list(INDEX_TOKENS.values())})
        rows = {}
        for name, tok in INDEX_TOKENS.items():
            f = q.get(tok)
            if f:
                rows[name] = {"ltp": float(f["ltp"]), "chg_pct": float(f["percentChange"]),
                              "open": float(f["open"]), "high": float(f["high"]), "low": float(f["low"]),
                              "prev_close": float(f["close"]), "feed_age_min": _feed_age_min(f)}
        nifty = rows.get("NIFTY", {})
        age = nifty.get("feed_age_min")
        fresh = "LIVE" if age is not None and age < 2 else "STALE"
        sect = [(s, rows[s]["chg_pct"]) for s in SECTORS if s in rows]
        sect.sort(key=lambda x: x[1], reverse=True)
        n_chg = nifty.get("chg_pct", 0.0)
        rel = {s: round(c - n_chg, 2) for s, c in sect}
        spread = (sect[0][1] - sect[-1][1]) if sect else 0.0
        up = sum(1 for _, c in sect if c > 0)
        rotation = None
        if sect and spread > 2.0 and 2 <= up <= len(sect) - 2:
            rotation = f"Sector rotation: money into {sect[0][0]} ({sect[0][1]:+.1f}%), out of {sect[-1][0]} ({sect[-1][1]:+.1f}%)"
        vix = rows.get("INDIA VIX", {})
        return {"source": "Angel One quote", "as_of": datetime.now().isoformat(timespec="seconds"),
                "freshness": fresh, "feed_age_min": None if age is None else round(age, 1),
                "indices": rows, "sector_ranking": sect, "sector_rel_strength_vs_nifty": rel,
                "sectors_up": up, "sectors_total": len(sect), "sector_spread_pct": round(spread, 2),
                "rotation": rotation,
                "vix": {"level": vix.get("ltp"), "chg_pct": vix.get("chg_pct")}}
    return _cached("indices", 15, fetch)


_constituents: Dict[str, Any] = {"t": 0, "tokens": {}}


def _nifty50_tokens() -> Dict[str, str]:
    if time.time() - _constituents["t"] < 86400 and _constituents["tokens"]:
        return _constituents["tokens"]
    csv = requests.get("https://archives.nseindia.com/content/indices/ind_nifty50list.csv", headers=UA, timeout=15).text
    syms = pd.read_csv(io.StringIO(csv))["Symbol"].astype(str).tolist()
    from .live_data_feeder import ensure_scripmaster
    sm = pd.DataFrame(json.loads(ensure_scripmaster().read_text(encoding="utf-8")))
    eq = sm[(sm["exch_seg"] == "NSE") & (sm["symbol"].isin([f"{s}-EQ" for s in syms]))]
    toks = {r.symbol[:-3]: str(r.token) for r in eq.itertuples()}
    _constituents.update(t=time.time(), tokens=toks)
    return toks


def breadth() -> Dict[str, Any]:
    def fetch():
        toks = _nifty50_tokens()
        q = _quote({"NSE": list(toks.values())[:50]})
        chg = {s: float(q[t]["percentChange"]) for s, t in toks.items() if t in q}
        adv = sum(1 for v in chg.values() if v > 0)
        dec = sum(1 for v in chg.values() if v < 0)
        hw = {s: round(chg[s], 2) for s in HEAVYWEIGHTS if s in chg}
        hw_push = sum(HEAVYWEIGHTS[s] * chg[s] for s in hw) / 100.0     # rough index-point-% contribution
        movers = sorted(chg.items(), key=lambda x: x[1])
        return {"source": "Angel One quote (NIFTY 50 constituents)", "as_of": datetime.now().isoformat(timespec="seconds"),
                "freshness": "LIVE", "advancers": adv, "decliners": dec, "count": len(chg),
                "adv_dec_ratio": round(adv / max(dec, 1), 2), "heavyweights_chg_pct": hw,
                "heavyweight_contribution_pct": round(hw_push, 2),
                "top_gainers": movers[-3:][::-1], "top_losers": movers[:3]}
    return _cached("breadth", 30, fetch)


def _previous_close(res: dict) -> Optional[float]:
    """Close of the trading day before the one `regularMarketPrice` belongs to, from Yahoo daily bars.
    `chartPreviousClose` is the close before the whole 5-day chart, so it gave a 5-day change labelled as today's."""
    m = res["meta"]
    off = int(m.get("gmtoffset") or 0)
    day = lambda t: int((t + off) // 86400)
    last = day(float(m["regularMarketTime"]))
    closes = res["indicators"]["quote"][0]["close"]
    prev = [c for t, c in zip(res.get("timestamp") or [], closes) if c and day(t) < last]
    return float(prev[-1]) if prev else None


def global_markets() -> Dict[str, Any]:
    def fetch():
        def one(sym):
            try:
                r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d", headers=UA, timeout=6)
                res = r.json()["chart"]["result"][0]
                m = res["meta"]
                px, prev = float(m["regularMarketPrice"]), _previous_close(res)
                age_min = (time.time() - float(m.get("regularMarketTime", 0))) / 60
                return {"price": px, "chg_pct": round((px / prev - 1) * 100, 2) if prev else None,
                        "age_min": round(age_min, 0),
                        "freshness": "DELAYED" if age_min < 60 else "CLOSED/EOD"}
            except Exception as e:
                return {"error": str(e)[:60]}
        # All symbols at once: one after another took up to 29 s and held up the whole decision view (21 Dec 2026).
        with ThreadPoolExecutor(max_workers=len(GLOBAL)) as ex:
            out = dict(zip(GLOBAL, ex.map(one, GLOBAL.values())))
        return {"source": "Yahoo Finance (delayed ~15 min, NOT real-time)", "as_of": datetime.now().isoformat(timespec="seconds"),
                "freshness": "DELAYED", "markets": out}
    return _cached("global", 300, fetch)


def fii_dii() -> Dict[str, Any]:
    def fetch():
        js = _nse_get("https://www.nseindia.com/api/fiidiiTradeReact")
        rows = {r["category"]: r for r in js}
        fii, dii = rows.get("FII/FPI", {}), rows.get("DII", {})
        return {"source": "NSE (cash market, provisional)", "freshness": "EOD", "date": fii.get("date"),
                "fii_net_cr": float(fii.get("netValue", 0) or 0), "dii_net_cr": float(dii.get("netValue", 0) or 0)}
    return _cached("fii_dii", 3600, fetch)


def risk_appetite(ix: dict, gl: dict, fd: dict) -> Dict[str, Any]:
    """Composite risk-on / risk-off read (context only — not validated)."""
    score, why = 0.0, []
    m = (gl or {}).get("markets", {})
    def chg(name):
        v = m.get(name, {}).get("chg_pct")
        return v if isinstance(v, (int, float)) else None
    es = chg("S&P 500 fut")
    if es is not None and abs(es) >= 0.3:
        score += 1 if es > 0 else -1; why.append(f"US futures {es:+.2f}%")
    dxy = chg("Dollar Index")
    if dxy is not None and abs(dxy) >= 0.3:
        score += -1 if dxy > 0 else 1; why.append(f"Dollar index {dxy:+.2f}%")
    inr = chg("USD/INR")
    if inr is not None and abs(inr) >= 0.25:
        score += -1 if inr > 0 else 1; why.append(f"USD/INR {inr:+.2f}% ({'rupee weaker' if inr > 0 else 'rupee stronger'})")
    brent = chg("Brent crude")
    if brent is not None and abs(brent) >= 2:
        score += -1 if brent > 0 else 0.5; why.append(f"Brent {brent:+.1f}% ({'cost pressure for India' if brent > 0 else 'relief for India'})")
    vix = (ix or {}).get("vix", {})
    if vix.get("chg_pct") is not None and abs(vix["chg_pct"]) >= 5:
        score += -1.5 if vix["chg_pct"] > 0 else 1; why.append(f"India VIX {vix['chg_pct']:+.1f}%")
    if vix.get("level") and vix["level"] >= 20:
        score -= 1; why.append(f"India VIX elevated at {vix['level']:.1f}")
    if fd and "fii_net_cr" in fd:
        f = fd["fii_net_cr"]
        if abs(f) >= 2000:
            score += 1 if f > 0 else -1; why.append(f"FII {'bought' if f > 0 else 'sold'} ₹{abs(f):,.0f} Cr ({fd.get('date')})")
    label = "RISK_ON" if score >= 2 else "RISK_OFF" if score <= -2 else "NEUTRAL"
    return {"label": label, "score": round(score, 1), "drivers": why, "validated": False}


def get_context() -> Dict[str, Any]:
    with ThreadPoolExecutor(max_workers=2) as ex:       # Yahoo and NSE do not wait for each other or for Angel
        f_gl, f_fd = ex.submit(global_markets), ex.submit(fii_dii)
        ix = indices_and_sectors()
        br = breadth()
        gl, fd = f_gl.result(), f_fd.result()
    return {"indices": ix, "breadth": br, "global": gl, "fii_dii": fd,
            "risk_appetite": risk_appetite(ix if "error" not in ix else {}, gl, fd if "error" not in fd else {}),
            "generated_at": datetime.now().isoformat(timespec="seconds")}


def option_chain_levels(spot: float) -> Dict[str, Any]:
    """ATM +/-10 strikes (nearest expiry) in ONE quote: OI walls, PCR, ATM CE/PE premium."""
    if not spot:
        return {}
    key = f"chain_{round(spot / 50) * 50}"

    def fetch():
        from .live_data_feeder import _option_universe
        uni = _option_universe(datetime.now().date())
        if uni is None:
            return {"error": "no option universe"}
        atm = round(spot / 50.0) * 50.0
        ch = uni[(uni["strike_rs"] >= atm - 500) & (uni["strike_rs"] <= atm + 500)].copy()
        q = _quote({"NFO": ch["token"].astype(str).tolist()[:50]})
        ch["oi"] = ch["token"].astype(str).map(lambda t: float(q.get(t, {}).get("opnInterest") or 0))
        ch["ltp"] = ch["token"].astype(str).map(lambda t: float(q.get(t, {}).get("ltp") or 0))
        ce, pe = ch[ch["type"] == "CE"], ch[ch["type"] == "PE"]
        above, below = ce[ce["strike_rs"] > spot], pe[pe["strike_rs"] < spot]
        atm_ce, atm_pe = ce[ce["strike_rs"] == atm], pe[pe["strike_rs"] == atm]
        any_q = next(iter(q.values()), {})
        return {"source": "Angel One quote", "freshness": "LIVE" if (_feed_age_min(any_q) or 99) < 2 else "STALE",
                "expiry": str(ch["exp"].iloc[0].date()) if len(ch) else None,
                "ce_wall": float(above.loc[above["oi"].idxmax(), "strike_rs"]) if len(above) and above["oi"].max() > 0 else None,
                "pe_wall": float(below.loc[below["oi"].idxmax(), "strike_rs"]) if len(below) and below["oi"].max() > 0 else None,
                "pcr": round(float(pe["oi"].sum() / ce["oi"].sum()), 2) if ce["oi"].sum() > 0 else None,
                "ce_ltp": float(atm_ce["ltp"].iloc[0]) if len(atm_ce) else None,
                "pe_ltp": float(atm_pe["ltp"].iloc[0]) if len(atm_pe) else None,
                "ce_symbol": str(atm_ce["symbol"].iloc[0]) if len(atm_ce) else None,
                "pe_symbol": str(atm_pe["symbol"].iloc[0]) if len(atm_pe) else None}
    return _cached(key, 30, fetch)
