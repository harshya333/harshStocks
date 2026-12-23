# Reliability checks (run: PYTHONPATH=ml_env/Lib/site-packages python tests/test_reliability.py). Touches no live data:
# the recorder writes to a temp folder; init_db runs on the real DB exactly as the server does.
import sys, tempfile, time
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ml_pipeline import db_manager, tick_stream as ts, flow_recorder as fr

# 1. init_db runs once per process
calls = []
orig = db_manager.get_connection
db_manager.get_connection = lambda: (calls.append(1), orig())[1]
db_manager._db_ready = False
db_manager.init_db(); n1 = len(calls); db_manager.init_db(); db_manager.init_db()
assert n1 == 1 and len(calls) == 1, calls
db_manager.init_db(force=True); assert len(calls) == 2
db_manager.get_connection = orig
print("init_db once-per-process: OK")

# 2. tick silence (market_window forced True; restored afterwards so later tests see the real function)
_real_market_window = ts.market_window
ts.market_window = lambda now=None: True
def at(h, m, s=0): return datetime(2026, 11, 27, h, m, s).timestamp()   # a Friday
def chk(now, last_tick, conn):
    ts._state["last_tick_at"], ts._state["connected_since"] = last_tick, conn
    return ts._tick_silence(now)
assert chk(at(9, 10), at(9, 0), at(9, 0)) is False                 # pre-open: never
assert chk(at(9, 15, 20), at(9, 0), at(9, 0)) is False             # clock starts at 09:15
assert chk(at(9, 15, 31), at(9, 0), at(9, 0)) is True              # 31 s into the session, no tick
assert chk(at(10, 0), at(9, 59, 50), at(9, 0)) is False
assert chk(at(10, 0), at(9, 59, 0), at(9, 0)) is True
assert chk(at(10, 0), None, at(9, 59, 45)) is False                # fresh reconnect gets 30 s
assert chk(at(15, 35), at(15, 0), at(9, 0)) is False               # after the session: never
assert chk(datetime(2026, 11, 28, 10, 0).timestamp(), at(9, 0), at(9, 0)) is False   # Saturday
ts.market_window = _real_market_window
print("tick silence rule: OK")

# 3. gap tracking (writes go to the scratchpad, never to data/flow_1s)
fr.SEC_DIR = Path(tempfile.mkdtemp())
k = {"i": 0}
def snap():
    k["i"] += 1
    now = time.time()
    return [{"token": "99926000", "kind": "IDX", "symbol": "NIFTY", "ltp": 26000 + k["i"], "age_sec": 0.1,
             "exch_ts_ms": int(now * 1000) + k["i"], "recv_at": now, "seq": k["i"]}]
ts.flow_snapshot = snap
for t in (datetime(2026, 11, 27, 10, 0, 0), datetime(2026, 11, 27, 10, 0, 1), datetime(2026, 11, 27, 10, 0, 15),
          datetime(2026, 11, 27, 10, 0, 16), datetime(2026, 11, 27, 10, 0, 20)):
    assert fr.record_second(t) == 1
fr.flush_seconds()
g = fr.status()["per_second"]["gaps_10s_plus"]
assert g["n"] == 1 and g["list"][0] == {"from": "10:00:01", "to": "10:00:15", "sec": 14}, g
assert fr._sec["errors"] == 0, fr._sec["last_error"]
print("gap tracking: OK", g)
