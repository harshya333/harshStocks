# Scalping research — NIFTY 50 CE/PE buying

## Part A — Pre-registration (written 25 Nov 2026, committed 10:34 as 1b0e59a — BEFORE any test was run)

Everything in Part A is fixed before looking at results. Parameters are not tuned afterwards; any later
change must be declared as a new hypothesis and is tested on data not used here.

### Data
* **Real premiums (primary):** `option_candles` — Angel 1-min OHLC/volume/OI of NIFTY options, 30 regular sessions
  9 Oct → 23 Nov 2026 (special session 8 Nov excluded). Index: Angel 1-min NIFTY bars, same days.
* **Model premiums (secondary, H1–H3 only):** 1-min NIFTY bars Nov 2025 → Nov 2026 (~250 days) priced with the calibrated
  pricer (Black-76, IV fixed at entry = VIX × calibrated ratio). Used only as supporting evidence because constant IV ignores
  minute-scale IV moves.

### Common trade mechanics (all hypotheses)
* Signal on the CLOSE of index minute t (only data up to t); entry at the OPEN of the option's minute t+1.
* Contract: ATM (index at signal rounded to 50) of the nearest weekly expiry; on expiry day the next weekly (same rule as ATC).
* Fills: buy at price + half-spread, sell at price − half-spread. Base half-spread 0.5 pt, pessimistic 1.0 pt
  (live ATM spreads observed 0.3–0.6 pt round). Charges: brokerage ₹20/order, STT 0.1 % sell, exchange 0.03503 %, SEBI,
  GST 18 %, stamp 0.003 % buy — per lot of 65.
* Stop: premium −20 % on a 1-min close (exit at that close). Time exit at the close of minute entry + H.
* Entries 09:30–14:45 unless stated; flat by 15:15. One position at a time per hypothesis; 15-min cooldown after exit;
  max 4 trades/day unless stated.
* Option bars missing: forward-fill at most 2 minutes, otherwise the trade is dropped (count reported).

### Hypotheses (fixed parameters)
| ID | Idea | Trigger | Side | Hold H |
|---|---|---|---|---|
| H1 | Opening-range breakout | first 1-min close above the 09:15–09:29 high (below the low), 09:30–11:00, max 1/day | CE up / PE down | 15 min |
| H2 | Momentum burst | 3-min index move ≥ 2.0 × today's 1-min ATR(14) and EMA9 vs EMA21 (1-min) agrees | with move | 10 min |
| H3 | Burst fade | same trigger as H2 (without EMA filter) | against move | 10 min |
| H4 | Option volume surge | ATM CE or PE 1-min volume ≥ 3 × its median of the previous 20 min AND its 1-min close up ≥ 3 % | that option | 10 min |
| H5 | Opening long straddle | buy ATM CE + PE at 09:20, both legs | both | exit 09:50 (no stop) |
| R | Random baseline | random minute 09:30–14:45, random side, same mechanics | random | 10 min |

### Pass criteria → advance to paper trading (gate 2)
All must hold on real premiums:
1. Net expectancy > 0 at half-spread 0.5 AND ≥ 0 at half-spread 1.0.
2. Profit factor ≥ 1.2.
3. Positive in both halves (first 15 vs last 15 sessions).
4. Beats random: permutation p < 0.01 (0.05 / 5 hypotheses), where the permutation keeps the entry times and randomises the side
   (H1–H4) or the entry time (H5).
5. n ≥ 200 real trades — or, if fewer: n ≥ 50 real AND the 250-day model-priced test is also positive with PF ≥ 1.2 and n ≥ 200.
A hypothesis that fails any criterion is rejected and is NOT shown as a signal on the dashboard.

Prior expectation (stated in advance): earlier research found 5-min NIFTY returns ≈ random walk (lag-1 autocorrelation 0.01),
so H2/H3 are expected to fail; costs (~2 premium pts per round trip) are the main hurdle for every scalp.

## Part A2 — Declared deviation D1 (committed 25 Nov 2026 10:37 as a23364d — after the first run, BEFORE running D1)

First run finding (data, not results): the real-premium table holds only the 23-Nov and later expiries — the weeklies that
expired 13 Oct → 17 Nov were deleted by Angel before the harvest started. The pre-registered contract rule (nearest weekly,
skip expiry day) therefore has real data on only 5 sessions (17–23 Nov).

D1: identical hypotheses, mechanics, costs and pass criteria, but the contract is the **nearest expiry that has real 1-min
data that day** (expiry after the trade date). On most October/early-November days this is the 23-Nov contract (1–6 weeks
out: lower gamma and theta than a weekly). D1 is supporting evidence only; it cannot by itself pass gate 2 for the
pre-registered weekly contract.

## Part B — Results (25 Nov 2026; `python -m ml_pipeline.scalp_research run` and `... d1`)
Points per unit, net of spread (half-spread 0.5) and all charges. ₹/lot = pts × 65. Full detail incl. every trade:
`ml_pipeline/models/scalp_research.json` (pre-registered) and `scalp_research_D1.json` (D1).

**Random entries (no edge): −2.0 pts/trade (pre-registered, 5 sessions) and −2.3 pts/trade (D1, 30 sessions)** — this is
what scalping costs without an edge (spread + charges + theta).

| Idea | Pre-registered weekly, real (5 sessions) | D1 nearest-available, real (30 sessions) | 250-day model (weekly) | Verdict |
|---|---|---|---|---|
| H1 Opening-range breakout | n 5, −5.9 | n 27, +4.2, PF 1.56, 2nd half −0.3, p 0.19 | n 237, **−2.9**, PF 0.62, p 0.85 | **FAIL** |
| H2 Momentum burst | n 20, −0.1 | n 119, −0.6, PF 0.90, p 0.16 | n 994, **−2.3**, PF 0.59, p 0.61 | **FAIL** |
| H3 Burst fade | n 20, −2.6 | n 120, −3.3, PF 0.53 | n 999, **−2.1**, PF 0.63 | **FAIL** |
| H4 Option volume surge | n 19, −1.1 | n 73, +0.6, PF 1.10, 2nd half −2.0, pess. −0.4, p 0.17 | — (needs real volume) | **NOT PASSED** (not proven) |
| H5 Opening straddle 09:20–09:50 | n 5, +3.2 | n 27, +0.1, PF 1.02, pess. −1.9; beats random-time straddles (−4.4), p 0.003 | — | **NOT PASSED** (≈ break-even) |

**Result: 0 of 5 ideas passed gate 2. No scalping strategy is registered; the dashboard keeps showing "No valid scalping
opportunity".**

What was learned:
* The cost hurdle is about 2 premium points per round trip; no simple index trigger (breakout, burst, fade) predicts the next
  10–15 minutes well enough to clear it. The 250-day tests (~1,000 trades each for H2/H3) give the same answer as the earlier
  finding that minute-scale NIFTY returns are close to a random walk.
* The opening half-hour realises more volatility than other times (opening straddle beat random-time straddles, p 0.003), but
  not enough to pay for buying two options after costs.
* Information only (not selected, would need a new pre-registration and fresh data): in D1 the momentum burst turned
  positive at longer holds (+2.4 at 20 min, +2.9 at 30 min) — consistent with ATC's finding that trends persist over
  hours, not minutes.

Data limitation: real weekly premiums exist for only 5 sessions so far. The daily after-close harvest now saves every
session's weekly contracts before Angel deletes them, so the real-premium sample grows by one session per trading day.

## Part C — Pre-registration round 2 (25 Nov 2026, committed BEFORE testing; see git log for the time)

### Why this approach (evidence, not popularity)
* Minute-scale NIFTY moves are ≈ random walk (lag-1 autocorrelation 0.01; H1–H3 negative on ~250–1,000 trades each) and a
  scalp costs ≈ 2 premium points. Triggers that only look 1–15 minutes ahead cannot clear that.
* Persistence exists at longer horizons: ATC (hours) and, information-only, the momentum burst held 20–30 min in D1.
* An option buyer is paid only if the day *realises* the volatility the premium charges for: ATC's realised/implied ≥ 0.6
  condition is the one filter with out-of-sample support in this project.
* Machine learning: the option-P&L LightGBM (V14) had no out-of-sample skill; with ~1 month of real premiums a minute-level
  model cannot be validated. ML is revisited when ≥ 3 months of real weekly premiums exist.

### Hypotheses (parameters fixed now)
Mechanics as Part A (signal on minute close, entry next minute open, ATM nearest weekly skip-expiry-day, fills ± half-spread,
all charges, 15-min cooldown, max 4/day, flat by 15:14). Entries 09:30–14:40.
* **H6** — trigger of H2 (3-min move ≥ 2.0 × today's 1-min ATR(14), EMA9/EMA21 agree), side with the move.
* **H7** — H6 AND today's realised volatility (1-min returns so far, annualised) ≥ 0.6 × option implied volatility.
* Exit **A**: stop −20 % premium (1-min close), time exit 30 min. Exit **B**: as A plus target +20 % premium (1-min close).
  → 4 variants: H6A, H6B, H7A, H7B.

### Test data
* **Primary (out-of-sample for this idea):** model-priced premiums on every 1-min index day EXCEPT 9 Oct – 23 Nov 2026
  (the window where the 20–30 min observation was made).
* Secondary (reported, not decisive): real premiums — pre-registered weekly (5 sessions) and D1 nearest-available (30 sessions;
  in-sample for the idea).

### Pass criteria (gate 2)
On the primary set: expectancy > 0 at half-spread 0.5 and ≥ 0 at 1.0; PF ≥ 1.2; positive in both halves; side-permutation
p < 0.0125 (0.05 / 4); n ≥ 200. Also required: real D1 expectancy > 0 (consistency check only).
If several pass: the one with the highest expectancy at half-spread 1.0 is chosen.
A passing variant becomes a **CANDIDATE**: live PAPER signals and automatic paper trades at real bid/ask. Promotion beyond
paper needs gate 3 (≥ 100 paper trades, expectancy > 0, PF ≥ 1.2). No live orders, ever, from this app.

## Part D — Round 2 results (25 Nov 2026, `python -m ml_pipeline.scalp_research round2`)
Out-of-sample = 220 sessions (17 Nov 2025 → 8 Oct 2026), model-priced, half-spread 0.5, all charges. Per unit.

| Variant | Trades | Pts/trade | PF | Win % | hs 1.0 | p (side) | Real D1 (in-sample) | Verdict |
|---|---|---|---|---|---|---|---|---|
| H6A burst, 30-min | 857 | **−3.54** | 0.60 | 39 | −4.54 | 0.90 | +2.85 (n 118) | FAIL |
| H6B burst, 30-min, +20 % target | 860 | **−3.13** | 0.64 | 41 | −4.13 | 0.82 | +2.61 (n 118) | FAIL |
| H7A burst + realised/implied ≥ 0.6 | 643 | **−3.61** | 0.62 | 40 | −4.61 | 0.90 | +2.25 (n 113) | FAIL |
| H7B as H7A + target | 646 | **−3.03** | 0.67 | 42 | −4.03 | 0.80 | +1.79 (n 113) | FAIL |

Model-vs-real check (same idea, Oct–Nov window): model +0.13 vs real +2.85 → the model is ~2.7 pts more pessimistic there
(different contract: weekly vs nearest-available monthly, plus IV moves). Even adding that back, the out-of-sample average stays
negative (≈ −0.8), and 10 of 13 months are clearly negative (by month, model: Nov-25 −3.6 … Mar-26 −9.1 … Sep-26 +0.3, Oct-26 −0.2,
Nov-26 +0.2). The Oct–Nov profit was a regime effect, not a stable edge.

**Overall: 9 pre-registered scalping ideas tested, 0 passed. The engine shows NO TRADE.**

## Part E — Engine design going forward (implemented)
* `scalp_engine.STRATEGIES` (visible PAPER signals) stays empty until an idea passes gate 2.
* `scalp_engine.SHADOW` forward-tests the best candidate (H6B: momentum burst, 30-min hold, +20 % target, −20 % stop)
  silently on LIVE bid/ask every trading day — the trigger is shared code with the backtest (`scalp_research.r2_trigger`),
  evaluated ~1 s after each 1-min tick bar closes. Shadow trades never appear as signals or in your P&L; they build the real
  weekly-premium evidence that history lacks. Re-test when ≥ 60 sessions of real weekly premiums exist.
* Next research directions (need more real data, not more indicators): option order-flow from the tick stream
  (bid/ask size imbalance, OI change per minute) — this data is being recorded only from now on.

## Part F — Order-flow recording started (25 Nov 2026, 11:10)
`ml_pipeline/flow_recorder.py` stores, once per minute (09:15–15:30), the live tick-stream state of NIFTY, the near future
(input only) and the ATM ±2 CE/PE of the two nearest weeklies (+ contracts of open paper positions) in `option_flow_1m`:
LTP, best bid/ask with quantity and order count, 5-level bid/ask quantity, total buy/sell quantity, cumulative volume, OI,
last traded qty, average price, exchange time and tick age (rows older than 10 s are not stored). ≈ 22 rows/minute,
≈ 8 k rows/day. Health: `GET /data/flow-status`. Depth parsing (Angel SNAP_QUOTE best-5: flag, qty, price, orders) is
unit-tested with a synthetic packet.
Research plan (to be pre-registered before testing, once ≥ 30 sessions exist): does best-level / 5-level depth imbalance or
the minute change in OI and total buy/sell quantity of the ATM CE/PE predict the next 5–30 min premium change beyond costs?

## Part G — Step 1: per-second data capture (25 Nov 2026, 11:30)
`flow_recorder.record_second()` stores every streamed instrument once per second when its tick changed (index, near future
as input, ATM ±2 CE/PE of two weeklies): LTP, best bid/ask + qty + orders, 5-level qty, total buy/sell qty, volume, OI,
exchange ms timestamp, receive ms timestamp. Files `data/flow_1s/YYYY-MM-DD.csv.gz` (git-ignored, ≈ 20 rows/s). Measured tick
age at receipt: median ≈ 0.63 s, 95 % < 1.0 s (includes PC clock offset). Engine evaluates ≈ 1 s after each 1-min bar close;
the page polls every 1 s → tick-to-screen ≈ 2–3 s. Live ATM spread (nearest weekly) today: median ₹0.50, 90th pct ₹0.68.

## Part H — Step 2: scalping exit & market-movement study (`python -m ml_pipeline.scalp_exit_study`)
Real 1-min ATM option candles (high/low), entries every minute for CE and PE (unconditional = the market, not a signal).
Base costs: half-spread ₹0.25 (matches the live ₹0.50 spread), stop slippage ₹0.5, all charges. Sets: ATM nearest weekly
(5 sessions, 3,500 entries), nearest-available (30 sessions, 18,828), expiry day 0DTE (1 session, 700).

1. **How often ₹ moves happen (ATM weekly, per side):** +₹5 within 2 min 39 %; +₹10 within 5 min 28 %; +₹10 within 10 min
   43 %; +₹20 within 10 min 15 %. Median best move: ₹3.8 in 2 min, ₹6.0 in 5 min, ₹8.4 in 10 min.
2. **Direction is a coin flip without a signal:** with symmetric target/stop the target is hit first 47–51 % of the time
   in every set, every time window and both sides.
3. **Cost of a scalp:** every exit design (5 targets × 4 stops × 3 holds = 60) loses ₹1.5–2.1 per unit (≈ ₹100–135 per lot)
   with unconditional entries. Exit design alone cannot create an edge.
4. **Accuracy a signal must reach:** ₹10 target / ₹10 stop / 5 min → needs ≈ 59 % target-first (coin flip 49 %);
   ₹8/₹8 → 61 %; ₹5/₹5/2 min → 67 %; ₹20/₹10 → 40 % needed vs 24 % achieved. In every design the entry signal must be
   ≈ 10 percentage points better than a coin flip. Small targets (₹5) are the hardest: costs are a larger share.
5. **Time of day:** the open (09:15–09:45) moves twice as much — median 5-min best move ₹10.2 vs ₹5.2 midday; +₹10 within
   5 min 52 % vs 22–24 % midday — but direction there is still ≈ 49 %. Opportunity is largest at the open and on expiry day.
6. **Expiry day (0DTE, one session — descriptive only):** ATM premium ≈ ₹65, +₹10 within 5 min 39 %, opening median 5-min
   best move ₹24. Largest % moves; one session is far too little to judge.
7. **Contract choice:** next-week / monthly contracts have wider spreads (₹0.95 next weekly) and smaller % moves; the
   nearest weekly ATM is the right scalping instrument (matches the user's practice).

**Conclusion → design of the scalping signal (step 3–4):** keep the ATM nearest weekly, ₹8–10 target / ₹8–10 stop /
≤ 5-min hold as the default exit family, focus on 09:15–11:00 and expiry days where moves are largest, and accept a trade
only when an entry model predicts target-before-stop with ≥ 62 % probability (≈ 3 points margin over the 59 % break-even).
That entry model must come from order-flow data (now recorded per second and per minute), validated walk-forward on
sessions it never saw.

## Part I — Pre-registration: order-flow scalping model (committed BEFORE any model is trained; see git log)
Data: per-second files `data/flow_1s/` (from 25 Nov 2026 11:30). Code: `ml_pipeline/orderflow_features.py`.
* **Decision points:** every 5 s, 09:20:00–15:00:00, for the ATM CE and the ATM PE (strike = NIFTY rounded to 50) of the
  nearest expiry including expiry day (the contract the user trades). DTE is a feature.
* **Fill:** buy at the best ASK one second after the decision (realistic delay); sell at the best BID.
* **Primary label y10:** 1 if the BID reaches entry ask + ₹10 before it falls to entry ask − ₹10 within 300 s, else 0.
  Net P&L label: exit bid (stop exits −₹0.5 slippage, time exit = bid at 300 s) − entry ask − charges (lot 65).
  Secondary labels (report only): y8 (₹8/₹8/300 s), y5 (₹5/₹5/120 s).
* **Features (fixed list, all from data at or before the decision second):** option mid moves 5/15/30/60 s; spread, spread %;
  best-level and 5-level depth imbalance (+ 30-s average); total buy/sell quantity imbalance and its 30/60-s change;
  traded volume 10/30/60 s and 60-s volume relative to the last 15 min; OI change 60/300 s; microprice − mid;
  futures moves 5/15/30/60 s, futures depth imbalance (1 and 5 levels), futures total buy/sell imbalance, futures volume
  10/30/60 s, futures OI change 300 s; index moves 5/15/60 s; futures-minus-index lead 5/15 s; option lag residual
  (option move − 0.5 × futures move, 15/60 s); opposite option's depth imbalance and 15-s move; seconds since open, DTE,
  premium level, side; NIFTY move since open and day range so far. Futures data is an input only — never traded.
* **Model:** LightGBM classifier, fixed hyper-parameters (300 trees, learning rate 0.03, 15 leaves, min 200 samples per
  leaf, subsample 0.8, column sample 0.7, L2 5). **Walk-forward by session:** train on all earlier sessions, test on the
  next unseen session; first test after 10 training sessions.
* **Trade rule:** BUY when predicted P(y10) ≥ 0.62 (break-even ≈ 0.59 + margin); one position at a time; 60-s cooldown after
  exit; max 10 trades per session; exit by the ₹10/₹10/300 s rule.
* **Pass criteria (gate 2) — all on out-of-sample sessions:** ≥ 30 test sessions and ≥ 200 trades; net expectancy > 0 after
  spread, slippage and charges; profit factor ≥ 1.2; positive in both halves of the test sessions; realised target-first
  rate of trades ≥ 59 %; AUC ≥ 0.55 with day-bootstrap 95 % lower bound > 0.50. Hyper-parameters, threshold and features
  are NOT tuned on test sessions. A pass registers the model as a PAPER strategy (gate 3: ≥ 100 live paper trades).
* **Data sufficiency guard:** no training before 11 sessions exist; no verdict before 40 sessions (10 train + 30 test).

## Part J — Order-flow pipeline built (25 Nov 2026, 11:42)
`ml_pipeline/orderflow_features.py` implements Part I exactly: per-second grid per instrument (forward-fill ≤ 10 s), 45
features, labels y10 / y8 / y5 with entry at the ask 1 s later and exits judged on the bid (stop slippage ₹0.5, charges),
features saved per session to `data/flow_features/` (git-ignored), guarded walk-forward LightGBM trainer and trade
simulator. Automation: after 15:35 each trading day the FlowRecorder thread builds the day's features and runs the
trainer; the trainer refuses to train before 11 full sessions (recording 09:35–14:30 at least) and gives no verdict before 40.
Status: `GET /scalp/ml-status`; one line on the scalping page. Test on 25 Nov partial data (11:30–11:41): 262 decision rows,
build time ≈ 1 s; a target hit nets ₹8.80 per unit (₹10 − charges), unconditional y10 rate 19 % in that short window.
25 Nov is a partial session (recording began 11:30); the first full session is 26 Nov. Requirement: the PC and the stack must
run 09:15–15:40 on trading days for sessions to count.

## Part K — Pre-registered amendment: early looks + wider training data (25 Nov 2026, committed BEFORE the first full session)
Requested by the user to reach a decision sooner. Written and committed before any full session (first: 26 Nov) exists, so
no result can have influenced it. Everything in Part I not changed here stays as written.

**K1 — Fixed early looks (group-sequential).** The verdict is evaluated at three fixed looks, each on a fixed prefix of the
walk-forward test sessions (later sessions never change an earlier look):

| Look | Full sessions | Test sessions used | Trades | PF | Target-first | AUC (and day-bootstrap 95 % low) | Extra |
|---|---|---|---|---|---|---|---|
| Early 1 | 20 | first 10 | ≥ 60 | ≥ 1.5 | ≥ 62 % | ≥ 0.57 (low > 0.52) | day-bootstrap **99 %** lower bound of expectancy > 0 |
| Early 2 | 30 | first 20 | ≥ 130 | ≥ 1.35 | ≥ 61 % | ≥ 0.56 (low > 0.51) | day-bootstrap **99 %** lower bound of expectancy > 0 |
| Final | 40 | first 30 | ≥ 200 | ≥ 1.2 | ≥ 59 % | ≥ 0.55 (low > 0.50) | as Part I |

All looks also require expectancy > 0 after costs and both halves of the look's test sessions > 0. The early bars are
stricter so a few lucky days cannot pass (the day-bootstrap resamples whole sessions; 4 000 resamples).
* **Status = the latest look available.** If it passes → `PASS` (early or final) and the model may be registered as a PAPER
  strategy (gate 3, ≥ 100 live paper trades, unchanged). If a later look fails, the paper strategy is withdrawn.
* **Futility stop at Early 2:** if expectancy ≤ 0 and the day-bootstrap 90 % upper bound of expectancy < 0, the model is
  declared `FAIL` without waiting for 40 sessions (frees the time for the next idea).
* Hyper-parameters, threshold (0.62), labels and the trade rule are unchanged and are not tuned at any look.

**K2 — Training also uses the strikes next to ATM.** Training rows: ATM and ATM ±1, ±2 strikes (±50 / ±100 points) of the
same expiry, CE and PE — about 5× the training examples per session. Two descriptive columns are added: `atm_off` (strike
offset −2…+2, not a feature) and feature `mny` = side × (NIFTY − strike) in points (positive = in the money); 46 features.
**Testing and trading stay ATM only** (`atm_off` = 0), the contract the user trades, so the verdict measures exactly that.
**Recording widened to ATM ±5 strikes** (two nearest weeklies) so the ±2 training strikes always have their full look-back
history after NIFTY moves; the scalping display is unchanged (it shows ATM ±2).

## Part L — Pre-registered amendment: ₹15 and ₹20 targets (25 Nov 2026, committed BEFORE the first full session)
User request: if ₹10 does not work, try ₹15 or ₹20 on ATM. Evidence already in hand (Part H, 30 sessions of real Angel
premiums + 5 weekly sessions): without an entry signal every target loses about the cost (₹1.2–1.9 per unit), so a bigger
target is not an edge by itself — but it lowers the accuracy a signal needs, because costs (≈ ₹1.8 per unit incl. spread,
stop slippage and charges) are a smaller share of the move. Break-even target-first rate ≈ (stop + 1.8) / (target + stop).

Three candidate exits, each with its own model (same features, hyper-parameters and walk-forward as Parts I + K):

| Candidate | Target / stop (bid vs entry ask) | Max hold | Break-even | Trade threshold P ≥ | Target-first bar: early-1 / early-2 / final |
|---|---|---|---|---|---|
| y10 (Part I) | ₹10 / ₹10 | 300 s | 59 % | 0.62 | 62 / 61 / 59 % |
| y15 | ₹15 / ₹15 | 600 s | 56 % | 0.59 | 59 / 58 / 56 % |
| y20 | ₹20 / ₹20 | 900 s | 54.5 % | 0.575 | 57.5 / 56.5 / 54.5 % |

All other Part K bars apply to each candidate. **Multiple-testing guard (3 candidates):** the day-bootstrap lower bound of
expectancy must be > 0 at the **99.5 %** level at the early looks and at the **98.5 %** level at the final look (Bonferroni
of 1 % / 5 % one-sided over three candidates). If more than one candidate passes a look, the one with the highest bootstrap
lower bound is chosen. Futility (Early 2) stops the study only if **all three** candidates meet the futility condition.
Status = best candidate at the latest look (`PASS_EARLY` / `PASS` / `NOT_YET` / `FAIL`). y8 and y5 remain report-only.
Practice mode (P1, ₹10) is unchanged.

## Part M — Pre-registration: interim scalping model on Angel history (25 Nov 2026, committed BEFORE it is run)
User request: build a scalping model from the past trading days Angel One already provides, so signals can be checked now;
switch to the order-flow model (Parts I–L) when that one passes. Code: `ml_pipeline/scalp_minute_model.py`.
Prior evidence to beat (honest expectation): earlier minute-data models had out-of-sample AUC ≈ 0.50 and 5-min NIFTY returns
behave like a random walk, so a FAIL is the likely result; this test answers it for ATM ₹10 / ₹15 / ₹20 scalps specifically.
* **Data:** NIFTY 1-minute candles (regular sessions, ≈ 254 days from 17 Nov 2025); India VIX (daily, previous close).
* **Decision:** at the close of every 1-min bar 09:30–14:45, for CE and PE. Entry at the next bar's open; strike = NIFTY close
  rounded to 50 (ATM); nearest weekly expiry, next weekly on expiry day (as the live engine).
* **Premium path (model):** calibrated Black-76 (IV = side/DTE-calibrated VIX ratio, session-theta share s, carry forward),
  re-priced at each bar's high, low and close for the entry strike. Entry = model price + ₹0.25 (half-spread); the target is
  hit when the favourable extreme's price − ₹0.25 ≥ entry + T; the stop when the adverse extreme's price − ₹0.25 ≤ entry − S
  (exit ₹0.5 worse); both in one bar → stop first; else time exit at the last bar's close − ₹0.25. Charges as the engine.
  Pessimistic costs: half-spread ₹0.5, stop slippage ₹1.0.
* **Candidates (as Part L):** y10 (₹10/₹10, 5 bars, threshold 0.62), y15 (₹15/₹15, 10 bars, 0.59), y20 (₹20/₹20, 15 bars, 0.575).
* **Features (fixed; directional ones multiplied by side, +1 CE / −1 PE):** NIFTY returns over 1/3/5/10/15/30 bars in units of
  14-bar ATR; distance of close to EMA 9/21/50 and EMA9−EMA21 (ATR units); RSI 14 − 50; position in the 15- and 30-bar range;
  last bar's body/range; ATR as % of price; ATR 5 / ATR 30; move from the open and day range so far (ATR units); minutes since
  open; DTE; IV; 30-bar realised vol / IV; opening gap and previous day's return (%); side.
* **Model / validation:** LightGBM, Part I hyper-parameters. Expanding walk-forward: first test after 120 sessions, test blocks
  of 20 sessions, retrain per block. One position at a time, 2-min cooldown after exit, max 10 trades a day.
* **Pass (gate 2), for a candidate:** ≥ 200 test trades; expectancy > 0 (base costs) and ≥ 0 (pessimistic); PF ≥ 1.2; both
  halves of the test period > 0; target-first rate ≥ 59 / 56 / 54.5 %; AUC ≥ 0.53 with day-bootstrap 95 % low > 0.50;
  day-bootstrap 98.5 % lower bound of expectancy > 0 (Bonferroni over 3 candidates). **Real-price check:** test trades on days
  that have real 1-min option candles for the same strike/side (nearest available expiry) are replayed on real prices; if ≥ 30
  such trades exist, their real-price expectancy must be > 0. Best passing candidate (highest bootstrap lower bound) is chosen.
* **If it passes:** registered as a visible PAPER strategy labelled "interim model (Angel history)", live features from the tick
  bars; gate 3 (≥ 100 live paper trades) still applies, and the order-flow model replaces it once that passes. **If it fails:**
  no signals; practice mode continues; the result is shown honestly.

## Part M — Result (25 Nov 2026, `python -m ml_pipeline.scalp_minute_model run`): **FAIL**
250 sessions (17 Nov 2025 – 23 Nov 2026), 158 000 decision rows, walk-forward test on the last 130 sessions.
* Unconditional (every minute, CE and PE): target-first 13.3 % / 12.5 % / 10.9 % for ₹10 / ₹15 / ₹20; net −2.09 / −2.17 /
  −2.22 points per unit after costs.
* Out-of-sample AUC 0.74 for all three candidates, but **the model's highest probability was 0.52–0.54**, below every
  pre-registered threshold (0.62 / 0.59 / 0.575) → **0 trades → FAIL** under Part M.
* Diagnostic (not part of the verdict): **the AUC is volatility, not direction.** The 14-bar ATR alone gives the same AUC
  (0.73–0.74). By decile of predicted probability, all ten deciles lose after costs for every target, and the top decile loses
  the most (−2.3 to −2.6 points; top 1 %: −0.8 to −3.3, halves disagree). The model learns *when a big move is likely*, not
  *which way*, and a large move without direction hits the stop as often as the target.
* Conclusion: NIFTY 1-minute price history (Angel) contains no usable direction signal for ATM ₹10–₹20 scalps — consistent
  with Parts B, D and H and the earlier minute models. The order-flow data (Parts I–L) is the only untested information.
  Practice mode stays as is; no interim signals are registered.

## Part N — Pre-registration: volatility straddle scalp (25 Nov 2026, committed BEFORE it is run)
Idea from Part M's diagnostic: minute data predicts *when* NIFTY moves (AUC 0.74 from volatility) but not *which way*. Buying
both the ATM CE and the ATM PE (same strike, same expiry — still NIFTY option buying only) needs no direction: it gains if
the move outweighs the time decay of two premiums plus two legs of costs. The earlier "opening straddle" (Part A H5) was a
fixed-time rule; this one buys only when a model predicts a profitable move. Code: `ml_pipeline/scalp_straddle_model.py`.
Expected hurdle: two legs ≈ ₹3–4 per unit in spread + charges, so a FAIL is again a likely outcome.
* **Data / decision / expiry / pricing:** as Part M (250 sessions of NIFTY 1-min, decisions 09:30–14:45, entry at the next
  bar's open, strike = ATM from the decision bar's close, nearest weekly — next weekly on expiry day, calibrated Black-76).
* **Straddle path:** value = CE + PE at the same strike. Per bar: highest value = max(value at bar high, value at bar low);
  lowest value = min(value at bar high, at bar low, at the strike if the bar crossed it). Entry = model value + 2 × ₹0.25;
  marks = value − 2 × ₹0.25; stop exits 2 × ₹0.5 worse; target and stop in the same bar → stop first. Charges for both legs
  (₹40 brokerage per leg round trip + taxes). Pessimistic: half-spread ₹0.5 and slippage ₹1.0 per leg.
* **Candidates (per straddle unit, i.e. per lot of CE + lot of PE):** Z10 = target +₹10 / stop −₹10 / max 10 bars;
  Z15 = +₹15 / −₹10 / 15 bars; Z20 = +₹20 / −₹10 / 15 bars.
* **Features (direction-free):** absolute values of Part M's directional features (returns 1–30 bars, EMA distances, RSI − 50,
  range position − 0.5, bar body, move from open, gap, previous-day return) plus ATR %, ATR 5/30, day range, minutes since
  open, DTE, IV, realised vol / IV.
* **Model / trade rule:** LightGBM **regressor** of the candidate's net P&L (points per straddle unit), Part I hyper-parameters;
  expanding walk-forward, first test after 120 sessions, blocks of 20. Buy when predicted net > ₹1.0; one position at a time,
  2-min cooldown, max 10 a day.
* **Pass (gate 2), per candidate:** ≥ 200 trades; expectancy > 0 (base) and ≥ 0 (pessimistic); PF ≥ 1.2; both halves > 0;
  day-bootstrap 98.5 % lower bound of expectancy > 0 (Bonferroni, 3 candidates); Spearman correlation of predicted vs actual
  net on all test rows > 0 with day-bootstrap 95 % low > 0; real-price check (CE + PE real 1-min closes, nearest available
  expiry) expectancy > 0 if ≥ 30 real trades. Best passing candidate = highest bootstrap lower bound.
* **If it passes:** visible PAPER strategy "straddle scalp (interim)", gate 3 applies. **If it fails:** no signals.

## Part N — Result (25 Nov 2026, `python -m ml_pipeline.scalp_straddle_model run`): **FAIL**
250 sessions, 79 000 decision rows, walk-forward test on the last 130 sessions.
* Unconditional straddle (CE + PE every minute): target reached only 0.3–0.6 % of the time; net −3.45 / −3.67 / −3.66 points
  per straddle unit (base costs), −4.5 to −4.7 pessimistic.
* The models do rank moves (Spearman 0.14–0.16, day-bootstrap 95 % low ≈ 0.10–0.12), but the best predicted net was −₹0.97 /
  +₹0.47 / +₹1.01 — the trade rule (predicted net > ₹1.0) fired once in 130 sessions (Z20: +₹8.97 on the model, **−₹3.55 on
  real prices**). 0–1 trades → FAIL for all three candidates.
* Diagnostic: realised net by predicted decile rises from −3.9/−4.2 to −2.9/−3.0 points — even the best tenth loses about ₹3.
* Why (mechanics): a straddle gains only through gamma, ≈ ½ Γ ΔS². For a weekly ATM straddle (Γ ≈ 0.002–0.003) a +₹10 gain
  after two legs of spread and charges needs a ≈ 100-point NIFTY move inside 10 minutes, which is rare; meanwhile two
  premiums decay. Straddle *scalping* cannot clear its own costs on NIFTY minute moves.
* Conclusion: no interim signals. Angel's minute history has now been tested for direction (Parts B, D, M) and for volatility
  (Part N); neither clears costs. The order-flow model (Parts I–L) remains the only open route.

## Part O — Pre-registered amendment: shorter schedule (25 Nov 2026, committed BEFORE the first full session)
User request: shorten the wait. The number of **test** sessions (10 / 20 / 30 for the three looks) is NOT reduced — outcomes
within one day are correlated, so evidence grows with days, not trades, and fewer than 10 test days cannot support a verdict.
What changes is the **training** warm-up before testing starts:
* **O1 — training warm-up 10 → 5 sessions.** The first walk-forward test session is the first full session that has at least
  5 earlier usable sessions. Early folds train on less data, which can only make a pass harder (lower power); it cannot make
  a false pass easier, because every test session is still unseen and the pass bars (Parts K and L) are unchanged.
* **O2 — partial sessions may be used for TRAINING only** if they contain ≥ 2 hours of decision rows (e.g. 25 Nov, recorded
  from 11:30). Test sessions must still be full (recording ≤ 09:35 to ≥ 14:30).
* Resulting looks (test sessions 10 / 20 / 30): after ≈ 14 / 24 / 34 full sessions instead of 20 / 30 / 40 — about 6 trading
  days (≈ 1½ weeks) sooner each: ≈ 15 Dec / 30 Dec / 13 Jan if no trading day is missed.

## Housekeeping (25 Nov 2026, evening)
* Silent SHADOW forward test H6B retired (`SHADOW = {}`): it re-tested a rule that had already failed out-of-sample
  (Part D), so it added no information. Its closed rows stay in `scalp_paper_trades` (source SHADOW). Practice mode P1 and
  ATC paper trading are unchanged.
* Deployment to an always-on Oracle Cloud server prepared (`deploy/`, `docs/ORACLE_DEPLOY.md`) so recording no longer stops
  when the laptop sleeps.

## Part P — Pre-registered amendment: order-flow-imbalance (OFI) and aggressor features (26 Nov 2026, committed BEFORE the first test session and before any model is trained)
Why: the current features measure the **level** of book imbalance (`o_imb1`, `f_imb1` …). The best-documented short-horizon
predictor is the **change** in the best-level queues — order flow imbalance (Cont, Kukanov & Stoikov, *J. Financial
Econometrics* 12(1), 2014: price changes over short intervals are linear in OFI with slope ∝ 1/depth; Cont, Cucuringu &
Zhang 2021: deeper levels add power). A 2025 BankNifty-futures study found plain book imbalance aligns with short returns only
inconsistently, which supports adding flow rather than level. Trade-sign (aggressor) volume is the standard companion measure.

Status when committed: 1 partial session (25 Nov) + 1 session in progress (26 Nov); **no walk-forward fold has been trained,
no test session exists (first possible test session: 2 Dec), and no feature–label relationship has been looked at.**
Nothing else changes: labels, candidates and thresholds (Part L), LightGBM hyper-parameters, strikes (Part K2), looks and
pass bars (Parts K/L), warm-up (Part O).

**P1 — new features (FEATURE_VERSION 3 → 4), per second on the 1-s grid, best level:**
* `e_t = 1[b_t ≥ b_{t−1}]·qb_t − 1[b_t ≤ b_{t−1}]·qb_{t−1} − 1[a_t ≤ a_{t−1}]·qa_t + 1[a_t ≥ a_{t−1}]·qa_{t−1}`
  (b/a = best bid/ask price, qb/qa = best bid/ask quantity; Cont et al. definition).
* `OFI_w = Σ e over the last w seconds`, normalised by the mean best-level depth `(qb+qa)/2` over the last 300 s.
* Option (the contract being bought): `o_ofi5`, `o_ofi15`, `o_ofi60`.
* Future: `f_ofi5`, `f_ofi15`, `f_ofi60`, and side-signed `s_fofi15 = side·f_ofi15`, `s_fofi60 = side·f_ofi60`
  (side = +1 CE, −1 PE).
* Aggressor share over 30 s: each second's volume increase is signed +1 if LTP ≥ previous best ask, −1 if LTP ≤ previous
  best bid, else 0; `aggr30 = Σ signed volume / Σ volume`. Option `o_aggr30`, future `f_aggr30`, signed `s_faggr30 = side·f_aggr30`.
* 11 features added to `FEATURES` (46 → 57). Missing inputs give NaN (LightGBM handles NaN).

**P2 — allowed checks before testing:** only data-sanity checks of the new columns (share of NaN, ranges). No look at their
relation to labels or P&L until the walk-forward test sessions are scored by the pre-registered procedure.

## Part Q — Pre-registration: futures → option lead-lag scalp on ICICI Breeze 1-second history (26 Nov 2026, committed BEFORE any Breeze price data is analysed)
Status when committed: 11 complete Breeze days (8–23 Nov 2026) downloaded; only file formats have been inspected
(`datetime,open,high,low,close,volume,open_interest`; option bars exist only in seconds with trades). No returns, signals or
P&L have been computed on Breeze data.

**Idea.** NIFTY futures are the most liquid NIFTY instrument; if ATM option trade prices adjust to a sharp futures move with
a delay of seconds, a buyer entering in the direction of the futures move while the option still lags can capture the
catch-up. (Lead-lag of NIFTY derivatives over the index is documented at hourly/daily scales; whether a *tradable* lag exists
at seconds after costs is the question.)

**Data.** Breeze 1-s bars: near-month NIFTY future, weekly options of the expiry the live engine uses (`pick_expiry` skip0),
strikes downloaded per day (`data/breeze_1s/YYYY-MM-DD/`). ATM at second t = round(previous complete Angel 1-min NIFTY close
/ 50) × 50 (no look-ahead). Future close is forward-filled ≤ 5 s; an option price is "fresh" only if its last trade bar is
≤ 3 s old.

**Rule (fixed).** Signal seconds 09:20:00–15:00:00.
* `dF = F(t) − F(t−10 s)`. Up-signal if `dF ≥ θ` → buy ATM CE; down-signal if `dF ≤ −θ` → buy ATM PE.
* Lag condition: the bought option's own change `O(t) − O(t−10 s) ≤ 0.25·|dF|`, where `O` is its fresh close (an ATM
  option, delta ≈ 0.5, "should" have moved ≈ 0.5·|dF|; ≤ 0.25·|dF| means it is lagging). Both option prices must be fresh.
* Entry: first option bar close in (t+2 s, t+7 s]; none → no trade. Exit: last option bar close in [t+2+H−5 s, t+2+H];
  none → the trade is counted at the last fresh close before that window (if older than 15 s → trade dropped and counted
  in a reported "dropped" tally).
* One position at a time; 30 s cooldown after an exit; at most 15 trades per day.
* Costs per unit: trade prices + **₹0.50 each side** (₹1.00 round trip ≈ 1.5× the median ATM spread recorded on Angel,
  ₹0.65–0.70) + `charges_per_unit` (brokerage, STT, exchange, SEBI, GST, stamp; same function as the order-flow model).

**Candidates (4):** θ ∈ {8, 12} NIFTY-futures points in 10 s × hold H ∈ {30 s, 60 s}.

**Stage 1 — discovery-free test on the 60 most recent complete Breeze trading days (from 23 Nov 2026 backwards).**
Run once, when 60 complete days exist. A candidate passes if ALL hold:
1. ≥ 150 trades;
2. net expectancy > 0 with the day-bootstrap (10,000 resamples of days) **1.25th percentile > 0** (Bonferroni, 4 candidates);
3. profit factor ≥ 1.2;
4. net expectancy > 0 in both the older and the newer 30 days;
5. point expectancy still > 0 at **₹1.00 each side** (₹2.00 round trip).
If none passes → **FAIL**, recorded here, no signals. If several pass, the one with the highest bootstrap lower bound is chosen.

**Stage 2 — confirmation on the NEXT 60 older days** (not used in Stage 1), chosen candidate only: ≥ 150 trades,
day-bootstrap 5th percentile > 0, PF ≥ 1.15. Fail → FAIL.

**Stage 3 — real-quote check before anything is shown:** the chosen rule is replayed on Angel per-second recordings
(`data/flow_1s`, real bid/ask: buy at ask, sell at bid) and must have net expectancy > 0 over ≥ 10 sessions. Only then may it
appear as a practice (NOT PROVEN, paper-only) signal; never as a real BUY without the user's own paper-trading verification.

Code: `ml_pipeline/scalp_leadlag.py` (written after this commit; it may not change any number above). Results go below
this Part, whatever they are.

**Part Q note (26 Nov 2026, committed before Stage 1 is run; written while coding, no prices analysed):**
* A day counts toward the 60 only if it is a **normal session**: future bars present in ≥ 90 % of the minutes
  09:20–15:00. Special sessions (e.g. Diwali Muhurat trading, 8 Nov 2026, which has bars only in the evening) are excluded
  and listed in the report. Days after 23 Nov 2026 never enter Stage 1 or 2.
* A trade whose exit price cannot be found (no bar within 15 s before X) still uses up its time slot and counts toward the
  15-a-day cap; it is reported as "dropped".
* Stage 3 (Angel): the lag check uses LTP, the future uses the bid/ask mid, entry is the ask at the first quoted second in
  (t+2, t+7], exit is the bid at the last quoted second in [X−5, X]; charges as above, no extra spread.

**Part Q — Stage 1 RESULT (run once, 1 Dec 2026 21:34): FAIL.** 68 usable Breeze days existed; Stage 1 used the 60
most recent normal sessions 26 Aug – 23 Nov 2026 (8 Nov Muhurat excluded). Report: `ml_pipeline/models/scalp_leadlag_report.json`.

| Candidate | Trades | Win rate | Net exp. (pts/unit) | Boot 1.25th pct | PF | Older 30 d | Newer 30 d | At ₹1 each side | ₹ per lot |
|---|---|---|---|---|---|---|---|---|---|
| θ 8, H 30 s | 900 | 25.0 % | −2.05 | −2.41 | 0.27 | −1.97 | −2.13 | −3.05 | −133 |
| θ 8, H 60 s | 900 | 29.4 % | −2.24 | −2.64 | 0.33 | −2.10 | −2.38 | −3.24 | −146 |
| θ 12, H 30 s | 867 | 23.6 % | −2.18 | −2.50 | 0.23 | −1.93 | −2.40 | −3.18 | −142 |
| θ 12, H 60 s | 862 | 29.9 % | −2.01 | −2.41 | 0.37 | −2.04 | −1.97 | −3.01 | −131 |

No candidate meets any of conditions 2–5 (each has ≥ 150 trades). Every candidate loses about 2 points per unit after
costs, in both halves. A buyer who enters after a sharp 10-second futures move, while the ATM option has not yet moved,
does not get a catch-up that pays for the spread and charges. As pre-registered: no Stage 2, no Stage 3, no signals. The
Breeze 1-second history stays as data only.

*Why it failed (descriptive check on the same Stage 1 trades, θ 12 / H 30 s, 867 trades; no rule chosen from it):*
the signal futures move averaged 13.9 points in 10 s, yet the ATM option traded **flat** (+0.03 after 1 s and 2 s,
+0.06 by our fill about 3 s later). After the fill, the futures **gave back** 0.85 points in our direction on average,
and the option's gross result was −0.17 points per unit, with 47.6 % gross winners (a coin flip). Costs were about 2.0
points per unit (₹1.00 spread plus ₹1.00 charges), and that is the whole loss. Reading: a sharp 10-second futures
spike that the option ignores is mostly futures noise that partly reverses; it is not information the option still has
to price in. Lesson for every later scalp idea: a rule must earn well over **2 points per unit gross** on average just
to break even.

## Part R — Trade post-mortem: descriptive only (26 Nov 2026, committed BEFORE the post-mortem code is run)

**Purpose.** The owner asked to understand *why* each scalping paper trade won or lost. `ml_pipeline/scalp_postmortem.py`
replays every CLOSED trade in `scalp_paper_trades` (PRACTICE P1 and SHADOW H6B) against the per-second Angel recording
(`data/flow_1s`) and reports what the market looked like before entry and what happened after.

**It is NOT a test and cannot validate or change anything.** Rules:
1. No rule, filter, threshold, target, stop or time window of any strategy may be changed because of this report.
2. A pattern seen here is only an *idea*. To use it, it must first be written as a new pre-registered Part (exact
   definition, pass rule) and tested **only on data not used to find it**: sessions recorded after that Part's commit,
   or ICICI Breeze history when the idea can be measured there. The trades in this report never count as evidence.
3. The winners-vs-losers table is shown with the trade count of each group; while a group has < 30 trades the page says
   "too few trades: description only".
4. Disclosure: the 18 P1 trades of 25–26 Nov were already looked at (outcome counts, costs about ₹72 per trade, five
   TIME exits all slightly negative, some stops within 25–80 s) before this Part was written.

**Fixed definitions (per trade; t0 = opened_at second, t1 = closed_at second; option = the trade's token; side sign
s = +1 CE, −1 PE; future = the FUT row in the same day's recording):**
* *Entry quality:* spread at t0 (ask − bid); paid vs mid at t0 (entry_price − mid).
* *Before entry (window ends at t0):* future mid move over 30 / 60 / 120 s × s ("with the trade" when > 0); option mid
  move over 30 / 60 s; future OFI 15 / 60 s × s and option OFI 15 s (Part P definition); future and option aggressor share
  30 s (future × s); option level-1 imbalance (bid_qty1 − ask_qty1)/(sum).
* *After entry (t0 → t1, option bid):* best bid − entry (MFE) and worst bid − entry (MAE) in ₹ per unit, seconds to each;
  future mid move t0 → t1 × s; seconds held; outcome = exit_reason class TARGET / STOP / TIME.
* Costs as recorded (`costs_rs`); gross and net as recorded. Missing recording seconds stay missing (never filled
  beyond the 10-s forward-fill of `orderflow_features.load_day`).

Output: `models/scalp_postmortem.json`, API `/scalp/postmortem`, section "Trade post-mortem" on `/scalping`.

## Part S — More raw data in the per-second recording (26 Nov 2026; recording only, no model change)

**Why.** Every rule and model so far sees only NIFTY index, the near future and NIFTY options. Short-term NIFTY moves are
often led by its heaviest stocks, and by volatility (India VIX). Neither is in `data/flow_1s` today (VIX is streamed but
was not written). Angel has no per-second history of either, so recording must start now to be usable later.

**What changes (from the session of 27 Nov 2026):**
* `data/flow_1s` also gets India VIX (`kind = "VIX"`, token 99926017, QUOTE mode, LTP only) and the 10 heaviest NIFTY
  stocks in SNAP_QUOTE mode (`kind = "EQ"`, same columns as options: LTP, best bid/ask, depth, total buy/sell qty,
  volume): HDFCBANK 1333, ICICIBANK 4963, RELIANCE 2885, INFY 1594, BHARTIARTL 10604, LT 11483, ITC 1660, TCS 11536,
  AXISBANK 5900, SBIN 3045 (NSE tokens checked in Angel's instrument list on 26 Nov 2026).
* Stocks and VIX are **inputs only**. Nothing but NIFTY 50 index options is ever traded.
* Existing rows (index, future, options) are unchanged. All existing readers select by `kind`, so the new rows do not
  change any current feature, label or test.

**Rule.** These series enter NO model, rule or test until a separate pre-registered Part defines the exact features and
how they are judged; that test may use only sessions recorded after this Part's commit.

## Part T — Pre-registered amendment: heavy stocks, VIX, volatility demand, IV drift, 5-level OFI (26 Nov 2026, committed BEFORE the first test session of 2 Dec and before any of these features is computed)

Owner approved the plan on 26 Nov 2026 evening. Ideas from `docs/RESEARCH_LOG.md` (26 Nov). This adds 14 features to the
order-flow model (`FEATURE_VERSION 5`, 57 → 71 features). **Nothing else changes**: labels, training strikes, walk-forward
schedule, looks (10/20/30 test sessions), pass bars and candidates are exactly as in Parts I–P.

Notation: i = decision second; cp = +1 for CE rows, −1 for PE rows; mid = (best_bid + best_ask)/2, else LTP when the book
is missing; `_diff(x, k)` = x[i] − x[i−k]; fm = future mid; OFI as defined in Part P.

1. **Heavy stocks** (Part S series, `kind = "EQ"`, 10 stocks, **equal weight**):
   * h_rk = mean over stocks with data of 10,000 × (mid[i]/mid[i−k] − 1), for k = 5, 15, 60 (basis points).
   * Features: `s_hr5`, `s_hr15`, `s_hr60` = cp × h_rk.
   * `s_hlead15` = cp × (h_r15 − 10,000 × f_r15 / fm[i]): did the stocks move further than the future in 15 s?
   * `s_hofi15` = cp × mean over stocks of their 15-s OFI (Part P normalisation, per stock).
2. **India VIX** (`kind = "VIX"`, LTP): `v_d60` = VIX[i] − VIX[i−60], `v_d300` = VIX[i] − VIX[i−300]. Not side-signed.
3. **Volatility demand** (CE and PE together, nearest expiry, strikes ATM−2 … ATM+2, up to 10 contracts):
   `vd_aggr30` = mean of their 30-s aggressor share (`o_aggr30`); `vd_ofi15` = mean of their `o_ofi15`. Not side-signed.
4. **ATM implied-volatility drift.**
   * At each decision second: K = ATM strike; C, P = CE/PE mids; F = K + C − P (put-call parity);
     T = (expiry date 15:30 − now) in years of 365 days.
   * iv = mean of the Black-76 IVs of C and P (`option_pricing.implied_vol`), in vol points.
   * Features: `iv_atm` = iv; `iv_d900` = iv[i] − iv[i−900 s]; `iv_dopen` = iv[i] − the first finite iv of the session
     at or after 09:20.
   * Not side-signed. Strike changes across time are accepted (small skew effect).
5. **5-level OFI (approximation).** Angel gives only the total quantity of the 5 best levels, not each level's price. So
   the Part P formula is applied with best prices and 5-level totals (bid_qty5, ask_qty5), normalised by the 300-s mean
   5-level depth. Features: `o_ofi5l15` for the option, `s_fofi5l15` = cp × the future's.

**Missing data.**
* Stocks and VIX exist only from 27 Nov 2026. On earlier sessions these features are missing (NaN), which LightGBM
  handles natively. No value is ever filled from another day.
* A stock with no quote in a window is left out of that second's mean. If no stock has data, the feature is NaN.

**Sanity checks allowed before 2 Dec (as P2):** feature coverage, NaN share and value ranges on the recorded sessions.
No label, outcome or model result may be looked at to choose or change any definition above.

## Part U — Live order-flow engine: shadow mode, parity check, signal gate (29 Nov 2026, committed BEFORE the engine code is written and before the first test session of 2 Dec)

**Purpose.** If the order-flow model passes a look (Parts K/L), its signals must be available at once, computed exactly
as in the walk-forward test. This Part adds the live engine. It changes **no** feature, label, threshold, model
setting, look or pass bar of Parts I–T, and its results are never evidence for the model.

1. **Same code.** Live features come from the same functions as the end-of-day build (`orderflow_features`), applied to
   the last 1,200 s of today's per-second rows (read through the same CSV parser) plus day-level values (session open,
   running high/low, first ATM IV at or after 09:20) taken from all of today's rows. Decisions: every 5 s on the
   09:15-based grid, 09:20–15:00, ATM CE and ATM PE of the nearest expiry, as in the build.
2. **Model per day.** After the 15:35 build, for each candidate (y10 / y15 / y20) one LightGBM is trained with the Part I
   settings on all trainable sessions up to that day, ATM ±2 (Part K2): exactly the walk-forward model for the next
   test session. It is used the next day only if its training days equal the trainable sessions before that day.
   It is never trained during 09:15–15:30.
3. **Modes.**
   * `SHADOW` (default from 30 Nov): features and probabilities are computed and saved to
     `data/live_shadow/YYYY-MM-DD.pkl`. Nothing is shown as a signal, nothing is traded.
   * `SIGNALS`: only if **both** (a) the latest order-flow report has `pass = true` with a `chosen` candidate, and
     (b) the owner has created the switch file `ORDERFLOW_SIGNALS_ON` in the project folder. Then the chosen candidate's
     threshold and the Part I trade rules apply live: entry at the ask, target and stop ±₹T on the bid, time exit after
     N s, one position at a time, 60 s cooldown after it closes, at most 10 trades a session. Trades are PAPER only
     (`source = ORDERFLOW`). If the report later stops passing, the engine returns to SHADOW by itself.
4. **Parity check (engineering, not a test).** After each session's build, live shadow rows are joined to the
   end-of-day rows on (time, strike, side). Reported: rows compared, share with **all 71 features equal** (relative
   tolerance 1e-9, NaN = NaN), mismatches per feature, decisions missing live; and, on test sessions, the largest
   |p_live − p_walk-forward|. Expected: 100% feature equality and |Δp| < 1e-9 on every decision recorded live.
   A mismatch is a bug to fix in the live code only; the end-of-day build stays the reference.

## Part S2 — Record all five order-book levels (29 Nov 2026; recording only, no model change; committed BEFORE the code)

**Correction.** Part T5 said Angel gives only the total quantity of the five best levels, not each level's price. That
was wrong: the SnapQuote packet carries price, quantity and order count for each of the 5 bid and 5 ask levels, and
`tick_stream.parse_packet` already decodes them. Until now only level 1 and the 5-level totals were stored. Part T5's
feature definition is NOT changed by this correction (it stays as defined and pre-registered).

**Change.** From the session of 30 Nov 2026 the per-second file also stores levels 2–5 on each side:
`bid_px2..5, bid_q2..5, bid_n2..5, ask_px2..5, ask_q2..5, ask_n2..5` (bids sorted high→low, asks low→high; missing
levels empty). Level 1 stays in the existing columns. Existing columns, their order and meaning are unchanged; new
columns are appended at the end. Rows are still written only when the instrument's tick changed.

**Rules.** These columns enter no model, filter or test until a new pre-registered Part defines a feature from them and
names the sessions it will be judged on (sessions recorded after that Part's commit). Checks allowed now: coverage,
NaN share, ordering (bid_px1 > bid_px2 > …, ask_px1 < ask_px2 < …), file size.

## Part V — Pre-registration: meta-labelling of the P1 momentum-burst signal on ICICI Breeze 1-second history (1 Dec 2026, committed BEFORE any P1 trade is simulated on Breeze data)
Status when committed: 68 usable normal Breeze days (14 Aug – 23 Nov 2026). No P1 signal, trade or P&L has been
computed on Breeze data. Already known and disclosed: (a) unfiltered P1 lost about ₹100–150 per lot per trade in its
original test on Angel option candles (about 30 days of Oct–Nov 2026, which overlap these Breeze days); (b) P1 live paper
trades 25 Nov – 1 Dec: 34 trades, 17 winners, net +₹416 (Angel live data; NOT used here); (c) Part Q showed that costs
are about 2 points per unit, so a filter must raise P1's gross result well above that.

**Idea (owner's).** P1 fires on every momentum burst, and most bursts fail. A model that sees what the market looked like
at the moment of the signal may learn WHICH bursts are worth taking. It does not create new signals; it only skips some
P1 signals.

**P1 signal (exactly as the live engine, `scalp_research.r2_trigger`).** On Angel NIFTY 1-min candles (ONE_MINUTE, the DB
history): minute i fires if |close(i) − close(i−3)| ≥ 2 × ATR14(i) (ATR = mean high−low of the last 14 bars, min 5) and
EMA9 vs EMA21 agree with the move → CE (up) or PE (down). Window: bars closing 09:30–15:00. Strike = round(close(i)/50)×50;
expiry = `pick_expiry(day, skip0)` (the expiry the Breeze download used). T = the bar's close time (minute start + 60 s).

**Trade simulation (Breeze 1-second option trade bars).** Entry = first option bar close in (T+1 s, T+10 s] + ₹0.50
(stand-in for buying at the ask); none → no trade. Then every second, sell value = bar close − ₹0.50: target when sell
value ≥ entry + 10; stop when sell value ≤ entry − 10; otherwise exit at the last bar close − ₹0.50 at or before
entry + 300 s (if that bar is older than 15 s, the trade is "dropped" and reported). Net = sell − entry −
`charges_per_unit` (same function as Parts Q and K). Live position rules: one position at a time, 2-minute cooldown
after an exit, at most 10 trades a day. Label y = 1 if net > 0.

**Features (18, all known at T; computed only from data at or before T).**
1M candles: r3/ATR, ATR, (EMA9 − EMA21)/ATR, 15-min return/ATR, 60-min return/ATR, day move from the 09:15 open/ATR,
position in the day's range (close − low)/(high − low), minutes since 09:15, number of P1 triggers earlier that day.
Breeze futures (forward-filled ≤ 5 s): 10-s, 30-s and 60-s futures returns, signed in the trade's direction.
Breeze option (the traded contract): 60-s and 180-s change of the last trade price (signed), seconds with a trade in the
last 60 s, volume in the last 60 s, and the premium level. Calendar: trading days to expiry.

**Models and candidates (4).** LightGBM (n_estimators 200, learning_rate 0.03, num_leaves 7, min_child_samples 30,
subsample 0.8, subsample_freq 1, colsample_bytree 0.8, reg_lambda 5, seed 7) and logistic regression (standardised
features, C = 0.1). Each with take-thresholds p ≥ 0.55 and p ≥ 0.60 (break-even for ±10 with about 2 points of costs is
p ≈ 0.6). Candidates: LGB-0.55, LGB-0.60, LR-0.55, LR-0.60.

**Walk-forward.** Normal Breeze days (Part Q definition) up to and including 30 Nov 2026, oldest first. The first 40 days
are training only. Each later day is a test day: the models are refit on ALL earlier days' triggers (every P1 trigger,
labelled by its own simulated trade, ignoring the position rules), then score that day's triggers. Filtered trading on the
test day applies the live position rules to the accepted triggers only. Baseline = unfiltered P1 with the same rules.

**Run condition.** Run once, when at least **130** usable normal days exist (≥ 90 test days). This needs about 3 more
days of Breeze downloads (the owner's daily ICICI session token). The code refuses to run with fewer.

**A candidate passes only if ALL hold (test days only):**
1. ≥ 150 filtered trades;
2. net expectancy > 0, and the day-bootstrap (10,000 resamples) **1.25th percentile > 0** (Bonferroni, 4 candidates);
3. profit factor ≥ 1.2;
4. net expectancy > 0 in both the older and the newer half of the test days;
5. still > 0 at ₹1.00 each side;
6. **the filter adds value:** the day-paired bootstrap 1.25th percentile of (filtered − unfiltered expectancy) > 0.
None passes → **FAIL**, recorded here, and P1 stays as it is (PRACTICE, not proven). If several pass, the one with the
highest condition-2 lower bound is chosen.

**If one passes — Stage 2, forward test on real quotes before anything changes on screen.** The chosen filter, frozen
(trained on all Breeze days), scores the live P1 signals SILENTLY on Angel per-second recordings (real bid/ask, buy at
ask, sell at bid) for ≥ 20 sessions after its freeze date. It must show net expectancy > 0 and beat unfiltered P1 over
those sessions. Only then may the page show "P1 filtered" as a PRACTICE (not proven, paper-only) signal; never a real
BUY without the owner's own paper verification.

Code: `ml_pipeline/scalp_meta.py`, written after this commit and tested on synthetic data only before the run; it may not
change any number above. Results go below this Part, whatever they are.

**Part V note (7 Dec 2026 evening; written while coding, committed BEFORE the run; no P1 trade simulated on Breeze data;
only the usable-day count was read: 122 of 130).** Points the text above left open, fixed now:
* Trigger window: the trigger bar's minute-start label is 09:30–15:00 inclusive, exactly as the live engine (`hm`).
  ATR and EMAs use that day's 1-min bars only (live engine and `scalp_research.load_index`; days with < 300 Angel bars
  have no triggers and are listed). Strike = round(close/50)×50; expiry = the one in that day's Breeze file names.
* Breeze bars are labelled by the second they start. Features use only bars labelled ≤ T − 1 s (complete by T). Entry
  window (T+1 s, T+10 s] = bars labelled T+2 … T+10. Target/stop are checked on bars after the entry bar up to entry +
  300 s. A sell value is floored at ₹0.05.
* Trigger with no option file or no entry bar → no trade, no slot used, no training row. A dropped trade holds its slot
  to entry + 300 s and counts toward the 10 a day, is reported, and has no P&L or label.
* The 9 candle features are raw (signed) values; minutes since 09:15 are counted to T; "triggers earlier that day" counts
  every earlier trigger, ignoring position rules; the day's range uses bars up to and including the trigger bar.
  Trading days to expiry = `SessionCalendar.sessions_between(day, expiry)`.
* Logistic regression: missing values filled with the training median, then standardised. LightGBM gets them as they are.
* Condition 5 (₹1.00 each side): the same trades (same entry and exit bars) with costs recomputed.
* Halves: older = first ⌊n/2⌋ test days, newer = the rest (as Part Q). Condition 6: the same 10,000 resampled test days
  for both, trade-weighted expectancy, filtered minus unfiltered (seed 7).
* Run guard: `python -m ml_pipeline.scalp_meta run` refuses below 130 usable days, refuses a second run, and refuses
  09:00–15:45 on weekdays.

**Part V — Result (7 Dec 2026, 20:03; `python -m ml_pipeline.scalp_meta run`, the single run): FAIL.** 136 usable
normal Breeze days (14 May – 30 Nov 2026; 8 Nov excluded as not normal). The first 40 are training only; 96 test days
(13 Jul – 30 Nov; 14 Jul has no Angel candles, so no triggers). 2,684 P1 triggers, all with a contract and an entry bar.
* Unfiltered P1 (baseline) on the test days: 851 trades, 33.6 % winners, expectancy −2.53 points per unit
  (−₹164 per lot), PF 0.46; older half −1.98, newer half −2.99.
* LGB-0.55: 33 trades, −4.62 points. LGB-0.60: 3 trades, +5.26 points (all 3 won, far below the 150 needed).
  LR-0.55: 6 trades, −7.83. LR-0.60: 2 trades, −12.32.
No candidate meets condition 1 (≥ 150 trades), and the ones with more than 3 trades lose more than the baseline. The model
rates almost no P1 trigger at ≥ 0.55, so it cannot turn P1 into a winner. **P1 stays as it is (PRACTICE, not proven); no
Stage 2.** Report: `ml_pipeline/models/scalp_meta_report.json`.

## Part W — Pre-registration: limit-order (passive) entry for the order-flow model (1 Dec 2026 22:50, committed BEFORE the first test session of 2 Dec)
Why: the order-flow test (Parts K/L/O/P/T/U, unchanged by this Part) buys at the **ask**. The ATM spread is about
₹0.65–0.70, so every trade gives it away on entry. Part Q showed that costs of about 2 points per unit are what kill
scalps. Professional scalpers usually enter with limit orders. This Part measures, on the same test sessions, whether the
SAME model's signals make money when the entry is a limit buy at the bid. Nothing about the model, its features, labels,
training, thresholds or the main test's bars changes.

**Execution rule (per accepted signal; data at or after decision second i only).**
* The signals are the main test's: same walk-forward models, same p, same candidate thresholds, ATM only, at most 10 a
  session, and a 60 s cooldown after each exit.
* At e = i + 1 s, place a buy limit at B = best_bid[e] (no limit if the bid is missing or ≤ 0).
* **Filled** at B at the first second k in (e, e + 10 s] where best_ask[k] ≤ B, or where ltp[k] < B and volume
  rose at k (a trade printed below our price, so a resting order at B must have been filled first). Conservative: a trade
  printed AT B does not count as a fill (queue position is unknown).
* **Not filled** within 10 s → cancelled, no trade; the next accepted signal may be taken from e + 11 s.
* After a fill at second k, the exit is exactly as in the main test, with B in place of the ask entry: target when bid ≥
  B + T, stop when bid ≤ B − S (exit at that bid − ₹0.50 slip), otherwise the bid at k + N s (T/S/N of the candidate:
  y10 10/10/300, y15 15/15/600, y20 20/20/900). Net = exit − B − `charges_per_unit(B, exit)`. If the bid path has a gap
  (NaN), the trade is dropped and counted.
* Reported for each candidate: fill rate, mean net per unit (passive), and the market-entry result on the same signals.

**Pass bars (a separate test family).** At each fixed look (10, 20 and 30 test sessions), the passive trades of a
candidate must meet that look's main-test bars for min_trades, PF and AUC (AUC is the model's, identical to the main
test). The day-bootstrap expectancy percentile is **halved** because this adds a second family: 0.25th / 0.25th / 0.75th
percentile > 0 (main test: 0.5 / 0.5 / 1.5, unchanged). Futility, look timing and test sessions are the main test's.
Also required: fill rate ≥ 30 % at the final look.

**Decision.** If only the main test passes → as before. If only Part W passes → the chosen candidate may become a PAPER
signal shown as "LIMIT BUY at ₹B, cancel after 10 s". If both pass → the one with the higher bootstrap lower bound. The
two-key gate (model pass + the owner's switch file) and the owner's own paper verification still apply. Nothing becomes
a real order.

Code: `ml_pipeline/orderflow_features.py` gets a separate passive simulator and a report section, written after this
commit and tested on synthetic paths first. It may not change the main test's code paths or numbers.

**Not changed here (the owner's decision, open):** the cost assumption is 1 lot (₹76 a trade, about ₹1.17 per unit).
Brokerage is flat per order, so per-unit charges fall with more lots (2 lots ₹0.80, 3 lots ₹0.68, 5 lots ₹0.59 per
unit). It may be changed only to the lot count the owner will really trade, and only before the first test session
starts (2 Dec 09:15); otherwise it stays at 1 lot.

**Part W — WITHDRAWN (2 Dec 2026, by the owner, before any Part W code was written or any Part W result was computed).**
The owner does not want limit-order entries: when the price runs up, the order is not filled, and those are exactly the
trades wanted. Part W will not be coded, run or reported. The order-flow test stays exactly as in Parts K/L/O/P/T/U
(market entry at the ask, 1 lot of costs, the owner's decision of 1 Dec). The text above stays only as the record.

## Part X — Pre-registration: "moment-start" model, NIFTY 40-point moves in 5 minutes (4 Dec 2026 evening, committed BEFORE any Part X code is written or any Part X model is trained)
Why (the owner's request, 4 Dec): the earlier models (V11/V12 and the order-flow model of Parts K/L/O/P/T/U) gave
signals late, after the move was over. The owner wants a BUY signal at the start of a good move, or by about 20–30 % of
it, and only for good moves. This Part asks whether the recorded live order book shows a good NIFTY move before it
happens. **The order-flow test (Parts K/L/O/P/T/U) is not changed in any way:** its code, features, models, thresholds,
reports and look dates stay exactly as they are.

Status and disclosure when committed: 8 recorded sessions (25 Nov – 4 Dec 2026; full sessions 26 Nov, 27 Nov, 1 Dec,
2 Dec, 4 Dec). No Part X label has been joined to any feature and no model has been trained. Already seen: (a) the NIFTY
index path on 4 Dec 10:00–10:30 (a fall of about 200 points from 10:03, then a rise of about 220 points from 10:05:30
to 10:09), and the order-flow model's probabilities then; (b) counts of NIFTY moves per day (no model): on average
about 35 moves of 30+ points, 16 of 40+ points and 9 of 50+ points within 5 minutes per full session (2 Dec: 3 moves
of 40+). The move size was chosen from these counts (frequency only), with the owner, before any model result.

**Good move (label; owner-locked 4 Dec).** Decision second i, every 5 s from 09:20:00 to 15:00:00 (the order-flow
grid). Reference R = NIFTY index LTP at i + 1 s (1-s grid, forward fill at most 10 s, as in `orderflow_features.frames`).
Path = the index LTP over the next 300 s after i + 1.
* UP = 1 if the path reaches R + 40 before it reaches R − 15; else 0.
* DOWN = 1 if the path reaches R − 40 before it reaches R + 15; else 0. (UP and DOWN cannot both be 1.)
* MOVE = UP or DOWN. If the path has any gap (NaN), the labels are NaN and the row is excluded (and counted).
Because success is counted only from the signal's own price, a signal that comes after the move is over cannot score.

**Features (80; owner-locked 4 Dec).**
* The order-flow model's 71 features (`orderflow_features.FEATURES`, FEATURE_VERSION 5), read unchanged from the
  existing daily build files `data/flow_features/<day>.pkl`, row = ATM CE (atm_off 0, side CE), one row per decision.
* 9 new features, computed from the per-second recording on the same grid (data at or before i only):
  NIFTY index change over 120, 300 and 900 s (points); realised volatility = standard deviation of 1-s index changes
  over 60 s and 300 s; squeeze ratio = 60-s / 900-s realised volatility; distance from the session's running high and
  from the running low (since 09:15); futures 60-s volume divided by its average over the last 900 s (at least 120 s
  of history, else NaN).
* Not used in this Part (owner's decision): order-book thinning, VWAP or previous-day levels, CE-vs-PE flow, stock
  breadth. They may only be tested in a new, separately pre-registered Part.

**Model (two parts, one candidate).** LightGBM with the order-flow test's `LGB_PARAMS` and random_state 7.
* Part A: P(MOVE) — trained on all labelled rows.
* Part B: P(UP | MOVE) — trained on rows with MOVE = 1 only.
* P_up = P_A × P_B; P_down = P_A × (1 − P_B).

**Signal rule.** At a decision, if max(P_up, P_down) ≥ t → signal CE (up) or PE (down). After a signal, no new signal for
300 s. At most 5 signals a session. The threshold t is chosen from TRAINING days only: out-of-fold predictions over the
training days (leave-one-day-out refits), then the t that gives on average 4 signals a training day under the same
signal rules (target 3–5 a day, owner-locked). Nothing from the test day is used.

**Walk-forward and test sessions.** The order-flow test's session rules (Part O): a session is a test session if it is
full (decisions from ≤ 09:35 to ≥ 14:30) and at least 5 earlier sessions are trainable (≥ 2 h of decisions). For each
test session the models and t are refit on ALL earlier trainable sessions. Today this gives test sessions 2 Dec and 4 Dec;
every later full session is added in order.

**A signal succeeds** if its side's label is 1 (CE: UP = 1; PE: DOWN = 1). A signal with a NaN label is dropped and
counted.

**Pass (owner-approved 4 Dec), checked at 10, 20 and 30 test sessions — ALL must hold:**
1. at least 45 % of the signals succeed;
2. at least 30 signals;
3. at least 45 % succeed in BOTH the older and the newer half of the test sessions (split by session, equal counts; the
   middle session goes to the older half when the count is odd).
A look with fewer than 30 signals gives no verdict; the next look decides. Not passed by 30 test sessions → **FAIL**,
recorded here. Pass at any look → **PASS**, recorded here. With a 40-point target and a 15-point stop, about 27 %
success is the break-even before option costs, so the 45 % bar leaves a margin.

**Reported every time (information only, not pass rules):** signals per session, success %, both halves, the average
NIFTY points per signal (+40, −15, or the change at 300 s), the share of the day's good moves that got a signal, and
"earliness" for each successful signal = (signal price − the move's start) / (the move's end − its start), where the
start is the lowest (UP) or highest (DOWN) index price in the 300 s before the signal and the end is the highest (UP) or
lowest (DOWN) in the 300 s after it.

**Not part of this Part.** Option P&L (premium, spread, costs) is not measured here. If Part X passes, a new Part, agreed
with the owner first, must check the same signals on the recorded option quotes (buy at ask, sell at bid). Nothing
appears on the dashboard and nothing becomes a signal without a new owner decision. Paper only; never a real order.

**Running, and isolation from the order-flow test.** Code: `ml_pipeline/moment_start.py`, written after this commit and
tested on synthetic data first; it may not change any number above. It runs as a separate process after the 15:35 EOD
job has finished, reads the recordings and feature files without writing them, and writes only its own files
(`ml_pipeline/models/moment_start/`, `data/moment_start/`). It does not import into or change the ML server, the
recorder, the EOD job or any `orderflow_*` file, and no server restart is needed. Before and after the first run, the
SHA-256 fingerprints of the order-flow models (y10/y15/y20.pkl), `orderflow_model_report.json`,
`orderflow_live_parity.json` and `data/flow_features/wf_cache.cache` are compared and must be identical, and the full
unit-test suite must pass. Results go below this Part, whatever they are.

**Part X — code and first information read (6 Dec 2026, Sunday; no verdict).** Code `ml_pipeline/moment_start.py`
and `tests/test_moment_start.py` (20 synthetic tests; full suite 42 tests OK). Run once after hours: 2 test sessions
(2 Dec, 4 Dec), 10 signals, 0 succeeded, average +0.07 NIFTY points a signal. All 10 signals came between 09:20 and
09:49: the threshold gives about 4 a day on average, and the model's P is highest in the first half hour, so the 5-a-day
cap is used up early. Part A (move coming, any direction) ranked rows better than chance (AUC 0.67 and 0.64), but at
the 4 Dec 10:03–10:09 moves P stayed far below the threshold (0.002–0.08) and leaned to PE during the rise. Too few
sessions for any conclusion; nothing is changed. Order-flow fingerprints (3 models, report, parity, wf_cache, 8 feature
files) were identical before and after the run.

## Part Y — Pre-registration: order-flow model v2, direction from the full order book (7 Dec 2026 night, committed BEFORE any Part Y code is written, any Part Y feature is computed or any Part Y model is trained)
Why (the owner's request, 7 Dec): the owner saw that the order-flow model trades like a coin toss and asked for a model
that really reads the order book. An audit of the running test (descriptive, no rule chosen from it) found:
(a) **direction is a coin toss** — on the 3 test sessions (2, 4, 7 Dec), when exactly one of ATM CE / ATM PE reached its
target first, the model's higher probability was on the right side 47.0 % (y10, 4,712 moments), 47.9 % (y15, 4,168) and
50.6 % (y20, 3,648) of the time; its CE and PE probabilities move together (correlation 0.52–0.60), so it senses that
"something will move" (AUC 0.66 / 0.61 / 0.55 for "either side hits") but not which way;
(b) **it reads the clock and the day type, not the order flow** — about 75 % of the live y15 model's split gain comes from
level features (seconds since the open 15 %, day move 12 %, IV change since the open 12 %, IV level 9 %, day range 7 %,
premium, money-ness, days to expiry, raw volumes, OI), plus 7 % from the CE/PE flag; with 9 training sessions this
memorises the days;
(c) **opening trades** — of the rows above threshold, 81 of 195 (y15) and 149 of 166 (y20) were in the 09:xx hour, with
10 % and about 1 % target-first;
(d) **most of the recorded book is unused** — the recorder saves 41 market-data columns (5 levels of price / quantity /
number of orders since 30 Nov, order counts at the best level, last traded quantity); the model loads 11.
**The order-flow test (Parts K/L/O/P/T/U) and Part X are not changed in any way;** they keep running and reporting
until the owner decides otherwise.

Disclosure when committed: 9 recorded sessions (25 Nov – 7 Dec 2026). Five-level depth exists from 30 Nov: 30 Nov
(from 10:09), 1, 2, 3 (from 10:01), 4 and 7 Dec. Already seen: the audit numbers above, the old models' trades, the
NIFTY paths of 4 Dec 10:00–10:30 and 7 Dec, futures quote snapshots (spread median 4–6 points, 10th percentile about
1 point), ATM option spread median ₹0.20–0.25. No Part Y feature has been computed, no Part Y label has been joined to
anything, and no relation between any order-book quantity and later prices has been measured. The features below come
from the order-flow literature (order-flow imbalance, multi-level OFI, micro-price, order-count imbalance) and from the
audit's lessons (no clock or day-level inputs, no built-in CE/PE bias), not from testing on data. The 09:30 start is the
owner's suggestion after seeing the opening losses; it is judged only on new sessions.

**Grid and data.** Per-second recording `data/flow_1s/<day>.csv.gz`, every column, on a 1-s grid 09:15:00–15:30:00,
forward-filled at most 10 s (as `orderflow_features.frames`). Decision seconds every 30 s from **09:30:00 to 15:00:00**
(661 a session). Instruments: NIFTY index (IDX), the near-month NIFTY future (FUT), the 10 heavy stocks (EQ) and the
ATM CE and PE of the nearest expiry (expiry day included), ATM K = round(index / 50) × 50 at the decision second.
Everything is computed from data at or before the decision second.

**Labels (NIFTY index LTP, symmetric).** Reference R = index at decision + 1 s; path = the next 300 s after it.
MOVE = 1 if the path reaches R + 20 or R − 20; UP = 1 if R + 20 comes first, 0 if R − 20 comes first, NaN if MOVE = 0.
A gap (NaN) in the path makes the row unlabelled (excluded and counted). Why 20 points / 5 minutes: about ₹10 on an ATM
option, roughly 8 times the round-trip cost of about ₹1.2 per unit, over the owner's 5-minute candle. The futures mid is
not used for labels because its snapshot spread (median 4–6 points) is noisy.

**Features (25; 20 directional, 5 not).** Book notation per instrument and second: bid prices b1..b5, bid quantities
q1..q5, bid order counts n1..n5 (level 1 = best_bid / bid_qty1 / bid_orders1; levels 2–5 = bid_px*, bid_q*, bid_n*);
the same for the ask (a, aq, an). imb(x, y) = (x − y) / (x + y). Volatility-scaled change over w seconds:
z_w = change over w / (std of 1-s changes over the last 900 s, at least 300 s, × √w).
* Futures (8 + 3): fut_imb1 = imb(q1, aq1); fut_imb5 = imb(Σq1..5, Σaq1..5); fut_nimb1 = imb(n1, an1);
  fut_size1 = ln[((q1+1)/(n1+1)) / ((aq1+1)/(an1+1))] (average order size bid vs ask); fut_mlofi15 and fut_mlofi60 =
  multi-level OFI: for each level k and second s, e_k = q_k(s)·[b_k(s) ≥ b_k(s−1)] − q_k(s−1)·[b_k(s) ≤ b_k(s−1)]
  − aq_k(s)·[a_k(s) ≤ a_k(s−1)] + aq_k(s−1)·[a_k(s) ≥ a_k(s−1)], summed over k = 1..5 and over 15 / 60 s, divided by the
  300-s mean of (Σq + Σaq) / 2; fut_micro = (micro-price − mid) / spread with micro-price = (a1·q1 + b1·aq1) / (q1 + aq1);
  fut_aggr60 = 60-s aggressor share (volume increase signed +1 if LTP ≥ the previous second's ask, −1 if ≤ the previous
  bid, else 0; signed sum / total, at least 10 s with volume); fut_rz15, fut_rz60, fut_rz300 = z of the futures mid.
* Index (1): lead15 = (futures mid change − index change over 15 s) / (900-s std of 1-s index changes × √15).
* ATM options, CE minus PE (6): opt_imb5_diff, opt_nimb1_diff, opt_mlofi60_diff (each side scaled by its own depth),
  opt_aggr60_diff, opt_size1_diff (as the futures definitions, CE value − PE value) and
  opt_vol_ratio = ln[(CE 60-s volume + 1) / (PE 60-s volume + 1)].
* Stocks (2): stk_imb5 = mean of the 10 stocks' imb(Σq1..5, Σaq1..5); stk_rz60 = mean of their 60-s z of the mid.
* Not directional (5): fut_spread_rel = futures spread / its 900-s median; fut_depth_rel = futures 5-level depth / its
  900-s median; fut_vol_rel = futures 60-s volume / its 900-s mean; rv_ratio = 60-s / 900-s std of 1-s index changes;
  opt_spread_rel = mean of ATM CE and PE spreads / its 900-s median.
* Deliberately NOT used: time of day, days to expiry, IV level or change, premium, day move / range, raw volumes or OI,
  the CE/PE flag, VIX (it is not up/down symmetric).

**No built-in up/down bias (mirror).** The mirror of a row multiplies the 20 directional features by −1 (CE and PE swap)
and leaves the 5 others unchanged. Every training row is used twice, as itself and as its mirror (UP flipped, MOVE
unchanged). Predictions are symmetrised: A_s(x) = ½[A(x) + A(mirror x)], B_s(x) = ½[B(x) + 1 − B(mirror x)], so an exact
mirror image of the book always gets the exact opposite direction.

**Model (two parts, one candidate).** LightGBM, n_estimators 300, learning_rate 0.03, num_leaves 7,
min_child_samples 200, subsample 0.8, subsample_freq 1, colsample_bytree 0.7, reg_lambda 10, random_state 7.
Part A: P(MOVE) on all labelled rows. Part B: P(UP | MOVE) on MOVE = 1 rows. P_up = A_s × B_s; P_dn = A_s × (1 − B_s).

**Signal and trade rule.** At a decision, if max(P_up, P_dn) ≥ t → signal: buy the ATM CE (up) or PE (down), 1 lot.
Entry = that option's ask at decision + 1 s (none → no trade, counted). Exit at the option's bid at the first second the
index path hits R + 20 or R − 20, or at decision + 1 + 300 s; a stop exit (the barrier against the signal) gets −₹0.50
slip; sell floored at ₹0.05. Net per unit = sell − entry − `charges_per_unit` (1 lot, as Parts K/L). After a signal, no new
signal until 60 s after that trade's exit. At most 5 signals a session. Threshold t from TRAINING sessions only:
leave-one-session-out predictions over the training sessions, then the t that gives on average 4 signals a training
session under the same rules (ties → the higher t).

**Sessions.** Eligible = five-level depth recorded (futures level-2 price present in ≥ 90 % of futures rows).
Trainable = ≥ 2 h of decisions. Full = decisions from ≤ 09:35 to ≥ 14:30 (Part O).

**Stage 0 — stop rule on the sessions already recorded (one run, right after the code).** Leave-one-session-out over the
eligible trainable sessions up to 7 Dec (30 Nov, 1, 2, 3, 4, 7 Dec): each session predicted by A and B trained on the
other five. Measure the pooled direction accuracy of B_s on ALL rows with MOVE = 1 (UP predicted when B_s > 0.5).
**If it is ≤ 52 % → Part Y FAILS at Stage 0** and stops: the recorded book shows no usable direction information. Above
52 % → Stage 1. Also reported, information only: A and B AUC, accuracy per session with a day-bootstrap interval, and
the signals the rule would have given. These sessions were already seen, so Stage 0 is never counted as a test result.

**Stage 1 — forward test on new sessions.** Test sessions = full eligible sessions recorded AFTER the Part Y code commit,
in order. For each, A, B and t are refit on ALL earlier trainable eligible sessions (none of the test session). Looks at
10, 20 and 30 test sessions. A look passes only if ALL hold:
1. at least 2.5 signals per test session (25 / 50 / 75);
2. direction: of the signals whose index path hit a barrier, ≥ 55 % hit their own side first, and the day-bootstrap
   (10,000 resamples of sessions) 2.5th percentile is > 50 %;
3. net option expectancy (₹ per unit after costs) > 0, and its day-bootstrap 2.5th percentile > 0;
4. profit factor ≥ 1.2;
5. net expectancy > 0 in both the older and the newer half of the test sessions (Part X split).
Pass at any look → **PASS**, recorded here. Futility at 20: net expectancy ≤ 0 and direction ≤ 52 % → **FAIL**. Not passed
at 30 → **FAIL**. Every evening report shows (information only) signals with time, side, P, result and ₹ per lot,
direction accuracy, and A / B AUC.

**After a PASS (not before):** a new Part, agreed with the owner, runs the same model live and silently with a feature
parity check for at least 10 sessions; only then may a PRACTICE (paper, not proven) signal appear on the page. Nothing
here places an order; real money is only ever the owner's own decision.

**Running and isolation.** Code: `ml_pipeline/orderflow_v2.py` and synthetic tests, written after this commit; they may
not change any number above. It reads `data/flow_1s` only and writes only `data/orderflow_v2/` and
`ml_pipeline/models/orderflow_v2/`. It never writes `data/flow_features/`, `ml_pipeline/models/orderflow_live/`, the
order-flow report or parity files, or any Part X file, and it is not imported by the ML server, the recorder or the EOD
job (no restart needed). It runs by hand after hours (refuses 09:00–15:45 on weekdays). SHA-256 fingerprints of the
order-flow models, report, parity file, wf_cache and the Part X report are compared before and after the first run and
must be identical; the full test suite must pass. Results go below this Part, whatever they are.

### Part Y amendment A — corrections found on review, before any code (7 Dec 2026, about 20:30; committed BEFORE any Part Y code is written, any Part Y feature is computed or any Part Y model is trained)
Why: the owner asked for the whole plan to be checked again for mistakes before coding. The review read the recorder and
tick-stream code and profiled the six Stage 0 sessions for data quality.

**Looked at since the Part Y commit (disclosure).** Per session:
* row counts per instrument, the share of seconds with a fresh row, gaps, spreads, depth per level, level ordering and
  latency;
* the Windows power log;
* the unconditional index label base rates (share of decisions with MOVE = 1, and the share UP among them).

No Part Y feature was computed and nothing was related to later prices. Facts:
1. **Daily recording hole.** Every session has a gap of about 24–27 minutes, starting 14:13–14:19 and ending
   14:38–14:42. The laptop enters Modern Standby at those times (Windows Kernel-Power events 506/507; the same on
   24–25 Nov). About 7 % of each session is lost for both models, plus features that need the last 300–900 s, until
   about 14:55.
2. **The futures book is thin.** NIFTY29DEC26FUT, all six sessions:
   * the best level holds 1–2 orders (median), median quantity 130 (2 lots); the five-level total is about 1,000;
   * spread median 3.9–6.3 points (p90 9–11);
   * a new packet about every 1.6 s;
   * the last trade lies inside the quote 76–79 % of the time, and volume rises in about a third of the rows.
   So level-1 futures measures (imbalance, order counts, average order size, micro-price) describe one or two orders.
   The futures mid also jumps by about half the spread when one quote moves, which is the size of a 15-second NIFTY move.
3. **The index, the options and the stocks are clean.**
   * Index: a row in about 91–93 % of seconds outside the hole.
   * ATM CE and PE of the nearest expiry: quotes at about 100 % of decisions that have an index value; spread median
     ₹0.15–0.45; all five levels present.
   * The 10 stocks: all five levels; spread about 1 bp.
4. **Laptop clock.** 0–4 s behind the exchange, drifting about 1 s a day since 1 Dec. All instruments share this clock,
   so features and labels stay aligned.
5. **Label base rates** (30 Nov, 1, 2, 3, 4, 7 Dec):
   * MOVE: 15.6 / 50.5 / 33.2 / 37.5 / 53.3 / 24.0 % (pooled about 36 %, about 1,200 rows for Part B);
   * UP among MOVE: 91.5 / 39.1 / 46.7 / 45.5 / 47.0 / 50.4 %.

**Corrections.** They replace the Part Y text where they differ; everything else in Part Y stands.

**Y-A1 Signal rule.** *Mistake:* max(P_up, P_dn) ranks moments by "will it move", not by "which way".
* With A_s = 0.8 and B_s = 0.5 the old rule scores 0.40, which is a coin toss. It still outranks A_s = 0.4 and
  B_s = 0.9, which scores 0.36.
* A trade's expected result is about 10 × [P(own side first) − P(other side first)] − costs.
* New rule: D = P_up − P_dn = A_s × (2B_s − 1). Signal if |D| ≥ t: CE if D > 0, PE if D < 0.
* The threshold rule now applies to |D|: leave-one-session-out on the training sessions, the t that gives 4 signals a
  session, ties → the higher t.
* t is searched over 300 quantiles of the training |D| values, q = 1 − 10^x, with x evenly spaced from log10(0.5) to
  log10(0.0005).

**Y-A2 Exit timing.** *Mistake:* the exit took the bid in the same second the index touched the barrier, while the entry
waits 1 s.
* Exit = the option's bid 1 s after the first second the path reaches R ± 20 (a stop keeps its −₹0.50), or else the bid
  at decision + 1 + 300 s.
* If that bid is missing, take the first bid within the next 10 s. If there is none, the trade is "unresolved": counted,
  with no P&L.
* A decision whose 300-s index path has a gap (unlabelled) gives no trade; such decisions are counted.

**Y-A3 Features.** *Mistakes:* 11 of the 25 features came from the futures book, which is the thinnest one, and Part A had
no measure of how volatile the market is right now. The same measures move to the books where they are clean, and one
volatility level is added. **22 features replace the 25:**
* Index (3): ix_rz15, ix_rz60, ix_rz300 = z of the index change, using the Part Y z definition with σ = std of 1-s index
  changes over the last 900 s (at least 300 s). These replace fut_rz15/60/300.
* Options-implied forward lead (1): syn_lead15 = [(F(t) − F(t − 15)) − (index(t) − index(t − 15))] / (σ × √15).
  F = K + CE mid − PE mid at the decision's ATM strike K, with the same K at both times. This replaces lead15 on the
  futures mid.
* Futures (2): fut_imb5 and fut_mlofi60, the five-level, 60-s aggregates that are not just one or two orders.
  fut_imb1, fut_nimb1, fut_size1, fut_micro, fut_mlofi15 and fut_aggr60 are dropped.
* Stocks (5):
  * stk_imb5 and stk_rz60, as in Part Y;
  * stk_mlofi15, stk_mlofi60 and stk_aggr60, which apply the futures definitions to each stock (MLOFI scaled by the
    stock's own 300-s depth);
  * each is the mean over the stocks that have a value, at least 5 of the 10.
* ATM options, CE − PE (6): unchanged.
* Not directional (5):
  * vol_reach = σ × √300 / 20, the typical 5-minute index move measured in barrier widths. This is NEW: it is what most
    decides whether ±20 is reached.
  * rv_ratio and opt_spread_rel: unchanged.
  * opt_act_rel = (CE + PE 60-s volume) / (the sum of the two contracts' 900-s mean 60-s volumes). It replaces
    fut_vol_rel.
  * stk_depth_rel = the mean over the stocks of 5-level depth / its 900-s median. It replaces fut_depth_rel.
  * fut_spread_rel is dropped.

The 17 directional features form the mirror set (× −1); the mirror leaves the 5 others unchanged. Still not used: time of
day, days to expiry, IV, premium, day move or range, raw volumes or OI, the CE/PE flag, VIX.

**Y-A4 Part B model.** *Mistake:* a tree model was planned for a weak, mostly straight-line effect learnt from about
1,200 rows.
* B = logistic regression without an intercept, on the 17 directional features.
* Each feature is divided by its standard deviation on the mirrored training rows, clipped to ±4, and missing values are
  set to 0. L2 regularisation with C = 0.1.
* Without an intercept, B(mirror x) = 1 − B(x) exactly, so B_s = B.
* Part A stays LightGBM, with the Part Y parameters, on all 22 features and mirrored rows; A_s is symmetrised as before.

**Y-A5 Clarifications.**
* A decision needs an index value at the decision second.
* opt_spread_rel and opt_act_rel use each contract's own 900-s history, because the ATM pair can change.
* stk_rz60 is computed per stock (mid change over 60 s / (900-s std of 1-s mid changes × √60)), then averaged.
* In Stage 0, a row with B_s exactly 0.5 counts as half right. Stage 0's information-only signals use, for each
  held-out session, a t from leave-one-out over the other five sessions.
* The first Stage 1 test session is 8 Dec 2026, because the code is committed on the night of 7 Dec. Sessions up to
  7 Dec are training only.
* Per-session tables are cached in `data/orderflow_v2/`.

**Unchanged:**
* the labels: index, ±20 points, 300 s, R = index at decision + 1 s;
* the mirror principle;
* the Stage 0 stop rule: pooled direction accuracy ≤ 52 % → FAIL;
* the Stage 1 test sessions, looks, pass rules and futility rule;
* the PRACTICE path;
* the isolation and fingerprint rules.

**Owner note (not part of the test).** Keeping the laptop awake 09:15–15:30 (lid open, charger in) removes the daily
25-minute hole for both models.

### Part Y — Stage 0 result (7 Dec 2026, 20:18; `python -m ml_pipeline.orderflow_v2 stage0`, the single run): **FAIL — Part Y stops**
Code: `ml_pipeline/orderflow_v2.py` with 21 synthetic tests, committed at 20:17 (1e5e6e4 / mirror 4818212); the full
suite (81 tests) passed. Before the run, the six session tables were built and checked for coverage only: 0–3 % missing
per feature, and every labelled row had an entry and an exit. No relation to labels was looked at.

* **Data.** Sessions 30 Nov, 1, 2, 3, 4 and 7 Dec, all eligible and trainable (30 Nov and 3 Dec start late): 3,505
  decisions, 3,365 labelled, 1,213 with MOVE = 1.
* **The stop rule.** B's pooled direction accuracy on the 1,213 MOVE rows was **46.9 %** (day-bootstrap 95 %:
  44.7–49.1 %). That is ≤ 52 %, so **FAIL**.
  * Per session: 42.7 / 48.6 / 51.3 / 47.5 / 44.4 / 44.4 %.
  * B AUC 0.482. A AUC 0.578 (per session 0.42–0.69): "a move is coming" is weakly predictable, the direction is not.
* **Information only: the signals the rule would have given.** Each held-out session used a t from leave-one-out over
  the other five. Result: 18 trades on 4 sessions; 12 reached a barrier and 33 % of those hit their own side first;
  expectancy −5.69 points per unit (−₹370 per lot); PF 0.24.
* **The old models were not touched.** The SHA-256 fingerprints of the seven order-flow and Part X files were identical
  before and after the run.
* **Diagnostic after the verdict (information only; it changes nothing).**
  * Fitted and scored on the same rows, B is right 53.9 % of the time over all six days together, and 59–73 % when each
    day is fitted on itself.
  * The logistic coefficients change sign from day to day. For example, opt_vol_ratio is +0.42 on 30 Nov and −0.48 on
    1 Dec; fut_mlofi60 is +0.26 and −0.57.
  * With so few rows per day, much of a one-day fit is noise, and whatever a day shows does not carry over to the next
    day. Held-out accuracy a little below 50 % is a known effect of leave-one-out with few days when nothing carries over.
* **Meaning.** In the recorded 1-s, five-level book, the next-5-minute NIFTY direction is not predictable in a way that
  transfers from one day to another. No Stage 1 and no PRACTICE signal. The running order-flow test (Parts
  K/L/O/P/T/U) and Part X continue unchanged.

## Part Z — Pre-registration: outcome ledger, reporting only (7 Dec 2026, about 22:55; committed BEFORE any Part Z code is written)
**Origin.** Proposal E1 in `docs/DIRECTION_RESEARCH.md`, from the owner's pasted assignment of 7 Dec. The owner said to
start it the same night.

**What it is.** A measuring tool, not a hypothesis. It trains no model, makes no signal, filter or PRACTICE strategy,
and places no order.
- Code: `ml_pipeline/outcome_ledger.py`.
- Tests: `tests/test_outcome_ledger.py` (synthetic data only).

**Isolation.**
* **Reads:**
  * `data/flow_1s/<day>.csv.gz`, keeping only the index and the CE/PE rows. Futures, stock and VIX rows are dropped on
    load: the owner's 7 Dec rule is no futures data in new work.
  * `ml_pipeline/models/moment_start/moment_start_report.json`, read-only, for Part X's signals.
  * `db/custom.db`, table `scalp_paper_trades`, opened read-only.
* **Writes only:** `data/outcome_ledger/<day>.pkl` and `ml_pipeline/models/outcome_ledger/outcome_ledger_report.json`.
* **Untouched.** Nothing imports it: not the ML server, the recorder, the EOD job, the UI, the order-flow test (Parts
  K/L/O/P/T/U), Part X or ATC. None of them changes.
* **When it runs.** The CLI refuses 09:00–15:45 on weekdays, and nothing schedules it.

**Rows.**
* The 1-s grid starts at 09:15:00, with forward fill ≤ 10 s, as the other recorder readers use.
* The per-session table holds every second from 09:20:00 to 15:00:00, so that Part X signals and paper trades can be
  looked up.
* All baselines use only the **decision rows**: every 5 s from 09:20:00 to 15:00:00.
* For each row:
  * strike K = the index at that second, rounded to 50;
  * options of the nearest expiry, including expiry day (as the order-flow test);
  * reference second e = row + 1 s;
  * path = the next 300 s.

**Four outcome classes.**
* **On the NIFTY index** (primary, the owner's "Changli moment"):
  * clean up: R + 40 is reached before R − 15;
  * clean down: R − 40 is reached before R + 15;
  * two-sided: neither, but the path touched R ± 40;
  * none: otherwise.
  * A row is unlabelled if any index value in the path is missing.
* **On the ATM synthetic forward** F = K + CE mid − PE mid (secondary): the same rule.
  * A mid exists only when bid > 0 and ask ≥ bid.

**Executable net (₹ per unit) for both sides on every row.**
* Buy the ATM CE (PE) at the ask of second e.
* Exit 1 s after the second the index first reaches:
  * +40 (CE) or −40 (PE): "win";
  * 15 points against: "stop", exiting at the bid − ₹0.50;
  * otherwise exit at e + 301 s: "timeout".
* The exit price is the first bid > 0 within 11 seconds from the exit second, with a floor of ₹0.05.
* Charges: `charges_per_unit` (₹40 brokerage per lot round trip, plus STT, exchange, SEBI, GST and stamp duty).
* These are the same rules as diagnostics D4/D5.

**Report (descriptive only).**
1. **Per session:** rows, labelled rows, expiry, an expiry-day flag, and a full-session flag (data from 09:20 to 15:00).
2. **Class shares** for both labels, by time bucket (09:20–09:45, 09:45–11:30, 11:30–13:30, 13:30–15:00) and overall,
   plus an index × forward agreement matrix.
3. **Payoff table:** mean, median and n of the CE and PE net for each index class, for the open (before 09:45), after
   the open, and all rows.
4. **Baselines.** Every selection × side, using only decision rows where both nets exist. Each shows mean net per unit,
   ₹ per lot, clean-move share, rows, sessions and a session-bootstrap 95 % interval (2,000 resamples of whole
   sessions, seed 7).
   * **Selections:**
     * ALL;
     * OPEN (09:20:00–09:44:55);
     * AFTER_OPEN (from 09:45:00);
     * RV_HIGH: 300-s realised volatility of 1-s index changes (at least 150 s of data) at or above the 90th
       percentile of all earlier sessions' decision rows. The first session has no threshold.
     * RV_HIGH ∩ AFTER_OPEN.
   * **Sides:**
     * RANDOM: the mean of CE and PE, i.e. a fair coin's expectation;
     * CE; PE;
     * MOM30: CE if the index rose over the last 30 s, PE if it fell, none if flat;
     * REV30: the opposite of MOM30;
     * MAJORITY: the side with more clean episodes over all earlier sessions (runs of 5-s rows of one clean class);
       none for the first session or a tie;
     * PERFECT: the right side on clean index moves and RANDOM elsewhere. This is a bound, not something achievable.
5. **Break-even.** For each selection, from its own payoffs:
   * the share of clean-move rows needed at direction accuracy 50 / 55 / 60 / 70 / 80 / 100 %;
   * the direction accuracy needed at the selection's actual share.
6. **Part X signals** (from its report). For each signal:
   * the index class and the forward class;
   * the executable net of its side, and RANDOM on the same row;
   * the overall RANDOM mean for its time bucket.
7. **Paper trades** (PRACTICE and SHADOW), for each trade whose opening second falls in a recorded session between
   09:20:00 and 15:00:00:
   * the classes that followed;
   * the ledger net for its side and for the other side, and RANDOM;
   * its own recorded net, for reference.
   * The ledger uses the ATM strike and its own expiry rule, so these may differ from the trade's actual contract.
8. **A decision helper** (a pure function; no live code uses it).
   * Input: four class probabilities and a payoff table.
   * Output: the expected net of CE and PE. BUY CE or BUY PE only if the larger one is above a margin; otherwise NO
     TRADE.
   * Any later Part must pre-register its own probabilities, payoff source and margin.

**Rules.**
* **Descriptive only.** Nothing here becomes a signal, a PRACTICE strategy or a filter.
* **A good-looking baseline proves nothing.** It would need its own pre-registered Part, judged only on sessions
  recorded after that Part's commit.
* **Numbers are fixed.** No number above changes after the results are seen. Any change is a dated amendment,
  committed before the next run.
* **Trial count.** Part Z counts in the running count (idea 24) as a reporting tool, not as a hypothesis.

### Part Z — first run (7 Dec 2026, 22:48; `python -m ml_pipeline.outcome_ledger run`): descriptive, on development sessions only
**Run.**
- Code 154f32a (mirror fa4fa56), with 30 synthetic tests; the full suite (111 tests) passed. The run took about 30 s.
- SHA-256 fingerprints of seven files were identical before and after: the order-flow live models, the Part X report
  and cache, `orderflow_features.py` and `moment_start.py`.
- Report: `ml_pipeline/models/outcome_ledger/outcome_ledger_report.json`.

**Sessions.**
- Nine sessions, 25 Nov – 7 Dec. 1 Dec is an expiry day.
- Five sessions do not span 09:20–15:00: 25 Nov, 30 Nov, 3 Dec, 4 Dec and 7 Dec.
- 30,352 decision rows have an index class and both nets.
- Clean index episodes: 110 up and 122 down. MAJORITY is PE for every session after the first, so it equals the PE
  rule.

**Index classes.**
- All rows: clean up 4.0 %, clean down 3.5 %, two-sided 0.7 %, none 91.7 %.
- 09:20–09:45: 15.5 / 12.3 / 4.2 / 68.1 %.
- These match diagnostic D5.

**Forward classes** (all rows): clean up 6.5 %, clean down 5.5 %, two-sided 1.1 %, none 86.9 %.
- When the index made a clean move, the forward made the same move 94 % of the time (1,145 of 1,223 up; 1,000 of
  1,059 down).
- But 1,474 clean forward moves (805 up, 669 down) had no move at all on the index. The forward, built from two option
  quotes, is noisier than the index.

**Payoff per unit, all rows.**

| Index class | CE | PE |
|---|---|---|
| Clean up | +24.06 | −10.53 |
| Clean down | −11.48 | +22.10 |
| Two-sided | −12.93 | −10.56 |
| None | −2.56 | −2.02 |

**Baselines** (mean per unit, 95 % session-bootstrap interval). Every rule loses.
- ALL:
  - RANDOM −1.73 [−1.97, −1.49];
  - MOM30 −1.92 [−2.27, −1.57];
  - REV30 −1.54 [−1.78, −1.29], the mild reversal seen in D2b/D2c.
- The only intervals above zero belong to PERFECT, which is a bound:
  - OPEN +2.79 [+0.09, +5.42];
  - RV_HIGH +4.69 [+2.10, +5.77].

**Selection.** A plain, causal volatility filter is the best "is there a move" rule found so far.
- RV_HIGH means rv300 at or above the 90th percentile of earlier sessions. The threshold was about 1.3 points per
  second on every session.
- It picked 2,309 rows, and 34.9 % of them were followed by a clean move; 29.2 % after 09:45.
- For comparison, the Part X move model's top 5 % scored 21.9 % (D5).
- The direction accuracy needed on its clean moves is 58.7 % (62.5 % after 09:45). In the opening window it is 68 %,
  and over all rows no accuracy is enough.

**Part X's 14 test signals.**
- Its side netted −0.38 per unit, against RANDOM −3.11 on the same rows.
- One signal was followed by a clean move in its direction and two by one against.
- Far too few to read.

**PRACTICE paper trades** (30 scored, 4 sessions; scored at the ATM strike with Changli exits).
- The chosen side beat RANDOM at the same moments by +1.78 per unit (standard error 1.94).
- That is not distinguishable from zero.

**Meaning.** The bar for any later direction rule is now measured: about **59–63 % accuracy on clean moves at volatile
moments**, after costs. Our models so far reach 47–49 %. Under the Part Z rules, nothing here is a signal or a filter.

## Part AA — Pre-registration: next-session regime map from public option positioning, Stage A, description only (7 Dec 2026, about 23:20; committed BEFORE any Part AA code is written)
**Origin.** Idea 33 (`docs/RESEARCH_LOG.md`, 7 Dec, second entry) and proposal E2 in `docs/DIRECTION_RESEARCH.md`. The
owner said yes on 7 Dec night.

**Options-only version** (owner's no-futures rule). It reads only:
- the four option columns of `participant_oi`;
- the CE/PE rows of `option_eod`.

The futures columns and the FUT rows of `option_eod` are never read.

**What I looked at before writing this (inputs only, no price outcome).**
- **Schemas and coverage.** `participant_oi`, `option_eod` and NIFTY FIVE_MINUTE candles all hold the same 377
  sessions, 2 Jun 2025 – 7 Dec 2026.
- **Bars per session:** 290 sessions have 75 bars, 85 have 73–74, and the two Muhurat sessions have 12 and 17.
- **`option_eod`** has 1,131 FUT rows with strike 0.
- **Raw contract counts:**
  - FII + Pro were net long index puts on 100 % of days and net long index calls on 30 %.
  - The hedgers' sign therefore points almost always one way. So the primary split below is relative, not by sign.

**Hypothesis.** Baltussen, Da, Lammers & Martens 2021; Ni, Pearson, Poteshman & White 2021.
- The groups that delta-hedge damp moves when they hold long gamma.
- So when they hold **less** long gamma than usual, the next session should show more intraday continuation.
- Both signs are tested.

**Regime (for session s, from data dated on the previous session d only — published the evening of d).**
* **Gamma at d.** NIFTY only. Rows of `option_eod` dated d with optionType CE/PE, strike > 0, OI > 0 and expiry > d.
  * S = the `underlying` of day d.
  * **One implied volatility σ per expiry**, from the strike nearest S:
    * Black-76 with forward = S, r = 0 and T_close = (expiry − d) days / 365;
    * the call + put price must equal their two settle prices;
    * bisection on [0.01, 3.0]; with no solution the expiry is skipped.
  * **Each option's gamma at s's open:**
    * γ = φ(d1) / (S σ √T);
    * d1 = (ln(S/K) + σ²T/2) / (σ√T);
    * T = ((expiry − s) days + 0.26) / 365.
  * Γ_C = Σ OI·γ over calls; Γ_P = Σ OI·γ over puts.
* **Positioning at d.** For group g, the net call share is n_g^C = (call_long − call_short) / (Σ over all groups of
  call_long). Puts are the same.
* **Hedger gamma share:**

  h = [(n_FII^C + n_Pro^C)·Γ_C + (n_FII^P + n_Pro^P)·Γ_P] / (Γ_C + Γ_P)

  It lies between −1 and +1; h > 0 means FII + Pro are net long gamma near spot.
  * Assumption, stated and not testable here: each group holds the market's strike and expiry mix, and its share of
    all index options applies to NIFTY.
* **Primary split:** LESS_LONG if h is below the median of h over the previous 60 sessions that have an h; otherwise
  MORE_LONG. Sessions without 60 earlier h values get no regime.
* **Naive split, for comparison:** TREND if the previous session's |close − open| ≥ 0.5 × (high − low), from its
  5-minute bars; otherwise RANGE.

**Outcome: continuation within session s.**
* **Usable sessions:** at least 70 five-minute bars, first bar 09:15, last bar 15:25. This drops the Muhurat sessions.
* **15-minute block returns:** r_k = ln(P_k / P_(k−1)).
  * P_k = the close of the last bar starting before the block's end (09:30, 09:45, … 15:30).
  * P_(−1) = the 09:15 bar's open.
  * 25 blocks.
* **30-minute blocks:** 09:15–15:15, 12 blocks.
* **Continuation c_s** = the Pearson correlation of consecutive block returns within the session (24 or 11 pairs). It
  is missing if fewer than 8 pairs are valid.
* **Statistic:** Δ = mean c_s over LESS_LONG sessions − mean c_s over MORE_LONG sessions. Each session has weight 1.
* **Test:**
  * a two-sided permutation p, shuffling regime labels among the sample's sessions (10,000 permutations, seed 7);
  * Holm correction over the two horizons.

**Samples.**
* **Primary:** sessions from 1 Oct 2025 that have a regime. This is after the idea-29 break dates (3 Jul, 1 Sep and
  1 Oct 2025).
* **Also reported:** the sessions with a regime before 1 Oct 2025, and the full sample.

**Also reported (descriptive, not part of the decision).**
* Δ for the naive split.
* Δ on pairs that end by 12:00, before ATC's 12:00–15:10 hours. The overlap with ATC hours is reported; ATC is unchanged.
* The pooled OLS slope of r_(k+1) on r_k, per group.
* The share of sessions with h < 0, and Δ by sign if the smaller group has at least 30 sessions.
* Next-session realised volatility (the standard deviation of 5-minute log returns) by regime.
* Δ in the older and newer halves of the primary sample.

**Decision (fixed now).** A regime difference is "worth a Stage B" only if all three hold in the primary sample:
1. the Holm-adjusted p is below 0.05 at 15 or 30 minutes;
2. Δ has the same sign in both halves at that horizon;
3. |Δ| of the gamma split is larger than |Δ| of the naive split at that horizon.

Otherwise idea 33 closes: "no usable regime from public option positioning".

**Either way:**
- No signal and no trade.
- No change to ATC, Part X, the order-flow test, Part Z or the UI.
- A Stage B would be a direction rule that uses the regime, judged on the Part Z ledger with sessions recorded after its
  commit. It needs its own pre-registration and the owner's yes.

**Isolation and run.**
- **Reads:** `db/custom.db`, read-only — the option columns of `participant_oi`, the CE/PE rows of `option_eod`, and
  NIFTY FIVE_MINUTE candles.
- **Writes only:** `ml_pipeline/models/regime_map/regime_map_report.json`.
- **Code:** `ml_pipeline/regime_map.py`. **Tests:** `tests/test_regime_map.py` (synthetic only).
- **CLI:** refuses 09:00–15:45 on weekdays. Stage A runs **once**; the command refuses if a report already exists.
- **Trial ledger:** counts as one hypothesis with two horizons.

### Part AA — Stage A result (7 Dec 2026, 23:14; `python -m ml_pipeline.regime_map run`): idea 33 closes
**Run.**
- Code fec6f7f (mirror 1866388), with 38 synthetic tests; the full suite (149 tests) passed. The run took about 11 s.
- SHA-256 fingerprints of ten files were identical before and after:
  - the order-flow live models (y10, y15, y20);
  - the Part X report and cache, and the Part Z report;
  - `atc_evidence.json`;
  - `orderflow_features.py`, `moment_start.py` and `outcome_ledger.py`.
- **Files changed during the run:** only the report.
  - SQLite opened its `-wal`/`-shm` files for the read-only connection. The WAL stayed at 0 bytes, and `custom.db`
    kept its 22:49 time.
  - `data/live_shadow/2026-12-07.pkl` changed at 23:15:27, after the run. The running order-flow live shadow wrote it,
    not Part AA.
- Report: `ml_pipeline/models/regime_map/regime_map_report.json`.
- **Correction to the record:** the pre-registration heading says "about 23:20", but its commit (5a895e6) is timed
  22:58.

**Inputs.**
- 377 sessions, 2 Jun 2025 – 7 Dec 2026. 374 of the 376 outcome sessions are usable; the two Muhurat sessions are not
  (21 Oct 2025, 17 bars; 8 Nov 2026, 12 bars).
- h exists on 376 dates: every date except the last, which has no next session yet.
- 316 sessions have a regime, from 28 Aug 2025 (the first 60 h values only build the median). 314 of them are usable:
  - 290 in the primary sample (1 Oct 2025 – 7 Dec 2026);
  - 24 before the break (28 Aug – 30 Sep 2025).
- Every 15- and 30-minute block had a bar of its own, so no block return was forced to 0.
- **Gamma:** 4,584 expiry-dates were used and 1,785 had no implied volatility.
  - A check after the run (inputs only): 1,784 of the 1,785 had no strike where both legs carry OI and a settle price;
    one straddle was below its σ = 0.01 value.
  - 1,707 of them were more than 400 days from expiry, 9 were within 35 days and none within 7.
  - Priced at the front expiry's IV, their near-spot gamma would have been at most 0.01 % of a date's total. Skipping
    them does not move h.
  - In 709 expiry-dates the strike nearest spot lacked a usable pair, so the nearest strike with both legs was used.

**h, the FII + Pro share of near-spot gamma.**
- Median +0.049, range −0.015 to +0.125.
- It was below 0 on one date only (0.3 %). By this measure FII + Pro are almost always net long gamma near spot.
  - So the sign split was not computed: the smaller group has 1 session, below the 30 required.
- Against the previous 60 sessions' median, the primary sample has 170 LESS_LONG and 120 MORE_LONG sessions.

**Primary result (290 sessions, 1 Oct 2025 – 7 Dec 2026).** c_s = within-session continuation, averaged per group.

| Horizon | LESS_LONG | MORE_LONG | Δ | Permutation p | Holm p | Older half Δ | Newer half Δ | Naive TREND − RANGE Δ |
|---|---|---|---|---|---|---|---|---|
| 15 min | −0.030 | −0.071 | +0.040 | 0.119 | 0.237 | +0.057 | +0.026 | −0.002 |
| 30 min | −0.079 | −0.072 | −0.007 | 0.847 | 0.847 | −0.046 | +0.032 | −0.045 |

- Halves: older 1 Oct 2025 – 7 May 2026 (145 sessions), newer 8 May – 7 Dec 2026 (145 sessions).
- **Chance level.** With purely random returns, c_s averages −0.044 at 15 minutes (24 pairs) and −0.089 at 30
  minutes (11 pairs); this comes from 20,000 simulated sessions.
  - The primary means are −0.047 and −0.076, close to those values.
  - So on average the index neither carries on nor reverses beyond chance from one block to the next.
- **Power.** The standard error of Δ is 0.026 at 15 minutes and 0.036 at 30 minutes.
  - A true difference of about 0.08 (15 min) or 0.11 (30 min) would probably have been seen.
  - A smaller one cannot be ruled out.

**Decision (the fixed rule).**
- **15 min:** same sign in both halves (yes) and bigger than the naive split (yes), but Holm p 0.237 (no).
- **30 min:** Holm p 0.847 (no), the halves disagree (no), and it is smaller than the naive split (no).
- **Verdict: idea 33 closes — "no usable regime from public option positioning".** There is no Stage B.

**Descriptive only (no decision rests on these).**
- **Before 12:00**, i.e. before ATC's hours. 14 of the 24 fifteen-minute pairs and 7 of the 11 thirty-minute pairs end
  after 12:00.
  - 15 min: Δ +0.059 (p 0.135).
  - 30 min: only 4 pairs a session end by 12:00, below the 8-pair minimum, so c_s cannot be computed. Pooled slopes:
    LESS +0.034, MORE −0.080.
- **Pooled slopes** of r_(k+1) on r_k:
  - 15 min: LESS +0.003, MORE −0.038;
  - 30 min: LESS +0.032, MORE −0.010.
- **Realised volatility** of 5-minute returns: LESS 0.066 %, MORE 0.062 %, TREND 0.064 %, RANGE 0.065 %. Not tested;
  noted only.
- **Before the break** (24 sessions): 15 min Δ +0.095 (p 0.35); 30 min +0.039 (p 0.78).
- **Full sample** (314 sessions): 15 min Δ +0.044 (p 0.080); 30 min −0.004 (p 0.90).

**Meaning.**
- Public end-of-day option positioning does not show how the next session's 15- and 30-minute moves follow one
  another, at least not strongly enough to see in 290 sessions.
- The 15-minute difference leans the way the hypothesis says, but chance explains it (Holm p 0.24).
- Nothing changes: no signal and no filter. ATC, Part X, Part Z, the order-flow test and the UI are untouched.
- **Trial ledger:** one hypothesis, two horizons (Holm inside), closed.

## Part AB — Pre-registration: opening-half-hour direction (E3), Stage 1 = development on history (7 Dec 2026, about 23:40; committed BEFORE any Part AB code is written)
**Origin.** Proposal E3 in `docs/DIRECTION_RESEARCH.md` (rank 3 in its hypothesis table). The owner said "Ho, E3 kar"
on 7 Dec night.
- Index and options only. No futures data: the Breeze futures file is never opened.

**Question.** In the opening half hour, can a small, fixed set of futures-free measures tell the side of the next
clean 40-point move well enough to pay?
- The Part Z ledger measured the bar for 09:20–09:45: 27.8 % of moments are followed by a clean move.
- On those, a buyer needs **68 %** direction accuracy to break even after costs.

**What I looked at before writing this (inputs only, no outcome).**
- **Breeze days:** 141 complete Breeze days, 14 May – 4 Dec 2026.
  - 139 of them have all 34 one-minute index bars 09:15–09:48. The two missing are 14 Jul 2026 and the Muhurat
    session of 8 Nov 2026.
- **Options:** on all 139, the 1-second files of the opening ATM strike's CE and PE exist. They hold on average about
  1,745 of the 1,800 seconds from 09:15 to 09:45.
- **Expiry:** each Breeze day holds the nearest weekly expiry after the day, which is the next weekly on expiry days.
  29 of the 139 sessions are expiry days.
- **What Breeze lacks:** bid/ask and an index series.
- **Previous close:** available for all 139 (five-minute candles).

### Stage 1 — development (sessions already seen in other work; Stage 1 only chooses a rule)
**Sessions.** Complete Breeze days from 14 May to 4 Dec 2026 inclusive that have all 34 one-minute bars 09:15–09:48:
139 sessions today. Days the downloader adds later are not used.

**Decisions.** At the close of each one-minute index bar from 09:19 to 09:43: 09:20:00, 09:21:00, …, 09:44:00, so 25
per session.

**Label: the owner's Changli definition on the NIFTY index, at one-minute resolution.**
- R = the close of the decision bar. The next five bars (300 s) decide.
- **clean_up:** the first bar with high ≥ R + 40 comes strictly before any bar with low ≤ R − 15.
- **clean_down:** the mirror. The first bar with low ≤ R − 40 comes strictly before any bar with high ≥ R + 15.
- **two_sided:** ±40 was touched, but the move was not clean.
- **none:** ±40 was not touched.
- A bar that holds both the target and the stop counts as not clean. This is stricter than the 1-second label.
- **Episodes:** runs of consecutive decisions with the same clean class. A rule's answer for an episode is the side it
  gave at the episode's first decision.

**Measures** (all known at the decision; none uses futures).
- **GAP** = ln(09:15 bar open / previous session's last five-minute close).
- **MOVE** = ln(decision bar close / 09:15 bar open).
- **FLOW** = CE tick-signed volume share − PE tick-signed volume share, from 09:15:00 up to the decision.
  - It uses the opening ATM strike: the strike nearest the 09:15 open, with an exact tie going to the lower strike.
    The expiry is the nearest weekly after the day.
  - **Tick rule** per second on the 1-second close: up = buy, down = sell, unchanged = the previous sign. Seconds before
    any change have sign 0.
  - **Share** = (buy volume − sell volume) / total volume. It is missing if the total is 0.

**Candidates (7, in this order).**
1. GAP_FOLLOW: side = sign of GAP (up → CE).
2. GAP_FADE: the opposite side.
3. MOVE_FOLLOW.
4. MOVE_FADE.
5. FLOW_FOLLOW.
6. FLOW_FADE.
7. **LOGIT3:** logistic regression of up against down on the three measures.
   - It is fitted leave-one-session-out on the first decisions of the clean episodes in the other sessions.
   - The measures are standardised on the training sessions; L2 penalty with C = 1.
   - Side = CE if P(up) ≥ 0.5.

A measure that is exactly 0 or missing gives no side; that counts as wrong. **Baselines:** ALWAYS_CE and ALWAYS_PE.

**Metric.**
- Episode accuracy = the share of clean episodes where the side was right.
- A 95 % interval from resampling whole sessions (2,000 resamples, seed 7).
- Also reported: each half by date (69 older and 70 newer sessions), and expiry against non-expiry sessions.
- Descriptive only: class shares and clean episodes per session at this resolution, and the Spearman correlations
  between the measures.

**Selection and go/no-go (fixed now).** The selected candidate is the one with the highest Stage 1 accuracy; ties go to
the earlier in the list. Stage 2 opens only if all four hold for it:
1. accuracy ≥ 0.68, Part Z's opening break-even;
2. its 95 % session-bootstrap lower bound is above 0.50;
3. accuracy is above 0.50 in both halves;
4. accuracy is above both constant sides.

Otherwise Part AB (E3) closes at Stage 1: "no futures-free opening-direction rule worth a verdict".

### Stage 2 — verdict (only if Stage 1 opens it; fixed now in outline)
**Freeze first.**
- Before any Stage 2 session is scored, a Stage 2 commit freezes the selected rule and the scorer code. For LOGIT3
  this includes the coefficients fitted on all 139 sessions.
- Only sessions recorded after that commit are verdict sessions.

**Data and measures.**
- **Recorder data** (`data/flow_1s`) with the Part Z ledger's definitions:
  - 5-second decisions 09:20–09:45;
  - the 1-second Changli label on the index;
  - executable CE/PE net with real bid/ask, charges and stop slippage.
- **GAP and MOVE** come from the one-minute index candles, as in Stage 1.
- **FLOW** comes from the recorder's per-second last price and volume, with the same tick rule, strike and expiry.
- Each 5-second decision uses the measures of the last completed minute.

**Parity check before freezing.** On the sessions held by both Breeze and the recorder (25 Nov – 4 Dec 2026), FLOW from
the two sources at the 25 decision minutes must reach Spearman ≥ 0.8. Otherwise a rule that uses FLOW is not frozen.

**Pass rule.** 40 verdict sessions. PASS needs both of these:
1. episode accuracy's 95 % session-bootstrap lower bound above 0.68, on the 1-second index label;
2. the mean executable net per unit at the rule's side, over every 5-second decision in 09:20–09:45, with a 95 %
   session-bootstrap lower bound above 0.

**Stopping and limits.**
- **Futility look** at 20 sessions: stop if accuracy's 95 % upper bound is below 0.68.
- No new variants after any verdict session is seen.
- A PASS would only allow PRACTICE paper trading, and only after the owner's yes. No live orders.

### Isolation and run
- **Reads:**
  - from `data/breeze_1s/<day>/`, the opening ATM strike's CE/PE files and `_plan.json`;
  - from `db/custom.db`, read-only, the NIFTY ONE_MINUTE bars 09:15–09:48 and the NIFTY FIVE_MINUTE bars (previous
    close).
- **Writes only:** `ml_pipeline/models/opening_direction/opening_direction_report.json`.
- **Code:** `ml_pipeline/opening_direction.py`. **Tests:** `tests/test_opening_direction.py` (synthetic only).
- **CLI:** refuses 09:00–15:45 on weekdays. Stage 1 runs once; the command refuses if a report already exists.
- **Changes nothing in:** ATC, Part X, Part Z, Part AA, the order-flow test, the recorder, the Breeze downloader or the
  UI.
- **Trial ledger:** Stage 1 is one family of 7 candidates (a development choice); Stage 2 is one test.

### Part AB — Stage 1 result (7 Dec 2026, 23:44; `python -m ml_pipeline.opening_direction run`): E3 closes at Stage 1
**Run.**
- Code 180a369 (mirror d8db686), with 25 synthetic tests; the full suite (174 tests) passed. The run took about 8 s.
- SHA-256 fingerprints of twelve files were identical before and after:
  - the order-flow live models (y10, y15, y20);
  - the Part X report and cache, and the Part Z and Part AA reports;
  - `atc_evidence.json`;
  - `orderflow_features.py`, `moment_start.py`, `outcome_ledger.py` and `breeze_history.py`.
- **Files changed during the run:** only the report.
  - SQLite opened its `-wal`/`-shm` files for the read-only connection; the WAL stayed at 0 bytes.
  - `custom.db`'s own time, 23:19:56, comes from the app, before this run.
  - The order-flow live shadow wrote `data/live_shadow/2026-12-07.pkl` at 23:44:37, after the run.
- Report: `ml_pipeline/models/opening_direction/opening_direction_report.json`.
- **Corrections to the pre-registration's record:**
  - Its commit (46206dc) is timed 23:35, not "about 23:40".
  - "29 of the 139 sessions are expiry days" wrongly counted 25 Jun 2026. That date appears in `option_eod` only as an
    old long-dated contract's expiry; it was not a weekly expiry.
  - The code's rule reads the Breeze plans and finds 28 expiry days. These include three holiday-shifted Monday
    expiries (19 Oct, 9 Nov and 23 Nov). Only the descriptive expiry split uses this.

**Data.**
- 139 sessions, 14 May – 4 Dec 2026, of which 28 are expiry days.
- Skipped for incomplete opening bars: 14 Jul 2026 and 8 Nov 2026.
- 3,475 decisions; FLOW was never missing.
- Halves: older 14 May – 21 Aug (69 sessions), newer 24 Aug – 4 Dec (70 sessions).

**Classes** (one-minute label, decisions 09:20–09:44):
- clean up 6.1 %, clean down 5.8 %, two-sided 1.1 %, none 86.9 %;
- 195 clean episodes (91 up, 104 down), 1.4 a session. 64 sessions had none.

**Episode accuracy.**

| Candidate | Accuracy | 95 % session interval | Older half | Newer half |
|---|---|---|---|---|
| GAP_FOLLOW | 0.503 | 0.443–0.567 | 0.558 | 0.487 |
| GAP_FADE | 0.497 | 0.433–0.557 | 0.442 | 0.513 |
| MOVE_FOLLOW | 0.410 | 0.344–0.476 | 0.419 | 0.408 |
| MOVE_FADE | 0.590 | 0.524–0.656 | 0.581 | 0.592 |
| FLOW_FOLLOW | 0.451 | 0.385–0.520 | 0.512 | 0.434 |
| FLOW_FADE | 0.549 | 0.480–0.615 | 0.488 | 0.566 |
| **LOGIT3** (leave one session out) | **0.595** | 0.527–0.663 | 0.581 | 0.599 |
| ALWAYS_CE | 0.467 | 0.404–0.528 | 0.372 | 0.493 |
| ALWAYS_PE | 0.533 | 0.472–0.596 | 0.628 | 0.507 |

**Go/no-go (the fixed rule).** The selected candidate is LOGIT3, at 0.595.
- Lower bound above 0.50: yes.
- Both halves above 0.50: yes.
- Above both constant sides: yes.
- Accuracy at least 0.68: **no**.
- **Verdict: Part AB (E3) closes at Stage 1 — "no futures-free opening-direction rule worth a verdict".** There is no
  Stage 2.

**Descriptive only (no decision rests on these).**
- **What LOGIT3 learned.** Fitted on all sessions, its standardised coefficients are MOVE −0.64, FLOW +0.26 and GAP
  −0.11. It mostly fades the move since 09:15.
- **A mild reversal.** The next clean opening move went against the move since 09:15 in 59 % of episodes (MOVE_FADE),
  and about the same in both halves.
  - Non-expiry sessions (111 sessions, 156 episodes): 61.5 %.
  - Expiry days (28 sessions, 39 episodes): 49 %.
- **Overlap between the measures.** FLOW mostly repeats MOVE (Spearman 0.70). GAP is unrelated to both (0.01 and 0.17).
- **Checks after the run** (development data only; not pre-registered):
  - **Label resolution.** On the recorded sessions whose openings the recorder covered, the one-minute label's clean
    share is close to the 1-second label's. Examples: 26 Nov 0.52 against 0.49; 1 Dec 0.36 against 0.32; 4 Dec 0.40
    against 0.37. So the label is not why the share is low.
  - **Volatility regime.** The opening clean share depends heavily on the month:

    | Months (2026) | Clean share | Median 09:15–09:48 range |
    |---|---|---|
    | Jun–Sep | 1.5–6.1 % | 77–93 points |
    | Oct–Dec | 26–29 % | 140–156 points |

    Part Z's 27.8 % comes from this recent, more volatile period.
  - **Implication** (approximate; it uses Part Z's opening payoffs of right +21.0, wrong −10.4 and other moments −4.2
    a unit):
    - At the 139-session average clean share of 12 %, even a perfect side would lose about ₹1.2 a unit per decision.
      Breaking even needs about 17 % clean moments at 100 % accuracy.
    - In the Oct–Dec regime the 68 % bar applies, and 59 % falls short of it.

**Meaning.**
- No futures-free opening measure tells the side of the next clean move well enough to pay.
  - The best, fading the move since 09:15, is right about 59 % of the time. A volatile month needs 68 %.
  - In calm months the open has too few clean moves for any side to pay.
- Nothing changes: no signal and no filter. ATC, Part X, Part Z, Part AA, the order-flow test, the recorder, the Breeze
  downloader and the UI are untouched.
- **Trial ledger:** Part AB is one family of 7 development candidates. It closed at Stage 1, so no verdict test was
  used.

## Part AC — Pre-registration: Direction Engine, Stage 0 on the recorded sessions (8 Dec 2026, morning, during the session; committed BEFORE any Part AC code is written)
**Why.** The owner's assignment of 8 Dec ("Build an Intelligent Direction Prediction Algorithm") asks for an engine
that, when a big move is likely, says UP, DOWN or UNCERTAIN from information available at the decision second. The
owner also accepted, in plain words, the one family of directional information never tested here: the option chain
beyond the ATM strike.

**Root cause so far (already measured).**
- Every direction measure tried is 47–53 % on unseen sessions: price patterns, minute candles, the ATM order book (old
  order-flow model 47.0 / 47.9 / 50.6 %, 7 Dec audit; Part Y Stage 0 46.9 %), positioning (Part AA) and the opening
  gap / move / flow (Part AB, best 59.5 % against a 68 % bar).
- Part Y: fitted within one day a model is right 59–73 %, but its coefficients flip sign between days. The 1-s ATM book
  and the index carry direction for a few seconds only (the options lead the index by 1–5 s).
- The old order-flow model ranks "a move is coming" (its CE and PE probabilities correlate 0.52–0.60) and about 75 % of
  its gain is time of day. It never separated direction.
- Recorded but never used for direction: open interest (on every CE/PE row, changing about once a minute), the strikes
  beyond ATM (ATM ±5 are recorded) and the second weekly expiry.

**Question.** At a moment when a clean Changli move is about to start, does information available at that second — the
option chain beyond ATM in particular — tell UP from DOWN on sessions the engine has not seen?

### Data and labels
- **Stage 0 sessions:** the nine recorder sessions 25, 26, 27, 30 Nov and 1, 2, 3, 4, 7 Dec 2026, partial ones
  included. 8 Dec is excluded: this text is written during its session.
- **Labels and option nets, read-only from the Part Z tables** (`data/outcome_ledger/<day>.pkl`, version 1):
  - the 5-second decision rows 09:20:00–15:00:00;
  - the index class: `clean_up` = +40 before −15 within 300 s from the index 1 s after the decision, `clean_down` = the
    mirror, otherwise two-sided or none;
  - the executable ATM CE / PE nets per unit (ask in, bid out, stop slippage, full charges).
  - A session without a Part Z table is skipped and counted.
- **Episodes:** runs of consecutive decision rows (5 s apart) with the same clean class (Part Z's rule). Each episode is
  scored once, at its first row: the earliest decision from which the move is still clean.
- **Inputs** come from `data/flow_1s/<day>.csv.gz`, IDX / CE / PE / EQ rows only. FUT and VIX rows are dropped on load,
  before anything is computed (owner's rule, 7 Dec). EQ rows are inputs only.
- 1-second grid 09:15:00–15:30:00; every contract forward-filled at most 10 s (as Parts Y and Z).

### The ten engine inputs (positive = bullish; data up to and including the decision second)
Notation: `ix` = index LTP; `σ` = std of 1-s index changes over the last 900 s (at least 300); expiries `e1` = the
nearest on or after the day (on expiry day, today) and `e2` = the next; at each second `K` = the 50-point strike nearest
`ix`; mid = (bid + ask) / 2 when both are > 0 and ask ≥ bid.
- **Black-76 per expiry and second (r = 0):** forward `F = K + mid(CE, K) − mid(PE, K)`; `T = max(seconds to 15:30 on
  the expiry date, 1800) / (365 × 86,400)`; ATM volatility `s` solves Black-76 CE + PE at `K` = the straddle mid
  (bisection on [0.01, 3.0], 60 steps; NaN if a mid is missing or the straddle is not above intrinsic). Delta of any
  contract: CE `N(d1)`, PE `N(d1) − 1`, with that expiry's `F`, `s` and `T`.
- **Signed volume of a contract-second:** the volume increase (0 if not positive) × (+1 if LTP ≥ the previous second's
  ask, −1 if ≤ its bid, else 0) — Part Y's aggressor rule.

1. `chain_flow60`, `chain_flow300` — **delta-weighted aggressor flow of the whole recorded chain** (both expiries, every
   strike): Σ over the last w seconds of signed volume × delta / Σ of volume × |delta|. NaN if fewer than 10 of the w
   seconds had any volume, or the denominator is 0. Buying calls or selling puts at the touch pushes it up.
2. `skew_chg60`, `skew_chg300` — **change of the fear meter.** `RR` = implied vol of the PE at `K − 100` minus that of
   the CE at `K + 100` (mids, bisection as above) on the skew expiry: `e1`, or `e2` on `e1`'s expiry day.
   `skew_chg_w = −(RR(i) − RR(i − w)) / sd`, where sd = std of the w-second RR changes over the last 900 s (at least 300
   valid). Puts getting dearer than calls counts as bearish.
3. `oi_build900` — **OI build-up near ATM** on `e1`, strikes `K − 100 … K + 100` (five CEs, five PEs): (ΔOI of the PEs
   − ΔOI of the CEs over the last 900 s) / (their summed OI now). NaN if any of the ten contracts lacks OI now or 900 s
   earlier. Hypothesis fixed now: put writing faster than call writing is bullish.
4. `atm_flow60` — the existing ATM measure: Part Y `aggr60` of the `e1` ATM CE minus that of the ATM PE.
5. `syn_lead15` — Part Y's lead of the `e1` ATM synthetic forward over the index in 15 s.
6. `mom60`, `mom300` — index change over w seconds / (σ√w) (Part Y `ix_rz`).
7. `breadth60` — mean over the ten heavy stocks of their 60-s mid-change z-scores (Part Y `stk_rz60`), needing ≥ 5.

Description only, not an input: `oi_level` = (OI of the five PEs − OI of the five CEs) / their sum, the snapshot
version of item 3.

### The engine (primary; one test)
- **ENGINE** = logistic regression without intercept on the ten inputs, so mirrored inputs give the mirrored answer
  (p(−x) = 1 − p(x)).
  - Each input is divided by its standard deviation on the training rows (no centring) and clipped to ±4; a missing
    input is 0 (no opinion).
  - Training rows: every clean decision row of the training sessions, plus its mirror (−x, opposite label); C = 1.0,
    lbfgs.
  - Leave one session out over the nine sessions: a session is scored only by a model that never saw it.
- **Output:** `p_up`. UP above 0.5, DOWN below; exactly 0.5 counts as wrong. UNCERTAIN = `|p_up − 0.5| < m` is reported
  for m = 0.02, 0.05, 0.10 and 0.15 (coverage and accuracy); it is not part of the gate.
- `P(unresolved)` belongs to the movement detector, not to this engine. It is reported as the share of detector rows
  (`RV_HIGH`) with no clean move.

### Stage 0 gate (fixed now)
Primary measure: ENGINE accuracy on the first rows of all clean episodes, pooled over the nine sessions; session
bootstrap of 2,000 resamples of whole sessions, seed 7.
- **Stage 1 opens only if** accuracy ≥ 0.56 AND the bootstrap 2.5 % point > 0.50.
- Why 0.56: at the detector's moments (Part Z `RV_HIGH`) a side must be right 58.7 % of the time to break even. A
  full-coverage 0.56 is the least that abstaining on weak calls could lift above that.
- Otherwise **STOP**: "the recorder's data, the option chain included, holds no transferable 5-minute direction." No
  variant is tried after the result.

### Reported every time (description only, never a gate)
- Each input's sign rule alone, and `oi_level`'s (snapshot against change); baselines ALWAYS_UP, ALWAYS_DOWN, MOM (sign
  of `mom60`), FADE (its opposite) and ATM_FLOW (sign of `atm_flow60`).
- LGB_ENGINE: LightGBM on the same ten inputs with mirrored rows and symmetrised output (Part Y's settings), leave one
  session out.
- For ENGINE: UP and DOWN precision and recall, balanced accuracy, false-direction share, Brier score and a 5-bin
  reliability table; accuracy by session, by Part Z time bucket, expiry against other days and `RV_HIGH` against not;
  earliness of the right calls (Part X's definition).
- **Options view:** at each episode's first row, the Part Z net per unit of the side each rule picks (ENGINE, the
  baselines, and PERFECT as the ceiling).
- **Pipeline view** (detector → engine → option): `RV_HIGH` decision rows (Part Z's causal threshold, from earlier
  sessions only); a trade where `|p_up − 0.5| ≥ 0.05`; at least 300 s between trades in a session; the side's Part Z
  net. Trades and mean net per unit with a session-bootstrap 95 % interval, against RANDOM, MOM, FADE and PERFECT on the
  same rows.
- The existing models' direction is quoted from the 7 Dec audit, not recomputed.
- The data path: which recorded columns each input uses, and which recorded columns stay unused.

### Stage 1 — only if Stage 0 passes (fixed now)
- Shadow only. Test sessions: full recorder sessions from 9 Dec 2026 (8 Dec only trains). Walk-forward: each test
  session is scored by an ENGINE fitted on all earlier sessions.
- Looks at 10 and 20 test sessions. PASS at a look needs all of: at least 60 clean episodes; first-row accuracy ≥ 0.58
  with bootstrap 2.5 % > 0.52; accuracy ≥ 0.55 in both halves (split by session); pipeline-view mean net per unit > 0.
- Not passed by 20 test sessions → FAIL. A PASS allows only a paper-trading proposal to the owner. No dashboard change
  and no signal without a new owner decision; never a live order.

### Isolation and run
- **Code:** `ml_pipeline/direction_engine.py`. **Tests:** `tests/test_direction_engine.py` (synthetic only).
- **Reads:** `data/flow_1s/<day>.csv.gz` (IDX, CE, PE, EQ rows) and the Part Z tables, through `outcome_ledger.py`'s
  functions, read-only.
- **Writes only:** `data/direction_engine/` (per-session input tables) and
  `ml_pipeline/models/direction_engine/stage0_report.json`.
- **CLI:** refuses 09:00–15:45 on weekdays; `stage0` runs once and refuses if its report exists.
- SHA-256 fingerprints before and after the run: the order-flow live models and report, the Part X report and cache,
  the Part Z report and tables, `atc_evidence.json`.
- **Changes nothing in:** ATC, the order-flow test, Part X, Part Z, the recorder, the ML server, the EOD job or the UI.
  Nothing imports this module.
- **Trial ledger:** Stage 0 is one primary test (ENGINE); everything else is description.

## Part AD — Pre-registration: Basket Flow, direction from the heavy stocks' executed trades, Stage 0 (8 Dec 2026, 15:45, during the session; committed BEFORE any Part AD code is written and BEFORE the Part AC Stage 0 result exists)
**Why.** On 8 Dec the owner asked me to keep designing direction algorithms myself, each from real market logic, and
said we will keep testing them. This is the second one. It is written and committed before the Part AC Stage 0 run has
started (that run waits for 15:50), so nothing in it comes from Part AC's result. Part AC's STOP sentence ("the
recorder's data … holds no transferable 5-minute direction") covers Part AC's ten inputs. It does not cover this
mechanism, which Part AC never measured.

**The mechanism (written before any number is looked at).**
1. NIFTY is a weighted average of its stocks. It can rise 40 points in 5 minutes only if its heavy stocks are bought
   aggressively (at the ask) in size. Whoever starts the move — a fund buying the index, an FII, or an arbitrage desk
   that sells futures to someone and buys the stocks to hedge — has to buy a basket of heavy stocks.
2. Big orders are not sent at once. Execution algorithms (TWAP / VWAP) cut them into many small orders over 5–30
   minutes. This is why the sign of executed trades is persistent ("long memory of order flow", Lillo and Farmer 2004;
   Bouchaud and others), and why the price impact of a large order keeps growing while it is being worked (the
   square-root impact law).
3. So, before or at the start of a big move, the footprint should be: executed trades across many heavy stocks at the
   same time leaning one way (breadth), leaning the same way minute after minute (persistence), and big in rupees
   relative to the normal trading (size). News in one stock (for example only RELIANCE) is not a basket. It moves one
   stock, and the breadth requirement filters it out.
4. Prediction: a clean move that starts goes the way the basket flow of the last 5–15 minutes leaned.

**Why this is not a repeat of a failed test.**
- Part T (`s_hofi15`) and Part Y (`stk_imb5`, `stk_rz60`) used the stocks' QUOTES: order-book imbalance and
  quote-change OFI over 15–60 seconds, and equal-weight price changes. Quotes over seconds mostly show high-frequency
  market makers. Part AC's `breadth60` is again a price change.
- Part AD uses only EXECUTED TRADES, signed by the aggressor rule and weighted by rupees traded, on the 1–15 minute
  scale at which institutional orders are worked, and it asks for breadth and persistence. None of the earlier parts
  measured this.

**What might make it fail (stated before testing).** Big players may work through futures and leave the arbitrage to
others fast enough that the stock flow is simultaneous with the move, not ahead of it. The aggressor rule on 1-second
snapshots is approximate: all the volume of a second takes the sign of that second's last trade. Ten stocks are about
half of the index weight. The stock data starts on 27 Nov, so only seven sessions can be used.

### Data and labels
- **Stage 0 sessions:** the seven recorder sessions with stock rows: 27 and 30 Nov, 1, 2, 3, 4 and 7 Dec 2026 (25 and
  26 Nov have no EQ rows). Partial sessions are included. 8 Dec is excluded: this text is written during its session.
- **Labels, episodes and option nets:** exactly as Part AC. That means the Part Z tables (`data/outcome_ledger/<day>.pkl`,
  version 1), read-only: the clean class, episodes of same-class decision rows 5 s apart, each scored once at its first
  row, and the executable ATM CE / PE nets per unit. A session without a Part Z table is skipped and counted.
- **Inputs:** `data/flow_1s/<day>.csv.gz`, **EQ rows only** (the ten heavy stocks: HDFCBANK, ICICIBANK, RELIANCE, INFY,
  TCS, LT, SBIN, AXISBANK, BHARTIARTL, ITC). IDX, CE, PE, FUT and VIX rows are dropped on load, before anything is
  computed. Futures are never used.
- 1-second grid 09:15:00–15:30:00; each stock is forward-filled at most 10 s (as Parts Y, Z and AC). Every input uses
  data up to and including the decision second.

### The five inputs (positive = bullish)
**Per stock and second:**
- `dv` = increase of cumulative volume over the previous grid second (0 if not positive; 0 at 09:15:00).
- `sgn` = Part Y's aggressor rule: +1 if LTP ≥ the previous second's best ask, −1 if ≤ its best bid, else 0.
- Rupees traded `R = dv × LTP`; signed rupees `S = sgn × R`.

Windows end at the decision second and are cut at 09:15:00 (an early decision uses what exists).

1. `bflow60`, `bflow300`, `bflow900` — **basket flow** = Σ over the stocks and the window's seconds of S / Σ of R.
   Range −1 to +1. NaN if fewer than 10 stock-seconds in the window had volume, or the denominator is 0.
2. `coherence300` — **breadth**: each stock's own 300-s ratio ΣS / ΣR; (number of stocks above +0.10 − number below
   −0.10) / number of stocks with a ratio. NaN if fewer than 5 stocks have a ratio.
3. `persist900` — **persistence**: the last 900 s split into 15 one-minute blocks ending at the decision second; the
   mean over blocks of the sign of the block's basket flow (a block with no signed rupees counts 0). Range −1 to +1.

### The rule (primary; one test; nothing is fitted on labels)
- **BASKET** score = the mean of the five inputs, each divided by its standard deviation over all decision rows of the
  training sessions (all rows, labels not used), clipped to ±4, a missing input counting 0. Direction = the sign of the
  score: UP if > 0, DOWN if < 0; exactly 0 counts as wrong.
- The sign of every input is fixed by the mechanism above. Only the scale comes from data, so no coefficient can change
  sign between sessions (the Part Y failure).
- Leave one session out: a session's scales come from the other six sessions only.
- UNCERTAIN = |score| < m is reported for m = 0.10, 0.25, 0.50 and 1.00 (coverage and accuracy); it is not part of the
  gate.

### Stage 0 gate (fixed now)
Primary measure: BASKET accuracy on the first rows of all clean episodes, pooled over the seven sessions; session
bootstrap of 2,000 resamples of whole sessions, seed 7.
- **Stage 1 opens only if** accuracy ≥ 0.56 AND the bootstrap **1.25 %** point > 0.50.
- Why 1.25 % and not Part AC's 2.5 %: this is the second primary test on largely the same sessions and the same
  episodes. Each extra try raises the chance that one passes by luck, so the bar is halved (Bonferroni for two tests).
- Otherwise **STOP**: "the heavy stocks' executed trades, as recorded, do not lean the way the next clean move goes."
  No variant is tried after the result.

### Reported every time (description only, never a gate)
- Each input's sign rule alone; baselines ALWAYS_UP, ALWAYS_DOWN, MOM and FADE (sign of the index's 60-s change and its
  opposite, from the Part Z table's index column if present, else from IDX rows read separately for this report only).
- FIT: a logistic regression without intercept on the five inputs with mirrored rows (Part AC's ENGINE recipe), leave
  one session out. It shows whether fitted weights would do better than the fixed rule. It gives the calibration view:
  Brier score and a 5-bin reliability table.
- For BASKET: UP and DOWN precision and recall, balanced accuracy, accuracy by session, by Part Z time bucket, expiry
  against other days and `RV_HIGH` against not, and earliness of the right calls (Part X's definition).
- **Options view:** at each episode's first row, the Part Z net per unit of the side each rule picks (BASKET, the
  baselines, and PERFECT as the ceiling).
- **Pipeline view** (detector → BASKET → option): `RV_HIGH` decision rows (Part Z's causal threshold); a trade where
  |score| ≥ 0.25; at least 300 s between trades in a session; the side's Part Z net. Trades and mean net per unit with a
  session-bootstrap 95 % interval, against RANDOM, MOM, FADE and PERFECT on the same rows.
- How often the aggressor rule leaves a second unsigned (share of rupees with `sgn` = 0), per stock.
- The existing models' direction is quoted from the 7 Dec audit. Part AC's result is quoted from its report for the
  seven common sessions if it exists. Neither is recomputed.

### Stage 1 — only if Stage 0 passes (fixed now)
- Shadow only, on full recorder sessions from the first session after the Stage 0 result. Scales come from all earlier
  sessions; the rule itself does not change.
- Looks at 10 and 20 test sessions. PASS at a look needs all of: at least 60 clean episodes; first-row accuracy ≥ 0.58
  with bootstrap 2.5 % > 0.52; accuracy ≥ 0.55 in both halves (split by session); pipeline-view mean net per unit > 0.
- Not passed by 20 test sessions → FAIL. A PASS allows only a paper-trading proposal to the owner. No dashboard change
  and no signal without a new owner decision; never a live order.

### Isolation and run
- **Code:** `ml_pipeline/basket_flow.py`. **Tests:** `tests/test_basket_flow.py` (synthetic only).
- It does not import `direction_engine.py` (Part AC's isolation test forbids it). It may reuse read-only helpers from
  `outcome_ledger.py` and `orderflow_v2.py`, as Part AC does.
- **Reads:** `data/flow_1s/<day>.csv.gz` and the Part Z tables, read-only.
- **Writes only:** `data/basket_flow/` (per-session input tables) and `ml_pipeline/models/basket_flow/stage0_report.json`.
- **CLI:** refuses 09:00–15:45 on weekdays; `stage0` runs once and refuses if its report exists. It runs after the
  Part AC Stage 0 run has finished, never at the same time.
- SHA-256 fingerprints before and after the run: the order-flow live models and report, the Part X report and cache,
  the Part Z report and tables, `atc_evidence.json`, and the Part AC report if it exists.
- **Changes nothing in:** ATC, the order-flow test, Part X, Part Z, Part AC, the recorder, the ML server, the EOD job
  or the UI. Nothing imports this module.
- **Trial ledger:** direction tests on the recorded sessions so far: Part Y (1), Part AC (1), Part AD (1) = 3 primary
  tests. Part AD's gate accounts for Part AC; any later idea on these same sessions needs a stricter bar again, or
  new sessions.

### Part AC — Stage 0 result (8 Dec 2026, 15:54; `python -m ml_pipeline.direction_engine stage0`, the single run): **STOP**
**Run.**
- The after-close script ran the full suite at 15:53 (211 tests, OK). Its own check then misread the suite: some tests
  print lines after "OK", and the check looked only at the last three lines. So I started `stage0` by hand at 15:54:58.
- It ran once, in 30 s. Fingerprints were unchanged.
- Files written: the nine `data/direction_engine/<day>.pkl` tables and the report. The app's own `db/` and
  `data/live_shadow/` also changed during the run; they are not Part AC's.

**Data.** Nine sessions, none skipped; 30,379 decision rows; 2,284 clean rows; **232 episodes** (110 up, 122 down).
30 Nov had no clean move.

**Primary.** ENGINE first-row accuracy **0.500**, session-bootstrap 95 % [0.441, 0.571]. The gate needed ≥ 0.56 and a
2.5 % point > 0.50 → **STOP**.

**Description (not a gate).**
- **ENGINE quality:**
  - balanced accuracy 0.500; UP precision 0.47, DOWN precision 0.53;
  - Brier 0.267, worse than a coin's 0.25;
  - abstaining does not help: at margin 0.15, 0.491 on 55 calls.
- **ENGINE by subset:**
  - by time bucket 0.41–0.59;
  - expiry days 0.51;
  - `RV_HIGH` 0.517, where 0.587 is needed.
- **Single rules at first rows:**
  - MOM 0.392, FADE 0.599, ATM_FLOW 0.405;
  - chain flow 0.431 (60 s) and 0.513 (300 s);
  - skew 0.470 / 0.453, OI build-up 0.496, `oi_level` 0.599.
- **LGB_ENGINE: 0.608 [0.552, 0.653].**
- **Options view** at first rows, mean net per unit:
  - ENGINE +5.27, ALWAYS_DOWN +6.11, FADE +9.41, PERFECT +22.58.
  - First rows are chosen by the future, so these nets are not tradable.
- **Pipeline view:**
  - 2,309 `RV_HIGH` rows, of which 65 % had no clean move; 50 trades.
  - ENGINE **−4.48** [−6.96, −2.46] per unit, against RANDOM −1.82, MOM −1.25, FADE −1.69 and PERFECT +7.23.
- **Data path:** the book depth columns (levels 1–5, order counts, total buy/sell quantity), `ltq` and the timestamps
  stay unused by Part AC.

**Diagnosis after the result** (description only, run on Part AC's own tables; Part AC stays STOP).

*A structural bias in first-row scoring.*
- The first row of an episode is the first second from which the move is still clean. That selects seconds right after
  a short counter-move:
  - mean `mom60` at UP first rows −0.27, at DOWN first rows +0.19;
  - at later clean rows +0.10 and −0.00.
- So first-row scoring rewards fading and punishes continuation. This is a property of the labels, not of any input.
- Accuracy of the sign rule at first rows, all clean rows, and clean rows after the first:

| Input | First rows | All clean rows | Clean rows after the first |
|---|---|---|---|
| `mom60` | 0.392 | 0.495 | 0.507 |
| `chain_flow60` | 0.431 | 0.511 | 0.520 |
| `oi_level` | 0.599 | 0.606 | 0.607 |

- FADE's 0.599 is therefore this artefact. In the causal pipeline view FADE loses (−1.69).

*ENGINE and LGB on other row sets* (same leave-one-session-out predictions):

| Model | First rows | All clean rows | Clean `RV_HIGH` rows |
|---|---|---|---|
| ENGINE | 0.500 | 0.539 [0.493, 0.596] | 0.508 |
| LGB | 0.608 | 0.590 [0.521, 0.657] | 0.603 [0.562, 0.668] |

- LGB's 0.59–0.61 holds across all three row sets. It is the one number here worth a further look.
- It cannot be taken as found:
  - it was one description among about 17;
  - there are only nine sessions;
  - Part AC's text forbids a variant on these sessions.
- It can be judged only on sessions not yet recorded (from 9 Dec), and only with the owner's yes.

**Meaning.** The option chain's flow, skew and OI, combined linearly, do not tell the next clean move's direction on
unseen sessions. Part AD (registered at 15:45, before this run) is the next test. Its scoring is corrected for the
first-row bias in amendment A below.

### Part AD amendment A — score on all clean rows, not first rows (8 Dec 2026, 16:00; committed BEFORE any Part AD input, score or label join is computed)
- **What changes.**
  - The primary measure becomes BASKET accuracy on **all clean decision rows** of the seven sessions, with the same
    session bootstrap (2,000 resamples of whole sessions, seed 7).
  - The gate is unchanged: accuracy ≥ 0.56 AND the 1.25 % point > 0.50.
  - First-row accuracy (the original measure) and clean `RV_HIGH` rows are still reported, as description.
  - Nothing else changes: inputs, rule, scales, sessions, pipeline view, Stage 1.
- **Why.** Part AC's result exposed a structural bias of first-row scoring (see "Diagnosis after the result" above).
  - First rows follow a short counter-move, so they score continuation-type inputs below 50 % and fade-type inputs
    above it.
  - Basket flow is a continuation hypothesis, so first-row scoring would judge it against a built-in headwind.
  - On all clean rows, momentum is neutral (`mom60` 0.495), so this measure favours neither side.
- **Honesty.**
  - This is decided after seeing Part AC's result, on mostly the same sessions.
  - It changes only how Part AD is scored, not what it computes.
  - It removes a bias that was demonstrated on Part AC's inputs, not on Part AD's: no Part AD number exists yet.
  - All clean rows weigh long episodes more. The session bootstrap keeps whole sessions together, so rows inside one
    session are not counted as independent.

### Part AD — Stage 0 result (8 Dec 2026, 16:04; `python -m ml_pipeline.basket_flow stage0`, the single run): **STOP**
**Run.**
- Code b0c80ef (236 tests OK); one run in 18 s; fingerprints unchanged, Part AC's report included.
- Files written: the seven `data/basket_flow/<day>.pkl` tables and the report. The app's own `db/` and
  `data/live_shadow/` also changed during the run; they are not Part AD's.

**Data.**
- Seven sessions; 1,498 clean rows (818 up, 680 down); 153 episodes. 30 Nov had no clean move.
- Input coverage is 100 % of rows.
- The aggressor rule signs about 90 % of the rupees: the unsigned share is 5–10 % by stock.

**Primary (amendment A).** BASKET accuracy on all clean rows **0.516**, session-bootstrap 95 % [0.415, 0.628]. The
1.25 % point is **0.393**. The gate needed ≥ 0.56 and a 1.25 % point > 0.50 → **STOP**.

**Description (not a gate).**
- **BASKET on other row sets:** first rows 0.451; clean `RV_HIGH` rows 0.501.
- **By session (all clean rows):** 0.36, 0.63, 0.03, 0.50, 0.51, 0.77. The direction it picks is not stable from
  session to session.
- **By time bucket:** 0.40, 0.51, 0.72, 0.28.
- **Expiry days** 0.63 against 0.48 on other days.
- **Abstaining** does not help: 0.534 at |score| ≥ 0.5, 0.498 at ≥ 1.0.
- **Single inputs (all clean rows):**
  - `bflow60` 0.514, `bflow300` 0.505, `bflow900` 0.524, `persist900` 0.536;
  - `coherence300` 0.433, against the hypothesis.
- **FIT** (fitted weights) 0.417 on all clean rows. Fitted weights do worse than the fixed rule, the Part Y pattern
  again. Over all sessions the fit puts a negative weight on `coherence300`.
- **First rows again show the bias:** FADE 0.614, MOM 0.386. On all clean rows they are 0.505 and 0.492.
- **Options view, all clean rows:** BASKET +7.13 per unit, against ALWAYS_UP +8.39, MOM +6.12, FADE +6.76 and
  PERFECT +23.40. Clean rows are chosen by the future, so these nets are not tradable.
- **Pipeline view:**
  - 3,147 `RV_HIGH` rows, of which 79 % had no clean move; 74 trades.
  - BASKET −0.67 [−2.91, +0.45] per unit, against RANDOM −1.44, MOM −0.74, FADE −1.52 and PERFECT +7.08.
- **Part AC quoted** on the six common sessions with episodes: 0.529 at first rows.

**Meaning.** The heavy stocks' executed trades (rupees, breadth, persistence) over 1–15 minutes do not lean the way the
next clean move goes, as far as seven recorded sessions can tell. Big orders either go through futures or are matched
too fast to leave a lead in the cash basket that the recorder can see.

**Trial ledger.** On the recorded sessions, three primary direction tests have now failed: Part Y, Part AC and Part AD.
Any further idea on these same sessions would need a still stricter bar. The honest judge from here is sessions not yet
recorded (from 9 Dec).

## Part AE — Pre-registration: frozen LightGBM direction model, forward shadow test (8 Dec 2026, about 17:00; committed BEFORE any Part AE code is written and before the model is trained)
**Why.**
- On 8 Dec the owner said yes to testing, on new sessions only, the one open lead from Part AC: LightGBM on Part AC's
  ten inputs. Out of sample it scored 0.608 on first rows, 0.590 on all clean rows and 0.603 on clean `RV_HIGH` rows.
- That was a description among about 17 on nine sessions, so it is not a finding. Only sessions recorded after the
  model is frozen can judge it.
- Part AC's text forbids a variant on its own sessions. This test uses none of them for judging, only for training.

### The model (frozen once, never refitted)
- **FROZEN_LGB:** Part AC's LightGBM recipe (`fit_lgb`: Part Y's settings, mirrored rows, random_state 7, one thread),
  trained once on every clean decision row of the nine Part AC sessions (25 Nov – 7 Dec). Prediction is Part AC's
  symmetrised `predict_lgb`: p(−x) = 1 − p(x).
- **FROZEN_ENGINE:** Part AC's logistic ENGINE, fitted on the same rows. Description only.
- Inputs: Part AC's ten inputs, built by Part AC's own `build_inputs` code, unchanged.
- **Storage:** both are saved once to `ml_pipeline/models/lgb_shadow/`, with a manifest (training sessions and rows,
  SHA-256 of the model file, library versions). Both are committed to git before the first test session opens
  (9 Dec, 09:15). Every scoring run checks the SHA-256 and refuses if it differs.

### Test sessions and labels
- **Test sessions:** recorder sessions from **9 Dec 2026** onward, in date order. 8 Dec is neither trained on nor
  tested.
- **Counted sessions:** a session counts toward the looks only if it is full by Part Z's rule (labels exist at 09:20
  and at 15:00). A partial session is scored and reported, but not counted.
- **Labels and nets:** Part Z's own code (`read_session`, `build_session`, version 1), run in memory. Nothing is
  written into Part Z's folder. Clean classes, episodes and the executable ATM CE / PE nets are as in Parts Z, AC and
  AD.
- **`RV_HIGH` threshold:** Part Z's `causal_context`. That is the 90th percentile of `rv300` over all earlier sessions:
  the nine Part AC sessions plus earlier test sessions.

### Primary measure and looks (fixed now)
- **Primary:** FROZEN_LGB accuracy on **all clean decision rows** of the counted test sessions, pooled (Part AD
  amendment A's reason: first rows are biased toward fading). Session bootstrap of 2,000 resamples, seed 7.
- **Looks:** at **10** and **20** counted test sessions (about 22 Dec and early January).
- **PASS at a look needs all of:**
  1. at least 60 clean episodes;
  2. accuracy ≥ **0.58** AND the bootstrap 2.5 % point > **0.52**;
  3. accuracy ≥ 0.55 in each half of the counted sessions (split by date);
  4. pipeline-view mean net per unit > 0. The pipeline view is: `RV_HIGH` rows, a trade where |p − 0.5| ≥ 0.05, at
     least 300 s between trades in a session, the side's Part Z net.
- **FAIL:** not passed at 20 counted sessions → FAIL, and Part AE stops.
- **After a PASS:** only a paper-trading proposal to the owner. No dashboard change and no signal without a new owner
  decision; never a live order.
- **Between looks:** running numbers may be printed for the owner, but nothing is decided or changed between looks.
  The model, inputs, labels, rule and bars stay as written.

### Reported at each look (description only)
- First-row accuracy, clean `RV_HIGH` accuracy, accuracy by session, UP and DOWN precision and recall, balanced
  accuracy, Brier score and a 5-bin reliability table.
- Abstention at |p − 0.5| ≥ 0.02 / 0.05 / 0.10 / 0.15.
- FROZEN_ENGINE, MOM, FADE, ALWAYS_UP and ALWAYS_DOWN on the same rows.
- Options view (Part Z nets of the picked side) and the pipeline view against RANDOM, MOM, FADE and PERFECT.

### Isolation and run
- **Code:** `ml_pipeline/lgb_shadow.py`. **Tests:** `tests/test_lgb_shadow.py` (synthetic only).
- **The one change to an earlier part:** it imports Part AC's `direction_engine.py` (its input builder and model
  functions, read-only use). Part AC's isolation test is changed to allow exactly this one importer. Nothing in the
  app (ML server, recorder, EOD job, UI) imports either module.
- **Reads:** `data/flow_1s/<day>.csv.gz`, the Part Z tables and the Part AC input caches, all read-only.
- **Writes only:** `data/lgb_shadow/` (per-session inputs, labels and scores) and `ml_pipeline/models/lgb_shadow/`
  (the frozen models, the manifest and the look reports).
- **CLI** (refuses 09:00–15:45 on weekdays):
  - `freeze` runs once and refuses if the model exists.
  - `score` scores every recorded test session not yet scored. It never refits, and writes a look report once when a
    look is reached.
  - `status` prints the running tally.
- **No daily job is needed for validity.** The model is frozen and committed before the first test session exists,
  and scoring reads recorded data. I run `score` after the close when I can, and at each look at the latest.
- **Changes nothing in:** ATC, the order-flow test, Part X, Part Z, Parts AC and AD (except the one test line above),
  the recorder, the ML server, the EOD job or the UI.

### Part AE — model frozen (8 Dec 2026, 17:06; `python -m ml_pipeline.lgb_shadow freeze`, the single run)
- Code f093018 (250 tests OK). Trained once on the nine Part AC sessions: 2,284 clean rows (1,224 up, 1,060 down).
- In-sample accuracy is 0.769. It is not a measure of anything: the test is only on sessions from 9 Dec.
- SHA-256: `frozen_lgb.pkl` f016edfd…aa1a57, `frozen_engine.pkl` 60c3514c…b55520. Both files and the manifest are
  committed with this entry, before the first test session opens (9 Dec 2026, 09:15).
- `score` right after the freeze found no test session yet, and fingerprints were unchanged.
- Looks come at 10 and 20 counted sessions, about 22 Dec and early January.

### Part AE amendment A — which test sessions count (8 Dec 2026, about 17:25; committed BEFORE the first test session opens, so no test data exists)
- **What changes.** A test session counts toward the looks if at least **75 %** of its decision rows (09:20–15:00,
  every 5 s) carry a Part Z label. This replaces Part Z's "full" rule (a label exactly at 09:20:00 AND at
  15:00:00). Nothing else changes.
- **Why.** The owner asked on 8 Dec whether the daily commute gap (laptop lid closed about 14:15–14:42) stops a day
  from counting.
  - The gap alone does not: 2 Dec had it and was full.
  - But the old rule hangs on two single seconds. A short network drop near 15:00 (4 and 7 Dec) or a late start
    (3 Dec) drops a whole session.
  - Under the old rule only 3 of the 6 sessions from 27 Nov to 7 Dec would have counted.
  - Labelled shares of the recorded sessions:

| Session | Labelled share |
|---|---|
| 25 Nov | 0.42 |
| 26 Nov | 0.97 |
| 27 Nov | 1.00 |
| 30 Nov | 0.77 |
| 1 Dec | 0.85 |
| 2 Dec | 0.91 |
| 3 Dec | 0.78 |
| 4 Dec | 0.90 |
| 7 Dec | 0.85 |

  - A commute day comes out at 0.85–0.91, so 0.75 leaves room for a late start or a short drop. A session cut at
    lunch does not count.
- **Honesty.** This is decided before any test session exists. It uses only the recording coverage of past sessions,
  no label or prediction. The frozen model is untouched.

## Part AF — Pre-registration: Absorption, direction from which side's price levels hold in the heavy stocks, Stage 0 (8 Dec 2026, about 17:50, after the close; committed BEFORE any Part AF code is written)
**Why.** The owner's standing ask of 8 Dec is to keep designing direction algorithms from real market logic. This is
the third one. Parts AC and AD measured who trades aggressively (who crosses the spread). Both stopped (0.500 and
0.516 on all clean rows). Part AF measures the other side of the same trades: the passive side, and whether it wins.

**The mechanism (written before any number is looked at).**
1. A large, patient buyer does not chase the price. It rests a buy order at the bid and keeps refilling it (an
   iceberg, or an algorithm that re-posts). Sellers who hit that bid get filled, but the bid does not go lower. This is
   called absorption. The same holds the other way for a large seller resting at the ask.
2. While the resting buyer is there, selling is used up without moving the price. When the sellers run out, there is
   little left above, and the price lifts. Tape readers call this "effort without result" (Wyckoff).
3. So the footprint is: in the heavy stocks, when sellers hit the bid, the bid level holds; when buyers lift the ask,
   the ask level gives way. Support holding and resistance breaking means UP. The opposite means DOWN.
4. Prediction: a clean move that starts goes the way the held levels lean over the last 5–15 minutes.

**Why this is not a repeat of a failed test.**
- Parts AC and AD used the size and sign of executed trades (chain flow, basket flow, coherence, persistence).
- Parts P, T and Y used quote-size changes at the touch (OFI) and book imbalance. Those mix cancels, refills and trades
  in one number, over seconds.
- No part has asked whether the price level that a trade hit was still standing seconds later. That is the measure
  here.

**What might make it fail (stated before testing).**
- In a trend, the bid rarely breaks and the ask often does, so the measure is partly momentum. Momentum alone was near
  0.50 in Part AC. The description below separates the rows where the two disagree.
- 1-second snapshots: all the volume of a second takes the sign of its last trade, and a level can break and come back
  between two snapshots.
- Ten stocks are about half of the index weight.
- This is the third primary test on the sessions 27 Nov–7 Dec, so the bar is stricter (below).

### Data and labels
- **Stage 0 sessions:** the eight recorder sessions with stock rows: 27 and 30 Nov, 1, 2, 3, 4, 7 and 8 Dec 2026.
  Partial sessions are included. 8 Dec has never been used by any direction test.
- **Labels, episodes and option nets:** Part Z version 1, exactly as Parts AC and AD. For 27 Nov–7 Dec they are read
  from the Part Z tables (`data/outcome_ledger/<day>.pkl`), read-only. 8 Dec has no Part Z table yet. Its table is built
  in memory with Part Z's own code (`read_session`, `build_session`), the way Part AE does, and cached only in Part
  AF's folder. The Part Z folder is never written.
- **Inputs:** `data/flow_1s/<day>.csv.gz`, **EQ rows only** (the ten heavy stocks), read with Part AD's reader. IDX
  rows are used only for report-only baselines and earliness. CE, PE, FUT and VIX rows are dropped on load. Futures
  are never used.
- 1-second grid 09:15:00–15:30:00; each stock is forward-filled at most 10 s.

### The three inputs (positive = bullish)
**Per stock and second t,** using Part AD's `dv`, `sgn` (aggressor rule) and rupees `R = dv × LTP`:
- **Sell hit** at t: `sgn` = −1 and R > 0. Its level is the previous second's best bid. It **held** if the lowest best
  bid over seconds t … t+10 is not below that level.
- **Buy lift** at t: `sgn` = +1 and R > 0. Its level is the previous second's best ask. It **held** if the highest best
  ask over seconds t … t+10 is not above that level.
- An event without a level, or with no bid (ask) at all in t … t+10, is dropped.
- An event becomes known at t+10 and enters a window only from then on (no look-ahead). Windows end at the decision
  second and are cut at 09:15:00.

1. `absorb300`, `absorb900` — pooled over the ten stocks and the events known in the window:
   (held sell-hit rupees / all sell-hit rupees) − (held buy-lift rupees / all buy-lift rupees).
   Range −1 to +1. NaN if fewer than 10 sell hits or fewer than 10 buy lifts.
2. `absorb_breadth300` — each stock's own 300-s value (needs at least 5 sell hits and 5 buy lifts);
   (stocks above +0.10 − stocks below −0.10) / stocks with a value. NaN if fewer than 5 stocks have a value.

### The rule (primary; one test; nothing is fitted on labels)
- **ABSORB** score = the mean of the three inputs, each divided by its standard deviation over all decision rows of the
  other sessions (all rows, labels not used), clipped to ±4, a missing input counting 0.
- Direction = the sign of the score: UP if > 0, DOWN if < 0; exactly 0 counts as wrong.
- The signs are fixed by the mechanism. Only the scales come from data (leave one session out).
- UNCERTAIN = |score| < m is reported for m = 0.10, 0.25, 0.50 and 1.00; it is not part of the gate.

### Stage 0 gate (fixed now)
Primary measure: ABSORB accuracy on **all clean decision rows** (the lesson of the Part AC first-row bias), pooled
over the eight sessions. Session bootstrap of 2,000 resamples of whole sessions, seed 7.
- **Stage 1 opens only if** accuracy ≥ 0.56 AND the bootstrap **0.83 %** point > 0.50.
- Why 0.83 %: this is the third primary test on seven of these sessions (after Parts AC and AD), so 2.5 % is divided by
  three (Bonferroni).
- Otherwise **STOP**: "whether the heavy stocks' hit levels hold, as recorded at 1 second, does not say which way the
  next clean move goes." No variant (other hold time, window or threshold) is tried after the result.

### Reported every time (description only, never a gate)
- Each input's sign rule; baselines ALWAYS_UP, ALWAYS_DOWN, MOM and FADE (sign of the index's 60-s change and its
  opposite), MOM300 (300-s change), and FLOW (Part AD's `bflow300`, recomputed here for comparison only).
- **The mechanism's own rows:** ABSORB accuracy on clean rows where its sign disagrees with FLOW (sellers aggressive
  but bids held, or the reverse), and where it disagrees with MOM300 (absorption against the trend).
- FIT: logistic regression without intercept, mirrored rows, leave one session out; Brier score and a 5-bin
  reliability table.
- For ABSORB: UP/DOWN precision and recall, balanced accuracy, accuracy by session (8 Dec shown on its own), by Part Z
  time bucket, expiry against other days, `RV_HIGH` against not, and earliness of the right calls.
- Views on first rows and on clean `RV_HIGH` rows; options view (Part Z net per unit of the side picked) on all clean
  rows and on first rows.
- **Pipeline view:** `RV_HIGH` decision rows; a trade where |score| ≥ 0.25; at least 300 s between trades; the side's
  Part Z net, against RANDOM, MOM, FADE and PERFECT on the same rows.
- Per stock: share of sell hits and of buy lifts that held.
- Parts AC and AD primary results are quoted from their reports, never recomputed.

### Stage 1 — only if Stage 0 passes
The scales are frozen from all eight sessions, and a forward shadow test (no trades) is pre-registered separately before
its first session, with Part AE's bars. Part AE is not touched in either case.

### Code and runtime
- `ml_pipeline/absorption.py` (new) and `tests/test_absorption.py`. It reuses Part AD's building blocks read-only
  (`ml_pipeline/basket_flow.py` is not changed; its test "nothing imports it" gains this one allowed importer).
- Writes only `data/absorption/` and `ml_pipeline/models/absorption/stage0_report.json`. Nothing imports it. No signal,
  no order.
- Stage 0 is a heavy job: it refuses 09:00–15:45 on weekdays, runs once, and refuses if the report exists.
  Fingerprints of the other tests' files are checked before and after.

## Part AF — Stage 0 result (8 Dec 2026, 17:57; `python -m ml_pipeline.absorption stage0`): **STOP**
- **Data:** 8 sessions, 1,811 clean rows (1,013 up, 798 down), 176 episodes. 30 Nov has no clean row. 27 Nov–7 Dec use
  the Part Z tables; 8 Dec's table was built in memory. Fingerprints of the other tests' files were unchanged.
- **Primary:** ABSORB accuracy on all clean rows **0.394**, session-bootstrap 95 % [0.348, 0.440], 0.83 % point
  0.340. Below 0.56 and below 0.50, so the verdict is **STOP**. The untouched session (8 Dec): 0.320 on 313 rows.
- **The pre-registered sentence holds:** "whether the heavy stocks' hit levels hold, as recorded at 1 second, does not
  say which way the next clean move goes."

| Rule (all clean rows) | Accuracy | 95 % |
|---|---|---|
| ABSORB | 0.394 | [0.348, 0.440] |
| FIT (LR, description) | 0.555 | [0.496, 0.622] |
| ALWAYS_UP | 0.559 | [0.434, 0.652] |
| MOM (60 s) | 0.511 | [0.462, 0.573] |
| MOM300 | 0.528 | [0.469, 0.603] |
| FLOW (Part AD `bflow300`) | 0.522 | [0.456, 0.598] |

- **Mechanism rows:** where ABSORB disagrees with FLOW, 0.324 (n = 660); where it disagrees with MOM300, 0.321
  (n = 677). The mechanism's own rows are the worst.
- **Pipeline view:** 80 trades, mean net −2.17 per unit [−4.65, −0.86], against RANDOM −1.93.

**Description after the result (post hoc, not a test).**
- ABSORB is reliably *wrong*, so its reverse looks right: 0.606 on all clean rows, 0.83 % point 0.549. Six of the seven
  sessions with clean rows are above 0.5, 8 Dec included.
- It is not a lead. By the row's position inside its clean run, the reverse is 0.494 at the first row (n = 176), 0.563
  at rows 1–5, 0.664 at rows 6–23 and 0.599 later. It appears only after a move is under way. That is the opposite
  face of the Part AC first-row bias: inside a run, the stocks' last 5–15 minutes lean against the coming move.
- In the pipeline view, the reverse makes −1.69 per unit [−4.10, 0.73] against RANDOM −1.93. There is no money in it.
- So the reverse is **not** registered or forward-tested. A sign flip found after the result is exactly the kind of
  surface fit the owner ruled out on 8 Dec.

Report: `ml_pipeline/models/absorption/stage0_report.json`. Part AE (forward test from 9 Dec) is untouched.

## Part AG — Pre-registration: Liquidity sweep and reclaim (spring / upthrust) on the index path, Stage 0 (8 Dec 2026, about 18:15, after the close; committed BEFORE any Part AG code is written)
**Why.** The fourth direction algorithm under the owner's standing ask of 8 Dec. Parts AC, AD and AF all read order
flow (option chain, stock trades, stock quotes) and all stopped. Part AG reads something else: the shape of the index
path around the levels where stop-loss orders sit.

**The mechanism (written before any Part AG number is looked at).**
1. Stop-loss orders cluster just beyond obvious levels. The most obvious intraday ones are the low and the high of the
   last half hour. Sell-stops sit just under the recent low; buy-stops sit just above the recent high (Osler 2005 on
   stop-loss clustering; the Wyckoff "spring" and "upthrust").
2. A large buyer needs sellers. When the price dips under the recent low, the sell-stops fire and give that liquidity.
   If the buyer is there, it absorbs the stop selling and the price comes back above the old low within a minute or
   two ("reclaim").
3. Now the traders who sold the breakdown are trapped below the price, and the stops are already used up. Their
   covering pushes the price up. A real breakdown does not come back. A sweep does.
4. Prediction: after the index sweeps the 30-minute low by a few points and reclaims it within 2 minutes, the next
   clean move is UP. After it sweeps the 30-minute high and falls back under it, the next clean move is DOWN.

**Why this is not a repeat.** Part A's H1 (opening-range breakout) and H2 (momentum burst) and Parts V and X follow a
break or a burst. Part AG fades a break that failed, at a rolling level, at any time of day after 09:27. No earlier part
has tested a failed break.

**What might make it fail, and a declared risk.**
- Minute-scale NIFTY moves are close to a random walk (Part C), and price-pattern rules have failed here before.
- The 1-second index is the exchange's computed value: a 2-point pierce can be noise.
- **These sessions are not innocent for this idea.** Part AC's diagnosis (8 Dec) saw clean moves often start after a
  short counter-move. Part AF's post-hoc note saw the stocks lean against a move inside its run. A sweep is a kind of
  counter-move. So the bar below is strict, it also requires money in the pipeline, and only forward sessions could
  confirm a pass.

### Data and labels
- **Stage 0 sessions:** the ten recorder sessions 25, 26, 27 and 30 Nov, 1, 2, 3, 4, 7 and 8 Dec 2026. Partial
  sessions are included.
- **Labels and option nets:** Part Z version 1, read-only from `data/outcome_ledger/<day>.pkl` for 25 Nov–7 Dec. 8 Dec's
  table is built in memory with Part Z's own code (as Parts AE and AF), cached only in Part AG's folder.
- **Input:** the index LTP only, on Part Z's own 1-second grid and reader (`read_session`: IDX, CE and PE rows; every
  other kind dropped on load; forward-filled at most 10 s). The same index series the labels come from. Option books are
  used only to build 8 Dec's labels. Futures, stocks and VIX are never used.

### The rule (SWEEP; fixed now; nothing is fitted)
At each Part Z decision second i (09:20–15:00, every 5 s), with x = the index:
- Reference window: seconds from max(09:15, i − 1800 s) up to i − 120 s (not including the last 2 minutes). Needs
  i ≥ 720 s (09:27:00); earlier rows make no call. `L` = lowest x in it, `H` = highest x in it.
- Recent window: the last 120 s up to and including i.
- **BULL (spring):** the recent window's lowest x ≤ L − 2 points, AND L < x(i) ≤ L + 15. Call UP.
- **BEAR (upthrust):** the recent window's highest x ≥ H + 2 points, AND H − 15 ≤ x(i) < H. Call DOWN.
- Both at once, neither, or x(i) missing: no call.
- Why these numbers: 30 minutes is the usual intraday reference; 2 minutes is "quickly"; 2 points is more than the
  1-second noise of the index; 15 points is Part Z's stop, so a call made more than 15 points past the level is too
  late.
- **Event:** the first decision row of each run of consecutive call rows (5 s apart, same call).

### Stage 0 gate (fixed now)
Primary measure: SWEEP accuracy on **all clean decision rows where it calls**, pooled over the ten sessions. Session
bootstrap of 2,000 resamples of whole sessions, seed 7. Stage 1 opens only if **all** of these hold:
1. accuracy ≥ 0.56;
2. the bootstrap **0.625 %** point > 0.50 (the fourth primary test on these sessions after Parts AC, AD and AF, so 2.5 %
   is divided by four);
3. **pipeline mean net per unit > 0** (below);
4. at least 40 events and 150 clean called rows.
If 4 fails, the verdict is **TOO_FEW**: these sessions cannot judge it, and nothing else is tried on them. Otherwise, if
any of 1–3 fails, the verdict is **STOP**: "a failed break of the 30-minute low or high, as defined, does not say which
way the next clean move goes." No variant (other window, pierce, distance or level) is tried after the result.

### Pipeline (part of the gate)
One trade at each event's first row, at least 300 s after the session's previous trade; the side's Part Z net per unit
(CE for UP, PE for DOWN; Part Z entry one second later, its exits, real bid/ask). A row with no net is skipped and
counted. Mean net with a session-bootstrap 95 % interval, against RANDOM (mean of both sides), MOM, FADE and PERFECT on
the same rows.

### Reported every time (description only)
- Coverage: share of decision rows with a call; events per session.
- On the same called clean rows: ALWAYS_UP, ALWAYS_DOWN, MOM (sign of the 60-s index change) and FADE.
- BULL against BEAR; level = the session's own low/high so far against not; by Part Z time bucket; expiry against other
  days; 8 Dec on its own; accuracy by session.
- Options view: the Part Z net of the side picked, on all called clean rows.
- Parts AC, AD and AF primary results quoted from their reports, never recomputed.

### Stage 1 — only if Stage 0 passes
The rule has no fitted part, so nothing is frozen except this text. A forward shadow test (no trades) is pre-registered
separately before its first session, with Part AE's bars. Part AE is untouched in every case.

### Code and runtime
- `ml_pipeline/sweep_reclaim.py` (new) and `tests/test_sweep_reclaim.py`. It reuses Part AD's scoring helpers read-only
  (Part AD's test "nothing imports it" gains this importer) and Part Z's reader and label code.
- It writes only `data/sweep_reclaim/` and `ml_pipeline/models/sweep_reclaim/stage0_report.json`. Nothing imports it.
  No signal, no order.
- Stage 0 is a heavy job: it refuses 09:00–15:45 on weekdays, runs once and refuses if the report exists. Fingerprints of
  the other tests' files are checked before and after.

## Part AG — Stage 0 result (8 Dec 2026, 18:21; `python -m ml_pipeline.sweep_reclaim stage0`): **TOO_FEW**, and closed
- **Data:** 10 sessions, 34,081 decision rows. SWEEP called on 2,401 (coverage 0.070), in **425 events** (33–60 per
  session). Only **118** called rows were clean (53 up, 65 down). Fingerprints were unchanged.
- **Verdict by the registered order:** 118 clean called rows < 150, so condition 4 fails and the verdict is
  **TOO_FEW**.
- **Every part that could be judged points the wrong way:**
  - Accuracy on the 118 clean called rows is **0.305** [0.167, 0.505]. BULL 0.236 (n = 55), BEAR 0.365 (n = 63).
    8 Dec alone 0.137 (n = 51).
  - On the same rows, FADE (against the 60-s change) 0.627 and MOM 0.373. After a "reclaim", the break usually
    resumed. In these sessions a pierced 30-minute low or high was more often a real break than a trap.
  - **Pipeline (part of the gate; 188 trades, enough to judge):** mean net −1.80 per unit [−2.68, −0.93], against
    RANDOM −1.97, MOM −3.01, FADE −0.88 and PERFECT +5.54. Condition 3 fails on its own data.
- **Decision:** closed. No forward test, because the money view already fails with 188 trades. Following the
  pre-registration, nothing else (no other window, pierce, distance or sign) is tried on these sessions.
- **Lesson for the next parts:** this was the fourth primary test on the same ten sessions. Any further direction idea
  will be **forward-only**: pre-registered, then judged only on sessions after its commit, like Part AE.

Report: `ml_pipeline/models/sweep_reclaim/stage0_report.json`.

## Part AH — Pre-registration: Day memory, today's own pushes decide follow or fade, forward-only (8 Dec 2026, about 21:30, after the close; committed BEFORE any Part AH code is written)
**Why.** This is the fifth direction algorithm under the owner's standing ask of 8 Dec, and the first one written
forward-only (Part AG's lesson). No recorded session judges it. Only sessions recorded after this commit do, from 9 Dec.

**The mechanism (written before any Part AH number exists).**
1. **Our own evidence says the sign changes from day to day.**
   - Part Y (7 Dec): a model fitted within one day was right 59–73 %, but its coefficients flipped sign between days.
   - Part AC's first rows looked like fades. Part AG's pierced levels mostly kept going.
   - A rule with one fixed sign (always follow, or always fade) cannot work if the sign changes by day. So the sign
     must be learned from the same day.
2. **Two market reasons the sign should hold within a day.**
   - Option hedgers. When the side that delta-hedges is short gamma, its hedges chase the move, so pushes go on. When
     it is long gamma, its hedges lean against the move, so pushes come back and the index pins. Its book changes
     slowly during a day. (Baltussen, Da, Lammers and Martens 2021; Ni, Pearson, Poteshman and White 2021.)
   - Large one-sided orders. An institution buying or selling all day through an algorithm makes a "trend day":
     pushes in its direction go on, pushes against it come back.
3. **We cannot see either book directly.** Part AA found no next-session edge in public positioning. But both leave
   a footprint: what happened after today's earlier pushes. So the rule asks the day itself.
4. **Prediction.** At a new push, look at today's earlier pushes in the same direction:
   - if most of them went on, call the push's direction;
   - if most of them came back, call the opposite;
   - otherwise, no call.
   Up pushes and down pushes are remembered separately, so a trend day (up pushes go on, down pushes come back) is
   caught as well as a pure momentum day or a pure range day.

**Why this is not a repeat.**
- Part A H2, Parts V and X and PRACTICE P1 follow every burst with one fixed sign.
- Part AG faded failed breaks with one fixed sign.
- Part AA guessed the regime a day ahead from positioning.
- Part AH has no fixed sign. Each day re-learns it from that day's own pushes, separately for up and down.

**What might make it fail.**
- A day has only a few pushes, so the memory is short and can be noise. A regime can also change within the day.
- Option costs: a random side loses about 2 points per unit in Part Z's pipeline. The calls must catch big moves.
- The index LTP lags the options by 1–5 s (7 Dec report), so a push is seen slightly late.

### Data and labels
- **Test sessions:** recorder sessions from **9 Dec 2026** onward, in date order. No earlier session is used for
  judging.
- **Counted sessions:** Part AE amendment A's rule. A session counts if at least 75 % of its decision rows
  (09:20–15:00, every 5 s) carry a Part Z label. Others are scored and reported, but not counted.
- **Labels and option nets:** Part Z version 1 code (`read_session`, `build_session`), run in memory and cached only
  in Part AH's folder. Clean classes and the executable ATM CE / PE nets are as in Parts Z and AE.
- **Input:** the index LTP only, on Part Z's 1-second grid and reader (IDX, CE and PE rows; every other kind dropped
  on load; forward-filled at most 10 s). The option books are used only for the labels and nets. Futures, stocks and
  VIX are never used.

### The rule (DAY_MEMORY; fixed now; nothing is fitted)
x = the index on Part Z's grid; second 0 = 09:15:00.
1. **Push.** Every 5 s from second 60 (09:16:00) to second 20700 (15:00:00): d = x(s) − x(s − 60). It is a push if
   |d| ≥ **15 points**. Its direction is the sign of d.
2. **Push event.** A push second at least **300 s** after the session's previous push event (either direction).
3. **Outcome of an event** (for memory only). From x(e), the first of these within the next 300 s:
   - x reaches x(e) + 15 in the push's direction: **went on**;
   - x reaches x(e) − 15 against it: **came back**.

   The outcome is known at the second it happens. If neither happens within 300 s, the event has no outcome and is
   never used.
4. **Memory at a new event e** (direction dir):
   - take the session's earlier events with the same direction whose outcome second is ≤ e;
   - keep the last **8** of them, by event time;
   - n = their count, f = how many went on;
   - n must be at least 3;
   - q = (f + 2) / (n + 4), a Beta(2, 2) prior that pulls small counts toward 0.5.
5. **Call.**
   - q ≥ **0.60**: follow, call = dir;
   - q ≤ **0.40**: fade, call = −dir;
   - otherwise, or n < 3: no call.
6. **Where calls happen.** Calls are made only at events on Part Z decision rows (09:20–15:00). Events between
   09:16 and 09:20 feed the memory only. Event seconds are multiples of 5, so they fall on decision rows.

**Why these numbers.**
- **60 s and 15 points:** a push as large as Part Z's stop within one minute, about twice the label's average speed
  (40 points in 300 s).
- **The threshold check.** Before writing this, I counted pushes on the ten old sessions (25 Nov – 8 Dec) at 10, 12,
  15 and 20 points. This was counts only: no label, net or direction of any outcome was looked at. The counts were
  43, 36, 25 and 13 events per session. Of the 15-point events, about 20 per session saw a 15-point move either way
  within 300 s. At 15 points a session has 6–40 events.
- **±15 symmetric outcome:** under a random walk "went on" and "came back" are equally likely, so q measures the day,
  not the barrier.
- **Memory size:** the last 8 events, n ≥ 3 and the 0.60 / 0.40 bounds make a few hours of memory. With the prior,
  3 of 3 (q 0.714) calls, while 2 of 3 (q 0.571) does not.
- **300 s spacing:** one event per Part Z horizon, so trades never overlap.

### Primary measure and looks (fixed now; money first)
- **Trades.** One trade at every call. It takes the called side's Part Z net per unit: CE for UP, PE for DOWN; Part Z
  entry 1 s later, its exits, real bid/ask. Calls are at least 300 s apart by construction. A call without both nets
  is skipped and counted.
- **Edge per trade** = called side's net − (CE net + PE net) / 2. This is the gain over picking a side at random at
  the same second.
- **Looks:** at **10** and **20** counted sessions.
- **PASS at a look needs all of:**
  1. at least **60** trades;
  2. mean net of the called side > 0;
  3. the session-bootstrap **0.625 %** point of the mean edge > 0 (2,000 resamples of whole sessions, seed 7). Two
     forward tests share these sessions (Parts AE and AH) and there are two looks, so 2.5 % is divided by four;
  4. mean edge > 0 in each half of the counted sessions, split by date.
- **Verdicts.**
  - At look 10: PASS or CONTINUE.
  - At look 20: PASS or FAIL. With fewer than 60 trades it is TOO_FEW, and Part AH closes.
- **After a PASS:** only a paper-trading proposal to the owner. No dashboard signal without a new owner decision, and
  never a live order.
- **Between looks:** running numbers may be shown to the owner. Nothing is decided or changed between looks; the
  rule, numbers, labels and bars stay as written.

### Reported at each look (description only)
- Accuracy on called rows whose Part Z label is clean, with a session-bootstrap 95 % interval.
- Accuracy for follow calls against fade calls, and for UP calls against DOWN calls.
- On the same events: ALWAYS_FOLLOW, ALWAYS_FADE, RANDOM and PERFECT (nets and accuracy).
- Calls per session, and the share of events in each memory state (follow, fade, undecided, too little memory).
- By Part Z time bucket; expiry days against other days; by session.

### The old sessions
- Nothing from 25 Nov – 8 Dec judges Part AH.
- One **counts-only** dry run of the finished code on those ten sessions is allowed, to check that the code runs.
  It shows events, events with an outcome, and calls per session. No net, accuracy or follow/fade split is computed or
  printed.

### Code and runtime
- **Files:** `ml_pipeline/day_memory.py` (new) and `tests/test_day_memory.py` (synthetic data only). It imports only
  Part Z's `outcome_ledger` (the reader and label code) and the config. Nothing imports it. No signal, no order.
- **Writes only:** `data/day_memory/` (per-session index, labels and the running tally) and
  `ml_pipeline/models/day_memory/` (the look reports, each written once).
- **CLI** (`score` and `counts` refuse 09:00–15:45 on weekdays):
  - `score` scores every recorded session from 9 Dec and writes a look report once when a look is reached;
  - `status` prints the running tally;
  - `counts` is the counts-only dry run above.
- **Fingerprints:** before and after each `score`, it checks the files of the other running tests (ATC evidence, the
  order-flow models and report, Part X, Part Z's report, Part AE's frozen model, manifest and look reports, and every
  stage 0 report).
- **Changes nothing in:** ATC, the order-flow test, Part X, Part Z, Part AE, the recorder, the ML server, the EOD job
  or the UI.

### Part AH — code and counts check (8 Dec 2026, about 21:55; before the first test session)
- **Code:** `ml_pipeline/day_memory.py` and `tests/test_day_memory.py` (28 synthetic tests). The full suite is 172 tests
  OK, after nine failed modules moved to `ml_pipeline/retired/` (71cde9e).
- **Header time corrected.** The pre-registration header said "about 21:35"; its commit was 21:32. It now says "about
  21:30".
- **Counts-only dry run** (`counts`) on the ten old sessions:
  - push events per session 6–40 (mean 25.2);
  - events with an outcome: mean 20.2;
  - calls 0–18 (mean 8.1).

  No net, accuracy or follow/fade split was computed. At about 8 calls per session, look 10 should have about 80
  trades (the bar is 60).
- **Code path checked** on 8 Dec's labels, built in a scratch folder, as shapes and counts only.
- **`score` right after the code:** no test session yet; fingerprints unchanged.
- **Coding notes (no rule changes):**
  - The fingerprints cover every file under `ml_pipeline/models/` except Part AH's own folder, plus Part X's cache.
    That is a superset of the list in the pre-registration. Because of it the module never names Part AE's folder,
    and Part AE's isolation test stays unchanged.
  - A call missing either net is skipped and counted, as written.
- **First test session:** 9 Dec 2026. After 15:45, run `python -m ml_pipeline.day_memory score` (next to Part AE's
  `score`).

## Part AI — Pre-registration: history check of Part AH's Day memory on six months of ICICI Breeze 1-second option data, one run (8 Dec 2026, about 23:25; committed BEFORE any Part AI code is written)
**Why.**
- On 8 Dec night the owner asked whether any algorithm has given a result. None has. Every direction idea so far
  failed or is still waiting for forward sessions. A forward test needs 10–20 sessions: about 22 Dec at the
  earliest.
- The Breeze folder holds 133 complete days of 1-second NIFTY option bars, 13 May – 21 Nov 2026. That is far more
  than the ten recorder sessions.
- No full-day index-path direction rule has been judged on those days. Part Q tested a futures lead, Part V filtered
  P1 bursts with a model, and Part AB tested only 09:20–09:44.
- So Part AI tests the strongest idea we have, Part AH's Day memory, on those six months now.

**Not a variant.**
- Part AH's own code is imported unchanged (`day_events`, `evaluate`, `look_verdict`), with the same numbers.
- Part AH's forward test continues exactly as registered, whatever Part AI shows. Part AI changes nothing in it.

### Data
- **Days:** Breeze day folders with a `_complete` marker, dated up to and including 24 Nov 2026 (before the
  recorder, so no overlap with any recorder session), weekdays only (this drops the 8 Nov Muhurat session).
- **Files:** only `CE_*` and `PE_*` files of the folder's weekly expiry are read. The `FUT_*` files are never read.
- **Price path (no index in Breeze, no futures used).** The path is the synthetic forward from put-call parity:
  - for each strike K with both sides, f_K(s) = K + C(s) − P(s);
  - C(s) and P(s) are the closes of the 1-second bars of second s − 1 (complete by s), forward-filled at most 10 s;
  - F0(s) = median of f_K(s) over all strikes;
  - F(s) = median of f_K(s) over strikes within 100 points of F0(s).

  F differs from the spot index by the carry, which is nearly constant within a day, so 15-point pushes and
  40 / 15-point moves are the same size.
- **Labels and option nets:** Part Z's own `build_session` run on F, with a book built from the bars:
  - bid = close − ₹0.15 and ask = close + ₹0.15. That is half of the ₹0.20–0.25 median ATM spread the recorder
    measured (7 Dec audit), rounded up.
  - Everything else is Part Z's: strike = round(F / 50) × 50, entry 1 s later at the ask, index-triggered exits on F,
    react 1 s, stop slip ₹0.50, `charges_per_unit`.
- **Counted days:** at least 75 % of decision rows labelled (Part AE amendment A's rule).

### The rule
Part AH's DAY_MEMORY exactly, imported from `ml_pipeline/day_memory.py`, run on F:
- push = |F(s) − F(s − 60)| ≥ 15;
- events at least 300 s apart;
- ±15 outcome within 300 s;
- memory = the last 8 events in the same direction, n ≥ 3, q = (f + 2) / (n + 4);
- follow if q ≥ 0.60, fade if q ≤ 0.40;
- calls 09:20–15:00.

### Primary (one run; Part AH's conditions)
PASS needs all of:
1. at least 60 trades;
2. mean net of the called side > 0;
3. the session-bootstrap **0.625 %** point of the mean edge (side net − mean of both sides) > 0. This is the fourth
   direction test on Breeze days, after Parts Q, V and AB, so 2.5 % is divided by four. The value equals Part AH's
   constant;
4. mean edge > 0 in the older and the newer half of the counted days.

With fewer than 60 trades the verdict is TOO_FEW; any other miss is FAIL. Nothing is re-run, and no variant (other
threshold, memory, spread or path) is tried after the result.

### Reported (description only)
- Everything Part AH reports: accuracy on clean called rows, follow against fade, UP against DOWN, ALWAYS_FOLLOW /
  ALWAYS_FADE / RANDOM / PERFECT on the same events, calls per day, memory states, buckets, expiry days.
- Edge and net by calendar month.
- Counts: days read, counted, skipped and why.

### What the result means
- **PASS:** six months support the idea. The real-time judge is still Part AH's forward test on recorder data (real
  bid/ask). No signal and no dashboard change without a new owner decision.
- **FAIL:** I tell the owner plainly that Day memory is unlikely to work. Part AH's forward test still runs as
  registered (it costs nothing), with no change.

### Code and runtime
- **Files:** `ml_pipeline/history_bench.py` (new) and `tests/test_history_bench.py` (synthetic only).
  - It imports Part AH's `day_memory` read-only. Part AH's test "nothing imports it" gains this one importer.
  - It imports Part Z's `outcome_ledger` for `build_session` and `charges_per_unit` through Part Z.
- **Writes only:** `data/history_bench/` (per-day path and table cache) and
  `ml_pipeline/models/history_bench/day_memory_history_report.json`.
- **Runs:** once (`run` refuses if the report exists) and only outside 09:00–15:45 on weekdays.
- **Fingerprints:** every file under `ml_pipeline/models/` except its own folder, checked before and after.
- **Reuse:** the bench (Breeze path + Part Z table) is meant for later ideas too. Each later idea needs its own
  pre-registration, and the count of Breeze direction tests grows with it.

## Part AI — result (8 Dec 2026, 23:40; `python -m ml_pipeline.history_bench run`, the single run): **FAIL**
- **Data:** 132 Breeze days, 14 May – 23 Nov 2026 (the pre-registration's "13 May – 21 Nov" was written from the
  folder list; 13 May has no `_complete` marker). All 132 counted; none skipped. Fingerprints unchanged.
- **Money (primary):** 707 trades.
  - Mean net **−1.26** per unit [−2.08, −0.53], against RANDOM −1.31.
  - Mean edge over a random side **+0.04**; its 0.625 % point is −0.83.
  - Halves: −0.13 (older) and +0.15 (newer).
  - Checks: trades ≥ 60 yes; net > 0 no; edge point > 0 no; both halves > 0 no. Verdict **FAIL**.
- **Description:**
  - Accuracy on the 97 clean called rows is 0.474 [0.356, 0.582].
  - Follow calls: 0.571 (n = 42), edge −0.12. Fade calls: 0.400 (n = 55), edge +0.19.
  - On the same events: ALWAYS_FOLLOW net −1.46 (accuracy 0.588), ALWAYS_FADE −1.15, PERFECT +5.79.
  - By month, the edge goes from −0.42 to +0.71 with no pattern (August has 3 trades).
  - By bucket: 11:30–13:30 −1.05, the others +0.47 to +0.51 (7 trades at the open).
  - Memory states on decision rows: follow 0.14, fade 0.15, undecided 0.43, too little 0.28.
- **Reading.** Over six months, what today's earlier pushes did says nothing usable about the next push. The calls
  earn what a coin earns, minus costs. Following every push is right more often on clean rows (0.588 on 97), but
  loses more money (−1.46). Following the pre-registration, nothing else (threshold, memory, spread, sign) is tried
  on these days.
- **Part AH:** its forward test runs on unchanged, as registered. My expectation for it is now low.
- **What stays useful:** the bench. A new direction idea can now be judged on 132 days in about 7 minutes, instead
  of waiting weeks for forward sessions. Each use needs its own pre-registration, and the count of Breeze direction
  tests grows (Q, V, AB, AI so far).

Report: `ml_pipeline/models/history_bench/day_memory_history_report.json`.

## Part AJ — Pre-registration: Trend day, institutions' slow execution leaves a straight path; history check on the Breeze bench first (9 Dec 2026, about 15:10, during the session; committed BEFORE any Part AJ code is written)
**Why.** The owner, 9 Dec: "1 algo vr depend nako" — keep building new direction algorithms. This one comes from a
mechanism that no earlier part used.

**Mechanism.** Large institutions (FIIs, DIIs, index funds) do not buy or sell a big order at once. They split it and
run it through VWAP / TWAP execution algorithms over hours. While such an order runs:
- the index drifts one way;
- its dips (on a buy) or bounces (on a sell) are small and get absorbed, because the algorithm keeps trading into them;
- so the path over the last 45 minutes is unusually **straight**: the net move is a large share of all the 1-minute
  moves added up.

The order is usually not finished when the trace shows, so the next clean 5-minute move should more often go the
drift's way. The rule buys the drift side's ATM option.

**How it differs from what failed.** Day memory (AH/AI) looked at 60-second pushes and learned follow or fade from
today's outcomes. P1 (V) and `mom60` / `mom300` (AC) measured 1–5-minute move size. None measured the straightness of
a 45-minute path. Nothing here is learned or fitted; every number is fixed below.

### The rule (fixed now)
- `x` = the price path on Part Z's 1-second grid: on the bench, the Breeze synthetic forward `F` of Part AI, read from
  its cache `data/history_bench/<day>.pkl` (version 1), read-only. A day without a cache is built in memory by Part AI's
  own functions and not saved.
- Decision rows: Part Z's (every 5 s); calls only from 10:00:00 to 15:00:00 (`i` = 2,700 … 20,700 s after 09:15), so
  45 minutes of today's path always exist.
- At decision second `i`: the 46 one-minute points `x(i − 60k)`, k = 0 … 45, all finite (else no call).
  - `net = x(i) − x(i − 2700)`; `path = Σ_k |x(i − 60k) − x(i − 60(k+1))|`, k = 0 … 44; `ER = |net| / path`
    (no call if `path` = 0).
  - **Trend state ON** when `ER ≥ 0.40` AND `|net| ≥ 40` points. Direction = sign of `net`.
  - Why 0.40: for a random walk `ER` over 45 steps is about 1/√45 = 0.15, and `ER ≥ 0.40` happens only about 3 % of
    the time. Why 40 points: a drift that has not covered the trade's own +40 target in 45 minutes is too slow to
    matter for a 5-minute scalp.
- **Call** = buy the ATM CE (direction up) or PE (down) at the first decision row with the state ON; the next call no
  sooner than 300 s later (the trade's longest life), so trades never overlap.
- **Money:** Part Z's `ce_net` / `pe_net` of that row, unchanged (ask 1 s later, index-triggered exits +40 / −15 /
  300 s, stop slippage, full charges; the bench's book is bar close ± Rs 0.15). A call whose row has no nets is not a
  trade.

### Data
- The bench days of Part AI: Breeze `_complete` weekday folders up to 24 Nov 2026 whose labelled share is ≥ 0.75 (132
  days, 14 May – 23 Nov 2026). CE / PE files only; FUT files are never read. No recorder session is used.

### The gate (one run; fixed now)
Primary measure: the money of the calls. `edge` = the side's net − (CE net + PE net) / 2 on the same row.
**PASS** needs all four:
1. at least 60 trades;
2. mean net per unit > 0;
3. the session-bootstrap (2,000 resamples of whole days, seed 7) **0.5 % point** of the mean edge > 0. This is the
   fifth direction test on the Breeze days (Q, V, AB, AI, AJ), so 2.5 % / 5;
4. mean edge > 0 in both halves of the counted days, split by date.

Otherwise **FAIL** (or **TOO_FEW** below 60 trades). After a FAIL or TOO_FEW, Part AJ is closed: no other `ER` level,
window or net size is tried on these days, and the code moves to `ml_pipeline/retired/`.

### Reported every time (description only, never a gate)
- Accuracy on the calls whose Part Z label is clean; UP against DOWN calls.
- Same calls: FADE (the opposite side), RANDOM ((CE + PE) / 2), PERFECT (the better side).
- Share of decision rows (10:00–15:00) with the state ON; calls per day; days with at least one call.
- By month, by Part Z time bucket, expiry day against other days.

### If it passes (fixed now)
A PASS allows only a forward shadow test on recorder sessions from the first session after the result, with the
index LTP as `x` and the same rule. Looks at 10 and 20 counted sessions (labelled share ≥ 0.75), the same four
checks with the bootstrap point at 2.5 % / 6 (three forward tests — AE, AH, AJ — times two looks). Not passed by 20
sessions → FAIL. A forward PASS allows only a paper-trading proposal to the owner; never a live order.

### Isolation and run
- **Code:** `ml_pipeline/trend_day.py`. **Tests:** `tests/test_trend_day.py` (synthetic only).
- **Reads:** Part AI's cache (read-only) and, only where a day has no cache, the Breeze CE / PE files through Part
  AI's functions.
- **Writes only:** `ml_pipeline/models/trend_day/history_report.json`.
- **CLI:** `run` refuses 09:00–15:45 on weekdays, runs once and refuses if the report exists; `status` prints it.
- SHA-256 fingerprints before and after the run of every file under `ml_pipeline/models/` (top level and one folder
  down) outside its own folder.
- **Changes nothing in:** ATC, the order-flow test, Part X, Part Z, Parts AE / AH, the recorder, the ML server, the EOD
  job or the UI. Nothing imports this module.

## Part AJ — result (9 Dec 2026, 15:47; `python -m ml_pipeline.trend_day run`, the single run): **FAIL**
- **Data:** 132 Breeze days read, 14 May – 23 Nov 2026, all counted (labelled share ≥ 0.75); none skipped. The bench
  holds no expiry day (each folder's nearest expiry is after the day), so expiry days were not tested.
- **The state:** ON on 2.97 % of the 10:00–15:00 decision rows. 507 trades on 113 of the 132 days.

| Check (all four needed) | Value | |
|---|---|---|
| Trades ≥ 60 | 507 | yes |
| Mean net per unit > 0 | **−0.74** (95 % −1.83 … +0.24) | **no** |
| Edge 0.5 % bootstrap point > 0 | **−0.46** (mean edge +0.54) | **no** |
| Edge > 0 in both halves | +0.63 / +0.48 | yes |

**The same 507 calls, other sides (mean net per unit):**

| TREND_DAY | FADE | RANDOM | PERFECT |
|---|---|---|---|
| −0.74 | −1.83 | −1.29 | +4.92 |

**Description (not gates):**
- **Clean calls:** only 44 of the 507 calls (9 %) had a clean Part Z label. On those, the called side was right 75 %
  of the time (95 % 0.65–0.85), UP and DOWN both 0.75.
- **By month (mean edge):** May −0.78, Jun +0.46, Jul +0.95, Aug +1.23, Sep +1.57, Oct −0.40, Nov −0.20.
- **By time:** 09:45–11:30 −0.80; 11:30–13:30 +0.95; 13:30–15:00 +1.06.

**Meaning.**
- A straight 45-minute path does point the right way more often than not: the trend side beat the fade side by about
  ₹1.1 per unit, the edge was positive in both halves, and the few clean moves went the trend's way 3 times in 4.
- It is not money. A slow drift rarely gives +40 points within 5 minutes: 91 % of the trades ended without a clean
  move, at the stop or the time exit, and spread plus charges ate the small directional gain. The net stays below zero
  and the edge's lower bound is below zero.

**Closed** as pre-registered. No other `ER` level, window, net size or exit is tried on these days. The code moves to
`ml_pipeline/retired/`.

Report: `ml_pipeline/models/trend_day/history_report.json`.

## Part AK — Pre-registration: Midday Trend, the day's trend carries into the afternoon; validation on untouched data (9 Dec 2026, about 17:00, after the close; committed BEFORE any Part AK validation code is written and BEFORE any data after 30 Apr 2026 is looked at for this part)
**Why.** The owner, 9 Dec: stop one-off experiments; learn from every failure, analyse the data, and build the
strongest direction algorithm, well tested.

### What the failures taught (one line each)
- **Seconds-scale data** (order book, flow, OFI, option→index lead; Parts I/P/Y/Q, AC `syn_lead`): direction lasts 1–5
  seconds and is gone after the spread.
- **1–5-minute patterns** (minute candles M, bursts V, `mom60/300` AC, Day memory AH/AI, sweeps AG): 47–53 %.
- **Positioning and the opening** (AA, AB): no reliable edge.
- **Slow drift** (AJ): direction persisted (75 % on clean calls, edge > 0 in both halves), but a +40 / −15 / 5-minute
  trade cannot collect a slow drift.
- **The cost arithmetic behind all of it:** spread + charges cost about ₹1.3–1.7 per unit per trade, whatever the
  holding time. The typical index move grows with the square root of time: about 12 points in 5 minutes, about 70
  in 3½ hours. For an ATM buyer (delta ≈ 0.5) the direction must be right about 62 % of the time at 5 minutes but only
  about 54–56 % over an afternoon. **The 5-minute frame was the wrong problem**; the horizon must match where
  direction actually persists.

### Development analysis (done before this text; DEVELOPMENT DAYS ONLY)
- **Data:** NIFTY 5-minute candles from the app DB (`db/custom.db`, table `candles`, read-only), 2 Jun 2025 – 30 Apr
  2026: 226 full days (days with < 70 bars dropped). India VIX daily closes from the same table. Nothing after 30 Apr
  2026 was read for this analysis.
- **Predictability map** (decisions every 15 min, 10:00–14:30; sign agreement with the forward index move):
  - 15 minutes ahead: every measure 0.49–0.53. Nothing.
  - To the close: the day's move so far (from the 09:15 open) 0.571, its straightness 0.571, position in the day's
    range 0.555, distance from the day's average price 0.557. Day-clustered t ≈ 3; same sign in 8–9 of 11 months.
    Short-window momentum (15–60 min) and the opening gap: 0.50–0.53.
  - Strength: with `z` = day move / VIX-implied σ for the elapsed time, continuation to the close is 0.53 for
    |z| < 0.25 and 0.60 for |z| between 0.5 and 1.0. Strongest from late morning to early afternoon.
- **Variants tried on the development days** (all listed, so the selection is visible):
  - entry: a single time (12:15); first time in 11:45–13:50; first time in 10:30–13:50; with the last 60 minutes
    agreeing; with them against (pullback); each at |z| ≥ 0.5 and ≥ 0.75;
  - exit: 15:20, or earlier if the index crosses back over the open;
  - option: ATM, one strike ITM, the strike nearest the open; half-spread ₹0.15 / 0.40 / 0.50 (Black-76 guide, IV =
    0.91 × VIX unchanged, session-theta share 0.75 — an approximation only).
- **Chosen** (not the best-looking variant: the pullback filter looked better but adds a condition with no extra
  mechanism): first time in 11:45–13:50 with |z| ≥ 0.75; the strike nearest the open; exit 15:20.
  - Development result: 105 trades on 226 days. Index direction right 0.648, mean +20.4 points.
  - Black-76 option net (half-spread 0.40): +₹10.6 per unit; first half +2.0, second half +20.8. Per-trade sd about
    ₹68.
- **Spreads measured on the recorder** (3, 8, 9 Dec, 11:30–15:20, nearest expiry): median ask − bid ₹0.30 at ATM,
  0.40 at 100 points ITM, 0.50 at 150, 0.65 at 200. The next expiry's spreads are about twice as wide.

### Mechanism
1. Option sellers are short gamma; as the index trends they hedge in the trend's direction, which pushes it further,
   most strongly in the afternoon (Baltussen, Da, Lammers and Martens 2021, *JFE*, "Hedging demand and market
   intraday momentum").
2. Institutions execute large orders over hours (Part AJ's mechanism).
3. Late-informed traders act on the day's news during the session (Gao, Han, Li and Zhou 2018, *JFE*, "Market
   intraday momentum").

The option is chosen to match: the strike nearest the open is already in the money by the day's move (typically
100–130 points), so it has a high delta and pays less time decay per point of movement than an ATM option.

### The rule — MIDDAY_TREND (fixed now)
- Index: NIFTY 5-minute candles. Bar `s` (0 = 09:15–09:20 … 74 = 15:25–15:30) closes at 09:15 + 5(s + 1) min.
  `open` = the 09:15 bar's open. `V` = the previous session's India VIX close.
- At each bar close `s` = 29 … 53 (11:45 … 13:50):
  - `σ = V / 100 × close(s) / √252 × √((s + 1) / 75)`;
  - `z = (close(s) − open) / σ`.
- **Trade** at the first such `s` with |z| ≥ 0.75. At most one trade a day; no trade if none.
- Direction: up → buy CE; down → buy PE.
- Strike: the multiple of 50 nearest `open`. Expiry: the nearest weekly expiry **after** today (never the contract
  expiring today).
- Exit: 15:20:00. No stop, no target.

### Validation (each part runs once; fixed now)
- **V1 — direction, index only.** DB 5-minute candles, 1 May – 9 Dec 2026 (days with ≥ 70 bars and a previous VIX
  close). Measure: share of trades whose index move from entry to 15:20 is in the trade's direction; mean points.
- **V2 — money, real option prices (primary).** The Breeze bench days (complete weekday folders up to 24 Nov 2026, 14
  May – 23 Nov), signal from the DB 5-minute candles of the same day.
  - Option series: Part AI's `bar_series` (bar close placed 1 s later, forward-filled ≤ 10 s) of the folder's expiry,
    which is the nearest after the day.
  - Entry at second t + 1 (t = the decision bar's close time), exit at 15:20:00.
  - Buy at close + ₹0.40, sell at close − ₹0.40 (conservative against the measured spreads); full
    `charges_per_unit`.
  - Missing strike: the folder's strike nearest to it on the ATM side. None, or no price at entry or exit, means no
    trade (counted).
- **V3 — real quotes, description only.** The recorder sessions 25 Nov – 9 Dec 2026: index LTP from the recording.
  Buy at the ask one second after the decision; sell at the bid at 15:20:00. Strike nearest the open, nearest expiry
  after the day.
- **Disclosure:** Part AJ (8–9 Dec) already looked at 45-minute trends on the Breeze days, so V2 is not fully
  untouched. V1 adds May and 24 Nov – 9 Dec index days, and V3 / the forward test are clean.

### Verdict (fixed now)
- **FAIL** if any of: V1 hit < 0.55; V2 mean net per unit ≤ 0; V2 mean net ≤ 0 in either half (by date); V2 fewer
  than 30 trades.
- **PASS** otherwise.
- **STRONG PASS** = PASS AND the day-bootstrap (2,000 resamples, seed 7) 0.42 % point of V2's mean net > 0 (2.5 %
  / 6: the sixth direction test on the Breeze days).
- After a FAIL: closed. No other threshold, window, strike or exit is tried, and the code moves to `retired/`.
- After a PASS or STRONG PASS:
  - a forward paper test on recorder sessions from 10 Dec 2026, real bid/ask as in V3, judged at 30 trades (mean net
    > 0 and day-bootstrap 5 % point reported);
  - and a proposal to the owner to show the signal in the app as a PAPER signal. No dashboard change without the
    owner's yes; never a live order.

### Isolation and run
- **Code:** `ml_pipeline/midday_trend.py`. **Tests:** `tests/test_midday_trend.py` (synthetic only).
- **Reads (read-only):**
  - `db/custom.db`, opened `mode=ro`, tables `candles` (NIFTY FIVE_MINUTE, INDIAVIX ONE_DAY);
  - the Breeze CE/PE files through Part AI's functions (FUT files are never read);
  - `data/flow_1s/<day>.csv.gz` (IDX, CE and PE rows only; every other kind is dropped on load).
- **Writes only:** `ml_pipeline/models/midday_trend/validation_report.json`.
- **CLI:** `validate` refuses 09:00–15:45 on weekdays, runs once and refuses if its report exists. `status` prints
  the report.
- SHA-256 fingerprints of `ml_pipeline/models/*` and `*/*` outside its own folder, before and after.
- **Changes nothing in:** ATC, the order-flow test, Parts X, Z, AE and AH, the recorder, the ML server, the EOD job or
  the UI. Nothing imports this module.

## Part AK — result (9 Dec 2026, 17:06; `python -m ml_pipeline.midday_trend validate`, the single run): **FAIL**
Label note: the text calls the last decision bar "13:50". By the text's own formula, bar 53 closes at 13:45. The rule
(bars 29–53) is the one fixed in the text and used on the development days; only the label was wrong.

| Check | Value | |
|---|---|---|
| V1 index hit ≥ 0.55 (1 May – 9 Dec 2026, 151 days) | **0.525** (80 trades, mean +2.1 points, median +3.8) | **no** |
| V2 ≥ 30 trades (Breeze, 132 days) | 69 (no strike or price missing) | yes |
| V2 mean net per unit > 0 | +4.20 (median −9.44, 41 % of trades positive; 95 % −11.7 … +20.3) | yes |
| V2 mean net > 0 in both halves | **−17.33** (14 May – 17 Aug, 29 trades) / +19.81 (18 Aug – 23 Nov, 40) | **no** |

- **V2 detail:**
  - Bootstrap 5 % point −9.26; 0.42 % point −18.28.
  - Index hit on the 69 trades 0.565. The chosen strike was a median 132 points in the money.
  - By month: May −19.9, Jun −24.4, Jul −0.3, Aug −18.4, Sep +9.0, Oct +15.6, Nov +48.8.
- **V3 (recorder, real quotes):** 2 trades in 11 sessions: 27 Nov PE +38.43, 2 Dec PE −8.36.
- **V1 by month (hit):** May 0.44, Jun 0.38, Jul 0.57, Aug 0.56, Sep 0.73, Oct 0.50, Nov 0.62, Dec 0.25.

**Description after the verdict (no rule is chosen from it).** The plain effect behind the rule, "the day's move so far
→ the move to the close" (every 15 minutes, 10:00–14:30), was:

| Days | Hit | Mean points |
|---|---|---|
| Development, 225 days | 0.573 | +6.0 |
| Validation, 151 days | **0.498** | +3.2 |

- By |z|, validation against development: 0.50 vs 0.55 below 0.5; 0.53 vs 0.60 at 0.5–0.75; **0.43 vs 0.61 at
  0.75–1.0**; 0.48 vs 0.58 at 1.0–1.5; 0.58 vs 0.61 above 1.5.
- Month by month the effect switches on and off: 0.67 in Jun 2025, 0.31 in Aug 2026, 0.69 in Nov 2026, 0.35 in Dec
  2026.
- The switching cannot be foreseen from recent days. Over all 376 days, the correlation between the last 10, 20 or 40
  days' hit rate and the next day's is −0.002, +0.026 and +0.042.

**Meaning.**
- Intraday momentum is the strongest directional pattern in this data, and it is not stable. It was real enough on
  2 Jun 2025 – 30 Apr 2026 to look like 60–65 %, and it vanished on the next 151 days. When it will work cannot be
  told in advance from the market's own recent behaviour.
- With this, every family of information available here has now failed an untouched test:
  - seconds-scale order flow and the option chain;
  - 1–5-minute price patterns;
  - positioning and the opening;
  - multi-hour trend.

**Closed** as pre-registered. The code moves to `ml_pipeline/retired/`.

Report: `ml_pipeline/models/midday_trend/validation_report.json`.

## Part AL — Pre-registration: the data audit, the information-decay diagnosis, and a cost-hurdle Trade Gate (NO TRADE by default) (9 Dec 2026, about 17:50, after the close; committed BEFORE any Part AL module code is written and BEFORE the gate's walk-forward is run)
**Why.** The owner, 9 Dec evening, asked for one final, carefully reasoned approach:
- check whether our order-book data can tell aggressive buying from aggressive selling;
- find why directional models fail on unseen days;
- say whether direction is predictable with our data;
- test one genuinely different approach on unseen data with real option P&L;
- deliver an honest product: "a reliable NO TRADE decision is better than a fabricated direction."

### Analysis done before this text (all 11 recorder sessions, 25 Nov – 9 Dec 2026; scripts kept in `ml_pipeline/research/part_al_analysis/`)
**A. What the recorder can see.**
- One snapshot per contract per second. The exchange timestamp has 1-second resolution, and the snapshot arrives
  about 0.86 s after it.
- Near-ATM options (strikes within 100 points of the index, 09:20–15:20, seconds with volume):
  - median 361 lots trade in a second, i.e. 247 times the last trade's size;
  - the LTP lies outside the same snapshot's bid/ask in 39 % of those seconds (LTP and quote are not synchronised);
  - against the previous second's quotes, 43 % of seconds classify as buy, 41 % as sell, 16 % as unclear.
- Heavy stocks: 117 shares a second (10 last-trade units); LTP outside the quote 8.5 %.
- `tot_buy_qty / tot_sell_qty` is about 6.5 for options: resting interest far from the market, not aggression.
- **So the recorder sees the book's state once a second, not trade-by-trade aggression.** Each second mixes hundreds
  of buyer- and seller-initiated trades, and the last trade's side is a poor label for them.
- Aggregated over 5–30 s, the measures still track pressure. Their same-window Spearman correlation with the index
  move: option OFI 0.46 / 0.64, aggressor-signed option volume 0.53 / 0.75, heavy-stock OFI 0.48 / 0.65. The
  extraction is not the bottleneck.

**B. How long direction information lasts, against what an ATM round trip needs.**
- 18 fixed causal features: index move over 5/30/120 s; heavy-stock mid move, option OFI, option signed volume and
  stock OFI, each over 5/30/120 s; option-implied forward lead and its 5-s change; ATM CE − PE depth imbalance.
- Ridge (α = 1), leave one session out, rows every 5 s from 09:30 to 15:00 (38,240 rows).
- Breakeven accuracy from the real executable ATM nets (ask in, bid out, full charges, 1 lot):
  p* = −W / (R − W), with R and W the mean nets of the right and the wrong side.

| Horizon | Accuracy on unseen days (react at once / 5 s later) | Accuracy needed |
|---|---|---|
| 1–10 s | 0.60–0.585 / 0.57–0.54 | > 1 (even a perfect call loses) |
| 30 s | 0.558 / 0.530 | 0.791 |
| 60 s | 0.545 / 0.529 | 0.701 |
| 120 s | 0.537 / 0.527 | 0.641 |
| 300 s | 0.522 / 0.518 | 0.594 |

- The information is real and stable: the leave-one-out accuracy is above 0.5 on 10–11 of 11 days at every horizon,
  and the best single features have the same sign on 11 of 11 days.
- In-sample accuracy is only 0.5–1 point above the leave-one-out accuracy, so this simple model is not overfitting.
- It decays within seconds to a couple of minutes. The two curves never meet.

**C. Can any condition close the gap?** Description, all sessions; many cells were looked at, so the best one is
optimistic.
- Busiest fifth of moments × strongest fifth of predictions × 10 lots (fixed brokerage spread thinner) × instant
  reaction: accuracy ≈ breakeven (gap +0.006 to +0.013), but the model's real net per unit is still −0.33 to −0.53.
- With a 5-second reaction and 1 lot, the net per unit is −0.8 to −1.4 in every condition.
- Expiry days (1 and 8 Dec, 0 days to expiry) have the lowest hurdle (0.645 at 60 s, 0.559 at 300 s; RANDOM −0.95
  against about −1.45 on other days). They still fall short: model net −0.8 to −0.98. Two days prove nothing.

**Diagnosis — why direction models failed on unseen days.**

| Possible cause | Finding |
|---|---|
| Data | Seconds-scale aggression is blurred, yet pressure is still measured (B). The order flow that discovers the price is in futures and stocks, and that flow reaches our options first: they lead the index by 1–5 s (Part Y). |
| Features | Valid; the contemporaneous checks pass. |
| Labels | Part Z's 300-s +40 / −15 label sits where accuracy is about 0.52; the information lives at 1–60 s. |
| Model design | Simple models: no overfitting. The complex models (Part Y within-day 59–73 % → 47 % unseen) overfitted noise. |
| Regimes | The short-horizon effect is stable on 11 of 11 days; the multi-hour effect switches by month (Part AK). |
| Root cause | An ATM option round trip costs ₹1.3–1.7 per unit (spread ₹0.30 + brokerage ≈ ₹0.73 at 1 lot + taxes). The direction our data supports is worth far less than that at every horizon where it exists. |

### The approach — TRADE_GATE (fixed now)
The question is no longer "UP or DOWN?". It is: **"Has any direction call, at this kind of moment, made money after
costs on days the model had not seen?"** If not, the answer is NO TRADE, and that answer is itself tested.

- **Rows:** every 5 s from 09:30:00 to 15:00:00. Reaction lag L = 5 s, 1 lot, horizons h ∈ {30, 60, 120, 300} s.
- **Money:** the ATM (nearest-50) CE or PE of the nearest expiry (expiry day included), real ask at t + 5 s, real bid
  at t + 5 + h, full `charges_per_unit`.
- **Model per horizon:** the 18 features above, ridge α = 1 on features standardised with the training sessions, target
  = index move from t + 5 to t + 5 + h. Trained on all sessions before the day (expanding window).
- **Cells per horizon:** the quintile of |index move over the last 30 s| × the quintile of |prediction|, with quintile
  edges from the training sessions (25 cells).
- **Evidence:** a cell's record is every out-of-sample row from earlier walk-forward days. The first walk-forward day is
  the 4th session, so the first three sessions only train.
- **Opening rule:** a cell is OPEN when its record has ≥ 200 rows from ≥ 3 days AND the one-sided 95 % lower bound
  (day-bootstrap, 2,000 resamples, seed 7) of its mean model net per unit is > 0.
- **Gate at a row:** TRADE (side = sign of the prediction) on the open cell with the highest lower bound; otherwise NO
  TRADE. After a TRADE, the next decision comes no sooner than t + 5 + h.
- **Walk-forward test days:** sessions 4–11 (30 Nov – 9 Dec 2026). Then every new recorder session from 10 Dec, by
  the same rule.

### Verdict at the end of the walk-forward (fixed now)
- **EDGE_FOUND** if the gate made ≥ 30 TRADEs and their mean net per unit > 0 with a day-bootstrap 5 % point > 0.
  This allows only a forward paper test (no app signal without the owner's yes).
- **NO_TRADE_CONFIRMED** if (fewer than 30 TRADEs, or their mean net ≤ 0) AND the NO-TRADE rows' counterfactual
  model net per unit, at h = 60 and at h = 300, has a day-bootstrap 95 % point < 0. Staying out was reliably right.
- **INCONCLUSIVE** otherwise.

Also reported: TRADE count, net and hit by horizon; the counterfactual net at each horizon for NO-TRADE rows and its
share > 0; open cells per day; expiry days against other days.

### The deliverable that follows (proposal only; no app change without the owner's yes)
A "Trade Gate" panel on the scalping page:
- NO TRADE by default, with its numbers: "accuracy needed now X %, best validated Y %; expected net per lot ₹Z";
- the live spread, charges per lot and recent movement;
- it opens only if a cell opens by the rule above. It never shows a direction it cannot back with unseen-day money.

### Isolation and run
- **Code:** `ml_pipeline/trade_gate.py`. **Tests:** `tests/test_trade_gate.py` (synthetic only).
- **Reads:** `data/flow_1s/<day>.csv.gz`, IDX / CE / PE / EQ rows only (FUT and VIX rows dropped on load).
- **Writes:** `data/trade_gate/<day>.pkl` (row tables) and `ml_pipeline/models/trade_gate/walkforward_report.json`.
- **CLI:** `walkforward` refuses 09:00–15:45 on weekdays and runs once (refuses if its report exists). `status` prints
  the report.
- SHA-256 fingerprints of `ml_pipeline/models/*` and `*/*` outside its own folder, before and after.
- **Changes nothing in:** ATC, the order-flow test, Parts X, Z, AE and AH, the recorder, the ML server, the EOD job or
  the UI. Nothing imports this module.

### Part AL — Result (9 Dec 2026, 17:58; walk-forward run once, report `ml_pipeline/models/trade_gate/walkforward_report.json`, fingerprints unchanged)
**Label by the pre-registered rule: EDGE_FOUND. Honest reading: there is no edge; the label comes from a defect in the
rule.**

**What happened.**
- 8 walk-forward days (30 Nov – 9 Dec), 28,225 rows.
- Exactly one cell opened (h = 300 s; busiest fifth of moments × strongest fifth of predictions), on exactly one day
  (3 Dec).
- It made 37 TRADEs (36 with a price; 28 PE, 9 CE): mean net +0.54 per unit, 19 wins, about ₹1,266 at 1 lot for the
  day.
- The cell closed again the next morning and stayed shut. No cell opened on the other 7 days, including both expiry
  days.

**Why the label is not evidence.**
- **The rule's defect.** The day-bootstrap 5 % point needs several days. With every trade on one day, every resample is
  the same day, so the "5 % point" equals the mean (+0.54). The rule could not see doubt; it should have required
  trades on several days.
- **Trade-level noise.** The 36 nets run from −24.2 to +15.0 (sd 8.6). Their t-statistic is 0.38: no signal.
- **The cell's own record.** This is description, from the cell's out-of-sample rows on all 8 days.
  - On 3 Dec the cell's full record was −2.24 per unit; the gated 5-minute-spaced subset made +0.54 by timing luck.
  - Over the 8 days the cell was positive on 3 of 8 days. Its pooled +1.07 comes almost entirely from 4 Dec (+6.29),
    a day the gate stayed out.
  - The same cell at 30 / 60 / 120 s was positive on 0 / 0 / 1 of 8 days.

**What is reliable — staying out.** The 25,976 NO-TRADE rows (99.9 % of decisions): taking the model's side would have
lost, per unit after real spread and charges:

| Horizon | Mean | Day-bootstrap 5–95 % | Share positive |
|---|---|---|---|
| 30 s | −1.26 | −1.39 to −1.11 | 31 % |
| 60 s | −1.14 | −1.27 to −1.00 | 37 % |
| 120 s | −1.05 | −1.28 to −0.85 | 41 % |
| 300 s | −1.26 | −1.56 to −0.96 | 43 % |

- That is about ₹65–80 lost per lot per trade avoided.
- Expiry days lose less (−0.87 per unit at 60 s, against −1.24 on other days) but still lose.

**Answers to the owner's questions (9 Dec).**
1. **What our data is missing.** Trade-by-trade aggression (the recorder sees one last trade per second among
   hundreds) and sub-second timing.
   - **That is not the bottleneck.** At 1–10 s, where the information is strongest, an ATM round trip loses even when
     the call is right (mean right-side net −1.2 to −0.2 per unit). No better data fixes that.
2. **Is genuine direction prediction possible?**
   - **Yes, but it is not tradable.** It works for seconds to about 2 minutes: 0.54–0.60 on unseen days, stable on 11 of
     11 days.
   - **The cost hurdle defeats it.** An ATM CE/PE round trip needs 0.64–0.79 at those horizons (1 lot, 5-s reaction).
3. **One untested approach.** The cost-hurdle Trade Gate (Part AL): it asks whether a call has paid out of sample
   after costs, not "UP or DOWN?".
4. **Validated on unseen days with real option P&L.** It stayed out almost everywhere, and staying out was reliably
   right. Its only trading day was luck.
5. **No forced signal.** The gate gives NO TRADE.

**What follows.**
- **No direction signal goes to the app.**
- **The deliverable is the NO-TRADE gate itself, proposed to the owner (needs a yes).** A scalping-page panel would
  show:
  - the accuracy needed right now against the best validated accuracy;
  - the expected net per lot;
  - NO TRADE.
- **Forward check (fixed now, before any forward day).** After 15:45 on recorder days, run
  `python -m ml_pipeline.trade_gate forward`. Only trades on sessions from 10 Dec count. The gate's rule is
  unchanged, and its decisions on old days are not re-judged.
  - A forward edge needs all of: ≥ 30 such trades from ≥ 5 different days; mean net > 0; a day-bootstrap 5 % point
    > 0.
  - Anything less stays NO TRADE.

## Part AM — Burst direction audit: after the live movement trigger fires, does anything we record tell UP from DOWN? (9 Dec 2026, evening; description only, no test, no new module)
**Why.** The owner (9 Dec, evening) asked:
- keep the movement detector as it is and solve only the direction part;
- when a movement is detected, say UP → ATM CE, DOWN → ATM PE, or UNCERTAIN → no signal;
- holds of 2–20 minutes, nearest ATM CE/PE only;
- every improvement must be backed by unseen-data testing.

**The detector.** The live engine's movement trigger is P1's `scalp_research.r2_trigger`: a 3-minute NIFTY move ≥ 2 ×
1-minute ATR, with EMA 9/21 agreeing, bars 09:30–15:00. It is unchanged. It fires after a burst has happened. Its
current direction is "follow the burst".

**Rule for this audit.**
- Only data already seen, or Breeze days up to 31 Aug 2026 (development), was looked at.
- **Breeze days 1 Sep – 24 Nov 2026 were not opened for this question.** They stay reserved as the untouched set for
  any candidate that survives development.
- Accuracy is the sign of the NIFTY move from the trigger bar's close over h minutes (Angel 1-minute candles).
  Triggers overlap within a burst; day-level counts are given where it matters.
- Scripts: `ml_pipeline/research/part_am_analysis/`.

**1. What follows a burst (index history, 261 sessions, 17 Nov 2025 – 9 Dec 2026, 5,578 triggers).**

| Hold | Burst continues | Mean index points in the burst's direction |
|---|---|---|
| 2 min | 0.482 | −0.05 |
| 5 min | 0.473 | −0.30 |
| 10 min | 0.480 | −0.05 |
| 20 min | 0.496 | +0.23 |

- By month, the 5-minute continuation share is 0.435–0.542.
- After the detector fires, NIFTY is close to a coin flip, with a slight lean to reversal. The detector finds that a
  move has happened, not which way the next one goes.

**2. Order-book state at the trigger (recorder, 11 sessions, 225 triggers; seen data).**
- Part AL's causal features were read at the trigger second: index, heavy-stock and option-implied moves, option and
  stock OFI, aggressor-signed option volume, forward lead, depth imbalance.
- Their sign-rule accuracy at 2 / 5 / 10 / 20 minutes was 0.44–0.58. None was above 0.53 at more than one horizon.
- Burst continuation here was 0.458 / 0.480 / 0.502 / 0.587.

**3. Option-chain state at the trigger (Breeze development, 14 May – 31 Aug 2026, 75 days, 1,345 triggers).**
- **Burst continuation:** 0.469 / 0.461 / 0.455 / 0.471.
- **Option writers' OI balance at ATM, `oi_level`** (Part AC's one input that read 0.60 on the recorder):
  - ATM ± 100 with all ten contracts present: 32 % coverage (436 triggers), 0.516 / 0.556 / 0.546 / 0.555; by month
    0.48–0.57.
  - ATM ± 50: 84 % coverage (1,126 triggers, 72 days), 0.545 / 0.518 / 0.523 / 0.511; 37 of 72 days above 0.5.
  - The ± 100 reading does not survive better coverage, so it does not go to the untouched days.
- **Other measures:**
  - OI balance at 09:30: 0.49–0.51;
  - its 15-minute change: 0.48–0.55;
  - CE − PE traded volume during the burst (3 or 15 minutes, either sign): 0.46–0.54.
- **Implied-vol response during the burst** (ATM IV change over the trigger's 3 minutes, from Breeze closes and the
  synthetic forward; 1,302 triggers):
  - when vol moved the unusual way (rose with an up-burst or fell with a down-burst), continuation at 10 min was 0.484;
  - otherwise 0.451;
  - by quintile 0.42–0.52, not monotonic.

**Finding.**
- Nothing we record — order book, option flow, option writers' OI, implied-vol response — tells the direction after a
  detected burst better than about 0.52–0.55. None of it is stable across months or days.
- No candidate survived development, so none was taken to the untouched days. Running one there would only spend
  them.
- This agrees with Parts Y, AC, AD, AF and AL on the recorder and with Part V on Breeze: these markets price
  minute-scale direction almost immediately.

**What follows.**
- **The direction component's validated answer for every detected burst is UNCERTAIN.** It must not invent UP or
  DOWN.
- **The only open unseen-data judges of direction are the forward tests already running, left untouched:**
  - Part AE (frozen LightGBM on Part AC's inputs);
  - Part AH (Day memory);
  - both from 9 Dec, with first looks around 22 Dec and early January.
- **If either passes,** its direction can be wired behind the existing detector (UP → ATM CE, DOWN → ATM PE), with entry,
  target and stop from live ATM premiums. That needs the owner's yes.
- **Proposal (needs the owner's yes):** the live P1 practice signal shows "Direction: UNCERTAIN — not validated" next
  to its follow-the-burst side, so the screen does not present a coin flip as a direction.

### Part AM — the owner's decision (9 Dec 2026, about 18:45) and what changed in the app
**The owner's decision, verbatim points:**
- Show "Direction: UNCERTAIN — NOT VALIDATED" on the P1 practice signal.
- Keep the movement detector unchanged; do not generate BUY CE / BUY PE from an unvalidated directional prediction.
- Continue Parts AE and AH under their predefined criteria.
- Keep the untouched Breeze data (1 Sep – 24 Nov 2026) reserved for independent future validation, not for tuning.
- If either model shows a genuine directional edge on unseen data, evaluate its actual ATM CE/PE profitability before
  integrating it.
- The objective remains a reliable direction method, not NO TRADE forever.

**Done** (`ml_pipeline/scalp_engine.py`, `src/app/scalping/page.tsx`, `tests/test_scalp_movement_alert.py`; ML server
restarted at 18:54, after the close).
- **Detector.** P1's trigger (`r2_trigger`, window 09:30–15:00) is unchanged. P1 now carries `direction: UNCERTAIN`.
- **On a trigger.** The engine records a movement alert: bar, burst UP or DOWN, points in 3 minutes, ATM strike. It
  opens **no paper trade** and shows **no BUY CE / BUY PE**.
- **The page.** For 5 minutes it shows "MOVEMENT DETECTED — Direction: UNCERTAIN — NOT VALIDATED". The footer shows
  "MOVEMENT ALERTS ON", the alerts today, and the earlier practice trades (54 trades, +₹611, stopped 9 Dec).
- **Alert counts** live in the ML server's memory and restart at zero after a server restart.
- **Afterwards.** A direction method may be wired behind the detector only after it passes its unseen-data test AND
  ATM CE/PE profitability after costs, with the owner's yes.

## Part AN — Pre-registration: Move start, what the recorder shows just before a big clean move begins, UP vs DOWN (9 Dec 2026, about 19:40, after the close; committed BEFORE any Part AN code is written or run; description only)
**Why.** The owner (9 Dec, evening) asked how to know the direction at the *start* of a big move, not after it. The P1
detector fires after the move: at its triggers NIFTY has already moved a median 26 points in 3 minutes (11 recorder
days), and what follows is a coin flip (Part AM). The owner approved this plan in chat ("ho kar"): find every moment in
the recorded sessions from which a big clean move followed, and look at what was different just before UP starts and
DOWN starts. It is a description of already-seen data, not a test. Anything it finds must still pass a separate,
pre-registered forward test on new days.

**Data.**
- Recorder sessions `data/flow_1s/`, 25 Nov – 9 Dec 2026 (11 sessions; all already seen). IDX, CE, PE and EQ rows only;
  no FUT, no VIX. **No Breeze data is read** (it has no order book; 1 Sep – 24 Nov 2026 stays reserved).
- Features: Part AL's rows (`ml_pipeline/trade_gate.py` `session_rows`, cache `data/trade_gate/<day>.pkl`, read-only),
  one row every 5 s. The index for the outcome: the 1-second NIFTY series from the same recorder files (last tick per
  second, forward-filled up to 10 s).

**Big clean move (the outcome).** For a row at second t with index S_t:
- **UP-start** if within (t, t + 600 s] NIFTY reaches S_t + 20 points before it touches S_t − 5.
- **DOWN-start** if it reaches S_t − 20 before it touches S_t + 5.
- Otherwise neither. (The two cannot both hold.) 20 points ≈ the P1 threshold (median 19) and ≈ the owner's example of
  an ATM premium going 122 → 134; 5 points ≈ ₹2.5 of ATM premium, a tight stop; 600 s keeps it inside the 2–20 minute
  scope.
- Rows from 09:31:00 to 15:00:00 (the 60-s inputs need the 12 rows from 09:30).
- **Episodes.** Consecutive qualifying rows of the same direction with gaps of at most 30 s form one episode. Every
  qualifying row is a usable "start" (an entry there would have worked), so all are used; each row gets weight
  1 / (rows in its episode), so every move counts once. This avoids the first-row bias found in Part AD (the first row
  of a run follows a small counter-move).

**Inputs (fixed now).**
- **Candidates (16, order book and flow):** `ofi_opt5`, `ofi_opt30`, `ofi_opt60`, `ofi_opt120`, `sv_opt5`, `sv_opt30`,
  `sv_opt60`, `sv_opt120`, `ofi_stk5`, `ofi_stk30`, `ofi_stk60`, `ofi_stk120`, `lead`, `lead_chg5`, `lead_chg60`,
  `dep_opt`.
- **Reference only (price path, never a candidate):** `idx_ret5`, `idx_ret30`, `idx_ret60`, `idx_ret120`, `stk_ret5`,
  `stk_ret30`, `stk_ret60`, `stk_ret120`.
- The 60-s versions are built from Part AL's 5-s rows: `ofi_opt60`, `sv_opt60`, `ofi_stk60` and `stk_ret60` are the
  sums of the 5-s values of the 12 rows t − 55 … t (NaN if any of those rows is missing); `idx_ret60` = S_t − S_{t−60}
  from the 1-s index; `lead_chg60` = lead_t − lead_{t−60}.
- **Centring (causal).** Every input is used as x − m, where m is the median of that input over the same session's rows
  in [t − 1,800 s, t − 5 s]; NaN if fewer than 60 such rows. The sign of the centred input is its call: > 0 → UP,
  < 0 → DOWN, 0 or NaN → no call.

**Measures.**
- **Balanced hit** of an input = the mean of (weighted share of UP-start rows it calls UP) and (weighted share of
  DOWN-start rows it calls DOWN), over rows where it makes a call. 0.5 = no information.
- **Coverage** = weighted share of start rows where it makes a call.
- **Day bootstrap:** resample the sessions with replacement, 10,000 times, seed 7; the balanced hit is recomputed each
  time. One-sided lower point at q = 0.05 / 16 = 0.003125 (16 candidates).
- **Halves:** sessions 25 Nov – 2 Dec (6) and 3 – 9 Dec (5).
- Description also reported: episode and row counts per direction and day; base rates (share of all rows that are UP-
  or DOWN-starts); each input's mean (centred) on UP-starts, DOWN-starts and on rows that are neither; the reference
  inputs' balanced hit (to show how much is a price-path echo).

**Verdict (fixed now).**
- **TOO_FEW** if there are fewer than 40 episodes in either direction.
- A candidate input is a **CANDIDATE** only if all hold: balanced hit ≥ 0.60; bootstrap lower point > 0.50; balanced
  hit > 0.50 in both halves; coverage ≥ 0.80.
- **NO_CANDIDATE** otherwise. Then this question closes for these recorded inputs; nothing goes to the app.
- **If there is a CANDIDATE:** nothing goes to the app either. The next step is a separate pre-registered forward test
  on new recorder days (from 10 Dec): a live rule with a threshold fixed from these 11 days, judged by how often the
  called direction gets +20 before −5 within 600 s against the base rate, and then by real ATM CE/PE premiums after
  charges. That needs the owner's yes. Part AL already found these inputs lose money when used at every row; a
  CANDIDATE here would only mean the information is concentrated at the start of big moves.

**Code and outputs.** `ml_pipeline/research/part_an_analysis/move_start.py` (a research script, not imported by
anything, refuses to run 09:00–15:45 on weekdays), writing `ml_pipeline/research/part_an_analysis/result.json`. One
run. No change to the app, the detector, ATC, Parts AE / AH / AL or their files.

## Part AN — result (9 Dec 2026, 19:42; `python -m ml_pipeline.research.part_an_analysis.move_start`, the single run): **NO_CANDIDATE**
**Counts.**
- 11 sessions, 38,144 rows (09:31–15:00, every 5 s).
- 420 UP-start episodes and 434 DOWN-start episodes; 7,130 UP-start rows (18.7 %) and 7,922 DOWN-start rows (20.8 %).
- Enough moves for a verdict (≥ 40 each way).

**Candidates (balanced hit; 0.5 = no information).**

| Input | Balanced hit | Lower point | Halves | Days > 0.5 |
|---|---|---|---|---|
| `lead_chg5` | 0.588 | 0.566 | 0.582 / 0.595 | 11 / 11 |
| `dep_opt` | 0.520 | 0.503 | 0.506 / 0.537 | 8 / 11 |
| `lead_chg60` | 0.518 | 0.493 | 0.510 / 0.529 | 8 / 11 |
| `ofi_opt5`, `sv_opt5`, `lead` | 0.505–0.509 | < 0.50 | — | — |
| option flow 30–120 s (`ofi_opt`, `sv_opt`) | 0.398–0.406 | — | — | 0 / 11 |
| stock flow 5–120 s (`ofi_stk`) | 0.350–0.442 | — | — | 0–1 / 9 |

- **No input passed.** `lead_chg5` is the closest: steady on every day, but 0.588 < 0.60.
- Under 0.5 means the input pointed the WRONG way before the move. The 30–120 s flows did that on every day.

**Reference: the price path.** `idx_ret30/60/120` and `stk_ret30/60/120` score 0.33–0.36. About two thirds of big clean
moves began right after NIFTY had moved the other way. The 30–120 s flows are the echo of this.

**Post-hoc description (after seeing the result, not part of the verdict; scripts `post_live_view.py`,
`post_opt_view.py`).**
- **The price path is a selection effect, not a signal.**
  - A clean start (+20 before −5) has to sit near a local low (for DOWN, a high), so the price came into it the other way.
  - Seen live at every row, it does not help. After a 60-s fall, UP-starts follow 18.0 % of the time and DOWN-starts
    21.2 %. Fading the fall does not find more UP moves.
- **`lead_chg5` is the options moving ahead of the index, and the premium already carries the move.**
  - It is the 5-s change in synthetic forward (strike + CE mid − PE mid) minus spot.
  - At the strongest 10 % of rows (|value| > 3.21), the called direction's big clean move follows 23.4–27.0 % of the
    time; the opposite one 15.6–17.9 %.
  - **Buying the ATM option in the called direction loses at every hold** (Part AL's executable nets, ask in and bid
    out, full charges):

| Hold | Index points in the call's direction | ATM net per unit | Days > 0 |
|---|---|---|---|
| 30 s | +0.38 | −₹1.42 | 0 / 11 |
| 60 s | +0.51 | −₹1.37 | 0 / 11 |
| 120 s | +0.74 | −₹1.30 | 0 / 11 |
| 300 s | +0.30 | −₹1.71 | 0 / 11 |

  - These are the sessions it was measured on (in-sample), and it still loses money. The index catches up by less than 1
    point, and the ATM premium had already moved before the signal.

**Verdict and what it means.**
- By the registered rule: **NO_CANDIDATE.** This question closes for the recorder's order-book and flow inputs.
- Nothing goes to the app, and there is no forward test.
- The recorder's public data does not show the direction at the start of a big move in a way an ATM buyer can use. What
  looks like a sign is either the shape of the move itself (a start sits at a turn) or the options already leading the
  index.
- **Still open:** the forward tests already running, left untouched: Part AE (frozen LightGBM) and Part AH (Day memory),
  first looks around 22 Dec. More recorder days accumulate every session.

## Part AO — Pre-registration: real ATM CE/PE profit check for a direction model that passes (Part AE or Part AH); runs only after a PASS (9 Dec 2026, about 20:30, after the close; committed BEFORE any look of Part AE or Part AH exists)
**Why.**
- The owner's 9 Dec decision: if a direction model shows a genuine edge on unseen data, its actual ATM CE/PE
  profitability is checked before it is integrated. The owner said yes to writing this rule now ("ho lihi").
- It is written while both tests stand at 1 of 10 counted sessions, so no look result can shape it.

**When it runs.**
- Only if Part AE or Part AH says **PASS** at a look (10 or 20 counted sessions). Otherwise Part AO never runs.
- Each passing model is checked on its own.
- Code is written only after a PASS (`ml_pipeline/profit_check.py`, synthetic tests). Any coding clarification is
  committed here before the first Part AO session is scored.
- The passing model stays frozen. Parts AE and AH keep their own looks and rules, unchanged.

**Sessions (unseen).**
- Counted recorder sessions (Part AE amendment A's 75 % rule) recorded **after the last session of the passing look**.
  No session that decided the PASS is used.
- **Evaluated once:** at the first point with at least 15 counted sessions and at least 60 trades. If 30 counted
  sessions pass with fewer than 60 trades → **TOO_FEW**.
- **No Breeze data.** Part AE needs the order book, which Breeze lacks. Part AH's rule already ran on every Breeze day
  14 May – 23 Nov 2026 in Part AI (FAIL), so Breeze is not independent for it. The reserved Breeze set stays reserved
  for new candidates.

**Signals.** Exactly the passing test's own trade points:
- **Part AE:** its pipeline view: `RV_HIGH` rows, |p − 0.5| ≥ 0.05, at least 300 s apart in a session; p > 0.5 → UP.
- **Part AH:** its calls (follow or fade), at least 300 s apart by construction.
- UP → nearest ATM CE, DOWN → nearest ATM PE. Strike = the index at the signal second rounded to 50; nearest expiry,
  expiry day included (Part Z's rule). The contract is fixed at entry.
- One open trade at a time per model. A signal while a trade is open is skipped and counted.

**The trade (what the app would show).**
- **Entry:** buy at the option's ask at **signal + 10 s** (time for a person to read the screen and click). The first
  ask > 0 within 11 s is used. No ask → the signal is skipped and counted.
- **Target:** entry premium **+ ₹20**. Exit at the bid when the bid first reaches the target.
- **Stop-loss:** entry premium **− ₹7.5**. Exit when the bid first falls to it, at the bid − ₹0.50.
- **Time stop:** exit at the bid at entry + **300 s** if neither was hit.
- An exit with no bid uses the first bid > 0 within 11 s, with a floor of ₹0.05 (Part Z's rule).
- **Charges:** Part Z's `charges_per_unit` (₹40 brokerage per lot round trip, plus STT, exchange, SEBI, GST and stamp
  duty). 1 lot = 65 units (`LOT_SIZE_NIFTY`).
- **Why these numbers:** they are Part Z's barriers (+40 / −15 index points within 300 s, the labels Parts AE and AH
  are judged on), turned into premium at an ATM delta of about 0.5. They are fixed before any Part AE or Part AH
  number is seen, and they are not tuned.

**PROFIT_PASS needs all of:**
1. at least 60 trades;
2. mean net per unit > 0, after charges;
3. the session-bootstrap one-sided **2.5 %** point of the mean net per unit > 0 (2,000 resamples of whole sessions,
   seed 7; 2.5 % because two models could be checked);
4. mean net per unit > 0 in each half of the sessions, split by date;
5. **latency check:** mean net per unit still > 0 with entry at signal + 30 s and the same exits.

Otherwise **PROFIT_FAIL** (or TOO_FEW as above).

**Reported (description only).**
- Target, stop and time-stop shares; mean and median hold; net per lot.
- Worst cumulative drawdown in ₹ per lot (trades in time order).
- By session; CE against PE.
- Entry at signal + 1 s and + 30 s.
- Part Z's index-barrier exits on the same signals.
- A random side at the same seconds.

**After.**
- **PROFIT_PASS:** a proposal to the owner. The app would show BUY CE / BUY PE with entry, target and SL from live ATM
  premiums, paper only at first. It is wired only with the owner's yes, and never as a live order.
- **PROFIT_FAIL or TOO_FEW:** no integration. The model's code moves to `ml_pipeline/retired/`, and the reason is
  written here.

**Unchanged by Part AO:** Parts AE and AH (their frozen files, rules and looks), the movement detector, ATC and the app.

## Part AP — Pre-registration: pre-burst direction, i.e. executed pressure and book events BEFORE a P1 burst; data audit plus a chronological development test (9 Dec 2026, about 21:00, after the close; committed BEFORE any Part AP code is written or run)
**Why.**
- On 9 Dec night the owner pasted a research brief and asked me to give my view, then do the next steps. The brief:
  predict the direction BEFORE the P1 burst, from the 30–120 s before it; study executed buying and selling, order-book
  event sequences, liquidity depletion and replenishment, multi-level OFI, price impact and persistence; audit whether
  our 1-second data can tell executions from cancellations and aggressive buying from selling; test on strictly
  chronological unseen data, including whether the call comes early enough for a profitable ATM CE/PE trade.
- **Overlap with Part AN (same evening):** Part AN measured level-1 OFI, option signed volume, the synthetic-forward
  lead and depth balance in the 5–120 s before 854 big clean moves (+20 before −5): NO_CANDIDATE.
- **New in Part AP:**
  - an explicit data audit;
  - **multi-level OFI** (levels 1–5), not used before;
  - **executed signed volume in the ten heavy stocks**, which Part AL had only as level-1 OFI;
  - **inferred cancellations**;
  - **persistence** of pressure;
  - anchors at the real **P1 bursts**, with the cut placed before the burst's 3-minute window.
- No P1, ATC, app or earlier model is changed. No paid data and no Breeze data (it has no order book).

### Stage 1 — data audit (description only; all 11 recorder sessions, 25 Nov – 9 Dec)
For the ten EQ stocks and the nearest-ATM CE / PE (strike = index rounded to 50, nearest expiry), on the 1-s grid:
- **A1 snapshots:** stored rows per instrument per second, and the share of seconds with a new row.
- **A2 hidden trades:** among seconds whose volume rose, the share where the volume rise > `ltq` (more than one trade
  inside the second), and the median ratio of the volume rise to `ltq`.
- **A3 aggressor side:** among seconds whose volume rose, the share where `ltp` ≥ the previous second's ask (buy),
  ≤ the previous bid (sell), or strictly between (ambiguous).
- **A4 cancellations:** among seconds where the best bid (ask) price is unchanged and its level-1 quantity fell, the
  share with no volume rise (a pure cancellation, identifiable) against a volume rise (execution and/or cancellation,
  not separable).
- **A5 time resolution:** the granularity of `exch_ts_ms`.
- **A6 price impact and persistence (description):** per session, the slope and R² of the 5-s index change on the
  5-s stock flow composite below. The autocorrelation of the 30-s stock flow at lags 30, 60 and 120 s.

### Stage 2 — pre-burst direction (development; sessions 30 Nov – 9 Dec, the 8 with book levels 2–5)
**Anchors (P1 bursts).**
- P1's `r2_trigger` on the 1-minute index candles (`scalp_research.load_index`), live window 09:30–15:00.
- A trigger joins the previous burst if it has the same side and comes within 5 bars of the previous trigger. Each
  burst counts once, at its first trigger bar i; the label is UP for CE and DOWN for PE.
- **The cut T0 = the start of the burst's 3-minute window** (the close of bar i − 3, 120 s before bar i starts).
  Everything used is from before T0, so the burst's own move is never an input.
- Burst counts are reported.

**Inputs (14, fixed now; + = bullish).** Per second, each stock's and each option's series is divided by its own mean
|value| over the previous 1,800 s (at least 300 s), then:
- **Signed executed volume:** volume rise × side. The side is +1 if `ltp` ≥ the previous ask, −1 if ≤ the previous
  bid, else the sign of the `ltp` change (0 if unchanged).
- **MLOFI:** order-flow imbalance (Cont's formula) at each of levels 1–5, summed with equal weights.
- **Cancellation imbalance:** identifiable level-1 cancellations (A4's pure case) on the ask minus on the bid.
- **Stocks:** the mean over the ten stocks. **Options:** the ATM CE minus the ATM PE at each second.
- The inputs:
  - `stk_flow`, `stk_mlofi`, `stk_cancel`, `opt_flow`, `opt_mlofi`, `opt_cancel`, each summed over 30 s and 120 s
    (12 inputs);
  - `stk_persist`, `opt_persist`: the 120-s sum of the flow divided by the sum of |5-s block sums| (2 inputs).
- Each input is centred on its own median over the same session's 5-s rows in [t − 1,800 s, t − 5 s] (at least 60
  rows), as in Part AN.

**Two predictors (fixed now).**
- **COMPOSITE** (nothing fitted): the mean of the signs of the 14 centred inputs.
- **LR:** an L2 logistic regression (C = 1, inputs standardised on the training rows). It is trained on the 5-s rows of
  EARLIER sessions only, labelled with Part AN's rule (+20 before −5 within 600 s → UP, the mirror → DOWN; other rows
  left out). Expanding walk-forward; the test sessions are the 4th to the 8th (3, 4, 7, 8, 9 Dec).

**Measures on the test sessions (3 – 9 Dec), for each predictor.**
- **G1, the anchors:**
  - the balanced hit of the predictor's sign at T0 against the burst label;
  - its day-bootstrap one-sided 2.5 % point (10,000 resamples, seed 7; 2.5 % because there are two predictors).
- **G2, the trade (live view, money first):**
  - at every 5-s row, a trade when |score| is at or above the 90th percentile of the predictor's |score| on the earlier
    sessions' rows: UP → ATM CE, DOWN → ATM PE;
  - trades at least 300 s apart in a session;
  - Part AL's executable nets: ask at t + 5 s, bid at t + 5 + h, full charges. Primary h = 300 s; h = 120 s described.
- **Timing (description):** COMPOSITE's balanced hit at T0 − 60, T0 − 30, T0, T0 + 60, T0 + 120 and T0 + 180 s (the
  trigger), to show when direction becomes knowable.
- Each input's own balanced hit at T0, on all 8 sessions (description).

**Gate (fixed now).**
- A predictor goes forward only if all hold on the test sessions:
  1. G1 balanced hit ≥ 0.58 AND its 2.5 % point > 0.50;
  2. G2: at least 30 trades and mean net per unit > 0 at h = 300 s.
- **FORWARD:** that predictor is frozen (LR trained on all 8 sessions; COMPOSITE has nothing to train). It is then
  judged only on recorder sessions from 10 Dec, under a separate pre-registration with Part AO's trade rules. That
  needs the owner's yes. Nothing goes to the app before Part AO says PROFIT_PASS.
- **NO_PREDICTIVE_VALUE:** no predictor passes. The pre-burst question closes for the data we record. Nothing goes to
  the app.
- **Honesty:** the 8 sessions have been looked at with other inputs (Parts AL, AN). These 14 inputs, the anchors and
  the gate have not.

### Code and run
- `ml_pipeline/research/part_ap_analysis/pre_burst.py`: a research script that nothing imports. It refuses 09:00–15:45
  on weekdays and a second run.
- Writes `ml_pipeline/research/part_ap_analysis/result.json`. Part AL's row cache is read for the nets, read-only.
- One run.

### Part AP — coding note (9 Dec 2026, about 21:40; committed BEFORE the run, after a dry check that computed no label, hit or net)
- **Outliers.** The normalised flows have heavy tails: block trades and large cancellations reach 100× their mean.
  The LR's standardised inputs are therefore clipped to ±5, as Part AL's model does. COMPOSITE uses signs only and is
  unaffected.
- **Option cancellations cannot be identified.** In the dry check (30 Nov, one ATM CE), a level-1 queue fall at an
  unchanged price came with a volume rise every time: 0 pure cases, 635 mixed. The option book and volume arrive
  together, about every other second. Between them, an LTP-only update arrives with an unchanged book and volume. So
  `opt_cancel30` and `opt_cancel120` come out as zero by construction. They stay in the list as registered (a zero
  sign in COMPOSITE; a constant column in LR, standardised to 0). The audit reports this as A4.
- **Recording gaps.** Volume that piles up over a recording gap longer than 10 s (for example the commute gap) is not
  counted as one second's flow.

## Part AP — result (9 Dec 2026, 20:50; `python -m ml_pipeline.research.part_ap_analysis.pre_burst`, the single run): **NO_PREDICTIVE_VALUE**
### Stage 1 — what our data can and cannot see (11 sessions; stock rows exist from 27 Nov)
| Check | 10 stocks | ATM CE / PE |
|---|---|---|
| A1 rows per instrument per second | at most 1 | at most 1 |
| Seconds with a new row | 0.72 | 0.98 |
| A2 traded seconds holding more than one trade | **0.88** | **≈ 1.00** |
| A2 median volume rise ÷ last trade size | 11.6 | 224 |
| A3 last trade at or above the previous ask (buy) | 0.44 | 0.43 |
| A3 at or below the previous bid (sell) | 0.46 | 0.41 |
| A3 strictly inside (side unknown) | 0.10 | 0.15 |
| A4 level-1 queue falls identifiable as pure cancellations | **0.03** | **0.00** |

- **A5:** exchange timestamps have whole-second resolution (100 %).
- **The answer to the audit question.**
  - The 1-second snapshots do hide what happens inside the second. A second usually holds many trades (about 12 in a
    stock, about 220 lot-sized trades in an ATM option), and only the last one's side and size are visible.
  - Executions cannot be told from cancellations, except in 3 % of stock queue falls and in no option queue falls.
  - The option book and volume arrive about every other second, and LTP-only updates arrive between them.
  - The aggressor side is known only for the last trade in a second, and is ambiguous in 10–15 % of seconds.
  - Event sequences (add, cancel, trade, in order) are not available from this feed at all. They would need a
    tick-by-tick order feed, which would be a paid data source.
- **A6, price impact and persistence.**
  - The 5-s index change on the 5-s stock flow: R² 0.006–0.114 by session.
  - The 30-s stock flow's autocorrelation is −0.23 to +0.15 at a 30-s lag, and about 0 at 60–120 s. Directional
    pressure does not persist beyond about 30 s.

### Stage 2 — pre-burst direction (8 sessions, 30 Nov – 9 Dec; 102 P1 bursts: 52 UP, 50 DOWN; test 3 – 9 Dec: 67)
| Predictor | G1 balanced hit at T0 (2.5 % point) | G2 trades | Mean net per unit, h = 300 s / 120 s | Days > 0 | Gate |
|---|---|---|---|---|---|
| LR (walk-forward) | 0.493 (0.348) | 153 | −₹1.39 / −₹0.97 | 0 / 5 | fail |
| COMPOSITE | 0.410 (0.301) | 232 | −₹2.73 / −₹1.54 | 0 / 5 | fail |

**When direction becomes knowable (COMPOSITE's balanced hit, all 8 sessions):**

| Time from T0 | −60 s | −30 s | 0 (burst window starts) | +60 s | +120 s | +180 s (P1 trigger) |
|---|---|---|---|---|---|---|
| Balanced hit | 0.38 | 0.31 | 0.38 | 0.67 | 0.95 | 0.94 |

- **Inputs at T0, alone (description):**
  - executed flow, MLOFI and persistence: 0.32–0.43, i.e. pointing the wrong way;
  - stock cancellation imbalance: 0.54 (30 s) and 0.57 (120 s). With about 100 bursts and 12 inputs looked at, this
    is within chance. It is not a finding.

**Reading.**
- Before a burst, the pressure we can see points to the small counter-move that precedes it (Part AN's selection
  effect), not to the burst.
- The inputs agree with the burst only once it is under way (0.67 one minute in, 0.95 two minutes in). By then it is
  the burst itself, which P1 already detects.
- Trading the strongest pre-burst signals lost ₹1.39–2.73 per unit, on every test day.
- **The verdict by the registered gate: NO_PREDICTIVE_VALUE.** The pre-burst question closes for the data we record.
  Nothing goes to the app, and there is no forward test.
- **What could change this:** only a different data source that shows orders before they trade, i.e. a tick-by-tick
  order feed. It is paid and needs the owner's permission, and nothing here shows it would help.

## Part AQ — Pre-registration: early confirmation entry, i.e. enter 1 or 2 minutes into a move instead of before it or after P1 (10 Dec 2026, about 01:30, market closed; committed BEFORE any Part AQ code is written or run)
**Why.**
- On 9 Dec night the owner pasted a second brief. It read Part AP's timing row (0.67 at +60 s, 0.95 at +120 s) as
  "direction becomes reliable shortly after a move starts". It asks whether entering after 1 or 2 minutes of
  confirmation still leaves a profitable ATM CE/PE move, with holds of 2–20 minutes, real prices and all charges,
  point-in-time signals only, and unseen sessions for validation.
- I told the owner first:
  - Part AP's 0.67 / 0.95 measured agreement with the burst's OWN 3-minute move, for moves already known to become
    bursts. That is not a forecast.
  - Part AM already measured entry after P1's 3-minute confirmation: continuation 0.47–0.50 over 2–20 min.
  - The 1- and 2-minute entries cannot be judged with hindsight bursts. In real time they are plain 1- or 2-minute
    moves, most of which never become bursts.
- The owner first said close it, then asked for the check. It is description plus a fixed gate. Nothing changes in P1,
  ATC, the app or any running test. No paid data.

### Signals (point-in-time; Angel 1-minute NIFTY candles, `scalp_research.load_index`)
- Bar i (timestamp = bar start) is known at its close, T = bar start + 60 s.
- **Cells (7, fixed now):** |c[i] − c[i − k]| ≥ m × ATR14[i], with EMA 9/21 agreeing with the move's sign (P1's rule,
  with k and m changed):
  - k = 1 (one minute of confirmation): m = 1.0, 1.5, 2.0;
  - k = 2 (two minutes): m = 1.0, 1.5, 2.0;
  - **P1 itself** (k = 3, m = 2.0) as the reference.
- Bars 09:30–14:40, so every 20-minute hold ends by about 15:01.
- **Fresh events only:** a trigger counts if the same cell did not trigger (either side) in bars i − 5 … i − 1.
- Side: UP → ATM CE, DOWN → ATM PE.

### Index measures (questions 1 and 2; description)
- Splits: **development** = index sessions up to 31 Aug 2026; **validation** = 1 Sep – 9 Dec 2026.
- Per cell and split: events per day; the continuation share and mean / median points in the signal's direction from
  c[i] at 2, 5, 10 and 20 minutes; the median favourable and adverse excursion over the next 20 bars (bar highs and
  lows).
- **Look-ahead illustration (development, k = 1 and k = 2 at m = 1.0):** the same measures split by whether a P1
  trigger on the same side follows in the next two bars ("became a burst"). This split uses the future and only shows
  where Part AP's 0.67 came from. It is never a signal.

### Option P&L (questions 3, 4, 5 and 6)
- **Development:** ICICI Breeze 1-s bars, days 14 May – 31 Aug 2026 (book = bar close ∓ ₹0.15, as in Part AI; FUT
  files never read). **Breeze 1 Sep – 24 Nov 2026 is NOT read** (reserved by the owner's 9 Dec decision).
- **Validation:** recorder sessions 25 Nov – 9 Dec 2026, real best bid / ask (`outcome_ledger.read_session`; FUT, EQ
  and VIX rows dropped).
- **Contract:** nearest weekly expiry (expiry day included); strike = c[i] rounded to 50.
- **Entry:** the ask at T + 5 s. No ask → no trade (counted).
- **Exits (fixed now):**
  - **H2, H5, H10, H20:** sell at the first bid > 0 within 10 s from T + 5 s + h minutes (Part Z's fill).
  - **FLEX:** Part AO's exits with a 20-minute time stop. Target: bid ≥ entry + ₹20 → sell at the next second's bid.
    Stop: bid ≤ entry − ₹7.5 → the next second's bid − ₹0.50. Otherwise the time stop.
  - **BEST (upper bound, not tradable):** the highest bid from 2 to 20 minutes after entry. It answers "how much
    premium was there to catch with a perfect exit".
- **Net per unit** = exit − entry − Part Z's `charges_per_unit` (1 lot, 65 units). Events may overlap; the bootstrap
  resamples days.
- Per cell × exit: trades, mean and median net, win share, mean net per day, by half.
- Question 5 is the comparison of k = 1, k = 2 and P1 (k = 3).

### Gate (fixed now; Breeze development)
- 7 cells × 5 tradable exits (H2, H5, H10, H20, FLEX) = 35 combinations.
- **CANDIDATE** if a combination has all of:
  1. at least 100 trades;
  2. mean net per unit > 0;
  3. its one-sided 0.07 % day-bootstrap point > 0 (2.5 % / 35; 20,000 resamples, seed 7);
  4. mean net > 0 in both chronological halves of the days.
- **If CANDIDATE:** its validation numbers are reported (index 1 Sep – 9 Dec; recorder options). Nothing goes to the
  app. Any next step (reserved Breeze days or a forward test) needs the owner's yes and its own pre-registration.
- **NO_EDGE:** no combination passes. Early-confirmation entry closes for the data we have.
- **Honesty:** the index days were used by Part AM for P1 continuation, and the Breeze development days by Parts AM,
  AI and AJ. The k = 1 / k = 2 cells, these exits and the option nets on them have not been looked at.

### Code and run
- `ml_pipeline/research/part_aq_analysis/early_confirm.py`: a research script that nothing imports. It refuses
  09:00–15:45 on weekdays and a second run.
- Writes `ml_pipeline/research/part_aq_analysis/result.json`. One run.

### Part AQ — coding note (10 Dec 2026, about 01:40; committed BEFORE the run, after a dry check that computed no outcome, hit or net)
- **Dry check (counts only).** Index days: 194 development (17 Nov 2025 – 31 Aug 2026) and 67 validation
  (1 Sep – 9 Dec 2026). Breeze development: 75 days (14 May – 31 Aug). Recorder: 11 sessions.

| Cell | Events, development / validation | Breeze trades with an entry ask | Recorder: entry / no entry |
|---|---|---|---|
| k1_m1.0 | 3,109 / 1,047 | 1,096 | 170 / 22 |
| k1_m1.5 | 1,117 / 336 | 343 | 57 / 4 |
| k1_m2.0 | 347 / 88 | 110 | 20 / 1 |
| k2_m1.0 | 4,004 / 1,403 | 1,508 | 209 / 25 |
| k2_m1.5 | 2,749 / 894 | 938 | 150 / 17 |
| k2_m2.0 | 1,345 / 405 | 418 | 73 / 9 |
| P1 | 2,177 / 729 | 720 | 122 / 15 |

- **Breeze strikes.** Every event found its ATM contract. The Breeze download planned its strikes along each day's
  path, so the strike at any moment is always there. The strike itself is chosen point-in-time (c[i] rounded to 50),
  so this coverage adds no selection.
- **Recorder "no entry"** comes from the recording gaps (30 Nov and 3 Dec started late; the daily commute gap).
- **Fresh rule.** A trigger just before 09:30 also blocks the next five bars, as written ("bars i − 5 … i − 1").
- **FLEX fills.** A target or stop seen at second s is filled at s + 1 (Part Z's 1-s reaction), with Part Z's 10-s
  search for a bid.
- **P1 cell = the live trigger.** The script asserts that k = 3, m = 2.0 gives exactly `r2_trigger` on a full day.
- No change to the registered cells, exits, splits or gate.

## Part AQ — result (10 Dec 2026, 01:25; `python -m ml_pipeline.research.part_aq_analysis.early_confirm`, the single run): **NO_EDGE**
(The pre-registration was committed at 01:21 and the code and coding note at 01:24; the "about 01:30 / 01:40" in
their headings were estimates.)

### Questions 1 and 2 — the index after confirmation (continuation share / mean points in the signal's direction)
| Cell | Split | Events / day | Move at entry (median pts) | 2 min | 5 min | 10 min | 20 min | Median best / worst excursion in 20 min |
|---|---|---|---|---|---|---|---|---|
| k1_m1.0 | dev | 16.0 | 11.2 | 0.497 / +0.26 | 0.493 / +0.36 | 0.480 / −0.04 | 0.490 / −0.24 | 17.2 / 17.2 |
| k1_m1.0 | val | 15.6 | 12.1 | 0.479 / +0.08 | 0.506 / +0.84 | 0.539 / +1.48 | 0.539 / +3.34 | 20.8 / 16.8 |
| k1_m1.5 | dev | 5.8 | 16.0 | 0.500 / +0.13 | 0.480 / +0.12 | 0.474 / −0.11 | 0.491 / −0.47 | 18.1 / 18.8 |
| k1_m2.0 | dev | 1.8 | 21.5 | 0.470 / +0.20 | 0.470 / +0.02 | 0.473 / +0.53 | 0.478 / +1.26 | 19.2 / 20.3 |
| k2_m1.0 | dev | 20.6 | 11.8 | 0.495 / +0.16 | 0.488 / +0.04 | 0.476 / −0.29 | 0.486 / −0.21 | 16.4 / 17.1 |
| k2_m1.0 | val | 20.9 | 12.5 | 0.498 / +0.24 | 0.507 / +0.73 | 0.523 / +1.40 | 0.531 / +2.72 | 19.1 / 16.6 |
| k2_m1.5 | dev | 14.2 | 16.1 | 0.489 / −0.12 | 0.478 / −0.28 | 0.473 / −0.74 | 0.487 / −0.73 | 16.9 / 18.0 |
| k2_m2.0 | dev | 6.9 | 21.0 | 0.459 / −0.14 | 0.473 / −0.27 | 0.468 / −0.29 | 0.491 / −0.08 | 17.1 / 19.2 |
| P1 | dev | 11.2 | 20.5 | 0.492 / −0.03 | 0.474 / −0.38 | 0.463 / −0.87 | 0.494 / −0.42 | 17.0 / 18.0 |
| P1 | val | 10.9 | 23.1 | 0.455 / −0.85 | 0.465 / −0.35 | 0.540 / +1.47 | 0.539 / +3.15 | 20.0 / 17.5 |

- Development (194 days): 0.46–0.50 for every cell and hold. After 1, 2 or 3 minutes of confirmation, NIFTY's next
  2–20 minutes are a coin flip. The move left in the signal's direction is about as large as the move against it.
- Validation (67 days, Sep – Dec 2026): 0.44–0.51 at 2–5 minutes and mostly 0.52–0.55 at 10–20 minutes (all val cells:
  0.49–0.55). This later period leaned to continuation at 10–20 minutes. Part AM found the same swing by month
  (0.435–0.542), and Part AK found that such swings are not predictable from earlier days.
- **Look-ahead illustration (development; uses the future, never a signal).** Of the 1-minute triggers (k1_m1.0), 40 %
  became P1 bursts. Those continued 0.80 at 2 minutes (+7.4 points); the other 60 % continued 0.30 (−4.4 points). For
  k2_m1.0: 32 %, 0.81 against 0.35. This is where Part AP's 0.67 / 0.95 came from. In real time the two groups look
  the same at entry, and together they give 0.50.

### Questions 3–6 — ATM CE/PE, net per unit after spread, slippage and all charges (Breeze development, 75 days; the gate)
Median entry ask ₹134–143.

| Cell | Trades | H2 | H5 | H10 | H20 | FLEX | BEST (perfect exit, not tradable) |
|---|---|---|---|---|---|---|---|
| k1_m1.0 | 1,096 | −1.46 | −1.40 | −1.83 | −1.57 | −2.16 | +9.27 |
| k1_m1.5 | 343 | −1.46 | −1.43 | −1.64 | −0.72 | −2.74 | +10.99 |
| k1_m2.0 | 110 | −1.70 | −3.47 | −2.63 | +0.10 | −3.45 | +12.34 |
| k2_m1.0 | 1,508 | −1.51 | −1.46 | −1.73 | −1.58 | −1.98 | +8.55 |
| k2_m1.5 | 938 | −1.46 | −1.14 | −1.55 | −1.25 | −1.86 | +9.69 |
| k2_m2.0 | 418 | −1.52 | −1.56 | −1.87 | −1.30 | −2.59 | +10.46 |
| P1 | 720 | −1.59 | −1.57 | −1.78 | −1.24 | −2.00 | +9.82 |

- **Gate: 0 of 35 combinations pass.** 34 have a negative mean. The one positive (k1_m2.0 H20, +₹0.10, 110 trades)
  has halves +3.36 / −3.29 and a 0.07 % point of −6.66.
- Days positive: 6–29 of the days with trades (75; 56 for k1_m2.0) for every tradable exit.
- FLEX hit its −₹7.5 stop on 54–74 % of trades and its +₹20 target on 11–16 %.
- **BEST shows the premium is there (+₹8.5–12.3 a unit on average, positive on 77–80 % of trades) but only with a perfect,
  hindsight exit.** Every fixed or rule-based exit gives it back.
- **Question 5:** entering after 1 minute, 2 minutes or 3 minutes (P1) makes no difference: all about −₹1.2 to −1.8
  per unit at 2–20 minutes. Waiting longer does not buy accuracy; entering earlier does not buy more move.

**Recorder validation (11 sessions, 25 Nov – 9 Dec, real bid/ask; description).**
- Mostly negative: H2 −0.11 to −2.42, H5 −0.17 to −9.29, H10 −1.39 to −4.03, FLEX −0.22 to −6.61 per unit.
- k1_m1.0 H20 +₹1.75 (159 trades, 7/11 days), k2_m1.5 H20 +₹0.87 (140, 7/11 days) and k2_m1.0 H20 +₹0.35 reflect the same late-2026
  10–20-minute lean as the index validation. Development says −₹1.57 and −₹1.25 for the same combinations over 75
  days, so this is the regime of the month, not a rule.

**Verdict: NO_EDGE.** Early confirmation does not tell where NIFTY goes next. It only tells that a move has already
happened, and a real-time trigger cannot know which moves will continue. After 1, 2 or 3 minutes of confirmation, the
ATM CE/PE trade loses ₹1.2–1.8 per unit (about ₹80–120 per lot) at every hold from 2 to 20 minutes. Nothing goes to the
app; no forward test. P1, ATC and the running tests are unchanged.

## Part AR — Pre-registration: the "real start" model, i.e. catch a move in its first seconds and tell real starts from false starts (10 Dec 2026, about 01:45, market closed; committed BEFORE any Part AR code is written or any data is read for it)
**Why.**
- The owner (10 Dec, night): a model that recognises a move only after it has happened is useless, because anyone can
  see that. "Give 100 %" and build a model that catches the move early, with its direction.
- What is already known:
  - **Before** the move: Parts AN and AP found nothing in the recorded book or flow (direction 0.41–0.59, losing).
  - **After 1–3 minutes** (Part AQ): 40 % of 1-minute starts become real bursts and continue (0.80); 60 % are false
    starts that reverse (0.30). Together, a coin flip.
- So the one open question is this: **in the first seconds of a move, can a model tell a real start from a false
  one?** If it can, the trade is entered early, while most of the move is still ahead.
- Breeze has 1-second option prices and volumes for 132 days, so the model can learn from about 4 months and be
  judged once on about 3 untouched months. No paid data, no futures, no change to P1, ATC, the app or any running
  test.

### Data roles (fixed now)
- **Development:** Breeze days 14 May – 31 Aug 2026 (75 usable days). The path is the synthetic forward F from the
  Part AI cache (`data/history_bench/<day>.pkl`, development days only). ATM CE/PE prices and volumes come from the
  Breeze 1-s files. Angel 1-minute candles give ATR, EMAs and the previous day's levels; India VIX daily closes come
  from the DB.
- **Validation (one time):** the reserved Breeze days, 1 Sep – 24 Nov 2026. They are opened only after the model is
  frozen and committed, and only if the development go-condition below holds. This is the "independent future
  validation" the owner reserved them for on 9 Dec. They are never used for tuning.
- **Forward:** recorder sessions after a validation PASS, under a separate pre-registration and only with the owner's
  yes.

### Trigger: a "start" (point-in-time, every second 09:25:00 – 14:40:00)
- **Up start at second t:** F(t) − min F[t − 60 s, t] ≥ 1.0 × ATR14, AND F(t) ≥ max F[t − 60 s, t − 1 s]
  (a new high of the window). Down start: the mirror.
- ATR14 = the mean 1-minute high − low over the last 14 completed Angel bars.
- **Fresh only:** no start (either side) in the previous 300 s.
- The trigger is fixed. Development does not tune it.

### Trade and label (fixed now)
- **Contract:** up → ATM CE, down → ATM PE; strike = F(t) rounded to 50; nearest weekly expiry. Book = bar close
  ∓ ₹0.15, as in Part AI. Contract missing → no trade (counted).
- **Entry:** the ask at t + 2 s.
- **Exit:** on F, measured from F(t + 2 s). Target +12 points in the trade's direction; stop −8 points; time stop 600 s.
  Fill at the first bid > 0 in s … s + 10, where s = the barrier second + 1 (stop: bid − ₹0.50). Part Z's
  `charges_per_unit`, 1 lot (65 units).
- **Label:** y = 1 (real start) if the target comes first, else 0. **Money:** the net per unit.

### Inputs (21, fixed now; development may drop inputs, never add)
Signed so that + means "with the move". s = the move's start (the second of the 60-s extreme).
- **The move itself:**
  - `mv_atr`: the move's size / ATR;
  - `mv_secs`: t − s;
  - `accel`: the move over the last 10 s / the whole move;
  - `pullback`: the largest retrace inside the move / the move's size.
- **Breakout context** (in ATR):
  - `brk_day`: F(t) beyond the day's extreme before s;
  - `brk_or`: beyond the 09:15–09:30 opening range;
  - `brk_prev`: beyond the previous session's high (up) or low (down);
  - `round_ahead`: points to the next 100-level ahead.
- **Regime:**
  - `squeeze`: rv of 1-s F returns over [s − 300, s] / rv over [s − 1,800, s];
  - `atr_rel`: ATR14 / the day's median ATR14 so far;
  - `range_rel`: the day's range so far / ATR;
  - `vix`: the previous day's India VIX close.
- **Trend alignment:**
  - `day_align`: (F(t) − F at 09:15:30) / ATR;
  - `trend15`: (F(s) − F(s − 900)) / ATR;
  - `ema_align`: +1 if Angel EMA 9 vs 21 (last completed bar) agrees with the move, else −1.
- **Option participation:**
  - `vol_surge`: ATM CE + PE volume in the last 60 s / the mean 60-s volume over the last 1,800 s;
  - `dir_vol`: the move-side option's share of ATM volume in the last 60 s, minus the same share over the last
    1,800 s;
  - `straddle_chg`: the change of the ATM straddle (C + P at the trade's strike) over [s, t] / the move's size.
- **Time:**
  - `tod`: minutes since 09:15;
  - `dte`: calendar days to expiry.
- **Day memory:** `day_fizzle` = (false starts + 1) / (resolved starts + 2) among today's earlier starts whose label
  was already known at t.

### Development (Breeze 14 May – 31 Aug only)
- **Monthly walk-forward:** train on all earlier months, predict the next. May trains only; June, July and August
  are predicted out-of-sample.
- **Models:**
  - logistic regression (L2, C = 1, standardised inputs clipped to ±5);
  - LightGBM (200 trees, learning rate 0.03, 7 leaves, min_child_samples 50, subsample 0.8, colsample 0.8,
    reg_lambda 5, seed 7).
- **Trade rule:** trade when p ≥ the q-quantile of the model's training-set predictions, q ∈ {0.5, 0.7, 0.8, 0.9}.
- That is 8 variants (plus any input drops). Every variant tried is listed in the result.
- **Baseline:** take every start.
- **Go-condition, needed before the reserved days are opened.** The chosen variant, on the out-of-sample June–August
  predictions, must have all of:
  - ≥ 100 trades;
  - mean net per unit > 0;
  - mean net > 0 in each of June, July and August;
  - mean net above the all-starts baseline.
- If no variant meets the go-condition: **NO_GO.** The reserved days stay untouched, and the "real start" question
  closes.

### Freeze, then validation (one run)
- The chosen variant is refit on all 75 development days. The model, threshold, input list and its sha are committed
  BEFORE the reserved days are read.
- **PASS** needs all, on the reserved days:
  1. ≥ 60 trades;
  2. mean net per unit > 0;
  3. one-sided 2.5 % day-bootstrap point > 0 (10,000 resamples, seed 7);
  4. both chronological halves > 0;
  5. mean net above the all-starts baseline on the same days.
- **PASS** → a forward shadow on recorder sessions (its own pre-registration, the owner's yes) and Part AO's
  profit check. Nothing goes to the app before that.
- **FAIL** → the model is retired, and the "real start" question closes.
- **Honesty:** the development days were used by Parts AM, AI, AJ and AQ, though never with this trigger, label or
  these inputs. That is why the reserved days are the judge.

### Code
- `ml_pipeline/research/part_ar_analysis/real_start.py`: research only, imported by nothing. It refuses 09:00–15:45
  on weekdays.
- Development writes `dev_result.json`. The frozen model goes to `ml_pipeline/research/part_ar_analysis/frozen/`.
  Validation writes `validation_result.json` and refuses a second run.

### Part AR — coding note (10 Dec 2026, about 01:45; committed BEFORE the development run; only start counts and the inputs of 5 starts were looked at, no label or net)
- **Start counts** (the registered trigger, unchanged): 8.7 fresh starts a day on the development days (May 4.2, June
  6.3, July 9.9, August 12.3; the median 1-minute ATR fell from 9.3 to 6.3 points over these months).
- **Freshness** uses the raw start condition at any second, on either side and also outside 09:25–14:40. A move that
  keeps making new extremes is one start; the next start needs 300 s without the condition.
- **Opening range** for starts with s before 09:30: the range from 09:15 to s.
- **Levels on spot.** F is a forward and sits above spot by the carry. `brk_prev` and `round_ahead` use spot =
  F(t) − basis, where basis = the median, over the last 15 completed minutes, of F at the minute's end minus the
  Angel close.
- **Volumes.** Breeze bar volume is placed at d + 1 s, like the price. Breeze reports volume about every other second,
  so only the 60-s and 1,800-s sums are used.
- **`trend15`** starts from the first second with a path when s − 900 is before it (09:15:00 is often empty).
- **Choosing a variant.** Among the variants meeting the go-condition, the one with the highest out-of-sample mean net
  is chosen. No input drops will be tried: all 21 inputs stay.
- **The reserved days' history.** Parts AI, AJ and AK read Breeze days up to 23 Nov with other rules, before the
  9 Dec reservation. Since the reservation, nothing has read them. This model's trigger, label and inputs have never
  been computed on them.

## Part AR — development result (10 Dec 2026, 01:39; `python -m ml_pipeline.research.part_ar_analysis.real_start dev`): **NO_GO**
**Starts and labels (75 development days).**
- 655 starts, 8.7 a day. 627 had the ATM contract at entry (28 strikes were not in the Breeze download).
- **Only 26 % were real starts** (+12 before −8): 173 reached the target, 340 hit the stop and 142 timed out.
- Nets per unit: target +₹5.03, stop −₹6.09, time stop −₹0.59. To break even, about half of the trades would need to
  be real starts.

**Walk-forward, out of sample (June – August).**

| Variant | Trades | Real-start share | Mean net per unit | June / July / August | Days > 0 |
|---|---|---|---|---|---|
| Take every start (baseline) | 581 | 0.267 | −1.89 | −2.29 / −2.26 / −1.34 | 7 / 62 |
| LR q 0.5 | 278 | 0.306 | −1.64 | −2.12 / −1.85 / −0.78 | 17 / 58 |
| LR q 0.7 | 192 | 0.307 | −1.72 | −2.19 / −1.79 / −0.61 | 16 / 53 |
| LR q 0.8 | 134 | 0.321 | −1.56 | −2.06 / −0.67 / −1.89 | 15 / 46 |
| LR q 0.9 | 86 | 0.314 | −1.67 | −1.97 / −1.19 / −1.73 | 12 / 35 |
| LGB q 0.5 | 327 | 0.272 | −1.93 | −2.29 / −1.56 / −1.83 | 13 / 60 |
| LGB q 0.7 | 233 | 0.275 | −2.07 | −2.29 / −1.23 / −2.40 | 15 / 57 |
| LGB q 0.8 | 191 | 0.304 | −2.01 | −2.29 / −1.59 / −1.15 | 16 / 51 |
| LGB q 0.9 | 149 | 0.289 | −2.48 | −2.29 / −3.13 / −6.88 | 6 / 38 |

- Out-of-sample AUC: LR 0.54 (by month 0.48 / 0.55 / 0.56); LGB 0.51.
- In June, LightGBM trained on May alone (about 80 starts) could not split, so it took every start.
- **Single inputs (all development days, description):** none is far from 0.5. The strongest are `range_rel` 0.43
  (on days that have already moved a lot, starts fail more often), `squeeze` 0.43, `brk_day` 0.55, `dte` 0.55 and
  `vix` 0.55.

**Verdict: NO_GO.** No variant is positive in any month. The best model raises the real-start share from 0.27 to about
0.31, and break-even needs about 0.5.
- The reserved Breeze days (1 Sep – 24 Nov) stay untouched; there is no freeze and no validation run.
- The "real start" question closes for the data we have.
- Nothing goes to the app. P1, ATC and the running tests are unchanged.
- The start table is kept at `data/research_part_ar/events_dev.pkl` (not committed).

## P2 practice signals on the scalping page — the owner's decision (10 Dec 2026, about 02:00)
**The owner, verbatim:** "tu mala dashboard vati udys cha market sathi paper trading sathi signal anun de fakt baas"
(bring me signals on the dashboard for tomorrow's market, for paper trading, that's all). This replaces, for paper
practice only, the 9 Dec point "do not generate BUY CE / BUY PE from an unvalidated directional prediction".

**What was added** (`ml_pipeline/scalp_engine.py` PRACTICE "P2", `p2_step`; `ml_pipeline/api_server.py` scalp loop;
`src/app/scalping/page.tsx`; `tests/test_scalp_day_memory_signal.py`):
- **Rule:** Part AH's Day memory, imported unchanged from `day_memory.py` (`day_events`). The live index LTP goes on
  the 1-s grid, forward-filled at most 10 s as in Part Z's reader. A call is acted on only within 10 s of its push.
  The test checks that the live calls equal Part AH's calls on the same path, and that future values are never used.
- **Paper trade:** ATM CE (up) / PE (down) at the live ask, 1 lot. Exits are Part AO's: target +₹20, stop −₹7.5,
  time exit 5 minutes, forced exit 15:20. Window 09:20–15:00, at most 10 a day, one open P2 trade at a time.
- **Labels:** "P2 Day memory practice signal — NOT VALIDATED", with the reason for each call (follow or fade, and
  today's earlier pushes) and its own results line. P1 stays a movement alert without a direction.
- **Why this rule:** it is the only direction rule that is already under a fair forward test (Part AH). Its live paper
  trades are separate from that test and do not change it. Its record so far: on 132 Breeze days it lost ₹1.26 per
  unit, against ₹1.31 for a random side (Part AI). The first forward verdict comes about 22 Dec.
- `tests/test_day_memory.py`'s isolation check now lists `scalp_engine.py` as a read-only importer, like
  `history_bench.py` (Part AI). Part AH's rule, scoring, data and reports are untouched.
- Paper only. The app never places a broker order.

## Part AS — Pre-registration: next 3-minute / 5-minute candle SIZE (range) forecast, with direction shown as not forecast (10 Dec 2026, 02:21 by the commit, market closed; committed BEFORE any Part AS code is written or run)
**The owner's question (10 Dec):** "aplyala pudchi 5 min chi candle kivha 3 min chi candle konti ani kashi bannar aahe
te bhetel ka". The answer given: the SIZE of the next candle is partly predictable (volatility clusters; Part M,
Part X, rv300), its colour is not (Parts M, AB, AL, AM, AQ). The owner said yes to building a size panel, after it is
checked on past data. This part checks it.

**Question:** at the open of each clock-aligned 3-minute and 5-minute NIFTY candle, can a simple causal forecast say
how big (high − low, in index points) that candle will be, better than the time-of-day typical size, with an honest
band?

**Data.**
- Development: Breeze days 14 May – 31 Aug 2026, the synthetic forward `F` from the `history_bench` cache
  (median of K + C − P, 1-s grid). No FUT, no VIX.
- Validation (one time): the recorder days 25 Nov – 9 Dec 2026, index LTP rows (`kind == IDX`) on the 1-s grid,
  forward-filled at most 10 s. This is the live input the panel will use.
- **The reserved Breeze days, 1 Sep – 24 Nov 2026, are NOT read.**

**Candles.**
- Clock-aligned from 09:15:00: 125 three-minute and 75 five-minute candles a day.
- Range = max − min of the 1-s series inside the candle. A candle counts only if at least 80 % of its seconds are
  finite.
- Forecasts are made for candles that open from 09:30 to the last candle of the day, using only seconds before the
  candle's open.

**Inputs (log scale), all causal.**
- `r_last`: log of the mean range of the last 3 complete candles of the same size today.
- `r_day`: log of the mean range of all complete candles of that size today.
- `tod`: log of the median range of that candle slot (clock time) over the training days.

**Forecasts.**
- Baseline: `tod` alone (the typical size at that time of day).
- Model A: `r_last` plus a fitted constant.
- **Model B (the panel model):** ordinary least squares, log range ~ `r_last` + `r_day` + `tod`.
- Band: the 20th and 80th percentiles of the training residuals (log actual − log forecast), so the band should hold
  about 60 % of candles.

**Development test.** Monthly walk-forward. Each test month (June, July, August) is forecast by a model fitted only
on the development days before it; May is used only for training.

**Measures** (on June–August out-of-sample, pooled, per candle size):
- Spearman ρ between forecast and actual range.
- Band coverage (share of actual ranges inside the band).
- Skill = 1 − MAE(log, model) / MAE(log, baseline).
- Description: actual mean range in the top third of forecasts divided by the bottom third; share of green candles
  (close > open), which is expected near 50 % and is not modelled.

**Go-condition, for Model B, for 3-minute and 5-minute separately:**
- ρ ≥ 0.40;
- band coverage between 50 % and 70 %;
- skill ≥ 10 % pooled, and skill > 0 in each of June, July and August.

**Freeze, then validation (one time).**
- If the go-condition holds, Model B is refitted on all development days. Its coefficients, `tod` table and band are
  frozen in `ml_pipeline/models/candle_range_model.json` and committed before the validation run.
- Validation on the recorder days uses the same three tests except the per-month one: ρ ≥ 0.40, coverage 50–70 %,
  skill ≥ 10 %. The recorder index LTP and the Breeze synthetic forward are close but not identical series, so a
  scale mismatch would show up here as a coverage failure and is not corrected afterwards.

**Outcome.**
- **PASS (development and validation, per candle size):** a panel on `/scalping` shows, for the candle in progress,
  the size band made at its open ("about 12–25 points"), a label active / normal / quiet (forecast ÷ `tod` ≥ 1.25,
  ≤ 0.80, else normal), and the fixed line "Direction: not forecast, about 50/50 (Parts M, AB, AL, AQ)". It gives no
  BUY signal and changes no trade. Each day's forecasts and actual ranges are written to `data/candle_range/` for a
  forward check.
- **Fail at either stage:** NO_GO, nothing goes to the app, and the result is written here.
- P1, P2, ATC and the running forward tests (Part AE, Part AH, Trade Gate) are not touched.

**Part AS — coding note (10 Dec 2026, 02:22, before the development run).** `ml_pipeline/candle_range.py`
(candles, causal inputs, Model B prediction, `live_view` for the panel) and
`ml_pipeline/research/part_as_analysis/candle_size.py` (stages `dev`, `freeze`, `validate`); tests
`tests/test_candle_range.py` (synthetic data only: candle maths, 80 % coverage rule, 10-s forward-fill, the
forecast does not change when the candle in progress or the future changes, no forecast before 09:30). The
development list has 76 Breeze days, 14 May – 31 Aug; it stops at 31 Aug, so the reserved days cannot be read. No
data has been read for Part AS before this commit.

## Part AS — development result (10 Dec 2026, 02:22; `python -m ml_pipeline.research.part_as_analysis.candle_size dev`, the single run): **GO for 3-minute and 5-minute**
Out-of-sample, June–August, 65 days (`ml_pipeline/research/part_as_analysis/dev_result.json`):

| Size | Candles | ρ Model B | ρ Model A | ρ time-of-day | Band coverage | Skill B | Skill A | Top ÷ bottom third | Green share |
|---|---|---|---|---|---|---|---|---|---|
| 3-min | 7 799 | 0.63 | 0.59 | 0.35 | 57 % | 31 % | 26 % | 2.08 | 49 % |
| 5-min | 4 679 | 0.63 | 0.60 | 0.36 | 57 % | 31 % | 26 % | 2.08 | 49 % |

- By month, Model B skill is 22 % / 28 % / 40 % (3-min) and 21 % / 27 % / 41 % (5-min) in June / July / August;
  ρ 0.50–0.54 within each month. Every go test holds.
- The coefficients are stable across the three fits (`r_last` about 0.3–0.4, `r_day` about 0.45–0.50, `tod`
  about 0.53–0.59). The band is about −28 % / +37 % around the forecast.
- Typical size: median 3-minute candle 11.4 points, 5-minute 15.2 points (June larger, August smaller).
- **Colour:** 49 % of candles were green. Nothing here forecasts direction.
- Next, as pre-registered: freeze Model B on all 76 development days, commit, then the one-time validation on the
  recorder days.

**Part AS — freeze (10 Dec 2026, 02:23).** Model B refitted on all 76 development days and written to
`ml_pipeline/models/candle_range_model.json` (3-min: b0 −1.031, r_last 0.438, r_day 0.470, tod 0.453, band −0.334 /
+0.316 in log; 5-min: b0 −0.900, r_last 0.396, r_day 0.488, tod 0.390, band −0.337 / +0.321). Committed before the
validation run; no recorder data has been read for Part AS yet.

## Part AS — validation result (10 Dec 2026, 02:30; `python -m ml_pipeline.research.part_as_analysis.candle_size validate`, the single run): **PASS for 3-minute and 5-minute**
Frozen Model B on the 11 recorder days, 25 Nov – 9 Dec, index LTP (`ml_pipeline/research/part_as_analysis/validate_result.json`):

| Size | Candles | ρ Model B | ρ time-of-day | Band coverage | Skill B | Top ÷ bottom third | Median size | Green share |
|---|---|---|---|---|---|---|---|---|
| 3-min | 1 155 | 0.46 | 0.16 | 58 % | 26 % | 1.67 | 16.6 pts | 48 % |
| 5-min | 686 | 0.47 | 0.18 | 60 % | 26 % | 1.70 | 22.5 pts | 48 % |

- Every pre-registered test holds (ρ ≥ 0.40, coverage 50–70 %, skill ≥ 10 %). Coverage by day: 45–67 % (3-min),
  51–67 % (5-min); 25 Nov is a part day (recording started 11:30).
- ρ is lower than in development (0.46 vs 0.63) and recent candles are bigger (median 16.6 vs 11.4 points), but the
  band still holds about 6 of 10 candles.
- Colour: 48 % green. Direction is not forecast.

**Panel added, as pre-registered** (`ml_pipeline/scalp_engine.py` `candle_size_step`, `candle_size_view`, `cs_rows`;
`ml_pipeline/api_server.py` scalp loop and `GET /scalp/candle-size`; `src/app/api/scalp/[...path]/route.ts`;
`src/app/scalping/page.tsx` "NEXT CANDLE SIZE"):
- For the 3-min and 5-min candle in progress: band (low–high points) made at its open, the middle, "active / normal
  / quiet" against the usual size at that time, the size so far, and today's "inside the band n of m".
- The fixed line "DIRECTION: NOT FORECAST · about 50/50". No BUY signal; no trade is opened or changed.
- It uses the same 1-s index grid as P2 (recorder backfill, so a restart keeps the day). At each candle boundary it
  rewrites `data/candle_range/<day>.csv` with every completed candle's forecast and actual size (forward check).
- Check: on 9 Dec the panel's own rows give 106 three-minute candles with 53 % in the band and 63 five-minute candles
  with 60 %, the same as the validation run. Tests `tests/test_candle_range.py` (8). P1, P2, ATC and the forward tests
  are unchanged.
- Times in the Part AS headers are the commit times. The ML server was restarted at 02:30 (market closed) to load the
  panel; outside market hours the panel says it is not running and that forecasts start at 09:30.

## Part AT — Pre-registration: daily "hint before big moves" check, reporting only (10 Dec 2026, about 10:40, market open; committed BEFORE any Part AT code is written or run)
**Origin.** The owner's question on 10 Dec (was there a hint in the data before the 09:30 fall?) and the owner's "Ho,
jod" to adding a daily check to the 16:03 report. The 10 Dec post-mortem (`docs/RESEARCH_LOG.md`) found a PE lean in
the order-flow shadow model before that fall, and the hindsight trap R7 behind such findings. This check measures the
lean every day **and** how often the same lean came with no move, so a hint is never judged from the days it worked.

**Status.** Reporting only. It is not a test, has no pass/fail, and no rule, signal or trade may come from it. Any idea
it suggests needs its own pre-registration and new sessions. It reads files read-only and changes no running test.

**Data.** Recorder days that have both `data/flow_1s/<day>.csv.gz` and `data/live_shadow/<day>.pkl` (from 30 Nov).
- Index: IDX LTP on a 1-s grid from 09:15, forward-fill limit 10 s. Stretches where the LTP is identical for ≥ 60 s
  are masked (the 15:15 feed freeze). Minute value = the last grid value of the minute; a minute with no value is
  missing.
- Model: the order-flow shadow rows at the ATM strike (`atm_off` 0), columns `p_y15`, `p_y20`, by `side_name`.

**Definitions (fixed).**
- `ret15(t)` = index(t + 15 min) − index(t), for minute starts t from 09:30 to 14:45; missing if either end is missing.
- **Big move:** a start t with |ret15(t)| ≥ 40 points. Chosen greedily by the largest |ret15| first; any other start
  within 15 minutes of a chosen one is dropped. DOWN = a PE move, UP = a CE move.
- **Lean(t), for y15 and y20 separately:** mean over ATM shadow rows with time in (t − 10 min, t] of
  p(PE) − p(CE), using only time stamps where both sides are present. PE lean if ≥ +0.10, CE lean if ≤ −0.10,
  otherwise none; missing if fewer than 20 paired time stamps.
- **Threshold crossings before a move:** count of ATM rows in (t − 10 min, t] with p ≥ the model's pre-registered
  threshold (y15 0.59, y20 0.575, read from `orderflow_model_report.json`), per side.

**Report, per day and cumulative over all days.**
1. Each big move: start time, direction, ret15, lean y15 / y20 and their labels, threshold crossings; verdict per
   model: "pointed right", "pointed wrong" or "no lean".
2. False-alarm table, per model: over all minutes t with a non-missing lean and ret15, for PE-lean minutes the share
   with ret15 ≤ −40 (PE move followed) and with ret15 ≥ +40 (opposite move); the same for CE-lean minutes; and the base
   rates over all minutes. Counts are shown with every share.
3. A plain sentence: "A lean is only a hint if moves in its direction follow it clearly more often than the base rate
   and more often than opposite moves, over many days. Overlapping minutes are not independent; small counts mean
   nothing."

**Code and output.** `ml_pipeline/research/move_hints/move_hints.py` (`python -m ml_pipeline.research.move_hints.
move_hints`), writing `ml_pipeline/models/move_hints/move_hints_report.json`. Tests on synthetic data. Added to the
daily scoring task after the 16:03 runs. AE and AH are not included (their per-day outputs are scored by their own
runners); they may be added later by an amendment here.
- **Coding note (10 Dec, about 10:50, before any output was seen):** the first run stopped with an error because the
  shadow files of 30 Nov and 1 Dec have no model probabilities (the model was not trained yet). Such days are now
  skipped and listed as `skipped_days_no_model_output`. No definition changed.

## Part AT — first run (10 Dec 2026, about 10:55, market open, low CPU priority; `python -m ml_pipeline.research.move_hints.move_hints`): reporting only
- Code 3d5e015 (mirror b2d132c); 7 synthetic tests. Days: 2–10 Dec (7; 10 Dec only to about 10:50). 30 Nov and 1 Dec
  skipped (no model output). 47 big moves. Report: `ml_pipeline/models/move_hints/move_hints_report.json`.
- **Before big moves** (lean in the 10 minutes before the start):
  - y15: pointed right 11, wrong 5, no lean 31;
  - y20: pointed right 11, wrong 4, no lean 32.
- **All minutes (1,672)**, base rate of a ≥ 40-point move in the next 15 min: down 8.8 %, up 7.8 %.
  - y15 PE lean (442 min): down move 16.5 % (73), up move 4.3 % (19). CE lean (66 min): up 18.2 % (12), down 4.5 % (3).
  - y20 PE lean (432 min): down 17.1 % (74), up 6.0 % (26). CE lean (95 min): up 14.7 % (14), down 2.1 % (2).
- **Read with care (my reading, not a test):**
  - The lean is mostly a **day-long tilt**, not a timing signal: on 9 Dec y20 leaned PE in 191 of 273 minutes, on
    3 Dec 118 of 242, on 4 Dec 110 of 277; on 7 Dec it leaned CE (45 minutes) and on 8 Dec it had no PE lean at all.
  - Day by day (y20, same-direction vs opposite moves in lean minutes): 3 Dec 23 vs 2, 4 Dec 16 vs 15, 7 Dec 14 vs 0,
    9 Dec 27 vs 9, 10 Dec 8 vs 0 (morning only). So 4 of 5 lean days favoured the lean and one was even. Within
    9 Dec the PE-lean share (14 %) is close to that day's own down-move base (11 %): most of the lift is "which way the
    day went", the idea that Day memory (Part AI, failed on 132 Breeze days) and midday trend (Part AK, failed) tried.
  - The same model's threshold trades lost money on these days (y15 −₹381, y20 −₹560 a lot), and overlapping minutes
    are not independent: the effective sample is about 5 lean days.
- **Consequence:** nothing changes. It is a lead worth watching in the daily report, not a signal. If it keeps holding
  on new days, any use of it needs its own pre-registration, a real ATM CE/PE net test and new sessions only.

## Part AU — Pre-registration: discovery scan of what differs before big PE / CE moves (10 Dec 2026, about 11:10; committed with its code BEFORE the run)
- **Owner, 10 Dec:** act as an expert researcher and find what shows up in the data before a move. Discovery only.
- **Method:** `ml_pipeline/research/move_hints/discover.py`. Minutes 09:30–14:45; target as Part AT (|ret15| ≥ 40).
  Inputs at minute t: the last ATM shadow row (CE, PE and PE − CE for option features), plus index-structure features
  from data up to t (position in the day's range, distance from open / high / low, minutes since high / low, 5- and
  10-min change, 10-min path length and range, distance from round 100 / 50).
- **Learn days** 2, 3, 4, 7, 8 Dec; **check days** 9 Dec and 10 Dec (partial). Per day, AUC for down vs rest, up vs
  rest, and down vs up (big-move minutes only). A feature is a candidate only if it is on the same side of 0.5 on
  every learn day; ranked by the median distance from 0.5. The check days are read once, for the top 15 per target.
- **Use:** none by itself. A feature that also holds on the check days becomes a candidate for a pre-registered net
  test on new sessions. Many features are scanned, so chance hits are expected; the check days are the filter.
- **Amendment 1 (10 Dec, about 11:20, before the history check is run):** the scan's strongest item is the stretch
  from the day's open (and position in the day's range): big down moves came when NIFTY was up from the open, big up
  moves when it was down. To test whether this is just a 7-day regime, `stretch_history.py` repeats it on the Breeze
  development days (≤ 31 Aug, synthetic forward F; the reserved Sep–Nov days are not read): direction AUC of
  from-open among big moves, fade/follow shares when |from open| ≥ 40, per month and per day. Discovery only.
- **Amendment 1 result (11:25):** does NOT hold on history. 76 Breeze days: direction AUC of from-open 0.506; fade side
  right on 48.6 % of big-move minutes (median day 0.485). By month: May 0.47, Jun 0.55, Jul 0.41, Aug 0.43. The
  December fade pattern is a regime (R5), not a general law.
- **Amendment 2 (before running):** `regime_persist.py` asks whether that fade/follow mode persists across days: per
  day, fade-right share on big-move minutes (days with ≥ 5 such minutes); predictor = mean of the previous 3 or 5
  qualifying days; report correlation, mean today after a fade vs follow mode, same-mode share. Breeze dev days only
  for the test; recorder days 25 Nov – 10 Dec listed for description.
- **Discovery scan result (11:15, `discover_report.json`, 134 features):**
  - Strongest by far: the stretch from the open / day range. Before big down moves NIFTY was up from the open, near
    the day high and soon after a new high (from-open AUC: learn days median 0.70, check 0.87 / 0.99; among big moves
    the direction AUC 0.84–0.99 on learn days, 0.74 on 9 Dec).
  - Best order-flow item: CE aggressor share over 30 s (`CE.o_aggr30`), lower before down moves and higher before up
    moves on all 5 learn days and both check days, but small (AUC 0.38–0.44 / 0.53–0.59). Other flow items are
    similar in size or fail on a check day.
- **Amendment 2 result (11:30, `regime_persist_report.json`):** the fade/follow mode does not carry over usefully.
  Previous 5 days: correlation −0.12, same mode next day 51 %. Previous 3 days: correlation −0.30 (mode tended to
  flip), but on the recorder days that flip rule was right on only 3 of 8. Recorder days by fade share: 25–30 Nov
  mostly follow (0.17–0.51), 1–9 Dec mostly fade (0.39–0.86).
- **Conclusion Part AU:** the hint the owner saw is real for this fortnight (moves snap back toward the open) but it
  is a regime, flipped in July–August, and the regime cannot yet be forecast from earlier days. No rule. Watch items:
  the stretch-fade share per day (Part AT report can show it) and `CE.o_aggr30`.
- Coding note: `regime_persist.py` first stopped on a file-name bug (`.csv.csv.gz`); fixed before any output.
- **Amendment 3 (10 Dec, about 11:45, owner "Ho, shodh"; before running):** `regime_drivers.py` looks for what is known
  by 09:30 that separates fade days from follow days. Target: the day's fade share (as in amendment 2). Features: gap,
  first-15-min move and range, previous day range and net move (and absolute values), ATM straddle / price scaled by
  √(days to expiry) as an implied-volatility proxy, first-15-min range against that implied size, days to expiry,
  weekday. Learn: Breeze May–Jul; checks: Breeze August and recorder days with 09:15–09:30 data. Rank correlation per
  feature; a feature matters only if its sign holds on both checks. Discovery only.
- **Amendment 3 result (11:50, `regime_drivers_report.json`; learn 43 days, Aug 15, recorder 9):**
  - Only one feature kept its sign in all three periods: **the previous day's net move** (close − open). After an up
    day the next day was more often a fade (snap-back) day: rank correlation +0.23 learn, +0.16 Aug, +0.33 recorder;
    learn fade share 0.475 after the lower half vs 0.574 after the upper half. Weak and on few days.
  - Everything else flipped sign between periods: days to expiry (+0.27 / −0.36 / −0.36), the implied-volatility
    proxy (−0.09 / +0.51 / +0.47), gap, first-15-min range, realised vs implied, weekday.
  - Conclusion: no reliable 09:30 regime forecast. One weak watch item (yesterday's direction). No rule.

## Part AV — Pre-registration: full audit of the P2 / Day-memory rule (10 Dec 2026, about 11:15; descriptive, committed before the run)
- **Why:** the owner saw P2 lose twice today in a sideways market (10:43 FOLLOW stopped in 2 minutes near the day low;
  10:50 FADE time exit) and asked for a proper check of the whole model.
- **Method:** `ml_pipeline/research/move_hints/p2_audit.py` runs the exact live rule (`day_memory.day_events`) on the
  76 Breeze development days (≤ 31 Aug, synthetic forward F) with the history-bench nets (ATM, Changli exits) at the
  event second. Splits: FOLLOW vs FADE; market type by the 30-min efficiency ratio (chop < 0.2, trend > 0.4); push at
  a new day high/low vs inside the range; push away from vs toward the open; 15-min range (noise); hour; month.
  Reports trades, mean net, win share, random-side net and edge per group. Descriptive; it does not change P2 or AH.
  Any filter it suggests needs its own pre-registration and new sessions.

## Part AV — result (10 Dec 2026, about 11:20; `p2_audit_report.json`): P2 has no edge; its worst trap is FOLLOW in chop
- 73 Breeze days, 1,072 pushes, 261 calls: mean net −₹1.23 a unit, win 39.8 %, random side −₹1.10 (edge −0.13).
- **Where it loses most (each group is in-sample and descriptive):**
  - FOLLOW in a choppy market (30-min efficiency < 0.2): 47 calls, −₹3.55, win 30 % — today's 10:43 trade.
  - Calls at a new day high/low: 36 calls, −₹2.92, win 31 %.
  - 11:00–12:59: 81 calls, −₹2.04 / −₹3.40.
- **Least bad:** FADE in chop: 102 calls, −₹0.47, win 51 % (edge +0.67 vs random); 15-min range < 30: 29 calls, +₹0.54.
- Removing the worst groups reduces the loss but leaves no group with a clearly positive net on enough trades; picking
  groups after seeing them is R7. P2 stays practice only; AH's forward test is unchanged.
- **Candidate fix (needs the owner's yes and a pre-registration before any live change):** a chop guard for P2
  practice: no FOLLOW when the 30-min efficiency is < 0.2, and no call at a new day high/low.
- **Part AV amendment — P2 chop guard (owner "Ho, guard laav", 10 Dec about 11:25; committed before the code):**
  - P2 practice calls are skipped when (a) the call is FOLLOW and the 30-min efficiency ratio at the push second is
    < 0.20 (definition as in `p2_audit.py`: |net| / path on a 60-s grid over the last 1,800 s), or (b) the push is at
    a new day high (UP) / low (DOWN): x(push) ≥ max (≤ min) of the index up to 60 s before the push.
  - Display and paper practice only. `day_memory.py` and Part AH's scoring are unchanged; skipped calls are logged
    and shown on the page as "BLOCKED by guard". Live from the first ML server restart after 15:30 on 10 Dec.
  - In-sample basis only (Part AV); it is not validated. Forward record: P2 paper trades from 11 Dec, compared with
    the blocked calls' would-be outcome in the log.

## Part AW — Pre-registration: Model v2, predicting the ATM CE / PE net directly (10 Dec 2026, about 11:40; owner's "DEEP RESEARCH MISSION"; committed BEFORE any Part AW code is written or run)
**Why this is materially different.** Every earlier model predicted index direction or a move class and then hoped
the option paid (R1). Model v2 predicts the **net rupees per unit of buying the ATM CE and of buying the ATM PE** at
each decision minute, after spread, slippage, charges and the real premium path (IV and theta included, because the
label is the real Breeze premium). It trades only when the predicted net of the better side is above zero, so
"momentum", "direction" and "is it worth it" are learned together, with NO TRADE as the default. Its inputs add the
context found today (Parts AT–AV): stretch from the open and position in the day range, minutes since the day
high / low, choppiness (efficiency ratio), candle-size inputs (Part AS), today's earlier fade / follow behaviour,
yesterday's move, gap, and an implied-volatility proxy from the ATM straddle. No futures, no order-flow inputs (Breeze
has no book).

**Data.**
- Development: the 76 Breeze days ≤ 31 Aug in `data/history_bench/` (synthetic forward F and Part Z's table).
- Labels: `ce_net`, `pe_net` at the decision second (Part Z / Part AI: ATM strike, entry at bar close + ₹0.15,
  exit on index +40 before −15 within 300 s or at 300 s, stop slip ₹0.50, charges per unit). One hold design (5 min).
- Decision rows: Part Z decision rows at whole minutes (`i % 60 == 0`).
- **Reserved:** the 56 Breeze days 1 Sep – 24 Nov stay unopened until a frozen model passes development. Recorder
  days (25 Nov onward, real bid/ask) are the cost check after that.

**Features (all causal, from F up to the decision second, the table row's entry prices, and earlier days).** Time of
day; days to expiry; expiry day; F change over 0.5, 1, 3, 5, 15, 30 min; realised path over 1, 5, 15 min; 5- and
15-min range; efficiency ratio over 10 and 30 min; from open, from day high, from day low, position in range, minutes
since day high / low; 3-min candle size inputs (log mean of the last 3 completed candles, of all today's candles);
today's count of big moves already finished and their fade share (≥ 3 needed, else missing); gap, previous day's net
move and range, first-15-min move and range; ATM straddle / F / √(days to expiry + 0.3) and its change since 09:30.

**Models compared on the same rows.**
- Baselines: RANDOM side, always CE, always PE, momentum (sign of 5-min change), reversal (opposite sign),
  fade-stretch (opposite to the from-open sign when |from open| ≥ 40, else no trade), volatility filter (RANDOM side
  only when rv300 ≥ its 90th percentile on earlier days).
- **M1 (primary):** two LightGBM regressors (CE net, PE net), fixed settings: 200 trees, learning rate 0.03,
  31 leaves, min 100 rows per leaf, feature fraction 0.8, bagging 0.8, seed 7. Trade the side with the larger
  prediction when it is > 0; else NO TRADE.
- M1-top: the same predictions, trading only rows whose best prediction is above the 90th percentile of that model's
  out-of-fold predictions on its own training data (inner walk-forward by month).
- M2 (diagnostic, the three problems separately): LightGBM classifiers for a big move (|F change over 15 min| ≥ 40)
  and for UP given a big move; AUCs reported.

**Walk-forward.** Test June (train May), July (train May–June), August (train May–July). **Primary evidence: July +
August** (June has only 11 training days).

**GO rule for M1 (fixed now).** On July + August together: ≥ 100 trades; mean net per unit > 0; day-bootstrap
(2,000 resamples of days, seed 7) 5 % point > 0; July and August each > 0; and better than RANDOM on the same rows.
If GO: train on all 76 days, freeze (hash recorded), then **one** run on the 56 reserved days with the same rule
(≥ 100 trades, mean > 0, bootstrap 5 % > 0, each of Sep / Oct / Nov reported). Only a pass there allows a paper
SHADOW in the app (live features, logged predictions, no BUY shown until it also holds on recorder days with real
bid/ask). If NO-GO: the result is recorded with the baselines and M2 diagnostics; any next hypothesis gets its own
pre-registration.

**Code:** `ml_pipeline/research/model_v2/model_v2.py` (stages `dev`, `freeze`, `validate`). Light (about 25,000 rows);
run at low priority.
- **Part AW development result (10 Dec, about 12:00; one run, `dev_result.json`): NO_GO.**
  - 76 days, 25,093 decision minutes. July + August out-of-sample, M1: 4,072 trades, mean −₹1.355 a unit, win 38 %,
    bootstrap 5 % −1.62; RANDOM on the same rows −₹1.37 (edge +0.01). July −1.38, August −1.32. M1-top: 117 trades,
    −₹1.30. Every baseline lost ₹1.2–1.6 a unit (momentum −1.37, reversal −1.45, fade-stretch −1.45, CE −1.39,
    PE −1.42); the volatility filter was least bad (−₹0.96, 285 trades).
  - M2 diagnostics: big move AUC 0.62 / 0.59 / 0.55 (Jun / Jul / Aug); **direction given a big move 0.51 / 0.48 /
    0.50**. The new context features did not make direction predictable.
  - Reading: under Part Z's exit (stop at −15 index points within 5 min) every rule loses about the same, because the
    stop sits inside normal noise and removes the option's convexity. No freeze; the reserved days stay unopened.

## Part AX — Pre-registration: ATM premium-return model with flexible time exits, no tight stop (10 Dec 2026, about 12:10; committed BEFORE any Part AX code is written or run)
**Why it is materially different from AW and earlier parts.** AW (and Parts Z, AI, AO) used one exit: stop at −15
index points inside 5 minutes. With direction unpredictable, that stop sits inside normal noise and converts the
option's convexity into small certain losses (R8). An option buyer without a direction edge can only win when the
realised move over the hold beats what the premium already prices (gamma against theta plus costs). AX therefore
labels the **real premium of the exact strike bought, held 2, 5, 10, 15 or 20 minutes with no stop**, and asks
(1) whether the expected net of buying an ATM option is ever positive at these horizons, unconditionally or when the
realised-volatility inputs say a large move is due, and (2) whether a CE-vs-PE premium model chooses the side better
than chance.

**Data and labels.** Breeze development days ≤ 31 Aug only (`history_bench.read_day`, CE/PE files, FUT never read).
Decision minutes 09:20–14:40 (whole minutes). Strike K = ATM at the decision (round(F / 50) × 50); premium path =
that strike's 1-s bar closes. Entry = close(t) + ₹0.15; exit = close(t + h) − ₹0.15 (h = 2, 5, 10, 15, 20 min);
net = exit − entry − `charges_per_unit(entry, exit)`. Rows where the strike's price is missing at t or t + h are
dropped. Features: Part AW's list.

**Reports.**
1. Unconditional mean net per unit of CE, PE and their average (random side), by horizon and month.
2. The same by deciles of `rv300 / ivp` (recent realised vs implied), and of Part AW's feature `p15` — descriptive.
3. Models per horizon (walk-forward June / July / August, primary July + August): LightGBM regressors for CE and PE
   net with AW's fixed settings; trade the better side when its prediction > 0. Same baselines as AW.

**GO rule (fixed now).** A horizon is GO only if on July + August: ≥ 100 trades, mean net > 0, day-bootstrap **1 %**
point > 0 (five horizons tested, so 5 % / 5), July > 0 and August > 0, and better than RANDOM on the same rows. A GO
leads to Part AW's freeze → one reserved run (Sep–Nov) → recorder cost check → paper shadow path. Otherwise NO_GO.

**Code:** `ml_pipeline/research/model_v2/premium_paths.py` (stage `dev` only for now). Low priority.
- **Part AX development result (10 Dec, about 12:20; one run, `premium_dev_result.json`): NO_GO for M1 at every
  horizon.** July + August: M1 −₹1.29 (2 min), −1.23 (5), −1.49 (10), −1.52 (15), −1.62 (20). Unconditional random
  side −₹1.28 to −1.39 at every horizon and month; CE loses less than PE at longer holds (−1.18 vs −1.60 at 20 min,
  the drift of the period). Hindsight best side +₹1.8 to +8.1 (R8).
  - **One lead (a baseline, not the candidate):** RV_HIGH_RANDOM (random side only when rv300 ≥ the 90th percentile
    of earlier days) on July + August, 256 rows: −₹1.00 (2 min), −0.31 (5), **+0.49 (10), +0.59 (15), +0.37 (20)**.
    The top decile of recent realised / implied volatility is also the least bad unconditionally at every horizon.
    This fits option logic (a buyer without a direction edge wins only when the realised move beats the price). It
    came out of this run, so it needs its own pre-registered check (Part AY).

## Part AY — Pre-registration: volatility-burst ATM buy, hold 15 min, no stop (10 Dec 2026, about 12:25; committed BEFORE any Part AY code is written or run)
**Hypothesis (from the Part AX lead, option logic).** Direction is unpredictable (AW: AUC 0.48–0.51), so an option
buyer can only earn when the realised move over the hold exceeds what the premium already prices. Realised volatility
clusters (R4, Part AS). When the last 5 minutes were exceptionally volatile, the next 10–20 minutes tend to stay
volatile, and an ATM option held without a stop can earn its convexity regardless of side.

**Rule (fixed).**
- Decision at whole minutes 09:20–14:40. Trigger: `rv300` (Part Z's table value) ≥ Q, where Q is the 90th percentile
  of `rv300` over all decision minutes of **all earlier days** in the series (at least 10 days; none before that).
- Buy the ATM strike (round(F / 50) × 50); hold **15 minutes** (primary), no stop, no target. Entry close + ₹0.15,
  exit close − ₹0.15, charges per unit (Part AX labels).
- **Non-overlapping:** no new trade until the previous one has exited.
- Side: the primary measure is the **side-agnostic expected net = (CE net + PE net) / 2** (what any side choice
  independent of direction earns on average). Also reported: CE, PE, momentum side (sign of 5-min change), reversal
  side. 10- and 20-minute holds reported, not judged.

**Stage 1, development (Breeze ≤ 31 Aug; reported fully).** Pass to stage 2 only if: ≥ 40 trades; mean > 0; at least
3 of the 4 months with ≥ 5 trades are > 0; mean > 0 after removing the 3 best days.
**Stage 2, one-time reserved validation (Breeze 1 Sep – 24 Nov, unopened so far), only after a stage-1 pass:** GO if
≥ 30 trades, mean > 0, day-bootstrap (2,000, seed 7) 5 % point > 0, and at least 2 of Sep / Oct / Nov > 0.
**Stage 3, after a GO:** cost check on recorder days with real bid/ask, then a paper SHADOW in the app. No BUY is
shown to the owner before stage 3 holds on new sessions.

**Code:** `ml_pipeline/research/model_v2/vol_burst.py` (`dev`, `validate`). Low priority.
- **Part AY stage 1 result (10 Dec, about 12:35; `vol_burst_dev.json`): FAIL.** Non-overlapping trades, 15-min hold:
  136 trades on 62 days, side-agnostic mean −₹0.24 a unit (win 38 %, bootstrap 5 % −0.98); June −0.46, July −0.19,
  August −0.05; −₹0.86 without the 3 best days. 10 min −0.58, 20 min −0.46. The AX lead came from overlapping minutes
  on a few days. Side splits (PE +1.40, momentum +1.17 at 15 min only; not at 10 or 20) are noise or the period's
  drift. **The reserved days stay unopened.**
- **Descriptive follow-up (no test, before any new pre-registration):** side-agnostic net by days to expiry and hour
  on the development rows, to see whether any cell is positive in every month. Anything found needs its own
  pre-registration and the reserved days.
- **Descriptive follow-up result:** side-agnostic net by days to expiry (1 vs ≥ 4; the bench has no expiry-day
  rows) and by hour is negative in every cell and month at 5, 10, 15 and 20 minutes (−₹0.92 to −₹1.67).
- **Mission conclusion, 10 Dec (Parts AW, AX, AY):** the round-trip cost of one ATM lot is ₹1.21–1.40 a unit
  (charges ₹0.91–1.10 at ₹100–200 premiums + ₹0.30 spread); the measured mean nets are −₹1.2 to −₹1.4. So **before
  costs the ATM premium over 2–20 minutes is a fair bet (gross ≈ 0)** for either side, any horizon, high or low
  realised volatility, near or far expiry. Direction given a big move stays at AUC 0.48–0.51 even with 34 context
  inputs. No candidate reached the reserved days. At 5 lots per order the cost falls to ₹0.63–0.82 a unit (brokerage
  is per order), which lowers the hurdle but does not create a gross edge.


## Part AZ — Pre-registration: 30–120 minute holds, separate research (10 Dec 2026, about 13:05; owner open to it on 10 Dec; primary scope unchanged; committed BEFORE any Part AZ code is written or run)
- **Question:** at 30, 60, 90 and 120-minute holds, where the round-trip cost is small relative to the expected move,
  is the ATM premium still a fair bet (R9), and does Part AW's model choose the side better than chance?
- **Data and labels:** Breeze development days ≤ 31 Aug only. Decision minutes 09:20–13:20 (so 120 min ends by
  15:20). Same strike held, no stop, entry close + ₹0.15, exit close − ₹0.15, charges per unit (Part AX labels).
- **Reports:** unconditional CE / PE / random means by horizon and month; Part AW's M1 regressors per horizon,
  walk-forward June / July / August, primary July + August, against RANDOM, CE, PE, MOM5, REV5 on the same rows.
- **GO (per horizon, research only):** the Part AX rule (≥ 100 trades, mean > 0, day-bootstrap 1 % point > 0, July
  and August > 0, better than RANDOM). Rows overlap heavily at long holds, so a GO also needs a non-overlapping
  re-check before anything else. A GO would be reported to the owner only. It changes no trading scope and adds no
  signal. The reserved days stay unopened.
- **Code:** `ml_pipeline/research/model_v2/long_hold.py`.
- **Part AZ result (10 Dec, about 13:10; one run, `long_hold_dev.json`): NO_GO at 30, 60, 90 and 120 minutes.**
  - Unconditional random side: −₹1.48 (30), −1.48 (60), −1.35 (90), −1.28 (120) a unit; CE vs PE swings by month
    (CE +₹1.56 in June, −₹3.35 in July at 120 min) — the month's drift, not skill (R5).
  - M1 July + August: −₹1.31, −1.17, −1.67, −2.03; worse than RANDOM at 90–120 min. PE-only was +₹0.16 / +0.20 at
    90 / 120 min in July–August (a falling-market drift; it fails June).
  - Longer holds do not escape R9 on this data: the premium remains a fair bet before costs, and direction is not
    learnable from these inputs at any horizon from 2 to 120 minutes.


## Part BA — Pre-registration: free Breeze history extension and a second reserved block (10 Dec 2026, committed 12:21; zero-cost rule; committed BEFORE any download)
- **Finding (probe, 10 Dec):** free Breeze serves 1-second NIFTY option bars (OHLC, volume, OI) for expired weeklies
  in 2025, 2024, 2023 and 2021; the 2022 and 2020 test days came back empty.
- **Development extension:** 2 Jun 2025 – 12 May 2026, **except Reserve-B**: 174 trading days, nearest-weekly CE + PE
  for every strike the day's range touched (as the existing downloader), no FUT files. CLI:
  `python -m ml_pipeline.breeze_history extend`. About 40,000 calls ≈ 8–9 daily free budgets; each needs the owner's
  daily session token.
- **Reserve-B = 1 Jan – 31 Mar 2026: NOT downloaded.** Fetched only for the one-time validation of a candidate that
  has passed development, like the existing Reserve-A (1 Sep – 24 Nov 2026, unchanged). The downloader asserts
  this (`tests/test_breeze_extend.py`).
- **Use:** extension days are development data only. Old research results (Parts AT–AZ on 76 days) are not re-scored
  or re-claimed. Any new study states its day set before it runs.
- 2021–2024 days (Thursday-expiry era, other lot sizes) are a possible later phase; they need an expiry table that we
  do not have before Jun 2025.


## Part BB — Pre-registration: move anatomy from the WHOLE option chain (10 Dec 2026, committed 12:26; owner asked for a deep look at what changes, and how, when a move comes; committed BEFORE any Part BB code is written or run)
- **Why new:** Parts AN / AP / AU used only the ATM contract's own flow and the index path. Never studied: the
  chain as a whole — implied volatility (IV) per strike, skew, term structure, the OI ladder (writing / unwinding by
  strike), the volume ladder, straddle compression, heavy-stock breadth and VIX.
- **Data:** recorder `data/flow_1s`, read-only. **Discovery days:** 25, 26, 27, 30 Nov and 1, 2, 3 Dec.
  **Confirm days:** 4, 7, 8, 9 Dec. 10 Dec is added after the close only as an extra check. Breeze reserved
  days are not read.
- **Events (fixed):** NIFTY index, 1-s grid, 09:30–14:55. An UP onset at second s: the index reaches s + 25 points
  before s − 10 within 300 s (DOWN mirrored). The onset is the first such second; the next onset in either direction
  counts only 600 s later. Secondary definition: +40 / −15 (the Part Z exits). **Controls:** every 30 s from 09:30 to
  14:55, at least 300 s away from any onset.
- **Features at t0 − L, L ∈ {0, 30, 60, 120, 300} s**, using only data up to that second:
  - ATM IV (Black-76 on the synthetic forward) and its 60 / 300 s change;
  - skew IV(PE, K − 100) − IV(CE, K + 100) and its change;
  - term IV(next week) − IV(this week);
  - straddle price, its 300 s change, and 10-min realised range ÷ straddle;
  - OI change over 5 and 15 min for CE strikes K … K + 200 and PE strikes K − 200 … K, and their difference;
  - "writing" score: OI up while premium falls, CE side minus PE side;
  - CE vs PE traded-volume share over 60 / 300 s (ATM ± 2) and in out-of-the-money strikes;
  - chain-wide buy-minus-sell quantity, CE minus PE, and its 60 s change;
  - ATM spreads;
  - the 10 heavy stocks: share up over 60 s, cap-weighted 60 s return minus index return;
  - VIX change over 60 / 300 s;
  - controls: realised range over 10 min and efficiency ratio over 30 min.
- **Measures:** per feature and lag, (i) WARNING AUC: events vs controls; (ii) DIRECTION AUC: UP vs DOWN events.
  - A **hint** needs L ≥ 30 s, |AUC − 0.5| ≥ 0.12 on discovery days, and the same side with |AUC − 0.5| ≥ 0.08 on
    confirm days.
  - Chance level: the same scan repeated 200 times with labels shuffled within each day. Report the expected number
    of chance passes. A result is called real only if the real passes clearly exceed it.
- **Algorithm step (runs only if at least one DIRECTION hint passes):**
  - logistic regression on the passing features, fitted on discovery days;
  - on confirm days, every 30 s: buy the ATM CE (p ≥ 0.60) or PE (p ≤ 0.40) at the recorded ask the next second;
  - exit at the bid on index +40 / −15 or after 300 s; costs as `scalp_engine` charges for 1 lot;
  - report net per unit, trades and day bootstrap.
  - Research only: no live signal, no BUY on the page. A positive result goes to a forward shadow test first.
- **Code:** `ml_pipeline/research/chain_anatomy/anatomy.py`; output `chain_anatomy_report.json`.

### Part BB — result (10 Dec 2026, committed 12:36; single scan after a crash fix — index missing on early grid points, no result seen before the fix): **NO tradeable direction hint; one volatility warning**
- **Onsets** (+25 / −10): 132 on discovery days, 75 on confirm days. 33 features × 4 lags = 132 tests per kind.
  Index frozen ≥ 10 s for about 8 % of seconds on some days (noted).
- **WARNING** (move vs no move): 4 real passes vs chance mean 2.1 (p95 4). All four are one reference feature,
  the 10-minute realised range (AUC 0.67–0.69 discovery, 0.71–0.72 confirm): volatility clustering — a move is more
  likely after an active 10 minutes. It says nothing about direction. No chain feature warns.
- **DIRECTION** (UP vs DOWN): 1 real pass vs chance mean 0.33 (p95 2): VIX change over 60 s, five minutes before the
  onset (AUC 0.37 / 0.41; rising VIX → DOWN). Within chance for the whole scan.
  - Algorithm step (pre-registered): the logistic regression on it never reached p ≥ 0.60 or ≤ 0.40 → **0 trades**.
  - Secondary +40 / −15: direction passes 6 vs chance mean 5.0 (p95 11) — chance.
- **Profile (description, `anatomy_profile.json`):** with each day standardised on its WHOLE day, several chain items
  looked very different before UP vs DOWN onsets in both halves:
  - chain-wide book CE − PE: gap 0.9 SD;
  - skew: 0.4–0.6 SD;
  - put OI build-up below ATM: 0.4–1.0 SD.

  **Diagnostic (same days, in-sample):** with past-only standardisation (previous 60 minutes, ending 5 minutes
  earlier), as a live system must use, they vanish:
  - book: AUC 0.26 / 0.33 → 0.48 / 0.41;
  - skew: 0.36 / 0.34 → 0.50 / 0.48.

  The apparent hints were hindsight: where a value sits within the whole day reflects the day's later trend.
  **Lesson recorded: never judge a pre-move pattern with whole-day normalisation.**
- **Verdict:** the whole option chain (IV, skew, term, straddle, OI ladder, writing, volume ladder, chain book,
  spreads, breadth, VIX) adds no usable 2–20 minute direction information on 11 recorder days. The 10-minute range
  is a direction-free "a move is likely" warning, consistent with the Trade Gate's NO TRADE use.


## Part BC — Pre-registration: the 10-minute range warning — independent check and economics (10 Dec 2026, committed 12:39; owner: "10 min range warning var kaam kar"; committed BEFORE any Part BC code is written or run)
- **Signal (fixed):** W(t) = max − min of the synthetic forward F over [t − 600, t] (past only). On Breeze, F is the
  history-bench forward; the recorder used the index.
- **Data:** Breeze development days ≤ 31 Aug 2026 (76 days, never used in Part BB). Reserved days are not read.
- **(a) Warning check, independent:** onsets as Part BB (+25 / −10 within 300 s, 600 s apart, 09:30–14:55) on F;
  controls every 30 s, ≥ 300 s from onsets. Warning AUC of W at lags 30 / 60 / 120 / 300, all days and per month.
  **CONFIRMED** if AUC ≥ 0.60 at every lag and in every full month (Jun, Jul, Aug).
- **(b) Economics:** rows every 30 s, 09:30 to 15:10 minus the horizon; Part AX labels: real ATM CE and PE net per unit
  at 2 / 5 / 10 / 15 / 20 minutes, entry close + ₹0.15, exit close − ₹0.15, charges for 1 lot.
  - Threshold = W's 80th / 90th percentile on the previous month's rows (walk-forward; first month only sets the
    threshold).
  - Report for warning ON vs OFF: CE + PE together (straddle), single leg CE, single leg PE, the average leg; gross
    (before costs) and net; per month; day-bootstrap 5 % point.
  - **GO** (research only, nothing goes live) if any ON variant has net > 0 with bootstrap 5 % > 0 and July > 0 and
    August > 0.
  - Also reported (information only, since lot size stays 1): the cost per unit at which ON would break even.
- **(c) Multiplier use, pre-registered now and run only at the AE / AH first look:** score AE and AH forward signals
  split by W ≥ previous-month 80th percentile vs below. Secondary analysis only; it changes nothing in the running
  tests.
- **Code:** `ml_pipeline/research/chain_anatomy/range_warning.py`.

### Part BC — result (10 Dec 2026, committed 12:40; single run, `range_warning_report.json`)
- **(a) Warning: CONFIRMED on independent data.** 932 onsets on 76 Breeze development days.
  - AUC 0.725 / 0.734 / 0.741 / 0.752 at lags 30 / 60 / 120 / 300 s.
  - Every month 0.63–0.70.
  - This is the first signal in the project confirmed on data it was not found on. It is **direction-free**: it says a
    move is more likely, not which way.
- **(b) Economics: NO GO.** Warning ON beats OFF in almost every variant, but nothing is reliably positive:
  - CE + PE together (straddle), 90th-percentile threshold: OFF −₹2.70 to −2.80 per unit; ON −0.62 (10 min),
    −0.14 (15 min), +0.30 (20 min).
  - But July is +1.9 to +3.1 and August −2.3 to −2.8, and every bootstrap 5 % point is below 0 (about −2.2 to −2.4).
  - Single legs swing with the month's drift (PE in July +7 to +9, CE in July −5 to −6) — R5, not skill.
  - Reading: in very active times the gamma gain of holding both legs nearly pays the double cost, but not reliably.
- **Pre-registered follow-up (Part BC-2, fixed now):** rerun (b) unchanged — 90th percentile, CE + PE, 15 and 20
  minutes — on the Part BA extension days (Jun–Dec 2025 and Apr–May 2026; none read yet) once at least 100 of them are
  complete. GO = net > 0, day-bootstrap 5 % > 0, and more than half of the months > 0. Research only. If GO, the owner
  decides; CE + PE together is still nearest-ATM buying, but it is a new way of trading.

## Part BD — Pre-registration: OI walls decide FOLLOW or FADE after a movement trigger (10 Dec 2026, about 12:50; owner: "Yes, pre-register"; committed BEFORE any Part BD code is written or run, and before any Part BD number is looked at)
- **Question:** after the live movement trigger fires (P1, `scalp_research.r2_trigger`: 3-minute NIFTY move ≥ 2 × 1-minute
  ATR, EMA 9/21 agreeing, bars 09:30–15:00), does the price's position against the previous day's biggest open-interest
  strikes tell whether the burst continues or reverses over the next 10 minutes?
- **Market logic:** option writers defend strikes where they hold the most open interest. A burst running *towards* such a
  strike should stall (FADE); a burst that has just pushed *through* it forces writers to cover, so it should extend
  (FOLLOW).
- **Why new:** Part AM measured continuation after the trigger with no condition (0.47–0.50, a coin flip). Part BB used
  intraday OI *changes* at ATM ± 200 points before move onsets, for UP vs DOWN. Neither used the level of the OI
  ladder out to ± 1,000 points, nor asked follow vs fade conditional on the burst's own direction.

### Data and day sets (stated before the run)
- **Walls:** `option_eod` (NSE bhavcopy) of the PREVIOUS trading day only (published the evening before: no look-ahead).
  Expiry = the nearest expiry on or after the trading day. Strikes within ± 1,000 points of that day's `underlying`.
  - CE wall = strike with the largest CE OI; PE wall = strike with the largest PE OI. One wall each, nothing tuned.
- **Direction stage:** Angel 1-minute NIFTY candles (`candles`, ONE_MINUTE) on every trading day with a previous-day
  bhavcopy, in 17 Nov – 31 Dec 2025, 1 Apr – 31 Aug 2026 and 25 Nov – 9 Dec 2026.
  **Excluded and not read:** Reserve-B 1 Jan – 31 Mar 2026 and Reserve-A 1 Sep – 24 Nov 2026.
  Chronological halves: first half / second half of these days by date.
- **Economics stage** (only if the direction stage passes): Breeze 1-s ATM premiums, development days 14 May – 31 Aug
  2026 already on disk. The Part BA extension days are not used (kept for Part BC-2).

### Events and states (fixed)
- **Event:** a trigger bar; the burst direction d = +1 (UP) or −1 (DOWN). A trigger counts only if there was no trigger
  in the same direction in the previous 10 minutes. P = trigger bar close; ATR = mean 1-minute high − low over the
  previous 14 bars.
- **Wall in the path:** W = CE wall for UP, PE wall for DOWN. x = d · (W − P) / ATR.
  - **APPROACH:** 0 < x ≤ 3 → the hypothesis says FADE.
  - **BREAK:** −3 ≤ x ≤ 0 → the hypothesis says FOLLOW.
  - **FAR:** anything else → no call (reported only as a reference).
- **Outcome:** index points from P to the close 10 minutes later (primary), and 5 minutes later (secondary), signed by d.
  A burst "continued" if that number is > 0.

### Direction stage — pass rules (each state judged on its own)
- APPROACH passes if the share NOT continued ≥ 0.58; BREAK passes if the share continued ≥ 0.58, at 10 minutes.
- And: n ≥ 80 events; day-block bootstrap (2,000 draws) 95 % interval lower bound > 0.50; each chronological half ≥ 0.54
  in the same direction.
- **Chance check:** reassign each day the walls of another random day of the set (kept relative to its own previous
  close), 200 times. The real share must exceed the 95th percentile of the shuffled shares.
- 5-minute results are reported but cannot rescue a 10-minute failure. Two states × one horizon = two tests; no other
  threshold, width or horizon will be tried on these days.

### Economics stage (runs only for a state that passed)
- Breeze development days: at the second after the trigger bar closes, buy the nearest-expiry ATM CE (call UP) or PE
  (call DOWN) at the recorded ask; exit at the bid exactly 10 minutes later; no target, no stop; charges as
  `scalp_engine` for 1 lot of 65.
- GO if: ≥ 40 trades, mean net per trade > 0, profit factor ≥ 1.2, and net > 0 in both chronological halves.

### After a GO (not before)
- One single run on Reserve-A (Breeze 1 Sep – 24 Nov 2026) with exactly the same code and rules. Pass = mean net > 0
  and profit factor ≥ 1.2.
- Even then: research only. No live signal and no BUY on the page; a pass goes to a forward shadow test first, and the
  owner decides.

### Code and output
- `ml_pipeline/research/part_bd_oi_wall/` (read-only on `db/custom.db` and Breeze files); report
  `part_bd_report.json`. Result appended here and in `FAILED_EXPERIMENTS.md` or `MODEL_PERFORMANCE.md`, whichever applies.

### Part BD — pre-run amendment (10 Dec 2026, about 13:05; committed with the code, BEFORE the run; no Part BD number seen)
Details the code had to fix that the pre-registration left open. None changes a threshold, state, horizon or day range.
1. **Breeze has no quotes:** ask = 1-s bar close + ₹0.15, bid = close − ₹0.15 (`history_bench.HALF_SPREAD`, as all
   earlier Breeze studies).
2. **Reserves stay untouched as inputs too:** a day whose previous trading day (bhavcopy calendar) lies in Reserve-A or
   Reserve-B is skipped (e.g. 1 Apr 2026, 25 Nov 2026); so is a day with no bhavcopy in the previous 5 calendar days.
3. **Entry second:** trigger bar start + 61 s on the Breeze 1-s grid (the bar closes at + 60 s and is complete one
   second later); exit 600 s after entry. ATM strike = round(P / 50) × 50; a trade is skipped if that strike's file is
   missing.
4. The trigger uses P1's own ATR (14 bars including the trigger bar, as `scalp_research.load_index`); the state uses
   the previous 14 bars, as written.
5. The chance shuffle and the day bootstrap use one fixed seed (20261210). Halves are by date within each stage's days.
- **Code:** `ml_pipeline/research/part_bd_oi_wall/oi_wall.py`; synthetic-data tests `tests/test_part_bd.py` (7 pass).
  The run refuses before 15:45 on weekdays and refuses a second run once `part_bd_report.json` exists.

### Part BD — RESULT (run 10 Dec 2026, 15:46, exactly once; `part_bd_report.json`): **NO_GO at the direction stage**
- 144 direction days (17 Nov 2025 – 9 Dec 2026, reserves excluded as inputs too), 1,488 de-duplicated P1 triggers.
  Only 81 (5 %) sat near a wall: APPROACH 39, BREAK 42; the other 1,407 were FAR. Unconditional continuation at
  10 minutes: 0.464 (matches Part AM's 0.47–0.50).

| State (hypothesis) | n | Share right, 10 min | 5 min | Halves | Day bootstrap 95 % | Shuffle p95 | Pass |
|---|---|---|---|---|---|---|---|
| APPROACH (FADE) | 39 | 0.436 | 0.462 | 0.52 / 0.25 | 0.30 – 0.58 | 0.66 | no (all 5 checks fail) |
| BREAK (FOLLOW) | 42 | 0.429 | 0.452 | 0.46 / 0.36 | 0.29 – 0.58 | 0.59 | no (all 5 checks fail) |

- **Reading:** both hypotheses were right less often than a coin flip, both below their own shuffled-wall baseline, and
  too rare (about 0.6 events a day) to matter even if they had worked. Previous-day OI walls add nothing to the
  trigger's direction. The economics stage did not run; Breeze and Reserve-A stay unopened for Part BD.
- **No re-mining:** BREAK's 0.43 is not to be flipped into a "fade the break" rule — the pre-registration fixed two
  tests; the interval includes 0.50, and doing so would be a third test chosen after seeing the data (R7).
- Root causes: R2 (direction only predictable for seconds), R5 (APPROACH halves 0.52 → 0.25).

## Part BE — Pre-registration: "AE-money", a money-first forward reading of Part AE's frozen model, and Amendment C (correct STT) to Parts AE and AH (14 Dec 2026, about 11:20, during the session; owner: "Yes, register both"; committed BEFORE any Part BE code is written and before any 14 Dec number is computed)

**Why (new information, not a re-test of a failed idea).** Part AE judges its frozen LightGBM on accuracy over clean
decision rows (moments that, in hindsight, were followed by a clean +40/−15 move), plus a pipeline-net check. The
owner's goal is money on the moments the live detector really trades. A read-only re-analysis on 10 Dec
(`FINAL_PLAN_2026-12-10.md` ★ section) found, on Part AC's nine development sessions with Part AC's own
leave-one-session-out recipe and its pre-registered pipeline settings: +₹3.54 a unit at 0.15 % STT over 52 trades,
within-day shuffle p = 0.0015, not explained by always buying CE. It also found that Part AE's accuracy rules now pass
only 0.14–0.17 even if the true accuracy were 0.59. Part BE measures the goal directly. Part AE is not changed.

**Model.** Part AE's frozen `frozen_lgb.pkl` exactly as frozen on 8 Dec (SHA-256 checked against Part AE's manifest
before and after every scoring run). No retraining, no new inputs, no change of any setting.

**Sessions.** Recorder sessions from **15 Dec 2026** onwards (14 Dec is excluded: this text is written during it).
A session counts if Part AE's amendment-A rule holds (≥ 75 % of decision rows labelled). 9–14 Dec are used only, as in
Part AE, for the causal `RV_HIGH` threshold.

**Trades (fixed; Part AC/AE pipeline view).** Detector rows: decision rows with `rv300` ≥ the session's causal
`RV_HIGH` threshold (`outcome_ledger.causal_context`). A trade where |p − 0.5| ≥ 0.05; side CE if p > 0.5, else PE;
at most one trade per 300 s per session. Net per unit: Part Z's executable net (ask in, bid out, ₹0.50 stop slip,
300 s horizon) recomputed with the dated charges of Amendment C (exit price recovered exactly from Part Z's net).

**Primary measure and rule.** Pooled mean net per unit of all trades of the counted sessions; 95 % interval by
resampling whole sessions (2,000 resamples, seed 7; `outcome_ledger.boot_ci`).
- Looks after **10, 20 and 30** counted sessions; each look report is written once and never rewritten.
- **PASS** at a look: at least **100 trades** AND the bootstrap **2.5 % point > 0**.
- Otherwise CONTINUE at looks 10 and 20, and **FAIL** at look 30.
- Simulated false-PASS rate with no edge: about 2 % a look (≤ about 6 % over three looks). Power if the development
  level is real: about 0.71 / 0.95 / 0.99 at 10 / 20 / 30 sessions; at half that level 0.33 / 0.54 / 0.72.

**Description only (never part of the verdict):** RANDOM side, ALWAYS_CE, ALWAYS_PE and PERFECT on the same detector
moments; per-session nets; the share of trades in clean moves; the same numbers at the old 0.10 % STT.

**What a PASS means:** Part AO (real ATM CE/PE profit check, already pre-registered) runs next. Then at least 20
paper sessions of the exact rule, then the owner decides on a 1-lot manual-order pilot. No live BUY signal is added by
Part BE.

**Code / tests / outputs.** `ml_pipeline/ae_money.py` (reuses `lgb_shadow` and `direction_engine` functions
read-only), `ml_pipeline/costs.py`, tests on synthetic data only (`tests/test_ae_money.py`, `tests/test_costs.py`).
Writes only `data/ae_money/` and `ml_pipeline/models/ae_money/`. Refuses to score 09:00–15:45 on weekdays. Run by the
daily scoring task after Part AE.

### Amendment C to Parts AE and AH — correct STT (same commit)

- Since 1 Apr 2026 STT on the sale of an option is 0.15 % of the premium (NSE circular FATAX/73524); the project's
  cost code used 0.10 % (and ATC's tracker 0.0625 %). New `ml_pipeline/costs.py` holds the dated rates:
  0.0625 % before 1 Oct 2024, 0.10 % to 31 Mar 2026, 0.15 % from 1 Apr 2026.
- Parts AE and AH keep scoring exactly as registered (their code is not changed). **Added condition:** a PASS of
  Part AE or Part AH counts only if the money condition of that test also holds with the 0.15 % rate. For Part AE
  that is "pipeline net > 0", recomputed by `ae_money.py` on Part AE's own counted sessions; for Part AH it is
  re-checked with the same exit-price recovery before Part AO runs. This makes both tests stricter, never easier.
- The live paper engine, the `/scalping` page and the practice totals use the dated rates from the next restart after
  the close. Practice rows keep their stored numbers; the summary adds the total at current charges.
- Research results computed before this date stay as recorded; their nets understated costs by about ₹0.05–0.10 a
  unit; no verdict changes (all were NO_GO / FAIL and only get worse).
- ATC is not touched (owner's rule); its 0.0625 % rate is reported to the owner only.

### Infrastructure note (same commit): false "holiday" latch in the tick stream

- On 11 Dec (whole day) and 14 Dec (from 10:49) `tick_stream._detect_no_session` declared an exchange holiday from a
  stale in-memory index tick (10 Dec 15:41) before the stream had reconnected (network/DNS trouble, laptop resume),
  and stopped recording. 14 Dec was recovered by an owner-approved restart at 11:03.
- Fix (after the close, deployed at the next restart): declare "no session" only after the stream has been connected
  and receiving messages for at least 120 s after 09:15 with no index tick dated today; never latch before then; clear
  the latch if a tick dated today arrives. Recorder columns, cadence and files are unchanged, so the running tests'
  inputs are unchanged.


## Part BF — Pre-registration: the app SELLS the ATM straddle for the day, with a stop on each leg (14 Dec 2026, about 12:35, during the session; owner: "baba tu na application la profit denara banav" in reply to my route-2 question — research only, paper/backtest; committed BEFORE any Part BF code is written and before any Part BF number is computed)

**Why this idea (reasoning written before any number).** Twenty-plus direction tests failed because a 2–20 minute
ATM buy needs about 60 % direction and NIFTY gives about 50 %. Part BC showed that BUYING CE + PE together for
10–20 minutes loses about ₹2.7 a unit, mostly costs, so at short holds the straddle is fairly priced and costs decide
either way. An option seller's possible edge is different: the premium carries an expected move for the whole day
(time decay; implied volatility usually above realised in index options worldwide). That edge, if it exists for NIFTY
weeklies, shows only over hours. This test asks one question: **does selling the ATM straddle in the morning and
buying it back in the afternoon, with a fixed stop on each leg, make money after all costs, on days it was not
designed on?** No direction is forecast.

**Trade (fixed).**
- Instrument: nearest weekly NIFTY expiry (as the live engine), 1 lot = 65, CE and PE of the SAME strike.
- Entry 09:20:00: strike K = the 50-point strike nearest to the synthetic forward F at 09:20 (history-bench forward,
  past bars only). Sell CE and PE at their 1-s bar close − ₹0.15 each (half spread).
- Stop, each leg on its own: when the leg's 1-s close ≥ its sale price × (1 + s), buy that leg back at that close
  + ₹0.15 + ₹0.50 slip. The other leg stays.
- Time exit 15:15:00: buy back any open leg at its close + ₹0.15.
- Net per unit per day = (sale − buy-back) summed over both legs − charges per unit from `ml_pipeline/costs.py` for
  each leg (dated STT 0.15 % on the sale value, brokerage ₹20 × 2 per leg, exchange, SEBI, GST, stamp on the buy).
- If K's CE or PE series is missing on a day, the day is skipped and counted (Breeze strikes cover the day's range
  ± 1 strike, so K should always exist; a skipped day is reported, never filled).
- **Two primary variants:** s = 0.25 (SL25) and s = 0.50 (SL50). Bonferroni for two → one-sided 1.25 % points.
- Description only (not candidates): no stop; s = 0.25 with ±₹0.30 half spread; s = 0.50 with ±₹0.30.

**Stage 1 — development (one run).** Breeze 1-s days 14 May – 31 Aug 2026 with `_complete` (the original download; the
Part BA extension days ≤ 12 May 2026 are NOT read — kept clean for Part BC-2; Reserve-A and Reserve-B not read).
A variant PASSES development if ALL hold:
1. mean net per unit per day > 0;
2. day-bootstrap (2,000 resamples, seed 7) one-sided 1.25 % point > 0;
3. mean > 0 in at least 3 of the 4 calendar months (May partial counts);
4. mean still > 0 with ±₹0.30 half spread.
If both pass, the one with the higher mean goes to Stage 2. If none passes → **NO_GO**: the idea closes, Reserve-A
stays unopened.
Also reported: per month, share of days with a leg stopped, worst day per lot, longest losing streak, max drawdown per
lot, expiry-day vs other days (description only).

**Stage 2 — validation on Reserve-A (one run, only after a Stage 1 pass).** Breeze 1 Sep – 24 Nov 2026, the chosen
variant, the same code and numbers. **PASS** = mean net per unit per day > 0, one-sided 2.5 % day-bootstrap point
> 0, mean > 0 in at least 2 of the 3 months (Sep, Oct, Nov), and still > 0 with ±₹0.30. Reserve-A is then spent.

**After a PASS (nothing goes live without the owner's yes).** A paper "P3" version in the live engine using the
recorder's real bid/ask, judged on 20 recorder sessions with the same rule (mean > 0, 2.5 % point > 0) before any
real-money discussion. The owner must also check the margin for selling a straddle with Angel (selling needs far more
capital than buying; a protective far-strike buy lowers it — testable only on the recorder, whose strikes are not
chosen after the fact).

**Honest limits written now.** Breeze bars have no bid/ask (hence ±₹0.15 and the ±₹0.30 check); a 1-s close can jump
past a stop (the ₹0.50 slip); a naked short straddle has a large worst day — Stage 1 reports it; a gap/crash beyond
the stop is possible in live trading. Part BC's short-hold numbers are context, not part of this test.

**Code / outputs.** `ml_pipeline/research/short_straddle/short_straddle.py` (reads Breeze via `history_bench.read_day`
and `synthetic_forward`, read-only; never opens FUT files), synthetic tests `tests/test_short_straddle.py`. Writes
only `data/research_part_bf/` and `ml_pipeline/research/short_straddle/part_bf_dev_report.json` /
`part_bf_validation_report.json` (each written once; the run refuses if its report exists). Refuses 09:00–15:45 on
weekdays. The live app, AE, AH, BE, BC-2 and ATC are not touched.


### Part BF — RESULT (Stage 1 run 14 Dec 2026, 15:54, exactly once; `part_bf_dev_report.json`): **NO_GO**

75 days (14 May – 31 Aug 2026; 24 Aug skipped, strike 24,350 missing). Mean credit ₹275 per unit (both legs).

| variant | mean net / unit | per lot / day | 1.25 % point | months > 0 | win days | worst day / lot | max DD / lot | wide spread |
|---|---|---|---|---|---|---|---|---|
| SL25 (stop at +25 %) | −2.27 | −₹148 | −12.67 | 1 of 4 | 56 % | −₹6,743 | ₹20,960 | −2.75 |
| SL50 (stop at +50 %) | +0.29 | +₹19 | −9.48 | 2 of 4 | 65 % | −₹9,182 | ₹16,512 | −0.21 |
| no stop (description only) | +5.17 | +₹336 | −5.73 | 4 of 4 | 73 % | −₹11,832 | ₹14,511 | +4.57 |

Neither candidate passes (SL25 fails every check; SL50 has mean > 0 only). **NO_GO; Stage 2 never runs; Reserve-A
stays unread for this question.** Stops hurt: a leg was stopped on 84 % (SL25) / 45 % (SL50) of days and the stopped
leg's loss outweighed the kept decay. The no-stop figure is positive in every month but its bootstrap point is below
0 and its worst day is −₹11.8k per lot; it was description only and is not a result.

Data note (found after the run, changes no number): on expiry Tuesdays the Breeze folders hold only the NEXT week's
contract (`history_bench.read_day` takes the nearest expiry present ≥ day), so on those days the straddle was the
next-week one, and the expiry-day split came out empty (`expiry_days: null`). The expiring contract was never in the
download.

## Part BG — Pre-registration: the app sells the ATM straddle OVERNIGHT (close → next open) (14 Dec 2026, about 13:10, during the session; owner's goal "baba tu na application la profit denara banav" and "continue analyse … every thing what u can do"; research only; committed BEFORE any Part BG code is written and before any option_eod close→open number is computed)

**Why (written before any number).** Bhat, Pandey and Rao (Journal of Futures Markets 44(8), 2024, "The asymmetry in
day and night option returns", NIFTY options) report that short NIFTY option positions earn their premium mainly
OVERNIGHT, while intraday short-option returns are negative. If so, Part BF (09:20 → 15:15) may earn little, and the
place to look is a straddle sold at the close and bought back at the next open. Public 2026 backtests (TradesViz,
seen 14 Dec after Part BF was committed) show an intraday 09:20 short straddle positive for Jun–Dec 2026 with costs
modelled lightly — context only; Part BF's rules were already fixed.

**Data.** `db/custom.db` table `option_eod` (NSE bhavcopy, every strike and expiry; open/high/low/close/volume; 380
days 2 Jun 2025 – 10 Dec 2026). Read-only. No other input.

**Trade (fixed).** For each trading day t with a next trading day t+1 in the table:
- Expiry = the nearest NIFTY expiry strictly after t (an expiring contract cannot be held overnight).
- Strike K = the 50-point strike nearest to `underlying` (NIFTY close) on day t.
- Sell CE and PE at day-t `close` − ₹0.25 each; buy both back at day-(t+1) `open` + ₹1.00 each (the open is a first
  trade with wide spreads, hence the larger cost).
- Net per unit = (sale − buy-back) over both legs − charges per unit per leg from `ml_pipeline/costs.py` at day t's
  rate (lot from the row: 75 before 2026, 65 after).
- A night is skipped (and counted) if either leg's close on t or open on t+1 is 0/missing, or either leg's t+1 volume
  is 0. Never filled.
- One primary variant → one-sided 2.5 % points. Description only: close → next CLOSE (same contract, the day held
  too); buy-back cost +₹2.00 instead of +₹1.00; expiry-eve nights vs others; weekend nights vs others.

**Stage 1 — development (one run).** Nights with t in 2 Jun 2025 – 31 Dec 2025. PASS if ALL hold: mean net per unit >
0; night-bootstrap (2,000, seed 7) one-sided 2.5 % point > 0; mean > 0 in at least 5 of the 7 months; mean still > 0
with the +₹2.00 buy-back cost. Else **NO_GO**, the idea closes and Stage 2 never runs.

**Stage 2 — validation (one run, only after a Stage 1 pass).** Nights with t in 1 Jan 2026 – the last day in the
table. PASS = mean > 0, one-sided 2.5 % point > 0, mean > 0 in at least 7 of the months with ≥ 10 nights, and > 0
with +₹2.00. (These close→open option returns have not been computed by any earlier Part; earlier Parts used
option_eod only for OI/positioning.)

**After a PASS.** Forward paper check on recorder sessions (real bid/ask at 15:15–15:29 and 09:15–09:20, 20 nights) and
the owner's margin check before any real-money talk. Overnight gap risk is the point of the premium: the worst night
and max drawdown per lot are reported and must be shown to the owner.

**Code / outputs.** `ml_pipeline/research/short_straddle/overnight.py` + synthetic tests in
`tests/test_short_straddle_overnight.py`. Writes only `data/research_part_bg/` and `part_bg_dev_report.json` /
`part_bg_validation_report.json` beside the code (each once). Refuses 09:00–15:45 on weekdays. The live app, AE, AH,
BE, BC-2, BF and ATC are not touched.

### Part BG — RESULT (Stage 1 run 14 Dec 2026, 15:53, exactly once; `part_bg_dev_report.json`): **NO_GO**

147 nights (2 Jun – 31 Dec 2025), none skipped. Mean net **−₹0.77 per unit = −₹55.6 per lot per night**; one-sided
2.5 % point −₹4.28 per unit. Months positive **3 of 7** (Jun +11.4, Aug +0.7, Nov +3.2; Jul −1.8, Sep −7.4, Oct −1.3,
Dec −8.8). Win share 49 %. Worst night −₹10,795 per lot, best +₹6,520, max drawdown ₹31,369 per lot, longest losing run
7 nights. With the +₹2.00 buy-back cost: −₹2.77 per unit. Every pass check failed → **NO_GO; Stage 2 never runs**
(the 2026 nights stay unread for this question).

Description only (no claim, not tested): close → next CLOSE +₹11.53 per unit (the day held too); expiry-eve nights
+1.18 vs other nights −1.29; weekend nights +0.97 vs weekday nights −1.31. The published overnight premium (Bhat,
Pandey & Rao 2024) does not survive an executable buy-back at the next open on 2025 data. The close → next-close
figure is a hint only; it would need its own pre-registration on data not yet used for it.

### Owner recheck, 14 Dec 2026 evening ("recheck everything … i want result") — findings and ONE Reserve-A check (fixed before running)

Recheck (read-only, independent code in the session scratchpad):
- Part BF recomputed with my own reader, ATM rule and cost formula: SL25 −₹126, SL50 +₹3, no stop +₹276 per lot
  per day (report: −148 / +19 / +336). The code is confirmed; the small gaps come from the ATM rule.
- The bhavcopy `open` of an option sits above tradeable 1-s prices: on 40 overlap days the first-minute gap is
  CE +4.6 / PE +2.9 per unit above the 1-s first bar, and +4.7 / +4.1 above the 09:16 price. **Part BG bought back at
  that open, so its loss is overstated.** With real 1-s prices (May–Aug 2026, 35 nights, sell 15:29:59, buy back
  09:16 + ₹1.00): +₹150 per lot per night, 3 of 4 months. 2025 has no 1-s data, so BG's 2025 test cannot be redone.
- The daily open → close straddle sale on bhavcopy (+₹1,140 per lot per day) is inflated by the same open bias.
  With 1-s prices, 09:16 → 15:29:59: +₹440 per lot per day, 71 % winning days, 4 of 4 months, worst −₹12.8k (times
  picked after seeing the data, so description only).

**One Reserve-A check (this paragraph is committed before the run).** Rule = Part BF's own "no stop" variant,
exactly as coded (`day_trade(..., s=None)`: ATM from the synthetic forward at 09:20, sell CE + PE at 09:20 close −
₹0.15, buy back at 15:15 close + ₹0.15, dated charges, 1 lot = 65). Days: Reserve-A, 1 Sep – 24 Nov 2026, read once.
PASS if ALL hold: mean net > 0; day-bootstrap (2,000, seed 7) one-sided 2.5 % point > 0; mean > 0 in at least 2 of
the 3 months; mean > 0 with the ±₹0.30 half spread. Description only: 09:16 → 15:29:59 on the same days; worst day,
drawdown. A PASS means a paper trial on the app with the owner's capital and margin check, never real money first.
Reserve-A is then used up for this rule.

**Reserve-A RESULT (run 14 Dec 2026, about 16:45, once; `part_bf_nostop_reserveA_report.json`): FAIL.** 56 days,
1 Sep – 24 Nov 2026, none skipped, mean credit ₹299 per unit. Mean **−₹855 per lot per day**; 2.5 % point
−₹1,890; months Sep −₹61, Oct −₹996, Nov −₹1,780 per lot per day (0 of 3 positive); 57 % winning days; worst day
−₹15,659; max drawdown **₹51,886 per lot**; wide spread −₹894. Cross-check on bhavcopy for the same months
(open → close, inflated by the open bias): −₹1,338 per lot per day, Oct −₹2,947, so the loss is in the market and
is not a data fault. **Conclusion:** selling the daily ATM straddle without a stop earns in calm months and gives it
back, and more, in volatile ones (Sep–Nov 2026). It is not a dependable edge, and Reserve-A is now used up for it.

## Part BI — selling search on closes only (14 Dec 2026, about 17:40; owner: "now find a method that actually gives profit"; rules fixed in `ml_pipeline/research/option_selling/close_to_close.py`, committed BEFORE any number)

Four fixed candidates, each sold at the close and bought back at the next close (bhavcopy closes only, because the
open is biased): A straddle, B iron fly (wings ±300), C straddle with a VRP filter, D iron fly with a VRP filter.
The VRP filter sells only when the straddle is rich against the last 10 days' real moves (above its own previous
40-night median). Fills are ±₹0.25 per leg, dated charges. Dev (Jun 2025 – Mar 2026) picks one candidate: mean > 0,
≥ 60 % of months positive, then the best mean/stdev. Holdout (Apr – Dec 2026, once): mean > 0, bootstrap 2.5 % > 0,
≥ 5 of 8 months positive, mean > 0 with ±₹1.00 fills. Known contamination: Apr–Dec 2026 open→close and Sep–Nov
straddle results were seen today (other holds, other prices); close→close numbers were not.

### Part BI — RESULTS (14 Dec 2026, about 17:50; `part_bi_dev_report.json`, `part_bi_holdout_report.json`)

Dev (Jun 2025 – Mar 2026, per lot per night): A straddle +₹223 (7 of 10 months, worst −₹28.8k, DD ₹87.7k); B iron
fly −₹394; C straddle with VRP +₹213 (73 nights); D iron fly with VRP −₹473. Chosen: A.
Holdout (Apr – Dec 2026, once): A **+₹439 per night, total +₹75,532 over 172 nights, 70 % winning nights, 5 of 8
months positive (Oct −₹1,429, Nov −₹1,720), +₹244 at ±₹1.00 fills, bootstrap 2.5 % −₹406 → FAIL** (confidence check
only). DD ₹83.6k, worst night −₹21.1k.
Description (found after the holdout, so not a result): almost all of A's profit comes from nights where the next
trading day is the expiry. Dev 43 such nights +₹844 each (+₹36.3k) vs 164 other nights +₹60. Holdout 36 nights
+₹1,979 each (+₹71.2k) vs 136 other nights +₹31. A 1-s recheck (May–Nov, +₹1,022 per night on non-expiry-eve nights)
is biased upward: nights whose strike is missing from the next day's Breeze folder (big moves) drop out. Not used.

## Part BJ — Pre-registration: sell the ATM straddle on the night before expiry, on NEVER-SEEN data (14 Dec 2026, about 17:55; committed BEFORE the data is downloaded)

**Data:** NSE F&O bhavcopy (UDiFF, free public archive, the app's own `option_history.load_bhavcopy`), 8 Jul 2024 –
30 May 2025. It has never been loaded into this project. NIFTY weekly expiry was then on Thursday.
**Trade:** each night t whose next trading day in the table is an expiry date e of NIFTY options. Sell CE + PE of
expiry e at K = the 50-point strike nearest the NIFTY close on t, at close(t) − ₹0.25 each. Buy back at close(e) +
₹0.25 each. Dated charges (`costs.py`, STT 0.0625 % before 1 Oct 2024, then 0.10 %), lot from the row. A night is
skipped if a leg's close is 0 or its volume is 0 on either day.
**PASS (one run, once):** mean net per lot > 0; night-bootstrap (2,000, seed 7) one-sided 2.5 % point > 0; mean > 0 in
at least 60 % of months with ≥ 3 nights; mean > 0 with ±₹1.00 fills. Reported: nights, mean, total, win share,
worst night, max drawdown per lot. About 45 nights expected, so a real but noisy edge can still fail the bootstrap.
**After a PASS:** a paper forward run in the app (one trade a week, real bid/ask at 15:25 → next day 15:25) and the
owner's margin check (expiry-day margins are higher). Never real money first.

**Part BJ — CANCELLED, never run (14 Dec 2026, about 18:45).** The owner is an option BUYER only ("I am buyer bro not
a seller"). All selling research (BF, BG, BI, BJ) is closed. `expiry_eve.py` was committed (8a6cac5) but never run, and
no `part_bj_report.json` exists. The bhavcopy for 8 Jul 2024 – 30 May 2025 is in `option_eod`. It is kept only as
unseen data for future BUY-side tests. What the selling results mean for a buyer: an ATM CE + PE held overnight loses to
time decay on average, especially into expiry day (about −₹844 to −₹1,979 per lot on expiry eve). Buy-side holds should
stay intraday.

## Part BK — Pre-registration: BUY ATM CE + PE together when the 10-min range warning is ON (14 Dec 2026, about 18:55; owner: "Yes, test it"; committed BEFORE the run)
- **Rule:** Part BC-2 unchanged (90th-percentile threshold from the previous month; CE + PE bought at close + 0.15,
  sold after 15 / 20 min at close − 0.15). Charges now use dated `costs.py` (STT 0.15 %; BC used 0.10 %).
- **Days (declared change from BC-2):** Breeze 1 Sep – 24 Nov 2026 (56 days). August only sets September's
  threshold. Reserve-A was opened before only for BF's close → next-day selling check. It was never used for intraday
  buying, so this rule could not have been tuned on it. The BC-2 extension days stay untouched.
- **GO:** mean net > 0, day-bootstrap 5 % > 0, more than half of the months > 0. Also shown: one-position-at-a-time
  trades in ₹ per lot. A GO would go to a paper forward run on the app only with the owner's yes.
- Code: `ml_pipeline/research/chain_anatomy/straddle_buy_bk.py`, one run.

### Part BK — result (14 Dec 2026, about 19:00; single run, `part_bk_report.json`): **NO_GO**
- Warning ON, per lot of CE + PE: 15 min −₹150 (bootstrap 5 % −₹176), 20 min −₹144 (−₹178). Every month lost (Sep, Oct,
  Nov), and OFF was a little worse (−₹187 / −₹189).
- As the app would trade it (one position at a time): 15 min, 508 trades, 25 % winners, −₹139 each, **−₹70,634 in 56
  days**; 20 min, 423 trades, 26 % winners, −₹137 each, −₹58,066.
- Reason: the two legs cost about ₹140 per lot (charges plus spread). The move in 15–20 minutes, even when the warning
  is on, gives back about ₹0 before costs. This matches Part N (25 Nov) and Part BC (10 Dec). Buying both legs to avoid
  picking a direction does not pay on NIFTY. The idea is closed for new work. BC-2 still runs once, as fixed, when its days exist. Three
  independent data sets already give the same answer.

## Part BL — Pre-registration: BUY one ATM CE or PE for 1–5 days on a daily index signal (14 Dec 2026, about 19:20; owner: "find another buying method that gives profit"; committed BEFORE any number)
- **Why new:** every earlier buy test held 2–120 minutes. There the ₹70–140 charges are as big as the whole move
  (R1, R9). A 1–5 day hold faces the same charges against 100–300 point moves, and theta becomes the hurdle instead.
  Never tested before, because real daily option prices for 2024–26 only became complete today.
- **Signals at close t (index close from the bhavcopy):** MOM5 and MOM20 (follow the last 5 / 20 days: up → CE, down
  → PE); REV1 and REV5 (the opposite). Holds of 1, 3 and 5 trading days, giving 12 candidates. Baselines: always CE,
  always PE.
- **Trade:** ATM (nearest 50) of the nearest expiry that falls AFTER the exit day, so a position is never held into
  expiry day. Buy at close + ₹0.50, sell at close − ₹0.50. Dated charges, results per 65 units. One position at a time.
- **Dev 2 Jun 2025 – 31 Mar 2026** picks ONE candidate: mean > 0, ≥ 60 % of months > 0, beats both baselines, best
  mean/stdev. **Holdout, one run:** A = 8 Jul 2024 – 30 May 2025 (never used) and B = 1 Apr – 10 Dec 2026. **PASS** =
  in each holdout, mean > 0 and above both baselines; pooled bootstrap 2.5 % > 0; pooled mean > 0 with ±₹2.00 fills.
- **Scope note:** a 1–5 day hold is outside the 2–20 minute scalping scope. Even after a PASS, nothing goes into the
  app without the owner's yes. Code: `ml_pipeline/research/swing_buy/daily_signal.py`.

### Part BL — development result (14 Dec 2026, about 19:25; single run, `part_bl_dev_report.json`): **NO_GO**, so the holdout is not run
- No candidate met the rule. In 2 Jun 2025 – 31 Mar 2026, always-CE lost (−₹847 / −₹2,210 / −₹4,336 per 65 units at
  1 / 3 / 5 days) and always-PE gained (+₹238 / +₹1,065 / +₹1,059). That was the period's drift (R5).
- Follow signals (MOM5 / MOM20) lost at 1 and 3 days. The only positive ones, REV1 3-day (+₹1,044) and REV5 3-day
  (+₹552), did not beat always-PE, were positive in only 4 / 10 and 7 / 10 months, and had worst trades of
  −₹22–24k. Win rates were 29–45 %.
- Reading: over 1–5 days the theta and the occasional gap against the position cost as much as the charges did
  intraday. A simple daily direction signal on NIFTY is no better than the period's drift. The 2024–25 holdout stays
  unused.

**Part BA — history phase added (15 Dec 2026, owner: "Yes, start it").** `breeze_history extend` now downloads the 174
extension days first, then 222 days from 8 Jul 2024 to 30 May 2025 (`HISTORY_RANGE`). Expiries come from the NSE
bhavcopy now in `option_eod` (Thursday weeklies, the next weekly on expiry day as before). These days have no candles,
so each day's strike range comes from one Breeze 1-minute NIFTY index call, kept as `IDX_1m.csv.gz`. Reserve-A and
Reserve-B are untouched. BC-2 still uses only the 174 extension days. The history days are development data for new
buy-side work; any test states its day set before it runs. Total about 396 days ≈ 19 daily free batches, each needing
the owner's fresh Breeze session token.

## Part BM — Pre-registration: expiry-day close momentum, BUY side (15 Dec 2026, about 12:30, market open; owner: "search world wide and make app workable, do it seriously"; committed BEFORE any 2024–25 price is downloaded)
- **Worldwide search (15 Dec):** option buyers lose on average everywhere. NIFTY implied volatility is above later
  realised volatility by about 2–3 points (SSRN 7733420), and SEBI finds about 91 % of individual F&O traders lose,
  most of them option buyers. The one direction effect with a published structural cause is end-of-day momentum:
  option sellers are short gamma and hedge in the direction of the move (Baltussen, Da, Lammers and Martens 2021, JFE;
  Gao et al. 2018, JFE; an India study, ResearchGate 383567351). Part AK tested it on all days from midday and failed
  validation in 2026. New reason: gamma is largest on expiry day, and the expiry-day split was never tested.
- **Development description (looked at before this text, so a post-hoc subset of several cuts):**
  - NIFTY 5-minute candles, Jun 2025 – Dec 2026: sign(09:15 open → 15:00) = sign(15:00 → 15:25) on 60.0 % of 65
    expiry days, against 51.5 % of 233 other days.
  - Breeze 1-s, May–Nov 2026, next-week ATM, real prices, 15:00 → 15:25: expiry days 28 trades, hit 0.586, +₹162 per
    lot mean, median −₹59, win 50 %, total +₹4,545. Other days 98 trades, hit 0.534, −₹129 per lot.
  - Other cuts looked at (not used): first half-hour → last half-hour 0.508; |day move| quartiles 0.48 / 0.57 / 0.60 /
    0.49. The 15:00 → 15:25 index drift (−6.7 points) was positive in 7 of 16 months, so it is not a rule.
- **Rule, holdout, PASS:** as in `ml_pipeline/research/expiry_momentum/close_momentum.py`. Expiry days only; at 15:00,
  up from the open → buy the ATM CE, down → the ATM PE, of the next weekly expiry. Buy at 15:00 + ₹0.25, sell at 15:25 −
  ₹0.25, dated charges, ₹ per 65 units. The holdout is the 47 expiry days 11 Jul 2024 – 29 May 2025 (never used). They
  are fetched from free Breeze (about 9 calls a day) and evaluated ONCE. PASS = index hit ≥ 0.55, mean > 0,
  bootstrap 10 % point > 0, and mean > 0 with ₹0.75 fills. The 0-DTE contract is reported only.
- **After a PASS:** only a paper forward run from the next expiry, and only with the owner's yes (one trade a week).
  Never real money first. **After a FAIL:** the lead is closed.

### Part BM — holdout result (15 Dec 2026, 15:41; fetched and evaluated once, `part_bm_holdout_report.json`): **FAIL**
- Fetch: all 47 expiry days, 188 one-second files, none empty, no stop (423 free Breeze calls).
- Per lot (65 units), next-week ATM, ₹0.25 fills, dated charges: **mean −₹207, median −₹250, 30 % winners, total
  −₹9,752 over 47 trades**, worst −₹1,938, best +₹4,339 (5 Dec 2024, a +220-point late rally). Bootstrap 10 % point
  −₹408; with ₹0.75 fills −₹272. 0-DTE (description only): −₹112, 15 % winners. By quarter: 2024 Q3 −₹165, Q4 +₹47,
  2025 Q1 −₹225, Q2 −₹607. All four PASS checks failed.
- **The index went the other way.** From 15:00 to 15:25 it continued the day's direction on only 13 of 47 expiry days
  (hit 0.28); on 34 it turned back. In Jun 2025 – Dec 2026 it continued on 60 % of 65 expiry days. Pooled over the
  112 expiry days it is about 46 %: no momentum. The 2026 profit was a regime, not an edge (R5).
- Context, not evidence: expiry-day trading changed in this period. SEBI's measures of 1 Oct 2024 (from 20 Nov 2024:
  bigger lots and an extra 2 % margin on short options on expiry day; from 1 Feb 2025: no calendar-spread margin
  benefit on expiry day). SEBI's interim order of 3 Jul 2025 describes one large firm moving index levels on expiry days
  in Jan 2023 – May 2025, mostly BANKNIFTY ([SEBI order](https://www.sebi.gov.in/enforcement/orders/jul-2025/interim-order-in-the-matter-of-index-manipulation-by-jane-street-group_95040.html)).
  Who trades the expiry close changes, and the direction changes with it.
- Check after the result: the option results follow the index move on nearly all days; a few one-second prices are
  noisy (12 Sep 2024: −₹1,938 with the index flat). The FAIL does not depend on them. It rests on the index-only hit
  (0.28), which no option-price error can change.
- **Decision (as pre-registered): the lead is closed.** It is not re-cut to "after mid-2025 only". That cut would be
  chosen from this result, the only clean check left is forward (one trade a week), and the 2026 evidence itself was
  thin (median −₹59). Queue items 2 (positioning-conditioned close momentum) and 3 (all-day close momentum on 2024–25)
  are dropped with it. Both rest on the same effect, Part AK already failed on all days, and the expiry day, where the
  effect should be strongest, failed here.

## Part BN — Pre-registration: one-day CE/PE buys on a daily direction rule (trend, month turn) (15 Dec 2026, about 16:30; owner: "find another buying method that gives profit"; committed BEFORE any index history is downloaded and before any 2024–26 number for these rules is computed)
- **Why this horizon (our own numbers).**
  - A 2–20 minute ATM buy needs about 60 % direction (BC, AZ).
  - A one-day buy of an ATM option that expires after the exit day loses about ₹305 per lot to time decay and
    charges. Part BL baselines at one day: always-CE −₹847, always-PE +₹238, average about −₹305.
  - A typical one-day move is about 160 points, about ₹5,200 per lot at delta 0.5. Against it, ₹305 needs only about
    53 % direction.
  - The night before expiry is the costliest night (Part BI: sellers earned +₹844 to +₹1,979 per lot on it), so this
    test never holds an expiring contract.
- **Why these two rules (worldwide evidence; never tested here).**
  - Long-horizon trend: Moskowitz, Ooi and Pedersen 2012; India: Singh et al. 2022 (JEFAS), and moving-average rules
    on NIFTY 1991–2005.
  - Turn of the month: McConnell and Xu 2008, across countries; India: Satish and Bheemanagouda 2023 (NIFTY 50,
    2007–2023) and Mangala and Sharma 2007.
  - Part BL tested only 5- and 20-day momentum on 2025–26.
- **Rules (fixed).**
  - **R-TREND:** at each close t, CE if the NIFTY close is above its 200-day simple average (including t), PE if
    below; held to close t+1.
  - **R-TOM:** CE on each of the four turn-of-month days (the last trading day of a month and the first three of the
    next); entered at the previous close, held one day. No trade on other days.
- **Stage 1 — index history, one run.**
  - Data: NIFTY 50 daily closes, 17 Sep 2007 – 28 Jun 2024. Free, Yahoo Finance `^NSEI`, downloaded only after the
    owner's yes; never used here before.
  - Measures, per rule: the daily direction hit (zero-return days left out) and the mean index return in the rule's
    direction.
  - PASS, each rule, all of:
    - hit ≥ 0.53 (TREND) or ≥ 0.55 (TOM);
    - mean ≥ +0.04 % per trade-day. This is the one-day option cost in index terms: ₹305 ÷ 65 ÷ 0.5 delta ≈ 9.4
      points ≈ 0.04 % at 24,000;
    - mean > 0 in at least 3 of 4 periods (Jul 2008–2011, 2012–15, 2016–19, 2020–Jun 2024);
    - 20-day block bootstrap (2,000, seed 7), one-sided p ≤ the Holm level for two rules (0.025, then 0.05).
- **Stage 2 — real option prices, one run, only for a rule that passes Stage 1.**
  - Data: `option_eod` (NSE bhavcopy), 8 Jul 2024 – 14 Dec 2026.
  - Trade: buy the ATM CE/PE (nearest 50 to `underlying` at t) of the nearest expiry at least 10 calendar days after
    the exit day, at close t + ₹0.50. Sell at close t+1 − ₹0.50. Dated charges (`costs.py`), ₹ per 65 units.
  - A trade is skipped (and counted) if a close is missing or zero, or its volume is 0.
  - The 200-day average uses the same Yahoo series, fetched through 14 Dec 2026 only to compute the signal. Its
    closes are checked against `underlying` (mismatches over 0.2 % reported). The rules' index results on 2024–26
    are not computed before Stage 2.
  - PASS, all of: mean > 0; mean > 0 in both halves (8 Jul 2024 – 30 Jun 2025, 1 Jul 2025 – 14 Dec 2026); mean > 0
    with ±₹1.00 fills.
  - Description only: always-CE and always-PE with the same contracts, bootstrap 5 % point, worst trade, months.
- **After a PASS.** Paper only, from the next session: one decision a day at the close, judged on 40 sessions.
  Real money is never first, and only with the owner's yes.
- **Honest limits.**
  - Stage 2 has about 600 trade-days. It can reject a bad rule but cannot prove a small edge; Stage 1 carries the
    evidence.
  - A one-day hold carries the overnight gap. A buyer's loss is capped at the premium paid.
  - Code: `ml_pipeline/research/daily_direction/daily_buy.py`, written and committed before the download.

### Part BN — results (15 Dec 2026, about 16:10; owner said "Yes, download"; Stage 1 and Stage 2 each run once): **FAIL**
- **Data.** Yahoo `^NSEI`: 4,720 daily closes, 17 Sep 2007 – 14 Dec 2026. No duplicates or zero closes; missing
  weekdays 11–21 a year (holidays). It matches `option_eod` `underlying` exactly on all 602 shared days. Two bhavcopy
  days are not in Yahoo, among them the Sunday Budget session of 1 Feb 2026.
- **Stage 1 (17 Sep 2007 – 28 Jun 2024, `part_bn_stage1_report.json`).**
  - R-TREND: **FAIL**. 3,912 days, hit 0.521, mean +0.019 % a day (needs +0.04 %), positive in 2 of 4 periods,
    p 0.185.
  - R-TOM: **PASS**. 805 turn days, hit 0.552, mean +0.163 % a day. By period: 2008–11 +0.32 %, 2012–15 +0.11 %,
    2016–19 −0.02 %, 2020–Jun 2024 +0.28 %. Bootstrap p < 0.001.
- **Stage 2 (real option prices, 8 Jul 2024 – 14 Dec 2026, `part_bn_stage2_report.json`): R-TOM FAIL.**
  - 115 trades: **mean −₹838 per lot, median −₹2,034, 39 % winners, total −₹96,340**; worst −₹17,466 (27 → 30 Mar
    2026, index −2.1 %).
  - First half (Jul 2024 – Jun 2025) −₹1,753; second half −₹250. With ±₹1.00 fills −₹903. Every check failed.
  - In 2024–26 the turn days averaged −0.01 % (up on 46 %), against +0.16 % in 2007–24: the effect was not there.
  - Check: the option result follows the index move on 89 % of trades.
- **The buyer's cost of time (description, same contracts, every day 2024–26).** Always-CE −₹387 per lot a day;
  always-PE −₹129. A 2-week ATM option held one day costs about ₹260 a day with no direction view.
- **Decision.** Part BN is closed. No forward test. A 17-year pattern that is absent in 2024–26 is the same lesson as
  Part BM: in today's NIFTY, old calendar and flow patterns do not carry over. Nothing goes to paper or the app.

## Part BO — Pre-registration: one-day CE buys after panic days, losing streaks and before holidays (15 Dec 2026, about 16:20; owner: "navin navin try karat ja, jr paas zali tarach add kr"; committed BEFORE any number for these rules is computed)
- **Why.** A one-day buy needs only about 53 % direction (Part BN). Three daily effects with a structural reason,
  never tested here (checked in FAILED_EXPERIMENTS, SCALP_RESEARCH, CANDIDATE_QUEUE):
  - after a panic day, prices bounce because liquidity providers are paid for absorbing forced selling (Nagel 2012,
    RFS: short-term reversal is strongest when volatility is high);
  - after a losing streak, investors overreact and the index tends to bounce (De Bondt and Thaler; daily-index
    evidence is mixed);
  - the day before a market holiday tends to be positive (Ariel 1990; Kim and Park 1994; reported for Indian
    indices).
- **Rules.** Each is a CE bought at close t and sold at close t+1.
  - **R-DROP:** day t's return ≤ −1.5 × the standard deviation of the 20 daily returns before day t.
  - **R-STREAK:** day t is at least the 4th down close in a row.
  - **R-PREHOL:** day t+1 is the last trading day before a weekday market holiday. Holidays come from the trading
    calendar; NSE publishes them a year ahead.
- **Stage 1 — index history, one run.** Yahoo `^NSEI`, entries 17 Sep 2007 – 27 Jun 2024. These rules were never
  computed on it; earlier checks only listed six days with moves over 8 %. PASS, each rule, all of:
  - hit ≥ 0.55;
  - mean ≥ +0.06 % per trade. This is the measured one-day cost of a 2-week ATM CE (Part BN: −₹387 per lot a day
    while NIFTY rose about 0.01 % a day);
  - mean > 0 in at least 3 of 4 periods (Jul 2008–2011, 2012–15, 2016–19, 2020–Jun 2024);
  - 20-observation block bootstrap (2,000, seed 7), one-sided p ≤ the Holm level for three rules (0.0167, 0.025,
    0.05).
- **Stage 2 — real option prices, one run, only for a rule that passes Stage 1.**
  - Data: `option_eod`, 8 Jul 2024 – 14 Dec 2026. Signals use the official closes (Yahoo before, `underlying` after).
  - Contracts and costs as in Part BN: ATM nearest 50 to `underlying`, the nearest expiry at least 10 days after the
    exit day, close ± ₹0.50, dated charges, ₹ per 65 units.
  - PASS, all of: at least 20 trades (fewer → TOO_FEW, not a pass); mean > 0; mean > 0 in both halves (to 30 Jun
    2025, and after); mean > 0 with ±₹1.00 fills.
- **After a PASS.** Main-session re-check, then the app adds it as a PAPER signal (the owner pre-approved adding
  passed methods, 15 Dec). Real money only with the owner's yes.
- **Code.** `ml_pipeline/research/daily_direction/daily_events.py` (reuses Part BN's tested helpers); tests in
  `tests/test_daily_events.py`.

### Part BO — results (15 Dec 2026, about 16:25; Stage 1 and Stage 2 each run once): **FAIL**
- **Stage 1 (2007–2024, `part_bo_stage1_report.json`).**
  - R-DROP: FAIL. 293 trades, hit 0.526, mean +0.002 %, p 0.48.
  - R-STREAK: FAIL. 251 trades, hit 0.470, mean +0.003 %.
  - R-PREHOL: **PASS**. 248 trades, hit 0.621, mean +0.225 % a day, positive in all 4 periods, p < 0.001.
- **Stage 2 (real option prices 2024–26, `part_bo_stage2_report.json`): R-PREHOL FAIL.**
  - 34 trades: **mean −₹2,280 per lot, median −₹3,073, 24 % winners, total −₹77,520**.
  - First half +₹193; second half −₹3,811. With ±₹1.00 fills −₹2,345.
  - In 2024–26 the pre-holiday day rose on only 35 % of occasions and averaged −0.18 %. The effect reversed.
  - Check: option results follow the index (+1.9 % → +₹15,584; −2.1 % → −₹17,466).
- **Decision.** Closed; nothing goes to the app.
- **Lesson.** This is the third pattern in one day (BM expiry close, BN month turn, BO pre-holiday) that held for years
  and broke in 2024–26. History-only evidence is not enough for NIFTY now. Any new idea should be judged first on
  recent data (2024–26 development, then forward).

## Part BP — Pre-registration: expiry-day settlement-average buy (15 Dec 2026, about 16:35; owner: "find new idea or algorithm for profitable trade buy"; committed BEFORE any option price at the decision times is read)
- **Why (a settlement rule, not a forecast).** Expiring NIFTY options settle on the index value built from the
  constituents' 15:00–15:30 average prices, not on the last price.
  - **2024–25:** this value was the official close. Checked on 143 non-expiry days (Nov 2025 – Jul 2026), none of
    them test days:
    - the mean of the 1-minute bars 15:00–15:29 was within 1.3 points of the official close (median; p90 4.3);
    - the last price was 8.9 points away (p90 29.6).
  - **3 Aug – 6 Dec 2026:** expiry settled on the closing-auction price.
  - **From 7 Dec 2026 (rules in force now):**
    - settlement is again the index value from the constituents' 15:00–15:30 VWAPs;
    - expiring index contracts stop trading at 15:30;
    - the exchange publishes an indicative value during the window.

    The official cash close now comes from the auction and differs from settlement (Dec 2026 closes in `option_eod`
    are 46–89 points off the 15:00–15:29 bars on some days). Sources are in RESEARCH_LOG, 15 Dec.
  - **The edge, if any.** At 15:20 two thirds of the average is already fixed. If the index moved after 15:00, the
    settlement value of the ATM CE/PE differs from what the live index shows. A buyer who pays less than the
    settlement value earns the gap. Buy only, nearest ATM, about 10 minutes to settlement.
- **Data (one run).**
  - The 47 NIFTY expiry days with Breeze 1-second bars of the expiring ATM CE and PE: `data/breeze_bm`, 11 Jul 2024 –
    29 May 2025, one strike a day (the 15:00 ATM), 15:00:00–15:25:00.
  - Breeze 1-minute index bars: `data/breeze_1s/<day>/IDX_1m.csv.gz`.
  - Settlement = the official close in `option_eod.underlying` (the 2024–25 rule).
  - **Seen before this pre-registration:** the first and last two rows of CE 24350 on 11 Jul 2024 (₹7.00 at 15:00,
    ₹0.10 at 15:25), that day's index file, and the official closes of 11 Jul 2024 and 9 Jan 2025. Nothing else
    from the 47 days. The next-week files in the same folders are not read.
- **Rule at decision time T.** Primary T is 15:20; the second is 15:25.
  - Settlement estimate F = (sum of the typical prices (H+L+C)/3 of the 1-minute bars 15:00 … T−1 + the minutes left
    to 15:30 × the last bar's close) / 30. A missing bar means no trade that day.
  - Leg price = the last 1-second close with volume > 0 at or before T, at most 10 s old; otherwise the leg is
    skipped.
  - Edge (intrinsic value at F only, no time value, so conservative):
    - CE = max(F − K, 0) − (price + ₹0.15);
    - PE = max(K − F, 0) − (price + ₹0.15).
  - Buy the leg with the larger edge if it is at least ₹5 a unit (about the p90 of the estimate's error). One trade
    per day per T, held to settlement.
- **Result per trade (₹ per 65 units).**
  - (settlement value − price − ₹0.15 − charges) × 65.
  - Charges = `costs.charges_per_unit(buy, settlement value, day)`, plus exercise STT of 0.125 % of the settlement
    value where that exceeds the dated sale STT.
  - Worse-fill check: ₹0.50 instead of ₹0.15.
- **PASS (per decision time), all of:**
  - at least 20 trades (fewer → TOO_FEW, not a pass);
  - mean > 0;
  - mean > 0 in both halves (expiries to 31 Dec 2024; then 2025);
  - mean > 0 with ₹0.50 fills;
  - bootstrap over trades (10,000 draws, seed 7): one-sided p ≤ the Holm level for two times (0.025, then 0.05).
- **Also reported (no effect on the verdict).**
  - For every usable day and both legs: settlement value − price at T. Does the screen price follow the average or
    the last price?
  - Official close vs the 15:00–15:29 average on the 47 days.
- **After a PASS.**
  1. Re-check in the main session.
  2. Forward paper check on live expiry Tuesdays with the recorder's real bid/ask. Today's rule publishes an
     indicative settlement value, which may close the gap.
  3. The app adds it as a PAPER signal; the owner pre-approved adding passed methods on 15 Dec.

  Real money only with the owner's yes.
- **After a FAIL.** Closed; nothing goes to the app.
- **Code.** `ml_pipeline/research/expiry_settlement/settle_avg.py`; tests in `tests/test_expiry_settlement.py`.

### Part BP — result (15 Dec 2026, about 16:40; run once, `part_bp_report.json`): **FAIL (TOO_FEW)**
- **The settlement rule is real but already priced.**
  - On the 47 expiry days the official close was within 1.8 points of the 15:00–15:29 average (median; p90 5.0),
    while the last price was 15.5 points away (p90 45.2).
  - At 15:20 the screen price of the expiring ATM CE/PE already matched its settlement value. Settlement value minus
    price averaged −₹0.47 (CE) and +₹0.12 (PE) a unit over 45–46 days.
- **Trades.**
  - 15:20: only 2 of 47 days had a gap ≥ ₹5. Both won (+₹289 and +₹313 per lot), but 2 trades are not a method.
  - 15:25: 1 trade, +₹53.
  - Both TOO_FEW, so the verdict is FAIL.
- **Data note.**
  - From 7 Dec 2026, `option_eod.settle` on expiring rows holds the final settlement price. On 8 Dec it was
    25,930.51, against a 15:00–15:29 average of 25,930.70 and the official (auction) close of 25,935.35.
  - On expiry days after 3 Aug 2026, use `settle`, not `underlying`, for the settlement value.
- **Decision.** Closed; nothing goes to the app.

## Part BQ — Pre-registration: closing-auction buy under the first auction rules (15 Dec 2026, about 16:42; committed BEFORE any 15:15–15:30 price for it is read)
- **Why.** Since 3 Aug 2026, NSE closes F&O stocks with a closing auction.
  - Until 4 Dec it ran 15:15–15:35, while NIFTY options kept trading until 15:40.
  - From 7 Dec it runs 15:30–15:40; NIFTY options trade until 15:45, and expiring contracts stop at 15:30.

  Closing orders from index funds, ETFs and mutual funds, which need the closing price, arrive as an imbalance. The
  auction price can jump away from the last continuous price: seen in passing in Part BP's check, the official close
  was 46–76 points above the 15:29 price on 3 of 5 days, 7–14 Dec. If the jump's sign can be known before the auction
  starts, a buyer who holds the ATM option through the auction earns it. Two hypotheses:
  - (a) a standing buy imbalance: more closing money comes in than goes out;
  - (b) the auction follows the day's move: end-of-day momentum from closing flows and short-gamma hedging
    (Baltussen et al. 2021 JFE; Bogousslavsky and Muravyev, "Who trades at the close?").
- **Data.** Breeze 1-second bars in `data/breeze_1s/<day>/`: the folder's NIFTY weekly CE/PE (ATM ± 3 strikes; the
  nearest expiry that does not expire that day) and NIFTY futures.
  - The bars end at 15:30:00, so only the first rules (auction from 15:15) can be tested on disk.
  - **Development:** 3 Aug – 30 Sep 2026.
  - **Holdout (one run):** 1 Oct – 30 Nov 2026. 1–4 Dec are left out because their official closes were seen in
    Part BP's check.
  - These days were read before for other questions: BC (to 31 Aug), AI / AJ / AK, and BK (Sep–Nov straddles). None
    looked at the 15:15 → 15:30 move.
- **Rule (each day).**
  - **Entry at 15:14:59**, the last second before the auction:
    - the ATM strike is the strike whose CE and PE last prices are closest (each at most 10 s old, volume > 0);
    - buy at the last price + ₹0.15.
  - **Exit at 15:29:59:** the same contract's last price (at most 10 s old) − ₹0.15, at least ₹0.05.
  - **V1 ALWAYS_CE:** buy the CE every day.
  - **V2 DAY_DIR:** buy the CE if the future at 15:14:59 is above its 09:15:59 price, the PE if below, and nothing if
    equal.
  - Results in ₹ per 65 units with dated charges (`costs.charges_per_unit`). Worse-fill check: ±₹0.50.
- **Stage 1 (development).**
  - A variant passes if all of these hold:
    - at least 30 trades;
    - mean > 0;
    - mean > 0 with ±₹0.50 fills;
    - one-sided bootstrap p over days (10,000 draws, seed 7) at or below the Holm level for two variants (0.025,
      then 0.05).
  - If both pass, the one with the lower p goes on to Stage 2.
  - If neither passes: FAIL, and the holdout stays unread.
- **Stage 2 (holdout, one run, the chosen variant only).** PASS needs all of these:
  - at least 20 trades;
  - mean > 0;
  - mean > 0 in both halves (by date);
  - mean > 0 with ±₹0.50 fills.
- **After a PASS.** That proves only the first rules. Today's rules (auction 15:30–15:40) need their own forward check
  with data after 15:30 (a free Breeze download or a recorder change, so the owner's yes). Only then paper, then the
  app.
- **After a FAIL.** Closed.
- **Also reported (no effect on the verdict).** The futures move from 15:14:59 to 15:29:59 in each stage: mean, and the
  share of days it rose.
- **Code.** `ml_pipeline/research/closing_auction/auction_buy.py`; tests in `tests/test_closing_auction.py`.

### Part BQ — Stage 1 result (15 Dec 2026, about 16:44; run once, `part_bq_stage1_report.json`): **FAIL**
- **Results.** Development, 3 Aug – 30 Sep 2026, 42 days:
  - ALWAYS_CE: mean −₹301 per lot, median −₹225, 24 % winners, total −₹12,633;
  - DAY_DIR: mean −₹177 per lot, 31 % winners, total −₹7,454;
  - both stayed negative with ±₹0.50 fills, and neither passed the bootstrap check.
- **Why.** During the first auction design the future barely moved between 15:14:59 and 15:29:59: +0.16 points on
  average, up on 57 % of days. There was no standing imbalance and no follow-through of the day's move, so the 15
  minutes of time value, spread and charges were pure cost.
- **Decision.**
  - Closed. The holdout (Oct – Nov 2026) was not read and stays free for a later idea.
  - Today's auction (15:30–15:40, options to 15:45) cannot be tested on disk: the Breeze bars end at 15:30. The
    official-close jumps seen on 7–14 Dec (3 of 5 days +46 to +76 points) are only a lead. They go to the queue with
    a data need, not to the app.
- **Note (added about 16:55).** The development window's September days, and the unread Oct–Nov holdout, lie inside
  Reserve-A (1 Sep – 24 Nov 2026).
  - Reserve-A had already been opened on 14 Dec for BF's check and for BK.
  - BQ read its September days for a different question (the 15:15 → 15:30 move). Nothing passed and nothing was
    tuned.
  - Later tests should name Reserve-A when they use it.

## Part BR — Closing auction under today's rules: development look (15 Dec 2026, about 16:55; owner: "Yes, download"): **NO_GO, closed before any forward test**
- **Data (owner's yes, free).**
  - Breeze 1-second bars 15:25:00–15:50:00 for 7, 8, 9, 10, 11 and 14 Dec 2026: the NIFTY index, the near-month
    future, and the next-week CE/PE at the three strikes nearest the 15:29 close.
  - Stored in `data/breeze_auction/`; 96 calls; code `ml_pipeline/research/closing_auction/auction_live.py`.
  - These are the days that produced the lead, so this was a development look. No rule was pre-registered and
    nothing is claimed from it.
- **Feasibility.** NIFTY options and futures trade until 15:44:59. The index shows auction prices until about 15:39
  and ends at the official close.
- **Finding: the jump is only in the cash index.**
  - Official close minus the 15:29:59 index: +75.5, +4.1, +51.7, −3.8, −20.2, +45.7 points.
  - Future from 15:29:59 to 15:44:50: +14.0, +0.9, −5.7, −19.0, −1.2, +13.5 (mean +0.4). Futures and options had
    priced the auction before it started.
  - Buying the ATM CE at 15:29:59 and selling at 15:44:50 (±₹0.15, dated charges): +274, −679, −568, −725, −247,
    +280 per lot. Mean −₹278; 2 of 6 won. The PE averaged +₹6.
- **Decision.** Closed.
  - A forward test would only measure time decay and costs, as BQ found under the first rules.
  - No daily download was set up; the download code stays for reuse.
