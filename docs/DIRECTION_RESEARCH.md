# Direction research report: why the scalping model sees movement but not direction (7 Dec 2026, night)

**Scope.** The owner asked (pasted assignment, 7 Dec 2026) for a research report **before any code change**. This is that
report.
- **Nothing in the app changed.** No app code, no running test, no recorder setting and no UI was touched.
- **Nothing is pre-registered.** Every proposal in Section 5 needs the owner's yes and its own pre-registration in
  `docs/SCALP_RESEARCH.md` before any code is written.

**Evidence.**
- Read-only diagnostics (D1–D5c) on sessions already seen:
  - 9 Part X sessions: 25, 26, 27 and 30 Nov; 1, 2, 3, 4 and 7 Dec 2026;
  - 7 of them with full order-book depth (27 Nov – 7 Dec).
- Earlier Parts of `docs/SCALP_RESEARCH.md` and the literature notes in `docs/RESEARCH_LOG.md`.
- The numbers describe these sessions. They are **not out-of-sample verdicts**, and nothing below is a trading
  recommendation.

---

## Short answer

1. **The premise needs a correction: the model mostly does not "detect movement" either.** The ranking of the Part X
   move model (leave-one-session-out) is mostly a time-of-day effect.
   - AUC 0.64 in the opening half hour (09:15–09:45). After 09:45 it is **0.50 within a session**, a coin.
   - A single number does better: realised volatility of the last 300 s (`rv300`) scores AUC 0.73 overall.
   - 13 of Part X's 14 test signals fell between 09:20 and 09:49.
2. **Direction is at chance.**
   - Leave-one-session-out accuracy on clean 40-point moves is 46.6–53.2 % across feature sets.
   - None differs from 50 %: with 232 episodes the standard error is about ±3.3 points.
   - Part Y, with the full five-level book, gave 46.9 %.
3. **Why.** The order-flow features describe what the option prices did in the last 30 seconds, and the options have
   already priced it.
   - **On the spot index, the features look useful.** They predict the next 5–120 s (7 of 7 sessions), because the
     index lags the options by 1–5 seconds.
   - **On the price we actually trade, the edge is gone.** That price is the ATM synthetic forward. After a realistic
     2-second reaction, the correlation is about 0 for the next seconds. Over the next 1–5 minutes it is slightly
     negative, a mild reversal.
4. **Money.** With option-buying payoffs (+₹23 a unit on a clean 40-point move, −₹11 on the wrong side), what decides
   the result is the share of picks that are real moves.
   - After 09:45, even **perfect** direction on every clean 40-point move would lose money with any selection we have.
     About 93 % of the picks would be non-moves, and each costs ₹2–4 a unit.
   - In the opening half hour, perfect direction would earn +₹2.79 a unit. The break-even direction accuracy there is
     **about 68 %**; we measure 47–49 %.
5. **Movement without direction cannot be monetised by option buying.**
   - Buying both the ATM CE and the ATM PE just before a clean 40-point move averages only **+₹0.54 a unit**. That is
     with perfect knowledge that the move is coming.
   - Part N (25 Nov) found the same on minute data.
6. **Data.**
   - **Resolution is not the problem.** The 1-second, five-level recording is adequate for the questions worth asking,
     and paid tick-by-tick data is not justified by the evidence.
   - **Session count is the problem.** We have 9 sessions, with 232 clean-move episodes that cluster by session.
   - **One free gap.** The average traded price (ATP) is free and not recorded.
7. **Recommendation.**
   - First build an honest measuring framework: outcomes on the tradable price, real option P&L, four outcome classes,
     NO TRADE as the default, and fixed baselines.
   - Then test only the few ideas that have a large sample or real prior evidence.
   - Realistic expectation: for now, the correct output is NO TRADE almost all of the time. A general 5-minute direction
     model at the accuracy the costs require is not supported by our data or by the literature.

---

## 1. Data, method and cost assumptions

**Recording.**
- `data/flow_1s/<day>.csv.gz` holds one row per instrument-second when the state changes; the median gap is 1.0 s.
- Instruments: the NIFTY index, VIX, 10 heavyweight stocks, and the ATM ±5 strikes of two weekly expiries.
- Futures are also recorded. They are not used in any proposal here (owner's rule, 7 Dec).
- Fields:
  - five bid/ask levels with order counts;
  - total buy and sell quantity, volume, last traded quantity and OI;
  - exchange and receive timestamps.
- The laptop receives data about **1.7 s** after the exchange timestamp (median).

**Decisions.**
- One decision every 5 seconds: about 30,000 labelled decisions over the 9 Part X sessions.
- The correlation diagnostics use the 7 full-depth sessions, from 09:30 to 14:55.

**Objective (owner's definition, unchanged).** The "Changli moment":
- UP = NIFTY rises 40 points within 5 minutes without first falling 15. The reference is the index 1 s after the
  decision.
- DOWN is the mirror image.

**The tradable price.**
- The ATM synthetic forward is F = strike + CE mid − PE mid, nearest weekly.
- A CE buyer gains when F rises, and a PE buyer when F falls. The spot index is not traded.

**Executable P&L.**
- Buy the ATM CE or PE at the ask 1 s after the decision.
- Exit at the bid 1 s after the index hits +40 or −15, or at 300 s.
- Stops fill ₹0.50 worse.
- Full charges: ₹40 brokerage per lot round trip, plus STT, exchange, SEBI, GST and stamp duty. That is about ₹0.9 a unit
  at a ₹100 premium.
- The median ATM spread is ₹0.30. 1 lot = 65 units.

**Statistics.**
- Spearman rank correlations are computed per session and then averaged; the number of sessions with a positive value
  is shown.
- Models are tested leave-one-session-out.
- An "episode" is a run of consecutive 5-second decisions with the same outcome. Neighbouring decisions share almost the
  same future, so episodes, not rows, are the real sample size.

---

## 2. Four outcome classes: are "move" and "direction" separable?

**Definitions** (from the index 1 s after the decision, within 300 s):
- **clean up:** +40 before −15.
- **clean down:** −40 before +15.
- **two-sided:** a 40-point move happened, but only after 15 points the other way.
- **no opportunity:** no 40-point move either way.

| Time of day | No opportunity | Clean up | Clean down | Two-sided |
|---|---|---|---|---|
| 09:15–09:45 | 68.1 % | 15.5 % | 12.3 % | 4.2 % |
| 09:45–11:30 | 90.0 % | 5.1 % | 3.7 % | 1.2 % |
| 11:30–13:30 | 95.2 % | 1.7 % | 2.9 % | 0.2 % |
| 13:30 onward | 94.0 % | 3.8 % | 1.9 % | 0.3 % |
| **All** | **91.7 %** | **4.0 %** | **3.5 %** | **0.7 %** |

*Share of 5-second decisions; 9 sessions.*

**Episodes.**
- 110 clean up, 122 clean down and 56 two-sided.
- The opening half hour has 49 of the 232 clean episodes (21 %), in 6 % of the decision moments.
- By session, the UP share of clean episodes runs from 0 % (2 Dec: 0 of 8) to 88 % (3 Dec: 15 of 17). 30 Nov had none.

**Payoff by class, in ₹ per unit:**

| Outcome class | Buy CE | Buy PE | Buy both (exit both at ±40 or 300 s) |
|---|---|---|---|
| Clean up | **+24.06** | −10.53 | +2.15 |
| Clean down | −11.48 | **+22.10** | −1.33 |
| Two-sided | −12.93 | −10.56 | −1.49 |
| No opportunity | −2.56 | −2.02 | −3.30 |

**What this shows.**
- When NIFTY does move 40 points in 5 minutes, 91 % of the time it goes cleanly one way. So the four classes are
  well separated in the outcomes. The difficulty is knowing in advance which class is coming.
- Buying both legs does not rescue "movement without direction": +₹0.54 a unit on average, even on the clean-move
  moments themselves.

---

## 3. Answers to the eight questions

### Q1. Why is our current model unable to predict direction?

Five reasons, each measured.

**1. The features describe the past 30 seconds of the option price, which is already traded.**
- Each signal's correlation with F's change over the **previous** 30 s is 0.56–0.87.
- With F's change over the **next** 2 s (our reaction time) it is −0.002 to 0.025.
- From 2 s to 62 s ahead it is −0.010 to −0.043 (0–3 of 7 sessions positive).
- From 2 s to 302 s ahead it is −0.041 to −0.063.
- Table A2 in the appendix has the details.

**2. The "direction information" the model sees is the spot index catching up with the options.**
- **The signals do predict the index.** Against the next 2 s of the index the same signals score 0.10–0.13 (7 of 7
  sessions), and they stay positive up to about 2 minutes.
- **The options move first.** Moves in the ATM synthetic forward are followed by the index 1–5 s later. The reverse is
  not true beyond 2 s (Table A3).
- **Stocks are no help.** The ten heavyweights move together with the index, not ahead of it.
- **Why this misleads.** The Changli label is measured on the spot index, so a model can look partly right in-sample
  without having anything tradable.
- **We have seen this before.** Part Q (Breeze, 1 Dec) found the futures → option version: the option does not "catch
  up" enough to pay ₹1–2 a unit of costs.

**3. There are too few independent events, and they cluster by session.**
- 232 clean-move episodes in 9 sessions, and the UP share swings from 0 % to 88 % by session.
- **The direction model learns which session and time it is.** Clock and day features (time since open, days to
  expiry, the day's move and range, IV levels) carry **49 %** of its split gain; futures features carry 24 %.
- **A clock/day-only model** has 49.0 % accuracy. Its accuracy on each held-out session correlates **0.61** with that
  session's UP share: it guesses the training sessions' regime, not the move.

**4. Its strongest inputs are resting quantities, which carry no forward signal.**
- The top direction features are futures resting buy-vs-sell quantity and futures OI change.
- On the options themselves:
  - level-1 book imbalance has a forward correlation of about 0;
  - total resting buy-vs-sell quantity is **contrarian**: −0.10 at 5 minutes, positive in only 1 of 7 sessions.

**5. Measured result.**
- Accuracy on clean-move decisions, leave-one-session-out:
  - 46.6 % with all 80 features;
  - 49.1 % without futures;
  - 46.8 % without futures and without clock/day;
  - 53.2 % without clock/day but with futures. That is not significant: the standard error is about ±3.3 points on
    232 episodes.
- Part Y (full five-level book, 6 sessions) scored 46.9 % (95 %: 44.7–49.1 %).
- **By time of day, accuracy jumps between 23 % and 71 % with no stable pattern.** That is what noise looks like with
  50–180 episodes per bucket.
  - The 71 % (without futures, opening half hour, 49 episodes) is the largest of 12 such numbers. It is not evidence.

**The move half is weaker than it looked.**
- Part X's own test sessions show move AUC 0.64–0.69. Leave-one-session-out over all 9 sessions it is 0.59.
- By time of day:
  - 0.64 at 09:15–09:45;
  - 0.50 at 09:45–11:30;
  - 0.40 at 11:30–13:30;
  - 0.61 from 13:30 onward.
- **After 09:45 the within-session AUC averages 0.50.**
- Plain `rv300` (the standard deviation of 1-second index changes over the last 300 s) does better.
  - AUC 0.73 overall and 0.69 after 09:45 pooled (within a session, 0.54).
  - Its top tenth after 09:45 is followed by a clean move 13 % of the time, against 6 % at random.

### Q2. What directional information are we missing or failing to use?

- **Already recorded, and already priced in by the time we can act:**
  - trade-signed flow;
  - order-flow imbalance at levels 1–5 (Part Y used all five; its accuracy was 46.9 %);
  - heavyweight stock moves;
  - the options' lead over the index.
- **Free but not recorded:**
  - ATP (average traded price), which Angel streams. It would sign multi-trade seconds better.
  - Strikes beyond ATM ±5.
- **Not available to a retail account:**
  - per-trade aggressor flags (NSE tick-by-tick, paid);
  - order additions separated from cancellations;
  - who is trading intraday;
  - detection of large parent orders.
- **Available, but daily, and unused:**
  - participant-wise OI for Client, DII, FII and Pro (the option columns only, under the no-futures rule);
  - NIFTY option OI by strike. Both cover 377 sessions in our database.
- **Honest answer.** The most likely missing ingredient is not a field. The information that predicts NIFTY's next
  minutes shows up first in the very option prices we would buy, within about 2 seconds. Our reaction (≥ 2 s, plus a
  1.7-s receive lag) puts us after it.

### Q3. Which research approaches have the strongest evidence?

| Approach | What the evidence shows | Usable for us? |
|---|---|---|
| Volatility persistence (forecasting the size of moves) | Strong and widely replicated. Ours: `rv300` AUC 0.73. | Yes, for "is there an opportunity". Not for direction. |
| Order-flow imbalance → price change (Cont, Kukanov & Stoikov 2014; multi-level OFI) | Strong at the same moment and seconds ahead; decays fast. On NSE stocks, imbalance predicts returns most strongly in the first 5 minutes and is gone within 30 (Tripathi, Dixit & Vipul 2021). | No. Ours predicts the index for 5–120 s, but the option price is flat after 2 s. |
| Deep order-book models (e.g. DeepLOB, Zhang, Zohren & Roberts 2019) | Horizons of tens of book events (seconds), liquid stocks, before costs. | No. Not 5 minutes, not retail speed. |
| Derivatives lead the cash index (e.g. Kawaller, Koch & Koch 1987; Stoll & Whaley 1990) | Strong; partly stale index prices. | No. We trade the leader; confirmed here (1–5 s). |
| Informed trading in options (Pan & Poteshman 2006) | Days ahead, stock options, non-public signed opening volume. | No. |
| Intraday momentum, first → last half hour (Li, Sakkas & Urquhart 2022; mixed in Asia-Pacific per Limkriangkrai & Chai 2023) | Moderate abroad; untested in India; changes sign by period on NIFTY. | ATC's horizon, not scalping. |
| Dealer / hedger gamma regime (Baltussen et al. 2021; Ni et al. 2021) | Moderate US evidence; contrary evidence exists; no NIFTY study. | Only as a regime filter (idea 33). |
| 5-minute OHLCV signal families and opening-range breakouts (Mesfin 2026; replications) | 0 of 14 families pass after costs; the gross ORB effect is net zero. | No. Our Parts B, D and M agree. |

**Summary.**
- The evidence supports predicting **size**.
- It supports **direction** only:
  - seconds ahead, where faster traders consume it;
  - or at a daily or regime level, with large samples and small effects.
- There is no published method for retail-speed, 5-minute index direction after costs.
- The literature details and links are in `docs/RESEARCH_LOG.md`, 7 Dec (second entry).

### Q4. Is our existing order-book data sufficient?

- **Resolution: yes, for the questions worth asking.**
  - Trade signing is coarse (Table A1):
    - every option second with volume holds more than one trade (99.9–100 %);
    - about 10 % of option volume cannot be signed;
    - additions and cancellations are not separable.
  - These limits blur the description of the last 30 seconds.
  - They do not explain the failure. The information is absent from the tradable price after 2 s, whatever its
    resolution.
- **Paid tick-by-tick data: not justified.** Three reasons:
  - every flow signal's information reaches the option price before we can act;
  - our feed already arrives about 1.7 s after the exchange, so sub-second strategies are out of reach;
  - Part Q showed that even a clean 10-second lead does not pay ₹1–2 a unit of costs.
  - Under the owner's rule (no paid services without permission), there is no evidence-based reason to ask.
- **Quantity: this is the binding constraint.**
  - Independent clean-move episodes needed to show, with 95 % one-sided confidence, that true accuracy beats a target:

| True accuracy | Target | Episodes needed |
|---|---|---|
| 60 % | 50 % | about 65 |
| 55 % | 50 % | about 270 |
| 75 % | 68 % (opening break-even) | about 104 |

  - These assume independent episodes; clustering by session makes them larger.
  - The opening half hour gives about 5 clean episodes a session. A credible opening test needs roughly 20 sessions at
    the very least, and realistically 40 or more.
- **Larger datasets we already hold:**
  - ICICI Breeze 1-second option bars: 136 usable days, no order book;
  - Angel 1-minute candles: 262 sessions;
  - participant OI and option EOD: 377 sessions.
- **Cheap improvement:** record ATP. It is free, but it is a recorder change, so it would be pre-registered like Part S2
  and made after market hours.

### Q5. How can we distinguish genuine buying pressure from misleading order-book changes?

**Measured** (CE minus PE where marked "diff"; Spearman, mean of 7 sessions):

| Signal | Type | Next 5 s of index | Next 5 min of index | Tradable F, 2→62 s |
|---|---|---|---|---|
| Aggressor share (CE − PE) | executed trades | **+0.141** (7/7) | −0.005 | −0.010 |
| Order-flow imbalance, level 1 / levels 1–5 | trades + queue depletion | **+0.159 / +0.166** (7/7) | 0.010 / 0.004 | — / −0.015 |
| Level-1 imbalance, book tilt | resting quotes | −0.001 | 0.002 | — |
| Total resting buy − sell quantity | resting quotes | 0.010 | **−0.103** (1/7) | contrarian (−0.121 at 300 s) |
| Absorption (volume without a price change) | executed, no impact | 0.005 | −0.005 | — |

- **Genuine pressure** is executed, price-moving and consistent: CE bought, PE sold, and the synthetic forward up.
- **Misleading pressure** is resting size. It can be cancelled, and large displayed size is, if anything, contrarian.
- **Practical rule for later work:**
  - count only executed, price-confirmed flow, never resting quantity alone;
  - require CE, PE and the synthetic forward to agree.
- **The catch.** Genuine pressure is in the option price within about 2 seconds (correlation with F's past 30 s:
  0.56–0.87; with F's next 2 s: about 0). Telling genuine from fake pressure explains the last 30 seconds. In our data
  it does not give a tradable 5-minute edge.

### Q6. Which experiments should be conducted first?

See Section 4 (ranking) and Section 5 (the first three, with upside, downside, data and when each answer comes).

### Q7. What changes could realistically improve directional prediction?

**Realistic** (small, measurable):
- Measure every idea on the tradable price and on real option P&L, not only on the spot index. This removes fake
  edges such as the index catch-up.
- Strip clock and day memorisation out of any direction model, and require it to beat clock-only and random-side
  baselines.
- Look only where the money can work. The opening half hour is the one window where perfect direction pays; it needs
  ≥ 68 % accuracy.
- Make NO TRADE the default. With today's numbers it is the honest output almost all of the time.
- A daily regime filter from public positioning (idea 33), if it passes.
- More sessions, which is free.

**Not realistic, and not recommended:**
- an all-day 5-minute direction model from the order book at ≥ 60 % accuracy;
- deep order-book models;
- tick-by-tick data;
- futures features (excluded by the owner's rule);
- waiting for confirmation before entering (Table A4: it does not help);
- straddles (Part N, and Section 2 above).

**My honest estimate.** The chance that any listed idea yields a tradable 5-minute direction edge within the next two
months is low: I would put it at 10–15 % at most. The measuring framework is worth building anyway, because it keeps
paper trading free of false confidence.

### Q8. How will you prove that the improvements work?

See Section 6. In short:
- pre-registration before code;
- verdicts only on sessions recorded after the commit;
- episodes and session-bootstrap confidence intervals;
- results on three levels (index label, tradable price, option P&L);
- fixed baselines;
- minimum sample sizes set in advance;
- kill rules.

---

## 4. Hypotheses ranked

Ranked by usefulness for a real CE/PE decision, data availability, cost and validation difficulty.

| # | Hypothesis | Usefulness | Data | Cost | Validation | Recommendation |
|---|---|---|---|---|---|---|
| 1 | **Outcome ledger and baselines** (tradable-price labels, option P&L, four classes, NO TRADE) | High: needed to judge anything | All recorded | Low (one reporting module) | Easy | **Do first** (E1) |
| 2 | **Options-only regime map** (idea 33 without futures columns) | Low–medium (my guess ~10 % that it shows anything) | 377 sessions in DB | Low | Medium (multiple testing; a regime is not a trade) | **Second** (E2) |
| 3 | **Opening-half-hour direction** (options and stocks only) | Medium if it exists, since this is where the economics work; low prior (Parts B/D/M, ORB evidence) | 9 opens in the book; 136 Breeze days of 1-s option bars | Medium | Hard (≥ 100 episodes, clustered) | **Third** (E3): develop on Breeze; verdict on new sessions only |
| 4 | `rv300` and time of day as the move baseline | Medium for "opportunity", none for direction | Have it | Trivial | Easy | Inside E1, reporting only (Part X unchanged) |
| 5 | Record ATP | Low for direction; better trade signs | Free (Angel) | Low (recorder change after hours) | Needs new sessions | Optional (E4), recording only |
| 6 | Heavyweight-stock breadth or lead | Low: simultaneous with the index, ≤ 0 on F | Have it | Low | Easy | Not now |
| 7 | Option chain beyond ATM (skew, out-of-the-money flow, OI walls) | Unknown/low (no study found; option flow measures ≈ 0) | Partly (ATM ±5) | Medium | Medium | Later, only with a written rationale |
| 8 | Cross-market (GIFT Nifty, US/Asian futures, USDINR, crude) | Low | Mostly futures (excluded) or simultaneous; not recorded | Medium | Hard | No |
| 9 | Paid tick-by-tick data | Not justified (Q4) | Paid | High | Hard | No |
| 10 | More order-book features or deep models for 5-minute direction | Already failed (Parts I–L, P, T, Y) | — | — | — | Stop |
| 11 | Straddles; confirmation or momentum entries | Already failed (Part N; Table A4; Section 2) | — | — | — | Stop |

**Notes on rows 3 and 8.**
- **Row 3, scheduled events.** On RBI policy days and budget day, events change the size of moves, not their direction.
  At most they belong in a NO TRADE calendar.
- **Row 8, GIFT Nifty.** It is a NIFTY futures contract and trades at the same time as NIFTY, so it is excluded and
  gives no lead.

---

## 5. Proposed first experiments (each needs the owner's yes; nothing has started)

### E1. Outcome ledger (reporting only)

**Status (7 Dec 2026, 22:48): started at the owner's request as Part Z.**
- Pre-registration 34ac279; code 154f32a; first run on the 9 development sessions.
- New measured bar: a plain volatility filter (rv300 above earlier sessions' 90th percentile) is followed by a clean
  move 35 % of the time. There a direction rule would need about 59 % accuracy (62.5 % after 09:45), compared with
  68 % in the opening window.
- Details: `docs/SCALP_RESEARCH.md`, "Part Z — first run".

**What it does.**
- A new module inside `ml_pipeline` (e.g. `ml_pipeline/outcome_ledger.py`), run after 15:45 from the recordings.
- For every 5-second decision it stores:
  - the four classes on the index (the Changli definition stays primary);
  - the same classes on the ATM synthetic forward;
  - the executable CE and PE net, as in Section 1.
- It scores any candidate against fixed baselines and reports how often the right answer was NO TRADE.
  - Candidates: Part X's signals, the practice trades, and later ideas.
  - Baselines: random side, always CE, always PE, the training sessions' majority side, clock-only, `rv300`-only,
    30-second momentum, and 30-second reversal.

**The decision rule it will test** (the owner's "final model" requirement):
- BUY CE only if the calibrated class probabilities give a positive expected CE net with a margin:

  P(clean up)·W + P(clean down)·L_d + P(two-sided)·L_2 + P(none)·L_0 > margin

  W and the L terms come from the ledger, by time of day. Today they are about +24, −11.5, −13 and −2.6 ₹ a unit.
- BUY PE is the mirror image.
- Otherwise: **NO TRADE**.

**Upside.** One honest scoreboard, so no more edges that exist only on the spot index.

**Downside.** About a day of work. It will most likely confirm that nothing has an edge yet.

**Answer.** On the 9 recorded sessions the same evening (development only), then every evening.

**Changes nothing in** Part X, the old order-flow test, ATC, the recorder or the UI. It produces no signals.

### E2. Options-only regime map (idea 33, Stage A, description only)

**Status (7 Dec 2026, 23:14): run once as Part AA; idea 33 closes.**
- Pre-registration 5a895e6; code fec6f7f; one run on 290 sessions (1 Oct 2025 – 7 Dec 2026).
- The measure: the FII + Pro share of near-spot gamma, split against the previous 60 sessions' median. It was above 0
  on every date but one.
- Next-session continuation, LESS_LONG against MORE_LONG:
  - 15 minutes: −0.030 vs −0.071 (Δ +0.040, Holm p 0.24);
  - 30 minutes: Δ −0.007 (Holm p 0.85).
- The fixed rule needed Holm p < 0.05, so there is no Stage B.
- Details: `docs/SCALP_RESEARCH.md`, "Part AA — Stage A result".

**What it does.**
- As queued on 7 Dec, but using only the option columns of `participant_oi` and `option_eod`, under the no-futures rule.
- Do NIFTY's 15- and 30-minute continuations differ between sessions where option sellers are estimated short gamma
  near spot and sessions where they are long gamma?

**Upside.** It is the only direction-related question with a large sample: about 370 sessions.

**Downside.**
- A regime is not a trade.
- The gamma sign rests on assumptions about strike mix and hedging.
- Probably no effect.

**Answer.** The same evening it is run.

### E3. Opening-half-hour direction (development on history; verdict on new sessions only)

**Status (7 Dec 2026, 23:44): run as Part AB; E3 closes at Stage 1.**
- Pre-registration 46206dc; code 180a369; one run on 139 Breeze sessions (14 May – 4 Dec 2026).
- The best candidate, LOGIT3, scored 59.5 % (95 % interval 52.7–66.3 %). Fading the move since 09:15 alone scored
  59.0 %. The bar was 68 %.
- The opening's clean-move share depends on the month: 1.5–6 % in Jun–Sep and 26–29 % in Oct–Dec. In calm months even
  a perfect side loses at the open.
- Details: `docs/SCALP_RESEARCH.md`, "Part AB — Stage 1 result".

**What it does.**
- A small, fixed set of measures, all options or stocks, none futures. Examples:
  - gap of the synthetic forward against the previous close;
  - the first minutes' synthetic-forward change;
  - executed-flow share, CE minus PE;
  - the heavyweights' first-minutes return.
- The target is the side of clean 40-point moves that start between 09:20 and 09:45.
- The exact list would be fixed in the pre-registration.

**Pass rule** (tied to money, not accuracy alone): the episode-level accuracy's lower bound must be above the measured
break-even (about 68 %), and the executable net must be positive with a session-bootstrap interval.

**Upside.** It is the only window where the economics can work.

**Downside.** Low prior: minute-candle direction (Parts B, D, M) and opening-range breakouts failed after costs.

**Answer.**
- Development on the 136 Breeze days within days.
- A verdict needs about 40 new sessions, roughly February 2027.

### E4 (optional). Record ATP

**What it does.** A recording-only change, like Part S2, made after market hours.

**Upside.** Better trade signs.

**Downside.** Not expected to fix direction (Q4).

**Answer.** Useful after about 20 new sessions.

---

## 6. How improvement will be proven (testing framework)

**Pre-registration.**
- Hypothesis, features, label, metric, thresholds and session counts are committed in `docs/SCALP_RESEARCH.md` before
  any code or run.
- Each variant is counted in the trial ledger (idea 24).

**Data split.**
- Sessions recorded before the commit are development only.
- Verdicts use only sessions recorded after it.
- Live features must match batch features (parity check, as for Part U).

**Unit of evidence.**
- Independent episodes, not rows.
- Confidence intervals by bootstrapping whole sessions.
- Minimum counts are fixed in advance (Q4 table).

**Three levels of outcome.**
- The Changli label on the index (primary, as the owner asked).
- The same label on the synthetic forward.
- Executable CE/PE net.
- A result that holds only on the index is treated as index catch-up, not an edge.

**Baselines that must be beaten.** Random side, always CE / always PE, the training-majority side, clock-only,
`rv300`-only, 30-second momentum and 30-second reversal.

**Stability.**
- Both halves of the test sessions.
- Up-days and down-days separately.
- A per-session table, and no session allowed to carry the result.

**Calibration.** P(up | move) in deciles against observed frequencies, and the Brier score against the base rate. A
model must not be confident where the data is not.

**Four classes, and NO TRADE as the default.**
- Report all four classes.
- Trade only when the expected net's lower bound is above zero after charges, slippage and a 2-second reaction.

**Kill rule.** Stop a candidate once its upper confidence bound is below break-even. No new variants after looking at
test sessions.

**Paper only.**
- Shadow mode first, then PRACTICE.
- No live orders, as always.

---

## 7. Constraints respected, and notes

- **Futures.**
  - New work excludes futures data entirely (owner's rule, 7 Dec 2026).
  - The running tests use futures features and continue unchanged as pre-registered: the old order-flow test
    (Parts K/L/O/P/T/U) and Part X.
  - These diagnostics read futures columns only to explain the existing model, never as proposed features.
  - Part X's direction half takes 24 % of its gain from futures features. Any successor must be futures-free.
- **Untouched:** ATC, its dashboard and its paper records; the old order-flow model; Part X; the recorder; the UI; all
  raw data and trade records.
- **No paid services, and no broker orders.** Paper validation continues as before.

---

## Appendix: diagnostic numbers

The scripts are read-only and live in a temporary scratch folder, not the repository:
- D1 `d1_fields.py`
- D2 `d2_decay.py`
- D2b `d2b_tradable.py`
- D2c `d2c_timeline.py`
- D3 `d3_partx.py`
- D4 `d4_optpnl.py`
- D5 `d5_classes.py`, `d5b_summary.py`, `d5c_open.py`

They can be added to the repository on request.

**A1. Recording audit (5 sessions with full depth, 09:30–15:00).**

| | Options | Stocks (10) | Futures (reference only) |
|---|---|---|---|
| Seconds with any trade | 61 % | 71 % | 41 % |
| Volume signed buy / sell / unsigned | CE 44 / 45 / 10 %, PE 41 / 50 / 10 % | 48 / 45 / 7.5 % | 44 / 41 / 15 % |
| Trading seconds with more than one trade | 99.9–100 % | 87 % | 59 % |

- The median gap between rows is 1.0 s, and the receive time is about 1.7 s after the exchange time.
- ATP is not recorded.
- Trades are signed by the second's last price against the previous second's quotes. The whole second's volume gets
  that one sign.

**A2. Where each signal's information goes.** Spearman correlation, mean of 7 sessions, with the number of positive
sessions in brackets. F is the ATM synthetic forward; I is the spot index.

| Signal at second t | F, past 30 s | F, next 2 s | F, 2→62 s | F, 2→302 s | I, next 2 s | I, 2→62 s | I, 2→302 s |
|---|---|---|---|---|---|---|---|
| Option aggressor share, CE − PE | 0.821 | 0.005 (4) | −0.010 (3) | −0.050 (1) | 0.105 (7) | 0.075 (7) | −0.014 (2) |
| Option OFI levels 1–5, CE − PE | 0.558 | −0.002 (4) | −0.015 (2) | −0.044 (1) | 0.129 (7) | 0.075 (7) | −0.006 (2) |
| Heavyweights' 10-s return | 0.579 | 0.018 (5) | −0.037 (0) | −0.041 (0) | 0.109 (7) | 0.041 (6) | −0.017 (1) |
| Heavyweights' OFI, 15 s | 0.618 | 0.015 (4) | −0.043 (0) | −0.049 (0) | 0.106 (7) | 0.034 (6) | −0.026 (0) |
| Index 30-s momentum | 0.869 | 0.025 (6) | −0.041 (0) | −0.063 (0) | 0.046 (6) | 0.032 (6) | −0.043 (0) |

Against the spot index alone, over 5 s / 60 s / 300 s ahead:
- the options' lead over the index (synthetic minus index, 10 s) scores 0.248 / 0.106 / 0.046, 7 of 7 sessions at
  every horizon;
- the index's own 5-minute momentum scores −0.010 / −0.056 / −0.029 (reversal).

With a 2-second delay, every flow signal is about 0 or negative on F and on the CE and PE mids (D2b).

**A3. Who moves first.** Correlation of 1-second changes; +k means the series moved k seconds before the index.

| Lag (s) | −2 | −1 | 0 | +1 | +2 | +3 | +4 | +5 |
|---|---|---|---|---|---|---|---|---|
| Heavyweights (mean) | 0.090 | 0.282 | 0.306 | 0.092 | 0.057 | 0.035 | 0.050 | 0.026 |
| ATM synthetic forward | 0.059 | 0.235 | 0.235 | 0.106 | 0.063 | 0.056 | 0.053 | 0.036 |

At −3 to −5 s the synthetic-forward values are 0.006, 0.005 and −0.004. So the options lead the index by 1–5 s and
not the other way, while the heavyweights move with it.

**A4. Option P&L of the Changli label at random moments** (one decision every 30 s, 09:30–15:00, 7 sessions; ₹ per
unit).

| Entry | Side | Decisions | Clean move (success) | Net if success | Net if stopped | Net at 5-min timeout | Average | Break-even success |
|---|---|---|---|---|---|---|---|---|
| Immediately | CE | 4,024 | 2.7 % | +24.73 | −10.79 | +1.53 | −1.95 | 9.8 % |
| Immediately | PE | 4,025 | 2.5 % | +22.30 | −11.04 | +1.67 | −1.53 | 8.7 % |
| After +10 confirmation | CE | 1,800 | 5.9 % | +18.27 | −17.59 | −1.69 | −1.82 | 14.5 % |
| After +10 confirmation | PE | 1,965 | 5.0 % | +16.64 | −16.72 | −1.26 | −1.42 | 12.5 % |

- On wins, the option gained ₹0.58–0.64 per index point.
- Waiting for confirmation doubles the success rate. It raises the break-even even more, because the entry is later and
  the stop farther, so the average does not improve.

**A5. What each selection of moments pays** (₹ per unit; leave-one-session-out scores for the move model).
- "Perfect side" means the right side on every clean move and a random side elsewhere.
- "Accuracy needed" is the direction accuracy on clean moves that makes the average zero.

| Selection | Picks | Clean-move share | Random side | Perfect side | Both legs | Accuracy needed |
|---|---|---|---|---|---|---|
| Every moment | 30,348 | 7.5 % | −1.73 | −0.45 | −3.00 | impossible |
| Clock only: 09:15–09:45 | 1,800 | 27.8 % | −1.57 | **+2.79** | −2.93 | **68 %** |
| Every moment after 09:45 | 28,548 | 6.2 % | −1.74 | −0.65 | −3.00 | impossible |
| Move model (no futures), top 5 % | 1,521 | 21.9 % | −1.70 | +1.67 | −2.19 | 75 % |
| Same, after 09:45 only | 1,431 | 7.1 % | −2.04 | −0.88 | −3.01 | impossible |
| Move model (all 80), top 4 a day | 36 | 11.1 % | −3.29 | −1.68 | −1.94 | impossible |
| Oracle: clean-move moments only | 2,280 | 100 % | **+6.09** | +23.15 | +0.54 | — |

**Break-even share of picks that must be clean moves, for a given direction accuracy.**
- Assumptions: right side +₹23.15, wrong side −₹10.97, other moments −₹2.36 (all-session average).

| Direction accuracy | 50 % | 55 % | 60 % | 70 % | 80 % | 100 % |
|---|---|---|---|---|---|---|
| Clean-move share needed | 28 % | 23 % | 20 % | 15.5 % | 12.7 % | 9.3 % |

- With the costlier non-moves of volatile picks (−₹3.66), the shares needed become 37.5 / 31.9 / 27.8 / 22.1 / 18.3 /
  13.6 %.
- Today we have about 7 % after 09:45 and 22–28 % in the opening half hour, with 47–49 % direction accuracy.
