"""
Backfill long NIFTY index history (5-min) for training.
    python -m ml_pipeline.backfill --days 540
Index candles only: expired futures contracts can't be downloaded, so older
bars have no volume -> volume features are treated as unknown (NaN) in training.
Run AFTER market hours.
"""
import argparse, logging
from .angel_client import AngelClient
from .db_manager import init_db, save_candles, load_candles

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=540)
    a = ap.parse_args()
    init_db()
    before = len(load_candles("NIFTY", "FIVE_MINUTE"))
    df = AngelClient().fetch_historical_candles("NIFTY", "99926000", "FIVE_MINUTE", days=a.days, exchange="NSE")
    if df.empty:
        print("No data returned"); return
    save_candles(df, "NIFTY", "FIVE_MINUTE")
    after = load_candles("NIFTY", "FIVE_MINUTE")
    print(f"NIFTY 5-min candles: {before} -> {len(after)}  ({after['timestamp'].min()} .. {after['timestamp'].max()})")

if __name__ == "__main__":
    main()
