# Experiment registry — DRAFT (A1, 16 Dec 2026)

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
