# A5 cycle 3: live check of fixes B1–B3 (16 Dec 2026)

Agent 5, Execution Engineer & Production QA. Read-only: GET `http://localhost:3001/scalp/signal` (every ~22 s, 11:19:17–15:05:49,
615 polls, 0 errors), log reading, `db/custom.db` opened `mode=ro`, file `stat` of the recorder files (not opened). No POST, no
restart, no code edits. Shell `date` at start 11:18:20, report written after 17:27 (the session stopped on a usage limit at
~13:05 and was resumed after the close; the background poller kept running to 15:05:49, so the live record is complete).

## 1. Summary
- **B2: PASS live.** The PC clock was ~3 s behind exchange time all day (index `age_sec` −2.4 to −3.2 s; bars flushed at PC
  hh:mm:56.8–57.2). Before the fix every bar would have been skipped; today every bar was evaluated: 204 consecutive bars
  11:18 → 15:00 seen on the page with no skipped minute except the network outage, evaluation lag −4.4 s (pending re-check)
  to +1.1 s, never > 5 s.
- **P1 alerts: 21 today = 21 bars that meet the trigger** in a read-only replay of `r2_trigger` on today's stored bars (same
  bars, same sides, same points). Last P1 alert before today: 10 Dec 13:54; 0 alerts on 14 and 15 Dec (B2 blindness).
- **B3: PASS.** Page practice total ₹251.02 (dated charges) vs ₹611.39 stored; `late_exits` 0. Matches cycle-1 figure.
- **B1: code correct, unit tests 5/5 OK, NOT exercised live** (no paper trade opened today: P1 is alert-only, P2 off) → live
  behaviour UNVERIFIED.
- **Gap after the power change: yes, but network, not sleep.** Internet/DNS lost 14:24:39 → 14:43:57 (19.3 min): tick stream
  down, no bars 14:25–14:43, recorder files frozen 14:24:39 → 14:44:04. Only a 5-second Modern Standby at 14:21:27–14:21:32
  (feed continued through it). No ML-server restart after 10:49.
- Two new minor defects (N1, N2) and one cosmetic (N3); none affected today's results.

## 2. Findings

### 2.1 Fix review (commit fc9f804, `ml_pipeline/scalp_engine.py`)
**B1 (late time exit), scalp_engine.py:579–584.** Correct. `exit_by` and `now` are both naive local datetimes (`_now()` =
`datetime.now()`, :129–130; `exit_by` = `now.isoformat(timespec="seconds")`, :510), so `datetime.fromisoformat` and the
subtraction cannot raise a tz error; `exit_by[11:16]` gives HH:MM. The LATE branch only fires inside the fresh-quote block and
only when > 30 s overdue, so an on-time exit (monitor runs every 1 s, api_server.py:244–262) still closes as `TIME (hh:mm)`
(:589–590). Interaction with the 15:20 force exit (:591–595): whichever comes first wins — if the quote is stale at 15:20 the
force exit books the last live bid (cycle-1 B4, unchanged); if the quote returns first, it is labelled TIME LATE. Side effect:
a trade left open overnight with the same contract still trading is now closed at the next morning's first bid as
`TIME LATE`, before the date-rollover branch (:591) — more honest label than before, but B4 (next-morning price) remains.
Tests: `PYTHONPATH="ml_env/Lib/site-packages;." python -m unittest tests.test_engine_audit_fixes` → `Ran 5 tests … OK`.

**B2 (negative-lag re-check), scalp_engine.py:742–755.** Correct. A bar is marked evaluated only once `lag >= 0`; after marking,
the guard `_last_eval_minute["ts"] == last` (:743) stops a second evaluation, so **no double evaluation** within one server run
(a server restart clears the in-memory state and could re-evaluate the newest bar once; P1 is alert-only, and trade rules are
protected by the `max_day`/OPEN checks at :782–787). **Never-evaluated case:** if the PC clock were > 60 s behind, `lag`
would stay negative for every bar and nothing would ever be evaluated — but then `tick_stream._on_tick` drops all ticks
(`abs(now − exch) > 60`, tick_stream.py:130) and no bars exist anyway; for offsets 0–60 s the bar is evaluated d seconds late.
No alarm exists for a persistently negative lag (N3 makes it visible only indirectly).

**B3 (dated practice totals), scalp_engine.py:623–633, 1179–1187.** Correct; `charges(..., day)` delegates to `costs.charges`
with the close date. Rows lacking `exit_price` are silently left out of `net_rs` but counted in `n` (none exist today).

### 2.2 New defects (not caused by the fix)
| Id | Defect | Where | Severity |
|---|---|---|---|
| N1 | P1/r2 after a mid-session gap: `strategy_step` computes `c[-1] − c[-4]`, ATR and EMAs over today's bars **with the gap inside**, so the first post-gap bar compares prices across the outage (today: 14:44 vs 14:22–14:24). Today no false alert fired (replay: no trigger 14:44–14:53), but a gap ≥ 3 min can create a spurious "movement" or hide one. Same for `len(b) < 15` after a late start (first eligible bar 11:04 today). | scalp_engine.py:739–763 | Low (alert-only today; Medium for any future trading rule) |
| N2 | `_live_quote` freshness uses `(q.get("age_sec") or 99)`: `age_sec` is rounded to 0.1 s (tick_stream.py:411), so a quote whose age rounds to exactly 0.0 is treated as **not fresh** for that pass (refused open / skipped monitor second). With the PC clock 3 s behind, ages pass through 0.0 when a tick is ~3 s old. | scalp_engine.py:470 | Low |
| N3 | Status shows `last_bar_evaluated` of the previous bar next to `bar_close_to_eval_sec` of the pending bar (lag is stored before the `lag < 0` return). 40 of 615 polls showed a negative lag; after the close the page shows bar 15:00 with lag −0.3 (the 15:01 bar, never evaluated because the window ends 15:01). | scalp_engine.py:745–746, 1206–1208 | Cosmetic |

### 2.3 Live evaluation coverage (poll file `scratchpad/agents/A5c3/poll.jsonl`)
- 615 polls 11:19:17–15:05:49, no poll gap > 60 s, 0 HTTP errors; each GET takes ~2 s.
- Distinct `last_bar_evaluated` values: 204, from 11:18 to 15:00; only jump 14:24 → 14:44 (no bars stored for 14:25–14:43).
- Lag: min −4.4 s (pending re-check), max +1.1 s; no value > 5 s; the 50-s skip rule never triggered.
- DB `candles` NIFTY ONE_MINUTE_TICK today: 261 bars 10:50–15:29, one gap 14:24 → 14:44; 218 bars eligible for P1 (i ≥ 14,
  09:30–15:00). 204 confirmed evaluated by poll; the 14 bars 11:04–11:17 predate my polling (UNVERIFIED, but the replay has no
  trigger there).
- `index.live` false on polls 14:24:31 → 14:43:41 only (network outage); index age up to 1155.3 s then.

### 2.4 P1 movement alerts vs trigger
Page `alerts_today` = 21; `ml_server.log` 21 lines `PRACTICE P1 movement` (11:29 UP … 14:54 UP); replay of
`scalp_research.r2_trigger` on today's stored bars (read-only) → 21 hits, identical bars, sides and 3-min points
(e.g. 11:29 CE +15.6; 11:50 PE −34.55; 14:54 CE +12.45). Every alert time = bar close + 0–1 s. Note: alerts have no cooldown,
so consecutive bars each count (11:36/37/38, 11:49/50/51, 13:31/32/33, 14:00/01/02, 14:10/11).
Before the fix: `grep "P1 movement"` in ml_server.log → last line 10 Dec 13:54; 14 Dec and 15 Dec had 236 / 343 tick-bar
saves and 0 alerts.

### 2.5 Practice totals and exits
`/scalp/signal` at 17:27:11: `today` n 0; `all` n 54, wins 27, net ₹251.02, stored ₹611.39, late_exits 0; positions 0.
DB: 0 rows opened/closed on 16 Dec, 0 rows with `TIME LATE`, 0 OPEN rows.

### 2.6 Logs, restarts, standby, recorder
- watchdog.log: last lines are the 10:49:24 start (restart #0) and 10:50:30 health recovered; nothing after → **no restart**.
- ml_server.log since 10:49: warnings only Angel historical "rate limited / Too many requests" (polling fallback), validate_candles
  drops, 14:24:39–14:43:49 `NameResolutionError` / `getaddrinfo failed` (137 lines), tick stream reconnected 14:43:57; 15:40
  `BACKUP_FAILED` (git push HTTP 408, after hours). No tracebacks from the scalp loop.
- Kernel-Power since 11:00: 506 at 14:21:27, 507 at 14:21:32 (5 s Modern Standby); 105 power source change 11:50:41. No other
  standby. Earlier today: standby 05:37 → 10:47:01 (before the power change, already known).
- Recorder (`stat` every ~5.5 min): flow_raw 5,706,881 B (11:19) → 47,042,153 B (15:00), ~1.1 MB per 5.5 min; flow_1s
  4,565,476 → 37,099,212 B. Both frozen at 43,654,475 / 34,464,879 B with mtime 14:24:39 / 14:24:43 until 14:44:04 / 14:43:58.
  Recorder data missing 14:24:39–14:44 (network) and 09:15–10:50 (morning standby).
- Cause of the network loss: UNVERIFIED (no WLAN log read). The 5-s standby at 14:21 preceded it by 3 min; relation unknown.

## 3. Verdict table
| Check | Verdict |
|---|---|
| B1 code correct (tz, format, 15:20 interaction) | CONFIRMED (code + 5/5 tests); live UNVERIFIED (no trades) |
| B2 every closed bar evaluated with lagging PC clock | CONFIRMED (204/204 polled, 21/21 alerts) |
| B2 no double / permanent-skip evaluation | CONFIRMED in normal run; restart re-evaluation possible (harmless today) |
| B3 dated practice totals on page | CONFIRMED (₹251.02 vs ₹611.39 stored) |
| No standby after the 11:15 power change | REFUTED narrowly: 5-s standby 14:21:27; feed gap was a 19.3-min network outage |
| Recorder complete since 10:50 | REFUTED: hole 14:24:39–14:44 |

## 4. Recommendations (ranked)
1. Find why the network dropped at 14:24 (Wi-Fi power saving / adapter "allow the computer to turn off this device", DNS) —
   value: avoids 20-min holes in the forward-test recording; cost: owner 10 min in Device Manager; risk: none. Read
   `Microsoft-Windows-WLAN-AutoConfig/Operational` for 14:20–14:45 first.
2. N1: in `strategy_step`, skip evaluation when any of the last 4 bars is not exactly 1 minute apart (or restart the series
   after a gap) — value: prevents false alerts/trades after outages; cost: ~5 lines + test; risk: low.
3. N2: replace `(age_sec or 99)` with an explicit `is None` check — cost: 1 line; risk: none.
4. N3: store the pending lag separately from the evaluated bar's lag — cosmetic.
5. Record today's 21-alert sample as the first full-coverage P1 day (still direction UNCERTAIN; no BUY).

## 5. Data read
- `ml_server.log` (lines from 2026-12-16 10:49 on; `grep` counts for 10–15 Dec), `watchdog.log` (tail).
- `db/custom.db` read-only: `candles` NIFTY ONE_MINUTE_TICK / ONE_MINUTE / FIVE_MINUTE for 2026-12-16 (bars used only to replay
  the P1 trigger, as the brief asked); `scalp_paper_trades` (counts, sums).
- `data/flow_raw/2026-12-16.csv.gz`, `data/flow_1s/2026-12-16.csv.gz`: size and mtime only, never opened.
- Windows System log, Kernel-Power events 16 Dec 00:00 onward.
- Code: `ml_pipeline/scalp_engine.py`, `ml_pipeline/tick_stream.py`, `ml_pipeline/api_server.py`, `ml_pipeline/scalp_research.py`,
  `tests/test_engine_audit_fixes.py`, `git show fc9f804`.

## 6. Limitations
- B1 could not be observed live (no trade opened). Bars 11:04–11:17 were evaluated before polling began (not observed).
- Polling every ~22 s shows only the latest evaluated bar; coverage is inferred from consecutive values, and confirmed by the
  21/21 alert match.
- Today's bars belong to the protected forward-test period; they were used only for this QA count, not for any research.
