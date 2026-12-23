# A5 — Execution & production QA (16 Dec 2026, 01:42–03:30 IST; market closed, read-only)

Agent 5 (execution engineer / production QA). Clock times from the shell `date`. Every number below comes from a
command in this session; scratch scripts and outputs are in
`C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A5\` (`replay.py`, `lagcheck.py`,
`feedlag.py`, `fingerprint.py`, `out/replay_trades.csv`, `out/fill_lag.csv`, `tests_out.txt`).

## 1. Summary

- **Tests: 329 run, 329 OK, 0 failures, 0 errors, 0 skipped** (unittest discovery, 98.7 s; pytest is not installed).
- **Fill prices are real:** all 72 checkable entries and 73 exits equal a recorded best ask / best bid of that contract,
  received 0–1.27 s after the stored time. 1-lot depth was always ≥ 65 units at the best level: **depth slippage 0**.
  Spread paid: mean 0.47 pts a side (≈ ₹30.5 a lot). STOP/TARGET exits reproduce a per-state replay in 37 of 38.
- **P&L distortion 1 (High):** P1 trade #38 (1 Dec) had a 5-min time exit at 14:18 but was closed at 14:43:05 as a
  TARGET (+₹1,148.98) after a 27-min laptop/feed outage. P1's shown +₹611.39 becomes **−₹537.59 without it**
  (−₹889.13 at dated charges).
- **P&L distortion 2 (Medium):** 68 of 73 rows are stored at the old 0.10 % STT; the page's P1 total (+₹611.39) is
  +₹251.02 at the dated 0.15 % rate (`practice_stats` shows stored nets).
- **Engine bug (High, signal coverage):** `strategy_step` marks a 1-min bar as evaluated before checking its lag; when
  the PC clock runs ≥ ~1 s behind exchange time every bar is dropped. P1 fired **0 times on 7 of 11 logged days**
  (30 Nov, 2, 3, 4, 7, 14, 15 Dec) although the stored bars met the trigger 14–28 times on each of them.
- **Live check:** all GETs HTTP 200, `practice.p2.enabled = false`, `engine.practice = ["P1"]`; no errors or restarts
  in the logs since 15 Dec 17:14 (7 news-feed DNS warnings at 18:51).

## 2. Findings with evidence

### 2.1 Test suite (task 1)
Command (live root): `PYTHONPATH="ml_env/Lib/site-packages;." nice -n 10 python -m unittest discover -s tests -p "test_*.py" -v`
→ `Ran 329 tests in 98.720s` / `OK` (exit 0). No failures, so no tracebacks to report. Warnings only:
`RuntimeWarning: All-NaN slice` (nse_hist.py:226), pandas `UserWarning` about a non-SQLAlchemy connection
(part_bd_oi_wall/oi_wall.py:85), `DtypeWarning` (direction_engine.py:157). `tests/test_reliability.py` is a script, not a
TestCase: its asserts run at import and printed `init_db once-per-process: OK`, `tick silence rule: OK`,
`gap tracking: OK` (they are not in the 329). It runs `init_db()` on the real `db/custom.db` (idempotent
`CREATE ... IF NOT EXISTS`).
Safety check: a read-only fingerprint (sizes + mtimes of `db/`, `ml_pipeline/models/`, the forward-test and recorder
folders, and a SHA-256 of all `scalp_paper_trades` rows) before and after the run: **0 files changed**, rows 73 → 73,
same hash; `custom.db` mtime unchanged (01:23:04). Only new items: empty `db/custom.db-wal` (0 bytes) and
`custom.db-shm`, SQLite side files of WAL-mode connections.

### 2.2 Paper-execution code audit (task 2) — `ml_pipeline/scalp_engine.py`, `tick_stream.py`, `costs.py`

Verified correct (with data in 2.3): entry fill = live `best_ask` (`open_paper`, scalp_engine.py:506, 518), exit =
live `best_bid` (`_close` callers 579–588, `close_paper` 557); stale quotes refused (age ≤ 5 s by exchange time,
`_live_quote` 469, `tick_stream._view` 408–412); stop checked before target before time (578–583); charges from
`costs.charges` (scalp_engine.py:137–141) with STT 0.0625 / 0.10 / 0.15 % by date (costs.py:24); daily caps, P1
cooldown and one-open-per-rule respected in all 73 rows (P1 ≤ 10/day, next open ≥ 2 min after the last close).

| # | Issue | file:line | Severity | Distorts paper P&L? |
|---|---|---|---|---|
| B1 | Time exit and target/stop only run on a **fresh** quote. If the feed/laptop is down at `exit_by`, the trade stays open and is closed at the first fresh bid, by whatever rule fires then, with no flag. #38: exit_by 14:18:00 → TARGET at 14:43:05 (+₹1,148.98); #13 SHADOW: exit_by 14:31 → 14:50:23; #71 P2: 108 s late (15 Dec feed backlog). | scalp_engine.py:570–583 | **High** | Yes: P1 total flips sign (+611.39 → −537.59 without #38) |
| B2 | `strategy_step` sets `_last_eval_minute["ts"] = last` before the lag check `0 <= lag <= 50`. The index bar is flushed on the first tick of the next *exchange* minute; with the PC clock behind exchange time the first evaluation has lag < 0 and the bar is never evaluated again. | scalp_engine.py:735–743 (flush: tick_stream.py:130–137) | **High** (coverage) | Indirectly: the P1 sample (54 trades) exists only on days with a small clock offset; any future `strategy_step` rule is blind on such days |
| B3 | Page/summary nets use stored `net_rs`; 68 rows closed before the 14 Dec fix carry STT 0.10 %. `practice_stats` shows P1 +₹611.39; dated = +₹251.02. (`analytics` has `net_rs_current_charges`, the page does not use it.) | scalp_engine.py:1162–1171 | Medium | Yes (display, −₹360.37 for P1) |
| B4 | 15:20 force exit with no fresh quote books the **last live bid**, which can be many minutes old; a trade still open the next day is closed at the next morning's bid labelled "TIME 15:20". No row has hit this yet. | scalp_engine.py:584–588 | Medium | Possible |
| B5 | Freshness uses PC clock − exchange time; the PC clock was 1.08 s (14 Dec) and 1.55 s (15 Dec) **behind** (median recv − exch in `flow_raw`), so a quote up to ≈ 6.5 s old passes the 5 s rule (and the audit range −3.9 to +1.1 s would make it 1–9 s). | tick_stream.py:408–412 | Low–Medium | Small |
| B6 | `opened_at` / `closed_at` are taken before DB work; 6 of 145 fills used a quote received 1.05–1.26 s after the stored second (ids 20, 33, 36 entries; 44, 46, 69 exits); time exits at minute boundaries were 1–4 s late on 7 trades and STOP #55 was 4.1 s late (−0.55 pts = −₹35.75). Probable cause: SQLite writes at minute boundaries (index-bar flush runs `save_candles` while holding the tick lock, tick_stream.py:122–137) — mechanism **UNVERIFIED**. | scalp_engine.py:477/498, 564; tick_stream.py:122–137 | Low | Noise (see 2.3 e) |
| B7 | On expiry days `_choose_contract` buys the **next** weekly (1, 8, 15 Dec trades used 7-DTE contracts), not the expiring "nearest" contract named in the mission; ATM is taken from index spot (`round()` = banker's rounding at exact x25/x75), not the forward. | scalp_engine.py:717–724, 774, 914 | Low (scope note) | No |
| B8 | The index-freeze guard only changes the page decision and the candle panel; `strategy_step`, `monitor_step` and the paper engine ignore it (a frozen-but-timestamped index still counts as live, line 752). No effect today (no tradable rule). | scalp_engine.py:752, 1078–1082 | Low | No (today) |
| B9 | Port 3001 binds `0.0.0.0` with no authentication; `POST /scalp/paper/open` (MANUAL) and `/paper-trade/log` are reachable from the LAN unless the Windows firewall blocks it (**UNVERIFIED**). | api_server.py:796, 649–658 | Low | Possible (MANUAL rows) |
| B10 | Concurrency: the max-open check and the INSERT in `open_paper` are not atomic (ScalpLoop vs API thread). | scalp_engine.py:495–520 | Low | Unlikely |

Monitor cadence: one ScalpLoop pass (`monitor_step` → `strategy_step` → `p2_step` (no-op since P2 is off) →
`candle_size_step`) then `sleep(1.0)` (api_server.py:244–259), i.e. ≥ 1 s per pass, 09:15–15:30 only.

Evidence for B2 (log `ml_server.log`, 29 Nov – 15 Dec; stored bars `candles` ONE_MINUTE_TICK, read-only):

| Day | median second-of-minute of the index bar flush | P1 signals/alerts logged | r2 triggers in stored bars 09:30–15:00 |
|---|---|---|---|
| 30 Nov | 57.9 | 0 | 14 |
| 1 Dec | 59.5 | 10 (cap) | 25 |
| 2 / 3 / 4 Dec | 58.3 / 57.9 / 57.6 | 0 / 0 / 0 | 20 / 22 / 25 |
| 7 Dec | 56.0 | 0 | 20 |
| 8 Dec | 0.38 (after :00) | 10 (cap) | 21 |
| 9 Dec | 59.6 | 10 (cap) | 34 |
| 10 Dec | 58.3 (64 % before :00) | 7 movement alerts | 10 |
| 14 / 15 Dec | 58.5 / 58.1 | 0 / 0 | 19 / 27 |

`scalp_engine.py` was not changed between 29 Nov (30a0ede) and 9 Dec 18:55 (cb6a6b7), so P1 was enabled throughout.
The engine heartbeat `engine.bar_close_to_eval_sec` exposes the negative lag but nothing reads it (grep: only
scalp_engine.py).

### 2.3 Replay of every closed paper trade against recorder quotes (task 3)
Data: `scalp_paper_trades` (73 CLOSED: 54 P1, 15 P2, 4 SHADOW H6B; 25 Nov – 15 Dec) opened with `mode=ro`.
`data/flow_raw` exists only for 14 and 15 Dec (11 Dec lost, no 12/13), so the 5 trades of 15 Dec were replayed on
every message; all 73 were replayed on `data/flow_1s` (one stored state per instrument per PC second). #1's entry
(11:04) precedes the first recorder row (11:30:03 on 25 Nov).

a) Price fidelity (`lagcheck.py`): entries 72/72 and exits 73/73 equal a recorded ask/bid — 94 at the state current
at the stored second, 45 arriving within 1 s after it, 6 arriving 1.05–1.26 s after it (B6). flow_raw (15 Dec): 5/5
and 5/5, max lag 0.28 s. **No fabricated or stale fill found.**

b) Slippage versus the "ask in / bid out" assumption: extra slippage beyond the touch = **0.00 pts** (65-unit VWAP on
the recorded book equals the touch in 77/77 entries and 77/77 exits; best-level size min 65, median 260–325).
Spread inside the assumption: entry mean 0.472 / median 0.45 / max 0.90 pts; exit mean 0.478 / 0.45 / 0.90 pts.

c) Exit triggers: STOP/TARGET closed a median 0.15 s after the first recorded crossing (range −1.0 to +4.1 s; negative
= truncated second); 37/38 exit prices identical to a replay on every recorded state; #55 4.1 s late, −0.55 pts. No
TIME-exited trade had a recorded stop/target crossing before its exit that the engine missed. Stored max/min bid
match the recorder in 60/73 and 58/73 (the engine polls once a second; the recorder sees more states).

d) Outages while a trade was open (all-instrument gaps in `flow_1s`): 1 Dec 14:15:51–14:43:05 (1,634 s; log: silence
after 14:15:35, DNS failures 14:19:48, reconnect 14:43:04.9, "CLOSE #38 @ 271.95 (TARGET)" 14:43:05.444);
25 Nov 14:19–14:50:24 (1,883 s, #13). 15 Dec 11:19:30–11:24:12: feed backlog, messages arriving 35–182 s late
(flow_raw recv − exch), Angel REST timeouts and ConnectionResetError in the log, stream reconnect 11:24:05;
the engine correctly refused the lagged quotes and closed #71 at 11:24:13 (108 s late). 15 Dec: 0.60 % of option
messages > 5 s behind baseline (one episode 11:20–11:27); 14 Dec: 0.04 %. Daily no-message stretch: 15 Dec
14:27–14:51; 14 Dec 09:15–11:03 (holiday latch) plus the afternoon gap.

e) Re-simulation of the engine's own rules on recorded quotes, polled each second (69 trades without outages):
nets differ from the dated nets by −₹398.97 in total (mean |difference| ₹11.99 a trade); −₹434.66 of it is the 32
TIME exits, where the engine read its quote 0–4 s into or after the exit second and the replay uses the state at the
exact second. Sign varies by trade (e.g. #25 −₹172, #51 +₹42); with 32 trades this is timing noise, not evidence of
a bias either way.

f) Costs recomputed with `costs.charges(entry, exit, 65, day)`: stored costs equal the dated costs only for the 5 rows
of 15 Dec; the 68 earlier rows used 0.10 % STT.

| Rule | n | Stored net ₹ | Dated net ₹ | Dated net without outage trades |
|---|---|---|---|---|
| P1 | 54 | +611.39 (27 wins) | +251.02 (26 wins) | −889.13 (n 53, without #38) |
| P2 | 15 | −1,862.80 | −1,910.58 | −1,760.83 (n 14, without #71) |
| H6B SHADOW | 4 | +1,866.77 | +1,834.58 | — |
| All | 73 | +615.36 | +175.02 | — |

### 2.4 Live app (task 4) — read-only GETs, 16 Dec 01:49
18 GETs, all HTTP 200. Response time: `:3001/scalp/signal` 45–156 ms; `:3001/scalp/candle-size` 2.7–5.1 ms;
`:3000/api/scalp/signal` 78–700 ms (first call 700 ms; Next.js runs as `next dev`). Payload: `decision: NO_DATA`
("No index data from the tick stream", correct at night), `practice.p2 = {"enabled": false}`,
`engine.practice = ["P1"]`, `practice.all = {n 54, wins 27, net_rs 611.39}` (stored nets, see B3),
`candle-size: ok false, reason "market closed"`. Market-hours response times: **UNVERIFIED**.
`watchdog.log`: last event 15 Dec 17:14:40 "ML server DIED (exit_code=4294967295)" → restart #8 at 17:14:55
(PID 2964, the planned restart after d34146c; the watchdog labels planned restarts as "DIED"); nothing after.
Watchdog PID 35512 running since 9 Dec 08:08:49. `ml_server.log` since 15 Dec 17:14 (lines 71,457–71,531): startup
clean; 0 ERROR / Traceback; 7 WARNING, all at 18:51:56 (news feeds RBI, ET, BS, Livemint, Moneycontrol, Google News,
NSE: DNS NameResolutionError); bhavcopy 19:37 missing (ConnectionError), loaded at 20:00 (1,983 rows). The EOD chain
re-ran after the 17:14 restart (order-flow EOD, post-mortem "73 closed, 72 with recording", backup ok=True) because
its once-a-day latch is in memory.

## 3. Verdict table

| Claim | Verdict | Evidence |
|---|---|---|
| Entries fill at the live ask, exits at the live bid | CONFIRMED | 2.3 a |
| Paper fills never use stale quotes | CONFIRMED (5 s by a skewed clock, B5) | 2.3 d (#71) |
| Paper results reflect each rule's own exits | REFUTED for #38, #13, #71 | B1, 2.3 d |
| Shown practice nets include the correct STT | REFUTED for 68 of 73 rows | B3, 2.3 f |
| P1 detector evaluates every closed bar | REFUTED | B2 table |
| P2 is switched off live | CONFIRMED | 2.4 |
| 1-lot depth adds slippage | REFUTED (0 in 77/77) | 2.3 b |
| Stop/target evaluated about once a second | CONFIRMED (median 0.15 s after crossing; outliers 1–4 s) | 2.3 c |
| Market-hours latency of the endpoints | UNVERIFIED | night only |

## 4. Recommendations (ranked; the Project Owner decides; nothing was changed)

1. **Fix B2** (set the "evaluated" marker only after the lag check, or measure lag from the bar's exchange time). Value:
   P1 alerts and any future rule see every bar; cost ~5 lines + a test; risk low (P1 is movement-only).
2. **Flag outage trades (B1):** when no fresh quote exists at `exit_by`, mark the row (e.g. `exit_reason` "TIME
   (no live quote since …)") and exclude such rows from practice/forward stats; restate P1 as −₹537.59 stored /
   −₹889.13 dated in MODEL_PERFORMANCE §4. Cost small; risk none to running tests.
3. **Show dated nets on the page (B3)** (`_net_at_current_charges` already exists). Cost ~3 lines.
4. Resync the PC clock (Windows Time; owner's yes needed, system setting) — fixes B2's trigger and B5.
5. Force exit (B4): never use a last bid older than e.g. 30 s; leave the row OPEN-STALE for review instead.
6. Back up `data/flow_raw` (see architecture notes); add `bar_close_to_eval_sec < 0` and feed backlog (recv − exch
   > 5 s) to the health alerts.

## 5. Data read
`db/custom.db` (read-only): `scalp_paper_trades` (all 73 rows), `candles` NIFTY ONE_MINUTE_TICK 25 Nov – 15 Dec.
`data/flow_1s/`: 2026-11-25, 11-26, 11-27, 12-01, 12-08, 12-09, 12-10, 12-15 (trade tokens), 12-01 and 11-25
(timestamps/kinds 14:10–14:52). `data/flow_raw/`: 2026-12-14, 2026-12-15. Logs: `ml_server.log`, `watchdog.log`.
`ml_pipeline/models/scalp_postmortem.json` (structure only). Scheduled-task SKILL.md files (architecture notes).
No protected data (Breeze, reserves, anything after 15 Dec) was opened.

## 6. Limitations
- `flow_1s` keeps one state per instrument per second, so intra-second quotes are missing for 68 of 73 trades; only
  15 Dec has message-level data.
- `opened_at`/`closed_at` are whole seconds; the engine's exact read time inside the second is unknown (2.3 e).
- Cause of the 1–4 s minute-boundary delays (DB contention) is a hypothesis: **UNVERIFIED**.
- Whether 3001 is reachable from the LAN (B9): **UNVERIFIED** (firewall not inspected).
- STT 0.15 % from 1 Apr 2026 is taken from costs.py / project docs; the NSE circular was not re-checked (no web access
  used): **UNVERIFIED** by A5.
