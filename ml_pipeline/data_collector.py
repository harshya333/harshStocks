"""
Historical Data Ingestion & Live Market Collector
Fetches up to 90 days of 5-min NIFTY candles from Angel One SmartAPI,
deduplicates, and saves them to SQLite database (custom.db).
"""

import sys
import argparse
import logging
from datetime import datetime
import pandas as pd
from .config import NIFTY_TOKEN, BANKNIFTY_TOKEN, TIMEFRAME
from .angel_client import AngelClient
from .db_manager import init_db, save_candles, load_candles

logger = logging.getLogger("DataCollector")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")

def fetch_and_store_history(symbol: str = "NIFTY", days: int = 90) -> int:
    """Fetch historical candles from Angel One and persist to SQLite"""
    init_db()
    token = NIFTY_TOKEN if symbol == "NIFTY" else BANKNIFTY_TOKEN
    client = AngelClient()

    logger.info("Starting historical data collection for %s (%d days)...", symbol, days)
    df = client.fetch_historical_candles(
        symbol=symbol,
        symbol_token=token,
        interval=TIMEFRAME,
        days=days
    )

    if df.empty:
        logger.warning("No data returned from Angel One API for %s", symbol)
        # Check if local data exists
        existing = load_candles(symbol, TIMEFRAME)
        if not existing.empty:
            logger.info("Found %d existing candles in local database", len(existing))
            return len(existing)
        return 0

    saved_count = save_candles(df, symbol=symbol, timeframe=TIMEFRAME)
    logger.info("Historical data collection complete. %d candles stored.", saved_count)
    return saved_count

def run():
    parser = argparse.ArgumentParser(description="Options ML Data Collector")
    parser.add_argument("--symbol", default="NIFTY", help="Symbol to fetch (NIFTY / BANKNIFTY)")
    parser.add_argument("--days", type=int, default=90, help="Number of days of historical data")
    args = parser.parse_args()

    count = fetch_and_store_history(symbol=args.symbol, days=args.days)
    print(f"\n[DONE] Stored {count} candles for {args.symbol} in database.")

if __name__ == "__main__":
    run()

