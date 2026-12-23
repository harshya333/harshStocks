# V14 — NIFTY 50 Option-Buying Intelligence: Change Report

Date: 25 Nov 2026 · Scope: **NIFTY 50 index options, buying CE/PE only** (futures data is only *read* as an input;
nothing else is traded) · Everything is inside the existing app (`ml_pipeline` + the existing Decision panel).

## 1. Why this round
A correct NIFTY direction call does not pay an option buyer unless the premium beats time decay, IV changes and
costs. Until V13 every backtest converted index points to premium with "0.5 × move − 5 pts". V14 measures the
option side with **real option prices** and judges every strategy in **premium ₹ per lot**.

## 2. Data now collected (all free, automatic)
| Data | Source | Coverage now | Refresh |
|---|---|---|---|
| 1-min option premiums + 1-min OI, every near strike, all live weeklies + monthly | Angel One `getCandleData` + `getOIData` | ~1.75 M rows, 696 contracts, 6 expiries (Oct–Dec 2026) | daily after 15:45 (Angel deletes expired contracts after a few days) |
| End-of-day option chain (every strike/expiry: OHLC, settle, OI, ΔOI, volume, lot) | NSE F&O bhavcopy | 368 days (Jun 2025 → Nov 2026), 625 k rows | daily evening |
| FII / Client / Pro / DII positioning in index futures & options | NSE participant-wise OI | 368 days | daily evening |
| NIFTY futures intraday OI (was always 0 — the candle API never returns it) | `getOIData` | fixed; every 5-min bar | live |
| Option snapshots (LTP, OI, IV, bid/ask) for current + next weekly | Angel quote API | starts next session | every 5 min |
| India VIX daily | Angel One | since 2024 | daily |
Contract tokens are stored in `option_contracts`, so expired contracts remain fetchable while Angel still serves them.

## 3. Option pricing calibrated on real premiums (`option_pricing.py`)
* Black-76 on the forward (cost of carry measured: 6.7 %/yr).
* **Time decay: 75 % of each day's theta happens during market hours** (s = 0.75, fitted on 48 day-pairs of real
  1-min premiums so implied vol shows no systematic intraday/overnight drift). An intraday buyer pays most of a day's decay.
* ATM weekly IV ≈ **0.88–0.95 × India VIX** at every days-to-expiry, calibrated separately for CE and PE (368 days of bhavcopy); put skew for OTM PE up to 1.13×.
* Check vs real 1-min premiums (260 random trades, Oct–Nov): P&L correlation **0.95**; side bias in that window
  (model −1.5 pts too pessimistic on CE, +2.6 too optimistic on PE). End-of-day data shows no permanent CE/PE IV
  difference — the bias is monitored by the weekly refresh.

## 4. Every strategy re-scored in option P&L (368 days, ATM, nearest weekly, costs incl., per trade)
| Strategy | Trades | Expectancy | Per lot | Verdict |
|---|---|---|---|---|
| Random CE / PE entries | 23,809 each | −2.6 / −1.9 pts | −₹165 / −₹126 | what "no skill" costs |
| V12 ML model (walk-forward OOS) CE / PE | 20 / 9 | −4.1 / −2.0 | −₹267 / −₹132 | **no edge** |
| Movement stages (early/confirmed up/down) | 88–273 | −1.6 to −3.7 | | **no edge** |
| Perfect hindsight (upper bound) | ~7–8 k | +11 to +15 | | ITM1 > ATM > OTM1 when right |
| Option-P&L LightGBM (new: predicts ₹ P&L directly) | — | OOS correlation ≈ 0 | | **no skill** — not used for signals |

Single buys without a direction edge lose; high realised-vs-implied volatility reduces the loss but does not remove it.

## 5. The one setup that survived: ATC — Afternoon Trend Continuation (CANDIDATE)
**Rule:** at 15-min slots 12:00–14:30, if NIFTY has moved > 1 intraday-ATR from today's open AND today's realised
volatility ≥ 0.6 × the option implied volatility → buy the ATM option in the direction of the move (CE up / PE
down), nearest weekly (on expiry day → next weekly). Hold to **15:10**, premium stop **−35 %**. Max 1 trade/day.
Economic logic: index intraday momentum (documented in the literature) is strongest when the day is actually
realising the volatility options charge for — then the buyer is not over-paying for theta.

| | Trades | Win | Avg win / loss | Expectancy | Per lot | PF | Max DD / lot |
|---|---|---|---|---|---|---|---|
| All 359 days | 233 | 49 % | +48 / −33 pts | **+6.85 pts** | **₹445** | 1.41 | ₹26,943 |
| First half | 122 | 48 % | +40 / −27 | +5.1 | ₹329 | 1.36 | |
| Second half | 111 | 51 % | +57 / −40 | +8.8 | ₹572 | 1.44 | |
| Pessimistic pricing (s=1, spread 1 pt/side) | 233 | 46 % | | +3.4 | ₹223 | 1.19 | ₹34,113 |
| Real 1-min premiums (only 4 trades available) | 4 | | | +56.8 (model +58.3) | | | |
* Random CE/PE at the same moments: −2.85 pts → direction choice is not luck (permutation p < 0.005).
* Stable: positive at every threshold tested (0.5–3 ATR × vol-ratio 0.6–1.0); 6 of 7 quarters positive.
* **Weaknesses:** 95 % CI of the mean = [−0.1, +15.2] (not proven); median trade −1.7 pts — profits come from strong
  trend days (without the 10 best trades ≈ break-even); drawdown ₹27–34 k per lot; prices are model-based except 4 trades.
* **Status: CANDIDATE.** Shown live on the Decision panel; paper-traded automatically with **real bid/ask quotes**
  (`option_paper_trades`). It becomes a real BUY only after **30 real-quote paper trades with expectancy > 0 and
  PF ≥ 1.2** — and still subject to the data/risk/event/news vetoes.
* **Sizing:** one lot risks ≈ 35 % × premium × 65 (₹2.5–5 k). With the configured capital ₹1,00,000 and 1 % risk per
  trade, the plan shows 0 lots. To trade 1 lot at 1 % risk, capital of roughly ₹2.5–5 lakh is needed.

## 6. What changed in the app
* `ml_pipeline/option_history.py` — contract registry, 1-min option harvest, futures OI, bhavcopy, participant OI,
  daily after-close job, **weekly self-refresh** (Fridays: re-calibrate, rebuild dataset, re-check ATC on real prices).
* `ml_pipeline/option_pricing.py` — calibrated pricer (forward, session-theta share, IV ratio per side/DTE, skew).
* `ml_pipeline/option_backtest.py` — premium-based backtester (strike ATM/ITM1/OTM1 × expiry rule, real-vs-model check).
* `ml_pipeline/option_edge.py` — option-P&L dataset (7,538 decision slots) + walk-forward model (kept as research).
* `ml_pipeline/option_setups.py` — ATC live evaluation, option plan (strike, expiry, premium, IV, Greeks,
  break-even move, stop, exit, lots), real-quote paper trading, promotion rule, evidence builder.
* `decision_engine.py` — includes the ATC block; trade-plan premiums now come from the calibrated pricer;
  the old stage plan is marked SUPERSEDED when ATC points the other way.
* `api_server.py` — `/setups`, `/setups/paper`, `/options/research`; background ATC paper-trading loop.
* `live_data_feeder.py` / `db_manager.py` — futures OI fixed, snapshots for 2 expiries, daily option jobs.
* Dashboard — Decision panel: "Option setup — Afternoon Trend Continuation" section.

## 7. Commands
```
python -m ml_pipeline.option_history harvest | futoi | bhav <from> <to> | participant <from> <to> | refresh | status
python -m ml_pipeline.option_pricing calibrate
python -m ml_pipeline.option_backtest            # re-score every strategy in option P&L
python -m ml_pipeline.option_edge build | train  # option-P&L dataset + walk-forward model
python -m ml_pipeline.option_setups evidence     # ATC on model / pessimistic / real premiums
```

## 8. Not production-validated
No strategy has passed real-money validation. ATC is a promising candidate supported by model-priced history and
4 real-premium trades; the app paper-trades it with real quotes and will only promote it when the live evidence
meets the rule above. Real orders are never placed by the app.

## 9. Top dashboard signal now follows ATC (25 Nov 2026, user-approved)
* The big top signal (BUY CALL / BUY PUT / AVOID) is driven by the **ATC option setup**, not the V12 model.
  BUY appears only when ATC is ACTIVE (12:00–14:30 slots) or its paper position is open, always tagged
  **PAPER — candidate n/30** until ATC passes 30 real-quote paper trades (expectancy > 0, PF ≥ 1.2).
* Option card for ATC: entry, stop −35 %, "Hold to 15:10 — no target".
* V12 model: shown as an "info only" line and in the ML Ensemble panel (badge "INFO ONLY"); it never produces BUY.
* Removed the old fallback that produced BUY signals from untested heuristic rules when the ML server was offline —
  offline now means AVOID ("never guesses").
* Fixed: false STALE status (freshness 150 s → 450 s), RSI/ADX tiles showing 0, unverified "90–98 % accuracy" texts.
