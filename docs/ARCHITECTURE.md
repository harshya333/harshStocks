# ARCHITECTURE.md — how the system is built and why

Last updated: 10 Dec 2026, 03:15. This supersedes the older 25 Nov overview in `docs/SCALPING_DASHBOARD.md`.

> **16 Dec 2026, 03:35:** A5's code-verified audit lists 10 places where this file is out of date (P2 listed, six ML-server threads
> missing, the dashboard runs as a dev server, stale scheduled-task list, `data/flow_raw` not backed up). Until this file
> is rewritten, the current map is `docs/agent_reports/2026-12-16_A5_architecture_notes.md`.

## 1. Processes (one Windows laptop)

| Process | Started by | Port | Role |
|---|---|---|---|
| `ml_server_watchdog.py` | `start_stack.ps1` (Startup folder / scheduled task, single-run mutex, Normal priority) | — | Keeps the ML server alive; restarts it about 15 s after it stops |
| `python -m ml_pipeline.api_server` (FastAPI) | the watchdog | 3001 | Market data, recorder, scalping engine, ATC engine, all research endpoints |
| Next.js dashboard (`src/app`) | `start_stack.ps1` | 3000 | `/` ATC, `/scalping` scalping page; `/api/*` proxies to :3001 |

## 2. Threads inside the ML server (`api_server.py`)

| Thread | Cadence | Does |
|---|---|---|
| `FlowRecorder` (`_flow_loop`) | 0.2 s, 09:15–15:30 | `record_second` → `data/flow_1s/<day>.csv.gz`; `record_minute` → SQLite. After 15:35: order-flow features + walk-forward (Parts I/K), order-flow live EOD (Part U), trade post-mortem (Part R), verified data backup |
| `ScalpLoop` (`_scalp_loop`) | 1 s, 09:15–15:30 | `monitor_step` (paper exits on the live bid), `strategy_step` (P1 movement alert), `p2_step` (P2 Day-memory practice), `candle_size_step` (Part AS panel + forward log + index-freeze log) |
| `OptionSetupLoop` | 20 s | ATC strategy (separate, unchanged) |
| `FeederStarter`, `DecisionFit` | start-up | Angel 5-min candle feeder; decision model fit if missing |

## 3. Data flow

```
Angel SmartAPI WebSocket 2.0 (tick_stream.py)
  NIFTY index + VIX (QUOTE) · near future (recorded only; never used in new work) · ATM ± 5 strikes CE/PE
  (SNAP_QUOTE, re-centred when ATM moves) · 10 heavy stocks (SNAP_QUOTE)
        │  live_snapshot(): last values + exchange timestamps + age
        ├──► raw_recorder.push (10 Dec) ──► data/flow_raw/<day>.csv.gz: EVERY message, recv ms, 09:15–15:30
        ├──► flow_recorder.record_second ──► data/flow_1s/<day>.csv.gz (1 row per instrument per second)
        │                                    columns: ts, token, kind, symbol, strike, expiry, ltp, best bid/ask,
        │                                    5-level book quantities, totals, volume, OI, ltq, exch_ts_ms, recv_ms, seq
        ├──► scalp_engine (signal_view, P1, P2, candle size) ──► /scalp/* ──► /scalping page
        └──► 1-min bars ──► SQLite (candles) ──► ATC engine
ICICI Breeze history (breeze_history.py, one-off downloads) ──► data/breeze_1s/<day>/CE_*/PE_* (FUT files never read)
        └──► history_bench cache data/history_bench/<day>.pkl (synthetic forward F = median K + C − P, 1-s grid)
```

- **Dev / validation split for Breeze:** 14 May – 31 Aug development; **1 Sep – 24 Nov reserved** (owner, 9 Dec)
  for a one-time validation of a candidate that survives development.
- **Paper trades:** SQLite table `scalp_paper_trades` (sources PRACTICE, MANUAL, SHADOW); entries at the live ask,
  exits at the live bid, charges for lot 65. **No broker order path exists for scalping.**

## 4. Research and test harness

- Pre-registration first, in `docs/SCALP_RESEARCH.md`, committed before code; one run; results appended.
- Forward tests write only their own folders and check file fingerprints before and after each scoring run
  (`lgb_shadow.py`, `day_memory.py`).
- Route 3 (10 Dec): `ml_pipeline/research/nse_tbt/nse_hist.py` parses NSE Historical Order & Trade files (FULL / TRIM,
  jiffy time), validates them, rebuilds the book and labels the aggressor; samples in `data/nse_sample/` (untracked).
- Research scripts: `ml_pipeline/research/part_*`; failed code: `ml_pipeline/retired/` (not importable).
- Daily automation (Claude desktop scheduled tasks):
  - `nifty-forward-test-scoring`, weekdays about 16:03: AE, AH, Trade Gate, Part X, Part AS forward, recorder audit,
    Part AT hint check (`ml_pipeline/research/move_hints/`).
  - `nifty-daily-health-check`, weekdays about 16:12: read-only health → `docs/HEALTH_LOG.md`.
  - `nifty-scalping-daily-research`, daily about 19:02: desk research → `docs/RESEARCH_LOG.md`.
- Tests: `python -m unittest discover -s tests -p "test_*.py"` (226 tests on 10 Dec); TypeScript `tsc --noEmit`.

## 5. Key technical decisions

| Decision | Why |
|---|---|
| Paper only; no scalping broker path | No validated edge (MODEL_PERFORMANCE.md) |
| No futures data in new work (owner, 7 Dec) | Scope; the synthetic forward replaces it |
| Measure direction on the synthetic forward / real premium, not the index LTP | The index lags the options by 1–5 s (R3) |
| Index-freeze guard on the page (10 Dec) | Audit found the index LTP stuck 13–15 min from about 15:15 on 5 days while options traded; the page must not show that as live |
| Candle forecasts on clock-aligned candles from 09:15 | Matches what the owner sees on a chart |
| Two git copies (live Downloads copy, mirror `C:\Stock`), push only `data-backup` | Owner's backup rule; the repo is private |

## 6. Known infrastructure limits (see PROJECT_STATUS.md)

- The PC clock is not synchronised: the Windows Time service is stopped; the offset to exchange time was −3.9 s to
  +1.1 s across recorder days and 1.6 s behind NTP on 10 Dec. Age checks use exchange timestamps against the PC clock.
- A daily recording gap of about 24–31 minutes (the commute, about 14:15–14:42) and late starts on some days.
- 1-s snapshots only: no trade-by-trade data, no aggressor flag (Parts AL, AP).
