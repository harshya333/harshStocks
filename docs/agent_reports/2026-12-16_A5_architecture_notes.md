# A5 — Architecture notes: the running system as verified in code and on the machine (16 Dec 2026, 03:30 IST)

Read-only. Sources: code `file:line`, `Get-NetTCPConnection` / `Get-CimInstance Win32_Process` (01:5x), Windows Task
Scheduler query, the Claude scheduled-task list (`list_scheduled_tasks`) and their SKILL.md files, logs.

## 1. Summary
One Windows laptop runs everything: a Python watchdog that keeps the FastAPI ML server alive (port 3001, 0.0.0.0),
and a Next.js **dev** server (port 3000). The ML server holds ~13 background threads: tick stream, two recorders, the
1-s scalping loop, the 20-s ATC loop, the 5-min candle feeder, news, order-flow shadow engine and health monitor.
Paper trades live in SQLite; forward-test results in `data/<test>/` and `ml_pipeline/models/<test>/`. Four Claude
scheduled tasks run after the close / in the evening. `docs/ARCHITECTURE.md` (10 Dec) is out of date in 10 places (§7).

## 2. Processes and ports (observed 16 Dec ~01:55)

| PID | Process | Started | Role |
|---|---|---|---|
| 35512 | `python.exe ml_server_watchdog.py` | 9 Dec 08:08:49 | Starts the server, `/health` check every 10 s, restart 15 s after death or after 6 failed checks (60 s); max 20 restarts/h; rotates `ml_server.log` > 10 MB at (re)start or one weekend restart (ml_server_watchdog.py) |
| 2964 | `python.exe -m ml_pipeline.api_server` (child of 35512) | 15 Dec 17:14:55 (restart #8) | FastAPI, listens **0.0.0.0:3001** (api_server.py:796) |
| 32632 → 28516 → 28448 | `npm run dev` → `next dev -p 3000` → Next server | 9 Dec 08:08:51 | Dashboard, listens `:::3000`; `/api/scalp/*` proxies GETs (signal, overview, trades, analytics, postmortem, orderflow-live, candle-size) and POSTs (paper/open, paper/close) to 127.0.0.1:3001 with a 10 s timeout (`src/app/api/scalp/[...path]/route.ts`) |

Start-up: Startup-folder `NIFTY-Trading-Stack.cmd` and Windows task `NIFTY-Trading-Stack-AutoStart` (triggers: logon
+20 s, daily 09:00, an event trigger +30 s; last run 16 Dec 00:51:12 result 0; next 09:00) both run
`start_stack.ps1` (single-run mutex, raises itself to Normal priority, starts the watchdog if absent and `next dev`
if port 3000 is free). Python: `C:\Users\HarshadP\AppData\Local\Programs\Python\Python311\python.exe`.

## 3. Threads inside the ML server (code-verified)

| Thread (name) | Started at | Cadence / hours | Does |
|---|---|---|---|
| `FeederStarter` → `LiveDataFeeder` | api_server.py:142; live_data_feeder.py:478 | after each 5-min candle close; also ~every 21 s "Volume merged" | Angel REST candles (5-min, 1-min), futures volume, option snapshots; spawns `OptionHistoryJobs` (live_data_feeder.py:414): option harvest, futures OI, bhavcopy and participant-OI loads (hourly in the evening) |
| `DecisionFit` | api_server.py:155 | once at start | fits decision tables if missing |
| `NewsLoop` | news_events.py:352 | ~30 min | RSS/NSE news into SQLite |
| `TickStream` + per-connection `TickHeartbeat` | tick_stream.py:389, 345 | 09:00–15:40 weekdays; heartbeat 10 s | Angel WebSocket 2.0: NIFTY + VIX (QUOTE), near future, 10 heavy stocks, ATM ±5 CE/PE of the two nearest weeklies (SNAP, re-centred), plus `_watch` tokens of open paper trades; builds 1-min bars and saves them to `candles`/`futures_candles` ONE_MINUTE_TICK **while holding the tick lock** (tick_stream.py:122–137); 30 s tick-silence reconnect; holiday latch |
| `RawRecorder` | raw_recorder.py:109 (lazy, first message) | flush every 5 s, 09:15–15:30 | every WebSocket message → `data/flow_raw/<day>.csv.gz` (first file on disk: 14 Dec) |
| `FlowRecorder` (`_flow_loop`) | api_server.py:168 | 0.2 s, 09:15–15:30; after 15:35 once a day (in-memory latch) | `record_second` → `data/flow_1s/<day>.csv.gz` (changed instruments, age ≤ 10 s); `record_minute` → table `option_flow_1m`; EOD: order-flow features + walk-forward, Part U live EOD, Part R post-mortem (`ml_pipeline/models/scalp_postmortem.json`), `data_backup.run` |
| `ScalpLoop` (`_scalp_loop`) | api_server.py:166 | pass + `sleep(1.0)`, 09:15–15:30 weekdays | `monitor_step` (paper exits at live bid), `strategy_step` (P1 movement alert; STRATEGY/SHADOW registries empty), `p2_step` (no-op: P2 removed 15 Dec, d34146c), `candle_size_step` (Part AS panel, `data/candle_range/<day>.csv`, index-freeze log) |
| `OptionSetupLoop` | api_server.py:164 | 20 s, 09:20–15:15 | ATC (option_setups.py, unchanged) → `option_paper_trades` |
| `orderflow-live` | orderflow_live.py:357 | live | Part U order-flow engine, mode SHADOW (opens `ORDERFLOW` paper trades only in SIGNALS mode, orderflow_live.py:202–234) |
| `HealthMonitor` | health_monitor.py:196 | 15 s | alerts (stream down 90 s, no ticks 120 s, recording stalled 120 s, disk < 5 GB) → `/health/alerts`, Windows notification |

## 4. Data flows
```
Angel WebSocket ─► tick_stream._ticks ─┬─► raw_recorder ─► data/flow_raw/<day>.csv.gz (every message, recv ms)
                                       ├─► flow_recorder ─► data/flow_1s/<day>.csv.gz + option_flow_1m (SQLite)
                                       ├─► 1-min bars (ONE_MINUTE_TICK) ─► SQLite candles ─► strategy_step (P1), ATC
                                       ├─► scalp_engine (signal_view, monitor, candle size) ─► /scalp/* ─► Next /scalping
                                       └─► orderflow_live (SHADOW rows, data/live_shadow)
Angel REST (LiveDataFeeder) ─► candles FIVE_MINUTE / ONE_MINUTE, futures, option snapshots, bhavcopy, participant OI
Breeze (scheduled task, after close) ─► data/breeze_1s/<day>/  ─► history_bench caches
```

## 5. Where results live
- Paper trades: `db/custom.db` table `scalp_paper_trades` (sources PRACTICE, SHADOW used so far; MANUAL, STRATEGY,
  ORDERFLOW allowed; 73 CLOSED rows on 16 Dec); ATC: `option_paper_trades`.
- Forward tests: Part AE `data/lgb_shadow/running.json` + `ml_pipeline/models/lgb_shadow/look*_report.json`; Part AH
  `data/day_memory/` + `models/day_memory/`; Part BE `data/ae_money/` + `models/ae_money/`; Part AS
  `data/candle_range/`; order-flow `models/orderflow_model_report.json`; Part X `models/moment_start/`; Trade Gate
  `models/trade_gate/` and `data/trade_gate/`; Part AT `models/move_hints/`; BC-2
  `ml_pipeline/research/chain_anatomy/bc2_report.json` (when run).
- Backup (`data_backup.py`, EOD): `data/flow_1s`, `data/live_shadow`, finished `data/breeze_1s` days, small DB tables
  daily, full DB weekly, to the targets in `backup_targets.json` (git branch `data-backup` for git targets).
  **Not backed up:** `data/flow_raw` (irreplaceable, ~50–80 MB a day) and the forward-test folders
  (`data/lgb_shadow`, `day_memory`, `ae_money`, `candle_range`) — `SOURCES` at data_backup.py:38. `data/` is untracked in git.

## 6. Scheduled tasks (Claude desktop; `list_scheduled_tasks`, 16 Dec)

| Task | Cron (+ jitter) | Next run (IST) | Enabled | Does |
|---|---|---|---|---|
| `breeze-history-extend` | `50 15 * * 1-5` (+546 s) | 16 Dec 15:59 | yes | one free Breeze batch (Part BA extension 174 days, then 2024–25 history 222 days); BC-2 once at 100 extension days |
| `nifty-forward-test-scoring` | `50 15 * * 1-5` (+801 s) | 16 Dec 16:03 | yes | scores Part AE, AH, BE (AE-money), recorder audit, raw-recorder row count; writes `CONSOLIDATED_ASSESSMENT.md` once when AE, AH, BC-2 are final. Trade Gate, Part X, AS, AT scoring paused |
| `nifty-daily-health-check` | `10 16 * * 1-5` (+107 s) | 16 Dec 16:11 | yes | read-only health → `docs/HEALTH_LOG.md` |
| `nifty-scalping-daily-research` | `0 19 * * *` (+91 s) | 16 Dec 19:01 | yes | nightly search + at most one pre-registered buy-side test on data on disk |
| `p2-guard-restart-10dec` | one-time 10 Dec 15:35 | — | no (ran) | restarted the server for the P2 chop guard |

## 7. What is outdated in `docs/ARCHITECTURE.md` (last updated 10 Dec 03:15)
1. §2 ScalpLoop row still lists `p2_step` "P2 Day-memory practice": P2 is off since 15 Dec 17:14 (d34146c); `p2_step` returns at once.
2. §2 thread table is incomplete: missing `TickStream`/`TickHeartbeat`, `RawRecorder`, `LiveDataFeeder` + `OptionHistoryJobs`, `NewsLoop`, `orderflow-live`, `HealthMonitor` (§3 above).
3. §2/§3 raw recorder "(10 Dec)": the first file on disk is 14 Dec (11 Dec lost to the holiday latch); only 14 and 15 Dec exist.
4. §1 "Next.js dashboard": it runs as `next dev` (development server), started 9 Dec, no restart guard.
5. §1 omits the Windows task `NIFTY-Trading-Stack-AutoStart` (logon, 09:00 daily, event trigger) and that 3001 binds 0.0.0.0 without authentication.
6. §4 scheduled tasks: scoring task now covers AE, AH, BE + recorder audit + raw-recorder count (not Trade Gate, Part X, AS forward, AT); `breeze-history-extend` is missing; the health check is ~16:11, not 16:12.
7. §4 "226 tests on 10 Dec": now 329 (unittest, 16 Dec 01:46, all OK); pytest is not installed.
8. §3 paper-trade line: correct about ask/bid fills, but should say stored `net_rs` of rows closed before 14 Dec use STT 0.10 % (dated recomputation only in `analytics.net_rs_current_charges`), and that on expiry days the next weekly is bought.
9. §6 clock: measured in `flow_raw`, PC clock 1.08 s (14 Dec) and 1.55 s (15 Dec) behind exchange; this also disables `strategy_step` bars (A5 execution report, B2). Feed backlog episodes (15 Dec 11:20–11:27, up to 182 s) are not mentioned.
10. §3/§6 backup: `flow_raw` and forward-test folders are not in the backup sources.

## 8. Data read / limitations
Code files named above, `start_stack.ps1`, `ml_server_watchdog.py`, the five SKILL.md files, process / port / task
listings, `ml_server.log`, `watchdog.log`. Firewall rules and `backup_targets.json` contents not inspected
(**UNVERIFIED** whether 3001 is reachable from the LAN and where backups go).
