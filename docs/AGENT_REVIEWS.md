# AGENT_REVIEWS.md — five-agent team: reviews, cross-checks and decisions

The owner's mission of 16 Dec 2026 asks for five real, specialised agents with an independent red-team. This file
records each review cycle:
- what each agent found, with its report path;
- which claims the Project Owner (the main session) re-checked personally;
- what was decided.

The team rules and the protected-data rules are in `docs/agent_reports/TEAM_RULES.md` and
`docs/agent_reports/DATA_ACCESS_RULES.md`. Agents write reports only; the Project Owner changes code and commits.

## Cycle 1 — audit of everything (16 Dec 2026, 01:50–03:30 IST)

All five agents ran in parallel as separate subagents (general-purpose), each from its own brief.
- **Interruption:** at about 01:55 all five stopped on an API usage limit. They were resumed at 03:21 from their saved state.
- **Repository:** no agent changed a tracked file. `git status` is the same as before, apart from the new reports.
- **Rule breach:** A2 wrote 8 `bvr_*.json` scratch files into the project root (outside its scratch folder). When asked, it moved them out; root checked: 0 left.
- **Rollback point:** tag `rollback-2026-12-16-agent-team` (da21376).

### Reports
| Agent | Report |
|---|---|
| A1 Quant research | `agent_reports/2026-12-16_A1_research.md`, `agent_reports/2026-12-16_A1_experiment_registry_draft.md` |
| A2 Data & microstructure | `agent_reports/2026-12-16_A2_data.md` |
| A3 ML architecture | `agent_reports/2026-12-16_A3_models.md` |
| A4 Red team | `agent_reports/2026-12-16_A4_redteam.md` |
| A5 Execution & QA | `agent_reports/2026-12-16_A5_execution_qa.md`, `agent_reports/2026-12-16_A5_architecture_notes.md` |

### Key claims and the Project Owner's own checks
| # | Claim (agent) | Project Owner's check | Status |
|---|---|---|---|
| 1 | P1 practice total is false: trade #38 (1 Dec) passed its 14:18 time exit during an outage and was booked as a TARGET at 14:43:05 (+₹1,148.98). Without it, P1 +₹611.39 becomes −₹537.59 (stored) / −₹889.13 (dated STT) (A5) | Code read: `scalp_engine.py:570–583` evaluated the time exit only on a fresh quote, after stop and target. Mechanism confirmed. The ₹ figures are A5's (from the DB). | CONFIRMED (mechanism); figures A5 |
| 2 | `strategy_step` marked a bar "evaluated" before the lag check, so P1 was blind on days the PC clock ran behind exchange time (0 alerts on 7 sessions) (A5) | Code read `scalp_engine.py:742–750`; mechanism confirmed. The day count is A5's. | CONFIRMED (mechanism) |
| 3 | The whole feed stops for 24–32 minutes every afternoon (14:13–14:39) on 13 of 14 days (A2) | `flow_raw` 14 and 15 Dec: gaps 14:24:53 (1,893 s) and 14:26:47 (1,551 s). `ml_server.log` is silent 14:26:27–14:52:31 on 15 Dec. **Windows System log: "The system is entering Modern Standby" on every weekday 25 Nov – 15 Dec, between 14:13 and 14:39** (the laptop sleeps; often just after a "Power source change"). | CONFIRMED — cause: laptop standby |
| 4 | Order-flow model (Part U, shadow forward test), Part X and the V12 / decision features use NIFTY futures data, now outside the mission's scope (A2, A3) | `orderflow_features.py:295–315` needs a FUT instrument (returns empty without it); `moment_start.py:82–116` uses futures volume. | CONFIRMED |
| 5 | Power: one trade's net has an SD of ≈ ₹7–12 / unit; detecting +₹0.5 / unit at 80 % power needs ≈ 1,240–3,350 trades; the planned 10 / 20 / 30-session looks detect only ≈ ₹1.3–2.7 / unit (A3) | Formula n = (z0.95 + z0.80)² σ²/δ² = 6.18 σ²/δ²: constant checked (6.18). | CONFIRMED (arithmetic) |
| 6 | R2 ("direction 54–60 % for 1 s – 2 min") holds for the INDEX, not the ATM premium. On the premium: 0.50–0.51 to 60 s. Better side vs random at 1–2 min: +₹0.12–0.26 / unit gross, net −₹1.08 to −1.26 (A4) | Not re-run (A4's own scripts; allowed data only, per its §5). | A4 REFUTED R2 as worded; accepted |
| 7 | R9 (ATM premium a fair bet before costs at 2–20 min) holds on 141 days; never positive; on recorder quotes the buyer loses −₹0.16 to −0.66 / unit gross (A4) | Not re-run. | CONFIRMED by A4 |
| 8 | NSE transaction charge 0.03503 % in `costs.py` is out of date; 0.03553 % since 1 Mar 2026 (NSE/FA/73061) (A4) | Web search: broker pages quote 0.03553 %; the NSE PDF was not readable. Effect ≈ ₹0.002 / unit. | UNVERIFIED (primary source); not changed |
| 9 | Part AS (candle-size) validation reproduces with no look-ahead, but its skill over a fair baseline ("today's level × time of day") is 4–6 %, not 26 %; below its own ρ 0.40 bar on 10, 14 and 15 Dec (A4) | Not re-run. | Accepted; AS remains a size panel only |
| 10 | Paper fills are real: every checkable entry = recorded best ask, exit = best bid (72 / 73), 0 extra slippage at 1 lot; the spread paid averages 0.47 pts / side (A5) | Not re-run. | Accepted |
| 11 | Measured ATM spread: median ₹0.40 (CE 0.43, PE 0.36); 5–7 DTE CE ₹0.50; expiry-day contract ₹0.10–0.15. The Breeze ±₹0.15 assumption is ≈ ₹0.10 / unit too cheap (A2). A4 measured a median of ₹0.30 on a different selection | Not re-run; the two agents differ (contract / time selection). | OPEN — to reconcile |
| 12 | No new 2–20 min buy hypothesis qualifies. Best lead: Part AJ (45-min straight path) with a plain 15-min time exit: +₹1.46 / unit over 269 trades on 132 development days, but day-bootstrap 2.5 % bound < 0, median trade −₹0.89, ≈ ₹0 without the best 3 days; in-sample after 5 horizons (A1) | **Re-computed from A1's `aj_rows.csv`:** 269 trades, mean +1.46, fade side −2.60, median −0.89, bootstrap 2.5 % bound −0.84 (A1: −0.91, different seed). | CONFIRMED — NOT a pass |
| 13 | Clean validation days on disk: none outside the 30 BC-2 extension days. After downloads: ≈ 175 clean 2024–25 non-expiry days; Reserve-A is NOT clean (used by 9 Parts) (A2) | Consistent with the 01:39 day map. | Accepted |
| 14 | Test suite 329 / 329 OK; live app answers; P2 off (A5) | After the fixes below: 334 / 334 OK (03:31). | CONFIRMED |

### Decisions (Project Owner, 16 Dec 2026)
1. Fixed engine bugs B1, B2 and B3 (A5's ranks 1–3). Five tests were added in `tests/test_engine_audit_fixes.py`. The fixes go live at the next post-close restart; no restart is done during market hours.
   - **B1:** an overdue time exit (more than 30 s late) closes first, as "TIME LATE (…)".
   - **B2:** a negative-lag bar is re-checked, not skipped.
   - **B3:** practice totals use the dated charges.
2. **P1's paper record is restated** in MODEL_PERFORMANCE.md, using A5's figures.
3. **Laptop standby, 14:13–14:39 every weekday:** this is the most serious data problem. It hits every forward test. The fix is the owner's (a system setting): keep the laptop plugged in and awake in market hours. Asked in the cycle-1 report.
4. **Futures-using components** (order-flow shadow test, Part X, V12 / decision features, the detail-page basis tiles):
   - They are out of the mission's scope as written. ATC uses futures volume / OI too, but ATC stays unchanged by order.
   - Proposal to the owner: stop the order-flow forward test and keep Part X paused. Not done without the owner's yes, because it changes a running test.
5. **AJ-T:** A1's re-test of AJ with a time exit stays a DRAFT.
   - It needs the 2024–25 history days, 0 of which are complete today.
   - Pass odds are put at 10–15 % and power at about 50 %.
   - Before any run: A4 reviews the pre-registration, then it is committed.
6. **Costs:**
   - **Exchange fee:** 0.03553 % is not changed until the NSE circular is read; the effect is negligible.
   - **Spread:** A2's ₹0.40 median vs A4's ₹0.30 is to be reconciled in cycle 2.
7. **Forward tests AE / AH / BE continue unchanged:**
   - A4 found no leakage.
   - A3's power numbers say the looks can only detect large edges, so a FAIL is informative and a PASS would need Part AO's profit check.

## Cycle 2 (16 Dec 2026, from ~11:00; market open, light work only)
Owner, ~11:00: agents "should continuously run until profitable application is made"; do not stop order-flow or any
recording (my cycle-1 proposal to stop the order-flow shadow test is withdrawn; nothing was stopped).

### A4 — review of A1's AJ-T draft: ACCEPT WITH CHANGES (C1–C8)
Report: `agent_reports/2026-12-16_A4_cycle2_ajt_review.md` (corrected pre-registration in §7).
| Claim (A4) | Project Owner's check | Status |
|---|---|---|
| AJ-T is a rescue (15-min exit chosen after 5 horizons on the failed days): bar raised to a one-sided 2.5 % day bootstrap; no other horizon may be computed on the validation days | Reasoning accepted | Accepted |
| A1 compared with the wrong dev number: on non-expiry days it is +₹0.76 / unit (217 trades), not +₹1.46 | **Re-computed from `aj_rows.csv`: non-Tuesday 217 trades, +0.76.** (Tuesday 52 trades +4.37; Monday 49 trades −2.88) | CONFIRMED |
| Downloader bias: strikes only from rounded day low to day high, no ± 1 strike despite its docstring; a signal at the day extreme may find its strike missing and A1's script silently drops it | **Code read `breeze_history.py:209–213`: no padding.** | CONFIRMED — fixed (below) |
| 2024–25 expiry-day folders partly used (BP index, BM 15:00–15:25 prices) | Consistent with SCALP_RESEARCH | Accepted; DATA_ACCESS_RULES corrected |
| PASS needs all of: ≥ 300 trades, mean net > 0 at today's charges with ±₹0.20 half-spread, bootstrap 2.5 % bound > 0, both halves > 0, ≥ 3 of 4 quarters > 0, > 0 at ±₹0.35 half-spread, > 0 without the 3 best days; single run, ≥ 200 counted days, report-absent assert | — | Adopted as the AJ-T bar |
| Pass chance only ≈ 5–10 % (≈ 450 trades, SD ≈ ₹20) | Consistent with A3's power formula | Accepted; said plainly to the owner |

### Decisions
1. `breeze_history._day_plan`: one extra strike each side for 2024–25 history days not yet complete (complete days and
   BC-2 extension days keep their plan; no re-fetch). Test updated; 5 / 5 OK.
2. AJ-T stays a draft until A1 writes the final pre-registration with C1–C8 and trade-level code that never drops a
   trade after entry (nearest strike on disk); then commit, then run once when ≥ 200 history days are complete.

### A1 — 0-DTE (expiring contract on expiry day), 2–20 min buying: NO direction edge; one size idea, ≤ 5 % odds
Report: `agent_reports/2026-12-16_A1_cycle2_0dte.md` (no market data loaded).
| Claim (A1) | Project Owner's check | Status |
|---|---|---|
| 0-DTE round trip ₹0.85–1.11 / unit vs ₹1.45–1.55 for the 7-DTE contract the engine buys; break-even accuracy falls only 2–4 points (≈ 0.54 at 10 min) while measured direction accuracy is ≈ 0.50 | Arithmetic consistent with costs.py and A2's spreads; not re-run | Accepted |
| Only surviving idea is SIZE (realised > implied vol late on expiry day by ≥ 1.11–1.23×); literature and BM's 72 % turn-back point the other way; pass odds ≤ 5 % | — | Accepted as a long shot |
| Only 3 allowed recorder expiry days (1, 8, 15 Dec), all missing 14:15–14:45 (standby); forward recording needs 6–12 months for a ₹3 / unit effect | Consistent with the standby finding | Accepted |
| The forward-test ledger scores the EXPIRING contract on expiry day, while the engine (B7) buys next week's | **Code read `outcome_ledger.py:93–95`: `exps[0]` with `>= day` = expiring contract.** | CONFIRMED — keep as is until the AE / AH looks (≈ 24 Dec); report expiry / non-expiry days separately |
| Today's recording started ≈ 10:51, not 09:15 | **First `flow_raw` row 10:50:25. Windows log: Modern Standby 04:25 → 10:47.** Watchdog restarted the ML server at 10:49 (PID 3220), so fixes B1–B3 went live then (checked: `/scalp/signal` practice `net_rs` 251.02 dated, `net_rs_stored` 611.39) | CONFIRMED — 16 Dec lost 09:15–10:50 |

Decision: a free descriptive "Step 0" on 1, 8 and 15 Dec after 15:45 (0-DTE implied vs realised vol; random-entry net). If
it shows nothing, 0-DTE is closed; the draft "H0DTE-V" is registered only if Step 0 shows something, before the 22 Dec
expiry. B7 (engine contract on expiry day) is the owner's scope decision; not changed.


## Cycle 6 (16 Dec 2026, 13:00–18:40 IST; owner: investigate relaxing hold / strike constraints, compare each variation, activate nothing)
Reports: A1 `2026-12-16_A1_cycle6_constraint_map.md`; A2 `2026-12-16_A2_cycle6_data.md`; A4 protocol
`2026-12-16_A4_cycle6_protocol.md`; A3 `2026-12-16_A3_cycle6_struct_l1.md` (saved by the Project Owner, A3's write was
blocked); A4 review `2026-12-16_A4_cycle6_struct_l1_review.md`; A5 `2026-12-16_A5_cycle3_live_check.md`.
Usage limit stopped A1, A2, A5 at ~13:30; resumed 17:27 after the 15:50 reset.

| Claim | Project Owner's check | Status |
|---|---|---|
| STRUCT-L1 pre-registered (A4 §7.1) before computation; code df4c3ad before the run; fixes 6e63439 (day list) and 3c3ba75 (crash after marker, before any statistic) | git log; registry commit 50773ec precedes df4c3ad; `run_started_crash1.json` kept | CONFIRMED |
| Coverage guard fired: 65.0 % of D1 entries lost; ATM random bias +0.12 (10 m) … +2.53 (to 15:20) | `report.json` coverage_guard read directly | CONFIRMED |
| ≥ 30-min accuracy reference was a 0.52 fallback (AZ has no accuracy figure) | `struct_l1/step.py:113–118` | CONFIRMED → "none" labels at ≥ 60 min are WRONG (A4) |
| On recorder quotes (D2) all 40 random cells lose; highest upper CI −0.90 | A3 + A4 from `report.json` | CONFIRMED (A4) |
| A4 ruling: BIASED applies to every D1 full-support row at ≥ 10 min (protocol flaw, A4's own; post-run, can only worsen buyer results) | A4 review §2 | ACCEPTED |
| Binding constraint = direction skill at every hold; strike choice changes p* by ≤ 0.016 (2–60 min); default strike stays ATM | A4 review §5 | ACCEPTED |
| No cell, row or lot size has a net CI entirely above 0 (D1 or D2) | A4 | CONFIRMED |
| STRUCT-L1 all-entries ATM agrees with AZ within ₹0.15 (−1.48/−1.48/−1.28 vs −1.50/−1.45/−1.41) | A4 sl1 scripts | CONFIRMED (A4); not re-derived by PO |
| Existing signals: AE forward −5.55 [−6.65, −5.22] (33), BE −5.22 (25), AH −0.81 [−2.36, +0.44] (23) | `data/lgb_shadow`, `ae_money`, `day_memory` running.json read | CONFIRMED (AE); others A4 |
| Half-spread by moneyness (A2) = A3's D2 table within ₹0.005 | two independent computations | CONFIRMED |
| HP-15 Step 0: FAIL (G1 t 1.58, G3 +0.17, G4 halves −2.04/+1.25) | `data/research_hp15_step0/report.json` | CONFIRMED — closed |
| 0-DTE Step 0: pooled RV/IV ≥ 1.1 in 3 half-hours, random net negative, draft-rule 3 trades all lost; no validation data | `data/research_zero_dte_step0/summary.md` | CONFIRMED — parked |
| A5: B2 and B3 live PASS; B1 not exercised (no paper trades); daily network loss ~14:25 | Windows WLAN log: driver disconnect 14:24:47, reconnect 14:43:52 today; same pattern 10/14/15 Dec (14:25–14:30 → 14:52–14:56) | CONFIRMED — cause outside the laptop (AP vanishes, RSSI 255) |

Decision: nothing activated; no α spent; Layer 2 (SIG-6) not registered (no signal admitted). Owner gets the corrected
three-way comparison (random baseline / existing signals / hindsight-conditioned ceiling).

## Cycle 7 (16 Dec 2026, 18:45–19:30 IST; owner: "start the direction signal search for ATM 30–60 min"; research only)

| Agent | Output | Verdict |
|---|---|---|
| A1 | `agent_reports/2026-12-16_A1_cycle7_direction_30_60.md`: C1 (IV-residual leads the forward), C2; 14 ideas refused | C1 proposed (prior 2–3 %) |
| A2 | `agent_reports/2026-12-16_A2_cycle7_data_30_60.md`: 1,400 / 700 non-overlapping 30 / 60-min windows; 60 min cannot be validated | data OK for 30 min dev |
| A4 | `agent_reports/2026-12-16_A4_cycle7_c1_review.md`: C1 ACCEPT WITH CHANGES (frozen §3), C2 REJECT | pre-registered 18:50 (89fcdf4) |
| A3 | `agent_reports/2026-12-16_A3_cycle7_c1_dev.md`; code 7acdb76 (31 tests, suite 437 OK), one run 19:06 | **FAIL** |

| Claim | Evidence | Status |
|---|---|---|
| C1 balanced accuracy 0.451 [0.385, 0.519]; G1, G2, G3 fail; G0 holds (186) | `data/research_c1_dev/report.json` gates + direction, read by the lead | CONFIRMED |
| Net 1 lot −₹2.38 [−4.47, −0.19] / unit; random side −1.83; 2× spread −2.74 | report.json money_all | CONFIRMED |
| Eligible days 111, scored 91 (29 expiry days, all checked DTE 6–8) | report.json stage_a.days | CONFIRMED — correction to A4's 117 / 97 |
| D2 real fills ≈ ₹0.75 / unit worse than the 1× model (11 trades) | report.json d2_execution_check | UNVERIFIED cause; too few to use as a factor |

Decision: C1 closed, no variant, no α reserved; downloads not reordered. Nothing activated; 2–20 min rule unchanged.
A4 result review not run: the gates were frozen before the run and the result is a clear FAIL, so there is no pass to
veto. Open: check the D2 entry-fill gap on more trades (A2 / A5).

## Cycle 8 (16 Dec 2026, 19:04–20:03 IST; scheduled run `nifty-scalping-daily-research`)

Pending items: AJ-T skipped (0 of 47 listed 2024–25 folders have `_complete`; needs ≥ 200). 0-DTE Step 0 and HP-15
already closed (cycle 6). Agent run: A1 only (A2 / A4 not needed: no candidate).

| Claim (A1, `agent_reports/2026-12-16_A1_cycle8_research.md`) | Project Owner's check | Status |
|---|---|---|
| New mechanism tested: ATM IV-shock continuation (H8a, Da–Goyenko–Zhang SSRN 5018430) or reversal (H8b, Muravyev 2016 JF); not in registry / failures / queue | grep of EXPERIMENT_REGISTRY, FAILED_EXPERIMENTS, CANDIDATE_QUEUE; cycle 3 rejected it on arithmetic only | CONFIRMED new |
| Break-even ₹1.485 / unit = charges 1.085 + spread 0.40 (ATM ₹152, 5 DTE) ⇒ IV must rise ≥ 0.127 vol pt | **`charges_per_unit(152.2, 151.8, '2026-12-16')` = 1.0844** + 0.40 = 1.484 | CONFIRMED |
| Descriptive check, 140 allowed Breeze days (2026-05-14..12-04, expiry days skipped), 7,736 entries: corr(past, future IV change) +0.005..+0.023; mean future IV change ≤ 0 in every decile; random-side net −1.18..−1.75 in all 80 decile × hold cells; extreme deciles negative every month | **`scratchpad/agents/A1/c8_analyse.log` read: corr(div30, fiv5/10/20) = +0.005 / +0.016 / +0.006; corr(div10, ·) = +0.007 / +0.023 / +0.015; d0 h20 rnd −1.224 [−1.60, −0.85]; d9 h20 −1.417 [−1.83, −0.96]** | CONFIRMED (log read; not re-run) |
| Six further angles rejected before testing (round-number stop cascades, China/HK 10:30 reopen, block-deal windows, stale-quote pick-off, PE-over-CE preference, same-slot straddle repeats) | Reasons in report §2.1; straddle variant out of scope (no selling / two legs) | Accepted |
| C1-DEV contamination risk (A1 table touches C1's dev data) | **`data/research_c1_dev/report.json` written 19:07; A1 output `c8_out.pkl` 20:01** — C1-DEV had already run and closed | MOOT |

Data A1 read: CE/PE files of complete `data/breeze_1s/` weekday folders 2026-05-14..2026-12-04 (list in its scratch
`c8_out.days.json`); no protected data, no futures files, no database. Limitation: fills are bar close ± ₹0.20, not
real quotes; 5 strikes / day on disk.

Decision: **None qualifies** — H8 (IV-shock) closed, nothing registered, nothing activated, no α spent.
The roles were independent only for A1; no A4 review was needed because nothing was proposed for registration.

## Cycle 9 (17 Dec 2026, 14:48–16:08 IST; scheduled run `nifty-scalping-daily-research`, fired late)

Pending items: AJ-T skipped (0 of 47 listed 2024–25 folders have `_complete`; needs ≥ 200). 0-DTE Step 0 and HP-15
already closed (cycle 6). Market hours at the start: A1 did reading / web research until 15:45, computing only after.
Agent run: A1 only (A2 / A4 not needed: no candidate).

| Claim (A1, `agent_reports/2026-12-17_A1_cycle9_research.md`) | Project Owner's check | Status |
|---|---|---|
| Two new mechanisms: H9a clock-tick algorithm flow (hh:00/15/30/45, 09:45–15:00); H9b strike-switch re-centring of the new ATM's IV; not in registry / failures / queue / A1 cycles 1–8 | grep "clock", "switch", "re-cent", ":15" in EXPERIMENT_REGISTRY, FAILED_EXPERIMENTS, CANDIDATE_QUEUE: no matching idea | CONFIRMED new |
| Break-even ₹1.48 / unit (₹96 / lot) = charges + spread 0.40 at ATM ≈ ₹150 | **`charges_per_unit(150.2, 149.8, '2026-12-17')` = 1.0797** + 0.40 = 1.48 | CONFIRMED |
| H9a: tick activity real (|ΔF| +0.89 pt [+0.70, +1.08]) but straddle change −₹0.03 [−0.08, +0.03]; after-tick net −1.46..−1.62 vs off-tick −1.50..−1.62 | **`scratchpad/agents/A1/c9_analyse.log` lines 39–44: tick-ctrl dSt −0.0285 [−0.0836, 0.0253]; adF 0.8888 [0.6957, 1.0798]**; counts 2,986 tick / 2,979 control | CONFIRMED (log read; not re-run) |
| H9b: 2,325 switches, no IV kink (switch − ctrl 0.00–0.01 vol pt vs 0.127 needed), no recovery; net −1.33..−1.42; +₹0.13 vs control at 10 min is volatility (R4) | **log lines 82–125: kink0 0.0 [0, 0.0001]; div20 −0.0001; rs10 +0.1335 [0.031, 0.241]; line 143 switch rs20 day-boot [−1.592, −1.198]** | CONFIRMED (log read; not re-run) |
| Eight further angles rejected before testing | report §3 reasons (repeats, do-not list, cost-only, no sample) | Accepted |

Data A1 read: CE/PE files of 140 complete non-expiry `data/breeze_1s/` folders 2026-05-14..2026-12-04 (list in scratch
`c9_days.json`); computation 15:45–16:06 IST with `nice`. No protected data, no futures files, no recorder data, nothing
from 16 Dec on. Limitation: fills are bar close ± ₹0.20, not real quotes.

Decision: **None qualifies** — H9a and H9b closed as descriptive nulls, nothing registered, nothing activated, no α
spent; 2024–25 validation set untouched. Roles were independent only for A1; no A4 review was needed.

## Cycle 10 (18 Dec 2026, 14:29–14:35 IST; scheduled run `nifty-scalping-daily-research`, fired late)

Roles were **NOT independent** this cycle: the owner said on 17 Dec to work as one lead researcher with no agent team
(memory `feedback-one-lead-no-agents`), so the Project Owner did the A1 search alone and spawned no agents.
Market hours (09:00–15:45): reading and web search only, no data files opened, nothing computed.

Pending items: AJ-T skipped (0 of 51 listed 2024–25 `data/breeze_1s` folders have `_complete`; needs ≥ 200).
0-DTE Step 0 and HP-15 already closed (cycle 6).

| Claim | Project Owner's check | Status |
|---|---|---|
| Intraday dealer-gamma pressure gives the buyer a cheap premium | Cboe (May 2025) and Numerix (Jan 2026): customer 0DTE flow is balanced, net MM gamma hedging ≈ 0.2 % of SPX daily liquidity; no buyer-profit study found | Not supported; EOD-gamma idea already rank 2 in CANDIDATE_QUEUE (no India data) |
| NIFTY option premium is cheap intraday | NSE 2017–20 day/night study: sellers' premium is mostly OVERNIGHT; intraday option returns near fair. Matches R9 (gross ≈ 0 for 2–20 min) | No new edge; costs still decide |

Decision: **None qualifies** — nothing registered, nothing run, no α spent; 2024–25 validation set untouched.

## Cycle 11 (18 Dec 2026, 19:04–19:06 IST; scheduled run `nifty-scalping-daily-research`)

Roles were **NOT independent** this cycle: owner's 17 Dec instruction (one lead, no agent team) followed; no agents spawned.
Pending items: AJ-T skipped (0 of 47 listed 2024–25 `data/breeze_1s` folders have `_complete`; needs ≥ 200).
0-DTE Step 0 and HP-15 already closed (cycle 6); the 0-DTE download (c10cf48) belongs to the main session (3 day folders, 2 complete) and was not opened.

| Claim | Project Owner's check | Status |
|---|---|---|
| Intraday option-return momentum (Da, Goyenko & Zhang 2024; Bali, Goyal, Mörke & Weigert 2026) gives a buyer edge | Da et al.: periodicity is in delta-neutral STRADDLE returns (size / volatility, R4; straddles out of scope). Bali et al.: 0.22–0.45 % per half-day; at ATM ≈ ₹150 that is ≤ ₹0.68 / unit vs break-even ₹1.48 (cycle 9: `charges_per_unit(150.2,149.8,'2026-12-17')` 1.08 + spread 0.40); single-stock options, half-day, not 2–20 min | Not usable: magnitude < half the cost; no direction on a single leg |

Decision: **None qualifies** — nothing registered, nothing run, no data opened, no α spent; 2024–25 validation set untouched.

## Cycle 12 (21 Dec 2026, 15:03–15:06 IST; scheduled run `nifty-scalping-daily-research`, fired late)

Roles were **NOT independent** this cycle: owner's 17 Dec instruction (one lead, no agent team) followed; no agents spawned.
Market hours (09:00–15:45): web search and reading only; no market data file opened, nothing back-tested.
Pending items: AJ-T skipped (0 of 47 listed 2024–25 `data/breeze_1s` folders have `_complete`; needs ≥ 200). BC-2 waits
(34 of 100 extension days complete). 0-DTE Step 0 and HP-15 already closed (cycle 6).

| Angle searched (search-result summaries read, not full papers) | Project Owner's check | Status |
|---|---|---|
| European open (≈ 13:30 IST) spills into NIFTY | No NIFTY study found; same as A1 cycle 3 C10 | Duplicate; no evidence |
| Broker auto square-off (≈ 15:10–15:20) forces option sales | Only broker help pages found, no return study; refused in A1 cycles 1 and 9 (BQ window) | Duplicate; no evidence |
| Put-call parity gap predicts minutes ahead | Evidence found is weekly US stocks or volatility (Taiwan); A1 cycle 3 C8, Parts AC / AN | Duplicate |
| Drift-burst reversal | About one burst a week per asset; already in RESEARCH_LOG; fade family failed (H3, AU) | Duplicate; too few events |
| SPY "noise area" momentum | No NIFTY or option replication found; hold-to-close, not 2–20 min; already in RESEARCH_LOG; ORB-J (related breakout) failed | Duplicate; out of scope |

Break-even re-checked: `charges_per_unit(150.2, 149.8, '2026-12-21')` = 1.0797 + spread 0.40 = ₹1.48 / unit.

Decision: **None qualifies** — nothing registered, nothing run, no α spent; 2024–25 validation set untouched.

## Cycle 13 (21 Dec 2026, 19:48–19:49 IST; scheduled run `nifty-scalping-daily-research`)

Roles were **NOT independent** this cycle. The task text asks for real subagents, but the owner's later instruction
(17 Dec: one lead, no agent team) was followed; no agents spawned. Web search and reading only: heavy computing was
allowed at this hour, but no idea earned a data check. No market data file opened, nothing back-tested.
Pending items: AJ-T skipped (0 of 47 listed 2024–25 `data/breeze_1s` folders have `_complete`; needs ≥ 200). BC-2 waits
(34 of 100 extension days complete). 0-DTE Step 0 and HP-15 already closed (cycle 6); the 0-DTE download holds 3 day
folders, 2 complete (listed only).

| Angle searched (search-result summaries read, not full papers) | Project Owner's check | Status |
|---|---|---|
| SENSEX Thursday expiry spills into NIFTY | Only broker / news / tool pages found, no study; already refused as C12 in A1 cycle 3 (no predictable sign, R5) | Duplicate; no evidence |
| Heavy-stock results released in market hours move NIFTY for minutes | New here (no match in docs). No NIFTY minutes study found; no release-time data identified; few events expected (count UNVERIFIED); result direction is not known before the release | Rejected: no evidence, no data, no stated loser to the buyer |
| Large option trade → price pressure → reversal | Evidence found is inventory / end-of-day or US; same mechanism as H8b IV-shock reversal (cycle 8: no reversal on 140 days); trade-level data not visible to our feed (R6) | Duplicate |
| Minute-level index option return predictability after costs | Only the half-day papers already judged in cycle 11 | Duplicate; no evidence |

Break-even re-checked: `charges_per_unit(150.2, 149.8, '2026-12-21')` = 1.0797 + spread 0.40 = ₹1.48 / unit.

Decision: **None qualifies** — nothing registered, nothing run, no α spent; 2024–25 validation set untouched.

## Cycle 14 (22 Dec 2026, 14:41–14:43 IST; scheduled run `nifty-scalping-daily-research`, fired late from 02:02)

Roles were **NOT independent** this cycle: owner's 17 Dec instruction (one lead, no agent team) followed; no agents spawned.
Market hours (09:00–15:45): web search and reading only; no market data file opened, nothing back-tested.
Pending items: AJ-T skipped (0 of 47 listed 2024–25 `data/breeze_1s` folders have `_complete`; needs ≥ 200). BC-2 waits
(34 of 100 extension days; `_extend_log.txt` last entry still the 18 Dec 16:20 DNS failure). 0-DTE Step 0 and HP-15
already closed (cycle 6).

| Angle searched (search-result summaries read, not full papers) | Project Owner's check | Status |
|---|---|---|
| Informed index-option buying minutes ahead (emerging markets) | No such study found; nearest: Muravyev–Ni intraday long options (US), Bhat–Pandey–Rao NIFTY day/night (intraday ≈ fair), Agarwal et al. 2025 retail draft (no minutes result) — all already in docs (R9) | Duplicate; no evidence |
| NIFTY market-maker inventory / quote skew predicts option returns | No NIFTY study; KOSPI 200 inventory paper shows rebalancing, not return prediction; quote-imbalance family already in order-flow test / Part X | Duplicate; no evidence |

Break-even re-checked: `charges_per_unit(150.2, 149.8, '2026-12-22')` = 1.0797 + spread 0.40 = ₹1.48 / unit.

Decision: **None qualifies** — nothing registered, nothing run, no α spent; 2024–25 validation set untouched.

## Cycle 15 (22 Dec 2026, 19:33–19:34 IST; scheduled run `nifty-scalping-daily-research`)

Roles were **NOT independent** this cycle. The task text asks for real subagents, but the owner's later instruction
(17 Dec: one lead, no agent team) was followed; no agents spawned. Web search and reading only: heavy computing was
allowed at this hour, but no idea earned a data check. No market data file opened, nothing back-tested.

Pending items (counted by folder listing only):
- AJ-T skipped: 0 of 47 listed 2024–25 `data/breeze_1s` folders have `_complete`; needs ≥ 200.
- 0DTE-R2 waits: dev expiry days 2026-05-19..2026-07-07 are not complete in `data/breeze_0dte` (14 Jul onward are).
- BC-2 waits: 37 of 100 extension days complete (34 at cycle 14). The download works again; it stopped 22 Dec 16:53 on the
  4,800-call daily cap.
- 0-DTE Step 0 and HP-15 already closed (cycle 6).

| Angle searched (search-result summaries read, not full papers) | Project Owner's check | Status |
|---|---|---|
| Large sellers cut positions around SEBI's intraday limit snapshots (≥ 4 random, one 14:45–15:30) | Rule already in RESEARCH_LOG as a regime warning; as an entry idea it is new. No effect study found; snapshot times are random, and who must cut, and which way, is not visible to us | Rejected: no evidence, no knowable entry time or side |
| Peak-margin snapshots force broker / client position cuts | New here (no match in docs). Only rule explainers found, no price study; same unknown time and side | Rejected: no evidence |
| Reversal after a sharp 5-min index move | No NIFTY 5-min study found. Nearest: Nasdaq-100 extreme 1-min moves (31 % reversed next minute), one large NSE stock (crash recovery). This is 0DTE-R2 / NDF-1's family, not a new idea | Not new; weak outside support only, no change to the locked rule |

Break-even re-checked: `charges_per_unit(150.2, 149.8, '2026-12-22')` = 1.0797 + spread 0.40 = ₹1.48 / unit.

Decision: **None qualifies** — nothing registered, nothing run, no α spent; 2024–25 validation set untouched.

## Cycle 16 (23 Dec 2026, 02:04–02:06 IST; scheduled run `nifty-scalping-daily-research`)

Roles were **NOT independent** this cycle. The task text asks for real subagents, but the owner's later instruction
(17 Dec: one lead, no agent team) was followed; no agents spawned. Heavy computing was allowed at this hour, but no idea
earned a data check. No price data analysed (one allowed bench day, 2026-07-13, opened only to see its layout).

Pending items (counted by folder listing only):
- AJ-T skipped: 0 complete 2024–25 days in `data/breeze_1s`; needs ≥ 200.
- 0DTE-R2 waits: no complete expiry day before 14 Jul 2026 in `data/breeze_0dte`.
- BC-2 waits: 44 of 100 extension days complete. **Cycle 15's "37" was too low:** all 44 markers date from 22 Dec
  16:00 or later that afternoon, before cycle 15 ran, and the download log says `days_done: 44`.
- 0-DTE Step 0 and HP-15 already closed (cycle 6).

| Angle searched (search-result summaries read, not full papers) | Project Owner's check | Status |
|---|---|---|
| Afternoon block-deal window (14:05–14:20) moves NIFTY | New as an entry idea. NSE rules found (reference price = 13:45–14:00 VWAP); no index-impact study; deals are single-stock, negotiated, and side and size are unknown beforehand | Rejected: no evidence, no knowable side |
| Stop-loss cascades through round NIFTY levels (Osler, FX) | Already in RESEARCH_LOG; refused in A1 cycles 8 and 9 (BD family). A new Nasdaq order-book paper (arXiv 2610.34787) finds round levels attract more liquidity but do not last longer once depth is allowed for | Duplicate; no NIFTY evidence |
| USDINR moves lead NIFTY by minutes | USDINR already appears in earlier reports; no minute-level study found | No evidence |
| Mutual-fund cut-off times (13:30 / 15:00) cause index flow | Only rule explainers found; the cut-off dates the investor's money, not the fund's trades; fixed-clock drift already closed | Rejected: no evidence, no knowable side |
| Intraday index-option buying, net of costs (2026 papers) | One small Indian expiry-day call-buying study (median hold ≈ 22 min, median return 3.73 %); its own authors call it preliminary, costs not stated in the summary; 0-DTE family already tested here | Not a new mechanism |

Break-even re-checked: `charges_per_unit(150.2, 149.8, '2026-12-23')` = 1.0797 + spread 0.40 = ₹1.48 / unit.

Side effect found (code read): the shortened MR-1 exam download (`exam_fast.py`) saves only short windows in
`data/breeze_exam`, so it adds nothing to AJ-T's full-day count. The MR-1 exam will also open parts of 156 days, some of
which are AJ-T validation days.

Decision: **None qualifies** — nothing registered, nothing run, no α spent; 2024–25 validation set untouched.

## Standing schedule (owner, 16 Dec 2026: "ok keep agents running continuously")
The scheduled task `nifty-scalping-daily-research` now runs ONE agent-team cycle twice a day, at 19:02 and 02:02:
- pending items first (AJ-T when ≥ 200 history days exist; 0-DTE Step 0);
- then A1 research → A2 data check → A4 pre-registration review (veto) → A3 build → commit → single run → A4 / A5 review;
- each cycle is recorded here as "Cycle N".

The owner gets one line unless something passes. At most 3 agents run at a time, because of the account's 5-hour usage limit.

## Cycle 3 (16 Dec 2026, started 11:17; owner: "RUN THE AGENTS"; market open, light work)
| Claim | Project Owner's check | Status |
|---|---|---|
| A1: no new 2–20 min buy idea qualifies; 15 angles checked, 14 rejected (too few events, already tested, no data, regime flips, do-not variants). Size / volatility bets cannot pay on the 7-DTE contract: one-lot round trip ₹1.44 / unit at a ₹134 premium | **`costs.charges_per_unit(134.2, 133.8, '2026-12-16')` = ₹1.042 + ₹0.40 spread = ₹1.442.** Part AY's side-agnostic cells are negative in every hour and month (SCALP_RESEARCH.md:4257–4258) | CONFIRMED |
| A1: one untested mechanism, intraday periodicity "HP-15" (same 15-min slot repeats direction over 20 days; Heston–Korajczyk–Sadka 2010), pass odds ≈ 2 %, ≈ ₹800 / year / lot if real; draft only, Step 0 on allowed bench days first | — | Accepted as a long shot; Step 0 only; A4 must review before any registration |
| A3: built 0-DTE Step 0 (`ml_pipeline/research/zero_dte_step0/`), descriptive only; 13 synthetic tests | **Tests re-run: 13 / 13 OK. Code read: buy at the ask, sell at the bid, `charges_per_unit` dated, worse fill ±₹0.10, FUT / EQ / VIX dropped, days limited to 1 / 8 / 15 Dec, single-run and market-hours guards.** Entry second = decision second (no extra 1 s delay) — noted as a limitation for a descriptive check | CONFIRMED; code committed BEFORE its run |
| A5: live check of fixes B1–B3 and of the power change (running until ≈ 15:05) | pending | — |

Next: run Step 0 once after 15:45 (command in `agent_reports/2026-12-16_A3_cycle3_step0_build.md`); the 19:02 cycle runs it if not done.

## Cycle 4 (16 Dec 2026, from ~11:45; owner: "RUN CYCLE AGAIN"; market open, reading only)
| Claim | Project Owner's check | Status |
|---|---|---|
| A3: a net-ATM-label, cost-aware, monthly walk-forward, options-only model was already tested in substance by Part AX (NO_GO at 2–20 min); the missing pieces were tested in AL, AW, AR, AY, AZ — all null. No new model justified; prior ≤ 1 % | **Opened `ml_pipeline/research/model_v2/premium_dev_result.json`: Part AX, 76 days, 23,645 rows; unconditional CE / PE / RANDOM nets −1.18 to −1.60 / unit at every hold; model folds with edge vs same-row random ≈ 0** | CONFIRMED — model closed (registry row A3-C4: NOT RUN, covered) |
| A4 on HP-15: narrowly new; index-level literature exists and points the other way (Baltussen et al. 2021 JFE: same-slot effect does not aggregate to the market); A1's Step 0 gate too weak; validation as drafted REJECTED (≈ 200 trades vs its own 608–1,081 minimum); pass odds ≈ 1 % | **First scored bench day = 21st of 132 = 2026-06-12 (listed).** CANDIDATE_QUEUE.md:67 rejected fixed time-of-day drift: confirmed | Accepted |
| A4's Step 0 gate (all required): G1 slot-specific slope > 0 with day-clustered t ≥ 1.65; G2 ≥ 80 trades; G3 dev mean net ≥ +₹1.50 / unit; G4 beats a drift-only benchmark on the same entries and > 0 in both date halves. Alpha ledger for 2024–25 (AJ-T 2.5 %, HP-15 1.25 %, cap 5 %) | — | Adopted |

Decision: HP-15 Step 0 is built with A4's gate (rule frozen; no per-slot table, no other N or threshold) and run once
after 15:45; validation text is registered only if G1–G4 all pass.

## Cycle 5 (16 Dec 2026, from ~12:15; owner: "RUN CYCLE AGAIN"; market open, light work)
| Claim | Project Owner's check | Status |
|---|---|---|
| A1: execution alone cannot make a random-direction ATM buyer profitable. 1 lot at ₹134: charges ₹1.042 / unit = fixed ₹0.726 (brokerage + GST; only part that falls with lots) + proportional ₹0.316 (STT 0.201, exchange / fees 0.111, stamp 0.004) + spread ≈ ₹0.40. Even 10 lots + free mid fills lose ≈ ₹0.39 / unit | **40 × 1.18 / 65 = 0.726; 0.0015 × 133.8 = 0.201** | CONFIRMED |
| A1: with 5 lots and realistic passive fills the accuracy hurdle falls to ≈ 0.52–0.57 (2–20 min); no earlier result clears it on the premium (AL 0.50–0.52 on the premium, AE 0.385; AH, AJ negative even at 5 lots) | Numbers taken from the registry and cycle 1–4 checks | Accepted |
| A1: passive (limit) entry = Part W, WITHDRAWN by the owner on 2 Dec, on his do-not-re-propose list | **FAILED_EXPERIMENTS.md:33 and :70** | CONFIRMED — not run (even a perfect result would not make any candidate pass) |
| A2: both Step 0 runs are ready (0-DTE files 1 / 8 / 15 Dec ≈ 60 MB each, expiring contract recorded; HP-15: option_eod covers all 132 bench days, 28 expiry days, 88 scored days) | **Read-only query: option_eod has all 132 / 132 bench days** | CONFIRMED |
| A2: 2024–25 history: 222 days planned, 0 complete, 47 started (expiry days, index file only); only 175 non-expiry days exist, so HP-15's "≥ 200 non-expiry days" can never be met; AJ-T (expiry days included, per A4) can reach 200 | **47 early folders listed** | CONFIRMED — HP-15 validation threshold to be restated by A4 if Step 0 passes |
| A2: projected completion (if a batch runs every weekday): BC-2's 100 extension days ≈ 21 Dec; 100 non-expiry history days ≈ 7 Jan; all 175 ≈ 18 Jan (≈ 24 Dec / 25 Jan / 9 Feb at the observed 60 % of weekdays) | Projection only | UNVERIFIED (projection) |
| A2: spread ₹0.40 vs ₹0.30 is entirely the contract: A4 measured the expiring contract on expiry days (≈ ₹0.10–0.15), A2 the next weekly the app trades (≈ ₹0.60–0.70); ₹0.40 is right for app costs (paper entries paid a median ₹0.45) | Explanation consistent with both reports | Accepted — OPEN item 11 of cycle 1 closed |
