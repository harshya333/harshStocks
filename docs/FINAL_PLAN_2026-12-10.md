# FINAL PLAN — expected improvements and what makes the app production-ready (10 Dec 2026, evening)

This replaces `IMPROVEMENT_PLAN_2026-12-10.md` (v2) as the plan to follow; v2 stays as the detailed evidence for the
accuracy odds. Written under Option B (no new experiments) and the zero-cost rule. Everything below was measured today
after the close, read-only, or comes from a named source; nothing was changed in the app. Items marked **Owner** need
the owner; items marked **Yes** need the owner's yes before I code them.

## ★ Version 2 of this plan (10 Dec, about 18:30): deeper research on the one live candidate

Read this section first; sections 0–7 below (production readiness) still stand. Method: read-only re-analysis of
Part AC's nine development sessions with Part AC's own code (leave-one-session-out LightGBM, its pre-registered
pipeline settings: detector `RV_HIGH`, |p − 0.5| ≥ 0.05, one trade per 300 s, real Part Z bid/ask nets). Nothing was
tuned. Scripts: scratchpad `power/ae_stress.py`, `power/ae_drift.py`. Also see `DATA_MODEL_AUDIT_2026-12-10.md`.

### V1. The development money result holds up under every check I could make

| Check | Result |
|---|---|
| Mean net per unit, 52 trades, 8 sessions | +₹3.63 (old STT) → **+₹3.54 at 0.15 % STT**; +₹3.34 with ₹0.20 extra spread |
| Shuffle test: model's predictions shuffled within each day, 2,000 times | Shuffled mean −₹1.21, 95th percentile +₹1.29; **p = 0.0015** (about 0.03 after allowing for the ~17 descriptions tried in Part AC) |
| Random side on the same 52 moments | −₹1.05; p = 0.001 |
| "Always buy CE in a rising market"? | No. Always-CE on the same moments +₹0.76. The model chose CE only 46 % of the time. Its CE picks made +₹8.45 vs −₹0.11 for CE at other detector moments the same day; its PE picks −₹0.51 vs −₹1.88 |
| One day doing all the work? | Dropping any one session leaves +₹2.38 to +₹4.31; 5 of 8 sessions positive. Expiry day (1 Dec, 8 trades) +₹10.46; other days +₹2.29 |
| Where the money comes from | Moves that turned out clean: +₹15.13 (15 trades). The rest: −₹1.15 (37 trades), i.e. small losses when no move follows, big wins when one does |
| Trades per day; spread of results | 6.5 a day; SD ₹14.1 per trade |

Caveats that stay: 8 development sessions only; the model was the best of about 17 descriptions; the first two
forward sessions are poor (accuracy 0.327 on 153 rows; pipeline 8 trades −₹6.49).

### V2. The registered Part AE test will probably fail even if this edge is real

Part AE's verdict needs accuracy ≥ 0.58 on *all clean rows* (hindsight-selected moments), both halves ≥ 0.55,
bootstrap > 0.52, *and* pipeline net > 0. After 10 Dec's 0.25 on 120 rows, the chance of passing the accuracy rules
dropped sharply (simulation, 20,000 runs, observed sessions included):

| True accuracy | Look 10 (was, in v2) | Look 10 now | Look 20 now |
|---|---|---|---|
| 0.55 | 0.12 | 0.02 | 0.00 |
| 0.59 (development level) | 0.52 | **0.14** | **0.17** |
| 0.62 | 0.74 | 0.43 | 0.65 |

The pipeline-money rule alone, if the development edge is real, would pass with 0.93 (look 10) / 1.00 (look 20),
and with 0.67 / 0.92 at half the edge. But it is lenient: with no edge it still passes 0.22–0.30, which is why it
cannot be the whole test.

### V3. The fix: a money-first companion test (needs the owner's yes; explained, not started)

**What:** keep Part AE exactly as registered. Add a separately pre-registered "AE-money" reading of the same frozen
model (no retraining, no setting changes): primary = mean net per unit of the pipeline trades at **0.15 % STT** on
**new sessions from the day after registration** (9–10 Dec excluded because they have been seen), PASS if the session
bootstrap 2.5 % point > 0 with ≥ 100 trades; looks at 10, 20 and 30 sessions.

**Why it is genuinely different and fair:** it measures the actual goal (money on the moments the live detector
trades), not accuracy on hindsight moments. Simulated with the development trades:

| True edge per unit | P(PASS) 10 sessions | 20 sessions | 30 sessions |
|---|---|---|---|
| +₹3.54 (development level) | 0.71 | **0.95** | 0.99 |
| +₹1.77 (half) | 0.33 | 0.54 | 0.72 |
| 0 (no edge) | 0.02 | 0.02 | 0.02 |

It only *watches*; there are still no live BUY signals. A PASS leads to Part AO and the Level 2 gates below.
**Cost:** zero; about 2 hours of code and tests. **Risk:** another test on the same model (one more look);
stated in advance and kept separate from AE's verdict.

### V4. Outside research that supports this direction

- Muravyev (Journal of Finance 2016): past option order imbalances predict option returns better than any other
  common predictor (dealers' inventory risk).
- Kang, Kang & Lee (Journal of Futures Markets 2022): index option order imbalance in the first 10 minutes predicts the
  rest-of-day index return, profitable after costs (KOSPI 200).
- Our own data already showed the opening is where skill sits (leave-one-session-out AUC 0.64 vs 0.50 after 09:45),
  and Part AE's inputs are option-chain flow, skew and OI.
- A later candidate, **only after AE / AE-money are final**: opening 10-minute option order imbalance → rest-of-day
  ATM CE/PE on Breeze development days (trades signed with the tick rule), validated once on Reserve-A. It is new
  (Part AK used index price trend, not option flow). It is not proposed for now (Option B).

### V5. Final plan, version 2 (in order)

| # | When | Action | Needs | Expected improvement |
|---|---|---|---|---|
| 1 | Now | Owner switches O1–O6 (token, on by 09:10, hotspot, clock, antivirus time, repo private) | Owner | Coverage 0.90 → ≥ 0.98; about 20 usable sessions a month; BC-2 runs in about 8 token days |
| 2 | Weekend 12–13 Dec | E1 cost fix (0.15 % STT, dated rates) + E6 preflight | Yes | Costs exact (₹6.4 a trade); practice shown at about −₹82 |
| 3 | Weekend | **AE-money pre-registration + scorer** (V3), before 14 Dec's session | Yes | A fair verdict on the only candidate: 0.95 chance of a PASS by about 12 Jan (20 sessions from 14 Dec) *if* the development edge is real, 0.02 if there is none |
| 4 | 14–24 Dec | E2–E5, E7–E10: alerts, restart labels, production dashboard, backups + restore test, known-answer controls, runbook, panel + scoreboard | Yes | Level 1 production reliability (section 3 below) |
| 5 | ~22 Dec | AE look 10 (probably CONTINUE or FAIL on accuracy; see V2) | — | — |
| 6 | ~28 Dec (10 new sessions) / ~12 Jan (20) / ~25 Jan (30) | AE-money looks | — | PASS → Part AO profit check → 20 paper sessions → manual-order pilot of 1 lot (Level 2) |
| 7 | Early–late Jan | AE look 20, AH, BC-2 final → `CONSOLIDATED_ASSESSMENT.md` | — | One honest summary |
| 8 | After that | If AE-money FAILS: the opening option-imbalance study (V4), or the owner's scope question (buy-only vs defined-risk selling) | Owner | — |

### V6. Expected improvements, version 2

| Measure | Today | Expected | When | Confidence |
|---|---|---|---|---|
| Cost accuracy | ₹6.4 a trade understated | Exact | 13 Dec | High |
| Usable sessions | about 18 a month | about 20 a month | From 11 Dec | High if owner switches are done |
| Chance of a fair verdict on the best candidate | Part AE only: 0.14–0.17 even if the edge is real | With AE-money: **0.95 if real**, 0.54 at half the edge, 0.02 if none | ~12 Jan (20 sessions) | Medium (development estimate) |
| Expected money if AE-money passes (paper, 1 lot) | — | Development level +₹3.5 a unit × 65 ≈ +₹230 a trade before slippage beyond the quote, about 6.5 trades a day. Assume half or less for planning (≈ +₹100 a trade) until forward data says otherwise | After the pass + 20 paper sessions | Low–medium |
| Reliability | Coverage 0.90, alerts none, restarts unlabelled | Level 1 (section 3) | ~24 Dec | High |
| Direction accuracy on hindsight rows | 0.59 dev, 0.33 forward (2 days) | Not the target any more; money on detector moments is | — | — |

## 0. The answer in six lines

1. **Accuracy:** nothing in this plan can honestly raise direction accuracy. Only the running forward tests can show
   whether an edge exists (Part AE: fair chance only if its 0.59 is real; Part AH: about 1 %). This is unchanged from v2.
2. **New bug found today:** the app still charges STT at 0.10 % on the sell premium. Since 1 April 2026 the rate is
   0.15 %. At today's ATM premium (median ₹199), that understates the cost of each 1-lot trade by about ₹6.4 (about 9 %).
   With the correct rate, the 64 practice trades go from **+₹326 to about −₹82**.
3. **Production-ready can honestly mean one thing today:** a reliable, unattended **decision-support and paper-trading**
   app that records every session, shows only true numbers and warns when something breaks. That is reachable in about
   two weeks at zero cost.
4. **Real-money production** (live orders) is a second level. It opens only after a strategy passes the forward test,
   the profit check and a paper period, all at the correct costs. Today no strategy qualifies.
5. Even then, the safest and free first step is **manual orders**: the app shows the trade, the owner places it in the
   broker app. API orders need a registered static IP since 1 April 2026, and a static IP costs money.
6. The work is listed with a baseline measured today and a target, so each improvement can be checked (section 3).

## 1. What "production-ready" means for this app

| Level | What it is | Can it be reached now? |
|---|---|---|
| **1. Decision support and paper trading** | Starts by itself and records every session. Survives crashes and tells the owner within minutes if anything stops. Shows true prices and costs. Keeps the data safe off the laptop. Tested before every change | **Yes.** About 2 weeks, zero cost (section 4) |
| **2. Real money, manual orders** | Level 1, plus a validated rule, an order ticket on the page, risk limits, and a trade journal compared with the broker's contract notes | Only after the gates in section 5 are passed |
| **3. Real money, automatic API orders** | Level 2, plus broker and SEBI algo rules (static IP, order-rate limit, limit orders only), a kill switch and position reconciliation | Only after Level 2 has run profitably. Needs a paid static IP (owner's decision then) |

## 2. What today's audit found

### Already good (evidence)

| Check | Result today |
|---|---|
| Unit tests | **271 pass** (226 on 10 Dec morning plus the review's and today's additions); `tsc --noEmit` clean |
| Database | `PRAGMA quick_check` = ok (880 MB, WAL mode); 68 paper trades, 130,820 index candles |
| Server crashes in market hours | **0 since 1 Dec** (8 trading days). There were 17 on 25–26 Nov, during setup |
| Recorder data | 0 duplicate rows, 0 % crossed quotes, ATM CE/PE quoted within 10 s on 99.5–100 % of seconds |
| Index feed latency, 10 Dec | median 23 ms, 99th percentile 971 ms |
| Index freeze at 15:15 | Seen on 5 days up to 4 Dec, none since 7 Dec (longest unchanged 2–3 s); the page guard marks it NOT LIVE if it returns |
| Backup | Runs after every close; verified copies (size + SHA-256); pushed to the `data-backup` branch, last push 10 Dec 15:41 |
| Auto-start | Startup-folder file plus task `NIFTY-Trading-Stack-AutoStart` (log on, 09:00 daily, wake); last run 10 Dec 09:00, result 0 |
| Sleep | Sleep timer is Never on both charger and battery (checked today) |
| Review fixes (owner's second session, 10 Dec) | Option pricing about 11× faster, bad evening candle bars fixed, Angel retry for 5-min candles |

### Problems found (new today unless marked)

| # | Problem | Evidence | Effect | Fix |
|---|---|---|---|---|
| P1 | **STT at the old rate.** `scalp_engine.charges`, `orderflow_features.charges_per_unit` (used by Part AH and the Trade Gate), `scalp_exit_study` and the page (`src/components/scalping/ui.tsx`) use 0.10 %. ATC's `paper_tracker.py` uses 0.0625 % (the rate before Oct 2024) | NSE circular FATAX/73524 (31 Mar 2026): options sale STT 0.10 % → 0.15 % of premium from 1 Apr 2026 | Cost understated by about ₹6.4 a 1-lot trade (₹0.10 a unit at ₹199 premium; 9 % of the ₹71 median cost). Practice net +₹326 → about −₹82. Breeze development days (May–Aug 2026) were after 1 Apr, so research nets understated losses by about ₹0.05–0.10 a unit. **No verdict changes**: every failed test only gets worse. Part BC's warning-ON 20-min figure (+₹0.15) shrinks to about +₹0.05–0.10 | **Yes:** one charges module with a dated rate table, used everywhere; tests. Running tests stay as registered, but an amendment written before look 10 says a PASS must also hold at 0.15 %. ATC is not touched: reported to the owner only |
| P2 | **Raw message recorder not backed up** | `data_backup.SOURCES` lists only `flow_1s` and `live_shadow`; `data/flow_raw` starts 11 Dec | The new "own data" would exist only on the laptop | **Yes:** add `flow_raw` to the folder backup (too large for GitHub) |
| P3 | **Off-laptop backup will hit GitHub's size advice** | Backup repo 955 MB; `flow_1s` adds 52–62 MB a trading day; GitHub "strongly recommends" under 5 GB | About 70–75 trading days left (around late March 2027) before that limit, sooner with more data | **Owner + Yes:** keep `flow_1s` on GitHub for now; put `flow_raw` and full DB copies on OneDrive / an external drive; monthly restore test |
| P4 | **GitHub repo visibility unclear** | `CLAUDE.md` calls `harshya333/optionscorrectworking2` "the old public GitHub repo" whose history holds old credentials. `ARCHITECTURE.md` says it is private. The daily backup pushes data and paper trades to it | If it is public, the recordings and paper records are public, and the old credentials in its history are exposed | **Owner** (2 minutes): confirm on GitHub that it is Private, and that the old Angel/Breeze credentials in its history were changed |
| P5 | **Restarts are not labelled planned or unplanned** | All 6 server stops since 1 Dec have exit code 4294967295 (−1). That code is what a stop command (`Stop-Process`) gives, and 15:36 matches the other session's scheduled restart. The health check still reported them as deaths | False alarms now, and a real crash would look the same | **Yes:** planned restarts write a reason file; the watchdog logs PLANNED / UNPLANNED |
| P6 | **No alert during market hours** | Problems are found by the 16:12 health check, after the close (e.g. 9 Dec's 620 s sleep) | A stopped recorder can go unseen for hours | **Yes:** watchdog checks recorder and stream every 30 s, 09:15–15:30; Windows notification + sound on a gap over 60 s (free, local) |
| P7 | **Dashboard runs the development server, and nothing restarts it** | `start_stack.ps1` runs `npm run dev`; the watchdog only guards the ML server. `/api/scalp/signal` 0.65–1.56 s through Next vs 0.49–0.70 s direct (before the review's speed-up). `npm start` uses Linux-style `NODE_ENV=production …`, which does not run on Windows. `next.config.ts` has `ignoreBuildErrors: true` although `tsc` is clean | Slower page; a crashed dashboard stays down until the next log-on or 09:00 | **Yes** (weekend): production build, a Windows-safe start, watchdog also restarts the dashboard, type errors fail the build |
| P8 | **Antivirus full scans can run in market hours** | Seqrite daily scans are set for 21:00 with "run when available": both ran at **11:37 today** | No gap today, but 1 Dec showed background load causing 14–34 s recording gaps | **Owner:** move the scan time to about 16:30 (keep scanning on) |
| P9 | **Evening files are written in place** | Health log 10 Dec: a stop during the 15:35 build could leave a half-written feature file | Rare, but corrupts a session silently | **Yes:** write to a temp file, then rename |
| P10 | Known, carried over | Clock service stopped (offset −3.9 to +1.1 s); commute gap 24–31 min on most days; late starts on 3 of 12 days | Coverage: mean 0.90 of the session (1–10 Dec); only 2 of 12 days ≥ 0.99 | **Owner** (section 4, week 0) |

## 3. Expected improvements — measured baseline and target

| Measure | Baseline (measured today) | Target | Main action | Confidence |
|---|---|---|---|---|
| Cost accuracy | STT 0.10 %; cost understated about ₹6.4 a trade (9 %) | Correct dated rates in one place | P1 | High |
| Practice P&L shown | +₹326 on 64 trades | Shown at true cost (about −₹82 on the same trades) | P1 | High (arithmetic) |
| Session coverage (09:15–15:30) | Mean 0.90 (1–10 Dec); 2 of 12 days ≥ 0.99 | ≥ 0.98 on at least 9 of 10 days | Hotspot, on by 09:10, charger | High if the owner does it |
| Late starts | 3 of 12 days | 0 | On and online by 09:10 | High |
| Time to notice a stopped recorder | Hours (16:12 check) | Under 2 minutes | P6 | High |
| Unlabelled restarts | 6 of 6 since 1 Dec | 0 | P5 | High |
| Unplanned restarts in market hours | 0 since 1 Dec | Stay 0 | Preflight tests before any restart | Medium–high |
| Dashboard extra delay per request | 0.2–0.9 s from the dev server | Under 0.1 s (to be measured after the switch) | P7 | Medium |
| `/scalp/signal` time | 0.43–1.0 s before the review fix; option board 11× faster after | Measure live on 11 Dec; target under 0.15 s | Already fixed; verify | Medium |
| Clock offset | −3.9 to +1.1 s; service stopped | Under 0.1 s | W32Time | High |
| Irreplaceable data off the laptop | `flow_1s` yes; `flow_raw` no; restore never tested | All of it, restore tested monthly | P2, P3 | High |
| Antivirus scans in market hours | 1 (today 11:37) | 0 | P8 | High |
| Tests | 271 pass, tsc clean | Plus known-answer controls; tests and tsc run before every restart | Section 4 | High |
| **Direction accuracy** | Best candidate 0.59 (development), break-even about 0.59 | **No credible increase from this plan.** Decided by AE / AH looks (~22 Dec, early Jan) | — | — |
| Range-warning loss reduction (if anyone trades) | ₹0.51–1.55 a unit less loss than outside the warning (development, old STT) | Re-checked by BC-2 on new days | Breeze token daily | Medium |

## 4. The final plan, week by week

### Week 0 — now, owner only (about 20 minutes once, then about 1 minute a day; zero cost)

| # | Owner action | Why |
|---|---|---|
| O1 | Refresh the ICICI Breeze session token in `.env` each weekday | BC-2 needs 100 extension days; about 13 days per token day, so about 8 token days |
| O2 | Laptop on, charger in and online by 09:10; phone hotspot on during the commute | Coverage 0.90 → 0.98; no missed openings |
| O3 | Start the clock service (Administrator PowerShell): `Set-Service W32Time -StartupType Automatic`, `Start-Service W32Time`, `w32tm /resync` | Offset under 0.1 s |
| O4 | Seqrite: move the scheduled scans to about 16:30 | No full scan during market hours |
| O5 | GitHub: confirm the repo is **Private** and that the old credentials in its history were changed | P4 |
| O6 | (Optional) If you already own a pen drive or external disk, plug it in after the close once a week | Second off-laptop copy for `flow_raw` |

### Week 1 — weekend 12–13 Dec and after the close (my work, about 14–18 hours; **one yes for the package**)

| # | Work | Effort | Done when |
|---|---|---|---|
| E1 | One charges module with dated STT rates (0.0625 % before 1 Oct 2024, 0.10 % to 31 Mar 2026, 0.15 % from 1 Apr 2026); used by the engine, the research ledger and the page; amendment for AE/AH written before look 10. Past practice rows keep their stored numbers; the page shows the corrected total next to them | 2–3 h | Tests check each rate period; the page cost matches a hand calculation |
| E2 | Restart reasons + live alert (watchdog: PLANNED/UNPLANNED; recorder or stream gap > 60 s → Windows notification + sound) | 2–3 h | A test stop shows the alert within 2 min |
| E3 | Dashboard production mode, watched by the watchdog; Windows-safe start; type errors fail the build | 2 h | `/scalping` 200 after a build; extra delay measured |
| E4 | Backups: add `flow_raw`; monthly restore test (restore one day to a temp folder and compare hashes) | 2 h | Restore test passes |
| E5 | Evening files written to a temp file, then renamed | 1 h | Test kills a write mid-way; no half file remains |
| E6 | Preflight before any restart: the 271 tests + `tsc`; no restart if either fails or it is 09:15–15:30 | 1 h | Script refuses in market hours and on a failing test |
| E7 | Known-answer controls for the AE/AH verdict rules (a coin flip must fail, a look-ahead signal must pass, an always-long signal in a rising market must not count) | 2 h | All three behave as expected |
| E8 | `docs/RUNBOOK.md`: daily checklist and what to do when the alert fires, Angel login fails, the token expires or the laptop restarts | 1 h | One page the owner can follow |
| E9 | Market-condition panel + scoreboard (v2 Phase 2) | 4–6 h | Panel shows warning ON/OFF, size, cost meter, NO TRADE default; scoreboard shows AE/AH/BC-2 progress |
| E10 | Remove the retired lead-lag step from the health task | 10 min | Next health log has no "could not run" |

Order: E1 first (it changes the numbers people read), then E6 (protects every later restart), then E2–E5, E7, E3 at
the weekend, E9 last. Rules: no restart 09:15–15:30; AE, AH, BC-2, ATC, the recorder logic and the reserved Breeze
days stay untouched; each item lands with tests.

### Week 2 — 14–22 Dec: run it and prove it

- Every day: alert silent unless something stops; coverage, restarts and offset read from the 16:12 health log.
- 21 Dec: first monthly restore test.
- ~22 Dec: AE / AH look 10 (with the correct-cost line). BC-2 runs once 100 extension days exist.
- **Level 1 is reached** when 5 trading days in a row show coverage ≥ 0.98, 0 unplanned restarts, clock under
  0.1 s, alert tested, restore tested, the page at true cost and all tests passing.

### Decision points (unchanged rules)

| When | Event | Then |
|---|---|---|
| ~22 Dec | AE / AH look 10 | AE PASS at both cost rates → Part AO profit check. Otherwise continue to look 20 |
| When BC-2 has 100 days | BC-2 verdict | GO → the owner decides on paper practice in warning-ON times. NO GO → the warning stays a "when to wait" panel |
| Early Jan | AE / AH look 20 | Both final → `CONSOLIDATED_ASSESSMENT.md` |
| After that, if nothing passed | — | The app's honest product: market-condition panel, NO TRADE default, capped paper practice, a reliable recorder. Direction research resumes only with genuinely new data (e.g. about 20 sessions of the raw recorder) |

## 5. Before any real money (Levels 2 and 3)

### Gates (all at the 0.15 % STT rate)

1. A forward-test PASS (AE or a later pre-registered candidate) at both cost rates.
2. Part AO profit check PASS on real ATM CE/PE premiums.
3. At least 20 new sessions of that exact rule in paper on this app: net > 0 after full costs, and the bootstrap
   lower bound above 0.
4. Level 1 held for those 20 sessions (coverage, alerts, no unplanned restarts).
5. The owner approves the capital, the lot size and the loss limits in writing (in `NEXT_ACTIONS.md`).

### Level 2: manual orders (free; recommended first step)

- The page shows an order ticket (strike, side, limit price, target, stop, time exit); the owner places it in the
  Angel app. No API orders, so no static IP and no algo registration are needed.
- Limits shown and enforced on the page: at most 5 trades a day (halves the cost drag versus 10; v2 replay), 1 lot
  to start, a daily loss limit set by the owner, no new trades after 15:00.
- Journal: each real fill is entered and compared with the paper fill; contract notes are checked weekly against the
  app's cost model.
- Pilot: 1 lot, 20 trades. Stop if real slippage is worse than paper by more than the expected edge.

### Level 3: automatic API orders (later; has costs)

| Requirement | Detail | Source |
|---|---|---|
| Static IP | Angel accepts API orders only from a registered static IP from 1 Apr 2026; data APIs do not need it. A home connection or hotspot normally has no static IP, so this means a paid static IP or a server | Angel One notice; SmartAPI forum |
| Order rate | SEBI threshold 10 orders a second per segment (Angel caps 9 a second). This app needs about 2 orders a trade, far below it, so no algo registration should be needed | SEBI 4 Feb 2025 framework; broker notes |
| Order types | Angel says market and IOC orders are not allowed for algos: use limit orders | Angel One notice |
| Safety | Kill switch (one click closes all and blocks new orders); position check against the broker every few seconds, with an alert on any mismatch; unique order tags so retries never double an order; the 5-trade and loss limits checked before every order | Standard practice; SEBI framework requires broker-side controls |

## 6. Not to do

| Idea | Why not |
|---|---|
| Live orders before the gates | No validated edge; paper practice is negative at the correct cost |
| Paid data, extra depth, a static IP now | Zero-cost rule; no evidence they create an edge (similar-apps research) |
| Another direction model on old data | 30+ failures; more tries only produce lucky passes |
| Changing AE / AH / BC-2 rules or rewriting their scoring | Would invalidate them; only a pre-written amendment that is *stricter* (correct cost) |
| Editing ATC's cost rate | ATC is off-limits; the 0.0625 % finding is reported to the owner |

## 7. Not verified yet

- The real size of `flow_raw` per day (it starts 11 Dec).
- `/scalp/signal` timing in market hours after the review's speed-up (measure 11 Dec).
- Whether the GitHub repo is private (owner check, P4).
- The lid-close power setting (not readable without opening power options).
- Whether 11:37's antivirus scan slowed the recorder (no gap over 10 s was seen; the latency tail was 971 ms).

## Sources

- NSE circular FATAX/73524, STT rates from 1 Apr 2026: https://nsearchives.nseindia.com/content/circulars/FATAX73524.pdf
- NSE STT table: https://www.nseindia.com/static/products-services/equity-derivatives-securities-transaction-tax
- Zerodha bulletin, STT revision from 1 Apr 2026: https://zerodha.com/marketintel/bulletin/445377/revision-in-stt-securities-transaction-tax-from-1st-april-2026
- NSE transaction charges revision (Mar 2026, total outflow unchanged): https://nsearchives.nseindia.com/content/circulars/FA73061.pdf
- NIFTY lot size 65 from the Jan 2026 series: https://hdfcsky.com/news/nse-revises-market-lot-sizes-for-major-index-derivatives-effective-january-2026
- Angel One, SmartAPI changes from 1 Apr 2026 (static IP for orders): https://www.angelone.in/news/market-updates/what-s-changing-in-angel-one-s-smartapi-access-from-april-1-2026
- SmartAPI forum, SEBI compliance updates: https://smartapi.angelone.in/smartapi/forum/post/18838
- Fyers, SEBI retail algo rules from 1 Apr 2026: https://support.fyers.in/portal/en/kb/articles/what-are-the-new-sebi-rules-for-retail-algo-trading-from-april-01-2026
- GitHub, repository size guidance: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github
- Earlier evidence: `IMPROVEMENT_PLAN_2026-12-10.md` (accuracy odds), `SIMILAR_APPS_RESEARCH_2026-12-10.md` (peers),
  `REVIEW_2026-12-10.md` (owner's second session; read only)
