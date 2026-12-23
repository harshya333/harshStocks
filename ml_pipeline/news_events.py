"""
News & Event Intelligence (V13)
===============================
Collects headlines and official announcements from FREE sources, classifies
each item, estimates its potential impact on NIFTY, and then CHECKS THE MARKET'S
ACTUAL REACTION instead of assuming "positive headline = bullish".

Sources (credibility weight):
  official 1.0 : RBI press releases, NSE corporate announcements, NSE results calendar
  tier-1  0.8  : Economic Times, Business Standard, Livemint, Moneycontrol (RSS)
  aggregator 0.6: Google News search (publisher varies)

For every item:
  category  : earnings, order_win, m_and_a, management, promoter, corporate_action,
              regulatory_legal, rbi_policy, inflation, gdp, budget_policy, sebi,
              us_fed, us_data, currency, crude, gold, global_markets, geopolitics,
              trade_policy, fii_dii, block_bulk_deal, fo_positioning, index_rebalance, other
  scope     : COMPANY / SECTOR / INDIA_MACRO / GLOBAL / INSTITUTIONAL
  polarity  : -1..+1 (keyword lexicon with negation; equity-market perspective)
  impact    : 0-10 = relevance-to-NIFTY x credibility x |polarity| x category weight
  reaction  : market move since publication (in ATR) ->
              REFLECTED (already priced in), MARKET_DISAGREES, NO_REACTION, PENDING, OUT_OF_HOURS

What it is used for (decision engine):
  * EXPLAIN why the market is moving (top items + their reaction)
  * VETO: a fresh (< 20 min), high-impact item whose reaction is still PENDING
    -> NO TRADE until the market shows its hand.
It is NOT used to trigger trades: there is no free historical news archive, so
its predictive value cannot be backtested. Items are logged for forward evaluation.
"""

import hashlib
import json
import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import requests

from .config import PROJECT_ROOT
from .db_manager import get_connection, init_db

logger = logging.getLogger("News")
IST = timezone(timedelta(hours=5, minutes=30))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125 Safari/537.36", "Accept": "*/*"}

FEEDS = [
    ("RBI", "https://www.rbi.org.in/pressreleases_rss.xml", 1.0),
    ("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", 0.8),
    ("Business Standard", "https://www.business-standard.com/rss/markets-106.rss", 0.8),
    ("Livemint", "https://www.livemint.com/rss/markets", 0.8),
    ("Moneycontrol", "https://www.moneycontrol.com/rss/marketreports.xml", 0.8),
    ("Google News", "https://news.google.com/rss/search?q=Nifty+OR+Sensex+OR+RBI+OR+FII+OR+%22stock+market%22+when:1d&hl=en-IN&gl=IN&ceid=IN:en", 0.6),
]

# category: (regex, scope, weight)
TAXONOMY = [
    ("fii_dii",         r"\bfiis?\b|\bfpis?\b|\bdiis?\b|foreign (?:investor|fund|portfolio)|institutional (?:investor|selling|buying)", "INSTITUTIONAL", 0.9),
    ("us_fed",          r"\bfed\b|federal reserve|\bfomc\b|powell", "GLOBAL", 1.0),
    ("rbi_policy",      r"repo rate|monetary policy|\bmpc\b|\bcrr\b|policy rate|rate decision|liquidity (?:infusion|deficit|injection)", "INDIA_MACRO", 1.0),
    ("inflation",       r"\bcpi\b|\bwpi\b|inflation", "INDIA_MACRO", 0.9),
    ("gdp",             r"\bgdp\b|economic growth|\biip\b|industrial output|\bpmi\b", "INDIA_MACRO", 0.8),
    ("budget_policy",   r"union budget|budget 20\d\d|fiscal deficit|\bgst\b|government polic|cabinet approv|\bpli\b|disinvest", "INDIA_MACRO", 0.9),
    ("sebi",            r"\bsebi\b", "INDIA_MACRO", 0.6),
    ("rbi_admin",       r"\brbi\b|reserve bank", "INDIA_MACRO", 0.25),   # routine RBI notices, circulars, auctions
    ("us_data",         r"nonfarm|payroll|jobless|us inflation|us cpi|us gdp|treasury yield", "GLOBAL", 0.8),
    ("currency",        r"rupee|usd/inr|dollar index|\bdxy\b|forex reserve", "GLOBAL", 0.7),
    ("crude",           r"crude|brent|\boil price|opec", "GLOBAL", 0.8),
    ("gold",            r"\bgold\b|\bsilver\b", "GLOBAL", 0.3),
    ("geopolitics",     r"\bwar\b|missile|attack|sanction|conflict|ceasefire|geopolit|tension", "GLOBAL", 0.9),
    ("trade_policy",    r"tariff|trade deal|trade war|export ban|import duty", "GLOBAL", 0.8),
    ("global_markets",  r"wall street|dow jones|nasdaq|s&p 500|asian markets|hang seng|nikkei|global (?:cues|markets)", "GLOBAL", 0.6),
    ("block_bulk_deal", r"block deal|bulk deal|stake sale|\bofs\b", "INSTITUTIONAL", 0.5),
    ("fo_positioning",  r"open interest|\bput[- ]call|\bpcr\b|option chain|expiry|rollover", "INSTITUTIONAL", 0.4),
    ("index_rebalance", r"rebalanc|index inclusion|msci|ftse|weightage", "INSTITUTIONAL", 0.6),
    ("earnings",        r"\bq[1-4]\b|results?\b|net profit|earnings|revenue|ebitda|profit (?:jumps|falls|rises|declines)", "COMPANY", 0.9),
    ("order_win",       r"\border(?:s)? (?:win|worth|from)|bags order|wins (?:order|contract)|contract worth|\bloi\b", "COMPANY", 0.6),
    ("m_and_a",         r"acqui|merger|amalgamat|takeover|demerger", "COMPANY", 0.8),
    ("management",      r"\bceo\b|\bmd\b|resign|appoint|managing director|chairman", "COMPANY", 0.5),
    ("promoter",        r"promoter|pledge", "COMPANY", 0.6),
    ("corporate_action", r"dividend|bonus|buyback|stock split|rights issue|record date", "COMPANY", 0.4),
    ("regulatory_legal", r"penalty|probe|raid|lawsuit|court|ban on|show[- ]cause|\bed\b|\bcbi\b|investigation", "COMPANY", 0.7),
]

POS = (r"\b(?:beat|beats|surges?|soars?|jumps?|rall(?:y|ies)|gains?|rises?|climbs?|record high|upgrade[sd]?|strong|robust|"
       r"boosts?|eases|easing|cools?|cuts? (?:repo |policy )?rates?|rate cuts?|inflows?|bought|buying|net buyers|pump|wins|bags|"
       r"approv(?:al|es|ed)|recover(?:s|y)?|rebounds?|higher|positive|optimis\w*|raises guidance)\b")
NEG = (r"\b(?:miss(?:es|ed)?|plunges?|slumps?|crash(?:es)?|falls?|drops?|declines?|tumbles?|weak|weaker|downgrade[sd]?|"
       r"hikes? (?:repo |policy )?rates?|rate hikes?|hike bets|tightening|outflows?|sells?|sold|selling|net sellers|probe|"
       r"penalty|raids?|bans?|war|attacks?|sanctions?|tariffs?|concerns?|fears?|risk-off|lower|negative|pessimis\w*|"
       r"slowdown|loss|losses|record low|slides?|sinks?|losses)\b")
NEGATION = r"\b(?:not|fails? to|unlikely to)\b"   # "despite" is NOT a negation ("falls despite strong results" is bearish)
# Macro series where a RISE is bad for Indian equities -> flip polarity
FLIP_UP_IS_BAD = (r"inflation|\bcpi\b|crude|brent|oil price|dollar|\bdxy\b|usd/inr|bond yields?|treasury yields?|"
                  r"\bvix\b|unemployment|jobless|fiscal deficit")
# ...but "rupee falls" / "rupee hits record low" is ALSO bad: the rupee is quoted the other way round
RUPEE = r"\brupee\b"
SERIES_UP = r"\b(?:rises?|surges?|jumps?|climbs?|soars?|spikes?|higher|record high|gains?|firms?|strengthens?)\b"
SERIES_DOWN = r"\b(?:falls?|eases?|cools?|drops?|declines?|slides?|slips?|retreats?|dips?|tumbles?|lower|losses|lows?|record low|weakens?|slumps?|plunges?|softens?)\b"

TOP_WEIGHT = {"HDFC BANK": 13, "ICICI BANK": 9, "RELIANCE": 8, "INFOSYS": 5, "BHARTI AIRTEL": 5, "LARSEN": 4,
              "ITC": 3.5, "TCS": 3, "STATE BANK": 3, "SBI": 3, "AXIS BANK": 3, "KOTAK": 2.7, "MAHINDRA": 2.5,
              "BAJAJ FINANCE": 2.2, "HINDUSTAN UNILEVER": 2, "SUN PHARMA": 1.7, "MARUTI": 1.6, "NTPC": 1.5,
              "TATA MOTORS": 1.4, "HCL": 1.6}


def _clean(s: str) -> str:
    s = re.sub(r"<!\[CDATA\[|\]\]>", "", s or "")
    return unescape(re.sub(r"<[^>]+>", " ", s)).strip()


def classify(title: str, source_cred: float) -> Dict[str, Any]:
    t = title.lower()
    cat, scope, w = "other", "INDIA_MACRO", 0.3
    for c, rx, sc, wt in TAXONOMY:
        if re.search(rx, t):
            cat, scope, w = c, sc, wt
            break
    main = re.split(r"\bdespite\b|\beven as\b", t)[0]   # polarity comes from the main clause
    pos = len(re.findall(POS, main))
    neg = len(re.findall(NEG, main))
    pol = 0.0 if pos == neg else (pos - neg) / max(pos + neg, 1)
    if re.search(NEGATION, main):
        pol *= -0.5
    # Macro-series headlines ("crude surges", "inflation eases", "dollar climbs", "rupee hits record low"):
    # read the DIRECTION of the series, then map it to equities. Only when the series is the
    # headline's subject (first 4 words) and the subject is not stocks themselves.
    head = " ".join(main.split()[:4])
    mkt = re.search(r"\b(?:stocks?|shares|nifty|sensex|equities|markets?)\b", head)
    series_bad_up = re.search(FLIP_UP_IS_BAD, head)
    series_rupee = re.search(RUPEE, head)
    series = series_bad_up or series_rupee
    # the subject is whichever comes FIRST: "Rupee retreats with stocks" -> rupee; "Nifty rises as crude cools" -> market
    subject_is_market = bool(mkt) and (not series or mkt.start() < series.start())
    if series and not subject_is_market:
        up = len(re.findall(SERIES_UP, main))
        down = len(re.findall(SERIES_DOWN, main))
        if up != down:
            direction = 1 if up > down else -1                 # series moving up (+1) or down (-1)
            pol = float(direction if series_rupee else -direction)
    relevance = 1.0
    if scope == "COMPANY":
        hit = [k for k in TOP_WEIGHT if k.lower() in t]
        relevance = min(1.0, (max(TOP_WEIGHT[k] for k in hit) / 10.0)) if hit else 0.1
    impact = round(10 * relevance * source_cred * w * max(abs(pol), 0.35), 1)
    return {"category": cat, "scope": scope, "polarity": round(pol, 2), "impact": impact,
            "companies": [k for k in TOP_WEIGHT if k.lower() in t]}


def _parse_rss(name: str, url: str, cred: float) -> List[Dict[str, Any]]:
    r = requests.get(url, headers=UA, timeout=15)
    out = []
    for item in re.findall(r"<item>(.*?)</item>", r.text, re.S)[:60]:
        title = _clean((re.search(r"<title>(.*?)</title>", item, re.S) or [None, ""])[1])
        link = _clean((re.search(r"<link>(.*?)</link>", item, re.S) or [None, ""])[1])
        pub = (re.search(r"<pubDate>(.*?)</pubDate>", item, re.S) or [None, ""])[1]
        try:
            dt = parsedate_to_datetime(pub.strip()).astimezone(IST).replace(tzinfo=None)
        except Exception:
            dt = None
        src = name
        if name == "Google News":
            m = re.search(r"<source[^>]*>(.*?)</source>", item, re.S)
            if m:
                src = f"Google News: {_clean(m.group(1))}"
        if title:
            out.append({"title": title, "url": link, "published_at": dt, "source": src, "cred": cred})
    return out


def _nse_announcements() -> List[Dict[str, Any]]:
    from .market_context import _nse_get, _nifty50_tokens
    n50 = set(_nifty50_tokens().keys())
    js = _nse_get("https://www.nseindia.com/api/corporate-announcements?index=equities")
    out = []
    for a in js[:200]:
        if a.get("symbol") not in n50:
            continue
        try:
            dt = datetime.strptime(a.get("an_dt", ""), "%d-%b-%Y %H:%M:%S")
        except Exception:
            dt = None
        title = f"{a.get('sm_name') or a.get('symbol')}: {a.get('desc', '')} — {_clean(a.get('attchmntText') or '')[:160]}"
        out.append({"title": title, "url": a.get("attchmntFile"), "published_at": dt,
                    "source": "NSE announcement", "cred": 1.0, "symbol": a.get("symbol")})
    return out


def _ensure_table():
    init_db()
    conn = get_connection()
    conn.execute("""CREATE TABLE IF NOT EXISTS news_events (
        id TEXT PRIMARY KEY, published_at TEXT, fetched_at TEXT, source TEXT, credibility REAL,
        title TEXT, url TEXT, category TEXT, scope TEXT, polarity REAL, impact REAL, companies TEXT,
        nifty_at_publish REAL, reaction TEXT, reaction_atr REAL, reaction_checked_at TEXT)""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_news_pub ON news_events(published_at)")
    conn.commit()
    conn.close()


def refresh_news() -> int:
    """Fetch all sources, classify, store new items. Returns number of new items."""
    _ensure_table()
    items: List[Dict[str, Any]] = []
    for name, url, cred in FEEDS:
        try:
            items += _parse_rss(name, url, cred)
        except Exception as e:
            logger.warning("feed %s failed: %s", name, e)
    try:
        items += _nse_announcements()
    except Exception as e:
        logger.warning("NSE announcements failed: %s", e)

    conn = get_connection()
    cur = conn.cursor()
    new = 0
    now = datetime.now()
    for it in items:
        if it["published_at"] and it["published_at"] < now - timedelta(days=2):
            continue
        key = hashlib.sha1(re.sub(r"\W+", "", it["title"].lower())[:120].encode()).hexdigest()[:20]
        if cur.execute("SELECT 1 FROM news_events WHERE id=?", (key,)).fetchone():
            continue
        c = classify(it["title"], it["cred"])
        cur.execute("""INSERT INTO news_events (id, published_at, fetched_at, source, credibility, title, url, category,
                       scope, polarity, impact, companies, reaction) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (key, str(it["published_at"] or now), now.isoformat(timespec="seconds"), it["source"], it["cred"],
                     it["title"][:400], it.get("url"), c["category"], c["scope"], c["polarity"], c["impact"],
                     json.dumps(c["companies"]), "PENDING"))
        new += 1
    conn.commit()
    conn.close()
    return new


def assess_reactions(candles: pd.DataFrame, atr: float):
    """Compare NIFTY's move since each item was published with what the headline implied."""
    if candles is None or candles.empty or not atr:
        return
    _ensure_table()
    c = candles.copy()
    c["ts"] = pd.to_datetime(c["timestamp"])
    last_close = float(c["close"].iloc[-1])
    last_ts = c["ts"].iloc[-1]
    conn = get_connection()
    cur = conn.cursor()
    rows = cur.execute("""SELECT id, published_at, polarity, impact FROM news_events
                          WHERE reaction IN ('PENDING') AND published_at >= ?""",
                       ((datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"),)).fetchall()
    for nid, pub, pol, imp in rows:
        try:
            p = pd.to_datetime(pub)
        except Exception:
            continue
        in_session = c[(c["ts"] >= p - timedelta(minutes=5)) & (c["ts"].dt.date == p.date())]
        if in_session.empty:
            if p.date() < last_ts.date() or p.hour >= 16 or p.hour < 9:
                cur.execute("UPDATE news_events SET reaction='OUT_OF_HOURS', reaction_checked_at=? WHERE id=?",
                            (datetime.now().isoformat(timespec='seconds'), nid))
            continue
        ref = float(in_session["open"].iloc[0])
        move_atr = (last_close - ref) / atr
        mins = (last_ts - p).total_seconds() / 60
        if mins < 20:
            verdict = "PENDING"
        elif abs(move_atr) < 0.3:
            verdict = "NO_REACTION"
        elif pol == 0:
            verdict = "MOVED_UP" if move_atr > 0 else "MOVED_DOWN"
        elif (move_atr > 0) == (pol > 0):
            verdict = "REFLECTED"
        else:
            verdict = "MARKET_DISAGREES"
        cur.execute("UPDATE news_events SET nifty_at_publish=?, reaction=?, reaction_atr=?, reaction_checked_at=? WHERE id=?",
                    (ref, verdict, round(move_atr, 2), datetime.now().isoformat(timespec='seconds'), nid))
    conn.commit()
    conn.close()


def recent_news(hours: int = 18, min_impact: float = 2.0, limit: int = 12) -> List[Dict[str, Any]]:
    _ensure_table()
    conn = get_connection()
    df = pd.read_sql_query("""SELECT published_at, source, title, url, category, scope, polarity, impact, reaction, reaction_atr
                              FROM news_events WHERE published_at >= ? AND impact >= ?
                              ORDER BY impact DESC, published_at DESC LIMIT ?""",
                           conn, params=[(datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S"), min_impact, limit])
    conn.close()
    return df.to_dict("records")


# ─── Scheduled event calendar ────────────────────────────────────────────────

CAL_PATH = Path(PROJECT_ROOT) / "ml_pipeline" / "data" / "events_calendar.json"


def upcoming_events(now: Optional[datetime] = None, hours_ahead: int = 30) -> List[Dict[str, Any]]:
    now = now or datetime.now()
    try:
        cal = json.loads(CAL_PATH.read_text(encoding="utf-8"))["events"]
    except Exception:
        cal = []
    out = []
    for e in cal:
        t = datetime.fromisoformat(e["ist_time"])
        if now - timedelta(hours=2) <= t <= now + timedelta(hours=hours_ahead):
            out.append({**e, "minutes_away": int((t - now).total_seconds() // 60)})
    # NIFTY heavyweight results from the NSE event calendar (official)
    try:
        from .market_context import _nse_get
        for ev in _nse_get("https://www.nseindia.com/api/event-calendar")[:200]:
            name = (ev.get("company") or "").upper()
            if any(k in name for k in TOP_WEIGHT) and "result" in (ev.get("purpose") or "").lower():
                d = datetime.strptime(ev["date"], "%d-%b-%Y")
                if now.date() <= d.date() <= (now + timedelta(days=2)).date():
                    out.append({"name": f"{ev['company']} results (board meeting)", "ist_time": d.strftime("%Y-%m-%d 09:15"),
                                "impact": "MEDIUM", "source": "NSE event calendar", "verified": True,
                                "minutes_away": int((d - now).total_seconds() // 60)})
    except Exception as e:
        logger.debug("NSE event calendar failed: %s", e)
    return sorted(out, key=lambda x: x["minutes_away"])


_thread: Optional[threading.Thread] = None


def start_news_loop():
    """Background refresh: every 5 min in market hours, every 30 min otherwise."""
    global _thread
    if _thread and _thread.is_alive():
        return

    def loop():
        while True:
            try:
                n = refresh_news()
                if n:
                    logger.info("News: %d new items", n)
            except Exception as e:
                logger.warning("News refresh failed: %s", e)
            now = datetime.now()
            market = now.weekday() < 5 and (9, 0) <= (now.hour, now.minute) <= (15, 40)
            time.sleep(300 if market else 1800)

    _thread = threading.Thread(target=loop, daemon=True, name="NewsLoop")
    _thread.start()


def reclassify_all() -> int:
    """Re-run the current classifier over stored items (after classifier fixes)."""
    _ensure_table()
    conn = get_connection()
    rows = conn.execute("SELECT id, title, credibility FROM news_events").fetchall()
    for nid, title, cred in rows:
        c = classify(title or "", float(cred or 0.6))
        conn.execute("UPDATE news_events SET category=?, scope=?, polarity=?, impact=?, companies=? WHERE id=?",
                     (c["category"], c["scope"], c["polarity"], c["impact"], json.dumps(c["companies"]), nid))
    conn.commit()
    conn.close()
    return len(rows)
