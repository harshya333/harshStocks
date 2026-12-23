# MODEL_PERFORMANCE.md — what every model or rule has actually shown

Last updated: 10 Dec 2026, 03:10. Numbers are copied from the reports named in each row; nothing is estimated.
"Per unit" = ₹ per option unit (one lot = 65 units). All option nets are after spread, slippage and charges.

## 1. Honest headline

- **No direction method has a validated edge on ATM CE/PE.** Every completed out-of-sample test lost money after costs
  (`FAILED_EXPERIMENTS.md`).
- **One validated forecast exists: candle SIZE (Part AS).** It is not a trading signal.
- **NO TRADE is the best-supported decision:** it avoided an average −₹1.05 to −₹1.26 a unit at every horizon
  (Part AL).
- The P2 practice signals were **switched off on 15 Dec 2026 at 17:14** (owner: "Yes, remove it"). They were NOT
  VALIDATED and lost −₹1,862.80 over 15 paper trades. The P1 alerts are **practice only, NOT VALIDATED**.

## 2. Validated (out-of-sample, pre-registered)

| Model | What it predicts | Development (out-of-sample) | Independent validation | Status |
|---|---|---|---|---|
| Part AS Model B (`candle_range.py`) | Size (high − low) of the 3-min / 5-min candle in progress | Breeze Jun–Aug, 65 days: ρ 0.63, band coverage 57 %, skill 31 % vs time-of-day | Recorder 25 Nov – 9 Dec, 11 days: ρ 0.46–0.47, coverage 58–60 %, skill 26 % | PASS; live panel from 10 Dec; forward log `data/candle_range/` |

## 2b. Closed on 10 Dec (development, unseen months)

| Model | Unseen data | Result |
|---|---|---|
| Part AW Model v2 (CE/PE net regressors) | Breeze Jul + Aug | −₹1.36 a unit, 4,072 trades; random −₹1.37 |
| Part AX premium model, 2–20 min holds | Breeze Jul + Aug | −₹1.23 to −1.62 a unit |
| Part AY volatility-burst buy, 15 min | Breeze Jun–Aug (causal threshold) | −₹0.24 a unit, 136 trades |

## 2c. Closed on 14 Dec (selling route, development stage)
- Part BF, 09:20 short ATM straddle with a per-leg stop (Breeze, 14 May–31 Aug 2026, 75 days): **NO_GO**. SL25 −₹148 per lot per day; SL50 +₹19 per lot per day with a 1.25 % point of −9.48 per unit, positive in 2 of 4 months.
- Part BG, overnight short ATM straddle, close to next open (bhavcopy, Jun–Dec 2025, 147 nights): **NO_GO**. −₹56 per lot per night, positive in 3 of 7 months.

## 3. Forward tests running (no verdict yet; judged only at their pre-registered looks)

| Test | Started | Counted so far | Running numbers (description only) | Judged | Source |
|---|---|---|---|---|---|
| Part AE frozen LightGBM direction | 9 Dec | 1 of 10 | Clean rows 33, accuracy 0.606; 6 episodes; pipeline 2 trades | Looks at 10 (about 22 Dec) and 20 sessions. PASS needs ≥ 0.58 with bootstrap > 0.52, both halves ≥ 0.55, pipeline net > 0, ≥ 60 episodes | `data/lgb_shadow/running.json` |
| Part AH Day memory | 9 Dec | 1 of 10 | 9 trades, mean net +₹0.44 / unit, edge vs random +₹1.14 | Looks at 10 and 20 sessions; ≥ 60 trades, net > 0, 0.625 % bootstrap point of edge > 0, both halves | `data/day_memory/running.json` |
| Part AL Trade Gate (forward) | 10 Dec | 0 | — | ≥ 30 trades on ≥ 5 days, net > 0, day-bootstrap 5 % point > 0 | `ml_pipeline/models/trade_gate/` |
| Order-flow model (Parts I/K/L/O/P/T) | 25 Nov | 5 test sessions | Status NOT_ENOUGH_TEST_SESSIONS | First look after 10 test sessions | `ml_pipeline/models/orderflow_model_report.json` |
| Part AT hint check (reporting only, no verdict) | 10 Dec | 7 days (2–10 Dec) | 47 big moves: y20 lean pointed right 11, wrong 4, none 32. PE-lean minutes: down move 17.1 % vs base 8.8 %, up 6.0 %; CE-lean: up 14.7 % vs base 7.8 %. Mostly a day-long tilt; about 5 lean days | No pass/fail; any use needs its own pre-registration | `ml_pipeline/models/move_hints/move_hints_report.json` |
| Part X moment-start (40 pts in 5 min) | 2 Dec | 5 test sessions | 20 signals, success 5 % (older half 7 %, newer 0 %); pass bar 45 % (break-even about 27 % before option costs) | Looks at 10, 20, 30 test sessions; ≥ 30 signals, ≥ 45 % success in both halves; FAIL if not passed by 30 | `ml_pipeline/models/moment_start/moment_start_report.json` (caught up 10 Dec 02:40; had not run since 7 Dec) |

Prior history for the forward tests (so expectations stay honest):
- Part AH's rule failed on 132 Breeze days (Part AI: net −₹1.26 vs random −₹1.31).
- Part AE's inputs failed in Part AC (0.500 first-row); only its LightGBM description (0.59–0.61) was promising.
- Part X: 1 of 14 signals hit before 7 Dec, and 13 of 14 fell at 09:20–09:49 (the clock, not skill).

## 4. Paper trading record (`scalp_paper_trades`)

| Strategy | Period | Trades | Wins | Net ₹ (total) | Note |
|---|---|---|---|---|---|
| PRACTICE P1 (movement alert, side from EMA) | to 9 Dec | 54 | 27 | +611.39 stored — **RESTATED 16 Dec: −537.59 without outage trade #38 (+1,148.98, booked as TARGET 25 min after its time exit), −889.13 at dated STT** (A5 audit) | Stopped 9 Dec: Part AM showed direction after the trigger is 0.47–0.50. Small sample, not evidence |
| PRACTICE P2 (Day memory) | 10–15 Dec | 15 | 6 | −1,862.80 | Owner's paper-practice override, NOT VALIDATED. Switched off 15 Dec 17:14 (owner: "Yes, remove it"); −₹1,911 at dated charges |
| SHADOW H6B | late Nov | (closed rows kept) | — | — | Retired; Part D had failed it |

## 5. Break-even references (what a direction signal must beat)

| Trade shape | Needed accuracy | Source |
|---|---|---|
| ₹10 target / ₹10 stop / 5 min, ATM | about 59 % | Part H |
| ATM round trip at 2–10 min horizons | 64–79 % | Part AL |
| After a volatility filter, a clean 40-pt move follows | about 59 % (62.5 % after 09:45) | Part Z |
| Opening half hour, perfect side | +₹2.79 / unit; break-even about 68 % | DIRECTION_RESEARCH.md |
| What the data shows | 54–60 % for seconds to 2 min, then about 50 % | Part AL |

## 6. How to update

- After each daily scoring run (task `nifty-forward-test-scoring`), refresh section 3 from its report.
- After a look report, move the test to section 2 (PASS) or to `FAILED_EXPERIMENTS.md` (FAIL).
- Paper trades: refresh section 4 from `/scalp/signal` → `practice`.

## 10 Dec 2026 — 10-minute range warning (Part BC)
| Item | Data | Result |
|---|---|---|
| Warning (move likely in next 5 min) | Recorder 11 days (found), Breeze 76 days (confirmed) | AUC 0.67–0.72 / 0.73–0.75; every month ≥ 0.63; direction-free |
| CE + PE when warning ON (p90, 15–20 min) | Breeze, walk-forward thresholds | −₹0.14 / +0.30 per unit, but bootstrap 5 % ≈ −2.3 and August negative: not validated |

## 10 Dec 2026, evening — Part AE in the causal pipeline view (audit, read-only; `DATA_MODEL_AUDIT_2026-12-10.md`)
| Item | Data | Result |
|---|---|---|
| LightGBM, leave-one-session-out, all 2,309 `RV_HIGH` moments, ≤ 1 trade / 300 s | 9 development sessions (Part AC) | **+₹3.63 a unit**, 52 trades, session-bootstrap 95 % +0.51 to +6.41; random −1.00; 5 of 8 sessions positive; leave-one-day-out +2.38 to +4.31 (old 0.10 % STT; about +3.5 at 0.15 %). Development only; best of ~17 descriptions |
| Frozen model forward (Part AE) | 2 counted sessions (9–10 Dec) | Accuracy 0.327 on 153 clean rows; pipeline 8 trades −₹6.49. Too few to judge; looks unchanged |
| Headline 0.59 | Clean (hindsight) rows only | Not the live number; 65 % of detector moments have no clean move |
| Stress checks (same 52 trades) | Development | At 0.15 % STT +₹3.54; shuffle test p = 0.0015 (≈0.03 after ~17 descriptions); not CE drift (always-CE +0.76); robust to dropping any day. AE's registered accuracy rules now pass only 0.14–0.17 even at 0.59 true accuracy; a money-first companion test ("AE-money") is proposed in `FINAL_PLAN_2026-12-10.md` V3 (awaits owner yes) |
