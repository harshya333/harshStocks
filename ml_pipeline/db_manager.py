"""
Database Manager for ML Pipeline
Handles persistence of historical candles, option chain snapshots,
features, predictions, and performance logs in SQLite (custom.db).
"""

import sqlite3
import json
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
import pandas as pd
from .config import DB_PATH

logger = logging.getLogger("DBManager")

def get_connection():
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn

_db_ready = False     # schema checked once per process (it was re-run on every save/load, ~2,700 times a day)


def init_db(force: bool = False):
    """Ensure all required tables and indexes exist (once per process unless force=True)."""
    global _db_ready
    if _db_ready and not force:
        return
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS candles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol TEXT NOT NULL,
        timeframe TEXT NOT NULL,
        timestamp DATETIME NOT NULL,
        open REAL NOT NULL,
        high REAL NOT NULL,
        low REAL NOT NULL,
        close REAL NOT NULL,
        volume REAL,
        oi REAL,
        createdAt DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(symbol, timeframe, timestamp)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS option_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME NOT NULL,
        symbol TEXT NOT NULL,
        expiry DATETIME NOT NULL,
        strike REAL NOT NULL,
        optionType TEXT NOT NULL,
        ltp REAL,
        oi REAL,
        volume REAL,
        iv REAL,
        bid REAL,
        ask REAL,
        delta REAL,
        gamma REAL,
        theta REAL,
        vega REAL,
        createdAt DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS feature_vectors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME NOT NULL,
        symbol TEXT NOT NULL,
        features TEXT NOT NULL,
        label INTEGER,
        labelMeta TEXT,
        createdAt DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS predictions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME NOT NULL,
        symbol TEXT NOT NULL,
        signal TEXT NOT NULL,
        confidence REAL NOT NULL,
        modelVersion TEXT NOT NULL,
        featuresId INTEGER,
        entryPrice REAL,
        exitPrice REAL,
        exitReason TEXT,
        pnlPoints REAL,
        pnlPercent REAL,
        wasCorrect INTEGER,
        createdAt DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS performance_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date DATETIME UNIQUE NOT NULL,
        totalSignals INTEGER DEFAULT 0,
        tradesTaken INTEGER DEFAULT 0,
        wins INTEGER DEFAULT 0,
        losses INTEGER DEFAULT 0,
        totalPnl REAL DEFAULT 0,
        winRate REAL DEFAULT 0,
        avgRr REAL DEFAULT 0,
        modelVersion TEXT,
        createdAt DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # Create Indexes
    # ─── V5: Futures Volume Table ─────────────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS futures_candles (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol    TEXT NOT NULL,
        timeframe TEXT NOT NULL,
        timestamp DATETIME NOT NULL,
        open      REAL,
        high      REAL,
        low       REAL,
        close     REAL,
        volume    REAL,
        oi        REAL,
        createdAt DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(symbol, timeframe, timestamp)
    );
    """)

    # ─── V5/V6: Signal Stabilizer State ──────────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS signal_state (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol          TEXT NOT NULL UNIQUE,
        signal_history  TEXT DEFAULT '[]',
        last_fired_dir  TEXT DEFAULT NULL,
        last_fired_bar  INTEGER DEFAULT -999,
        bar_counter     INTEGER DEFAULT 0,
        reversal_count  INTEGER DEFAULT 0,
        last_candle_ts  TEXT DEFAULT NULL,
        updatedAt       DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # V6 migration for existing databases
    try:
        cur.execute("ALTER TABLE signal_state ADD COLUMN last_candle_ts TEXT DEFAULT NULL;")
    except Exception:
        pass

    cur.execute("CREATE INDEX IF NOT EXISTS idx_candles_lookup ON candles(symbol, timeframe, timestamp);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_options_lookup ON option_snapshots(symbol, timestamp, strike, optionType);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_features_lookup ON feature_vectors(symbol, timestamp);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_pred_lookup ON predictions(symbol, timestamp);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_futures_lookup ON futures_candles(symbol, timeframe, timestamp);")

    conn.commit()
    conn.close()
    _db_ready = True
    logger.info("Database initialized successfully at %s", DB_PATH)

def save_candles(df: pd.DataFrame, symbol: str, timeframe: str) -> int:
    """Save or update candles DataFrame (columns: timestamp, open, high, low, close, volume, oi)"""
    if df.empty:
        return 0

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    rows = []
    for _, r in df.iterrows():
        ts_str = pd.to_datetime(r['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
        rows.append((
            symbol,
            timeframe,
            ts_str,
            float(r['open']),
            float(r['high']),
            float(r['low']),
            float(r['close']),
            float(r.get('volume', 0.0) or 0.0),
            float(r.get('oi', 0.0) or 0.0)
        ))

    cur.executemany("""
    INSERT INTO candles (symbol, timeframe, timestamp, open, high, low, close, volume, oi)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(symbol, timeframe, timestamp) DO UPDATE SET
        open=excluded.open,
        high=excluded.high,
        low=excluded.low,
        close=excluded.close,
        volume=excluded.volume,
        oi=excluded.oi;
    """, rows)

    conn.commit()
    count = cur.rowcount
    conn.close()
    logger.info("Saved %d candles for %s (%s)", len(rows), symbol, timeframe)
    return len(rows)

def load_candles(symbol: str, timeframe: str = "FIVE_MINUTE", from_date: Optional[str] = None) -> pd.DataFrame:
    """Load historical candles from database as a clean DataFrame"""
    init_db()
    conn = get_connection()
    query = "SELECT timestamp, open, high, low, close, volume, oi FROM candles WHERE symbol=? AND timeframe=?"
    params = [symbol, timeframe]

    if from_date:
        query += " AND timestamp >= ?"
        params.append(from_date)

    query += " ORDER BY timestamp ASC;"

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    if not df.empty:
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df.set_index('timestamp', inplace=True, drop=False)
    return df

def save_feature_vector(symbol: str, timestamp: datetime, features: Dict[str, Any], label: Optional[int] = None, meta: Optional[Dict[str, Any]] = None):
    init_db()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
    INSERT INTO feature_vectors (timestamp, symbol, features, label, labelMeta)
    VALUES (?, ?, ?, ?, ?)
    """, (
        timestamp.strftime('%Y-%m-%d %H:%M:%S'),
        symbol,
        json.dumps(features),
        label,
        json.dumps(meta) if meta else None
    ))
    conn.commit()
    conn.close()



# ─── V5: Futures Volume Functions ─────────────────────────────────────────────

def save_futures_candles(df: pd.DataFrame, symbol: str = "NIFTY_FUT", timeframe: str = "FIVE_MINUTE") -> int:
    """Save NIFTY Futures candles (has real volume unlike index)."""
    if df.empty:
        return 0
    init_db()
    conn = get_connection()
    cur = conn.cursor()
    rows = []
    for _, r in df.iterrows():
        ts_str = pd.to_datetime(r['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
        rows.append((
            symbol, timeframe, ts_str,
            float(r.get('open', 0.0)),
            float(r.get('high', 0.0)),
            float(r.get('low', 0.0)),
            float(r.get('close', 0.0)),
            float(r.get('volume', 0.0) or 0.0),
            float(r.get('oi', 0.0) or 0.0),
        ))
    cur.executemany("""
    INSERT INTO futures_candles (symbol, timeframe, timestamp, open, high, low, close, volume, oi)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(symbol, timeframe, timestamp) DO UPDATE SET
        volume=excluded.volume,
        oi=CASE WHEN excluded.oi > 0 THEN excluded.oi ELSE futures_candles.oi END,
        open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close;
    """, rows)
    conn.commit()
    conn.close()
    logger.info("Saved %d futures candles for %s", len(rows), symbol)
    return len(rows)


def load_futures_candles(symbol: str = "NIFTY_FUT", timeframe: str = "FIVE_MINUTE") -> pd.DataFrame:
    """Load NIFTY Futures candles (for volume/OI data)."""
    init_db()
    conn = get_connection()
    df = pd.read_sql_query(
        "SELECT timestamp, open, high, low, close, volume, oi FROM futures_candles "
        "WHERE symbol=? AND timeframe=? ORDER BY timestamp ASC;",
        conn, params=[symbol, timeframe]
    )
    conn.close()
    if not df.empty:
        df['timestamp'] = pd.to_datetime(df['timestamp'])
    return df


def validate_candles(df: pd.DataFrame) -> pd.DataFrame:
    """V13 load-time guard: drop impossible bars (outside 09:15-15:25, or a mid-session
    open/low/high jumping > 8-10x the recent median range away from the previous close).
    Opening bars (09:15) may gap and are kept."""
    if df.empty:
        return df
    ts = pd.to_datetime(df['timestamp'])
    hhmm = ts.dt.strftime('%H:%M')
    # NB: 15:15/15:20 bars are legitimate in older history (Angel stopped publishing them ~Aug 2026),
    # so they are NOT dropped by time — only if they fail the price-jump check below.
    keep = (hhmm >= '09:15') & (hhmm <= '15:25')
    rng = (df['high'] - df['low']).astype(float)
    med = rng.rolling(50, min_periods=10).median().bfill().fillna(rng.median())
    prev_close = df['close'].shift(1)
    jump = ((df['open'] - prev_close).abs() > 8 * med) | ((df['low'] - prev_close).abs() > 10 * med) | \
           ((df['high'] - prev_close).abs() > 10 * med)
    same_day = ts.dt.date == ts.dt.date.shift(1)
    keep &= ~(jump & same_day & (hhmm != '09:15'))
    dropped = int((~keep).sum())
    if dropped:
        # The same old bad bars were re-reported on every load (~1,000 warnings a day, hiding real problems):
        # warn once per newly dropped bar, with its time; repeats go to DEBUG.
        bad = [str(t) for t in ts[~keep]]
        new_bad = [t for t in bad if t not in _dropped_seen]
        _dropped_seen.update(new_bad)
        if new_bad:
            logger.warning("validate_candles: dropped %d new invalid bar(s): %s%s", len(new_bad),
                           ", ".join(new_bad[:5]), " ..." if len(new_bad) > 5 else "")
        else:
            logger.debug("validate_candles: dropped %d known invalid bar(s)", dropped)
    return df[keep].reset_index(drop=True)


_dropped_seen: set = set()


def load_candles_with_futures_volume(symbol: str = "NIFTY", timeframe: str = "FIVE_MINUTE", limit: int = 0) -> pd.DataFrame:
    """
    V10: Load index candles and merge futures volume using vectorized merge (not row-by-row apply).
    NIFTY index has 0 volume; NIFTY Futures has real volume.
    limit: if > 0, only load last N candles (faster for inference).
    """
    index_df = load_candles(symbol, timeframe)
    
    # V10: Slice to last N candles BEFORE merge to speed up inference
    if limit > 0 and len(index_df) > limit:
        index_df = index_df.iloc[-limit:].copy()
    
    fut_df = load_futures_candles("NIFTY_FUT", timeframe)

    if index_df.empty:
        return index_df

    if fut_df.empty or (fut_df['volume'] == 0).all():
        logger.warning("No futures volume available — using index candles with 0 volume")
        return validate_candles(index_df.reset_index(drop=True))

    # V10: Vectorized merge using pd.merge (100x faster than row-by-row apply)
    index_df = index_df.reset_index(drop=True)
    index_df['ts_key'] = pd.to_datetime(index_df['timestamp']).dt.strftime('%Y-%m-%d %H:%M')
    fut_df['ts_key']   = pd.to_datetime(fut_df['timestamp']).dt.strftime('%Y-%m-%d %H:%M')

    # Prepare futures volume lookup
    fut_vol = fut_df[['ts_key', 'volume', 'oi']].drop_duplicates(subset='ts_key', keep='last')
    fut_vol = fut_vol.rename(columns={'volume': 'fut_volume', 'oi': 'fut_oi'})

    # Merge
    merged = index_df.merge(fut_vol, on='ts_key', how='left')
    
    # Fill volume from futures where available
    has_fut = merged['fut_volume'].notna() & (merged['fut_volume'] > 0)
    merged.loc[has_fut, 'volume'] = merged.loc[has_fut, 'fut_volume']
    merged.loc[has_fut, 'oi'] = merged.loc[has_fut, 'fut_oi']
    
    merged = merged.drop(columns=['ts_key', 'fut_volume', 'fut_oi'])
    merged = validate_candles(merged)
    matched = (merged['volume'] > 0).sum()
    logger.info("Volume merged: %d/%d candles have non-zero volume", matched, len(merged))
    return merged


# ─── V5: Signal State Persistence ────────────────────────────────────────────

def save_signal_state(symbol: str, state: dict):
    """Persist SignalStabilizer state to DB so server restarts don't lose it."""
    import json
    init_db()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
    INSERT INTO signal_state (symbol, signal_history, last_fired_dir, last_fired_bar, bar_counter, reversal_count, last_candle_ts, updatedAt)
    VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    ON CONFLICT(symbol) DO UPDATE SET
        signal_history=excluded.signal_history,
        last_fired_dir=excluded.last_fired_dir,
        last_fired_bar=excluded.last_fired_bar,
        bar_counter=excluded.bar_counter,
        reversal_count=excluded.reversal_count,
        last_candle_ts=excluded.last_candle_ts,
        updatedAt=CURRENT_TIMESTAMP;
    """, (
        symbol,
        json.dumps(state.get('signal_history', [])),
        state.get('last_fired_dir'),
        state.get('last_fired_bar', -999),
        state.get('bar_counter', 0),
        state.get('reversal_count', 0),
        state.get('last_candle_ts'),
    ))
    conn.commit()
    conn.close()


def load_signal_state(symbol: str) -> dict:
    """Load persisted SignalStabilizer state from DB."""
    import json
    try:
        init_db()
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT signal_history, last_fired_dir, last_fired_bar, bar_counter, reversal_count, last_candle_ts FROM signal_state WHERE symbol=?", (symbol,))
        row = cur.fetchone()
        conn.close()
        if row:
            return {
                'signal_history': json.loads(row[0] or '[]'),
                'last_fired_dir': row[1],
                'last_fired_bar': row[2] or -999,
                'bar_counter':    row[3] or 0,
                'reversal_count': row[4] or 0,
                'last_candle_ts': row[5],
            }
    except Exception as e:
        logger.warning("Could not load signal state: %s", e)
    return {}
