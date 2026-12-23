# EXPERIMENT_REGISTRY.md — every scalping experiment, one row each

Created 16 Dec 2026 from Agent 1's draft (`agent_reports/2026-12-16_A1_experiment_registry_draft.md`), compiled from
SCALP_RESEARCH.md, FAILED_EXPERIMENTS.md and MODEL_PERFORMANCE.md. The Project Owner spot-checked it against
AGENT_REVIEWS.md cycle 1; rows marked UNVERIFIED were not confirmed. New experiments are added here **before** they run
(ID, pre-registration file, validation data) and completed when the verdict is in.

## New since 16 Dec 2026
| ID | Date | Hypothesis | Data | Verdict | Root cause | Reference |
|---|---|---|---|---|---|---|
| MOM-1 | 23 Dec | A learning algorithm (ridge / LightGBM) that buys a call while NIFTY rises (a put while it falls), 2–3 paper trades a day, from index inputs plus 17 inputs of the ten heavy stocks: how many go along, whether they run ahead, where their traded money flows (owner: "at least 2 to 3 trades … catching the rising momentum"). New reason against LH-1 / LH-2 / Part AW: stock prices and volumes over years. 8 versions, refitted every half-year on the past three years; search 2022 H1 – 2023 H1, one winner tested ONCE | Angel 1-min candles of 10 stocks Dec 2018 – Jun 2024 + 2026 (free, not downloaded at registration); FINAL = Jul 2023 – Jun 2024 estimated prices + used 2026 days with real option prices; PASS needs ≥ 2 trades a day and ≥ ₹50 a trade in both parts, luck p ≤ 0.01 | REGISTERED 23 Dec before any stock candle was downloaded; runs after 15:45 | — | `ml_pipeline/research/momentum.py` |
| BS-1 | 23 Dec | After a sharp 5-min NIFTY move, do the ten heavy stocks (how many moved, how heavy their traded volume) tell whether it turns back or goes on? (owner: "Yes, test it"). New reason against Parts AD / AF / Y: years instead of 9 days, real traded volume, only after a sharp move. 128 versions searched on Jan 2022 – Jun 2023, one winner tested ONCE | Angel 1-min candles of 10 stocks (free, not downloaded at registration); FINAL = Jul 2023 – Jun 2024 estimated prices + 123 used 2026 days with real option prices; Jul 2024 – 13 May 2026 never requested | REGISTERED 23 Dec before any stock candle was downloaded; runs after 15:45 | — | `ml_pipeline/research/big_stocks.py` |
| LH-4 | 23 Dec | Which version of "a fast move turns back" holds in 2022, 2023, 2024 H1 AND on real 2026 prices? (owner: "find the best rule, now find it"). 576 versions, neighbours must agree, luck priced for the family; the winner sits the MR-1 exam days once at luck p ≤ 0.0125 | LH-1 data 2022 – Jun 2024 + 123 used 2026 days with real option prices; a search, not a proof | **NO BETTER RULE.** 63 of 576 positive in all four periods, 11 eligible; the best is MR-1's own rule (5 min, size 1, speed 1.3, VIX ≥ 13, 20 min, ₹1,500 limit): 2022–24 +₹229 (n 262), 2026 real prices +₹477 (n 61, index-only signals); family luck p 0.0502 (limit 0.05), so no extra exam candidate. Described after the run: rank 1 of 576 on 2022–24 alone (family p there 0.22); average drops to ₹48 at speed ≥ 1.6 and ₹7 at ≥ 1.0, so the speed limit is a narrow edge | — | `ml_pipeline/research/best_fade.py` |
| LH-3 | 23 Dec | One check of LH-2's near miss (LightGBM, 20 min, one trade a day, trained Jul 2021 – Jun 2024), an exception to LH-2's closing rule (owner: "Yes, test it") | Real Breeze 1-s option prices, the 123 used 2026 days (14 May – 15 Dec); model never saw them | **FAIL, closed for good.** −₹181 a lot, n 118 (96 % of days), 41 % wins, both halves −182 / −180, worse than random sides (−82), luck p 0.75; 60 s later −142; estimated price of the same trades −159 (corr 0.97) | R2, R5: the 2022–24 skill did not carry into 2026 | `ml_pipeline/research/daily_trade_real.py` |
| LH-2 | 23 Dec | Is there a buy-only 10–20 min rule that trades on at least 80 % of days? (owner: "atleast one trade a day"). 452 versions, luck priced for the whole family; a search, not a proof | LH-1 data 2022 – Jun 2024 (already opened), index-priced | **NO DAILY RULE.** 300 of 452 versions traded on ≥ 80 % of days; 3 made money, average −₹129. Best: LightGBM, 20 min, one trade a day: +₹92 (mark was 100), n 567, 93 % of days, all three years > 0, family luck p 0.022. Described after the run: active days +164, calm −41; 2023 H2 −84, 2024 H1 +17; bought 1–2 min later +57 / +36; worst drawdown ₹34,017; 95 % range −21..+201. Not re-tuned; any check on new days needs the owner's yes | Direction skill is real but about as small as the costs | `ml_pipeline/research/daily_trade.py` |
| LH-1 | 22 Dec | Eight years of NIFTY minutes (owner: "Yes, start"). (a) The frozen MR-1 rule, descriptive. (b) A new 10–20 min buy-only rule: 96 simple rules, ridge and LightGBM, 100 versions, searched on 2016–2021 only; one winner tested ONCE on 2022 – Jun 2024 | Angel 1-min NIFTY / BANKNIFTY + daily India VIX, option prices estimated from the index; Jul 2024 – May 2025 not requested | **New rule: FAIL, closed.** Winner of 100 versions (ridge, 10 min; dev +₹175, n 367) made only +₹36 a lot on 2022 – Jun 2024 (n 205; 2023 −₹121; luck p 0.30). **MR-1 rule (blurred, index-priced): MIXED.** 2016–2021 −₹122 (n 767); 2022 – Jun 2024 +₹229 (n 262; 2022 +246, 2023 +424, 2024 H1 +105; luck p 0.004; 95 % range +18..+447; worst drawdown ₹19,659; 1–2 min late entry +271 / +300). The rule and its real-price exam are unchanged. Late entry, half-years and drawdown were description after the run | Market behaviour differs before and after 2022: fast moves continued in 2018–2021 and turned back in 2022–2026 | `ml_pipeline/research/long_history.py`, `data/research_long_history/final_report.json` |
| MR1-PAPER | 22 Dec | The frozen MR-1 rule shown live on the scalping page as paper trades (owner: "Yes, add it"), an owner exception to "add only what passes" | Live bid / ask from 23 Dec 2026 | RUNNING, NOT PROVEN. Descriptive only: it never counts as the MR-1 exam and the rule is never changed because of it. If the exam fails, it is removed | - | ml_pipeline/fade_live.py; live path reproduced 267 of 267 signals and 58 of 58 trades on the 123 old days, and 161 of 161 decisions from our own recorder (1-4 Dec) |
| MR-1 | 22 Dec | Does a sharp 5-min NIFTY move turn back? Buyer only, hold 20 min, active days only (previous VIX >= 13), official 1-min candles. Four versions max: V0 known rule (fast >= 1.3), V1 wider (fast >= 1.0), V2 three-input walk-forward score choosing fade / follow / NO TRADE, plus a Rs 1,500 loss limit. New reason against Parts V / AR / AW: only the extreme-speed state, three inputs | Build: the active ones of the 123 days used by 0DTE-R1 and NDF-1. Exam: 177 active non-expiry days (156 in Jul 2024 - May 2025, 21 on disk before 14 May 2026), unread by this rule | REGISTERED 22 Dec before any comparison, exam rules included (n >= 40, mean >= Rs 100, halves > 0, > random, stress > 0, luck p <= 0.025). BUILD RUN once 22 Dec 19:36 (code e6d2433), judged on 51 active days 24 Jul - 15 Dec 2026: **V0+limit frozen** (n 44, mean +Rs 803 / lot, 70 % wins, worst -Rs 1,673, drawdown Rs 3,067). V0 +Rs 882 (n 40, worst -Rs 2,957). V1 wider +Rs 113 (n 95), Rs 139 total without its best day. V2 score -Rs 101 (n 117): no skill. EXAM pending the download **Data amendment 23 Dec (owner: "Yes, shorten it"), before any price of the 156 days of 2024–25 was downloaded:** only the option seconds around possible signals are fetched (`exam_fast`: index-estimated size ≥ 0.7 and speed ≥ 0.9; 4,180 calls instead of about 20,000); identical trades on 69 used days; clock check pooled by month; the exam refuses if over 2 % of signals sit near the filter. Rule, days and pass marks unchanged | The gain sits only in the fastest moves; between 1.0 and 1.3 it is about zero or negative, a warning sign of a lucky corner | rules + code: ml_pipeline/research/move_reversal.py |
| NDF-1 | 22 Dec | The locked 0DTE-R2 fade rule on NORMAL days, buyer only: after a sharp 5-min NIFTY move (>= straddle-implied, realised/implied >= 1.30) buy the opposite ATM option of the nearest weekly expiry, hold 20 min, max 4 a day; Rs 0.25 a side slippage | Breeze 1-s, 110 non-expiry days 2026-05-14..2026-12-04 (used before by other rules, not fresh); normal days before 14 May not read | RUN once 22 Dec 17:36 (code c041e47, frozen before the run). **INCONCLUSIVE** (n 37 < 40; luck p 0.056 also misses 0.05): mean +Rs 696 / lot, 70 % wins, halves +533 (n 10) / +756 (n 27), random +45, opposite side -605, stress +676, total +Rs 25,735 over 110 days. After the fact: 4 Dec gave Rs 10,557 of the total; without the best 1 / 2 / 3 days +434 / +350 / +262; October (15 trades) about zero; worst trade -Rs 2,957 | Rule fires only about once in 3 days; needs about 115 more normal days for 40 trades. No re-tuning | rules + code: ml_pipeline/research/normal_day_fade.py |
| 0DTE-R2 | 22 Dec | One frozen rule from R1's after-the-fact hint, buyer only: after a sharp 5-min NIFTY move (>= straddle-implied, realised/implied >= 1.30) buy the opposite expiring ATM option, hold 20 min, max 4 a day | 19 unread dev expiry days 2026-05-19..2026-09-15 (10 downloaded and only checked for completeness, 9 not yet downloaded) | REGISTERED 22 Dec before any result on these days; runs once when all 19 are complete. PASS: n >= 15, mean >= Rs 100 / lot, both halves > 0, > random, stress > 0, luck p <= 0.10; n < 15 = INCONCLUSIVE; else FAIL and closed | - | rules + code: ml_pipeline/research/zero_dte_scalp2.py |
| 0DTE-R1 | 22 Dec | Expiry-day scalping, buyer only: after a NIFTY move over 5/15/30 min at least as big as the straddle implies, buy the expiring ATM CE/PE with the move (FOLLOW) or against it (FADE); optional gate realised/implied vol >= 1.30; hold 10/20 min; max 4 trades a day; 24 versions | Breeze 1-s expiring contract, 13 dev expiry days 2026-09-22..2026-12-15 (1, 8, 15 Dec seen in Step 0); other dev days and all validation days unread | RUN once 22 Dec 15:47 (code 322b6f9, frozen before the run). **NO LEAD**: the only version meeting the size, halves and cost rules (FADE-15m-NONE-hold20, n 50, +Rs 130 / lot) is explained by luck (p 0.69). FOLLOW lost in 11 of 12 versions; FOLLOW-5m-FAST -Rs 882 / -Rs 1,264 per lot. AFTER THE FACT, not a pass: FADE-5m-FAST +Rs 557 (hold 10, n 19) and +Rs 958 (hold 20, n 16), 9 days, both halves +, below the 20-trade minimum; luck p over all versions with n >= 15 is 0.016 (threshold changed after seeing the result) | Too few fast moves in 13 days; the fade hint needs a new pre-registered single-version test on unread dev days | rules + code: ml_pipeline/research/zero_dte_scalp1.py |
| ORB-J | 17 Dec | Owner asked to check github.com/jakeschincariol/day-trader-skill: its exact opening-range breakout (15-min range, first 5-min close above the high, stop = range middle, target 2R, flat by close; long only → ATM CE; PE mirror descriptive) on NIFTY | Stage 1 DB NIFTY 5-min/1-min ≤ 2026-12-15; Stage 2 Breeze 1-s ATM real prices 2026-05-14..12-04 | RUN once 17 Dec 15:27 (code 72e929b, frozen before the run). **FAIL**: Stage 1 index LONG 247 trades over 377 days, mean +0.047 R (t 0.58): target 23.5 %, stop 51 %, close 25.5 %; PE mirror +0.106 R (t 1.31). Stage 2 real ATM CE 92 trades: +₹28 / lot per trade (t 0.08, win 0.33), halves −₹372 / +₹429, 2× spread ₹0; PE mirror −₹180 / lot (89). No missing prices | R1, R2: breakout direction ≈ coin flip after the first 15 min | `data/research_orbj/report.json` | this row |
| TREND-1 | 17 Dec | Positional breakout, buyer only: close above the prior 20-day high → buy ATM CE; below the 20-day low → buy ATM PE; exit when the close breaks the opposite 10-day level; expiry ≥ 14 days, roll at ≤ 3 days | Stage 1 Yahoo NIFTY 2007–2026 (index); Stage 2 option_eod 2024-07..2026-12-15 | RUN once 17 Dec ~15:25 (code 2a44bda, frozen before the run). **FAIL**: Stage 1 index 217 trades, +0.055 %/trade, 2014–19 −0.107 % (CE side + in every era +0.37/+0.51/+0.94 %, PE side − in every era); Stage 2 options 29 trades, −₹7,426 / lot per trade (t −1.58, win 0.21), CE −₹15,420 (15), PE +₹1,139 (14), both halves negative; 2× −₹7,605. (10,5) −₹1,493, (55,20) −₹8,167. Trades spot-checked: P&L matches index moves; no missing prices | R9 (monthly ATM premium decay over ~12 days beats the breakout's average move), R5 | `data/research_trend1/report.json` | this row |
| VIX-1 | 17 Dec | Fear unwind, buyer only: when India VIX closes ≥ 1.15 × its prior-20-day mean, buy the ATM CE at the close, sell after 5 trading days; expiry after the exit day; one position at a time | INDIAVIX daily 2024-01..2026-12-14 + option_eod ≤ 2026-12-15 (spikes cluster in ≈ 8 episodes: small sample, stated in advance) | RUN once 17 Dec ~15:05 (code 8a919b3, frozen before the run). **FAIL**: 19 trades, +₹597 / lot per trade but t 0.13, win 0.37; first half +₹13,022, second half −₹6,652; 5 of 11 spike months positive (April–May 2025 carry it; March 2026 four losses −₹87,684). Always-CE −₹1,169. Index alone: 5-day return after a spike +0.73 % (up 59 %, 56 days) vs +0.07 % all days, but clustered in ≈ 8 episodes (significance UNVERIFIED). Data cross-checked vs Yahoo (Oct–Nov 2026 rally real) | R5 (episode-driven), R9 (CE premium eats the drift) | `data/research_vix1/report.json` | this row |
| VOL-1 | 17 Dec | Positional volatility timing, buyer only: buy ATM CE + PE at the close when straddle implied vol / last-10-day realised vol ≤ 1.0, sell both after 5 trading days; expiry after the exit day; one position at a time (owner 17 Dec: any timeframe). Flag: owner's 'Straddles (N)' ban was the intraday scalp; this is multi-day | option_eod bhavcopy ≤ 2026-12-15; dev 2024-07-08..2025-09-30; holdout 2025-10-01..2026-12-15 | RUN once 17 Dec ~15:10 (code b73bf86, frozen before the run). **FAIL**: holdout 29 trades, −₹824 / lot per trade (t −0.29, win 0.38); dev +₹3,659 (29, t 1.06, median −₹5,300). Signal does not forecast: corr(IV/RV10, later RV/IV) −0.03 to −0.06. Always-enter straddle loses −₹2,224 / lot per 5 days in holdout (buyers overpay for volatility). Grid cells flip sign dev↔holdout (noise). Note: IV uses calendar-day T, RV trading days (ratio scaled ≈ 0.8); a constant scale does not change the zero correlation | R9 (fair-to-expensive premium), no vol-timing skill at days | `data/research_vol1/report.json` | this row |
| AJ-T (draft) | 16 Dec | AJ 45-min straight path, exit after 15 min | Dev: 132 bench days (descriptive only); validation: 2024–25 history days (not yet downloaded) | NOT RUN — A4: ACCEPT WITH CHANGES (C1–C8, 2.5 % bound, ≥ 300 trades, today's charges); dev non-expiry +0.76/unit (217), CI lower < 0; pass odds ≈ 5–10 % | — | agent_reports/2026-12-16_A1_research.md §5.2 |
| 0DTE-S0 | 16 Dec | 0-DTE expiring ATM: implied vs realised vol, random-entry net (descriptive) | Recorder 1, 8, 15 Dec | RUN 16 Dec 17:26 (single run, git 50773ec). Gate NOT met for closing: pooled 10-min RV/IV ≥ 1.1 in 09:20–09:30, 10:00–10:30, 12:00–12:30 (3 days, pooled, not per day). Random-entry net all negative except PE 20 min +0.36 (3 days, one drift); random (CE+PE)/2 at 20 min ≈ −1.25/unit. Draft rule replay 3 trades, all lost (mean −22.54/unit). No clean validation data exist (V8, 0 days) → H0DTE-V cannot be validated now; not registered; owner decides | R1, R9 | agent_reports/2026-12-16_A1_cycle2_0dte.md §6 |
| HP-15 S0 | 16 Dec | Same 15-min slot repeats direction over 20 days (descriptive gate G1–G4) | 132 bench days (scored from 2026-06-12) | **FAIL** — single run 16 Dec 17:26 (git 50773ec): G1 slot slope t 1.58 < 1.65; G2 103 trades OK; G3 mean net +0.17/unit < 1.50; G4 halves −2.04 / +1.25 (needs both > 0). Closed; validation run is not made; its 1.25 % α stays unspent | R2, R9 | agent_reports/2026-12-16_A4_cycle4_hp15_review.md |
| H8 IV-shock (A1 c8) | 16 Dec | Past 10/30-min ATM IV change predicts the next 5–20 min IV change (continuation H8a / reversal H8b); buyer gains only if IV rises ≥ 0.127 vol pt | 140 allowed Breeze days 2026-05-14..12-04 (descriptive, A1 cycle 8) | **CLOSED before registration** — corr +0.005..+0.023; mean future IV change ≤ 0 in every decile; random-side net −1.18..−1.75 / unit in all 80 cells | R9, R1 | agent_reports/2026-12-16_A1_cycle8_research.md |
| H9a clock-tick flow (A1 c9) | 17 Dec | Algorithm orders at hh:00/15/30/45 (09:45–15:00) push the ATM premium, which then reverts | 140 allowed Breeze days 2026-05-14..12-04 (descriptive, A1 cycle 9) | **CLOSED before registration** — index activity +0.89 pt at ticks, but straddle change −₹0.03 [−0.08, +0.03]; after-tick random-side net −1.46..−1.62 / unit = off-tick | R9, R4 | agent_reports/2026-12-17_A1_cycle9_research.md |
| H9b strike-switch re-centring (A1 c9) | 17 Dec | When the nearest ATM strike changes, re-centring sellers depress the new ATM's IV, which recovers | same 140 days, 2,325 switches | **CLOSED before registration** — IV kink 0.00–0.01 vol pt (needs ≥ 0.127), no recovery; net −1.33..−1.42 / unit; every direction / month split negative | R9, R4 | agent_reports/2026-12-17_A1_cycle9_research.md |
| C1-DEV | 16 Dec | 30-min ATM IV change residualised on the index move (prior-20-day same-slot fit); z ≥ +1 → buy ATM PE, z ≤ −1 → buy ATM CE; clocks 10:15–13:15 every 30 min; hold 30 min (owner's research request, not a rule change) | D1 dev 2026-05-14..12-04 (Breeze ATM + DB 1-min spot, date ≤ 2026-12-04); D2 25 Nov–4 Dec fills only | RUN once 16 Dec 19:06 (code 7acdb76, committed before the run; pre-registered 18:50). Stage A passed (β < 0 in 91/91 fits, firing 0.292, IV NaN 0). 91 scored days (A4's 97 was high: 29 expiry days, not 23), 186 trades | **FAIL** — balanced accuracy 0.451 [0.385, 0.519] (PE 0.479, CE 0.424); trade − fade −₹1.10/unit; halves 0.499 / 0.403; months 1 of 5; net 1 lot −₹2.38 [−4.47, −0.19]/unit, worse than random side (−1.83). Not a reversed signal (CI covers 0.50; R7). C1 closed, no variant; no α reserved | agent_reports/2026-12-16_A1_cycle7_direction_30_60.md C1; A4 cycle7 review |
| C2 (DII buy-the-dip) | 16 Dec | CE only after a sharp 30-min fall | — | REJECTED by A4 before any run (R7 one-sided cut of failed fade rules AU/H3/P2-AV; ~195 trades) | R5, R7 | agent_reports/2026-12-16_A4_cycle7_c1_review.md §6 |
| STRUCT-L1 | 16 Dec | Strike (ITM2..OTM2) × hold (2/5/10/20/30/60/120 min/to 15:20) cost structure for a no-skill buyer; which constraint binds (descriptive, no PASS/FAIL, no α) | D1 Breeze 141 allowed days 2026-05-14..12-04; D2 recorder 25 Nov–15 Dec | RUN once 16 Dec 18:05–18:09 (git 3c3ba75). Descriptive, no PASS/FAIL. All 40 D2 (real-quote) random cells negative (best upper CI −0.90); no net CI above 0 anywhere. D1 'ATM' was forward-ATM (= spot ATM on 53 % of minutes; A4 cycle 7: p* moves ≤ 0.01, no conclusion changes; possible ≤ 2.5 % look-ahead in D1 all-entries rows UNVERIFIED). Coverage guard fired (65 % lost); A4: every D1 full-support row ≥ 10 min BIASED; frozen-rule 'none' labels at ≥ 60 min WRONG (0.52 accuracy fallback, unmeasured). Binding constraint: direction skill at every hold; strike moves p* ≤ 0.016; default strike ATM. A4: ACCEPT WITH CORRECTIONS | R1, R2, R9 | agent_reports/2026-12-16_A4_cycle6_protocol.md §4.1, A1 cycle6 §4 T1/T2 |
| A3-C4 | 16 Dec | Net-ATM-label cost-aware walk-forward model | — | NOT RUN — covered by AX / AW / AL / AR / AY / AZ (all null) | R1, R2, R4 | agent_reports/2026-12-16_A3_cycle4_model_novelty.md |


Agent 1 compiled this registry, one row per experiment. Sources:
- `docs/SCALP_RESEARCH.md` (Part headings and result lines; "SR:" gives the heading line number)
- `docs/FAILED_EXPERIMENTS.md` (FE)
- `docs/MODEL_PERFORMANCE.md` (MP)
- the forward-test running files, read-only

**Root-cause codes (FE §1):**

| Code | Root cause |
|---|---|
| R1 | Cost hurdle |
| R2 | Direction is predictable for seconds only |
| R3 | The index lags the options |
| R4 | Size is predictable, colour is not |
| R5 | Regime switching |
| R6 | 1-s feed blindness |
| R7 | Look-ahead / selection traps |
| R8 | No rule exit captures the move |
| R9 | The ATM premium is a fair bet before costs |
| OOS | Out of the owner's scope (selling, straddles, futures) |
| — | Infrastructure or not applicable |

UNVERIFIED means I could not confirm the item from the documents.

**Dates:** "Date" is the pre-registration date from the heading. For Q and V, the dates differ between SR and FE.

**Notes:** Part BH does not exist (no heading in SR). FE marks W and the Part AB opening family as "do not
re-propose".

## Registry

| ID | Date | Hypothesis (≤ 12 words) | Data (source, period) | Verdict | Root cause | Reference |
|---|---|---|---|---|---|---|
| A | 25 Nov | Five simple ATM buying rules (ORB, burst, fade, volume, straddle) | Angel 250 days + 30 sessions | FAIL (pre-registration; result in B) | R1 | SR:3 |
| A2 | 25 Nov | Declared deviation D1 to Part A | same | Deviation note, not a test | — | SR:49 |
| B | 25 Nov | Results of A: 0 of 5 rules pass | Angel 250 days | FAIL (nets −2.1 to −2.9 pts a trade) | R1 | SR:60; FE |
| C | 25 Nov | Round-2 variants H6–H7 | Angel history | FAIL (pre-registration; result in D) | R1 | SR:91 |
| D | 25 Nov | Round-2 results | Angel history | FAIL (H6B −3.13 out of sample) | R1 | SR:123; FE |
| E | 25 Nov | Engine design going forward | — | Design note | — | SR:140 |
| F | 25 Nov | Start order-flow recording | Angel live feed | Infrastructure | — | SR:149 |
| G | 25 Nov | Per-second data capture | Angel live feed | Infrastructure (ATM spread median ₹0.50) | — | SR:159 |
| H | 25 Nov | Exit and movement study, break-even tables | Recorder / Angel | Descriptive (gave the R1 hurdles) | R1 | SR:166 |
| I | 25 Nov | Order-flow scalping model (forward) | Recorder, forward | RUNNING (not judged) | — | SR:193; MP |
| J | 25 Nov | Order-flow pipeline built | — | Infrastructure | — | SR:219 |
| K | 25 Nov | Early looks + wider training data for I | Recorder | Amendment of I (running) | — | SR:230 |
| L | 25 Nov | ₹15 / ₹20 targets for I | Recorder | Amendment of I (running) | R1 | SR:258 |
| M | 25 Nov | LightGBM on 1-minute candles predicts direction | Angel 250 days | FAIL (skill = volatility) | R4 | SR:279/308; FE |
| N | 25 Nov | ATM straddle on predicted volatility | Angel history | FAIL | R1, OOS (straddle) | SR:322/348; FE |
| O | 25 Nov | Shorter schedule for I | Recorder | Amendment of I (running) | — | SR:362 |
| P | 26 Nov | OFI and aggressor features for I | Recorder | Amendment of I (running) | R6 | SR:381 |
| Q | 26 Nov (result 1 Dec) | Futures lead ATM options by seconds | Breeze 1-s, 60 days | FAIL (≈ −2 pts a unit; gross −0.17) | R1, R3, OOS (futures) | SR:407/463; FE |
| R | 26 Nov | Post-mortem of trades | Recorder | Descriptive only | — | SR:487 |
| S | 26 Nov | More raw data in the recording | Recorder | Infrastructure | — | SR:516 |
| T | 26 Nov | Heavy stocks, VIX, IV drift, 5-level OFI for I | Recorder | Amendment of I (running) | R6 | SR:534 |
| U | 29 Nov | Live order-flow engine, shadow mode | Recorder, forward | Infrastructure / shadow | — | SR:570 |
| S2 | 29 Nov | Record five book levels | Recorder | Infrastructure | — | SR:598 |
| V | 1 Dec (result 7 Dec) | Meta-labelling picks good P1 bursts | Breeze 1-s, 136 days | FAIL (post-burst direction ≈ 50 %) | R2, R7 | SR:614/696; FE |
| W | 1 Dec | Passive limit entry for I | — | WITHDRAWN by owner; do not re-propose | — | SR:707/747; FE |
| X | 4 Dec | Moment-start: 40-pt move within 5 min (forward) | Recorder, forward | RUNNING; 5 % success vs 45 % bar | R4, R7 (clock) | SR:752; MP |
| Y | 7 Dec | Direction from the full order book (v2) | Recorder | FAIL at Stage 0 | R3, R6 | SR:840/1063; FE |
| Z | 7 Dec | Outcome ledger: tradable-price labels, 4 classes | Recorder dev sessions | Reporting only (payoff tables) | — | SR:1090/1192 |
| AA | 7 Dec | Public option positioning predicts next-session regime | DB, 290 sessions | CLOSED (Holm p 0.24 / 0.85); do not re-propose | No separation | SR:1255/1353; FE |
| AB | 7 Dec | Opening half-hour direction | Breeze, 139 sessions | CLOSED (59.5 % < 68 %); do not re-propose | R1, R5 | SR:1434/1552; FE |
| AC | 8 Dec | Direction Engine from 10 option-chain inputs | Recorder, 9 sessions | STOP (0.500) | R3, R7 | SR:1639/1884; FE |
| AD | 8 Dec | Heavy stocks' executed trades give direction | Recorder | STOP (0.516) | R6 | SR:1763/1976; FE |
| AE | 8 Dec | Frozen LightGBM direction model (forward shadow) | Recorder, forward from 9 Dec | RUNNING; clean accuracy 0.385 over 3 counted sessions (15 Dec) | UNVERIFIED (not judged) | SR:2018; `data/lgb_shadow/running.json` |
| AF | 8 Dec | Price levels that hold in heavy stocks give direction | Recorder | STOP (0.394) | R6 | SR:2125/2227; FE |
| AG | 8 Dec | 30-min sweep and reclaim | Recorder | TOO_FEW, closed (0.305) | small n | SR:2260/2349; FE |
| AH | 8 Dec | Day memory: today's pushes decide follow or fade (forward) | Recorder, forward from 9 Dec | RUNNING; 23 trades, −₹0.81 a unit, edge +0.53 | UNVERIFIED (not judged) | SR:2368; `data/day_memory/running.json` |
| AI | 8 Dec | Day memory on history | Breeze bench, 132 days | FAIL (−1.26 vs random −1.31; acc. 0.474) | R2, R9 | SR:2523/2601; FE |
| AJ | 9 Dec | Straight 45-min path: slow institutional drift continues | Breeze bench, 132 days | FAIL (net −0.74; edge +0.54, 0.5 % point −0.46). **Possible false negative: exit mismatch** (A1 report §3 A1, §4) | R1, R8 (exit mismatch) | SR:2627/2703; FE |
| AK | 9 Dec | The day's trend carries into the afternoon | 226 dev days + untouched days | FAIL (0.525; halves −17.3 / +19.8) | R5 | SR:2739/2848; FE |
| AL | 9 Dec | Cost-hurdle Trade Gate; information-decay audit | Recorder, 8 days | No edge (EDGE_FOUND was a rule defect); NO TRADE right | R1, R2 | SR:2895/3004; FE |
| AM | 9 Dec | Direction after the P1 trigger | 261 sessions | UNCERTAIN (0.47–0.50) | R2, R7 | SR:3070; FE |
| AN | 9 Dec | What precedes a big clean move | Recorder, 11 days | NO_CANDIDATE; do not re-propose | R3, R7 | SR:3166/3232; FE |
| AO | 9 Dec | Real-premium profit check after an AE / AH pass | — | DORMANT (runs only after a pass) | — | SR:3287 |
| AP | 9 Dec | Pre-burst pressure and book events | Recorder, 102 bursts | NO_PREDICTIVE_VALUE; do not re-propose | R6, R7 | SR:3355/3459; FE |
| AQ | 10 Dec | Enter 1–3 min into a move | Recorder + Breeze 75 days | NO_EDGE (0 / 35); do not re-propose | R2, R7, R8 | SR:3514/3609; FE |
| AR | 10 Dec | Tell real starts from false starts in seconds | Breeze dev, 75 days | NO_GO; do not re-propose | R2 | SR:3670/3801; FE |
| P2 | 10 Dec | Day-memory paper practice signals (owner override) | Live, 10–15 Dec | SWITCHED OFF 15 Dec (−₹1,863 over 15 paper trades) | R2, R9 | SR:3835; MEMORY |
| AS | 10 Dec | Next 3 / 5-minute candle size forecast | Breeze dev + validation | **PASS** (size only; live panel) | — (R4 by design) | SR:3856/3931/3953 |
| AT | 10 Dec | Daily "hint before big moves" report | Recorder | Reporting only | — | SR:3981/4024 |
| AU | 10 Dec | What differs before big moves; stretch-fade; mode persistence | Recorder 7 days; Breeze 76 dev days | FAIL (stretch-fade AUC 0.506 on history) | R5, R2 | SR:4045; FE |
| AV | 10 Dec | Audit of P2 / Day memory by market type | Breeze, 73 days | No edge (−1.23; FOLLOW in chop −3.55) | R2 | SR:4097/4107; FE |
| AW | 10 Dec | LightGBM predicts CE / PE net directly | Breeze, 76 days, walk-forward | NO_GO (−1.36 vs random −1.37) | R2, R9 | SR:4127; FE |
| AX | 10 Dec | Premium model with 2–20 min time exits, no stop | Breeze, 76 days | NO_GO (−1.23 to −1.62) | R9 | SR:4188; FE |
| AY | 10 Dec | Volatility-burst buy, 15-min hold | Breeze dev | Stage 1 FAIL (−0.24) | R9 | SR:4225; FE |
| AZ | 10 Dec | 30–120 min holds | Breeze, 76 days | NO_GO at every horizon | R9, R5 | SR:4267; FE |
| BA | 10 Dec (history phase 15 Dec) | Free Breeze history extension + reserved block | Breeze downloads (174 extension + 222 days 2024–25) | Infrastructure (in progress; owner tokens) | — | SR:4288/4815 |
| BB | 10 Dec | Whole option chain before move onsets | Recorder 11 days, 207 onsets | NO trade signal (whole-day normalisation look-ahead) | R2, R7 | SR:4304/4341; FE |
| BC | 10 Dec | 10-min range warning: trade CE+PE / single leg | Breeze, 76 dev days | Warning CONFIRMED; trading NO_GO | R9, R5, OOS (straddle) | SR:4369/4390; FE |
| BC-2 | queued | Range-warning re-check on extension days | Breeze 174 extension days (protected) | PENDING (queue rank 1) | — | CANDIDATE_QUEUE |
| BD | 10 Dec | Previous-day OI walls decide follow or fade | 144 days, 1,488 triggers | NO_GO at direction stage (0.44 / 0.43) | R2, R5, small n | SR:4407/4480; FE |
| BE | 14 Dec | AE-money forward reading + correct STT (Amendment C) | Recorder, forward from 15 Dec | RUNNING (day 1: −₹5.22 a unit) | UNVERIFIED | SR:4497 |
| BF | 14 Dec | Sell the ATM straddle intraday with leg stops | Breeze dev | NO_GO | OOS (selling) | SR:4565/4623 |
| BG | 14 Dec | Sell the ATM straddle overnight | Breeze / bhavcopy dev | NO_GO | OOS (selling) | SR:4643/4685 |
| BH | — | Does not exist (no heading) | — | — | — | — |
| BI | 14 Dec | Selling search on closes only | Bhavcopy Jun 2025 – Dec 2026 | FAIL (holdout bootstrap 2.5 % −₹406) | OOS (selling) | SR:4727/4737 |
| BJ | 14 Dec | Sell the straddle the night before expiry, unseen data | — | CANCELLED | OOS (selling) | SR:4749/4763 |
| BK | 14 Dec | Buy CE+PE when the range warning is ON | Breeze Sep–Nov, 56 days | NO_GO (−₹139 a trade) | R1, OOS (straddle) | SR:4770/4780; FE |
| BL | 14 Dec | Buy ATM CE / PE for 1–5 days on a daily signal | Bhavcopy Jun 2025 – Mar 2026 | NO_GO at dev | R5 | SR:4790/4805; FE |
| BM | 15 Dec | Expiry day: buy in the day's direction at 15:00, sell 15:25 | Breeze 47 expiry days, Jul 2024 – May 2025 (holdout) | FAIL (0.28; −₹207 a lot) | R5 | SR:4823/4845; FE |
| BN | 15 Dec | One-day buys: 200-day trend, month turn | Yahoo 2007–24; bhavcopy 2024–26 | FAIL (TOM −₹838 a lot on real prices) | R5 | SR:4868/4918; FE |
| BO | 15 Dec | One-day CE after panic days, streaks, pre-holiday | Yahoo 2007–24; bhavcopy 2024–26 | FAIL (pre-holiday −₹2,280 a lot) | R5 | SR:4938/4971; FE |
| BP | 15 Dec | Expiry day: buy an option cheap against the settlement average | Breeze 47 expiry days, 2024–25 | FAIL (TOO_FEW: gap on 2 of 47 days) | R9 | SR:4986/5047; FE |
| BQ | 15 Dec | Closing auction (first rules): buy CE 15:15, sell 15:30 | Breeze 42 dev days, Aug–Sep 2026 | FAIL at dev (always-CE −₹301 a lot) | R1, R9 | SR:5063/5114; FE |
| BR | 15 Dec | Closing auction (today's rules): buy CE 15:29:59, sell 15:44:50 | Breeze 1-s, 6 days, 7–14 Dec | NO_GO | R9 | SR:5134; FE |
| Order-flow forward (I/K/L/O/P/T) | 25 Nov → | Frozen order-flow model forward test | Recorder, forward | RUNNING (not judged) | UNVERIFIED | MP |
| Trade Gate forward (AL) | 10 Dec → | Cost-hurdle gate trades only above the hurdle | Recorder, forward | RUNNING; 0 trades so far | — | MP:40 |
| AJ-T (draft only) | not registered | AJ's state with a 15-min time exit on new data | Proposed: BA 2024–25 history days | NOT REGISTERED (owner decides) | — | A1 report §5.2 |

## Counts (from the rows above)

| Category | Count | Parts |
|---|---|---|
| Buy-side direction or money tests with a verdict | 39 | B/D, M, Q, V, Y, AA, AB, AC, AD, AF, AG, AI, AJ, AK, AL, AM, AN, AP, AQ, AR, AU, AV, AW, AX, AY, AZ, BB, BC, BD, BK, BL, BM, BN, BO, BP, BQ, BR, P2, N |
| Passes | 1 | AS (size, not direction) |
| Running forward | 5 | AE, AH, BE, order-flow, X, plus the Trade Gate forward check |
| Out-of-scope selling | 4 | BF, BG, BI, BJ |

The passes and failures in the first row are A1's count from the rows. UNVERIFIED: whether every amendment of I
(K, L, O, P, T) is still active inside the running order-flow test.
