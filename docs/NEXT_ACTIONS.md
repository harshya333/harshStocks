# NEXT_ACTIONS.md — prioritised plan

Last updated: 10 Dec 2026, 03:25. Ranked by importance to the objective (validated ATM CE/PE direction), expected
benefit, evidence, cost and risk. "Owner" marks the items that need the owner's yes.



## Update 16 Dec 2026, 19:30 — after cycle 7 (30-min direction search)
1. C1 (IV-residual, 30 min) FAILED on dev data: direction 0.451, −₹2.38 / unit. Closed, no variant.
2. Direction skill at 20–60 min is still unmeasured above 0.50 for any rule; a new candidate needs a new market reason,
   written down first (no re-tuning of C1).
3. Check the D2 real-fill gap (≈ ₹0.75 / unit worse than the model on 11 trades) on more recorder trades.
4. Items 4–6 of the 18:40 update stand.

## Update 23 Dec 2026, 02:06 — after cycle 16 (scheduled, one lead)
1. No new candidate. Nothing registered or activated.
2. Best open lead is still the frozen MR-1 rule: finish the short exam download (needs a fresh Breeze token after 15:45),
   then `move_reversal exam` once in the main session. Never re-tune it.
3. BC-2: 44 of 100 extension days complete (cycle 15's 37 was a miscount).
4. AJ-T: 0 of 200 full history days, and the short exam download does not add any (it saves windows in
   `data/breeze_exam`). **Main session:** decide whether AJ-T stays; if it does, first write down that the MR-1 exam has
   opened parts of some of its validation days.

## Update 22 Dec 2026, 19:34 — after cycle 15 (scheduled, one lead)
1. No new candidate. Nothing registered or activated.
2. Best open lead is still the locked fade rule: 0DTE-R2 needs the missing expiry days 19 May – 7 Jul 2026, then runs once.
   **Main session:** next `fade_download run` after 15:45 with a fresh Breeze token.
3. AJ-T 0 of 47 complete history days (needs 200); BC-2 37 of 100. The download works again (daily cap reached 22 Dec).
4. **Main session, before any fade exam on older normal days:** `fade_download` saves its days in the same extension
   folders that are BC-2's protected validation set. State in the pre-registration that both tests share those days.
5. An NSE circular (SURV77779, search summary only, not read) reportedly removes the 15-min cure period for position-limit
   snapshots after 14:45 from 7 Dec 2026. Possible regime break for late-afternoon data; UNVERIFIED.

## Update 22 Dec 2026, 14:43 — after cycle 14 (scheduled, one lead, market hours)
1. No new candidate (both angles duplicate R9 / order-flow work). Nothing registered or activated.
2. AJ-T still 0 of 47 complete history days; BC-2 still 34 of 100; extension download has logged nothing since the
   18 Dec DNS failure. **Main session: check the download** (repeat of cycle 13 item 2).

## Update 21 Dec 2026, 19:49 — after cycle 13 (scheduled, one lead)
1. No new candidate: three of four angles repeat refused ideas; the new one (heavy-stock results in market hours) has no
   evidence and no release-time data. Nothing registered or activated.
2. AJ-T waits (0 of 47 complete history days; needs 200). BC-2 waits (34 of 100). The extension log's last entry is a
   DNS failure on 18 Dec 16:20, and the 21 Dec health log shows 0 Breeze calls. **Main session: check the download**;
   both tests depend on it.
3. Main session: the scheduled task text still asks for five subagents, against the owner's 17 Dec instruction. Ask the
   owner whether to update it (not changed by this run).

## Update 21 Dec 2026, 15:06 — after cycle 12 (scheduled, one lead, market hours)
1. No new candidate: all five angles searched repeat ideas already refused or logged. Nothing registered or activated.
2. AJ-T still waits (0 of 47 complete 2024–25 history days; needs 200). BC-2 waits (34 of 100 extension days).
3. Forward tests AE / AH / BE unchanged. The search keeps returning known ideas: new data, not more searching, is the
   bottleneck.

## Update 18 Dec 2026, 19:06 — after cycle 11 (scheduled, one lead)
1. No new candidate: intraday option-return momentum is a straddle / size effect and too small (≤ ₹0.68 vs ₹1.48 / unit).
2. AJ-T still waits (0 of 47 complete 2024–25 history days). Forward tests AE / AH / BE unchanged.

## Update 18 Dec 2026, 14:35 — after cycle 10 (scheduled, one lead, market hours)
1. No new candidate: the intraday gamma / cheap-premium angle has no supporting evidence (NIFTY's seller premium is
   overnight; intraday ≈ fair = R9). Nothing registered or activated.
2. AJ-T still waits (0 of 51 complete 2024–25 history days). Forward tests AE / AH / BE unchanged; looks ≈ 22–24 Dec.

## Update 17 Dec 2026, 16:08 — after cycle 9 (scheduled)
1. No new candidate: A1's clock-tick (H9a) and strike-switch (H9b) ideas closed at the descriptive check; nothing
   registered or activated.
2. AJ-T still waits (0 of 47 complete 2024–25 history days). Forward tests AE / AH / BE unchanged.
3. Next cycle: A1 continues the search; angles refused so far are in its cycle 3–9 reports.

## Update 16 Dec 2026, 20:03 — after cycle 8 (scheduled)
1. No new candidate: A1's IV-shock idea (H8) closed at its descriptive check; nothing registered or activated.
2. AJ-T still waits (0 complete 2024–25 history days). Forward tests AE / AH / BE unchanged; looks ≈ 22–24 Dec.
3. Next cycle 02:02: A1 continues the worldwide search; angles already refused are listed in its cycle 3–8 reports.

## Update 16 Dec 2026, 18:40 — after cycle 6 (strike × hold comparison)
1. Nothing to activate: no strike or hold variation shows positive net expectancy (STRUCT-L1, A4 reviewed).
2. Keep ATM as the default strike; strike choice is not a lever (≤ 1.6 accuracy points).
3. The open question is direction skill on the premium (needed: ≈ 0.55 at 20–60 min after costs; measured 0.50–0.52).
   Any new direction work targets 20–60 min holds, ATM, pre-registered, dev data first.
4. Owner (outside the laptop): the Wi-Fi network disappears every weekday ≈ 14:25 for 20–30 min (10/14/15/16 Dec);
   recording stops then.
5. Forward tests AE / AH / BE continue unchanged; looks ≈ 22–24 Dec. AJ-T waits for ≥ 200 history days.
6. 0-DTE parked (no validation data); HP-15 closed.

## Update 16 Dec 2026, 12:00 — for the agent team (next cycle after 15:45)
Run once each, outside 09:00–15:45, code already committed:
1. 0-DTE Step 0 (a9a45ab):
   `PYTHONPATH="ml_env/Lib/site-packages;." nice -n 10 python -m ml_pipeline.research.zero_dte_step0.step0 2026-12-01 2026-12-08 2026-12-15`
2. HP-15 Step 0 (cddafdc; A4 gate G1–G4):
   `PYTHONPATH="ml_env/Lib/site-packages;." nice -n 10 python -m ml_pipeline.research.hp15_step0.step0`

After each run: A4 re-derives the key numbers; record the outcome in AGENT_REVIEWS and EXPERIMENT_REGISTRY.
- FAIL: close the idea.
- PASS: register validation text only (no app change).

## Update 16 Dec 2026, 03:35 — after agent-team cycle 1 (ranked)
1. **Owner (system setting):** stop the laptop's afternoon Modern Standby (14:13–14:39 every weekday): keep it plugged
   in, lid open, "never sleep" on battery and charger during 09:00–15:45. Also turn on Windows time sync (clock is
   −3.9 s to +1.0 s off). Benefit: every forward test gets the full session.
2. After 15:45 today: restart the ML server so fixes B1–B3 go live; check P1 alerts fire on a lagging-clock day.
3. **Owner's yes needed:** stop the order-flow shadow forward test (uses NIFTY futures data, outside the mission).
4. Cycle 2: A4 reviews A1's AJ-T draft pre-registration; it runs only on the 2024–25 history days once downloaded
   (0 complete today). Pass odds ≈ 10–15 % — said plainly.
5. Reconcile the ATM spread (A2 median ₹0.40 vs A4 ₹0.30) and read NSE circular FA73061 (exchange fee 0.03553 %?)
   before any cost change.
6. Forward tests AE / AH / BE continue unchanged; looks ≈ 22–24 Dec. Their power is low (A3): only edges of ≈ ₹1.3–2.7
   / unit can show up.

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

## Update 14 Dec 2026, 18:00 — owner: "now find a method that actually gives profit"

- Part BI (straddle sold at the close, bought back at the next close): **+₹439 per lot per night on Apr–Dec 2026,
  +₹75.5k total**. It failed only the confidence check, and the drawdown was ₹84k.
- The profit is almost all on **the night before expiry**: +₹844 per night (2025–26 dev, 43 nights) and +₹1,979 per
  night (2026, 36 nights). Other nights are about ₹0.
- **Part BJ is pre-registered (b0eb0ed)** to test exactly that on never-seen NSE bhavcopy, 8 Jul 2024 – 30 May 2025.
  It **awaits the owner's yes to download** that data (free NSE public archive, about 230 daily files).

## Update 14 Dec 2026, 17:15 — /scalping cleaned up (owner: "Yes, clean it up"; 35de99d)

- Removed from the page: practice (unvalidated) signals and trades, the movement alert, the P2 panel, the support
  tool (trade planner, daily guard, market condition), the order-flow shadow card and the post-mortem.
- Kept: health alerts, live price, NO TRADE / validated signal only, the Part AS candle-size panel (passed) and your
  own positions.
- The backend is unchanged, so the forward tests AE / AH / BE keep recording and scoring daily.

## Update 14 Dec 2026, 16:50 — owner: "recheck everything … i want result"; stop adding things

- Recheck: BF's code is confirmed by independent code. The bhavcopy option `open` is ₹3–5 per leg above tradeable
  prices, so BG's loss was overstated (real 1-s overnight sale, May–Aug 2026: +₹150 per lot per night).
- **Final check of the only consistently positive idea (daily straddle sale, no stop) on unseen Sep–Nov 2026: FAIL,
  −₹855 per lot per day, drawdown ₹51.9k.** Selling makes money in calm months and loses more in volatile ones.
  Reserve-A is used up.
- AE forward (Amendment C, 8 trades at real charges): −6.57 per unit. AH and BE: 2 and 0 of their counted sessions.
- Part BH (quiet filter) is NOT registered. The owner says the app is getting cluttered: no new panels or tests
  without the owner's yes.

## Update 14 Dec 2026, 16:05 — BF and BG first checks: both NO_GO; post-close deploy done

- **Part BF** (sell the 09:20 straddle, stop per leg): NO_GO. 25 % stop −₹148 per lot per day; 50 % stop +₹19 but
  the bootstrap point is below 0 and only 2 of 4 months were positive. Stops cut a leg on most days, and the loss
  on that leg outweighed the decay. Reserve-A stays unread.
- **Part BG** (sell at the close, buy back at the next open, 2025): NO_GO. −₹56 per lot per night, 3 of 7 months,
  worst night −₹10.8k.
- Description only (not results): BF with no stop was +₹336 per lot per day, all 4 months positive, but the
  bootstrap is < 0 and the worst day was −₹11.8k. BG close → next close was +₹11.5 per unit.
- Deploy: 302 tests OK (after two test fixes, acac36b), tsc OK, ML server restarted 15:52 via the watchdog, STT
  0.15 % live (practice net at current charges −₹82). The app's own data backup copied the files but its git push
  failed (connection reset), and needs a check.
- **Next candidate (awaits the owner's yes, not registered):** Part BH = shortlist item 1. Sell the straddle only
  on days or windows the size signals (AS / BC) call quiet, with a wide disaster stop only. Develop on May–Aug
  (already seen as a no-stop description, so the filter is the only new rule). Validate once on Reserve-A
  (Sep–Nov, unread).

## Update 14 Dec 2026, 11:50 — E1, Part BE and the holiday fix committed; ML server restarted 11:03 (owner OK) to recover 14 Dec recording

## Update 14 Dec 2026, 13:00 — OWNER'S MASTER GOAL: "application la profit denara banav" (make the app profitable; the APP decides)

- Owner does not want to trade on their own judgment; support tool parts 1–2 (39e75bd) stay only as helpers.
- New route (owner's go-ahead): the app SELLS options instead of buying. Registered before code:
  - **Part BF** (07b6df9, code bbf4ea7): 09:20 short ATM straddle, per-leg stop 25 % / 50 %, exit 15:15; dev Breeze 14 May–31 Aug 2026, validation Reserve-A once.
  - **Part BG** (42f39b2, code 4d90fa2): overnight short ATM straddle, close → next open, bhavcopy; dev Jun–Dec 2025, validation 2026 once. Basis: Bhat, Pandey & Rao (JFM 2024) — NIFTY option sellers earn mainly overnight.
  - Both run after 15:45 today; results reported to the owner the same evening.
- **Shortlist if BF/BG fail (not registered yet; one at a time, rules first):**
  1. Sell only when the market is forecast QUIET — combine the two direction-free signals that already passed unseen data (Part AS next-candle size, Part BC 10-min range warning) with selling: sell when both say quiet, never when the warning is ON. A seller profits from quiet; these signals predict size, which is exactly what a seller needs.
  2. Hedged version (iron fly: wings ±250) — forward only on the recorder (Breeze strikes are chosen after the fact).
  3. Short strangle (OTM sells) and expiry-day-only selling — description in public backtests is mixed.
- Context (SEBI, Jul 2025): 91 % of individual F&O traders lost in FY25; 96–99 % of prop/FPI profits came from algorithms (speed, market making, arbitrage, selling) — retail buying of options is the losing side.
- Public evidence (14 Dec): TradesViz Jun–Dec 2026 NIFTY 09:20 short straddle +₹20,608 / 101 days (light costs), with 50 % stop +₹5,518, iron condor −₹23,599; Marketcalls: edge shrank in 2023. No public GitHub repo with verified NIFTY results.

## Update 14 Dec 2026, 12:00 — SUPPORT TOOL started (owner: "start building the support tool now")

- Part 1 LIVE on /scalping (bf85586): **Trade planner** (money needed, charges at 0.15 % STT, break-even, net at target / stop, win rate needed vs coin-flip odds, target in NIFTY points vs the live candle-size band, expiry-day note) and **Daily risk guard** (owner's capital / daily loss / trades limits, saved in the browser; today's MANUAL paper trades → OK / CAREFUL / STOP). No BUY/SELL advice, no orders, frontend only.
- Next parts (explained to the owner, await their pick): 2 market-condition strip (active/quiet, time-of-day and expiry warnings, live spread); 3 trade journal (reason + feeling per manual trade); 4 weekly review (which time / side / hold loses).

## FINAL PLAN 10 Dec 2026, evening (see `FINAL_PLAN_2026-12-10.md`)

Production-ready = Level 1 (reliable decision support + paper trading); live money only after the gates in its
section 5. Highest-priority unresolved problem: **costs use STT 0.10 %; the rate is 0.15 % since 1 Apr 2026**
(about ₹6.4 a 1-lot trade; practice net +₹326 → about −₹82).

| # | Action | Needs |
|---|---|---|
| O1–O6 | Breeze token daily; on + online by 09:10, hotspot on the commute; start W32Time; move Seqrite scans to ~16:30; confirm the GitHub repo is Private and old credentials changed; optional external drive | **Owner** |
| E1 | **DONE 14 Dec (owner yes):** `costs.py` dated STT, engine + page + practice total at 0.15 %; Amendment C registered (a93bba7) and coded (cd887be). Live after the next restart after the close | Restart after 15:45 |
| E2–E8 | Restart reasons + live alert; dashboard production mode under the watchdog; `flow_raw` backup + monthly restore test; atomic evening writes; preflight before restarts; known-answer controls; `RUNBOOK.md` | **Yes** (one package) |
| E9–E10 | Market-condition panel + scoreboard; remove the retired lead-lag step from the health task | **Yes** |
| D1 | Data + model audit (`DATA_MODEL_AUDIT_2026-12-10.md`): sessions are the bottleneck (35–70 needed for a 5-point edge, 12 now); keep recording at ≥ 0.98 coverage; legacy lot-size fallback 75 → 65 in `signal-proxy`; scope question (buy-only vs defined-risk selling) after AE look 10 | **Owner** / **Yes** |
| V3 | **AE-money companion test** (FINAL_PLAN V3): same frozen model, primary = pipeline net per unit at 0.15 % STT on sessions after registration, PASS if session-bootstrap 2.5 % > 0 with ≥ 100 trades; looks 10/20/30. Power 0.95 at 20 sessions if the development edge is real, 0.02 if none | **REGISTERED 14 Dec** (Part BE, a93bba7; code cd887be; sessions from 15 Dec; scored by the 16:03 task) |
| H1 | **False holiday latch** lost 11 Dec (whole day) and 14 Dec 09:15–11:04 (laptop resumed 10:49, DNS down). Fixed in `tick_stream.py` (cd887be): declare only after the stream is live ≥ 120 s; a tick dated today clears the latch. Live after the next restart | Restart after 15:45 |

## Now (10 Dec, market day)

| # | Action | Why | Done when | Needs |
|---|---|---|---|---|
| 1 | Watch the first live session of P2, the candle-size panel and the index-freeze guard (no restart 09:15–15:30) | Three new live components; never verified on a live market | Log shows "PRACTICE P2" calls and no "candle-size step error"; the panel shows bands from 09:30; `data/candle_range/2026-12-10.csv` exists | — |
| 2 | Daily scoring at about 16:03 (now also Part X, Part AS forward, data audit, Part AT hint check) | Monitoring that was missing (Part X had not run since 7 Dec) | Task report lists all six outputs | — |
| 3 | **Start the Windows Time service and resync the clock** | The PC clock was −3.9 s to +1.1 s off exchange time; it shifts quote-age checks by seconds and blurs 1-s alignment | `w32tm /query /status` shows a source and an offset under 0.1 s | **Owner** (Windows system setting). Commands: `Start-Service W32Time`, `w32tm /resync`, set the service to Automatic |

## Next (after the close, this week)

| # | Action | Why | Done when |
|---|---|---|---|
| 4 | Root-cause the 15:15 index freeze: read `logs/websocketLogs.log` and the ML server log around 15:15 on 26 Nov, 30 Nov and 1–4 Dec; compare with 7–9 Dec | Stale index data reached the recorder and the page on 5 of 11 days | Cause written in `PROJECT_STATUS.md`. If a re-subscribe fix is needed in `tick_stream.py`, declare it in `SCALP_RESEARCH.md` first (it touches the recorder that the running tests read) |
| 5 | Mask frozen stretches in research readers (helper in `candle_range` / `history_bench` style) | Future studies must not treat a frozen index as a flat market | Shared helper + test; used by any new study |
| 6 | Keep the six records current after each session | Owner's standing instruction | Records dated today |

## Direction research — the honest position

- **25+ independent direction ideas failed** on the data we have, for structural reasons (`FAILED_EXPERIMENTS.md` §1):
  a 64–79 % accuracy hurdle at 2–10 minutes, against 54–60 % predictability that lasts only seconds to 2 minutes.
- The live judges are the **forward tests**: Part AE and Part AH (first looks about 22 Dec), Part X, the order-flow
  test and the Trade Gate. They are not to be changed.
- No new direction test on the recorder or Breeze development data is justified without a genuinely new input. The
  reserved Breeze days stay unopened until a candidate survives development.

| # | Action | Why | Trigger | Needs |
|---|---|---|---|---|
| 7 | If AE or AH passes a look: run Part AO (real ATM CE/PE profit check, pre-registered) | It is the only route from a direction pass to a paper signal | A PASS look report | — (pre-registered) |
| 7b | Watch Part AT daily (hint before big moves). If after 15+ new days (from 11 Dec) the lean still beats both the base rate and the opposite share on most days, pre-register a real ATM CE/PE net test of it (new sessions only) | First lead from a running model that looks directional; small sample, day-tilt caveat | 16:03 report | — |
| 7c | Watch Part AU items daily: the day's snap-back (fade) share, yesterday's net move, and `CE.o_aggr30`. If yesterday's direction keeps separating fade and trend days on 20+ new days, pre-register a net test | Only regime hint that held in three periods (weak) | Daily | — |
| 8 | If both fail at 10 and 20 sessions: retire them, and also `direction_engine.py` and `orderflow_v2.py` | Hygiene; their only user ends | FAIL look reports | — |
| 8b | **Decision for the owner: cost per unit.** Brokerage is per order, so 1 lot costs ₹1.21–1.40 a unit round trip and 5 lots ₹0.63–0.82 (Part AY note). It lowers the hurdle but creates no edge by itself; position size is the owner's capital decision | R9 | — | **Owner** (capital) |
| 9 | **CLOSED 10 Dec — owner: zero additional cost; email not sent.** Replaced by free work: (a) raw message recorder, live from 11 Dec (`data/flow_raw/`); (b) **done:** Breeze serves 1-second history back to 2021 for free; Part BA extension of 174 days running in daily batches after 15:45 (owner refreshes the token each day; about 8–9 days); (c) keep recording every session (12 days now; validation is limited by days, not features). Old note: **Route 3 Phase 0 done 10 Dec:** data quality PASS, NIFTY by spec only, list price ₹12.5 lakh a year (researcher ₹6.25 lakh) — too costly unless NSE sells a NIFTY subset or a short back period. **Owner:** review and send `docs/NSE_ENQUIRY_EMAIL_DRAFT.md`. Earlier plan: Phase 0: the owner downloads NSE's F&O sample files and the v1.19 layout and sends the price enquiry drafted in `DATA_SOURCES_RESEARCH.md`; I check the four fields. Original note: **a genuinely new data source.** The audits (Parts AL, AP) show the feed cannot see trade-by-trade aggression; every microstructure idea died on that. Research (no purchase) what tick-by-tick NIFTY options data is available to a retail user, at what cost, and whether it is legal to use. Expected value is low-to-medium: even perfect microstructure information is shown to fade within about 2 minutes (R2) | It is the only untried input class | Written comparison: source, cost, latency, effort | **Owner** before any paid service |
| 10 | **Decision for the owner: the horizon.** At hours-long horizons the hurdle is about 55 % and the day's trend showed 0.57 (Part AK), but it switched on and off by month and failed validation. Any change of the 2–20 minute scope is the owner's call | Cost is the binding constraint, and it shrinks with horizon | — | **Owner** (scope) |
| 10b | **Part BD (pre-registered 10 Dec, 12:50): OI walls decide FOLLOW or FADE after the movement trigger.** New input: previous-day bhavcopy OI levels ± 1,000 points, conditional on the burst direction (never tested; AM was unconditional, BB used intraday OI changes at ATM ± 200) | Gives the trigger a direction only where writers have a reason to defend or cover | **DONE 10 Dec 15:46: NO_GO** (APPROACH 0.44, BREAK 0.43, n 39 / 42; see `SCALP_RESEARCH.md`) | Closed; do not re-mine |

## Not to do

- Re-run anything in `FAILED_EXPERIMENTS.md` §3, or tune a failed rule on the same data.
- Add BUY signals from an unvalidated method beyond the owner's labelled P2 paper practice.
- Touch ATC, the running tests or the reserved Breeze days.

## Update 14 Dec 2026, 19:30 — owner is a BUYER only; owner chose "Wait for 22 Dec"

- All selling research (BF, BG, BI, BJ) is closed. Part BJ was cancelled and never run.
- Buy-side tests today: Part BK (CE + PE together on the range warning) NO_GO, −₹139 per trade. Part BL (1–5 day CE/PE
  buy on daily signals) NO_GO at dev.
- **No new searches before the AE / AH look about 22 Dec.** The scoring task reports it automatically. The app stays
  on NO TRADE. The NSE bhavcopy for 8 Jul 2024 – 30 May 2025 is stored and unused, kept for a future buy-side holdout.

## Correction 15 Dec 2026, 11:25 — the first look is NOT ~22 Dec
- AE and AH have only **2 counted sessions** (9 and 10 Dec). 11 Dec was not recorded at all. 14 Dec started at 11:04
  and had a gap from 14:24 to 14:56 (labelled 59 %, under 75 %), so it is partial.
- The look at 10 needs 8 more full sessions, so about 24 Dec at the earliest, and only if every day is recorded from
  09:15 (PC and app on before then).
- State at 14 Dec: AE accuracy 0.33 on 153 clean rows (needs ≥ 0.58); 8 pipeline trades at −₹6.57 per unit. AH: 16
  trades, net −₹0.13 per unit (needs > 0), edge over random +₹1.20. AE-money (BE) counts from 15 Dec.

## Update 15 Dec 2026, 12:15 — owner: "search world wide and make app workable, do it seriously"
- Worldwide search done (`docs/RESEARCH_LOG.md`, 15 Dec). The ranked list is in `docs/CANDIDATE_QUEUE.md`.
- **Part BM** (expiry-day close momentum, buy side) is pre-registered (4b15c99). Its 47-day 2024–25 holdout is fetched
  from free Breeze and evaluated once at 15:32 today.
- Daily research task `nifty-scalping-daily-research` is back on (19:02, worldwide, buyer-only). It edits only the
  queue and the research log.
- Recording: the false-holiday latch is fixed (cd887be, live since 14 Dec 15:52). 15 Dec recorded from 09:15. The owner
  keeps the laptop awake and online before 09:15.
- Breeze downloader: 174 extension days, then 222 days of Jul 2024 – May 2025 (c79c3a1), about 20 daily batches. It
  needs the owner's daily token.

## Update 15 Dec 2026, 15:50 — Part BM FAILED on unseen data
- **Result.** On 47 expiry days of Jul 2024 – May 2025, the index continued the day's direction from 15:00 to 15:25 on
  only 13 (28 %). Buying the next-week ATM option in that direction lost −₹207 per lot (total −₹9,752), so the 2026
  profit was a regime. The lead is closed (FAILED_EXPERIMENTS BM), and queue items 2 and 3 are dropped with it. The
  queue holds only BC-2.
- **Where this leaves us.** No buying rule has passed unseen data, so nothing goes to paper or the app. These keep
  running by themselves:
  - AE / AH / BE scoring (first look ≈24 Dec);
  - the Breeze batch (owner's daily token; BC-2 at 100 extension days);
  - the 19:02 worldwide search.
- **Windows Smart App Control is ON on this laptop.**
  - It blocks `ml_env\Scripts\python.exe` and shows the owner a "part of this app has been blocked" notice. This
    happened on 8, 10 and 15 Dec, each time from a Claude command.
  - The app runs on the signed Python 3.11 and is not affected.
  - Always run `python` with `PYTHONPATH=ml_env/Lib/site-packages;.`. Never call the venv launcher.

## Update 15 Dec 2026, 16:15 — Part BN FAILED (owner: "find another buying method that gives profit")
- One-day buys of a 2-week ATM option, chosen because a one-day buy needs only about 53 % direction:
  - the 200-day trend failed on 2007–2024 index history;
  - the month turn passed there (+0.16 % a day) but lost on real 2024–26 option prices: −₹838 per lot per trade,
    total −₹96,340 over 115 trades, both halves negative.
- Measured cost of time for a buyer: always-CE −₹387 and always-PE −₹129 per lot a day in 2024–26.
- Free NIFTY daily history 2007–2026 is on disk (`data/index_history/`, Yahoo; owner's yes, 15 Dec).
- Still no buying rule passes unseen data, so the app stays NO TRADE. These run by themselves: the AE / AH / BE look
  (≈24 Dec), the Breeze batches, BC-2, and the 19:02 search.

## Update 15 Dec 2026, 16:25 — owner: "fail zali ti add karu naka, navin navin try kara, paas zali tarach add kara"
- **Rule (memory `feedback-only-add-passed`).** Failed methods never go into the app; they stay in these notes only.
  Keep testing new ideas without being asked. Report a failure in one line. A PASS is re-checked here, then added
  as PAPER (the owner pre-approved this). Real money only with a fresh yes.
- **Nightly task `nifty-scalping-daily-research` ("Roj navin buying test").** At 19:02 it now searches AND runs one
  pre-registered test on data already on disk. It never touches the app and never downloads.
- **Part BO: FAIL.**
  - Panic-day and losing-streak CE buys failed on 2007–2024.
  - The pre-holiday CE passed there (+0.23 %) but lost −₹2,280 per lot on real 2024–26 prices (34 trades).
  - Lesson: judge new ideas on 2024–26 first; old history only ranks them.

## Update 15 Dec 2026, 16:45 — two more new buying ideas tested; both FAILED; nothing added to the app
- **Part BP: expiry-day settlement average.** Buy the expiring ATM option priced below its 15:00–15:30 settlement value.
  TOO_FEW: the market already prices it (gap ≥ ₹5 on 2 of 47 days).
- **Part BQ: buy before the first-rules closing auction (Aug–Sep 2026).** −₹301 / −₹177 per lot; the holdout is
  unread.
- **Data rule.** On expiry days after 3 Aug 2026, the settlement value is `option_eod.settle`, not `underlying`
  (closing auction).
- **Lead (queue rank 1, not tested).** Today's auction (15:30–15:40, options to 15:45) closed 46–76 points above the
  15:29 price on 3 of 5 days, 7–14 Dec. A test needs option prices 15:29–15:45. That means a free Breeze download
  (owner's yes) or a recorder change after 15:30. The recorder file `live_data_feeder.py` belongs to the second
  session's uncommitted work, so do not edit it without the owner.

## Update 15 Dec 2026, 16:55 — owner said yes to the download; the closing-auction lead is closed (Part BR)
- **Download.** 6 days (7–14 Dec), 15:25–15:50, 96 free Breeze calls into `data/breeze_auction/`.
- **Finding.** Options trade until 15:45, but futures and options had priced the auction before 15:30; only the
  cash index print jumps.
- **Result.** CE bought at 15:29:59 lost −₹278 per lot on average (2 of 6 won). Nothing goes to the app.
- **Next.** No daily download is needed. The queue holds only BC-2; the 19:02 nightly job keeps searching and
  testing.

## Update 15 Dec 2026, 17:16 — P2 practice signal switched off (owner: "Yes, remove it")
- **What changed.** `ml_pipeline/scalp_engine.py`: P2 moved from `PRACTICE` to `RETIRED_PRACTICE`, so `p2_step`
  returns at once. No new P2 paper trades from 16 Dec. The rule text stays in the file for the record.
- **Why.** NOT VALIDATED and losing: 15 paper trades on 10–15 Dec, 6 won, −₹1,862.80 as recorded (−₹1,911 at dated
  charges). The page had hidden its cards since the 14 Dec clean-up, but the engine kept trading it on paper.
- **Untouched.** The Part AH forward test (`day_memory.py`, `data/day_memory/`), the candle-size panel (it keeps the
  1-s index grid itself), the P1 movement alerts (no BUY) and ATC.
- **Checked.** 64 engine tests OK. ML server restarted after the close (new process 17:14:55); `/api/scalp/signal`
  reports `practice.p2.enabled = false`; no errors in the log. The 5 P2 trades closed today stay in the database.
- **Owner reports.** From tonight the 19:02 task sends only "Aaj pass nahi — app madhe kahi badal nahi" when nothing
  passes; the details stay in the docs (owner, 15 Dec: "show false result I dont want that").
- **Forward tests at 16:04 (for the record).** AE LightGBM accuracy 0.385 over 3 counted sessions (a 2–20 min buy
  needs about 0.60 after costs, R1); AE-money −₹5.22 a unit on its first day; AH −₹0.81 a unit over 23 trades.
  First formal looks about 22–24 Dec.

## Update 15 Dec 2026, 22:31 — owner asked again for a profitable buy method; none qualifies
- Fresh worldwide search (RESEARCH_LOG, 22:30) plus the map of all 70 Parts: no buy method with real evidence for
  NIFTY ATM buyers after costs. No test was run (nothing qualified). The app is unchanged (NO TRADE).
- Queue: BC-2 (rank 1, waits for 100 extension days); end-of-day short-gamma momentum (rank 2, waits for about
  60 sessions under the 7 Dec closing rules).
