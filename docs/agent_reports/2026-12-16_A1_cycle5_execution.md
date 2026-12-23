# A1 — Cycle 5: the COST side (sizing, passive execution, adverse selection) — 16 Dec 2026

Agent 1, Quantitative research. Written 12:19–12:45 IST (shell `date`: start 12:19:36, last check 12:22:41).
**Market open: I loaded no market data file.** I read only code and documents, ran `costs.py` arithmetic, and did
web research. Scratch scripts: `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A1\c5_costs.py`
and `c5_breakeven.py`.

## 1. Summary
1. **Prior work and a scope flag.** Part W (1 Dec) pre-registered a passive buy at the bid. **The owner withdrew it on
   2 Dec, before any code ran.** It is on his "do not re-propose" list (FAILED_EXPERIMENTS.md §3). His reason was
   adverse selection: "when the price runs up, the order is not filled".
   - **Sizing** has been covered only as notes: Part W, Part AY, NEXT_ACTIONS 8b, A1 cycle 1, and A4's break-even table by lots.
   - No Part has ever **measured** fill probability or adverse selection.
   - §3 therefore designs a measurement only. The Project Owner should tell the owner that it measures the owner's
     own objection, not a new passive-entry strategy.
2. **Cost split at ₹134, 1 lot: ₹1.042 a unit.**
   - Fixed: ₹0.726 (brokerage ₹40 + 18 % GST). This part falls as 1/lots.
   - Proportional: ₹0.316 (STT 0.201, exchange + SEBI + GST 0.111, stamp 0.004). This part does not fall with size.
   - Plus the spread: ₹0.40 median (A2).
3. **Sizing alone** cuts the hurdle from ₹1.44 a unit (1 lot) to about ₹0.88 (5 lots) or ₹0.83 (10 lots), including an
   estimated depth slippage. The floor is ₹0.72 at any size. 5 lots needs ₹43,550 of premium at ₹134.
   - Top-of-book ask is below 325 units in 51 % of rows (A4), so 5 lots often walks the book. The cost of that is
     **UNVERIFIED**; it is measured in §3 part D.
4. **Passive execution.** The literature says a buyer who cannot predict quote changes pays the full spread. Passive
   orders that fill tend to be followed by adverse moves.
   - Muravyev & Pearson (2020): only "timers" pay less than 40 % of the conventional spread.
   - Albers et al. (2025): the more likely a maker order is to fill, the worse its return after filling.
   - Linnainmaa (2010): the losses of limit-order users are largely mechanical adverse selection.
   - This 1-second feed cannot time quotes (R6).
   - My realistic expectation: a saving of ₹0–0.15 of the ₹0.40 round-trip spread. **UNVERIFIED until §3 runs.**
5. **Can execution alone turn R9's "fair bet" into a profit? No, by arithmetic.**
   - Random-direction net = mid-to-mid gross minus charges minus any spread left.
   - Mid-to-mid gross: ≈ 0 on Breeze, and −0.16 / −0.32 / −0.66 at 5 / 10 / 20 min on recorder quotes (A4).
   - Charges are at least ₹0.26–0.54 a unit even at 10 lots.
   - So even free fills leave about −₹0.3 to −1.0 a unit.
6. **The direction hurdle falls but stays above every measured accuracy.** With 5 lots and realistic passive fills, the
   break-even is 0.602 / 0.571 / 0.545 / 0.532 / 0.523 at 1 / 2 / 5 / 10 / 20 min (Breeze basis).
   - Measured ATM premium accuracy is 0.50–0.517 up to 120 s (A4; AL's 54–60 % was the **index**).
   - No earlier near-miss clears the lower hurdle on the premium: not AL, AE, AH or AJ.
   - AJ's 15-minute in-sample rescue would gain about ₹0.58 a unit at 5 lots, but its bootstrap bound stays below 0.

## 2. Findings with evidence

### 2.1 Has any Part attacked cost directly? (registry check)
| Item | What it did | Evidence |
|---|---|---|
| Part W (1 Dec) | Pre-registered a passive buy at the bid: fill = ask ≤ B or a trade printed below B, within 10 s; fill rate ≥ 30 %. **WITHDRAWN 2 Dec by the owner before any code or result**; "do not re-propose" | SCALP_RESEARCH.md:707–750; FAILED_EXPERIMENTS.md §2 row W, §3 line 1 |
| Part W note | Per-unit charges by lots (old STT, lot 75): 2 lots ₹0.80, 3 lots ₹0.68, 5 lots ₹0.59; "owner's decision, open" | SCALP_RESEARCH.md:742–745 |
| Part AY conclusion / NEXT_ACTIONS 8b | 5 lots ₹0.63–0.82 a unit; "lowers the hurdle but does not create a gross edge"; size is the owner's capital decision | SCALP_RESEARCH.md:4263–4264; NEXT_ACTIONS.md:162 |
| A1 cycle 1 | 5 lots: ₹1.34 → ₹0.76 a unit round trip | 2026-12-16_A1_research.md:64, 214 |
| A4 cycle 1 | Break-even accuracy by lots (1 / 2 / 5) and hold; 5-lot depth slippage UNVERIFIED (ask qty < 325 in 51 % of rows) | 2026-12-16_A4_redteam.md:83–100, 284 |
| A5 cycle 1 | 1-lot fills: entry = best ask, exit = best bid, 0 depth slippage (77 / 77); spread paid 0.47 a side | 2026-12-16_A5_execution_qa.md:11–13, 91–93 |

**Verdict:** sizing has been noted but never designed for. Passive execution was proposed once and withdrawn by the
owner. Fill probability and adverse selection have **never been measured**. This is new ground, but it sits next to
the owner's explicit veto (see §6).

### 2.2 Cost decomposition per unit (today's rates)
These come from `ml_pipeline/costs.py` (STT 0.15 %, exchange 0.03503 %, SEBI ₹10 / crore, GST 18 % on brokerage +
exchange + SEBI, stamp 0.003 % on the buy). The trade is bought and sold at the same premium, at qty = 65 × lots.
- Check: `charges_per_unit(134.2, 133.8, '2026-12-16')` = **1.042**, which matches cycle 3.
- `charges(134, 134, 65)` = brokerage ₹40, STT ₹13.06, exchange ₹6.10, SEBI ₹0.02, GST ₹8.30, stamp ₹0.26; total
  **₹67.75 a lot**.

| Premium | Fixed (brokerage + its GST), 1 / 2 / 5 / 10 lots | STT | Exchange + SEBI + their GST | Stamp | **Total charges, 1 / 2 / 5 / 10 lots** |
|---|---|---|---|---|---|
| ₹80 | 0.726 / 0.363 / 0.145 / 0.073 | 0.120 | 0.066 | 0.002 | **0.915 / 0.552 / 0.334 / 0.261** |
| ₹100 | same | 0.150 | 0.083 | 0.003 | **0.962 / 0.599 / 0.381 / 0.309** |
| ₹134 | same | 0.201 | 0.111 | 0.004 | **1.042 / 0.679 / 0.461 / 0.389** |
| ₹150 | same | 0.225 | 0.124 | 0.0045 | **1.080 / 0.717 / 0.499 / 0.426** |
| ₹200 | same | 0.300 | 0.166 | 0.006 | **1.198 / 0.835 / 0.617 / 0.544** |

- Fixed per order: brokerage ₹20 × 2 × 1.18 = ₹47.20 a round trip, which is ₹0.726 a unit at 1 lot. This is the
  **only** part sizing removes.
- Proportional: STT (0.15 % of the sale) is the largest piece, ≈ 64 % of the proportional part. Exchange + SEBI + GST is
  ≈ 35 % and stamp ≈ 1 %. At ₹134 the proportional floor is **₹0.316 a unit at any size**.
- The exchange fee at 0.03553 % instead of 0.03503 % (A4's open item) adds ₹0.0016 a unit at ₹134. This is negligible.
- **Spread** (A2, 545,109 contract-seconds):
  - median ₹0.40 (mean 0.395);
  - CE at 5–7 DTE ₹0.50;
  - 1–2 DTE ₹0.20–0.25;
  - first 15 minutes widest.
- **A5's real paper fills.** The quoted spread was 0.472 at entry and 0.478 at exit (execution_qa.md:93). Measured
  against mid, a round trip pays half of each, ≈ **₹0.475 a unit**. That is above A2's pooled 0.40 because the engine
  trades the 5–7 DTE contract. I use 0.40 in the tables. At 5–7 DTE CE, add ≈ 0.10.

**Per-unit hurdle from sizing alone (₹134, market orders, spread 0.40):**

| Lots | Charges | Spread | Depth slippage (estimate, both sides) | **Hurdle** | Premium capital at ₹134 | Cost per trade, random direction |
|---|---|---|---|---|---|---|
| 1 | 1.042 | 0.40 | 0 (A5: 77 / 77) | **1.44** | ₹8,710 | −₹94 |
| 2 | 0.679 | 0.40 | ≈ 0 | **1.08** | ₹17,420 | −₹140 |
| 5 | 0.461 | 0.40 | ≈ 0.02 (**UNVERIFIED**) | **0.88** | ₹43,550 | −₹286 |
| 10 | 0.389 | 0.40 | ≈ 0.04–0.06 (**UNVERIFIED**) | **0.83–0.85** | ₹87,100 | −₹545 |
| ∞ | 0.316 | 0.40 | grows | **≥ 0.72** | — | — |

How I estimated depth: A5 found a best-level size of min 65 and median 260–325 units, and A4 found ask qty1 < 325 in
51 % of rows. A 325-unit order therefore usually takes 0–260 units from level 2. If level 2 is one tick (₹0.05) away,
that is ≈ ₹0.00–0.04 a unit. Level gaps were not measured; part D of §3 measures this from the level 2–5 columns
(recorded from 30 Nov).
- **Sizing cuts the hurdle by at most ₹0.65 a unit at ₹134** (from 1.44 to the 0.79 + depth at 10 lots). Most of
  the gain comes by 5 lots.
- **It does not change the sign of a zero-edge strategy.** It multiplies the rupee loss: a random-direction trade
  costs −₹94 at 1 lot and −₹286 at 5 lots.
- One trade's net SD is ₹7–12 a unit (A3, cycle 1), i.e. ₹2,300–3,900 a trade at 5 lots.
- Other limits:
  - Order size: 10 lots = 650 units. That is below the NIFTY freeze quantity I know of (≈ 1,800 at lot 75; the
    current value is **UNVERIFIED**).
  - Brokerage: I assume ₹20 per *executed order*, so an order filled over several levels still counts once.
    **UNVERIFIED** for the owner's broker.

### 2.3 Passive / limit execution for a buyer: literature
| Source | Finding (paraphrased) | Relevance |
|---|---|---|
| Muravyev & Pearson, "Options Trading Costs Are Lower than You Think", *RFS* 33(11), 2020 ([RePEc](https://ideas.repec.org/a/oup/rfinst/v33y2020i11p4973-5014..html), [summary](https://www.cxoadvisory.com/equity-options/timing-option-trades-to-suppress-trading-frictions/)) | Traders who time executions against a fair-value estimate pay effective spreads below 40 % of conventional measures. Non-timers pay the full conventional half-spread. | Saving most of the spread requires predicting quote changes at sub-second speed. Our feed is 1-second snapshots, with the quote up to ≈ 1 s staler than the LTP (A2 §2.2.5) and no aggressor flag (R6). We are a non-timer. |
| Albers, Cucuringu, Howison, Shestopaloff, "The Market Maker's Dilemma", arXiv 2502.18625, 2025 ([arXiv](https://arxiv.org/abs/2502.18625)) | Fill probability of a maker order and its return after the fill are **negatively** correlated. Common maker strategies were highly unprofitable in a live test (crypto perpetual). Viable ones had to trade against the book imbalance. | Direct evidence of the mechanism the owner described: the orders that fill are the ones the market moves against. |
| Linnainmaa, *Journal of Finance* 65(4), 2010 ([RePEc](https://ideas.repec.org/a/bla/jfinan/v65y2010i4p1473-1506.html)) | Retail investors' poor post-trade returns are explained in large part mechanically by their limit orders. Limit orders are price-contingent and adversely selected. | A retail limit buyer's fills are biased toward losers. |
| SEBI study, 23 Sep 2024 ([press release](https://www.sebi.gov.in/media-and-notifications/press-releases/sep-2024/updated-sebi-study-reveals-93-of-individual-traders-incurred-losses-in-equity-fando-between-fy22-and-fy24-aggregate-losses-exceed-1-8-lakh-crores-over-three-years_86906.html)) | 93 % of individual equity F&O traders lost money in FY22–FY24 (≈ ₹1.81 lakh crore including transaction costs). | Context only. The cost breakdown inside the study was not readable from the page (**UNVERIFIED**). |
| NSE-specific options microstructure | No rigorous study of passive fills or adverse selection in NIFTY options was found in a standard search. The tick size is ₹0.05 (NSE contract page). | Our own measurement (§3) is the only evidence available. |

**Why bid fills are biased toward losing trades (the mechanism).**
- A buy limit at the bid fills only when a seller crosses to it. Most often a seller crosses when sellers are
  aggressive, i.e. when the premium is about to tick down, or the whole bid level is consumed and the price moves
  through. If the premium rises instead, the ask moves away and the order is never filled. Those are exactly the
  trades a directional buyer wanted (the owner's reason for withdrawing Part W).
- So E[move | filled] < E[move | all], and the half-spread "saved" (₹0.20) is partly or wholly given back.
- For a **random-direction** buyer this is a pure transfer: the saving minus the selection loss is the realised
  spread a market maker would earn. Market-making evidence says this is small but positive for fast makers and negative
  for slow ones.
- For a **directional** buyer it is worse: the signal's winners fill least.

**Realistic saving for this app:** ₹0 to ₹0.15 of the ₹0.40 round-trip spread. **UNVERIFIED**; it is my prior,
stated before §3 runs. The theoretical best case, filling every trade at mid with no selection, saves ₹0.40. That is
the S4 / S5 rows below and is not achievable as a taker-speed retail participant.

**Passive EXIT** (resting sell at the ask or at the target, closing a bought option; not option writing) is not covered by
Part W. The engine today exits a target at the bid once bid ≥ target (scalp_engine.py:578–581). A resting sell at
the target price would fill earlier: when a buyer lifts the offer, roughly when mid ≈ target − half-spread. That
saves up to the half-spread on target exits only. The same adverse selection applies in reverse: the order fills when
buyers are aggressive, i.e. just before a further rise you then miss.

### 2.4 Can execution alone make a random-direction buyer positive? (Question 4)
Net per unit = mid-to-mid gross + (spread saved − spread paid) − charges.
- Mid-to-mid gross, random direction:
  - Breeze, 141 days: −0.008 / −0.013 / −0.036 / −0.057 / −0.077 at 2 / 5 / 10 / 15 / 20 min; every CI contains 0.
  - Recorder mids, 11 non-expiry days: **−0.16 / −0.32 / −0.66** at 5 / 10 / 20 min.
  - Source: A4 redteam.md:112–132.
- Charges are always positive: ≥ 0.261 a unit (₹80 premium, 10 lots) and 0.316–0.389 at ₹134 for 10+ lots.
- **Best possible:** perfect mid fills both sides (spread term 0), 10 lots, ₹134 gives ≈ 0 − 0.389 = **−₹0.39 a unit**
  on Breeze, and −0.55 / −0.71 / −1.05 at 5 / 10 / 20 min on recorder mids.
- With realistic passive fills it is about −0.64 at 5 lots before the recorder drift.

**CONFIRMED by arithmetic: execution cannot turn R9's fair bet positive.** It can only lower the hurdle a real
direction edge must clear.

### 2.5 How far the direction hurdle falls
Method: I used a symmetric-magnitude model, p* = ½ + c / (2m).
- c = cost per unit; m = mean absolute premium move over the hold.
- I backed out m from A4's own break-even table (redteam.md:95–100) using the 1-lot vs 5-lot (and 1-lot vs 2-lot)
  difference and the exact charge differences from costs.py (0.581 and 0.363):
  - m = 3.50 / 5.01 / 7.85 at 60 / 120 / 300 s;
  - the two estimates agree to ± 0.04;
  - the implied 1-lot c = 1.39–1.51, consistent with ₹1.44 plus A4's 5-s reaction.
- 10 and 20 min use m extrapolated by √t: 11.1 and 15.7. This is an **assumption**; the premium skew (median < mean,
  A4 (c)) is ignored.

| Scenario (₹134) | Cost c | 1 min | 2 min | 5 min | 10 min | 20 min |
|---|---|---|---|---|---|---|
| S0 1 lot, market (today) | 1.442 | 0.706 | 0.644 | 0.592 | 0.565 | 0.546 |
| S1 5 lots, market | 0.881 | 0.626 | 0.588 | 0.556 | 0.540 | 0.528 |
| S2 10 lots, market | 0.839 | 0.620 | 0.584 | 0.553 | 0.538 | 0.527 |
| **S3 5 lots, realistic passive (net spread 0.25)** | 0.711 | **0.602** | **0.571** | **0.545** | **0.532** | **0.523** |
| S4 5 lots, perfect mid fills, no selection (not achievable) | 0.461 | 0.566 | 0.546 | 0.529 | 0.521 | 0.515 |
| S5 any size, perfect mid fills (floor) | 0.316 | 0.545 | 0.532 | 0.520 | 0.514 | 0.510 |
| S3 + recorder time decay (A4: −0.16 / −0.32 / −0.66) | — | — | — | 0.555 | 0.546 | 0.544 |

**Earlier near-misses against the lower hurdle (S3):**
| Candidate | Measured on the ATM premium | Clears S3? | Evidence |
|---|---|---|---|
| AL / R2 "54–60 % for 1 s – 2 min" | That is the **index**. On the premium with a 1-s reaction: 0.505–0.517 (1 s – 120 s); 0.54 only at 2 s with zero latency | **No.** S3 needs 0.571 at 2 min, and even the S5 floor needs 0.532 | A4 redteam.md:150–168; AGENT_REVIEWS cycle 1 #6 |
| AE (LightGBM, forward) | Clean accuracy 0.385 over 3 counted sessions | No | EXPERIMENT_REGISTRY row AE |
| AH (Day memory, forward) | 23 trades, −₹0.81 a unit at 1 lot. Adding the 5-lot charge saving (+0.58) gives ≈ −0.23 | No | Registry row AH |
| AJ as registered | −₹0.74 a unit at 1 lot (bench ±0.15 half-spread); +0.58 at 5 lots gives ≈ −0.16; the measured spread (0.40 vs 0.30) takes ≈ −0.10 more | No | SCALP_RESEARCH.md:2703–2735 |
| AJ-T draft (15-min exit, in-sample) | +1.46 a unit all days, **+0.76 non-expiry** (217); day-bootstrap 2.5 % −0.84 / −0.91; +0.03 without the 3 best days. At 5 lots ≈ +1.34 non-expiry, but the bound only moves to ≈ −0.26 (shift of 0.58) and stays below 0. In-sample rescue after 5 horizons; 46 % winners | **Not shown.** Its pass bar (A4 C1–C8) is fixed at 1-lot charges; changing it now would be a post-hoc rescue | A1 research.md:104–120; AGENT_REVIEWS cycle 1 #12, cycle 2 |
| AJ "clean calls" 75 % | 44 of 507 calls, known only after the fact (clean label) | Not a usable accuracy | SCALP_RESEARCH.md:2716–2717 |

**Conclusion:** the best realistic execution plus 5 lots lowers the 2–20 min hurdle from about 0.55–0.64 to about
0.52–0.57. Every premium-level accuracy measured so far (0.38–0.52) is below it. Cost reduction is worth doing *if* an
edge appears. It is not an edge itself.

## 3. Descriptive check for Agent 3 (runs once after 15:45; measurement only)
**Name:** `C5-PX` (passive-execution descriptive). **Not a strategy test:** nothing is selected, no threshold is tuned,
and nothing goes into the app.

**Correction to the brief's data premise:** `data/flow_raw` exists only for 14 and 15 Dec. The 16 Dec file is the
protected forward period and must not be read. The 14 recorder days (25, 26, 27, 30 Nov; 1, 2, 3, 4, 7, 8, 9, 10,
14, 15 Dec; 11 Dec is missing) are in `data/flow_1s`. That is one row per instrument per second, written only when the
tick changed (`flow_recorder.py:75–77, 86–90`), with `ltp, best_bid, best_ask, bid_qty1, ask_qty1, volume, ltq,
exch_ts_ms` and levels 2–5 from 30 Nov.

### 3.0 Guards
- Assert the shell time is ≥ 15:45 IST and every day read is ≤ 2026-12-15.
- Assert the output JSON is absent (single run). Use `nice -n 10` and load one day at a time.
- Read only the 14 `flow_1s` files and `flow_raw` 2026-12-14 and 2026-12-15.
- Use `ml_pipeline/costs.py` (dated). Never import `orderflow_features.charges_per_unit`.

### 3.1 Contract and grid (per day)
1. Index: IDX rows' `ltp` on a 1-s grid (row `ts`), forward-filled for ≤ 10 s.
2. Placement seconds t: every 15 s from 09:20:00 to 14:59:30.
3. For each t and each side (CE, PE), pick the contract as `scalp_engine._choose_contract` does (scalp_engine.py:724–731):
   - strike = `round(index / 50) * 50` (Python round, as the engine);
   - expiry = the nearest weekly ≥ day, or the **next** weekly if the day is that expiry (B7).
4. Per contract: forward-fill `best_bid, best_ask, ltp, volume, bid_qty1, ask_qty1, bid_px2..5 / ask_px2..5 and qty`
   on the 1-s grid. A value may be carried for ≤ 5 s; if it is older at a needed second, mark that second NaN.
   mid = (bid + ask) / 2.
5. Drop and count a placement if any of these holds:
   - bid or ask is NaN at t;
   - ask − bid ≤ 0 or > ₹2.00;
   - the whole feed has a gap > 5 s anywhere in [t, t + 20 min + 30 s] (this covers the 14:13–14:39 standby);
   - any exit price below is NaN.

   Report the counts by reason.

### 3.2 Limit prices (tick ₹0.05)
- **J (join):** L = bid(t).
- **I (improve):** L = bid(t) + 0.05 if ask(t) − bid(t) ≥ 0.10; otherwise the row is flagged and L = bid(t).
- **M (mid):** L = floor(mid(t) / 0.05) × 0.05, capped at ask(t) − 0.05.
- **Benchmark K (market):** buy at ask(t).

### 3.3 Fill rules, on seconds k = t+1 … t+W, for W ∈ {5, 15, 30}
Let Δv(k) = volume(k) − volume(k−1).
- **F_ask:** ask(k) ≤ L. A seller now offers at or below our bid. Quotes are never crossed or locked (A2 §2.2.5), so
  our resting order must have traded.
- **F_through:** Δv(k) > 0 and ltp(k) < L, i.e. a trade printed strictly below our price.
- **Conservative fill (headline)** = F_ask or F_through. This is Part W's rule.
  - A trade printed **at** L does not count, because our queue position is unknown and the aggressor is unknown.
  - τ = the first such k; fill price = L, never better.
  - Only the last trade of each second is visible (R6), so this rule under-counts fills. That bias is conservative.
- **Queue fill (J only, sensitivity):**
  - queue = bid_qty1(t) + 65.
  - For each k with bid(k) == L, Δv(k) > 0 and ltp(k) ≤ L: queue −= Δv(k).
  - Seconds with bid(k) > L do not decrement.
  - Fill when queue ≤ 0, or when F_ask / F_through fires.
  - Cancellations are ignored, which is pessimistic. Check that `volume` and `bid_qty1` are in the same units (units,
    not lots): `ltq` values should be multiples of 65.
- **Optimistic fill (upper bound):** F_ask, or Δv(k) > 0 with ltp(k) ≤ L.
- **On 14 and 15 Dec only, repeat with `flow_raw`.** Use every message ordered by `recv_ms`; map tokens via the same
  day's flow_1s (raw_recorder.py:15); Δv is taken per message. Compare fill rates with the 1-s result on the same
  placements. This measures what the 1-s grid misses.

### 3.4 Outcomes (h ∈ {2, 5, 10, 20} min)
The exit time is clock-anchored at T = t + h for every arm, so filled, unfilled and market rows share one exit
second.
- Δmid(h) = mid(T) − mid(t), for every placement.
- **Passive gross** (filled rows) = bid(T) − L. **Passive net** = gross − `costs.charges_per_unit(L, bid(T), day, q)`,
  for q = 65 and q = 325.
- **Market gross** (all rows) = bid(T) − ask(t); net as above with entry ask(t).
- **Adverse selection** AS(h, W, variant) = mean Δmid | filled − mean Δmid | not filled. Also report
  mean Δmid | filled − mean Δmid | all.
- **Key number: net benefit of passive vs market on a random direction** =
  mean(bid(T) − L | filled) − mean(bid(T) − ask(t) | all placements). This is the half-spread saved minus the
  selection loss.
- **Missed-trade cost** (the owner's Part W objection) = mean(bid(T) − ask(t) | not filled) − mean(bid(T) − ask(t) | filled).
- **Chase fallback:** if unfilled by t + W, buy at ask(t + W) and exit at bid(T). Report the per-placement blended mean
  of filled and chased rows against K.
- **Post-fill drift curve:** mid(τ + s) − L for s ∈ {10 s, 30 s, 60 s, 2, 5, 10, 20 min} on filled rows, against the
  same offsets from t on all rows.

### 3.5 Passive exit (part C)
- For every K entry, set T_e = t + h − 15 s and place a sell limit A = ask(T_e).
- It fills in (T_e, T_e + 15 s] if bid(k) ≥ A, or if Δv(k) > 0 and ltp(k) > A.
- Exit at A if filled; otherwise exit at bid(T_e + 15 s).
- Compare with the market exit bid(t + h). Report the mean improvement and the drift after the exit, for filled and
  unfilled rows separately.

### 3.6 Depth (part D, 30 Nov – 15 Dec, levels 1–5)
- At each t, compute the VWAP to buy Q ∈ {65, 130, 325, 650} units from ask levels 1–5. Slippage = VWAP − ask(t).
  Do the same on the bid side at T (selling Q).
- Report the mean, p50 and p90 per unit, and the share of rows where 5 levels do not hold Q.

### 3.7 Statistics and output
- Means use a day-clustered bootstrap (4,000 resamples, seed 7) with 95 % CIs. The windows overlap; the unit is the
  day.
- Split by side, DTE bucket (1–2, 3–4, 5–7) and time of day (09:20–11:00, 11:00–13:30, 13:30–15:00). Show per-day
  values too.
- Expected size: about 1,358 placements per side per full day, ≈ 30–35k in total after gaps and late starts.
- Output: `ml_pipeline/research/c5_passive_exec/result.json` plus a placements CSV. Description only.

### 3.8 My prior and the reading rule (stated before any data)
**Prior:**
- Conservative J fill within 15 s ≈ 25–45 %.
- AS at 2 min is negative and about the size of the ₹0.20 half-spread or larger.
- Net benefit for a random direction is in [−0.10, +0.10] a unit.

**Reading rule.** Passive entry is "worth writing a pre-registration for the owner to decide on" only if all hold, at
h = 5 and 10 min, on the conservative rule:
- (a) J or I fill within 15 s ≥ 40 %;
- (b) net benefit ≥ +₹0.15 a unit with day-bootstrap 2.5 % bound > 0;
- (c) a missed-trade cost below the net benefit.

Otherwise passive entry is closed with data, and the owner's 2 Dec reason is confirmed. Part C (passive exit) and
part D (depth) are read on their own: a saving ≥ ₹0.05 a unit on target exits, or a measured 5-lot slippage, simply
updates the cost table.

## 4. Verdict table
| Claim | Status | Evidence |
|---|---|---|
| No Part has measured passive fill probability or adverse selection | CONFIRMED | §2.1 (W withdrawn before code) |
| Fixed per-order cost is ₹0.726 a unit at 1 lot and the only part sizing removes | CONFIRMED | c5_costs.py output |
| Sizing lowers the ₹134 hurdle from 1.44 to ≈ 0.88 (5 lots) / ≈ 0.83 (10 lots) | CONFIRMED for charges; depth part UNVERIFIED | §2.2 |
| A 5-lot market order adds ≈ ₹0.02 a unit of depth slippage | UNVERIFIED (estimate) | §3.6 measures it |
| A buyer with this feed can save most of the spread passively | REFUTED by the literature (non-timers pay the full spread); our own size UNVERIFIED | §2.3 |
| Execution alone can make a random-direction buyer net positive | REFUTED (arithmetic) | §2.4 |
| Any earlier near-miss clears the lowered hurdle on the premium | REFUTED (AL premium 0.50–0.52, AE 0.385, AH and AJ still < 0 at 5 lots); AJ-T unproven | §2.5 |

## 5. Recommendations (ranked)
| # | Action | Expected value | Cost | Risk |
|---|---|---|---|---|
| 1 | Run C5-PX parts C (passive exit) and D (depth) after 15:45. They do not touch Part W. | Real measured cost table for any future pass; possible ₹0.03–0.10 a unit saving on target exits | A3 build ≈ 1 h; compute ≈ 15–30 min on 14 days | None (descriptive) |
| 2 | Run C5-PX parts A / B (passive entry, adverse selection) **only after the Project Owner tells the owner** that it measures his own Part W objection and he does not object | Settles the question with data; the likely result is to confirm the withdrawal (prior: net benefit ≈ 0) | Same build | Conflicts with "do not re-propose" if done without the owner's yes |
| 3 | Show multi-lot break-evens next to 1-lot ones in reports. The lot count is the owner's capital decision; it is not a recommendation to size up. | Honest hurdle (0.52–0.57 at 5 lots instead of 0.55–0.64) for judging any future signal | Minutes | Sizing up a strategy without an edge loses 3× more rupees a trade (−₹286 vs −₹94 at 5 lots) |
| 4 | Do not treat cost work as a route to profit | — | — | Arithmetic: free fills still leave −₹0.3 to −1.0 a unit on a random direction |
| 5 | Keep AJ-T's bar at 1-lot charges, as A4 fixed it. Report a 5-lot line as description only. | Avoids a post-hoc rescue | 0 | — |

## 6. Data read
- **No market data file was opened** (market hours). I only listed file names and sizes of `data/flow_raw/` and
  `data/flow_1s/`.
- Code read:
  - `ml_pipeline/costs.py`;
  - `ml_pipeline/scalp_engine.py` (lines 474–600, 724–731);
  - `ml_pipeline/flow_recorder.py` (column list);
  - `ml_pipeline/raw_recorder.py` (lines 1–60);
  - `ml_pipeline/tick_stream.py` (lines 60–100);
  - `ml_pipeline/config.py` (LOT_SIZE 65).
- Docs read:
  - TEAM_RULES, DATA_ACCESS_RULES, AGENT_REVIEWS, EXPERIMENT_REGISTRY, FAILED_EXPERIMENTS;
  - SCALP_RESEARCH.md: 700–760, 2703–2735, plus grep lines;
  - NEXT_ACTIONS.md: 162;
  - agent reports: A5 execution_qa, A2 data (§2.2), A4 redteam (lines 75–175), A1 research (lines 60–120).
- Web: the sources linked in §2.3.

## 7. Limitations
- The break-even uses a symmetric-magnitude model. m at 10 and 20 min is extrapolated by √t from A4's 300-s value.
- The S3 "realistic passive" spread of ₹0.25 is my prior, not a measurement.
- Depth slippage is an estimate until part D runs.
- The 5-lot shifts for AH and AJ add a constant charge saving to their 1-lot means; they were not recomputed from the
  trades.
- The literature is mostly US options, equities and crypto. I found no NIFTY-specific passive-fill study.
- The SEBI cost breakdown could not be read (**UNVERIFIED**).
- The C5-PX fill rules cannot see queue position, cancellations or intra-second trades (R6). The conservative rule
  under-counts fills, and the optimistic rule over-counts them.
