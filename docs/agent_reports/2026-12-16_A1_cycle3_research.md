# A1 cycle 3: wider search for a new mechanism for 2–20 min nearest-ATM CE/PE buying

Author: Agent 1 (Quantitative Research Scientist). Written 11:18–11:40 IST, 16 Dec 2026 (shell `date`: 11:18:21 at
start, 11:24:55 at the last check). The market was open, so **no market data was loaded**. The only computations were:
- cost and Black-Scholes arithmetic with no data;
- a listing of `_complete` markers.

No file was edited and no process was touched. I read no protected data.

## 1. Summary

1. **None of the candidates qualifies with good odds.** I checked 15 angles against the registry, the do-not list and
   the cycle-1 and cycle-2 rejections. 14 are already tested, blocked by arithmetic, too rare to test, out of scope, or
   variants of failed rules.
2. **Every size or volatility call on the engine's 7-DTE contract is blocked by arithmetic.** It needs one of:
   - a 10-minute RMS index move ≥ 55 points, which is 2.2× what the premium prices;
   - an implied-volatility rise of ≥ 0.14 vol point within 15 minutes.

   The project's own by-hour and by-volatility cells are negative in every month (SCALP_RESEARCH.md:4256–4258). This
   closes the brief's angles on intraday VRP sign flips, IV term structure and skew timing, lunchtime and the Europe
   open as **size** ideas.
3. **The only new direction mechanism not in the registry is intraday periodicity: "same clock slot, same direction".**
   - Mechanism: institutional VWAP and market-on-close schedules repeat at the same time each day.
   - Evidence: Heston, Korajczyk & Sadka 2010 JF, and the 2025 out-of-sample follow-up.
   - **But all published evidence is cross-sectional (market-adjusted), and HKS state that it loses after the
     spread.** No index-level or NIFTY evidence was found.
   - Honest pass probability: **≈ 2 %**. A draft pre-registration ("HP-15") is in §5. It is gated by a zero-cost
     descriptive Step 0 on allowed bench days.
4. **Expected value is small.** About 0.02 × ≈ ₹40k a year per lot if real, so ≈ ₹800 a year. The real cost is
   spending part of the clean 2024–25 non-expiry validation set, which AJ-T also needs. **Recommendation:** run Step 0
   only; register HP-15 only if Step 0 passes its gate. Otherwise: nothing to add.

## 2. Cost and arithmetic used for every candidate

The cost is the formula from `ml_pipeline/costs.py:24–31, 72–80`: STT 0.15 %, brokerage ₹20 per order plus GST,
exchange fee 0.03503 %, stamp duty. I evaluated it at the median engine premium of ₹134, with an ATM spread of ₹0.40
(A2).

| Item | Value |
|---|---|
| Charges per unit (1 lot, 65) | ₹1.042 (of which ₹0.726 is brokerage + GST) |
| Round trip incl. ₹0.40 spread | **₹1.44 a unit (₹94 a lot)** |
| Index points needed for a direction trade at Δ 0.5 (gamma ≈ theta on average) | **2.9 points per trade**, at any horizon |
| Γ per point / vega per vol point (7-DTE ATM, IV ≈ 9.3 %) | 0.00119 / **₹14.4** |

The table below is for a single long option with no direction call (a size or volatility bet). The clock is
trading-time, 5 days × 375 minutes. The script is inline Python with no data; its output was printed at 11:24.

| Hold | θ ₹/unit | RMS move priced (pts) | RMS move needed to cover θ + cost (pts) | Ratio needed |
|---|---|---|---|---|
| 5 min | 0.18 | 17.4 | 52.2 | 3.0× |
| 10 min | 0.36 | 24.5 | 55.1 | 2.2× |
| 15 min | 0.54 | 30.1 | 57.7 | 1.9× |
| 20 min | 0.72 | 34.7 | 60.3 | 1.7× |

The vega route: an IV rise of (1.44 + 0.54) / 14.4 = **0.14 vol point within 15 minutes** pays the trade.

Is there a systematic intraday IV or variance pattern to exploit?
- **Muravyev & Ni (2020 JFE).** They find intraday delta-hedged index-option returns of +0.3 % of option value per
  day ([RePEc](https://ideas.repec.org/a/eee/jfinec/v136y2020i1p219-238.html)). That is ≈ ₹0.4 per day on ₹134, or
  ≈ ₹0.016 per 15 minutes: 1 % of the cost.
- **Bhat, Pandey & Rao (2024 JFM), on NIFTY.** Intraday short-option returns are "largely negative and insignificant",
  and the pattern differs for calls and puts before and after noon. No magnitudes were available
  ([vLex](https://law-journals-books.vlex.com/vid/the-asymmetry-in-day-1115554990)).
- **The project's own result.** Side-agnostic net by hour and by days to expiry is "negative in every cell and month
  at 5, 10, 15 and 20 minutes (−₹0.92 to −₹1.67)" (SCALP_RESEARCH.md:4256–4258, Part AY follow-up).

**Conclusion: on the 7-DTE contract, only direction can pay.** The hurdle is 2.9 index points of expected move per
trade, which is ≈ 0.55–0.58 accuracy at 15 minutes (cycle 1 measured 0.577 empirically). The 0-DTE size route stays
with cycle 2's H0DTE-V and its Step 0.

**Power.** I used A3's formula n = 6.18·σ²/δ², with a per-trade σ of ₹12–20 at 15 minutes (A4 used ≈ ₹20 for AJ-T).
- At n = 300 the detectable net edge is δ ≈ ₹1.7–2.9 a unit.
- At n = 450 it is ₹1.4–2.3.

Any candidate whose credible edge is below ≈ ₹1.5 a unit net cannot be confirmed on the 2024–25 set.

## 3. Candidates examined (registry checked for each)

| # | Angle (brief) | Mechanism: who loses | Evidence | Tested here? | Verdict |
|---|---|---|---|---|---|
| C1 | Intraday VRP sign flips (implied < realised at 5–20 min) | Option sellers under-price short bursts | Muravyev & Ni; Bhat et al. (above) | AX, AY (rv300/IV deciles; by hour) | **Blocked by arithmetic** on 7-DTE (needs 1.7–3.0×); AY by-hour cells all negative. 0-DTE version = cycle-2 H0DTE-V (pending Step 0). Not re-proposed. |
| C2 | IV term structure / skew changes as timing | Slow repricing of the surface | No intraday NIFTY study found | BB (IV, skew, term, VIX before 207 onsets: no lead; look-ahead trap), AA | As size: blocked (§2). As direction: BB closed. **Rejected.** |
| C3 | Scheduled releases in Indian hours: RBI policy 10:00, India WPI ≈ 12:00, euro-area flash PMIs ≈ 14:00–14:30 IST, BoJ (variable morning) | Slow digestion of surprises | RBI WP 03/2024 ([RBI](https://website.rbi.org.in/documents/87730/30842423/WPS+No.+03+2024+Equity+Markets+and+Monetary+Policy+Surprises.pdf)): equity reacts to the *path* factor in tight windows; Prabu et al. 2016 and Sasidharan 2009: no or weak effect; no minute-level WPI/PMI study found | RBI drift rejected 15 Dec (CANDIDATE_QUEUE) | **TOO_FEW.** About 6 RBI + 12 WPI events a year. The PMI link to NIFTY is unproven. At σ ₹12 and 40 events, it needs δ ≥ ₹4.7 a unit (≈ 9 pts net of cost); no source supports a continuation that size. The surprise needs consensus data (often paid). **Rejected.** |
| C4 | Heavyweight intraday result announcements (e.g. results released during market hours), continuation in the index | Slow diffusion of firm news | Christensen, Timmermann & Veliyev ([arXiv 2601.08962](https://arxiv.org/abs/2601.08962)): announcements cause jumps and market co-jumps, and post-announcement strategy returns are "consistent with efficient price formation after 2016". Indian studies are daily and mixed ([Emerald 2019](https://www.emerald.com/insight/content/doi/10.1108/AJAR-04-2019-0023/full/html)). | AD (heavy-stock trades, 0.516) is related but not the same | **TOO_FEW + weak evidence.** Estimate **UNVERIFIED**: ≈ 30–40 large-weight intraday announcements in the 2024–25 window, needing δ ≥ ₹4–5 a unit. Timestamps would need an owner-approved NSE download. **Rejected.** |
| C5 | Index rebalancing / MSCI / ex-dividend of heavyweights | Index funds trade at the close; ex-dividend is mechanical | — | BQ, BR (closing auction: derivatives already priced); ex-dividend is priced into F | **Rejected** (close-auction tests; carry is known). |
| C6 | Market-wide circuit / halts | Forced liquidation | — | — | No NIFTY index circuit since Mar 2020 (≈ 0 events in 2024–26). **Rejected** (no sample). |
| C7 | Option-implied jump risk (skew / RR) as a direction signal | Crash insurance demand foreshadows falls | Cross-sectional weekly evidence only (Xing–Zhang–Zhao 2010; Cremers–Weinbaum 2010, [JFQA](https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/deviations-from-putcall-parity-and-stock-return-predictability/D9BA8F97580328AAFD7988B092FE5D50)) | BB (skew), AA | Horizon is weeks, not minutes. **Rejected.** |
| C8 | ATM CE/PE quote-update / book asymmetry; parity forward vs spot | Options traders overreact, or MMs' inventory pushes the forward | KOSPI 200: parity disparity predicts spot, read as option-trader overreaction ([CBS PDF](https://research-api.cbs.dk/ws/portalfiles/portal/60755923/306868_Trading_on_deviations_from_put_call_parity_and_mean_reversion.pdf)); Muravyev 2016 JF: order imbalance predicts option returns via inventory ([vLex](https://law-journals-books.vlex.com/vid/order-flow-and-expected-855678134)) | Y, AC (`syn_lead15`), AN (`lead`, `lead_chg5` 0.588 on the INDEX, `lead_chg60` 0.518; SCALP_RESEARCH.md:3242–3262), AP; A4: premium direction 0.50–0.51 to 60 s | **Covered.** Signed option flow is not observable (R6). Inventory pressure works *against* the buyer (retail = 93 % buyers, SEBI). Do-not list (AN, AP). **Rejected.** |
| C9 | Cross-asset lead: USDINR | FPI flows hit INR first | No minute-level NIFTY lead study found | — | No intraday history on disk. Currency derivatives are futures and options (scope). **Rejected.** |
| C10 | Global session opens (Europe ≈ 13:30 IST, US pre-market) | New information and liquidity at the open | No study found; one TradingView anecdote only | Hour cells in AY (size) | Size: blocked (§2). Direction: no data (ES and DAX are futures or paid intraday). US cash opens after the NSE close. **Folded into C15** as one clock slot; no separate test. |
| C11 | Lunchtime liquidity drop | Thin book, so temporary impact reverses | HKS 2010: reversal < 1 hour from liquidity imbalance | AU stretch-fade (AUC 0.506), V, H3 fade, AY by hour | Size: worse at lunch. Fade: variant of failed fades. **Rejected.** |
| C12 | SENSEX-expiry-day hedging spill-over into NIFTY (BSE Thursday expiry) | Dealer gamma hedging of SENSEX 0-DTE in shared stocks | None found; SEBI Jane Street order shows that expiry-day paths can be steered | BM (expiry-close direction flipped across years: 0.28 vs 0.60) | Sign is not predictable (R5). The SENSEX expiry weekday changed twice in 2025 (Fri → Tue → Thu, **UNVERIFIED** detail). **Rejected.** |
| C13 | Retail "09:20 short-straddle" stop cascades | Short-straddle algos buy back a leg at a fixed % stop, so momentum | Practitioner folklore only; no study | H1 (ORB), AQ (momentum entry after a move) | Variant of do-not-list items (AB opening, AQ confirmation). **Rejected.** |
| C14 | Muravyev–Ni intraday option premium (long by day) | Option prices ignore that intraday variance > overnight | JFE 2020; NIFTY replication insignificant | AY hour cells | ≈ ₹0.016 per 15 minutes against a ₹1.44 cost. **Rejected** (arithmetic). |
| **C15** | **Intraday periodicity: the same 15-min clock slot repeats its direction across days** | Institutions run repeated VWAP / TWAP / MOC schedules at the same clock time on successive days; the liquidity providers on the other side lose | HKS 2010 JF ([arXiv 1005.3535](https://arxiv.org/pdf/1005.3535.pdf)): same-interval continuation for ≥ 40 days, strongest in the first and last half-hour; Haendler, Heston, Korajczyk & Sadka 2025 ([SSRN 5749704](https://papers.ssrn.com/ab_id=5749704), abstract via search only): persists out of sample, open = VWAP, close = MOC. **Against:** cross-sectional and market-adjusted, about 1.75–3 bp decile spread per half-hour; HKS write that strategies "lose money, after paying the bid-ask spread"; no index-level or NIFTY evidence; CSI 300 futures show cross-day **reversal** of the last 3 hours ([TEDE](https://bme.vgtu.lt/index.php/TEDE/article/download/22634/12772)) | **Not in the registry.** Closest: the fixed time-of-day drift (CANDIDATE_QUEUE "Fixed 15:00 → 15:25 fall", rejected as regime: 9 of 16 months); AK; BM | **Only surviving candidate. Pass odds ≈ 2 %** (§4–5). |

## 4. C15 in detail

**Why it is not just the rejected "fixed time-of-day drift".** The rejected item used a constant rule for all
months, and it broke because regimes switch (R5). HKS-type periodicity says the slot's sign comes from **the last
~20 days only**, so it adapts to regime. That is the claimed new reason. A4 may still judge it a variant. I flag this
openly.

**Why the arithmetic is not hopeless (design property).** The 15-minute slot SD is ≈ 24 index points (cycle-2
estimate of realised 10-min SD 19.6 points, scaled; **UNVERIFIED**). A slot triggers only when its trailing 20-day
mean has |t| ≥ 2. Such a slot's historical mean is ≥ 2 × 24 / √20 ≈ **10.7 points**. If about 30 % of it persists
(≈ 3.2 points), that beats the 2.9-point hurdle. So the rule bets only where past drift is large enough for partial
persistence to pay.

**Why the odds are still low (≈ 2 %).**
1. There is no published index-level evidence. HKS remove the market component, and the market-level effect may be
   zero.
2. HKS: unprofitable after spreads even for stocks, whose effect is larger than any index effect.
3. The project's history: every calendar or clock effect broke in 2024–26 (BM, BN, BO, AK, R5).
4. Power: a δ ≈ ₹1.7–2.9 a unit net is needed to be detectable at n ≈ 300.

**Value if real.** About 1–2 trades a day × ₹1.7 × 65 × 250 days ≈ ₹28–55k a year per lot, before live slippage.
Expected value ≈ 0.02 × ₹40k ≈ **₹800 a year**.

## 5. Draft pre-registration "HP-15" (NOT registered; owner and A4 decide)

**Step 0: descriptive, zero cost.**
- Run it only outside market hours, for example in the 19:02 cycle.
- Data: allowed bench, 132 days, `data/history_bench/*.pkl`, synthetic forward F path only. CE_/PE_ files are used
  only for the money row.
- Compute:
  - (a) the pooled slope of slot return on the trailing 20-day same-slot mean, with a day-clustered SE, per month;
  - (b) the rule below, net per unit.
- **Gate (fixed now):** continue only if the slope is > 0 in ≥ 5 of 7 months **and** the rule's dev mean net is > 0.
  Otherwise C15 is closed, with one line in FAILED_EXPERIMENTS.

**Rule (every parameter fixed here, before any data is seen).**
- **Slots.** 15-minute clock slots with starts 09:30, 09:45, …, 14:45 (22 slots).
  - 09:15–09:30 is excluded: opening, AB do-not list, wide spreads.
  - 15:00–15:30 is excluded: closing-auction rules changed on 7 Dec 2026 (Part BR).
- **Signal.** For slot k on day d: r_k(d') = F(slot end) − F(slot start) in index points, over the previous **N = 20**
  trading days that have that slot complete. Let m_k be the mean and s_k the SD, with t_k = m_k / (s_k / √20).
  - Trade only if |t_k| ≥ **2.0**.
  - No other N or threshold may be tried.
- **Side.** m_k > 0 → buy the nearest-ATM weekly CE; m_k < 0 → buy the PE. Strike = 50 × round(F / 50) at the slot start.
- **Entry and exit.** Entry at the ask 1 s after the slot start; exit at the bid at the slot start + 900 s. No stop,
  no target. One position at a time: slots are non-overlapping by construction. At most 3 trades a day: take the
  highest |t| first and then by time; this cap is fixed.
- **Contracts and days.**
  - Non-expiry days only for trades.
  - The rolling statistics use all days, expiry days included (past data only).
  - Synthetic forward from CE/PE only. No futures files.
- **Costs.**
  - `ml_pipeline/costs.py` at **today's STT 0.15 %** for every day, 1 lot.
  - On Breeze history the book is a proxy: bar close ± ₹0.20 half-spread (A4's AJ-T bar).
  - Worse-fill check: ± ₹0.35.

**Data.**
- **Development:** Step 0 bench days only (allowed; already seen by other Parts, so the dev result is descriptive).
- **Validation:** the 2024–25 history **non-expiry** 1-s option files, which are the clean set per the
  DATA_ACCESS_RULES correction. The first 20 trading days are warm-up only, with no trades.
  - It needs ≥ 200 complete days. Today 0 of the 2024–25 folders carry `_complete` (listing at 11:24).
  - **Shared with AJ-T:** the α split must be fixed before either opens the data. My proposal: AJ-T 2.5 %, HP-15
    1.25 %, one-sided.
- **Optional:** forward recorder sessions scored offline, for parity only.

**PASS (all required; otherwise FAIL and C15 is closed).**
1. ≥ 300 trades, or the A3 minimum for the observed σ at δ = ₹1.5, whichever is larger.
2. Mean net per unit > 0 at today's charges.
3. Day-clustered bootstrap (2,000 resamples, seed 7): the one-sided bound at the agreed α is > 0.
4. Both date halves > 0, and ≥ 3 of 4 quarters > 0.
5. Mean net > 0 at ± ₹0.35 half-spread.
6. Mean net > 0 without the 3 best days.
7. The trade side beats the opposite side on the same trades.

**Falsifiable predictions.**
- The pooled same-slot slope is > 0 on validation.
- Net rises with |t_k|.
- The effect does not vanish when the previous slot's return today is controlled for. If it does vanish, it is
  plain intraday momentum, i.e. AK / AQ territory.
- If the profit comes only from 14:30–14:45, it is a close-flow regime and not periodicity.

## 6. Verdict table

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| V1 | On 7-DTE, a size/vol-only long ATM needs ≥ 1.7–3.0× the priced RMS move or +0.14 vol point in 15 min | **CONFIRMED** (arithmetic) | §2, `costs.py` formula |
| V2 | A systematic intraday time-of-day variance or IV pattern pays a long option | **REFUTED** for this project's data | SCALP_RESEARCH.md:4256–4258; Muravyev–Ni magnitude |
| V3 | Indian-hours scheduled releases give a testable 2–20 min edge | **UNVERIFIED** and untestable (TOO_FEW) | §3 C3 |
| V4 | Intraday result announcements in heavyweights leave a tradable index drift | **UNVERIFIED** (US evidence says efficient after 2016; TOO_FEW) | §3 C4 |
| V5 | Same-slot periodicity exists at NIFTY index level | **UNVERIFIED** (only cross-sectional evidence) | §3 C15 |
| V6 | Parity / quote-asymmetry ideas are new | **REFUTED** (covered by Y, AC, AN, AP) | SCALP_RESEARCH.md:1696, 3242–3262 |

## 7. Recommendations (ranked by pass probability × ₹ value)

| Rank | Action | Odds × value | Cost | Risk |
|---|---|---|---|---|
| 1 | HP-15 **Step 0 only** (descriptive, allowed bench), after the close | ≈ 2 % × ≈ ₹40k a year ≈ ₹800 a year; mainly it closes a gap cheaply | ≈ 1 hour of compute and code, zero ₹ | None (dev data) |
| 2 | Register HP-15 only if Step 0 passes its gate, with the α split against AJ-T fixed first | Same | Spends part of the 2024–25 α | Multiplicity on the one clean set |
| 3 | No further search for 2–20 min size or volatility ideas on the 7-DTE contract | Closed by arithmetic | — | — |
| 4 | Treat C3 and C4 (event ideas) as closed unless the owner approves a free NSE announcement-timestamp download **and** accepts a ≥ ₹4–5 / unit detectability floor | < 1 % | Download sessions | Low power |

The honest state: **no candidate this cycle has a realistic chance (> 5 %) of passing.** The best-documented
remaining lever is still cost (multi-lot brokerage; cycle 1 §2.3.3), and that is a capital decision, not research.

## 8. Data and files read

- **Docs:**
  - TEAM_RULES, DATA_ACCESS_RULES (including the correction)
  - AGENT_REVIEWS (cycles 1–2)
  - EXPERIMENT_REGISTRY, FAILED_EXPERIMENTS, CANDIDATE_QUEUE
  - my reports `2026-12-16_A1_research.md` and `2026-12-16_A1_cycle2_0dte.md`
  - SCALP_RESEARCH.md:4188–4270 (AX, AY), plus grep hits at 534, 544–552, 1696, 3195–3262, 3790
- **Code:** `ml_pipeline/costs.py:15–85`.
- **Data:** none loaded. Only `data/breeze_1s/` folder names and `_complete` markers for 2024-07 … 2025-05 were
  listed: 47 folders, 0 complete. No protected file contents were read and nothing from 16 Dec was opened.
- **Web:** the sources linked in §2–§3. SSRN 5749704 returned HTTP 403, so its content comes from a search summary
  (**UNVERIFIED**). HKS was read via ar5iv. The Bhat et al. and Muravyev 2016 pages were excerpts only.

## 9. Limitations

- The literature was read at abstract or excerpt level. No study tests index-level intraday periodicity, and none
  tests NIFTY at all.
- Several inputs are approximations or estimates:
  - the Black-Scholes approximation uses a uniform trading-time clock;
  - the slot SD of 24 points and the per-trade σ of ₹12–20 are carried over from earlier reports (**UNVERIFIED**);
  - the event counts in C3 and C4 are my estimates (**UNVERIFIED**).
- Nothing was computed on data, so every "odds" figure is a judgement, not a measurement.
