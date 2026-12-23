# A1, cycle 7: direction-signal search for nearest-ATM CE/PE at a 30–60 min hold (16 Dec 2026)

Agent 1 (research). Written 18:26–18:40 IST, 16 Dec 2026 (shell `date`), market closed. Research only: paper, nothing
activated, the owner's trading rules (nearest ATM, 2–20 min) are unchanged. No project file other than this report was
written. No protected data was opened (§8).

## 1. Summary
- **One candidate is worth a Stage 0, and its prior is low.**
  - **C1, "the options market's volatility demand leads the forward".** This is the spot-vol residual: the 30-min ATM
    IV change minus what the forward's own move explains. The direction is −sign(residual).
  - Prior P(passes validation) ≈ **2–3 %**.
  - It is the only mechanism this project has not tested at any horizon. It uses only allowed inputs (ATM CE/PE prices
    → IV, synthetic forward F).
- **C2, the asymmetric dip-absorption fade, is marginal and I do not recommend testing it.**
  - Mechanism: domestic institutions' steady SIP-funded inflows absorb intraday falls, so CE after a sharp 30-min fall,
    with no trade after rises.
  - Prior ≈ 1–1.5 %. It sits too close to the failed fade family (AU, P2/AV, H3) and BO, and gives too few trades.
- **Slot 3 is left empty on purpose.** Every other angle I checked repeats a closed Part, needs inputs outside the
  allowed list, or cannot be validated cleanly (§5).
- **No candidate is likely to reach the hurdle.**
  - The literature's best intraday index effects (R² ≈ 1–2.6 %) correspond to sign accuracies of ≈ 0.53–0.54.
  - Those effects failed here: AK fell from 0.573 at development to 0.498 at validation.
  - A realistic expectation for C1, if the effect exists at all, is a premium accuracy of 0.52–0.53. That gives a net
    of about −₹0.5 to −₹1.0 a unit at 30 min, 1 lot.
- **Power.**
  - Showing accuracy 0.555 against 0.50 at one-sided 2.5 % needs **≈ 317 non-overlapping trades for 50 % power, 646
    for 80 % and 864 for 90 %**. If two candidates share the validation set (α 1.25 % each), it needs 415 / 783 / 1,021.
  - The 175 non-expiry 2024–25 days give ≈ 390 C1 trades at a 30-min hold (7 slots a day × trigger share ≈ 0.32). That
    is about 45–55 % power if the true accuracy is 0.555, and about 80 % if it is 0.58.
  - At a 60-min hold, 4 slots give ≈ 220 trades and ≈ 30 % power.
  - **Proving money is out of reach on any data we hold.** Showing net > 0 needs ≈ 2,400 trades at a true 0.58 (30 m),
    or ≈ 1,200 at 60 m.
- **Recommendation.**
  - At most a **development-only Stage 0 for C1** on the allowed bench days. It is descriptive, has gates fixed in
    advance, and spends no α.
  - C1 is registered for 2024–25 validation only if Stage 0 clears its gate.
  - If the owner prefers to spend nothing, "no test" is a defensible result.

## 2. Hurdle and arithmetic used (from cycle 6, A4-corrected)
| Hold | p\* at 1 lot (D1 unbiased / D2) | Net at 0.53 (D1 / D2) | Net at 0.555 | Net at 0.58 | Net at 0.60 |
|---|---|---|---|---|---|
| 30 m | 0.546 / 0.555 | −0.51 / −0.98 | +0.31 / +0.01 | +1.13 / +0.99 | +1.79 / +1.77 |
| 60 m | 0.531 / 0.548 | −0.03 / −0.99 | +1.15 / +0.41 | +2.33 / +1.81 | +3.28 / +2.94 |

- Formula: net(p) = p·R + (1 − p)·W, using A4's R and W (cycle-6 review §3c).
- This formula is optimistic: a real signal's hits cluster on small moves.
- **Sign accuracy implied by a predictor's correlation ρ with the next return** (bivariate normal; my arithmetic):

| ρ | Accuracy, every slot | Accuracy, trading only \|z\| ≥ 1 (32 % of slots) |
|---|---|---|
| 0.03 | 0.510 | 0.518 |
| 0.05 | 0.516 | 0.530 |
| 0.08 | 0.526 | 0.549 |
| 0.10 | 0.532 | 0.561 |

- Reaching the 30-min hurdle needs **ρ ≈ 0.09–0.10** with a |z| ≥ 1 trigger.
- Gao et al.'s first → last half-hour R² of 1.6 % is ρ ≈ 0.126. That is the best published US index effect, and it is
  not replicated here (AK).

## 3. Candidate C1 (rank 1): spot-vol residual, "volatility demand leads the forward"

**Mechanism.**
- Options cannot be hedged perfectly, so end-user demand pushes up the implied volatility of what is bought. This is
  the Garleanu, Pedersen and Poteshman demand-pressure result.
- Non-market-maker volatility demand carries information (Ni, Pan and Poteshman 2008, on future *volatility*).
- When institutions buy protection, or prepare to sell, ahead of a move, ATM IV rises **more than the forward's own
  move explains**. The normal spot-vol (leverage) beta explains the rest.
- **Who is forced to trade.**
  - The option market maker who sells that protection is short gamma and vega. They hedge by selling the forward
    gradually, as the position grows and as its delta deepens.
  - The informed seller's own cash and futures execution follows over the next tens of minutes.
- **Why the ATM price may not already include it.**
  - R9 says the premium is a fair bet on *volatility*. The market maker prices variance, not drift: put-call parity pins
    the forward to spot.
  - So a drift signal visible in the *residual* IV is not removed by fair option pricing. It is removed only by
    arbitrageurs who trade the forward on it.
- **Honest counter-arguments, which make the prior low.**
  1. R3: the options lead the index by only 1–5 s. Most option-order information is in F within seconds, not 30 min.
  2. The spread of the sign itself: a residual IV spike can mark capitulation (contrarian, "VIX high → buy" at daily
     horizons) rather than informed demand.
  3. **Vega drag.** When the residual is > 0 the rule buys the PE at a rich IV. A 4-DTE ATM vega is ≈ ₹10–11 a unit per
     vol point, so if the residual mean-reverts by 0.3 vol points, the PE loses ≈ ₹3 a unit. That is more than the whole
     edge. Premium accuracy can therefore sit below index accuracy.
  4. BB's only direction pass was "VIX rising over 60 s → DOWN" (AUC 0.37 / 0.41). It was within chance for the whole
     scan.

**Closest failed Parts, and the difference in mechanism.**

| Part | What it did | Why C1 differs |
|---|---|---|
| **BB** (whole option chain before move onsets) | ATM IV, skew, term, VIX levels and changes at lags ≤ 5 min, used to tell UP from DOWN onsets of 2–20 min moves; 11 recorder days | BB is an event study on *move onsets* (an "anatomy" question, which carries R7 risk), with raw IV changes. C1 is a fixed-clock forecast of the next 30 min with the **spot-explained part removed**, i.e. demand pressure beyond the leverage effect. It also uses past-only scaling (BB's lesson). BB never isolated the residual, and never looked at ≥ 30-min horizons |
| AC (Direction Engine, 10 chain inputs) | Chain inputs at seconds-to-minutes horizons | Same contrast: no residual-IV input, wrong horizon |
| AW / AZ (LightGBM on 34 context inputs incl. a straddle IV proxy) | Learned direction; no skill at 2–120 min | C1 is a single structural input with a fixed sign. It is not a fitted model. AZ's inputs held an IV *level* proxy, not a spot-adjusted IV *change* |
| AA (positioning regime) | Overnight participant OI | C1 uses no positioning data (do-not list respected) |

**Inputs.**
- Breeze 1-s ATM CE/PE bars: close, used as the mid.
- Synthetic forward F from CE/PE (FUT files never read).
- Time to expiry. No OTM strikes are used: on the bench, strike coverage depends on the day's range, which is the A4 F2
  look-ahead. The ATM strike at t is always inside the range already traded.
- Recorder index and real quotes, for forward parity only.

**Exact rule draft (all parameters fixed now; four numbers: 30, 30, 1.0, 20).**
1. **Decision clocks:** 10:15, 10:45, 11:15, 11:45, 12:15, 12:45, 13:15. That is 7 a day.
   - The 09:15–10:15 window is excluded (opening family, AB).
   - Exit by 13:45, inside the 14:15 limit.
   - Expiry days are excluded from the primary.
2. **IV(t):** Black-76 IV of the strike nearest F(t), taken as the average of CE and PE IVs. Each is the median over the
   60 s up to t, which damps bid-ask bounce. T is in calendar time.
3. **Inputs at each clock:** r = ln F(t) − ln F(t − 30 m), and ΔIV = IV(t) − IV(t − 30 m).
4. **Residual:** e = ΔIV − (a_slot + β·r).
   - a_slot and β are an OLS fit on the **previous 20 trading days' same-clock rows only**. Using the same clock removes
     the intraday IV seasonality, including the calendar-time T convention.
   - z = e / sd(e) over the same past-20-day rows.
   - No whole-day or future scaling.
5. **Signal:** z ≥ +1.0 → buy the nearest-ATM weekly **PE**; z ≤ −1.0 → buy the nearest-ATM weekly **CE**; otherwise
   no trade.
   - This is one direction rule, chosen from the demand-pressure mechanism.
   - The opposite side is reported only as "FADE", and is never flipped afterwards (the BD lesson).
6. **Execution:** buy at the ask 1 s after the clock (Breeze: close + ₹0.15) and sell at the bid at exactly +30 min. No
   stop and no target. Trades cannot overlap.
7. **Costs:** `costs.py` at today's STT of 0.15 % on every day, 1 lot.
8. **Reported only:** the 60-min hold from the same entries, the index-sign accuracy, and the premium-sign accuracy
   split into delta, vega and theta parts. None of these can rescue a failure.

**Stage 0 (development, descriptive, no α): allowed Breeze days 2026-05-14 … 2026-12-04, about 132–141 days. Gate
fixed now:**
- G1: premium-sign accuracy ≥ 0.53 on ≥ 250 trades. 0.53 is a floor, below which validation cannot reach 0.555.
- G2: the trade side beats FADE by ≥ ₹1.0 a unit.
- G3: the same sign in both date halves, and in ≥ 4 of 7 months.
- G4: the spot-vol β is negative in ≥ 80 % of the rolling fits. This is a sanity check that the residual is defined.
- Fail any gate → C1 is closed with no variant. Pass → pre-register validation on the 175 non-expiry 2024–25 days, run
  once.
  - PASS there needs premium accuracy with a one-sided 2.5 % lower bound > 0.50, point accuracy ≥ 0.555, mean net
    > 0, both halves > 0, and net > 0 under worse fills.

**Expected values (my estimates, UNVERIFIED).**
- If an effect exists: ρ ≈ 0.03–0.06, giving index accuracy 0.52–0.535 on triggered slots.
- Premium accuracy: about 0.01 lower, because of vega drag.
- Net at 30 m: −₹0.5 to −₹1.0 a unit at 1 lot. With no effect: ≈ −₹1.5 (random).
- **Prior P(passes Stage 0) ≈ 10 %. P(passes validation) ≈ 2–3 %.**
- **Falsifiable predictions:** the trade side beats FADE; the index-sign accuracy is higher than the premium-sign
  accuracy (the vega-drag check); PE signals and CE signals both have accuracy > 0.5.

## 4. Candidate C2 (rank 2, NOT recommended): asymmetric dip absorption
- **Mechanism.**
  - Domestic institutions take in a steady, largely price-insensitive inflow: SIPs of about ₹25–30k crore a month, and
    DIIs have been net buyers for 25–38 straight months (press reports, §7).
  - Fund managers must deploy it and prefer to buy weakness. So a sharp intraday fall (often FII/arbitrage selling)
    should partly revert within 30–60 min, while rises have no such counter-flow.
  - The rule: buy the CE after a fall; never fade a rise.
- **Closest failed Parts.**
  - AU stretch-fade: symmetric, fade right 48.6 %, by month 0.41–0.55.
  - P2/AV FADE: −₹0.47 in chop.
  - H3 burst fade; BO's panic-day CE (daily).
- **The difference:** a one-sided, flow-based mechanism. It predicts that fading rises is ≤ 0.50 and fading falls is
  > 0.50, which no failed Part tested.
- **Why I do not recommend it.**
  - (a) It is a subset of rules that already failed on the same development days, so A4 would rightly call it a cut.
  - (b) There is no intraday evidence; the DII-offset story is monthly or daily commentary.
  - (c) The 2024–25 validation window holds the Oct 2024 – Mar 2025 FII sell-off, where falls continued (R5).
  - (d) After a fall IV is up, so the CE is bought rich: vega drag again.
  - (e) Supply: at a fall of ≥ 1σ over 30 min, ≈ 0.16 × 7 × 175 ≈ 195 trades, which is ≈ 25–33 % power at 0.555.
- **Rule, if ever run.** At the C1 clocks: if r_30 ≤ −1.0 × the ATM-straddle-implied 30-min σ (past-only IV), buy the
  ATM CE and hold 30 min. Rises are reported as the asymmetry check only.
- **Prior P(pass) ≈ 1–1.5 %.** Expected premium accuracy ≈ 0.50–0.52 and net ≈ −₹1.0 to −₹1.5 a unit.

## 5. Refused ideas (one line each)
| Idea | Reason refused |
|---|---|
| Charm / vanna expiry hedging flow (Baltussen, Terstegge & Whelan: third-Friday bias, a "charm" channel) | The hedgers' sign is unknowable from public NSE data. AA's data show FII + Pro net long index puts on 100 % of days, the opposite of the US dealer-short assumption, so the predicted direction flips. The US effect is tied to SPX a.m. settlement. Expiry days are not clean in 2024–25 (BM/BP). Positioning regimes are on the do-not list (AA) |
| Gamma-sign-conditioned intraday momentum (Baltussen et al. 2021) | AA closed (Holm p 0.24 / 0.85), and AK's momentum failed validation (0.498). The end-of-day version is already queue rank 2, waiting for ~60 sessions under the new closing rules; its window is after 14:15 |
| First half-hour → last half-hour (Gao et al. 2018) | The predictor is the opening move (AB, do-not list). AK tested the "day's move so far" and failed. No NIFTY study was found |
| AJ straight-path state with a 30–60 min hold | Same mechanism as AJ / AJ-T; only the hold changes, which fails the mechanism-difference rule. It is admissible only as an AJ-T amendment (hold fixed before any 30–60 m look), and it would compete for AJ-T's α and data. Owner / A4 decide |
| Intraday OI / PCR change ("writers are informed") | BB (OI change, writing score) and AC show no direction. OI change has no initiator sign (R6). Writers profit from the VRP, not from direction |
| Option-volume imbalance / retail hedge-pressure reversal (Hu 2014-type; arXiv 2201.09319) | There is no aggressor flag (R6), and BB's volume ladder showed nothing. The arXiv effect is overnight (outside the hold window; BL/BN/BO) |
| Synthetic-forward basis (F − S) richness | AC `syn_lead`, AN `lead`; R3: the buyer trades F, and catch-up happens in the index |
| Lunch reversal / VWAP reversion / stretch fade | AU (AUC 0.506, month-flipping), AK development map (in-sample only), R5 |
| RV/IV-regime-conditioned momentum | A filter on a failed rule (AK). R5: the trailing hit rate does not forecast (corr. −0.002 … +0.04) |
| Skew / term-structure direction | BB found nothing. On the bench, OTM strike coverage is look-ahead (A4 F2) |
| Expiry-day afternoon reversal (manipulation footprints, SEBI 2025 order) | BM flipped across years (0.28 vs 0.60). Expiry days are not clean. Regime changed after SEBI action |
| Heavy-stock breadth / other markets / USDINR | Not on the allowed input list; AD failed |
| Option order-book depth at 30 min | Recorder only (~14 days), no history to validate; R6; AP / Y |
| Scheduled news (RBI, data releases) | TOO_FEW (≈ 6–18 events a year) |

## 6. Power: can the data supply it?
| True accuracy | n for 50 % power | 80 % | 90 % (one-sided α 2.5 %) | Same at α 1.25 % (two candidates), 80 % |
|---|---|---|---|---|
| 0.530 | 1,067 | 2,178 | 2,915 | 2,638 |
| **0.555** | **317** | **646** | **864** | 783 |
| 0.580 | 150 | 304 | 406 | 369 |
| 0.600 | 96 | 194 | 259 | 235 |

**Supply (my estimates; A2 is checking the actual day counts).**

| Data | Days | C1 trades, 30 m (7 slots × ≈ 0.32) | C1 trades, 60 m (4 slots) | Power at a true 0.555 (design effect 1.0 / 1.3) | At 0.58 |
|---|---|---|---|---|---|
| Development (Breeze, allowed) | 132–141 | ≈ 300–315 | ≈ 170–180 | — (development, no α) | — |
| Validation: non-expiry 2024–25 | 175 (UNVERIFIED; 0 complete this morning) | ≈ 390 | ≈ 220 | 0.58 / 0.48 (30 m); 0.37 / 0.29 (60 m) | 0.89 / 0.80 (30 m) |
| Forward recorder | ≈ 2.2 trades / session | 300 trades ≈ 135 sessions (≈ 6.5 months) | — | — | — |

- The design effect of 1.3 is a guess (UNVERIFIED). Same-day trades share the day's regime.
- **Reading.**
  - The 175 days can **detect a strong effect (≥ 0.58)** with ≈ 80 % power.
  - They detect a **break-even-sized effect (0.555)** only about half the time.
  - They cannot prove money: at a true 0.58, mean net > 0 at 2.5 % / 80 % needs ≈ 2,400 trades (30 m) or ≈ 1,200
    (60 m). This uses per-trade σ ≈ ₹20 (30 m) and ₹29 (60 m) a unit, estimated from A4's R − W (UNVERIFIED).
  - So any validation gate must be accuracy-primary on the **premium**, with the net shown as a point estimate and its
    sign by half. The owner must be told that a PASS would not prove profit.
  - Using 60-min holds halves the supply, and the lower p\* does not compensate.

## 7. Sources
- Gao, Han, Li & Zhou, "Market intraday momentum" (JFE 2018), [PDF copy](https://c.mql5.com/forextsd/forum/173/intraday_momentum_-_the_first_half-hour_return_predicts_the_last_half-hour_return.pdf);
  summary at [Alpha Architect](https://alphaarchitect.com/2014/08/attention-prop-traders-the-first-half-hour-of-trading-predicts-the-last-half-hour/).
  R² 1.6 % / 2.6 %, from the search summary.
- Sakkas & Urquhart, 16 developed markets, 12 significant: [Nottingham repository](https://nottingham-repository.worktribe.com/OutputFile/5273196).
  India not included.
- Li, PhD thesis on international intraday momentum: [Southampton](https://eprints.soton.ac.uk/452387).
- Baltussen, Da, Lammers & Martens 2021, hedging demand and intraday momentum: [nd.edu](https://www3.nd.edu/~zda/intramom.pdf);
  End-of-Day Reversal: [nd.edu](https://www3.nd.edu/~zda/EOD.pdf). Abstracts and summaries only.
- Baltussen, Terstegge & Whelan, "The Equity Derivative Payoff Bias" (charm channel): [AEA 2025](https://www.aeaweb.org/conference/2025/program/paper/N7rsBN2N);
  press coverage at [Advisor Perspectives](https://www.advisorperspectives.com/articles/2023/09/28/sandp-500-options-quirk-mints-billions-stirring-manipulation-talk).
- Garcia-Ares & Muravyev 2025 (option returns around rollover): [FMA PDF](https://fmai.memberclicks.net/assets/docs/Derivatives2025/GarciaAres.pdf).
- Option volume imbalance and overnight returns: [arXiv 2201.09319](https://www.arxiv.org/pdf/2201.09319).
- Garleanu, Pedersen & Poteshman, "Demand-Based Option Pricing" (RFS 2009): [NBER w11843](https://www.nber.org/papers/w11843),
  [RePEc](https://econpapers.repec.org/RePEc:oup:rfinst:v:22:y:2009:i:10:p:4259-4299).
- Ni, Pan & Poteshman, "Volatility Information Trading in the Option Market" (JF 2008): [RePEc](https://econpapers.repec.org/RePEc:bla:jfinan:v:63:y:2008:i:3:p:1059-1091),
  [NBER w10925](https://nber.org/system/files/working_papers/w10925/w10925.pdf). It predicts volatility, not direction.
- Banerjee & Banerjee, algorithmic traders and volatility information (NSE): [NSE archive](https://nsearchives.nseindia.com/s3fs-public/inline-files/Algorithmic_Traders_and_Volatility_Information_Banerjee_Banerjee.pdf).
  Title only; not read.
- Intraday IV and S&P options after jumps: [arXiv 1810.12200](https://arxiv.org/pdf/1810.12200).
  VIX ↔ SPX IV causality: [arXiv 2206.13138](https://arxiv.org/pdf/2206.13138). Boyle, Byoun & Park (options lead spot)
  is cited via a search summary (UNVERIFIED).
- 0-DTE gamma channel not supported as the main mechanism (student thesis): [Princeton](https://theses-dissertations.princeton.edu/entities/publication/61115cd1-cb09-4a8b-9230-ff488fc2a386);
  Cboe view: [Cboe](https://www.cboe.com/insights/posts/volatility-insights-evaluating-the-market-impact-of-spx-0-dte-options);
  gamma imbalance → end-of-day momentum / reversal: [St. Gallen](https://www.alexandria.unisg.ch/server/api/core/bitstreams/5a99db31-0d37-4f86-9502-8cb0f3bff4fe/content).
- DII / SIP flows (press, monthly, not intraday): [Business Standard, 25-month DII streak](https://www.business-standard.com/amp/markets/news/dii-buying-streak-25-months-mutual-funds-sip-flows-fpi-selling-125090100228_1.html);
  [Business Today, 38 months](https://www.businesstoday.in/markets/stocks/story/rs-2019580-crore-dii-inflows-38-months-of-net-stock-buying-whats-next-558767-2026-09-30);
  [INDmoney caveat](https://www.indmoney.com/blog/stocks/fii-vs-dii-who-drives-indian-stock-market).
- **UNVERIFIED, from memory:** Hu 2014 JFE (option order imbalance → stock returns); "VIX high → positive future
  returns" at daily horizons; the 4-DTE ATM vega ≈ ₹10–11 per vol point (my Black-Scholes arithmetic at NIFTY ≈ 26,000).
- `academicweb.nd.edu/~zda/IntraOption.pdf` was fetched but did not render, so nothing is cited from it.

## 8. Data and files read
- Docs: `FAILED_EXPERIMENTS.md`, `EXPERIMENT_REGISTRY.md` (all rows), `CANDIDATE_QUEUE.md`, and `SCALP_RESEARCH.md`
  Parts AA, AJ, AK, AU, AV, AW (header), AZ, BB and BD.
- Agent reports: the A4 cycle-6 review, my own earlier reports (research, cycle 3, cycle 6), and `DATA_ACCESS_RULES.md`.
- Data (allowed only):
  - the key structure of `data/history_bench/2026-11-20.pkl` (keys and shapes only);
  - the file list and first 3 lines of `data/breeze_1s/2026-11-20/CE_25350_2026-11-23.csv.gz`;
  - folder counts of `data/history_bench` (132) and of `data/breeze_1s` folders ≥ 2026-05-14 (143 names).
- No price statistic was computed. No protected folder was opened.
- Scratch: `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A1\c7_peek.py` and
  `c7_power.py`.

## 9. Limitations
- **The priors are judgement, not measurement.** The expected accuracy for C1 rests on the literature's typical
  intraday ρ and this project's failures.
- **ATM IV from Breeze last-trade closes is noisy.** The 60-s median helps, but residual z may be dominated by noise.
  If so, Stage 0 G1 fails and C1 closes cheaply.
- **The σ per trade for the money-power arithmetic, the design effect and the trigger share (0.32) are approximations.**
  A2's day counts may change the supply numbers.
- I read abstracts and summaries, not full papers. No NIFTY-specific intraday study at 30–60 min was found.
- C1 and C2 would share the validation set. Running both halves the α (§6). I recommend C1 alone.
