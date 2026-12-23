# PROJECT_STATUS.md — NIFTY 50 ATM options scalping system

Last updated: 10 Dec 2026, 12:45 (market open; Parts AT–AY). Owner's objective: a reliable real-time system for the nearest ATM
NIFTY CE/PE, 2–20 minute holds, with validated BUY CE / BUY PE signals, entry, target, stop and exits. Paper only.


## Update 16 Dec 2026, 19:30 — cycle 7
30-min ATM direction search: candidate C1 (IV residual) FAILED on 91 dev days (186 trades, accuracy 0.451, −₹2.38 / unit
after costs). Closed. Nothing activated.

## Update 16 Dec 2026, 18:40 — cycle 6
Strike × hold comparison (STRUCT-L1) done and red-teamed: every variation loses after costs; the binding constraint
is direction skill, not strike or hold. HP-15 FAIL; 0-DTE parked. B2/B3 engine fixes confirmed live. Nothing activated.

## Update 16 Dec 2026, 03:35 — five-agent team, cycle 1 (audit); details in AGENT_REVIEWS.md
- Five real subagents (A1 research, A2 data, A3 models, A4 red team, A5 execution QA) audited the project; their
  reports are in `docs/agent_reports/`. No new buy method qualifies (A1); A4 re-tested the main claims (R2 refuted as
  worded: it holds for the index, not the ATM premium; R1, R9, Part AS and the forward tests' scoring confirmed with
  caveats).
- Engine bugs fixed (code, tests 334 / 334 OK; live after the next post-close restart): late time exits after an outage
  were booked as targets (B1); bars were skipped for good when the PC clock ran behind (B2); practice totals used the
  old STT (B3).
- P1's paper record restated: +₹611.39 was false (one outage trade, #38, +₹1,148.98); −₹537.59 stored without it,
  −₹889.13 at dated charges (A5's figures).
- **Laptop goes into Modern Standby every weekday 14:13–14:39 for 24–32 minutes** (Windows System log), so every forward
  test misses ≈ 8 % of each session. Fix needs the owner (keep plugged in and awake in market hours).
- Scope: the order-flow shadow test, Part X and the V12 / decision features use NIFTY futures data (outside the
  mission); stopping the order-flow test awaits the owner's yes. ATC unchanged by order.

## OWNER DECISION 10 Dec 2026 — Option B (overrides the lists below)

No new experimental strategies. Only three experiments continue, under their pre-registered rules (no parameter or
threshold change after results):

| Experiment | What | Verdict when | Run by |
|---|---|---|---|
| Part AE | Frozen LightGBM direction | Look 10 (~22 Dec), look 20 (early Jan) | Task `nifty-forward-test-scoring`, weekdays ~16:03 |
| Part AH | Day-memory rule, money first | Look 10 (~22 Dec), look 20 (early Jan) | Same task |
| Part BC-2 | 10-min range warning, CE+PE, 15/20 min | Once, when 100 Breeze extension days exist (~6 token days) | Task `breeze-history-extend`, weekdays ~15:59 |

- Recorders keep running (flow_1s, raw recorder from 11 Dec). All historical, training and reserved data kept
  (Reserve-A Sep–Nov 2026 unopened; Reserve-B Jan–Mar 2026 never downloaded).
- Paused: Trade Gate, Part X, Part AS, Part AT scoring; the daily desk-research task. Code and data untouched.
- No unvalidated BUY CE/PE signals; ATC and the movement detector unchanged; zero additional cost.
- When AE, AH and BC-2 are all final, the scoring task writes `docs/CONSOLIDATED_ASSESSMENT.md` once.
- A new experiment only if it is genuinely different and technically justified, explained to the owner first.

## Update 14 Dec 2026, 17:15
- /scalping cleaned (35de99d): only proven or factual parts stay on the page. Support tool and practice signals removed. Backend unchanged.

## Update 14 Dec 2026, 16:05
- Post-close deploy: 302 tests OK, tsc OK, ML server restarted 15:52 (watchdog restart #7), health 200, STT 0.15 % fix and holiday-latch fix live.
- Data backup 15:40: files copied (3 new), git push FAILED (connection reset) — needs a check.
- Selling research: Part BF NO_GO, Part BG NO_GO (see SCALP_RESEARCH). Forward tests AE / AH / BE continue (daily scoring task).

## Update 14 Dec 2026, 11:50

- **Recording lost:** 11 Dec (whole session) and 14 Dec 09:15–11:04 from a false "holiday" latch in `tick_stream` (stale cached index tick after a laptop resume / DNS failure). 14 Dec recovered by an owner-approved restart at 11:03; root-cause fix committed (cd887be), live after the next post-close restart.
- **Part BE (AE-money) registered** (a93bba7) and coded (cd887be): same frozen AE model, money-first, sessions from 15 Dec, looks 10/20/30. Dry run on 9–10 Dec reproduces Part AE's pipeline (−₹6.49 legacy, −₹6.57 at 0.15 % STT, 8 trades).
- **Amendment C (STT 0.15 %)** registered and coded: `ml_pipeline/costs.py`; paper engine/page switch at the next restart. Tests: 17 new synthetic tests pass; full suite to run after the close.

## Update 10 Dec 2026, evening — production audit (`FINAL_PLAN_2026-12-10.md`)

- Good: 271 unit tests pass, `tsc` clean, database `quick_check` ok, 0 server crashes in market hours since 1 Dec,
  backup pushed after every close.
- **Cost bug:** every scalping cost formula (engine, research ledger, page) uses STT 0.10 %; NSE circular FATAX/73524
  set 0.15 % from 1 Apr 2026. Practice net at the correct rate: about −₹82, not +₹326 (64 trades). Research verdicts
  unchanged (all failures only get worse). ATC's tracker uses 0.0625 %: reported, not touched.
- Other gaps: `flow_raw` not backed up; GitHub backup at 955 MB of a 5 GB recommended size (~70–75 trading days
  left); restarts not labelled planned/unplanned; no alert in market hours; dashboard on the dev server with no
  restart guard; antivirus scans ran at 11:37 today; repo visibility to be confirmed by the owner.

## 1. Overall health

| Area | State | Evidence |
|---|---|---|
| Direction (the central problem) | **Unsolved.** No validated edge after costs | 25+ pre-registered tests (`FAILED_EXPERIMENTS.md`) |
| Movement / size | **Validated** (size only) | Part AS PASS; P1 detector finds moves that have happened |
| Live data | Working, with three defects found on 10 Dec (below) | `ml_pipeline/research/data_audit/recorder_audit.json` |
| Paper trading engine | Working: ask entry, bid exit, charges | `scalp_paper_trades` |
| Forward tests | 5 running, none judged yet | `MODEL_PERFORMANCE.md` §3 |
| Engineering | 226 unit tests pass; tsc clean; two git copies committed | 10 Dec 03:20 |

## 2. What is live on `/scalping` (10 Dec)

1. Market panel with the live index (now marked NOT LIVE if the index price freezes ≥ 60 s).
2. P1 movement alerts (09:30–15:00), direction UNCERTAIN.
3. P2 Day-memory practice signals (BUY CE/PE paper, +₹20 / −₹7.5 / 5 min, max 10 a day), **NOT VALIDATED** (owner's
   paper-practice decision, 10 Dec).
4. NEXT CANDLE SIZE panel (Part AS): size band for the 3-min / 5-min candle in progress; direction not forecast.
5. Paper positions with the live bid.

## 3. Data quality — audit of 10 Dec (11 recorder days, 25 Nov – 9 Dec)

| Check | Result | Severity | Action |
|---|---|---|---|
| Duplicate (ts, token) rows | 0 every day | OK | — |
| Crossed quotes | 0 % | OK | — |
| ATM CE/PE two-sided quote within 10 s | 99.5–100 % of seconds | OK | — |
| Index coverage | 0.85–0.997 of the session; one gap of 24–31 min on most days (commute) | Known | Keep the laptop recording, or accept and keep sessions' labelled-share rules |
| Late starts | 25 Nov 11:30, 30 Nov 10:09, 3 Dec 10:01 | Medium | The opening is missing on those days |
| **Index LTP frozen** | 26 Nov, 30 Nov, 1 Dec, 3 Dec, 4 Dec: identical index LTP for 795–897 s from about 15:15 while exchange timestamps advanced and ATM options traded thousands of times. 7–9 Dec: longest 2–3 s | **High** (stale data shown as live) | Fixed for display on 10 Dec: index-freeze guard (≥ 60 s → NOT LIVE; logged). First look at the cause: on 3 Dec the server log shows ticks and 1-min candles continuing, but the option re-centring stops after 15:12, so the frozen value came from the feed itself, not from the recorder. The tick stream was not changed (running tests) |
| **PC clock offset** | recv − exchange time: −3.9 s to +1.1 s by day; 1.6 s behind NTP now; Windows Time service stopped | Medium | Needs the owner's OK to start the Windows Time service and resync (a system setting) |
| Part X daily scoring | Had not run since 7 Dec (it is a manual command) | Medium | Caught up 10 Dec 02:40; added to the daily scoring task |

Effect on past research: the 15:15–15:30 freeze makes those 15 minutes look flat on 5 days. Conclusions of Parts
AN–AS do not depend on that window (most windows end at 15:00), but any new study should mask frozen stretches.

## 4. Open problems, in priority order

See `NEXT_ACTIONS.md` for the plan. In short:
1. Direction: nothing validated; the forward tests (AE, AH) are the only live candidates, first looks about 22 Dec.
2. The feed cannot see trade-by-trade aggression (R6), which blocks microstructure direction ideas. Route 3 Phase 0
   (10 Dec): NSE's historical order & trade data has all of it (sample validated), but costs ₹12.5 lakh a year
   (₹6.25 lakh for researchers). Owner decided ZERO additional cost: Route 3 closed, nothing bought or sent. Own raw
   message recorder (every Angel message) goes live from 11 Dec.
3. Clock sync and the index freeze (infrastructure).
4. The commute gap and late starts reduce usable sessions.
5. Part AT (10 Dec): the order-flow model's 10-minute PE/CE lean came before same-direction big moves about twice as
   often as the base rate on 7 days, but mostly as a day-long tilt on about 5 days. Watched daily; not a signal.
6. Parts AW–AY (10 Dec): before costs the ATM premium is a fair bet at 2–20 minutes in every slice checked (R9);
   losses equal the round-trip cost. Model v2 and the volatility-burst rule failed on unseen months.

## 5. Records

`RESEARCH_LOG.md` (narrative), `SCALP_RESEARCH.md` (pre-registrations and results), `FAILED_EXPERIMENTS.md`,
`MODEL_PERFORMANCE.md`, `NEXT_ACTIONS.md`, `ARCHITECTURE.md`, `HEALTH_LOG.md` (daily health task).
