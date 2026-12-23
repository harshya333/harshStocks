# V13 — Market Intelligence & Decision Support: Change Report

Date: 24 Nov 2026 · System: NIFTY index options (5-min) · Data: 368 trading days (Jun 2025 – Nov 2026), 27,329 clean 5-min bars
All backtests: decision at a CLOSED candle, entry at the NEXT candle's open, 5 NIFTY points round-trip
cost (brokerage + taxes + slippage + theta at delta 0.5), thresholds fixed on the first half of the days (H1)
and judged on the second half (H2).

## 1. Where the project stood before this round (V12)
| Area | State before V13 |
|---|---|
| ML model | Leak-free, walk-forward; out-of-sample AUC ≈ 0.50 → **no edge**, flagged UNVALIDATED |
| Signal timing | Early (median 0.4–0.8 ATR into a move vs 1.7 ATR in V11) |
| Data feed | Candle-close aligned, futures roll, holiday detection |
| Prices / OI | Fixed earlier today (Market Quote API) |
| Scenarios, news, macro, institutional, regime, entry/exit plans, risk engine | **Missing or rule-of-thumb only** |
| Paper trades | **Never closed** (exit function never called) → daily-loss limit could never trigger |

## 2. Requirement status after V13
| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Best / base / worst scenarios + NO-TRADE | **Implemented** | Empirical, from similar historical bars; calibration measured (§4) |
| 2 | News analysis | **Implemented (context + veto)** | Free sources; classified; market reaction checked; cannot be backtested (no free archive) |
| 2 | Indian macro / global / institutional | **Implemented (context)** | India VIX, 11 sector indices, NIFTY-50 breadth, US futures, DXY, USD/INR, Brent, gold, US10Y, Asia, FII/DII, bulk/block deals, event calendar |
| 3 | Early movement detection (5 stages) | **Implemented + validated** | Early / Confirmed / False-break / Exhaustion / Reversal, each with its measured history |
| 4 | Entry/exit: aggressive & conservative entry, confirmation, SL, T1–T3, R:R, holding, invalidation, exit advice | **Implemented** | Exit advisor: HOLD / BOOK_PARTIAL / MOVE_STOP / TIGHTEN / EXIT; "do not add" |
| 5 | Regime: trend / sideways / high-low vol / event-driven / rotation / risk-on-off | **Implemented** | Intraday regime validated for edge (none); risk-on/off & rotation = context only |
| 6 | Prediction quality | **Evaluated** | Nothing added that did not prove itself; see §4 |
| 7 | Risk: sizing, max risk, daily loss, drawdown, streak, emergency shutdown, R:R filter | **Implemented** | Paper-trade ledger now closes trades so limits actually work |
| 8 | Real-time data quality | **Improved** | Freshness labels everywhere; stale ⇒ NO TRADE; bad-candle guard; EOD reconciliation |
| 9 | Validation vs previous version | **Done** (§4) | |
| 10 | Paid / major additions | **Not added — need your approval** (§6) | |
| — | "For every stock" | **Partial** | Engine built for NIFTY (your instrument). Per-stock version needs per-stock data + fundamentals (§6-E) |

## 3. What was built
* `ml_pipeline/market_state.py` – movement stages + intraday regime (shared by backtest and live).
* `ml_pipeline/market_context.py` – sectors, VIX, breadth, global, FII/DII, risk appetite, option-chain OI walls/PCR. Every value tagged LIVE / DELAYED / EOD / STALE.
* `ml_pipeline/news_events.py` – RBI, NSE announcements & results calendar, ET, BS, Mint, Moneycontrol, Google News; taxonomy of 25 event types; polarity from the equity perspective (crude ↑ = bad, rupee ↓ = bad); source credibility; **market-reaction check** (REFLECTED / MARKET_DISAGREES / NO_REACTION / PENDING); event calendar `ml_pipeline/data/events_calendar.json`. Labelled test set: `python -m ml_pipeline.test_news_classifier` (20/20).
* `ml_pipeline/decision_engine.py` – data-quality → risk → event/news veto → regime → stage → model → scenarios → plan → sizing; `exit_advice()` for open positions; `python -m ml_pipeline.decision_engine fit` rebuilds scenario + setup-edge tables.
* `ml_pipeline/research_v13.py` – all validations below (`stages`, `exits`, `regimes`, `risk`, `events`).
* API: `/decision`, `/context`, `/news`, `/risk`, `POST /position/advice` (proxied as `/api/ml-signal?ep=…`).
* Dashboard: new **Decision Support** panel; header "LIVE" now reflects real data freshness.
* Fixes: paper trades now close on every new candle (index-based stop/target); 9 corrupted stored candles removed (NSE closing-session artefacts); feeder no longer stores half-formed 15:15/15:20 bars and reconciles each day after 15:31; load-time bad-candle guard; WebSocket retry loop disabled when the price-stream proxy is absent.

## 4. Validation results — what improved and what did not

### 4.1 Movement stages (1.2 ATR target / 0.7 ATR stop / 30 min, net of costs, pts per trade)
| Stage → trade | H1 avg (win) | H2 avg (win) | vs random bar |
|---|---|---|---|
| Random bar, buy CE | −5.2 (36%) | −5.8 (35%) | baseline |
| Random bar, buy PE | −4.9 (37%) | −3.8 (40%) | baseline |
| EARLY_UP → CE | −5.6 (34%) | −9.0 (31%) | **worse** – breakout buying is a trap here |
| CONFIRMED_UP → CE | −3.4 (35%) | −7.4 (32%) | no better |
| REVERSAL_UP → CE | −9.0 (25%) | −10.4 (29%) | **much worse** – bottom-picking loses most |
| EARLY_DN → PE | −2.6 (43%) | −5.9 (38%) | no better |
| CONFIRMED_DN → PE | −2.2 (46%) | −5.5 (39%) | no better |
| FALSE_BREAK_UP → PE (fade) | −5.0 (35%) | −3.7 (40%) | ≈ random |
| EXHAUSTION_UP → PE (fade) | −2.5 (40%) | −5.4 (38%) | no better |
**Verdict:** no stage has a positive, stable edge after costs. They are used as **warnings / NO-TRADE evidence**, never as triggers. (Small high-volume subsets looked positive, n ≤ 11 — too few to trust.)

### 4.2 Exits (same entries, fixed V12 barrier vs managed T1/T2/T3 + breakeven + trailing)
Win rate rises (e.g. EARLY_UP H1 34% → 43%, CONFIRMED_DN H1 46% → 51%) but **expectancy is unchanged** (±0.5 pts). Managed exits are kept for risk control and smoother P&L, **not** as a profit improvement.

### 4.3 Regimes
No regime (trend up/down, range, high/low vol) turns any stage profitable (only a 10-trade anomaly). Regime is used to **adapt or veto** (e.g. low volatility ⇒ NO TRADE), not to create trades.

### 4.4 Risk rules (stream of EARLY+CONFIRMED trades, 689 trades)
| Rule | Trades | Avg pts | Total pts | Max DD pts |
|---|---|---|---|---|
| None | 689 | −5.5 | −3,785 | 3,802 |
| Daily cap 60 pts | 669 | −5.7 | −3,784 | 3,801 |
| Stop after 3 losses | 653 | −5.7 | −3,693 | 3,710 |
Risk rules **cannot rescue a negative-edge strategy**; the only effective protection is not trading it — which is what the engine now does.

### 4.5 Scheduled macro events (daily NIFTY range)
Normal day 0.83% · FOMC next session 0.81% (n=12) · RBI MPC day 0.95% (n=4) · Union Budget 3.43% (n=1).
FOMC/RBI were largely priced in; Budget-type events are not ⇒ engine blocks trades ±30/15 min around HIGH-impact events.

### 4.6 Scenario model calibration (fit on H1, tested on H2)
* 10–90% band contained the actual 30-min outcome **80.0%** of the time (target 80%) ✅ — ranges are trustworthy.
* Target-hit probability Brier 0.2363 vs constant 0.2351 ❌ — conditioning adds no skill; shown as **base rates**.

### 4.7 ML model (V12, retrained on cleaned data)
OOS AUC CE 0.500 / PE 0.523; holdout not profitable ⇒ **UNVALIDATED** (paper only).

### 4.8 Version comparison (holdout / out-of-sample)
| | V11 | V12 | V13 |
|---|---|---|---|
| Signal lateness (median run before entry) | 1.7 ATR | 0.4–0.8 ATR | same + exhaustion/late warnings |
| Duplicate signal logging | up to 65×/candle | 1×/candle | 1×/candle |
| Expectancy after costs | negative (unmeasured) | negative, measured | negative ⇒ **NO TRADE enforced** |
| Data shown as live when stale | yes | partly | **no** |
| Risk limits effective | no (paper trades never closed) | no | **yes** |
| Explains why the market moves | no | no | **yes** (sectors, breadth, flows, global, news + reaction) |
Sharpe ratio is not reported: every candidate strategy has negative expectancy, so it is negative and uninformative.

## 5. How to read the dashboard
Decision Support shows ACTION, then every NO-TRADE reason. The plan is always shown; while it says
**HYPOTHETICAL — not a signal**, it is for learning/watching only. A real BUY appears only when a
setup or the ML model passes out-of-sample validation (`models/setup_edges.json`, `nifty_metrics.json`).

## 6. Additions that need your approval (not implemented)
See the closing message in the chat for full details (need, benefit, mandatory/optional, alternatives, cost, changes):
A. ~~Angel One WebSocket tick stream~~ — **implemented**, see §6A.
B. LLM news understanding (paid API, small cost).
C. Historical option-chain/OI data (paid) — to test OI-based edges now instead of waiting.
D. Historical news archive (paid) — to backtest news impact.
E. Per-stock coverage incl. fundamentals (data source + scope change).

## 6A. Option A implemented — real-time tick stream (approved 24 Nov 2026)
* `ml_pipeline/tick_stream.py`: Angel One SmartAPI WebSocket 2.0 (free). Subscribes NIFTY + India VIX
  (quote), NIFTY near-month future (snap quote: volume, OI) and ATM ±2 CE/PE (snap quote: LTP, OI,
  best bid/ask; re-centred when ATM moves). Heartbeat 10 s, exponential back-off reconnect, 30 s
  silence watchdog, holiday detection, runs 09:00–15:40 only. Builds 1-min bars from fresh ticks
  (`ONE_MINUTE_TICK`); REST 1-min bars (`ONE_MINUTE`) are still collected as the official record.
* Dependency added: `websocket-client==1.8.0` (the library Angel One's own SDK uses).
* API: `/stream/status`, `/stream/live`. Dashboard prices come from ticks when live (REST only as
  fallback); Decision panel shows tick age and a LIVE strip: move since last close, whether the
  confirmation level is crossed now (early warning), whether the stop level is breached now.
* Shared Angel session is now thread-safe (no concurrent logins).

### Speed validation (252 days of official 1-min bars, same exits on 1-min data, 5-pt cost)
| Entry | Trades | Avg net pts | Win % | PF |
|---|---|---|---|---|
| A — wait for the 5-min candle close (current) | 361 | −6.6 | 35% | 0.49 |
| B — act on the first 1-min close beyond the range (tick speed) | 2,157 | −5.5 | 37% | 0.57 |
When both fire on the same move, B enters a median 1 minute earlier at a price 1.65 pts better on average.
**Verdict:** speed improves entries by ~1–1.5 pts but does not create an edge (gross ≈ −0.5 pts before
costs). The stream's value is reliable real-time prices, instant stop/confirmation alerts and the option
tick/OI record for future models.

## 7. Commands
```
python -m ml_pipeline.research_v13 stages|exits|regimes|risk|events   # re-run validations
python -m ml_pipeline.decision_engine fit                             # rebuild scenario + edge tables
python -m ml_pipeline.train                                           # retrain + validate ML model
python -m ml_pipeline.test_news_classifier                            # news classifier test set
```
