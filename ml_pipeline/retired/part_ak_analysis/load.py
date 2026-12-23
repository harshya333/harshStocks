"""Load NIFTY 5-minute index candles from the app DB (read-only) into a per-day matrix."""
import sqlite3, numpy as np, pandas as pd
DB = "C:/Users/HarshadP/Downloads/Stock/optionscorrectworking2/db/custom.db"

def load5():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    df = pd.read_sql("select timestamp, open, high, low, close from candles where symbol='NIFTY' and timeframe='FIVE_MINUTE' order by timestamp", c)
    df["ts"] = pd.to_datetime(df["timestamp"]); df["day"] = df.ts.dt.strftime("%Y-%m-%d")
    df["slot"] = ((df.ts.dt.hour * 60 + df.ts.dt.minute) - (9 * 60 + 15)) // 5      # 0 = 09:15 bar .. 74 = 15:25 bar
    df = df[(df.slot >= 0) & (df.slot <= 74)]
    C = df.pivot_table(index="day", columns="slot", values="close", aggfunc="last").reindex(columns=range(75))
    O = df.pivot_table(index="day", columns="slot", values="open", aggfunc="first").reindex(columns=range(75))
    H = df.pivot_table(index="day", columns="slot", values="high", aggfunc="max").reindex(columns=range(75))
    L = df.pivot_table(index="day", columns="slot", values="low", aggfunc="min").reindex(columns=range(75))
    vix = pd.read_sql("select substr(timestamp,1,10) day, close from candles where symbol='INDIAVIX' and timeframe='ONE_DAY'", c).set_index("day")["close"]
    return C, O, H, L, vix

if __name__ == "__main__":
    C, O, H, L, vix = load5()
    full = C.notna().sum(axis=1)
    print("days", len(C), "first", C.index[0], "last", C.index[-1])
    print("bars per day: min", full.min(), "median", full.median(), "days < 70 bars:", (full < 70).sum())
    print(full[full < 70].to_string()[:800])
    print("vix days", len(vix))
