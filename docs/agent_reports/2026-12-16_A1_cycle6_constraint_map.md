# A1, cycle 6: the constraint map (hold × strike × direction source) and the theory behind it (16 Dec 2026)

Agent 1, Quantitative research. Shell `date`: start 12:52:33 IST, arithmetic run 12:58:18 IST.
**The market was open, so I loaded no market-data file.** I read docs and code, did Black-76 and `costs.py` arithmetic, and
made one read-only GET to `http://localhost:3001/scalp/signal` (12:53) to get today's ATM premiums. Web research as cited.
Script: `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A1\c6_theory.py`.

Scope note: TEAM_RULES.md:12 limits the mission to nearest ATM. This report changes nothing. It answers the owner's
16 Dec question, "which constraints limit profitability?", **on paper only**. No strategy is proposed for activation.

## 1. Summary
1. **Coverage is lopsided.**
   - About 45 buy-side Parts tested the **ATM** strike at every hold, from seconds to 5 days.
   - **On real prices, only one Part ever tested a non-ATM strike:** Part AK, rest-of-day, the strike nearest the open (median
     132 points ITM). It FAILED (+₹4.20 a unit mean, but halves −17.33 / +19.81, index hit 0.525).
   - **OTM, far OTM and deep ITM have never been tested** at any hold. ITM 1–2 strikes was tested only as part of AK.
2. **Strike choice is a second-order lever.** At today's charges (STT 0.15 %) and the measured spreads, the cost per
   index point is:
   - lowest at **ITM 1–2 strikes**: 1.9–3.1 points, depending on days to expiry (DTE);
   - ATM: 2.3–3.1 points;
   - OTM 1–2 strikes: 2.8–3.7 points;
   - deep ITM (300 points): 2.2–3.7 points;
   - far OTM (200–300 points): 4.3–22 points.

   Moving from ATM to ITM-1 lowers the direction accuracy needed by only **≈ 0.4–1.2 percentage points** at 10–60 minutes.
   OTM raises it by 1–10+ points.
3. **Hold length is the first-order lever.** Costs are fixed per trade, the move grows like √t, and the intraday
   premium bleed is ≈ 0 (Breeze) to −₹0.033 a minute (recorder). So the break-even accuracy for the ATM 6-DTE contract falls:
   - ≈ 0.71 at 2 minutes;
   - ≈ 0.59 at 10 minutes;
   - ≈ 0.54–0.59 at 60 minutes;
   - ≈ 0.52–0.61 at 240 minutes.

   Overnight, the variance premium is paid by the buyer (Muravyev & Ni 2020; Bhat et al. 2024). On real NSE prices a
   one-day ATM hold bled about ₹1.7–2.6 a unit gross per day (Parts BN / BL, derived).
4. **The binding constraint is direction skill (R2 / R9), not strike or hold.**
   - Holds under about 5 minutes: cost is binding. The accuracy needed is ≥ 0.60 at any strike.
   - 10 minutes to the rest of the day: direction skill is binding. Every direction family measured 0.47–0.53, and
     it was unstable (AK 0.498, AW AUC 0.48–0.51, AZ model below random).
   - Overnight and multi-day: the variance premium and regime flips are binding (BL, BN, BO).
5. **No alternative in the record shows positive net expectancy that survived validation.**
6. **Two descriptive measurements have a real mechanism behind them.** They are not strategies:
   - T1: real spreads and bleed by moneyness on the recorder;
   - T2: intraday side-agnostic bleed by moneyness and hold on Breeze, with only the strikes known at decision time.

   A third item is conditional only: the strike for a signal that has already passed. Prior that any of them shows
   positive *net* expectancy without a direction edge: **≤ 2 %**.

## 2. Findings

### 2.1 Constraint map: HOLD × STRIKE, with the direction sources tested
Notation:
- Net figures are per unit (₹) unless marked "/lot" (65 units).
- "Random" means a random-side baseline on the same rows.
- All ATM tests used the nearest weekly expiry (next weekly on expiry day), unless stated.

| Hold ↓ / Strike → | Deep ITM (≥ 200–300 pts) | ITM 1–2 strikes | **ATM** | OTM 1–2 strikes | Far OTM |
|---|---|---|---|---|---|
| **Seconds – 2 min** | never tested | never tested | **Q** (futures lead; Breeze 1-s, 60 d): ≈ −2 pts, FAIL, out of scope. **AL** (30–120 s, recorder 8 d): model side −1.05 to −1.26 (rows avoided); index accuracy 0.54–0.60, **premium 0.50–0.52** (A4 R2 reproduction, 14 d; net −1.08 to −1.26). **H** (₹5 / ₹5 / 2 min): needs 67 %. Direction stage only: **V, Y, AC, AD, AF, AN, AP, AR**, all FAIL / NO_GO | never tested | never tested |
| **2–20 min** | never tested | never tested (K2 **trained** on ATM ± 2 but **scored ATM only**: SCALP_RESEARCH.md:251–256) | **B** (H1–H4, 10–15 min; model 250 d −2.1 to −2.9 pts; random −2.0 / −2.3). **H**: 60 exit designs −1.5 to −2.1. **M, Z** (random −1.73). **AI** −1.26 (random −1.31). **AJ** −0.74. **AM, AQ** (0 / 35). **AW** −1.355 (random −1.37). **AX** (2 / 5 / 10 / 15 / 20 min, no stop) −1.23 to −1.62. **AY** (15 min) −0.24, minus best 3 days −0.86. **A4 R9** (141 d) gross ≈ 0, net −1.36 to −1.43. **BQ** (15:15–15:30) −₹301/lot. **BR** −₹278/lot. Forward: **AE** acc. 0.385, **AH** −0.81 (23), **BE** day 1 −5.22, **P1** −₹889 dated (54), **P2** −₹1,911 (15). Straddle buys (out of scope, informative): **N, BC, BK** (−₹139/lot). **0-DTE:** H (1 session), AL expiry days −0.87 at 60 s, Step 0 NOT RUN | never tested | never tested |
| **30–120 min** | never tested | never tested | **D** H6 / H7 (30 min; model 220 sessions) −3.03 to −3.61 pts (real D1 in-sample +1.79 to +2.85, regime). **AZ** (30 / 60 / 90 / 120): random −1.48 / −1.48 / −1.35 / −1.28; model −1.17 to −2.03. **BM** (25 min, expiry day, next-week ATM, 47-day holdout) −₹207/lot | never tested | never tested |
| **Rest of day (to 15:10–15:20)** | partly: **AK V2**'s strike (nearest the open) was a median 132 pts ITM, so some trades were deep ITM. No separate result (UNVERIFIED split) | **AK** (entry 11:45–13:45, exit 15:20; Breeze 132 d, real prices, ± ₹0.40): 69 trades, **+4.20 mean, median −9.44**, halves −17.33 / +19.81, V1 index hit 0.525 → **FAIL**. AK dev variants (ATM / one strike ITM) were Black-76 only, not real | **ATC** (12:00–14:30 → 15:10, stop −35 %): model-priced 233 trades +6.85 pts, CI [−0.1, +15.2]; 4 real trades. Live paper record: **UNVERIFIED** (not read; ATC is untouchable). Day-long ATM CE + PE (BF data, CANDIDATE_QUEUE.md): loses > ₹336/lot/day, 3 days in 4 | never tested | never tested |
| **Overnight / 1 day** | never tested | never tested | **BL** (ATM, nearest expiry after the exit day; bhavcopy Jun 2025 – Mar 2026, dev): always-CE −₹847/lot, always-PE +₹238; signals NO_GO. **BN** (2-week ATM; real 2024–26) TOM −₹838/lot (115); always-CE −₹387, PE −₹129 /lot/day. **BO** pre-holiday −₹2,280/lot (34) | never tested | never tested |
| **Multi-day (3–5 d)** | never tested | never tested | **BL** 3 / 5 d: always-CE −₹2,210 / −4,336; always-PE +₹1,065 / +1,059 (drift); REV1 3-d +₹1,044 did not beat PE; worst trades −₹22–24k → NO_GO | never tested | never tested |

Evidence: EXPERIMENT_REGISTRY.md rows; SCALP_RESEARCH.md:60–89 (B), 123–138 (D), 166–192 (H), 2771–2790 and 2848–2870
(AK), 3004–3069 (AL), 4127–4285 (AW–AZ), 4770–4822 (BK, BL), 4868–4936 (BN), 4938–4985 (BO); FAILED_EXPERIMENTS.md;
AGENT_REVIEWS.md cycles 1–5; A4 cycle-1 report §Task 2 / 3; V14_REPORT.md:42–66 (ATC); MODEL_PERFORMANCE.md:54–55 (P1, P2).

**Direction source × hold** (ATM unless stated; every cell FAIL / NO_GO unless marked):

| Family | Seconds – 2 min | 2–20 min | 30–120 min | Rest of day | 1 day + |
|---|---|---|---|---|---|
| None / random / always-CE / always-PE | AL, A4 | H, Z, AX, A4 R9 (gross ≈ 0) | AZ | BF data (straddle) | BL, BN (descriptive) |
| Order flow, book, futures lead | Q, Y, AD, AF, AL | I / K / L order-flow (RUNNING), AP | — | — | — |
| Option chain / positioning / OI | AC, AN | BB, BD | — | — | AA (index only) |
| 1–5-min price patterns, bursts | V, AR | B H1–H4, M, AM, AQ, AI / AH, AG, AU, P1, P2 | D H6 / H7 | — | — |
| Slow trend / momentum | — | AJ (AJ-T draft) | — | **AK (ITM)**, ATC (CANDIDATE, unproven) | BL MOM, BN TREND |
| Calendar / clock | — | BQ, BR, HP-15 (Step 0 NOT RUN) | BM | — | BN TOM, BO |
| Machine learning | — | AE (RUNNING), AW, AX | AZ | — | — |
| Volatility only | — | AY, AX RV_HIGH, BC / BK / N (straddles) | — | — | — |

**What this map says:**
- The strike dimension is nearly empty: one real-price non-ATM test, AK, which was ITM and is now closed.
- The hold dimension is full for ATM, from seconds to 5 days.
- The "1 day +" column has been tested only with calendar and momentum rules, which broke in 2024–26 (R5).

**Data limits for any future strike test (from code and docs):**
- **Breeze bench (allowed):** the files hold only strikes that were ATM at some minute of the day, with **no padding**
  (`breeze_history.py:209–216`). A strike OTM at time t exists only if the index reached it at some point that day,
  possibly later. So a naive OTM / ITM test on the bench **conditions on the future path (look-ahead)**. It must use only
  strikes inside the range traded *before* t.
- **2024–25 clean validation days:** ± 1 strike padding (`breeze_history.py:211–215`), so ITM-1 / OTM-1 is almost always
  present; deeper strikes are present only within the day's range.
- **Recorder (allowed, 25 Nov – 15 Dec):** ATM ± 5 strikes on the two nearest weeklies, real bid / ask
  (SCALP_RESEARCH.md:255). This is the only real-quote source for non-ATM spreads. There are about 14 days, with the
  14:13–14:39 standby gap.
- **Bhavcopy `option_eod`:** all strikes, but daily closes only. It suits overnight and multi-day holds; closes are not
  tradable quotes (CANDIDATE_QUEUE: opens are biased, Part BG recheck).

### 2.2 Theory: the cost hurdle in INDEX POINTS by moneyness and DTE
**Inputs:**
- `costs.charges_per_unit(p, p, '2026-12-16')`: STT 0.15 %, brokerage ₹40 a round trip + GST, at 1 lot.
- Black-76 at F = 25,700 with a flat IV of 13 %.
  - Today's 12:53 ATM straddle (CE 188.05 + PE 173.25, expiry 22 Dec) backs out to an IV of **13.6 %**.
  - No skew is used. V14_REPORT.md:26 says OTM PE IV reaches 1.13 × ATM, which makes OTM puts dearer than shown.
- Round-trip spreads:
  - ATM by DTE (A2: 1–2 DTE ₹0.20–0.25, 3–4 DTE ₹0.35, 5–7 DTE ₹0.40–0.50);
  - ITM scaled by Part AK's ladder (ATM ₹0.30 → 100 ITM ₹0.40 → 150 ITM ₹0.50 → 200 ITM ₹0.65, nearest expiry,
    SCALP_RESEARCH.md:2778–2779);
  - **OTM spreads have never been measured. I used the ATM value (UNVERIFIED).**

**Cost per unit (charges + spread) and hurdle = cost ÷ |delta|, in index points (CE shown; PE symmetric without skew):**

| Strike (K − F) | 1 DTE: premium / delta / cost / **hurdle** | 3 DTE | 6 DTE (≈ the engine's contract) |
|---|---|---|---|
| Deep ITM −300 | 303 / 0.96 / 2.15 / **2.24** | 325 / 0.84 / 2.48 / **2.95** | 360 / 0.76 / 2.84 / **3.73** |
| ITM −200 | 211 / 0.88 / 1.77 / **2.02** | 246 / 0.75 / 2.07 / **2.76** | 289 / 0.68 / 2.38 / **3.49** |
| ITM −100 | 131 / 0.72 / 1.37 / **1.91** | 177 / 0.63 / 1.61 / **2.55** | 225 / 0.60 / 1.86 / **3.12** |
| ITM −50 | 98 / 0.61 / 1.21 / **1.96** | 147 / 0.57 / 1.42 / **2.51** | 197 / 0.55 / 1.64 / **2.98** |
| **ATM** | 70 / 0.50 / 1.14 / **2.28** | 121 / 0.50 / 1.36 / **2.71** | 171 / 0.50 / 1.58 / **3.14** |
| OTM +50 | 48 / 0.39 / 1.09 / **2.80** | 98 / 0.44 / 1.31 / **2.99** | 147 / 0.46 / 1.52 / **3.33** |
| OTM +100 | 31 / 0.29 / 1.05 / **3.68** | 78 / 0.37 / 1.26 / **3.37** | 126 / 0.41 / 1.47 / **3.58** |
| Far OTM +200 | 11 / 0.13 / 1.00 / **7.83** | 47 / 0.26 / 1.19 / **4.61** | 90 / 0.32 / 1.39 / **4.28** |
| Far OTM +300 | 3.2 / 0.04 / 0.98 / **22.2** | 26 / 0.16 / 1.14 / **6.94** | 62 / 0.25 / 1.32 / **5.38** |

**Reading the table:**
- The minimum sits at **ITM 50–100 points**: 1.9 / 2.5 / 3.0 points, against ATM 2.3 / 2.7 / 3.1 (5–15 % lower).
- Deep ITM is worse than ITM-1 for three reasons: STT is charged on a larger sale value, the spread is wider, and delta
  is not quite 1. Deep ITM is also economically a futures substitute; NIFTY futures are out of scope.
- The ₹40 brokerage is fixed per round trip. Cheap far-OTM premiums make it a large share of the premium, and the small
  delta multiplies the hurdle.
- Cross-check: ATM at ₹134 gives ₹1.042 of charges + ₹0.40 spread = ₹1.44 (AGENT_REVIEWS cycle 3, confirmed).

### 2.3 Theory: theta drag, and what a buyer actually bleeds
**Black-76 theta, ₹ a unit (CE, IV 13 %).** Calendar theta per day; "per trading minute" assumes all decay happens in
375 trading minutes of a 252-day year (upper bound for intraday):

| DTE | ATM: per day / per trading min / per hour | ITM −100 | OTM +100 | Far OTM +300 |
|---|---|---|---|---|
| 1 | −34.9 / −0.135 / −8.1 | −29.5 / −0.114 / −6.8 | −29.7 / −0.115 / −6.9 | −8.2 / −0.032 / −1.9 |
| 3 | −20.1 / −0.078 / −4.7 | −19.0 / −0.074 / −4.4 | −19.1 / −0.074 / −4.4 | −12.5 / −0.048 / −2.9 |
| 6 | −14.2 / −0.055 / −3.3 | −13.8 / −0.053 / −3.2 | −13.9 / −0.054 / −3.2 | −11.2 / −0.043 / −2.6 |

**Pure theta is NOT the buyer's cost.** To first order, P&L = Δ·dS + ½Γ·dS² − Θ·dt. Realised gamma pays theta back on
average, and what is left is the **variance premium (VRP)**. Measured on the ATM premium (A4 cycle 1, §Task 2):
- **Breeze, 141 days:** (CE + PE) / 2 gross −0.008 / −0.013 / −0.036 / −0.057 / −0.077 at 2 / 5 / 10 / 15 / 20 min.
  That is ≈ −₹0.004 a minute, every CI contains 0, and ≈ 7 % of the 6-DTE ATM theta.
- **Recorder, 11 non-expiry days, real mids:** −0.16 / −0.32 / −0.66 at 5 / 10 / 20 min, ≈ **−₹0.033 a minute**, about
  60 % of the 6-DTE ATM theta. The two sources disagree; A4 attributes this to LTP vs mid and forward-ATM vs spot-ATM.
- **Overnight (derived from real NSE closes):**
  - Part BN: always-CE / always-PE on the 2-week ATM average −₹258 a lot a day = −₹3.97 a unit. Removing ≈ ₹2.32 of
    costs (charges ₹1.32 at ₹250 + ₹1.00 fills) leaves a gross of about **−₹1.65 a unit a night**.
  - Part BL (nearest expiry after the exit day): −₹305 a lot = −₹4.68 a unit, so a gross of about −₹2.6 (premium ≈ ₹150
    assumed: **UNVERIFIED**).
  - Night before expiry: straddle *sellers* earned +₹844 to +₹1,979 a lot (Part BI, SCALP_RESEARCH.md:4873–4876), i.e. buyers
    lost that much.
- **Mechanism, consistent with the literature (§2.5):** NIFTY option prices decay through the night while little
  variance is realised. Intraday, the buyer is roughly fairly paid before costs.

**By moneyness:** the bleed scales roughly with vega. Per point of delta it is lowest for ITM and highest for OTM
(OTM vega ÷ delta is larger). On 1-DTE contracts, ATM and near-OTM theta per minute is 2.5 × the 6-DTE value. So 0–1 DTE
OTM buys carry the steepest bleed per hour if the VRP is not paid back.

### 2.4 Theory: required direction accuracy vs hold length
**Formula (first order):** p\* = 0.5 + (cost + bleed·h) ÷ (2·|Δ|·E|dS|(h)).
- E|dS| = 12·√(h / 5) index points. This is the project's anchor, "about 12 points in 5 minutes, about 70 in 3½ hours"
  (SCALP_RESEARCH.md:2751–2752).
- Bleed A = 0 (Breeze). Bleed B = ₹0.033 a minute × (vega ÷ ATM vega) (recorder).
- Check: ATM, 5 min, cost 1.5 gives p\* = 0.625. This reproduces Part AK's "about 62 % at 5 minutes".

**6 DTE (the engine's contract), p\* with bleed A / B:**

| Strike | 2 min | 10 min | 20 min | 60 min | 120 min | 240 min |
|---|---|---|---|---|---|---|
| ITM −300 | 0.746 / 0.750 | 0.610 / 0.620 | 0.578 / 0.592 | 0.545 / 0.569 | 0.532 / 0.566 | 0.522 / 0.571 |
| ITM −100 | 0.705 / 0.713 | 0.592 / 0.608 | 0.565 / 0.587 | 0.538 / 0.576 | 0.527 / 0.581 | 0.519 / 0.596 |
| ITM −50 | 0.697 / 0.704 | 0.588 / 0.605 | 0.562 / 0.587 | 0.536 / 0.579 | 0.525 / 0.586 | 0.518 / 0.604 |
| **ATM** | 0.707 / 0.715 | 0.592 / 0.612 | 0.565 / 0.593 | 0.538 / 0.585 | 0.527 / 0.594 | 0.519 / 0.614 |
| OTM +100 | 0.736 / 0.746 | 0.606 / 0.629 | 0.575 / 0.607 | 0.543 / 0.600 | 0.530 / 0.610 | 0.522 / 0.635 |
| OTM +300 | 0.854 / 0.868 | 0.659 / 0.690 | 0.612 / 0.656 | 0.565 / 0.641 | 0.546 / 0.654 | 0.532 / 0.685 |

**1 DTE, ATM vs ITM −100**, bleed A: 0.650 vs 0.626 (2 min), 0.567 vs 0.556 (10 min), 0.527 vs 0.523 (60 min).

**Reading:**
- **Hold length moves p\* by 15–20 points (0.71 → 0.52). Strike moves it by ≤ 1.5 points between ATM and ITM-1.** OTM
  only makes it worse.
- If the recorder's bleed is the true one, p\* bottoms out at **≈ 0.58 around 60 minutes** and rises after that. A longer
  hold then helps only up to about an hour, and ITM gains relative to ATM as the hold lengthens (bleed per delta is smaller).
- Measured direction accuracy on tradable quantities:
  - 0.50–0.52 on the premium to 120 s (A4);
  - AUC 0.48–0.51 given a big move (AW);
  - 0.47–0.53 for every 1–5-minute family;
  - 0.498 for the intraday-momentum effect on validation (AK);
  - 0.474 for Day memory (AI).

  **None reaches even the most lenient cell (≈ 0.52 at 240 minutes, ITM, bleed A).** So the binding constraint is the
  absence of direction skill. Costs bind as well below about 5 minutes. Theta / VRP binds for overnight and multi-day holds.
- **Power:**
  - A3: one trade's SD is ₹7–12 a unit, so detecting +₹0.5 a unit at 80 % power needs ≈ 1,240–3,350 trades.
  - At long holds the SD grows (AK: ≈ ₹68 a unit per trade). Testing a 0.53 rest-of-day edge would need thousands of days.
  - So a **rest-of-day hypothesis cannot be validated on the ≈ 175 clean 2024–25 non-expiry days** unless its edge is
    very large. This limit is as real as the cost hurdle.

### 2.5 Literature: buyer returns by moneyness and horizon (sceptical)
| Source | Finding | Relevance / caveat |
|---|---|---|
| Coval & Shumway 2001, *JF* 56(3) ([EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:56:y:2001:i:3:p:983-1009); [PDF](https://typeset.io/pdf/expected-option-returns-3jlmb0lesi.pdf)) | S&P 500 index options. Zero-beta ATM straddles lose ≈ 3 % a week. Put returns are below the risk-free rate, and their expected return falls as the strike falls. | A buyer of volatility pays a premium. Deep-OTM puts are the worst. US data. |
| Constantinides, Jackwerth & Savov ([WP](https://kops.uni-konstanz.de/server/api/core/bitstreams/d9eb4523-5c7e-45ad-9f79-7365493dd758/content)) | S&P 500 call returns (leverage-unadjusted) *fall* with strike, against the Coval & Shumway prediction. | OTM calls are also poor buys. |
| Boyer & Vorkink 2014, *JF* 69(4) ([IDEAS](https://ideas.repec.org/a/bla/jfinan/v69y2014i4p1485-1527.html)) | Equity options. High ex-ante skewness (short-dated OTM) → strongly lower returns; weekly spreads of about 10–50 %. | The lottery premium sits in OTM, short-dated options: the NIFTY weekly OTM buyer's segment. Equity options, US. |
| Bali & Murray 2013, *JFQA* 48(4) ([Cambridge](https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/does-riskneutral-skewness-predict-the-crosssection-of-equity-option-portfolio-returns/EEA6370E45B2B3C10139A60A5AEC1DAD)) | Risk-neutral skewness is negatively related to the returns of skewness assets. | Same direction. Later work disputes the sign at short horizons. |
| Muravyev & Ni 2020, *JFE* 136(1) ([IDEAS](https://ideas.repec.org/a/eee/jfinec/v136y2020i1p219-238.html)) | S&P delta-hedged option returns: overnight strongly negative, intraday ≈ 0 to positive. Holds across moneyness and maturity. | **Intraday holds avoid most of the VRP; overnight holds pay it.** |
| **Bhat, Pandey & Rao 2024, *J. Futures Markets* 44:1320–1337 (NIFTY options 2017–20)** ([vLex abstract](https://law-journals-books.vlex.com/vid/the-asymmetry-in-day-1115554990)) | Short positions: intraday returns negative and insignificant; overnight returns positive and highly significant. The pattern holds across calls / puts, moneyness and maturity. VRP ≈ compensation for overnight risk. | **India-specific.** The long-side mirror: a buyer loses overnight and is about even intraday. Matches our Breeze R9 (intraday gross ≈ 0) and BN / BL (overnight bleed). Per-moneyness numbers not seen (abstract only: **UNVERIFIED**). |
| Agarwal, Ghosh, Prabhala & Zhao, "Animal Spirits on Steroids" (CFR WP 25-09; AEA 2026) ([AEA](https://www.aeaweb.org/conference/2026/program/paper/StD8aadb)) | All NSE option trades 2007–21. Retail prefers short-maturity, cheap OTM options and short-lived bets (median holding 0 days). Retail lost INR 506 bn. | The retail-favoured segment loses. Breakdown by moneyness and holding period **UNVERIFIED** (full text not read; the PDF link returned 404). |
| SEBI F&O studies: FY22–24 ([SEBI press release](https://www.sebi.gov.in/media-and-notifications/press-releases/sep-2024/updated-sebi-study-reveals-93-of-individual-traders-incurred-losses-in-equity-fando-between-fy22-and-fy24-aggregate-losses-exceed-1-8-lakh-crores-over-three-years_86906.html)), FY25 ([Business Standard](https://www.business-standard.com/markets/news/net-losses-of-traders-in-fo-widens-in-fy25-sebi-study-125070701221_1.html)) | 93 % of individuals lost over FY22–24; 91 % in FY25 (net ₹1,05,603 cr). | No split by moneyness or hold in what I read. The "93 % were option buyers" figure is from NISM commentary ([NISM](https://www.nism.ac.in/?p=40677)), **UNVERIFIED** against the primary source. |
| Beckmeyer, Branger & Gayda 2023 ([summary](https://www.cxoadvisory.com/individual-investing/retail-0dte-option-trader-performance)) | US 0-DTE retail losses; about 60 % of the loss is transaction costs, and buyers pay the VRP. | 0-DTE: cheaper per trade, but the loss is mainly cost plus expensiveness. |
| Sankar, Ramachandran & Lukose 2020, *IREF* 70 ([EconPapers](https://econpapers.repec.org/RePEc:eee:reveco:v:70:y:2020:i:c:p:321-334)) | Variance risk is priced in India. | Buyers pay a VRP on average. |

**Synthesis: the least negative buyer cell.**
- **Moneyness:** at- to slightly-in-the-money (low skewness, low vega per delta). Far-OTM and OTM puts are the most
  overpriced: lottery demand, put skew, Boyer & Vorkink, Coval & Shumway.
- **Horizon:** **intraday only** (Muravyev & Ni; Bhat et al. for NIFTY).

That is exactly the region the owner already trades. The literature supports the ATM / intraday constraint. It gives
no reason to expect OTM or overnight holds to help.

## 3. Verdict table
| Claim | Status |
|---|---|
| Only one Part (AK) tested a non-ATM strike on real prices; OTM / far-OTM / deep-ITM never tested | **CONFIRMED** (registry and SCALP_RESEARCH grep for ITM / OTM / moneyness) |
| ITM 1–2 strikes has the lowest cost per index point; the gain over ATM is ≤ 15 % (≤ 1.5 accuracy points) | **CONFIRMED** by arithmetic (`costs.py` + Black-76). The OTM spread input is **UNVERIFIED** |
| Hold length is the dominant lever on the required accuracy | **CONFIRMED** by arithmetic. The bleed input is disputed between Breeze and the recorder |
| Buyers lose the VRP overnight and are ≈ fair intraday (NIFTY) | **CONFIRMED** in direction (Bhat 2024 abstract; A4 R9; BN / BL derived). Magnitude by moneyness **UNVERIFIED** |
| Any strike × hold alternative shows positive net expectancy on validation | **REFUTED** for everything tested; **never tested** for OTM / deep ITM and for ITM at 2–120 min |
| A strike × hold grid search would be legitimate | **REFUTED**: 5 strikes × 6 holds = 30 cells → Bonferroni p < 0.0017, ≥ 1,200 trades per cell; that is parameter fishing |

## 4. Recommendations (at most 4 cells, ranked; none activates anything)
**T1. Instrument audit on real quotes: spread and bleed by moneyness. Descriptive, recorder dev days.**
- *Cell:* ITM-2 / ITM-1 / ATM / OTM-1 / OTM-2 × next weekly and nearest weekly × holds 5 / 20 / 60 min × random entries.
  Day-clustered means of: round-trip spread, mid-to-mid bleed, net per unit, and net per index point of delta.
- *Reason (not "it might backtest better"):*
  - Two inputs in this report are unmeasured: OTM spreads, and bleed by moneyness. They decide the instrument for any
    future signal.
  - The literature makes a falsifiable prediction: bleed per delta-point rises from ITM to OTM (Boyer & Vorkink;
    Coval & Shumway).
- *Prior:*
  - ITM-1 cost per delta-point < ATM: ≈ 70 %.
  - OTM bleed per delta > ATM: ≈ 70 %.
  - Any cell net-positive unconditionally: ≤ 1 %.
- *Cost and risk:*
  - Light: ≈ 14 allowed recorder days, after 15:45.
  - No alpha spent, because this is development data and nothing is traded.
  - Risk: the standby gap; only one regime.

**T2. Intraday side-agnostic bleed by moneyness and hold length (Bhat et al. mechanism). Descriptive, Breeze bench.**
- *Cell:*
  - Measure: (CE + PE) / 2 gross and net, used only as a measurement (no straddle is traded).
  - Strikes: ATM, ITM-1, ITM-2, OTM-1, OTM-2.
  - Holds: 20 / 60 / 120 min and to 15:20. **Never overnight.**
  - Allowed bench days only.
  - **Strike set restricted to strikes inside the index range traded before t**, to avoid the bench's look-ahead (§2.1).
- *Reason:*
  - It tests the one documented NIFTY structural fact that bears on the owner's constraints: intraday long options are
    about fair and the VRP is overnight.
  - It extends A4's ATM-only R9 to the strikes and holds the owner asked about.
  - If ITM intraday gross is ≥ 0 at 60–330 min, the hurdle there is costs only (p\* ≈ 0.52–0.54). Any future
    direction work should then target that cell, not 2–20 min.
- *Prior:*
  - Gross ≈ 0 everywhere: ≈ 70 %.
  - Gross clearly > 0 for ITM: ≈ 10 %.
  - Net > 0: ≤ 2 %.
- *Cost:* light, about 1 hour of compute before 08:45 or after 15:45. *Risk:* overlapping rows; it must be scored
  non-overlapping (the AY lesson).

**T3. Conditional only: instrument for a signal that has ALREADY passed.**
- If AJ-T or HP-15 ever passes on ATM, a separately pre-registered check would score the same signals on ITM-1 (chosen
  now, from §2.2). It would run on the next unused data with its own alpha.
- *Reason:* lower cost per delta and a lower lottery premium. This is a cost mechanism, not a new edge.
- Changing AJ-T or HP-15 now is forbidden (A4 review). Prior that ITM-1 beats ATM given a real edge: ≈ 60 %.
- *Cost:* none until a pass.

**Explicitly NOT proposed (each would be parameter fishing, or is already answered):**
- **Far OTM:** hurdle 4–22 points; the most overpriced segment in every study.
- **OTM 1–2 as a strategy:** worse hurdle, and the lottery premium.
- **Deep ITM:** worse than ITM-1, and a futures substitute (out of scope).
- **Overnight / multi-day:** VRP paid nightly; BL / BN / BO failed on real prices.
- **Seconds – 2 min:** p\* ≥ 0.63–0.85 against 0.50–0.52 measured.
- **Longer holds for an existing failed direction rule:** AK, AZ and D already did this.

## 5. Data read
- **Documents:** TEAM_RULES.md, DATA_ACCESS_RULES.md, EXPERIMENT_REGISTRY.md, FAILED_EXPERIMENTS.md, AGENT_REVIEWS.md,
  CANDIDATE_QUEUE.md, MODEL_PERFORMANCE.md (grep), V14_REPORT.md:26 and 42–66.
- **SCALP_RESEARCH.md lines:** 1–192, 240–278, 1192–1254, 2627–2895, 3004–3069, 4127–4304, 4770–4985 (and grep).
- **Agent reports:** A2 data report (spread lines), A1 cycle 5, A4 red team (lines 100–175).
- **Code:** `ml_pipeline/costs.py`, `ml_pipeline/breeze_history.py:184–226`.
- **Live app:** one GET to `localhost:3001/scalp/signal` at 12:53 (spot 25,683.9; ATM 25,700 CE 188.05 / PE 173.25, expiry
  22 Dec).
- **Not opened:** any data file, the DB, or the protected folders.

## 6. Limitations
- **Greeks:**
  - Black-76 with a flat 13 % IV and no skew. Put skew makes OTM puts dearer than shown.
  - The trading-minute theta is an upper-bound convention.
  - p\* is first-order (constant delta, move size independent of whether the call is right).
- **OTM spreads:** never measured; assumed equal to ATM. Deep-ITM spreads are extrapolated beyond 200 points.
- **E|dS| anchor:** the project's own text (12 points in 5 minutes at an index of about 24–26k). It is not re-measured
  today, which I did not do because the market was open.
- **Overnight gross bleed:** derived from published Part BN / BL means with assumed premiums. It is not a measurement.
- **Not checked:** ATC's live paper record, and the Bhat et al. per-moneyness tables (I read the abstract only).
- **Validation data for any future strike test:**
  - The 2024–25 non-expiry days are the only clean set.
  - Their padding is ± 1 strike only.
  - NIFTY lot sizes differed then: about 25 until Nov 2024, then 75 (**UNVERIFIED** exact dates). Results must be stated
    per 65 units at today's charges.
  - Alpha left on that set after AJ-T (2.5 %) and HP-15 (1.25 %) is about 1.25 % under A4's 5 % cap.
