# Daily health log

Written every weekday at about 16:10 by the scheduled read-only checkup (`nifty-daily-health-check`).
It reports only: fixes are made later, with the owner's approval.

## 2026-11-27

**Verdict: OK** (two minor log-noise items below; nothing broken)

- **Server and dashboard:** all HTTP 200 (checked 16:12).
  - flow-status: rows_today 1,086,114; errors 0; gaps_10s_plus 0.
  - stream/status: connected false (market closed, market_window false); reconnects 1; last_error null.
  - scalp/signal: NO_DATA (market closed, correctly labelled not real-time).
  - scalp/ml-status: COLLECTING_DATA; 3 trainable sessions (2 full), needs 5.
  - :3000/scalping: HTTP 200.
- **Recording** (`data/flow_1s/2026-11-27.csv.gz`, 34.4 MB, 1,086,114 rows):
  - rows (tokens): CE 419,673 (36), PE 422,847 (36), EQ 181,029 (10), IDX 22,495 (1), VIX 22,498 (1), FUT 17,572 (1).
  - first 09:15:05, last 15:30:59.
  - IDX gaps of 10 s or more inside 09:15–15:30: **none** (22,436 distinct IDX seconds). No commute-sleep gap today.
- **Evening build:**
  - ml_server.log 15:35:06 "order-flow EOD: built ['2026-11-27'], model status COLLECTING_DATA".
  - `data/flow_features/2026-11-27.pkl`: 40,810 rows; fv = 5 = FEATURE_VERSION.
  - NaN share: s_hr15 0.0%, v_d60 0.0%.
  - Model report: status COLLECTING_DATA; "2 full / 3 trainable sessions; testing starts after 5 trainable sessions; verdict looks after 10, 20, 30 test sessions." test_sessions null, latest_look null.
- **Errors** (ml_server.log, 3,402 lines today):
  - 1,045 × "validate_candles: dropped N invalid bar(s)"; 16 × "Futures NIFTY…FUT returned no volume"; 9 × "No index candles returned"; 1 × "Instrument list refresh failed (margincalculator.angelbroking.com … Max retries exceeded)".
  - 0 ERROR lines, 0 Tracebacks today.
  - "Attempting Angel One login": 40 (about every 10 min, 09:00 to 15:3x), all 40 "Login Successful".
  - watchdog.log: no server restart today; one failed health check at 10:02:18, recovered 10:02:28. (Last restart was #21 at 2026-11-26 20:36.)
- **Scalping practice** (P1, PRACTICE, NOT PROVEN): 6 closed: 2 targets, 2 stops, 2 time exits; net **−₹138.92**. Practice only, not a strategy result.
- **Breeze history:** days_complete 25 (2026-10-22 → last 2026-11-26), calls_today 4,800 / 4,800 cap. Lead-lag: 22 usable days of the 60 needed for stage 1 (2026-11-08 excluded).
- **Disk:** C: 332 GB free (31% used); ml_server.log 31.5 MB; data/ 201 MB.

**Needs attention**
1. Angel re-login every ~10 minutes. Evidence: 40 "Attempting Angel One login" lines today, each followed by success. Suggested fix: find which periodic job creates a new session instead of reusing the cached one, and reuse the session/token until it expires (fewer logins = less risk of Angel rate limits or account lock).
2. Log noise: 1,045 "validate_candles: dropped invalid bar(s)" warnings and ml_server.log already 31.5 MB. Suggested fix: check why bars are invalid (probably the in-progress current minute), log at DEBUG or once per minute, and add log rotation.

## 2026-11-30

**Verdict: WARNING.** Recording started late, at 10:09:31, so the first ~54 min of the session (09:15–10:09) are missing. The rest of the day recorded cleanly. The evening build ran. The server died once at 15:39:53, after the build, and the watchdog restarted it.

- **Server and dashboard** (checked 16:13, after market):
  - flow-status: HTTP 200. per_second rows_today 0, errors 0, gaps_10s_plus n 0. These counters were reset by the 15:40 restart, so they don't describe today's session. table_rows 63,895 over 4 days, last 2026-11-30T15:30.
  - stream/status: HTTP 200. connected false (market_window false), reconnects 1, last_error null.
  - scalp/signal: HTTP 200. Decision NO_DATA (market closed; the page correctly says values are not real-time).
  - scalp/ml-status: HTTP 200. COLLECTING_DATA. Trainable sessions: 4 (11-25, 11-26, 11-27, 11-30). Full sessions: only 2 (11-26, 11-27), so today does not count as full. Needs 5.
  - :3000/scalping: HTTP 200 (0.54 s).
- **Recording** (`data/flow_1s/2026-11-30.csv.gz`, 49.2 MB, 873,729 rows):
  - Rows (tokens) per kind:
    - CE 345,689 (36)
    - PE 338,880 (36)
    - EQ 139,677 (10)
    - IDX 17,806 (1)
    - VIX 17,707 (1)
    - FUT 13,970 (1)
  - First row 10:09:31, **not ≈09:15**. Last row 15:30:59.
  - IDX gaps of 10 s or more inside 09:15–15:30:
    - 09:15 → 10:09:31: no data, because the stack only started at 10:08 (watchdog "started at 10:08:12").
    - 14:14:58 → 14:38:52: 1,434 s. This is the **expected** commute sleep. On wake at 14:38:47 there was a "Tick stream error: Connection to remote host was lost" and DNS failures on the news feeds, and it recovered by itself.
    - There were 17,750 distinct IDX seconds inside the window.
- **Evening build:**
  - ml_server.log, 15:35:20: "order-flow EOD: built ['2026-11-30'], model status COLLECTING_DATA". It reran after the restart at 15:40:17 with built [], which is harmless.
  - `data/flow_features/2026-11-30.pkl`: 31,990 rows. fv = 5, which equals FEATURE_VERSION 5.
  - NaN share: s_hr15 0.13%, v_d60 0.69%.
  - Model report: status COLLECTING_DATA. Message: "2 full / 4 trainable sessions; testing starts after 5 trainable sessions; verdict looks after 10, 20, 30 test sessions." test_sessions null, latest_look null.
- **Errors** (ml_server.log, today):
  - WARNING lines by message:
    - 20 × "No index candles returned"
    - 15 × "Futures NIFTY29DEC26FUT returned no volume"
    - 6 × news-feed NameResolutionError (RBI, Moneycontrol, Livemint, Google News, ET, Business Standard; all at the 14:38 wake)
    - 1 × "Tick stream error: Connection to remote host was lost" (14:38:47)
    - 1 × "validate_candles: dropped 1 new invalid bar(s)"
  - 0 ERROR lines and 0 Tracebacks.
  - "Attempting Angel One login": 2 (10:09:24 and 15:40:13), both successful. The every-10-minute re-login seen on 27 Nov did not happen today.
  - watchdog.log:
    - The watchdog started at 10:08:12.
    - Health checks failed 4 times while the server was booting, and it recovered at 10:09:30.
    - **ML server DIED at 15:39:53** (exit_code 4294967295, i.e. -1), and restart #1 came at 15:40:08. ml_server.log has no error or traceback before the death; the last line is the 15:36:35 backup.
- **Scalping practice** (P1, PRACTICE, NOT PROVEN): **0 trades** today (no rows in scalp_paper_trades). The all-time practice total is 24 trades, 10 wins, net −₹1,802.50. These are practice trades only, not a strategy result.
- **Breeze history:**
  - days_complete 49 (2026-09-17 → last 2026-11-27); calls_today 2,466 of the 4,800 cap.
  - Lead-lag: 45 usable days of the 60 needed for stage 1 (newest 2026-11-23; 2026-11-08 excluded).
- **Disk:** C: 328 GB free (32% used). ml_server.log 0.74 MB (it looks rotated or trimmed since 27 Nov, when it was 31.5 MB). data/ 321 MB.

**Needs attention**
1. Late start: recording and the stack began at 10:08 instead of before 09:15, so 54 min of order-flow data were lost and 30 Nov is not a "full session" for the model.
   - Evidence: the watchdog "started at 10:08:12" and the first flow_1s row is 10:09:31.
   - Suggested fix: the owner should check whether the laptop was on and logged in before 09:00. Autostart only runs at logon (Startup `NIFTY-Trading-Stack.cmd`). Consider a Task Scheduler trigger at 08:55 on wake/logon, or keep the laptop logged in overnight.
2. Silent server death at 15:39:53, after the EOD build and backup finished.
   - Evidence: watchdog exit_code 4294967295, and nothing in ml_server.log.
   - Suggested fix: the main session should check whether something external killed it (a sleep or hibernate transition, or the Windows Event Log), and add a faulthandler or exit log to api_server.py so the next death leaves a trace. The watchdog recovered it, so nothing was lost today.
3. (Low) Some warnings recur ("No index candles returned" ×20, "Futures … returned no volume" ×15). The day was otherwise clean, so no action is needed unless the counts grow.

**Correction (main session, 2026-11-30 20:10):**
- Item 2 was not a crash. At 15:39:53 the main session deliberately stopped the ML server (`Stop-Process`) so that commit
  ec38181 (log why a candle fetch is empty) would load. That was after the close and after the EOD job, and the
  watchdog restarted the server as intended. No fix is needed.
- Item 1 is already addressed. Earlier on 30 Nov the scheduled task `NIFTY-Trading-Stack-AutoStart` was installed
  (commit 2ebd3eb). It runs at logon, on wake from sleep or hibernate, and daily at 09:00, also on battery. The late start
  happened before it existed.
- The 14:15–14:39 gap: Windows event log shows the laptop lid was closed (Modern Standby, reason "Lid") and the
  charger was unplugged. The owner will set the lid-close action to "Do nothing".
- The PC clock was 2.27 s behind time.google.com and Windows time sync had never succeeded. The owner synced it at
  16:54; the offset is now about 0.002 s.

## 2026-12-01

**Verdict: WARNING.** Recording was full (09:15:25–15:30:59, 1,032,523 rows) and the evening build ran. Three things need attention: the order-flow live EOD step failed at 15:35 (sklearn import) and needed a restart; the live-vs-EOD feature parity check came back MISMATCH; and the 14:15–14:43 sleep gap returned, with a practice trade held open through it.

- **Server and dashboard** (checked at 16:12, after close):
  - `/data/flow-status`: HTTP 200. per_second rows_today 0, errors 0, gaps_10s_plus n 0. The counters reset when the server restarted at 15:42, so these are not the day's figures. table_rows 83,676 over 5 days, last 2026-12-01T15:30.
  - `/stream/status`: HTTP 200. connected false (after hours, market_window false), reconnects 0, last_error null.
  - `/scalp/signal`: HTTP 200, decision NO_DATA (after hours).
  - `/scalp/ml-status`: HTTP 200, model COLLECTING_DATA. 5 sessions recorded, 3 full (26 Nov, 27 Nov, 1 Dec), 5 trainable.
  - `http://127.0.0.1:3000/scalping`: HTTP 200.
- **Recording** (data/flow_1s/2026-12-01.csv.gz, 59.3 MB, 1,032,523 rows):
  - Rows (tokens) per kind: CE 408,028 (32), PE 408,412 (32), EQ 159,207 (10), IDX 20,543 (1), VIX 19,908 (1), FUT 16,425 (1). EQ and VIX token counts are as expected.
  - First row 09:15:25, last 15:30:59. 20,484 distinct IDX seconds inside 09:15–15:30.
  - IDX gaps of 10 s or more:
    - 11:01:38→11:01:52 (14 s)
    - 11:11:01→11:11:15 (14 s)
    - 11:13:05→11:13:39 (34 s)
    - 11:22:15→11:22:30 (15 s)
    - 14:15:51→14:43:05 (1,634 s ≈ 27 min). This is the expected commute sleep; DNS failed from 14:19:48 and the feed resumed at about 14:42.
  - The 11:01–11:22 gaps line up with watchdog health-check failures (11:10, 11:11, 11:20, 11:22) and Angel "Live feed error … ConnectionResetError 10054" lines (11:15, 11:20). They stopped after commit d4feb2e at 11:26 (start_stack set to Normal priority).
- **Evening build:**
  - ml_server.log: `15:35:30 order-flow EOD: built ['2026-12-01'], model status COLLECTING_DATA`. Again at 15:42:21 after the restart (built []).
  - data/flow_features/2026-12-01.pkl exists (27.6 MB): 37,464 rows, fv = 5, which equals FEATURE_VERSION = 5.
  - NaN share: s_hr15 0.16%, v_d60 0.50%.
  - Model report status line: status "COLLECTING_DATA", message "3 full / 5 trainable sessions; testing starts after 5 trainable sessions; verdict looks after 10, 20, 30 test sessions." test_sessions null, latest_look null.
  - **15:35:31 WARNING "order-flow live EOD failed: scikit-learn is required for lightgbm.sklearn…"**
  - After the restart: 15:42:56 "trained next-session models on 5 sessions (['y10', 'y15', 'y20'])", and **"order-flow live EOD 2026-12-01: parity MISMATCH, train True"**. On 30 Nov it was "parity OK".
- **Errors** (ml_server.log, 2026-12-01 lines; the file is 1.49 MB and still holds the morning):
  - Top messages:
    - 20 × WARNING "No index candles returned: rate limited … 'Access denied because of exceeding access rate'"
    - 14 × WARNING "Futures NIFTY…DEC…FUT returned no volume: rate limited"
    - 2 × WARNING "Futures … returned no volume: … errorcode='ABN', message='Too many requests'"
    - 4 × ERROR "Live feed error" with a connection reset or abort (09:40, 11:15, 11:15, 11:20)
    - 2 × ERROR "Live feed error: … apiconnect.angelone.in Max retries" (14:42)
    - 3 × WARNING "Tick stream error: getaddrinfo failed" and 3 × ERROR "getaddrinfo failed - goodbye" (14:19, 14:42)
    - 1 × "Tick stream error: Connection to remote host was lost" (14:19:48)
    - 6 × news-feed failures and 1 × NSE announcements failure (all at 14:19:48, network down)
    - 1 × "validate_candles: dropped N new invalid bar(s)"
    - 1 × "order-flow live EOD failed: scikit-learn is required…" (15:35:31)
  - 0 Tracebacks.
  - "Attempting Angel One login": 2 today (09:10:22 and 15:45:03).
  - watchdog.log:
    - Started 09:09:16. 3 boot-time health failures, recovered at 09:10:23.
    - Single health failures at 11:10, 11:11, 11:20 and 11:22, each recovered within 10 s.
    - **"ML server DIED (exit_code=4294967295)" at 15:42:02**, restart #1 at 15:42:17. The commit 6e96e9e "preload sklearn+lightgbm" at 15:44 suggests this was the main session's planned restart to load that fix; this is not confirmed from the logs.
- **Scalping practice** (P1, PRACTICE, NOT PROVEN; these are practice trades, not a strategy result):
  - 10 closed today: 4 targets, 2 stops, 4 time exits. Net +₹2,219.03.
  - All-time practice: 34 trades, 17 winners, net +₹416.53.
  - Trade #38 (CE 25900) opened at 14:13 and closed "TARGET" at 14:43:05 at 271.95. That was the first price after the sleep, so the target and stop were not watched for about 27 min, and the exit price was not a live fill at the target. It added +₹1,148.98 of today's total.
- **Breeze history:** days_complete 59 (2026-09-02 → last 2026-11-27), 61 days started, 127.5 MB, calls_today 611 of 4,800. The harvest was still running at 16:12.
  - Lead-lag: 55 usable days of the 60 needed for stage 1 (newest 2026-11-23; 2026-11-08 excluded).
- **Disk:** C: 327 GB free (32% used). ml_server.log 1.49 MB. data/ 426 MB.

**Needs attention**
1. The order-flow live EOD failed on the first run.
   - Evidence: 15:35:31 "scikit-learn is required for lightgbm.sklearn". It only trained after the 15:42 restart.
   - Suggested fix: the main session should confirm that commit 6e96e9e (preload sklearn+lightgbm) makes the 15:35 run succeed without a restart. Check tomorrow's log for "trained next-session models" right after 15:35.
2. Parity MISMATCH on 2026-12-01.
   - Evidence: "order-flow live EOD 2026-12-01: parity MISMATCH, train True". On 30 Nov it was "parity OK".
   - Suggested fix: the main session should diff the live SHADOW features against the EOD pkl for today before trusting any live order-flow scores. Possible causes include the 27-min gap, the morning priority starvation, or the restart.
3. The commute sleep gap is back (14:15:51–14:43:05), and a practice trade was held through it.
   - Evidence: IDX gap of 1,634 s, getaddrinfo failures at 14:19, and trade #38 recorded as TARGET at 14:43:05.
   - Suggested fix:
     - The owner should check that the lid-close action really is "Do nothing" (on battery too).
     - The main session could make the practice engine mark an exit that happens after a data gap as "GAP" and not TARGET/STOP, or block new entries close to the usual 14:15 sleep window.
4. (Low) Angel rate limits: 20 "No index candles" and 16 futures "rate limited / Too many requests" warnings, plus connection resets around 11:15–11:22.
   - Suggested fix: the main session could review how often candle and futures calls poll. The resets stopped after the 11:26 priority fix.
5. (Info) The 15:42 server "DIED" is most likely the planned restart for commit 6e96e9e. The main session should confirm this.

## 2026-12-02
**Verdict: OK.** Recording, evening build and training all ran normally. The only gap is the usual commute sleep. Minor notes are listed below.

- **Server and dashboard** (checked at 16:12; all HTTP 200):
  - flow-status: rows_today 959,911, errors 0, gaps_10s_plus 1 (14:14:33–14:40:39, 1,566 s).
  - stream/status: connected false (after market; last tick 1,883 s old), reconnects 4, last_error null.
  - scalp/signal: decision NO_DATA (market closed; it is correctly labelled "NOT real-time"). The engine last evaluated the 15:01 bar.
  - scalp/ml-status: model status NOT_ENOUGH_TEST_SESSIONS; 6 sessions recorded (25 Nov → 2 Dec), 4 of them full.
  - Dashboard /scalping: HTTP 200, 21 KB, 1.2 s.
- **Recording** (data/flow_1s/2026-12-02.csv.gz, 53.6 MB, 959,911 rows):
  - Rows (tokens): CE 370,300 (30), PE 380,001 (30), EQ 151,487 (10 ✓), IDX 20,863 (1), VIX 20,854 (1 ✓), FUT 16,406 (1).
  - First 09:15:25, last 15:30:59.
  - IDX gaps ≥10 s inside 09:15–15:30: one, 14:14:33 → 14:40:39 (1,566 s). This is the **expected commute sleep**. Network errors at 14:31–14:32 and 14:40 (getaddrinfo, news feeds) match it.
- **Evening build:**
  - "order-flow EOD: built ['2026-12-02'], model status NOT_ENOUGH_TEST_SESSIONS" at 15:35:56.
  - "trained next-session models on 6 sessions (['y10', 'y15', 'y20'])" at 15:36:30, then "order-flow live EOD 2026-12-02: **parity OK**, train True".
  - Yesterday's sklearn failure did **not** recur; the training ran first time, with no restart needed.
  - data/flow_features/2026-12-02.pkl exists: 37,700 rows, fv = 5, which equals FEATURE_VERSION 5 ✓. NaN share: s_hr15 0.08 %, v_d60 0.32 %.
  - orderflow_model_report.json (generated 2026-12-02T15:35:27): status "NOT_ENOUGH_TEST_SESSIONS", message "1 test sessions; first look after 10 test sessions.", test_sessions 1, pass False. Looks at [10, 20, 30]. No look yet.
- **Errors in ml_server.log today:**
  - Top messages:
    - 19 × WARNING "No index candles returned: rate limited … 'Access denied because of exceeding access rate'"
    - 18 × WARNING "Futures NIFTY…DEC…FUT returned no volume: rate limited"
    - 2 × WARNING "Futures … returned no volume: … errorcode='ABN', message='Too many requests'"
    - 2 × WARNING "Tick stream error: getaddrinfo failed" and 2 × ERROR "getaddrinfo failed - goodbye" (sleep window)
    - 2 × ERROR "Live feed error: … apiconnect.angelone.in Max retries exceeded" (sleep window)
    - 5 × news-feed failures (RBI, Moneycontrol, Livemint, Google News, ET), all in the sleep window
    - 1 × "validate_candles: dropped N new invalid bar(s)"
  - The rate-limit warnings come about every 5–15 min throughout the day (09:20 → 15:25), not in a burst.
  - 0 Tracebacks.
  - "Attempting Angel One login": 1 (09:13:24).
  - watchdog.log: started 09:12:35 (restart #0). 2 boot-time health failures, recovered at 09:13:29. **No server restarts during the day.**
- **Scalping practice** (P1, PRACTICE, NOT PROVEN; these are practice trades, not a strategy result):
  - **0 trades today** (no rows opened or closed on 2 Dec). The last practice trade was opened 2026-12-01 14:46.
  - All-time practice is unchanged: 34 closed, 17 winners, net +₹416.53.
- **Breeze history:** days_complete 81 (2026-08-05 → last 2026-12-01), 82 days started, 156.8 MB, calls_today 2,328 of 4,800.
  - Lead-lag: usable_days 75 (needed 60 for stage 1; newest 2026-11-23; 2026-11-08 excluded). stage1 "FAIL", as already recorded in commit af2175b (Part Q).
- **Disk:** C: 331 GB free (31 % used). ml_server.log 1.75 MB. data/ 538 MB.

**Needs attention**
1. (Low) Zero practice trades on a −0.86 % day, after 10 trades yesterday.
   - Evidence: no scalp_paper_trades rows for 2 Dec, and no practice log lines. The engine was evaluating bars up to 15:01, so it was running.
   - Suggested fix: the main session should replay today's 1-minute bars through the P1 rule (3-min move ≥ 2 × ATR with EMA 9/21 agreeing, 09:30–15:00) to confirm that the trigger simply never fired. If it did fire, find why no trade was opened.
2. (Low) Angel rate limits continue all day: 19 "No index candles" and 20 futures "rate limited / Too many requests" warnings.
   - Suggested fix: the main session could reduce or stagger the candle and futures polling so they do not hit the same rate window.
3. (Info) The commute sleep gap is 14:14:33–14:40:39 again. No practice trade was open during it today.
   - Suggested fix: the owner should check that the lid-close / sleep settings are as intended, or the main session should block new practice entries near 14:10–14:45 (same as yesterday's note).

## 2026-12-03
**Verdict: WARNING.** The recording started late (first row 10:01:26), so 09:15–10:01 is missing. Everything after that is healthy, and the evening build ran with parity OK.

- **Server and dashboard** (checked 16:12, after market close):
  - flow-status: HTTP 200. rows_today 850,195, errors 0, gaps_10s_plus 1 (14:13:13 → 14:40:18, 1,625 s).
  - stream/status: HTTP 200. connected false (market closed, 1,869 s since last message), reconnects 2, last_error null.
  - scalp/signal: HTTP 200, decision NO_DATA (market closed, correctly labelled as not real-time).
  - scalp/ml-status: HTTP 200. Model status NOT_ENOUGH_TEST_SESSIONS. 7 sessions recorded (25 Nov → 3 Dec), 4 of them full (3 Dec is not counted as full).
  - Dashboard /scalping: HTTP 200, 21 KB, **10.4 s** (yesterday 1.2 s).
- **Recording** (data/flow_1s/2026-12-03.csv.gz, 47.9 MB, 850,195 rows):
  - Rows (tokens): PE 332,895 (28), CE 321,442 (28), EQ 146,876 (10 ✓), IDX 18,069 (1), VIX 17,065 (1 ✓), FUT 13,848 (1). Options were 30 tokens each yesterday; 28 today.
  - First **10:01:26** (expected ≈09:15), last 15:30:59.
  - Windows event log: the laptop resumed from sleep at 09:59:20. The watchdog then started the server at 10:00:27 (restart #0), and the Angel login was at 10:01:15. So **09:15–10:01 (about 46 min) was not recorded**.
  - IDX gaps ≥10 s inside 09:15–15:30:
    - 14:13:13 → 14:40:18 (1,625 s): the **expected commute sleep**. The tick-stream "Connection to remote host was lost" error at 14:40:09 matches it.
    - 15:29:13 → 15:29:24 (11 s): a small gap at the close.
- **Evening build:**
  - "order-flow EOD: built ['2026-12-03'], model status NOT_ENOUGH_TEST_SESSIONS" at 15:35:30.
  - "trained next-session models on 7 sessions (['y10', 'y15', 'y20'])" at 15:36:24, then "order-flow live EOD 2026-12-03: parity OK, train True".
  - data/flow_features/2026-12-03.pkl exists: 32,600 rows, fv = 5, which equals FEATURE_VERSION 5 ✓. NaN share: s_hr15 0.18 %, v_d60 0.74 %.
  - orderflow_model_report.json (generated 2026-12-03T15:35:28): status "NOT_ENOUGH_TEST_SESSIONS", message "1 test sessions; first look after 10 test sessions.", test_sessions 1, pass False. No look yet (latest_look null).
- **Errors in ml_server.log today** (from 10:00; 53 WARNING/ERROR lines, 3 of them ERROR):
  - Top messages:
    - 23 × WARNING "No index candles returned: rate limited … 'Access denied because of exceeding access rate'"
    - 12 × WARNING "Futures NIFTY…DEC…FUT returned no volume: rate limited"
    - 5 × WARNING "Futures … returned no volume: … errorcode='ABN', message='Too many requests'"
    - 1 × "validate_candles: dropped N new invalid bar(s)"
    - 2 × "option quote failed" (read timeout / max retries; 15:05)
    - 3 × getOIData network error (timeout, max retries, connection reset)
    - 1 × getCandleData connection reset
    - 1 × feed RBI failed (14:40, end of the sleep)
    - 1 × "Tick stream error: Connection to remote host was lost" + ERROR "… goodbye" (14:40)
    - ERROR "Live feed error: … Max retries exceeded" (14:40) and ERROR "Live feed error: … Read timed out" (15:00:19)
  - 0 Tracebacks.
  - "Attempting Angel One login": 1 (10:01:15).
  - watchdog.log: started 10:00:27 (restart #0). 2 boot-time health failures, recovered at 10:01:22. After that there were 9 single or double health-check failures, all recovered within about 20 s (10:03, 10:06, 10:20, 10:26, 10:36, 11:24, 14:40, 14:45, 14:46). **No server restarts during the day.**
- **Scalping practice** (P1, PRACTICE, NOT PROVEN; these are practice trades, not a strategy result):
  - **0 trades today** (no scalp_paper_trades rows opened or closed on 3 Dec). The engine evaluated bars up to 15:00, so it was running.
  - All-time practice is unchanged: 34 closed, 17 winners, net +₹416.53.
- **Breeze history:** days_complete 93 (2026-07-20 → last 2026-12-01), 94 days started, 173.2 MB, calls_today 0 of 4,800.
  - Lead-lag: usable_days 87 (needed 60 for stage 1; newest 2026-11-23; 2026-11-08 excluded). stage1 "FAIL", unchanged.
- **Disk:** C: 328 GB free (32 % used). ml_server.log 5.4 MB. data/ 626 MB.

**Needs attention**
1. (Medium) The morning session was missed: 09:15–10:01.
   - Evidence: the first flow_1s row is at 10:01:26. The system resumed from sleep at 09:59:20, and the watchdog started at 10:00:27. This cuts the order-flow test sessions short (3 Dec is not "full"), and the 10/20/30-session look dates depend on full days.
   - Suggested fix: the owner should make sure the laptop is awake and logged in before 09:10 (the sleep/lid settings, or a wake timer). The main session could add a scheduled task that wakes the laptop at about 09:05 and runs start_stack.ps1. Do this only with the owner's approval.
2. (Low) The report shows test_sessions 1 on both 2 Dec and 3 Dec.
   - Evidence: orderflow_model_report.json says "1 test sessions" after a 7th session was recorded.
   - Suggested fix: the main session should confirm whether a short session (3 Dec) is meant to be left out of the test count, or whether the counter is stuck.
3. (Low) Zero practice trades for the second day in a row.
   - Evidence: there are no rows for 3 Dec, and the engine ran until 15:00. On 3 Dec the day range was 25,480.75–25,820, and the close was −0.08 %.
   - Suggested fix: same as yesterday. The main session should replay the 1-minute bars through the P1 rule to confirm that the trigger never fired.
4. (Low) Angel rate limits continue: 23 "No index candles" and 17 futures "rate limited / Too many requests" warnings.
   - Suggested fix: the main session could stagger the candle and futures polling.
5. (Info) The dashboard /scalping took 10.4 s to respond (yesterday 1.2 s). The 2 option tokens fewer per side (28 vs 30) is also worth a look. Breeze calls_today is 0 (no download today so far).

## 2026-12-04

**Verdict: OK** — first full session since 2 Dec (09:15–15:30 recorded), evening build and training ran, no server restarts. Minor items only.

- **Server and dashboard** (checked 16:12, after market):
  - /data/flow-status HTTP 200: rows_today 1,015,406, errors 0, gaps_10s_plus 3 (1,496 s total).
  - /stream/status HTTP 200: connected false (market closed; last message 15:41), reconnects 3, last_error null, 57 tokens subscribed.
  - /scalp/signal HTTP 200: decision NO_DATA (market closed, correctly labelled "NOT real-time"). Engine last evaluated bar 15:01.
  - /scalp/ml-status HTTP 200: status NOT_ENOUGH_TEST_SESSIONS; 8 sessions recorded; full sessions 5 (26 Nov, 27 Nov, 1 Dec, 2 Dec, 4 Dec).
  - Dashboard /scalping HTTP 200 in 5.0 s (yesterday 10.4 s).
- **Recording** (data/flow_1s/2026-12-04.csv.gz, 56.9 MB, 1,015,406 rows):
  - Rows / tokens per kind: CE 393,041 / 36; PE 393,891 / 36; EQ 170,534 / 10 ✓; IDX 21,013 / 1; VIX 20,508 / 1 ✓; FUT 16,419 / 1.
  - First 09:15:00, last 15:30:59 ✓. IDX seconds inside 09:15–15:30: 20,954.
  - Gaps ≥ 10 s (IDX): 14:18:30 → 14:42:41 (1,451 s, commute sleep — expected); 14:48:08 → 14:48:29 (21 s); 15:04:13 → 15:04:38 (25 s).
  - Laptop was awake early: watchdog started 07:45:48, Angel login 09:00:00, tick stream connected 09:00:02.
- **Evening build:**
  - "order-flow EOD: built ['2026-12-04'], model status NOT_ENOUGH_TEST_SESSIONS" at 15:36:08.
  - "trained next-session models on 8 sessions (['y10', 'y15', 'y20'])" at 15:36:58, then "order-flow live EOD 2026-12-04: parity OK, train True".
  - data/flow_features/2026-12-04.pkl: 37,900 rows, fv = 5 = FEATURE_VERSION 5 ✓. NaN share: s_hr15 0.11 %, v_d60 0.34 %.
  - orderflow_model_report.json (generated 2026-12-04T15:35:30): status "NOT_ENOUGH_TEST_SESSIONS", message "2 test sessions; first look after 10 test sessions.", test_sessions 2, pass False. No look yet.
- **Errors in ml_server.log today** (from 07:46; 58 WARNING/ERROR lines, 3 ERROR, 0 Tracebacks):
  - 25 × "No index candles returned: rate limited … exceeding access rate" (+1 × "Too many requests")
  - 14 × "Futures NIFTY…DEC…FUT returned no volume: rate limited"; 5 × same with "Too many requests"
  - 3 × "option quote failed" (max retries / read timeout)
  - 2 × "Tick stream error: Connection to remote host was lost" + 2 × ERROR "… goodbye" (14:42:36 end of sleep; 15:35:35 after close)
  - 2 × "Option-chain snapshot failed (non-critical)" connection reset
  - 1 × validate_candles dropped invalid bars; 1 × feed RBI failed; 1 × feed Economic Times failed
  - ERROR "Live feed error: … getCandleData Max retries exceeded" at 14:42:37 (end of sleep)
  - "Attempting Angel One login": 1 (09:00:00, session reused).
  - watchdog.log: started 07:45:48 (restart #0); 0 health-check failures; **no server restarts**.
- **Scalping practice** (P1, PRACTICE, NOT PROVEN — practice trades, not a strategy result):
  - **0 trades today** (third trading day in a row; last practice trade 1 Dec 14:46). Engine ran, last bar evaluated 15:01. Day range 25,457–25,803, +0.20 %.
  - All-time unchanged: 34 closed, 17 winners, net +₹416.53.
- **Breeze history:** days_complete 110 (2026-06-25 → last 2026-12-02), 111 started, 205.4 MB, calls_today 0 of 4,800.
  - Lead-lag: usable_days 103 (needed 60 for stage 1; 120 for stage 2; newest 2026-11-23; 2026-11-08 excluded). stage1 "FAIL", unchanged.
- **Disk:** C: 319 GB free (34 % used). ml_server.log 5.5 MB. data/ 744 MB.

**Needs attention**
1. (Low) Zero P1 practice trades for 3 sessions (2, 3, 4 Dec).
   - Evidence: no scalp_paper_trades PRACTICE rows after id 39 (1 Dec); engine evaluated bars to 15:01 each day; today's range was ~345 pts.
   - Suggested fix: main session replays 2–4 Dec 1-min bars through the P1 rule (3-min move ≥ 2 × ATR, EMA 9/21) to confirm the trigger truly never fired, rather than a silent skip.
2. (Low) Angel rate limits continue: 26 index-candle and 19 futures-volume "rate limited / Too many requests" warnings.
   - Suggested fix: main session could stagger or slow the candle and futures polling. With approval only.
3. (Info) Two short mid-session gaps after the commute (14:48, 21 s; 15:04, 25 s), and the 14:18–14:42 commute sleep (expected) still costs ~24 min of each session.
   - Suggested fix: none needed now; owner may keep the laptop awake during the commute if full sessions matter for the look dates.
4. (Info) Breeze calls_today 0 although days_complete rose from 93 to 110 since yesterday's check; probably the counter resets or the download ran before the reset. Main session can confirm.

## 2026-12-07

**Verdict: WARNING** — full session recorded (09:15–15:30), evening build and training ran, no server restarts. Warning only because the network was unstable for ~20 min after the commute (14:41–15:01): DNS failures and four extra gaps of 38–224 s on top of the usual commute sleep.

- **Server and dashboard:**
  - /data/flow-status HTTP 200: rows_today 1,008,638, errors 0, gaps_10s_plus 9 (1,954 s total).
  - /stream/status HTTP 200: connected false (market closed; last message 15:41), reconnects 7 (1 silence reconnect), last_error null, 57 tokens subscribed.
  - /scalp/signal HTTP 200: decision NO_DATA (market closed, labelled "NOT real-time"). Engine last evaluated bar 15:01.
  - /scalp/ml-status HTTP 200: status NOT_ENOUGH_TEST_SESSIONS; 9 sessions recorded; full sessions 6 (26 Nov, 27 Nov, 1 Dec, 2 Dec, 4 Dec, 7 Dec).
  - Dashboard /scalping HTTP 200 in 0.3 s.
- **Recording** (data/flow_1s/2026-12-07.csv.gz, 57.3 MB, 1,008,638 rows):
  - Rows / tokens per kind: CE 393,140 / 28; PE 395,321 / 28; EQ 164,434 / 10 ✓; IDX 20,489 / 1; VIX 20,233 / 1 ✓; FUT 15,021 / 1.
  - First 09:15:05, last 15:30:59 ✓. IDX seconds inside 09:15–15:30: 20,430.
  - Gaps ≥ 10 s (IDX): 11:20:45 → 11:21:06 (21 s); **14:17:21 → 14:41:23 (1,442 s, commute sleep — expected)**; 14:41:30 → 14:42:08 (38 s); 14:44:49 → 14:48:33 (224 s); 14:50:57 → 14:52:02 (65 s); 14:53:59 → 14:55:47 (108 s); 14:56:15 → 14:56:25 (10 s); 15:00:00 → 15:00:16 (16 s); 15:00:46 → 15:01:18 (32 s).
  - Watchdog started 08:08:06; Angel login 09:00:08.
- **Evening build:**
  - "order-flow EOD: built ['2026-12-07'], model status NOT_ENOUGH_TEST_SESSIONS" at 15:36:11.
  - "trained next-session models on 9 sessions (['y10', 'y15', 'y20'])" at 15:36:50, then "order-flow live EOD 2026-12-07: parity OK, train True".
  - data/flow_features/2026-12-07.pkl: 37,112 rows, fv = 5 = FEATURE_VERSION 5 ✓. NaN share: s_hr15 0.40 %, v_d60 1.28 %.
  - orderflow_model_report.json (generated 2026-12-07T15:35:31): status "NOT_ENOUGH_TEST_SESSIONS", message "3 test sessions; first look after 10 test sessions.", test_sessions 3, pass False. No look yet.
- **Errors in ml_server.log today** (68 WARNING/ERROR lines, 9 ERROR, 0 Tracebacks):
  - 20 × "No index candles returned: rate limited … exceeding access rate" (+3 × "Too many requests")
  - 13 × "Futures NIFTY…DEC…FUT returned no volume: rate limited"
  - 3 × "Tick stream error: Connection to remote host was lost" + 3 × ERROR "… goodbye" (14:33, 14:51, 15:01)
  - 2 × "Tick stream error: getaddrinfo failed" + 2 × ERROR "getaddrinfo failed - goodbye" (14:33, 14:41 — DNS / no network)
  - 4 × ERROR "Live feed error" (2 × Angel max retries at 14:33/14:41; 2 × connection reset at 14:47/15:00)
  - 2 × Option-chain snapshot failed (connection reset); 2 × feed Economic Times failed; 1 × feed RBI failed; 1 × validate_candles dropped invalid bars; 1 × "No market-data ticks for 30s — reconnecting" (14:46)
  - "Attempting Angel One login": 1 (09:00:08).
  - watchdog.log: started 08:08:06 (restart #0); **no server restarts**. Health-check failures: 1 at 08:13 (boot), then 14:45–14:48 (4 consecutive), 14:51 (1), 14:54–14:55 (2), all recovered.
- **Scalping practice** (P1, PRACTICE, NOT PROVEN — practice trades, not a strategy result):
  - **0 trades today** (fourth trading day in a row; last practice trade 1 Dec 14:46). Engine ran, last bar evaluated 15:01. Day range 25,677–25,921, +0.87 %.
  - All-time unchanged: 34 closed, 17 winners, net +₹416.53.
- **Breeze history:** days_complete 127 (2026-06-04 → last 2026-12-04), 128 started, 238.5 MB, calls_today 0 of 4,800.
  - Lead-lag: usable_days 118 (needed 60 for stage 1; 120 for stage 2; newest 2026-11-23; 2026-11-08 excluded). stage1 "FAIL", unchanged.
- **Disk:** C: 282 GB free (41 % used; was 319 GB / 34 % on 4 Dec). ml_server.log 5.7 MB. data/ 881 MB.

**Needs attention**
1. (Medium) Unstable network after the commute cost ~8 extra minutes of data (14:41–15:01).
   - Evidence: getaddrinfo (DNS) failures at 14:33 and 14:41, connection resets 14:47/15:00, tick stream dropped 14:51 and 15:01; IDX gaps 224 s, 108 s, 65 s, 38 s, 32 s; watchdog health checks failed 14:45–14:55 (no restart).
   - Suggested fix: owner checks the Wi-Fi/hotspot used right after the commute (or keeps one stable connection). No code change needed.
2. (Low) Zero P1 practice trades for 4 sessions (2, 3, 4, 7 Dec).
   - Evidence: no PRACTICE rows after id 39 (1 Dec); engine evaluated bars to 15:01 each day.
   - Suggested fix: as before — main session replays 2–7 Dec 1-min bars through the P1 rule to confirm the trigger truly never fired.
3. (Low) Angel rate limits continue: 23 index-candle and 13 futures-volume rate-limit warnings.
   - Suggested fix: main session could stagger the candle and futures polling. With approval only.
4. (Info) C: free space dropped ~37 GB since 4 Dec while data/ grew only ~137 MB, so something outside the project used the space. Plenty left; owner may check (e.g. Windows update or Downloads).
5. (Info) Lead-lag usable_days 118 — 2 short of the 120 needed for stage 2 (stage 1 is "FAIL", so stage 2 may not apply). Main session can confirm.
6. (Info) CE/PE tokens 28 each today vs 36 on 4 Dec; consistent with a narrower day range (244 vs ~345 pts), not an error.

## 2026-12-08

**Verdict: WARNING.** The recording, ML server, evening build and practice engine are fine. But the dashboard returns **404 for /scalping** and every other sub-page (only "/" works).

- **Server and dashboard** (checked 16:12):
  - /data/flow-status HTTP 200: rows_today 1,075,141, errors 0, gaps_10s_plus n=1 (14:19:31 → 14:46:16, 1,605 s). Tick latency p50 901 ms, p95 1,183 ms.
  - /stream/status HTTP 200: connected false (after close, market_window false), reconnects 3, last_error null, ticks 2,042,193.
  - /scalp/signal HTTP 200: decision NO_DATA (market closed, last tick 15:41).
  - /scalp/ml-status HTTP 200: status NOT_ENOUGH_TEST_SESSIONS; 10 sessions recorded; 7 full sessions (26 Nov, 27 Nov, 1 Dec, 2 Dec, 4 Dec, 7 Dec, 8 Dec).
  - **Dashboard /scalping HTTP 404** (8.2 s first, then 73 ms). /scalping/details and /accuracy-dashboard are also 404; / is 200. The Next dev server (PID 10828, started 09:15:24) logged no error, only "Compiling /_not-found/page". The checks today were the first /scalping requests in next_dev.log.
- **Recording** (data/flow_1s/2026-12-08.csv.gz, 61.9 MB, 1,075,141 rows):
  - Rows / tokens per kind: CE 420,266 / 32; PE 419,055 / 32; EQ 177,340 / 10 ✓; IDX 20,814 / 1; VIX 20,711 / 1 ✓; FUT 16,955 / 1.
  - **First 09:17:05** (about 2 min late), last 15:30:59 ✓. IDX seconds inside 09:15–15:30: 20,755.
  - Gaps ≥ 10 s (IDX): only **14:19:31 → 14:46:16 (1,605 s, commute sleep, expected)**. There were no gaps after the commute today (7 Dec had 8).
  - Late start: the watchdog started at 09:15:20 (laptop/stack came up at 09:15). The first 12 Angel logins failed (09:15:46–09:16:26, "Max retries", no network yet), and the 13th, at 09:16:58, worked.
- **Evening build:**
  - "order-flow EOD: built ['2026-12-08'], model status NOT_ENOUGH_TEST_SESSIONS" at 15:36:08. "trained next-session models on 10 sessions (['y10', 'y15', 'y20'])" at 15:36:50, then "order-flow live EOD 2026-12-08: parity OK, train True".
  - data/flow_features/2026-12-08.pkl: 37,610 rows, fv = 5 = FEATURE_VERSION 5 ✓. NaN share: s_hr15 0.05 %, v_d60 0.29 %.
  - orderflow_model_report.json (generated 2026-12-08T15:35:27): status "NOT_ENOUGH_TEST_SESSIONS", message "4 test sessions; first look after 10 test sessions.", test_sessions 4, latest_look null, pass False. There has been no look yet.
- **Errors in ml_server.log today** (79 WARNING/ERROR lines, 15 ERROR, 0 Tracebacks):
  - 23 × "No index candles returned: rate limited … exceeding access rate"
  - 19 × "Futures NIFTY…DEC…FUT returned no volume: rate limited" (+3 × "Too many requests")
  - 12 × ERROR "Exception during Angel One login: … Max retries" (all 09:15:46–09:16:26, startup with no network)
  - 2 × each news feed failed (RBI, Moneycontrol, Livemint, Google News, Economic Times, Business Standard; NameResolution, i.e. no network)
  - 2 × "Tick stream error: Connection to remote host was lost" + 2 × ERROR "… goodbye" (14:12:53, 14:34:22); 1 × ERROR "Live feed error … Max retries" (14:34:23). This was around the commute.
  - "Attempting Angel One login": 13 (09:15:46 → 09:16:58; 12 failed, then success).
  - watchdog.log: started 09:15:20 (restart #0); **no server restarts, no health-check failures today**.
- **Scalping practice** (P1, PRACTICE, NOT PROVEN; these are practice trades, not a strategy result):
  - **10 closed trades** (ids 40–49, 10:15–13:14; 6 CE, 4 PE). The first P1 trades since 1 Dec.
  - 4 targets, 3 stops, 3 time exits. Net **−₹32.47**.
  - All-time: 44 closed, 22 winners, net +₹384.06. No open practice rows.
- **Breeze history:** days_complete 141 (2026-05-14 → last 2026-12-04), 142 started, 272.1 MB, calls_today 0 of 4,800.
  - Lead-lag: usable_days 132 (needed 60 for stage 1, 120 for stage 2; newest 2026-11-23; 2026-11-08 excluded). stage1 "FAIL", stage2 null.
- **Disk:** C: 299 GB free (38 % used; up from 282 GB on 7 Dec). ml_server.log 6.1 MB. data/ 1.1 GB.

**Needs attention**
1. (High) The dashboard pages return 404.
   - Evidence: GET /scalping → 404 (three times), /scalping/details → 404, /accuracy-dashboard → 404, / → 200. src/app/scalping/page.tsx exists (unchanged since 29 Nov). No src change since 1 Dec, and /scalping was 200 on 7 Dec. next_dev.log shows only "Compiling /_not-found/page".
   - Suggested fix: the owner stops the Next dev server (port 3000). If it still fails, the owner deletes the .next/dev folder, then restarts it with the usual start_stack and rechecks /scalping. The ML server and recording are not affected.
2. (Low) Recording started at 09:17:05, not 09:15.
   - Evidence: the watchdog only started at 09:15:20. Angel login failed 12 times until 09:16:58 (no network).
   - Suggested fix: the owner wakes the laptop and connects to the network by ~09:10. No code change needed.
3. (Low) Angel rate limits continue: 23 index-candle and 22 futures-volume rate-limit warnings.
   - Suggested fix: as before, the main session could stagger the candle and futures polling, with approval only.
4. (Resolved) "Zero P1 practice trades for 4 sessions" from 7 Dec: 10 trades fired today, so the trigger works.
5. (Info) Lead-lag usable_days is now 132, which is at least 120. Stage 1 is still "FAIL", so stage 2 stays null; nothing to do.

## 2026-12-09

**Verdict: WARNING.** The app is up and the evening build ran, but recording lost 39 minutes in two gaps: a 10-minute laptop sleep at 10:37 and a 28-minute network loss from 14:39 to 15:07.

- **Server and dashboard** (checked 16:12):
  - /data/flow-status → 200: rows_today 934,758, errors 0, gaps_10s_plus n=2 (2,326 s total).
  - /stream/status → 200: connected false (after market, market_window false), reconnects 5, last_error null, ticks 1,730,480.
  - /scalp/signal → 200: decision NO_DATA (market closed; last tick 15:41:05).
  - /scalp/ml-status → 200: model status NOT_ENOUGH_TEST_SESSIONS; 11 sessions recorded, 8 full sessions, 5 test sessions.
  - Dashboard GET /scalping → **200** (it returned 404 on 8 Dec; now fixed).
- **Recording** (data/flow_1s/2026-12-09.csv.gz, 52.6 MB, 934,758 rows):
  - Rows per kind: IDX 20,197; FUT 15,044; CE 353,922; PE 361,552; VIX 19,949; EQ 164,094.
  - Tokens per kind: IDX 1, FUT 1, CE 30, PE 30, VIX 1, EQ 10 (all as expected).
  - First 09:15:27, last 15:30:59. IDX seconds inside 09:15–15:30: 20,138.
  - IDX gaps of 10 s or more:
    - 10:37:43 → 10:48:03 (620 s). **Not expected.** Windows logged sleep (event 42) at 10:37:41. No log errors around it.
    - 14:39:09 → 15:07:35 (1,706 s). **Commute gap, partly expected**, but it ran later and longer than the usual 14:20–14:40. There was no sleep event; the log has `getaddrinfo failed` (no network/DNS) at 14:41 and 15:07.
- **Evening build:**
  - ml_server.log: "order-flow EOD: built ['2026-12-09'], model status NOT_ENOUGH_TEST_SESSIONS" at 15:36:58.
  - data/flow_features/2026-12-09.pkl exists: 37,100 rows. fv = 5, which equals FEATURE_VERSION 5.
  - NaN share: s_hr15 0.08 %, v_d60 0.32 %.
  - Model report (generated 2026-12-09T15:35:27): status "NOT_ENOUGH_TEST_SESSIONS", message "5 test sessions; first look after 10 test sessions.", test_sessions 5, latest_look null, pass false.
- **Errors** (ml_server.log today: 2,012 lines; Traceback 0; "Attempting Angel One login" 1):
  - 29 × "No index candles returned: rate limited" (HTTP 403 'exceeding access rate'), 09:15–10:35.
  - 20 × "Futures … returned no volume: rate limited".
  - 3 × "Tick stream error: getaddrinfo failed" and 3 × ERROR "getaddrinfo failed - goodbye" (14:41, 15:07).
  - 2 × "option quote failed" (Angel HTTPS max retries) and 2 × ERROR "Live feed error" (14:41, 15:07).
  - 2 × "NSE announcements failed", plus 1 each for RBI, Moneycontrol and other news feeds (14:41, network down).
  - 1 × "validate_candles: dropped … invalid bar(s)".
  - watchdog.log: started 08:08:49 (restart #0); **no server restarts today**.
- **Scalping practice** (P1, PRACTICE, NOT PROVEN; these are practice trades, not a strategy result):
  - **10 closed trades** (ids 50–59, opened 09:38–13:15; 4 CE, 6 PE).
  - 1 target, 1 stop, 8 time exits. Net **+₹227.33**.
  - All-time: 54 closed, 27 winners, net +₹611.39. No open practice rows.
- **Breeze history:** days_complete 141 (2026-05-14 → last 2026-12-04), 142 started, 272.1 MB, calls_today 0 of 4,800.
  - Lead-lag status: **could not run**. `python -m ml_pipeline.scalp_leadlag` → "No module named ml_pipeline.scalp_leadlag". The module is now in ml_pipeline/retired/ (its stage 1 was "FAIL" on 8 Dec).
- **Disk:** C: 297 GB free (38 % used). ml_server.log 6.0 MB. data/ 1.4 GB.

**Needs attention**
1. (Medium) The laptop slept mid-session and recorded nothing from 10:37:43 to 10:48:03.
   - Evidence: a 620 s IDX gap; Windows sleep event 42 at 10:37:41.
   - Suggested fix: the owner keeps the charger in and the lid open in market hours. They can also check that the power plan's "sleep on battery" and "lid close" are set to Never (this matches the 9 Dec note about battery sleep).
2. (Low) The commute gap was 28 min (14:39–15:07), longer than the usual ~20 min, from network loss (getaddrinfo failed), not sleep.
   - Suggested fix: no code change. If the owner wants the last hour, they keep the phone hotspot on during the commute.
3. (Low) Angel rate limits continue: 29 index-candle and 20 futures-volume warnings, all in the morning.
   - Suggested fix: as before, the main session could stagger the candle and futures polling, but only with approval.
4. (Info) The health-check task still calls the retired `ml_pipeline.scalp_leadlag`.
   - Suggested fix: the owner or the main session removes check 6's lead-lag step from the scheduled task (or points it at ml_pipeline/models/scalp_leadlag_report.json).
5. (Info) Breeze calls_today has been 0 on both 8 and 9 Dec, and last is still 2026-12-04. The download appears paused.
   - Suggested fix: the owner confirms whether the Breeze download is meant to keep running. If so, the session token in .env may need renewing; the owner edits that.
6. (Resolved) /scalping 404 from 8 Dec: it returns 200 today.

## 2026-12-10

**Verdict: WARNING.** Recording was complete apart from the commute gap, and the evening features were built. But the ML server died at 15:36:01, during the evening build, and three more times in the night (02:10–02:49).

- **Server and dashboard** (checked 16:12):
  - flow-status HTTP 200: rows_today 0, errors 0, gaps_10s_plus n 0. These counters were reset by the 15:36 restart, so they do not reflect the session; the file check below does. The table has 218,845 rows over 12 days (last 2026-12-10T15:30).
  - stream/status 200: connected false (market closed, last message 1,889 s old), reconnects 1, last_error null.
  - scalp/signal 200: decision NO_DATA (market closed).
  - scalp/ml-status 200: model status NOT_ENOUGH_TEST_SESSIONS; 12 sessions recorded, 9 full, 12 trainable.
  - /scalping on port 3000: HTTP 200.
- **Recording** (data/flow_1s/2026-12-10.csv.gz, 54.2 MB, 964,848 rows):
  - Rows/tokens per kind: CE 365,934 / 34; PE 376,489 / 34; EQ 165,922 / 10; IDX 20,596 / 1; VIX 19,889 / 1; FUT 16,018 / 1.
  - First 09:15:11, last 15:30:59.
  - IDX gaps ≥10 s: 14:25:31→14:56:45 (1,874 s, commute, expected but ~31 min); 14:57:34→14:57:45 (11 s); 15:00:26→15:00:45 (19 s). Nothing else.
- **Evening build:**
  - ml_server.log: "order-flow EOD: built [], model status NOT_ENOUGH_TEST_SESSIONS" at 15:38:11 (after the restart). "built []" because the file was already written before the crash.
  - data/flow_features/2026-12-10.pkl exists (15:35, 27.3 MB): fv 5 = FEATURE_VERSION 5. 37,080 rows (36,090 labelled). NaN share: s_hr15 0.05 %, v_d60 0.3 %.
  - Model report: status "NOT_ENOUGH_TEST_SESSIONS", message "6 test sessions; first look after 10 test sessions.", test_sessions 6, latest_look null, pass false.
- **Errors** (ml_server.log, 2,117 lines today; 0 Traceback):
  - 19 × "No index candles returned: rate limited … 'Access denied because of exceeding access rate'".
  - 14 × "Futures … returned no volume: rate limited", plus 4 × "… errorcode='ABN', message='Too many requests'".
  - 2 × WARNING "Tick stream error: Connection to remote host was lost." and 2 × ERROR "… - goodbye".
  - 2 × "validate_candles: dropped … invalid bar(s)"; 1 × "Option-chain snapshot failed (non-critical): ConnectionResetError".
  - "Attempting Angel One login": 2.
  - watchdog.log: server DIED (exit_code 4294967295) and was restarted at 02:10:50, 02:30:26, 02:49:22 and **15:36:01** (restarts #2–#5).
- **Scalping practice** (P2, PRACTICE, NOT PROVEN; these are practice trades, not a strategy result):
  - **10 closed trades**: 0 targets, 4 stops, 6 time exits. Net **−₹285.44**. No open rows.
- **Breeze history:** days_complete 143 (2026-05-11 → last 2026-12-04), 145 started, 275.9 MB, calls_today 689 of 4,800. It is running again after 0 calls on 8 and 9 Dec.
  - Lead-lag status: **could not run**. The module is in ml_pipeline/retired/ ("No module named ml_pipeline.scalp_leadlag"), the same as on 9 Dec.
- **Disk:** C: 295 GB free (39 % used). ml_server.log 6.9 MB. data/ 2.3 GB.

**Needs attention**
1. (Medium) The ML server died at 15:36:01, in the middle of the evening build.
   - Evidence: watchdog "ML server DIED (exit_code=4294967295)" at 15:36:01. The last log line before it was "37080 decision rows" at 15:35:32. The pkl was written at 15:35. The model report is stamped 15:36:27, after the restart.
   - The features were saved and the report was regenerated, so no data was lost today. But a crash during the build could leave a half-written pkl on another day.
   - Suggested fix: the main session looks for the cause, for example memory use during the feature build or another process ending python (the owner's second session shares the folder). With approval it could also write the pkl atomically (temp file, then rename).
2. (Medium) Three night-time deaths (02:10, 02:30, 02:49), with the same exit code.
   - Evidence: watchdog.log restarts #2–#4.
   - Suggested fix: check the Windows event log for sleep or resume at those times. If they match, this is harmless; otherwise investigate together with item 1.
3. (Low) The commute gap was ~31 min (14:25–14:56), longer than the usual ~20 min.
   - Suggested fix: no code change. The owner keeps the hotspot on and the laptop awake during the commute if they want that window.
4. (Low) Angel rate limits continue: 19 index-candle and 18 futures-volume warnings.
   - Suggested fix: as before, the main session could stagger the polling, but only with approval.
5. (Info) The health-check task still calls the retired `ml_pipeline.scalp_leadlag`.
   - Suggested fix: remove that step from check 6, as noted on 9 Dec.
6. (Info) The working tree has uncommitted edits by another session (live_data_feeder.py, option_pricing.py, models/*.json). They were not touched; only this log was committed.

## 2026-12-11
**Verdict: PROBLEM.** No order-flow recording for the whole session. 11 Dec (Friday) was a normal NSE trading day (the only weekday holiday in December 2026 is 25 Dec), but the app decided at 09:20 that it was an exchange holiday and stopped the tick stream for the day.
(Check written late, on 14 Dec; all numbers are for 11 Dec, taken from the logs, the DB and the endpoints.)

- **1. Server/dashboard:** all endpoints HTTP 200.
  - flow-status: rows_today 0, errors 0, gaps none (no file).
  - stream/status: connected false, reconnects 2, last_error null, no_session_date 2026-12-11, last tick from 10 Dec 15:41.
  - scalp/signal: NO_DATA.
  - /scalping: 200.
- **2. Recording:** there is no `data/flow_1s/2026-12-11.csv.gz` (0 rows), so the per-kind, token and gap checks are not possible.
  - The morning had DNS failures: instrument refresh at 07:25, and 4 Angel login exceptions at 09:17 ("getaddrinfo failed").
  - Login then succeeded at 09:17:44, and the websocket connected at 09:17:47.
  - At 09:20:08 the stream (re)connected and closed 0.1 s later ("1001 Connection Idle Timeout"). The same second: "No NIFTY ticks dated today after 09:20 — exchange holiday / no session; stream idle", then "Market window closed — stopping stream". There was no restart afterwards.
- **3. Evening build:** "order-flow EOD: built [], model status NOT_ENOUGH_TEST_SESSIONS" at 15:35:30. There was no new pkl (nothing to build). The next-session models were retrained on 12 sessions (15:36:17). This day adds no test session.
- **4. Errors (11 Dec):**
  - 27× futures-volume rate-limit (HTTP 403)
  - 17× index-candle rate-limit
  - 4× Angel login exception (DNS)
  - 2× "login failed — skipping refresh"
  - 1× instrument refresh (DNS)
  - 1× "1-min candle collection failed" (connection reset)
  - 1× validate_candles dropped 3 bars
  - 1× holiday warning
  - 5 "Attempting Angel One login". watchdog.log: no restarts on 11 Dec.
- **5. Practice trades:** 0 PRACTICE rows opened on 11 Dec (no live data). Net ₹0.
- **6. Breeze / leadlag:** not run on this late check. The status commands are skipped; no data changed by this run.
- **7. Disk:** C: 294 GB free of 476 GB (39 % used). ml_server.log 6.7 MB, data/ 2.4 GB.

**Needs attention**
1. (High) False "holiday" detection lost a full trading day.
   - Evidence: `ml_pipeline/tick_stream.py:251-260` `_detect_no_session()` looks only at the in-memory index tick. After the 09:17 reconnect/idle-timeout, the cached tick was still the 10 Dec 15:41 one, so at 09:20:08 it set `no_session_date` = today. `market_window()` (line 267) then returns False for the rest of the day, and there is no re-check.
   - Suggested fix (main session, with approval): require positive evidence before declaring a holiday. For example, the stream must have been connected and receiving messages for ≥ 2–3 min after 09:15, or check a fresh REST quote/candle. Re-check every few minutes until ~10:00 instead of latching once, and show a dashboard alert when "holiday" is declared on a weekday that is not in the NSE holiday list.
2. (Medium) Internet/DNS trouble on the morning of 11 Dec (07:25 and 09:17 resolve failures) probably triggered the bad reconnect.
   - Suggested fix: no code change needed beyond item 1. The owner confirms the laptop's network is up before 09:15.
3. (Low) Angel rate limits continue (27 + 17 warnings). Same suggestion as before: stagger polling, with approval.
4. (Info) The forward tests (AE/AH, 1 test session per trading day) lose 11 Dec. The expected verdict dates slip by one session.
5. (Info) The working tree still has uncommitted edits by another session (live_data_feeder.py, option_pricing.py, models/*.json, recorder_audit.json). They were not touched; only this log was committed.

## 2026-12-14
**Verdict: WARNING.** The session was recorded only from 11:03:58, so 09:15–11:04 (about 1 h 49 min) is lost. The commute gap was also about 32 min. The evening build ran and the endpoints are fine. The laptop seems to have been off or asleep until about 10:49: the first ml_server.log line today is at 10:49:31, and watchdog.log has nothing between 10 Dec 15:36 and 14 Dec 10:49.

- **1. Server/dashboard:** all HTTP 200.
  - flow-status: rows_today 0, errors 0, gaps_10s_plus 0. These counters reset at the 15:52 restart; the table shows last 2026-12-14T15:30 and 13 days.
  - stream/status: connected false, reconnects 0, last_error null. market_window is false (after close).
  - scalp/signal: NO_DATA (after close). P1 alerts_today 0.
  - scalp/ml-status: NOT_ENOUGH_TEST_SESSIONS. 13 sessions are recorded, including 2026-12-14. 14 Dec is not in full_sessions (it is a partial day).
  - /scalping: 200.
- **2. Recording** (`data/flow_1s/2026-12-14.csv.gz`, 690,213 rows, 38.5 MB):
  - Rows per kind (tokens): IDX 14,106 (1), FUT 10,043 (1), CE 267,645 (26), PE 269,164 (26), VIX 14,028 (1), EQ 115,227 (10).
  - First timestamp **11:03:58**, last 15:30:59.
  - IDX gaps ≥ 10 s inside 09:15–15:30:
    - the session start was missed from 09:15 to 11:03:58 (no file rows before then);
    - 14:24:52 → 14:56:27 (1,895 s, about 32 min), the expected commute sleep, though longer than the usual ~20 min.
    - There were no other gaps.
- **3. Evening build:**
  - "order-flow EOD: built ['2026-12-14'], model status NOT_ENOUGH_TEST_SESSIONS" at 15:35:57. It ran again after the restart at 15:53:11 and built [].
  - The pkl has 24,540 rows, and fv = 5 equals FEATURE_VERSION 5.
  - NaN share: s_hr15 0.16 %, v_d60 0.90 %.
  - Model report (generated 2026-12-14T15:52:42): status NOT_ENOUGH_TEST_SESSIONS, "6 test sessions; first look after 10 test sessions.", test_sessions 6, latest_look null, pass false.
- **4. Errors (14 Dec, ml_server.log):**
  - Top messages:
    - 19× futures-volume rate-limited
    - 18× index-candle rate-limited
    - 3× Angel login exception (connection reset)
    - 2× validate_candles dropped bars
    - 2× getCandleData connection reset
    - 2× tick stream getaddrinfo failed
    - 2× tick stream "connection to remote host was lost"
    - 2× "login failed — skipping refresh"
    - 2× ALERT BACKUP_FAILED "git push failed (sign in to GitHub…)"
    - 2× "[Errno] getaddrinfo failed – goodbye"
  - Plus 1× "No NIFTY ticks dated today after 09:20 — exchange holiday / no session; stream idle" at 10:49:31, and 1 DNS login error at 10:49:32.
  - Traceback: 0. "Attempting Angel One login": 9.
  - watchdog.log:
    - health-check blips at 10:49:53 and 10:59:06, each recovered at once;
    - server DIED (exit 4294967295) and restarted at **11:03:28** (#6) and **15:52:24** (#7). The 15:52 restart lines up with the other session's post-close deploy (commits 15:53–15:55).
- **5. Scalping practice:** 0 PRACTICE rows opened or closed on 14 Dec (the last is 10 Dec 14:01). Net ₹0. These are practice trades, NOT PROVEN.
- **6. Breeze:**
  - days_complete 158 (2026-04-17 → last 2026-12-04), 160 started, 305.3 MB, calls_today 0 of 4,800.
  - Lead-lag: still "No module named ml_pipeline.scalp_leadlag" (retired).
- **7. Disk:** C: 293 GB free (39 % used). ml_server.log 7.4 MB. data/ 2.5 GB.

**Needs attention**
1. (High) The first 1 h 49 min of the session was not recorded.
   - Evidence: the first flow_1s row is at 11:03:58, and the first log line today is at 10:49:31. When it woke, the old server process immediately latched "exchange holiday / no session" (10:49:31), the same false-holiday bug as on 11 Dec. Recording began only after the restart at 11:03:28.
   - Suggested fix: the owner keeps the laptop on and awake before 09:15 on trading days (check the power/sleep settings, and log in before 09:00). The main session confirms the holiday-latch fix (cd887be) is now live, and that it re-checks after a late wake-up instead of latching.
2. (Medium) Internet/DNS was down at wake-up (10:49–10:50: getaddrinfo, connection resets).
   - Suggested fix: no code change. Wi-Fi/hotspot should be up before the session.
3. (Low) The commute gap was ~32 min (14:24:52–14:56:27), again longer than ~20 min. Same advice as 10 Dec.
4. (Low) No practice trades today, and calls_today is 0 for Breeze. Breeze last day is still 2026-12-04.
   - Suggested fix: the main session checks whether the Breeze downloader runs after a late start (the token may need the owner's daily refresh).
5. (Low) Angel rate limits continue (19 + 18). Stagger polling, with approval.
6. (Info) Two "ALERT BACKUP_FAILED: git push failed" lines. The app's backup tries a git push. The CLAUDE.md rule forbids pushing to the old public repo.
   - Suggested fix: the main session checks which remote the backup targets, and disables or repoints it, with the owner's approval.
7. (Info) 14 Dec is a partial session (not in full_sessions). The AE/AH forward counts should treat it as their rules require.
8. (Info) Health-check step 6 still calls the retired `ml_pipeline.scalp_leadlag`. Remove it from the task.

## 2026-12-15

**Verdict: WARNING.** This was a full session, recorded from 09:15:19 to 15:30:59, and the evening build ran. Two network gaps of about 4 minutes each happened around 11:20 (Angel feed timeouts). Rate limits continue.

- **1. Server and dashboard** (checked 16:12; every endpoint returned HTTP 200):
  - flow-status: rows_today 1,053,415, errors 0. gaps_10s_plus = 3 (2,050 s): 11:19:40–11:24:09 (269 s), 11:24:33–11:28:19 (226 s), 14:26:47–14:52:42 (1,555 s).
  - stream/status: connected false (after close; market_window false), reconnects 4, last_error null. The raw recorder had 0 drops.
  - scalp/signal: decision NO_DATA (after close).
  - scalp/ml-status: model status NOT_ENOUGH_TEST_SESSIONS. 14 sessions recorded; 10 are full sessions, and 15 Dec is one of them.
  - /scalping page (port 3000): HTTP 200.
- **2. Recording** (data/flow_1s/2026-12-15.csv.gz, 59.8 MB):
  - Rows and tokens per kind: CE 413,070 (32 tokens), PE 410,845 (32), EQ 173,525 (10 ✓), IDX 20,443 (1), VIX 20,082 (1 ✓), FUT 15,450 (1).
  - First timestamp 09:15:19, last 15:30:59.
  - IDX gaps of 10 s or more:
    - 11:19:40→11:24:09 (269 s): NOT expected. Angel read timeouts and connection resets; 2× RECORDING_STALLED alerts.
    - 11:24:29→11:28:19 (230 s): NOT expected. The stream reconnected at 11:24:05, then rate-limit (403) and reset errors followed.
    - 14:26:47→14:52:42 (1,555 s ≈ 26 min): the commute sleep, expected.
- **3. Evening build:**
  - ml_server.log, 15:37:24: "order-flow EOD: built ['2026-12-15'], model status NOT_ENOUGH_TEST_SESSIONS".
  - flow_features/2026-12-15.pkl: 36,717 rows, fv = 5, which equals FEATURE_VERSION 5 ✓.
  - NaN share: s_hr15 0.18 %, v_d60 0.68 %.
  - Model report (generated 2026-12-15T15:35:36): status NOT_ENOUGH_TEST_SESSIONS, "7 test sessions; first look after 10 test sessions.", test_sessions 7, latest_look null, pass false.
- **4. Errors (15 Dec, ml_server.log):**
  - Top messages:
    - 25× index-candle rate-limited (HTTP 403)
    - 19× futures-volume rate-limited
    - 3× tick stream "connection to remote host was lost" (+3× "goodbye")
    - 3× Live feed read timeout (apiconnect.angelone.in)
    - 2× each for the RBI, Livemint, ET and Business Standard news feeds failing
    - 2× ALERT RECORDING_STALLED
  - Traceback: 0. "Attempting Angel One login": 1.
  - watchdog.log: no entries today, so no restarts. The last restart was #7 on 14 Dec 15:52:39 (PID 21312).
- **5. Scalping practice:** 5 closed PRACTICE trades (strategy P2): 0 targets, 2 stops, 3 time exits. Net −₹1,577.36. These are practice trades only, NOT PROVEN, and not a strategy result.
- **6. Breeze:**
  - days_complete 161 (first 2026-04-13, last 2026-12-04), 210 started, 311.6 MB, calls_today 1,390 of 4,800.
  - Lead-lag: "No module named ml_pipeline.scalp_leadlag" (retired).
- **7. Disk:** C: 291 GB free (40 % used). ml_server.log 7.6 MB. data/ 2.7 GB.

**Needs attention**
1. (Medium) There were about 8 minutes of mid-session recording loss, from 11:19 to 11:28.
   - Evidence: Angel read timeouts and connection resets (10054) from 11:20:45. The stream dropped at 11:23:42 and reconnected at 11:24:05. Then a 403 rate-limit, and 2× RECORDING_STALLED (123 s, 130 s).
   - Suggested fix: check the laptop's internet/hotspot stability around 11:20. In the main session, consider (with approval) that the REST candle/futures polling may push Angel into 403s at the same time the stream is reconnecting.
2. (Low) Angel rate limits continue (25 + 19 per day). Stagger the REST polling, with approval.
3. (Low) The commute gap was ~26 min (14:26–14:52), longer than the ~20 min target.
4. (Info) The 09:15 start worked today (unlike 11 and 14 Dec). The server has not restarted since 14 Dec 15:52:39, but the holiday-latch/STT fix commits (cd887be) were made around 15:53–15:55. So the running process may NOT include them.
   - Suggested fix: the main session verifies this and plans a post-close restart with approval.
5. (Info) Practice P2 today: 5 trades, −₹1,577 (unvalidated, practice only).
6. (Info) Breeze last complete day is still 2026-12-04, although 1,390 calls were used today.
7. (Info) Step 6 of this task still calls the retired scalp_leadlag. Remove it from the task.

## 2026-12-16
**Verdict: WARNING.** The stack started only at 10:49, so the first ~95 min of the session (09:15–10:50) were not recorded. Everything after that ran cleanly, and the evening build ran.

- **1. Server and dashboard (checked 16:12):** every endpoint returned HTTP 200.
  - flow-status: rows_today 746,740, errors 0, gaps_10s_plus 1 (14:24:37→14:43:58, 1,161 s).
  - stream/status: connected false (after close), reconnects 24, last_error null. Raw recorder: 0 dropped, 0 errors.
  - scalp/signal: decision NO_DATA (market closed). Practice P1 alerts_today 21. P2 enabled false.
  - ml-status: model NOT_ENOUGH_TEST_SESSIONS, 15 sessions recorded. 16 Dec is NOT in full_sessions (late start).
  - :3000/scalping: HTTP 200.
- **2. Recording (data/flow_1s/2026-12-16.csv.gz, 746,740 rows, 42.0 MB):**
  - Rows (tokens): CE 279,936 (28), PE 288,278 (28), EQ 136,233 (10 ✓), IDX 15,639 (1), VIX 15,099 (1 ✓), FUT 11,555 (1).
  - First 10:50:26, last 15:30:59. **Missing 09:15–10:50.**
  - IDX gaps ≥10 s inside the window: one, 14:24:37→14:43:58 (1,161 s ≈ 19 min). This is the commute; it is expected (DNS "getaddrinfo failed" while offline).
- **3. Evening build:**
  - "[2026-12-16 15:36:02] order-flow EOD: built ['2026-12-16'], model status NOT_ENOUGH_TEST_SESSIONS" ✓.
  - flow_features/2026-12-16.pkl: 27,594 rows, fv = 5, which equals FEATURE_VERSION 5 ✓.
  - NaN share: s_hr15 0.09 %, v_d60 0.72 %.
  - Model report (generated 2026-12-16T15:35:22): status NOT_ENOUGH_TEST_SESSIONS, "7 test sessions; first look after 10 test sessions.", test_sessions 7, latest_look null, pass false.
- **4. Errors (16 Dec, ml_server.log):**
  - Top messages:
    - 54× option quote failed (Angel REST max retries)
    - 22× tick stream getaddrinfo failed (+22× "goodbye")
    - 20× Live feed error (Angel REST max retries)
    - 19× futures-volume rate-limited (403)
    - 17× index-candle rate-limited (403)
    - 4× index candles still missing after retries
    - 3× each for the RBI, Moneycontrol, Livemint, Google News and ET news feeds
  - Almost all network errors fall in 14:24–14:43 (commute). 1× RECORDING_STALLED at 14:26:39, cleared at 14:44:11.
  - Traceback: 0. "Attempting Angel One login": 1 (10:50:22, session reused).
  - Log is silent from 03:53 to 10:49. The PC booted at 04:27 (LastBootUpTime), but the stack started only at 10:49.
  - watchdog.log: a fresh watchdog start at 10:49:24 (restart #0, PID 3220). 3 health-check fails during boot, recovered at 10:50:30. No other restarts.
- **5. Scalping practice:** 0 closed PRACTICE trades today (0 opened). P2 is off since 15 Dec; P1 is movement alerts only.
- **6. Breeze:**
  - days_complete 171 (first 2025-12-29, last 2026-12-04), 220 started, 334.5 MB.
  - **calls_today 0**: the download did not run today.
  - Lead-lag: "No module named ml_pipeline.scalp_leadlag" (retired).
- **7. Disk:** C: 304.1 GB free of 475.8 GB. ml_server.log 7.5 MB. data/ 2.8 GB.

**Needs attention**
1. (High) There was a late start, and ~95 min of the session was lost (09:15–10:50). Today is not a full session for Part AE/AH counting.
   - Evidence: the PC booted at 04:27, but the watchdog/server only started at 10:49:24. The log is silent 03:53→10:49. The first recorded row is 10:50:26.
   - The autostart runs at logon (Startup-folder `NIFTY-Trading-Stack.cmd`), so most likely nobody logged on until ~10:49. The owner should confirm this.
   - Suggested fix (with approval): either log on before 09:00, or move the autostart to a boot-time scheduled task (run whether logged on or not). This is the third late start (11, 14, 16 Dec).
2. (Medium) The Breeze history made 0 calls today, and the last complete day is still 2026-12-04.
   - Suggested fix: the owner checks whether the Breeze session token in .env needs a daily refresh. The main session checks why the download job did not run (likely also tied to the late start/logon).
3. (Low) Angel 403 rate limits continue (17 index + 19 futures). Stagger the REST polling, with approval.
4. (Info) The commute gap was ~19 min (14:24–14:44), within the ~20 min target.
5. (Info) Step 6 of this task still calls the retired scalp_leadlag. Remove it from the task.

## 2026-12-17

**Verdict: PROBLEM.** The software is healthy, but the laptop slept from 01:09 to 14:46. Only 44 min of the session was recorded (14:47–15:30). Today does not count as a full session.

- **1. Server and dashboard (16:12):**
  - flow-status HTTP 200: rows_today 124,101, errors 0, gaps_10s_plus 0.
  - stream/status HTTP 200: connected false (after market), reconnects 25, last_error null, raw_recorder dropped 0.
  - scalp/signal HTTP 200: decision NO_DATA (market closed).
  - scalp/ml-status HTTP 200: NOT_ENOUGH_TEST_SESSIONS. 16 sessions recorded, 10 full (17 Dec is not full).
  - :3000/scalping: HTTP 200.
- **2. Recording (data/flow_1s/2026-12-17.csv.gz, 124,101 rows, 6.9 MB):**
  - Rows (tokens): CE 48,149 (24), PE 47,976 (24), EQ 20,862 (10 ✓), IDX 2,620 (1), VIX 2,603 (1 ✓), FUT 1,891 (1).
  - First 14:47:05, last 15:30:59. **Missing 09:15–14:47.**
  - IDX gaps ≥10 s after the start: none.
- **3. Evening build:**
  - "[2026-12-17 15:35:40] order-flow EOD: built ['2026-12-17'], model status NOT_ENOUGH_TEST_SESSIONS" ✓.
  - flow_features/2026-12-17.pkl: 1,530 rows, fv = 5, which equals FEATURE_VERSION 5 ✓.
  - NaN share: s_hr15 0.00 %, v_d60 5.88 %. The v_d60 value is higher because a 60-min VIX lookback does not fit in a 44-min session.
  - Model report (generated 2026-12-17T15:35:06): status NOT_ENOUGH_TEST_SESSIONS, "7 test sessions; first look after 10 test sessions.", test_sessions 7, latest_look null, pass false.
- **4. Errors (17 Dec, ml_server.log):**
  - Top messages:
    - 3× index-candle rate-limited (403)
    - 1× futures-volume rate-limited (403)
    - 1× validate_candles dropped 1 bar
    - 1× Angel login DNS failure at 14:46:36 (right after wake; the retry succeeded at 14:46:44)
  - Traceback: 0. "Attempting Angel One login": 2.
  - The log is silent from 00:58 to 14:46.
  - The Windows Power-Troubleshooter event shows sleep at 2026-12-16T19:39:42Z (01:09 IST) and wake at 2026-12-17T09:16:33Z (14:46 IST).
  - watchdog.log has no entries today, so there were no restarts. The server stayed alive through the sleep (last boot 16 Dec 04:27).
- **5. Scalping practice:** 0 PRACTICE trades closed today (0 opened, 0 P1 alerts). P2 has been off since 15 Dec.
- **6. Breeze:**
  - days_complete 171 (first 2025-12-29, last 2026-12-04), 220 started, 334.5 MB.
  - **calls_today 0.**
  - Lead-lag: "No module named ml_pipeline.scalp_leadlag" (retired).
- **7. Disk:** C: 289 GB free of 476 GB. ml_server.log 7.8 MB. data/ 2.8 GB.

**Needs attention**
1. (High) The laptop was asleep from 01:09 to 14:46, so ~5.5 h of the session was lost.
   - Evidence: the Power-Troubleshooter wake event, the log gap 00:58→14:46, and the first row at 14:47:05.
   - This is the fourth short day (11, 14, 16, 17 Dec). Today it was sleep, not a late logon.
   - Suggested fix (with approval): set the plugged-in sleep to "Never" on trading days, or add a wake timer at 09:00 on weekdays. The owner should keep the lid open or the laptop powered on market mornings. Without this, the AE/AH 10-session looks keep slipping.
2. (Medium) The Breeze history made 0 calls again, and the last complete day is still 2026-12-04 (two days in a row).
   - Suggested fix: the owner checks whether the Breeze session token needs a daily refresh. The main session checks the download trigger.
3. (Low) Angel 403 rate limits continue at a small level (4 today).
4. (Info) Step 6 of this task still calls the retired scalp_leadlag. Remove it from the task.

## 2026-12-18

**Verdict: PROBLEM.** The laptop slept from 07:01 to 14:27 IST, so the recording only starts at 14:32. Only about 59 of the 375 session minutes were recorded. This is the fifth short day (11, 14, 16, 17, 18 Dec). Everything that ran after waking was healthy.

- **1. Server and dashboard** (checked at 16:12):
  - flow-status HTTP 200: rows_today 173,451, errors 0, gaps_10s_plus 0. Tick latency p50 854 ms, p95 1,275 ms.
  - stream/status HTTP 200: connected false (after market), reconnects 27, last_error null, raw_recorder dropped 0.
  - scalp/signal HTTP 200: decision NO_DATA (market closed).
  - scalp/ml-status HTTP 200: NOT_ENOUGH_TEST_SESSIONS. 17 sessions recorded, 10 full (18 Dec is not full).
  - :3000/scalping: HTTP 200.
- **2. Recording (data/flow_1s/2026-12-18.csv.gz, 173,451 rows, 9.8 MB):**
  - Rows (tokens): CE 67,913 (24), PE 66,329 (24), EQ 29,561 (10 ✓), IDX 3,531 (1), VIX 3,501 (1 ✓), FUT 2,616 (1).
  - First 14:32:07, last 15:30:59. **Missing 09:15–14:32.**
  - Session timeline:
    - The tick stream first connected at 14:31:04 and closed within a second.
    - It reconnected at 14:32:06.
  - IDX gaps ≥10 s after the start: none. The usual commute sleep (≈14:20–14:40) fell inside the overnight sleep today.
- **3. Evening build:**
  - "[2026-12-18 15:35:49] order-flow EOD: built ['2026-12-18'], model status NOT_ENOUGH_TEST_SESSIONS" ✓.
  - flow_features/2026-12-18.pkl: 3,330 rows, fv = 5, which equals FEATURE_VERSION 5 ✓.
  - NaN share: s_hr15 0.30 %, v_d60 3.00 %.
  - Model report (generated 2026-12-18T15:35:11): status NOT_ENOUGH_TEST_SESSIONS, "7 test sessions; first look after 10 test sessions.", test_sessions 7, latest_look null, pass false.
- **4. Errors (18 Dec, ml_server.log, 410 lines today):**
  - Top messages:
    - 18× "Exception during Angel One login" (DNS / max retries), all between 14:27:35 and about 14:28, right after wake
    - 4× "Angel One login failed – skipping refresh"
    - 3× NSE announcements failed (RemoteDisconnected)
    - 2× futures volume rate-limited (403)
    - 1× validate_candles dropped 1 bar
    - 1× option quote connection reset
    - 1× each failed news feed (RBI, Moneycontrol, Livemint, Google News)
  - Traceback: 0. "Attempting Angel One login": 19.
  - The Windows Power-Troubleshooter event shows sleep at 2026-12-18T01:31:22Z (07:01 IST) and wake at 08:57:26Z (14:27 IST).
  - The network was down at 07:01 just before the sleep, so the instrument-list and news-feed refresh failed.
  - watchdog.log: health check failed at 07:01:38 and recovered at 07:01:52. It failed again at 07:02:12, just before the sleep. After wake it failed twice at 14:27:30 and recovered at 14:27:40.
  - **No server restarts.**
- **5. Scalping practice:** 0 PRACTICE trades closed today (0 opened, 0 P1 alerts). P2 has been off since 15 Dec. These are NOT PROVEN practice trades.
- **6. Breeze:**
  - days_complete 175 (up from 171), first 2025-12-22, last 2026-12-04, 224 started, 338.8 MB.
  - calls_today 11. It is backfilling older dates; the last complete day has not moved.
  - Lead-lag: "No module named ml_pipeline.scalp_leadlag" (retired).
- **7. Disk:** C: 285 GB free of 476 GB. ml_server.log 7.9 MB. data/ 2.9 GB.

**Needs attention**
1. (High) The laptop was asleep from 07:01 to 14:27, so 5 h 17 min of the session was lost. This is the fifth short day.
   - Evidence: the Power-Troubleshooter event, the watchdog failures at 07:01–07:02, and the first row at 14:32:07.
   - Only 10 of 17 sessions are full, so the AE/AH forward looks keep slipping.
   - Suggested fix (owner, with approval): set the plugged-in sleep to "Never" with the lid-close action set to "Do nothing" on weekdays, or add a 09:00 weekday wake timer. Keep the laptop on power from 09:10 to 15:35.
2. (Medium) The Breeze last complete day is still 2026-12-04, but 11 calls were made today and 4 older days were completed.
   - Suggested fix: the main session checks why dates after 4 Dec are not being fetched (ordering or the token).
3. (Low) The Angel login retry storm after wake (18 errors in about 20 s) is harmless but noisy.
   - Suggested fix (later, with approval): add a back-off or a wait for the network after resume.
4. (Info) Step 6 of this task still calls the retired scalp_leadlag. Remove it from the task.

## 2026-12-21

**Verdict: PROBLEM.** Windows hibernated the laptop on 20 Dec at 21:42 because it overheated (critical thermal event), and it woke only at 15:01 today. The recording starts at 15:02, so about 29 of the 375 session minutes were recorded. This is the sixth short day (11, 14, 16, 17, 18, 21 Dec). The app itself ran normally after waking.

- **1. Server and dashboard** (checked at 16:12):
  - flow-status HTTP 200: rows_today 85,016, errors 0, gaps_10s_plus 0. Tick latency p50 −360 ms, p95 39 ms (negative means the PC clock is behind, see item 2 below).
  - stream/status HTTP 200: connected false (after market), reconnects 28, last_error null, raw_recorder dropped 0.
  - scalp/signal HTTP 200: decision NO_DATA (market closed).
  - scalp/ml-status HTTP 200: NOT_ENOUGH_TEST_SESSIONS. 18 sessions recorded, 10 full (21 Dec is not full).
  - :3000/scalping: HTTP 200.
- **2. Recording (data/flow_1s/2026-12-21.csv.gz, 85,016 rows, 4.8 MB):**
  - Rows (tokens): PE 33,648 (30), CE 33,102 (30), EQ 13,515 (10 ✓), VIX 1,714 (1 ✓), IDX 1,711 (1), FUT 1,326 (1).
  - First 15:02:12, last 15:30:59. **Missing 09:15–15:02 (5 h 47 min).**
  - IDX gaps ≥10 s after the start: none. The usual commute gap (≈14:20–14:40) fell inside the hibernation.
  - The official 1-minute index candles were back-filled after waking (375 saved at 15:30). The per-second order-book data cannot be recovered.
- **3. Evening build:**
  - "[2026-12-21 15:36:05] order-flow EOD: built ['2026-12-21'], model status NOT_ENOUGH_TEST_SESSIONS" ✓.
  - **flow_features/2026-12-21.pkl does not exist.** The log says "2026-12-21: 0 decision rows (0 labelled)" at 15:35:11. Decision rows run 09:20–15:00 and the recording began at 15:02, so there was nothing to build. This follows from the late start; no build error was logged.
  - Row count 0. The fv check (code FEATURE_VERSION is 5) and the NaN shares of s_hr15 and v_d60 are not applicable.
  - Model report (generated 2026-12-21T15:35:14): status NOT_ENOUGH_TEST_SESSIONS, "7 test sessions; first look after 10 test sessions.", test_sessions 7, latest_look null, pass false.
- **4. Errors (21 Dec, ml_server.log):**
  - 7× WARNING "No index candles returned: rate limited" (Angel HTTP 403), 15:02–15:25; candles were saved on later retries
  - 1× WARNING instrument list refresh failed (WinError 5, access denied replacing ScripMaster.json) at 15:02:06; a refresh succeeded at 15:02:21
  - 1× WARNING validate_candles dropped 1 bar (2026-12-18 15:35)
  - ERROR: 0. Traceback: 0. "Attempting Angel One login": 1 (successful).
  - watchdog.log: one failure at 20 Dec 21:42:30 (going into hibernation), recovered 21 Dec 15:01:40. **No server restarts.**
- **5. Scalping practice:** 0 PRACTICE trades opened or closed today (0 targets, 0 stops, 0 time exits, net Rs 0), 0 P1 alerts. The P1 window (09:30–15:00) was missed entirely. P2 has been off since 15 Dec. These are NOT PROVEN practice trades.
- **6. Breeze:**
  - days_complete 175 (unchanged), first 2025-12-22, last 2026-12-04, 224 started, 339.1 MB. calls_today 0.
  - Lead-lag: "No module named ml_pipeline.scalp_leadlag" (retired), so there is no usable-days count.
- **7. Disk:** C: 285 GB free of 476 GB. ml_server.log 8.0 MB. data/ 2.9 GB.

**Needs attention**
1. (High) The laptop is overheating and Windows is hibernating it.
   - Evidence: Kernel-Power event 88 "hibernated due to a critical thermal event" (limit 373 K, about 100 °C) on 11 Dec 07:26, 18 Dec 07:01 and 20 Dec 21:42. Each was followed by a short recording day.
   - Correction to the 18 Dec entry: that sleep was thermal too, so its suggested sleep-setting change would not have prevented it. Idle sleep is already off (0) on both mains and battery.
   - A separate cause: the 17 Dec short day followed a "Sleep Reason: Battery" event at 01:09. The 15 Dec 23:02 sleep was also Battery.
   - What makes it so hot is not known from the logs. A closed lid in a bag, blocked vents, dust or a fan fault are possibilities.
   - Suggested fix (owner): keep it on a hard, open surface and on the charger; do not put it in a bag while it is running (shut it down or hibernate it first); have the fan and vents checked. Until this is solved, do NOT set the lid-close action to "Do nothing", because that can make the heating worse. Check by 09:10 each trading day that the laptop is awake.
2. (Medium) The PC clock appears to be at least 0.36 s behind the exchange.
   - Evidence: tick latency p50 is −360 ms today, against +854 ms on 18 Dec. The Windows Time service is stopped (start type Manual).
   - Suggested fix (owner, outside market hours): Windows Settings > Time & language > Date & time > Sync now. The main session can then review whether the time service should start automatically.
3. (Medium) Breeze made 0 calls today and the last complete day is still 2026-12-04.
   - Suggested fix: the main session checks whether the download is meant to be running, and then the session token and date ordering.
4. (Low) The EOD line says "built ['2026-12-21']" although no file was written.
   - Suggested fix (later, with approval): list only days that produced a file.
5. (Info) Step 6 of this task still calls the retired scalp_leadlag. Remove it from the task.

## 2026-12-22

**Verdict: WARNING.** The app is healthy and the evening build worked, but only about 252 of the 375 session minutes were recorded. The laptop lid was closed until 10:34, the Wi-Fi was lost from 13:37 to 14:01, and the usual commute gap followed. This is the seventh short day (11, 14, 16, 17, 18, 21, 22 Dec).

- **1. Server and dashboard** (checked at 16:12; the server had been restarted at 15:46, after the market, so its live counters are reset to 0):
  - flow-status HTTP 200: rows_today 0, errors 0, gaps_10s_plus 0 (all since the restart; see check 2 for the real numbers from the file).
  - stream/status HTTP 200: connected false (after market), reconnects 0 since the restart, last_error null.
  - scalp/signal HTTP 200: decision NO_DATA (market closed).
  - scalp/ml-status HTTP 200: NOT_ENOUGH_TEST_SESSIONS. 19 sessions recorded, 10 full (22 Dec is not full), 16 trainable.
  - :3000/scalping: HTTP 200 in 1.3 s.
- **2. Recording (data/flow_1s/2026-12-22.csv.gz, 784,681 rows, 44.8 MB):**
  - Rows (tokens): PE 312,033 (30), CE 304,945 (30), EQ 126,151 (10 ✓), IDX 15,158 (1), VIX 14,744 (1 ✓), FUT 11,650 (1). No duplicate rows.
  - First 10:35:27, last 15:30:59. **Missing 09:15–10:35 (80 min).** Windows woke at 10:34:53 on lid-open and rows started 34 s later.
  - IDX gaps ≥10 s: 2, total 2,554 s:
    - 13:37:17 → 14:01:45 (1,468 s): **unexpected**. The laptop was awake but the Wi-Fi was lost.
    - 14:22:43 → 14:40:49 (1,086 s): expected (commute, lid closed 14:22:42–14:40:22).
- **3. Evening build:**
  - "[2026-12-22 15:36:08] order-flow EOD: built ['2026-12-21', '2026-12-22'], model status NOT_ENOUGH_TEST_SESSIONS" ✓. A second EOD line at 15:47:33 followed the restart.
  - flow_features/2026-12-22.pkl exists: 26,640 rows (25,440 labelled), fv 5 = FEATURE_VERSION 5 ✓. NaN share: s_hr15 0.15 %, v_d60 1.16 %.
  - Live engine parity OK; next-session models trained on 16 sessions.
  - Model report (generated 2026-12-22T15:46:55): status NOT_ENOUGH_TEST_SESSIONS, "7 test sessions; first look after 10 test sessions.", test_sessions 7, latest_look null, pass false.
- **4. Errors (22 Dec, ml_server.log to 16:12): 122 WARNING, 65 ERROR, 0 Traceback.** Most come from the 13:37–14:01 Wi-Fi loss.
  - 30× WARNING tick stream error (getaddrinfo failed), and 30× the matching ERROR
  - 28× ERROR live feed error (Angel historical candles, max retries)
  - 21× WARNING futures volume rate-limited (403)
  - 15× WARNING no index candles returned, rate-limited (403)
  - 6× WARNING for each failed news feed (RBI, Economic Times, Business Standard, Livemint, Moneycontrol, Google News)
  - 5× WARNING index candles still missing after 4 retries
  - "Attempting Angel One login": 5 (4 at 10:34–10:35 after waking, 1 at 15:50 after the restart). The last attempt of each group succeeded.
  - The app's own alerts STREAM_DOWN, NO_TICKS and RECORDING_STALLED fired at 13:39:22, about 2 min after the Wi-Fi loss.
  - watchdog.log: **the watchdog and server were started fresh at 15:46:40** (PID 25896, "restart #0"). No restart during market hours. The log does not say who or what restarted them.
- **5. Scalping practice:** 0 PRACTICE trades opened or closed today (0 targets, 0 stops, 0 time exits, net Rs 0). 11 P1 movement alerts were logged; P1 only alerts and does not trade. P2 has been off since 15 Dec. These are NOT PROVEN practice trades.
- **6. Breeze:**
  - days_complete 178 (up from 175), first 2025-12-17, last 2026-12-04, 227 started, 342.3 MB. calls_today 1,727 of 4,800.
  - Two download jobs were running at 16:12: breeze_history extend and zero_dte_step0.download_0dte.
  - Lead-lag: "No module named ml_pipeline.scalp_leadlag" (retired), so there is no usable-days count.
- **7. Disk:** C: 285 GB free of 476 GB. ml_server.log 8.1 MB. data/ 3.1 GB.

**Needs attention**
1. (High) The lid was closed until 10:34, so the first 80 min were lost and the day does not count as full.
   - Evidence: Kernel-Power 506 (Lid) at 21 Dec 23:07 and 507 (Lid) at 22 Dec 10:34:53. The autostart task runs from 08:55 but has WakeToRun = False, so it cannot wake the laptop.
   - Full sessions are stuck at 10 and the newest is 15 Dec, so the AE/AH forward looks keep slipping.
   - Suggested fix (owner): open the lid by 09:10 on trading days, on the charger and a hard surface. Do not set lid-close to "Do nothing" while the overheating from 20 Dec is unsolved.
2. (Medium) The Wi-Fi was lost from 13:37 to 13:57, then dropped three more times by 13:59; rows resumed at 14:01:45.
   - Evidence: WLAN log "disconnected by the driver" at 13:37:26, then "no connectable Access Point was visible" at 13:37:38. The cause (router or hotspot off, or out of range) is not known.
   - Suggested fix (owner): check the router or hotspot at that time, and keep a phone hotspot saved as a second network.
3. (Medium) The Breeze last complete day is still 2026-12-04, although 1,727 calls were made today; the completed days are older ones.
   - Suggested fix: the main session checks why dates after 4 Dec are not completing.
4. (Low) The EOD line again lists 2026-12-21 as built, though it has 0 decision rows and no file, so it is retried on every run.
   - Suggested fix (later, with approval): list only days that produced a file and mark empty days as done.
5. (Info) PC clock: better than on 21 Dec. Index tick latency p50 is +54 ms (it was −360 ms), after a +1.05 s correction at 21:24 on 21 Dec. Futures are still slightly negative (p50 −98 ms) and the Windows Time service is still stopped, so it can drift again.
6. (Info) Step 6 of this task still calls the retired scalp_leadlag. Remove it from the task.
