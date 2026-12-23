# A4 cycle 4: red-team review of A1's draft "HP-15" (intraday periodicity), before anything runs

Author: Agent 4 (independent red-team validator). Written 11:43–12:05 IST, 16 Dec 2026 (shell `date` 11:43:41 at
start, 11:48:39 at the last check before writing). The market was open, so **no market data was loaded**. I only:
- read documents;
- listed the 132 file names in `data/history_bench/` (allowed);
- ran pure arithmetic and simulated standard normals with no market data
  (`scratchpad/agents/A4/c4/arith.py`, system Python via the project site-packages; `nice -n 10`).

Nothing was edited, committed, started or stopped.

## 1. Summary

**Verdict.**
- **Step 0: ACCEPT WITH CHANGES.** It is descriptive, uses allowed bench data and costs nothing. The gate is replaced
  (§7.1).
- **The validation pre-registration as drafted: REJECT.** The corrected text in §7.2 may be committed only if Step 0
  passes the new gate.

The main reasons:
1. **It is new, but only narrowly.** No Part has tested an adaptive same-slot sign. It sits next to:
   - the rejected fixed time-of-day drift (CANDIDATE_QUEUE.md:67);
   - BM's flips across years;
   - the R5 regime family.

   It is not on the do-not list.
2. **The literature is against it at index level. A1 says no index-level evidence was found, but there is some.**
   - Baltussen, Da, Lammers & Martens (2021 JFE) tested yesterday's same last half-hour return on 17 equity-index
     futures. The coefficient is **negative and significant**, and the result is the same with 5 to 40 lags.
     They conclude that the stock-level seasonality "does not aggregate up" to the market level.
   - HKS 2010 is cross-sectional: the market is removed by the regression intercept, the effect is 3 bp, and it loses
     money after the spread.
3. **The draft PASS rule cannot be met, so the run would be TOO_FEW, which counts as a FAIL.**
   - By its own trade minimum: the "A3 minimum at δ ₹1.5" is **608–1,081 trades** at α 1.25 %.
   - Under the null the rule fires 1.27 times a day, so the set yields about **200 trades**.
4. **Power is near α.**
   - At n ≈ 200 and α 1.25 %, the detectable net edge is **₹2.6–3.5 a unit**. That needs a same-slot daily
     autocorrelation of ≈ 10 % at index level.
   - A1's own "30 % persists" scenario nets ≈ ₹0.25 a unit, which cannot pass.
5. **There is no drift control.** The 20-day sign of every slot carries the market's 20-day drift, and the 2024–25
   daily drift is already known (BL, BN, BO). A "pass" could be a PE tilt in the Oct 2024 – Mar 2025 fall.

**Pass odds ≈ 1 %** (A1: 2 %). Expected outcome: Step 0 closes C15.

## 2. Findings

### F1. Is HP-15 new? (question 1) — NEW, but only narrowly; R5 family

| Related item | What it tested | Same as HP-15? | Evidence |
|---|---|---|---|
| Fixed time-of-day drift (rejected) | One constant sign for a clock window (15:00 → 15:25 fall), −6.7 pts mean, 9 of 16 months | No: HP-15's sign is per slot and re-estimated from the last 20 days. **Same family:** if slot drifts are monthly regimes (R5), a 20-day sign is a lagged regime-following bet | CANDIDATE_QUEUE.md:67; SCALP_RESEARCH.md:4836 |
| BM (FAIL) | Expiry-day 15:00 → 15:25 continuation | No (within-day signal). It shows that the sign of a clock window flips across **years** (0.28 vs 0.60). HP-15 survives only if flips are slower than 20 days | SCALP_RESEARCH.md:4845–4852 |
| AK, AQ (FAIL, AQ on do-not list) | Within-day momentum | No, unless the effect vanishes when the previous slot's return today is controlled for; A1 lists that as a falsifier. **I make it a reported control in Step 0** | FAILED_EXPERIMENTS.md §2–3 |
| AB (do-not list) | Opening half-hour | Excluded correctly (09:15–09:30 is not traded) | A1 §5 |
| AY descriptive follow-up | Side-agnostic **size** by hour: negative in every cell | No (no direction); it confirms there is no free size edge in any hour | SCALP_RESEARCH.md:4256–4258 |
| AU "mode persistence" | Fade / follow mode persisting across days: coin flip | Cousin (cross-day persistence of a day property), not the same | FAILED_EXPERIMENTS.md (AU row) |

**Conclusion:**
- Not a re-run, and not on the do-not list (FAILED_EXPERIMENTS.md §3).
- A1's "new reason" (the adaptive sign) is a real design difference.
- But the prior must include R5. Every fixed-clock or calendar effect in the project (BM, BN, BO, the 15:00 drift)
  failed in 2024–26.

### F2. Literature (question 2) — no support at index level, and the cost result is negative

| Source | Level | Gross / net | Finding | Checked how |
|---|---|---|---|---|
| Heston, Korajczyk & Sadka 2010 JF | **Cross-sectional** stocks. The regression "subtracts an overall market effect" (§I.A). | Gross 3.01 bp decile spread a half-hour. "Lose money, after paying the bid-ask spread" (§V). They estimate a 4–7 bp one-way cost (§II.B). | Same-interval continuation up to 40 days. Strongest in the first and last half-hour, still significant midday. An equal-weighted market beta control does not remove it (§II.C), but **no index, ETF or futures periodicity test** | [ar5iv 1005.3535](https://ar5iv.arxiv.org/html/1005.3535), read |
| **Baltussen, Da, Lammers & Martens 2021 JFE** | **Index futures** (17 equity indices incl. Nikkei 225 and TOPIX; 1974–2020) | Gross | §3.3 and Table 4: yesterday's last half-hour return gets **negative and significant coefficients** among equity index futures. They say stock seasonality "does not aggregate up to time-series intraday seasonality at the market level", and the result holds with 5 to 40 lags | PDF text extracted (`pdftotext`) from [nd.edu intramom.pdf](https://academicweb.nd.edu/~zda/intramom.pdf), lines 655–700 |
| Haendler, Heston, Korajczyk & Sadka 2025 (SSRN 5749704) | Cross-sectional stocks | — | Out-of-sample persistence. **Open = VWAP, close = MOC**; midday explained by lendable shares and index inclusion | Abstract and search summary only; **UNVERIFIED** beyond that ([SSRN](https://papers.ssrn.com/ab_id=5749704)) |
| CSI 300 futures (A1's TEDE link) | Index futures | — | Cross-day **reversal** of the last 3 hours | Not opened by me; A1's citation, **UNVERIFIED** |

Points that matter:
- **HP-15 excludes the two slots where the stock-level effect is strongest**: the open, which is VWAP (09:15–09:30
  per AB), and the close, which is MOC (15:00–15:30 per BR). It keeps the midday slots, where Haendler et al. explain
  the periodicity by stock-specific variables (lendable shares, index inclusion), which do not exist for the index.
- **Scale check.** The hurdle is 2.9 index points per 15 minutes, which is 1.16 bp of the index, or 0.12 of a slot SD
  (≈ 24 points).
  - HKS's extreme-decile spread is 3 bp against stock half-hour SDs of tens of bp, so a few hundredths of an SD,
    long and short combined.
  - My conversion is approximate (**UNVERIFIED**: I did not read their return-SD table).
  - The index effect would have to be several times the best stock-level effect, in the one place where the
    index-level evidence is negative.
- **A1's citation is correct on HKS's net result.** But the statement "no index-level evidence found" is **REFUTED**:
  BDLM is index-level evidence, and it points the other way.

### F3. Step 0 gate (question 3): fair or a fishing trip?

**Free parameters.** All are fixed before any data are seen. There are about 7:
- N = 20;
- |t| ≥ 2.0;
- a 15-min grid aligned to 09:15 (22 slots), with a 15-min hold equal to the slot length;
- excluding the open and the close;
- non-expiry trade days;
- a cap of 3 a day with |t| ordering;
- the ±₹0.20 proxy.

Each is defensible (HKS used 30 minutes and up to 40 days; 15 minutes matches the mission's 2–20 minutes). Frozen,
they add no within-test multiplicity. The fishing risk is in what follows a FAIL:
- any second N, threshold, slot length or slot subset, which A1 already forbids;
- a per-slot table that invites a "only 14:30–14:45 works" rescue.

**Defects in the drafted gate:**
1. **"Slope > 0 in ≥ 5 of 7 months" is miscounted.**
   - The first 20 bench days (2026-05-14 … 2026-06-11, from the file listing) are warm-up.
   - Scoring starts 2026-06-12, so only **6** months (12 Jun – Nov) can be scored. The Nov file count is 15 days.
   - With point estimates only and 6 months, the null rate of ≥ 5 of 6 is **10.9 %**.
2. **"Dev mean net > 0" is weak.**
   - About 112 scored days, of which ≈ 90 are non-Tuesday, at 1.27 trades a day gives ≈ 115 trades.
   - Under the cost null (true −₹1.44), P(mean > 0) = **5–20 %** for σ ₹12–16 and n 90–180.
   - Under +₹0.5 it is only ≈ 60 %.
3. **There is no drift control.**
   - m_k(d) = slot-specific part + the market's trailing 20-day drift M(d), shared by all slots.
   - A positive slope or profit can come from 1-month time-series drift alone, which is not periodicity and is the
     BL / R5 failure.
   - The slope must be split into slot-specific vs common parts, and the rule must beat a drift-only benchmark on the
     same entries.
4. **It does not test whether validation is worth running.** Even a real dev edge of +₹0.5 can never pass the
   validation (F5). The gate must require a dev effect near the validation's detectable size.

**Multiple-testing control needed:**
- (a) freeze the rule (this report, §7);
- (b) one Step 0 run, with no other configuration computed;
- (c) no per-slot output; three time buckets only;
- (d) an α ledger for the 2024–25 clean set (F4);
- (e) after a FAIL at either stage, C15 is closed for good with no subset promoted.

Within HP-15 no Bonferroni is needed, because there is one rule and one test. The project-level multiplicity is handled
by (d).

### F4. Sharing the 2024–25 non-expiry set with AJ-T (question 4) — acceptable with conditions

**Bonferroni.** AJ-T 2.5 % (already fixed in my cycle-2 §7, unchanged) + HP-15 1.25 % gives a family-wise
false-PASS rate of ≤ 3.75 %. This bound holds under any dependence between the two tests; the dependence is positive,
since both are direction bets on the same days. Acceptable.

**Conditions:**
1. **α ledger.**
   - The registry gets a line "2024–25 non-expiry clean set: α spent".
   - The total cap is 5 % for every test ever run on it, so 1.25 % remains after these two.
   - No test may borrow from an earlier one.
2. **Order.**
   - HP-15's final text and code are committed (or C15 is closed) **before AJ-T's run starts**.
   - AJ-T's descriptive outputs (by month, time buckets, UP/DOWN) describe 2024–25 intraday paths. They must not inform
     whether, or how, HP-15 runs.
   - Step 0 runs today or tonight, while AJ-T waits for ≥ 200 complete days (0 today), so this costs nothing.
3. **Expiry-day inputs.**
   - HP-15's rolling statistics read the 47 expiry-day folders. They were partly opened: BP read the index and the
     expiring ATM, BM read next-week 15:00–15:25.
   - They are used only as **past inputs**, never as trade outcomes, so the outcome set stays clean. The report must
     state this.
   - F on expiry days comes from the next-week contract (`pick_expiry(day, table, "skip0")`).
4. **AJ-T is not changed by this decision.** AJ-T includes expiry days as trades; HP-15 does not.

### F5. Power (question 5) — the validation can detect only implausible edges

Arithmetic, no data (`arith.py`):

| Item | Value |
|---|---|
| P(\|t₁₉\| ≥ 2) per slot under the null | 0.060. Simulated: 0.0604 |
| Expected trades a day (22 slots, cap 3) | **1.27** |
| E\|m_k\| given a trigger (slot SD 24 pts, **UNVERIFIED** input) | 11.6 pts |
| Slope on m_k needed just to cover the 2.9-pt cost | **0.25**, i.e. a same-slot daily autocorrelation ρ₁ ≈ **1.6 %** sustained over 20 lags |
| Validation days | ≈ 175 non-expiry days (A2), minus ≈ 16 in the 20-day warm-up, gives **≈ 159 days, so ≈ 200 trades** |
| Draft criterion "≥ 300 trades, or the A3 minimum at δ ₹1.5" | A3 minimum at α 1.25 %: **608 / 828 / 1,081** trades (σ 12 / 14 / 16). Even at α 5 %: 396 / 539 / 703. **Unreachable, so the draft is TOO_FEW by construction** |
| Detectable net edge (80 % power, one-sided α 1.25 %), n = 200 | **₹2.62 / 3.05 / 3.49 a unit** (σ 12 / 14 / 16) |
| Implied index persistence needed for ₹2.6 net | 5.2 + 2.9 = 8.1 pts gross on 11.6, so slope ≈ 0.70, i.e. **ρ₁ ≈ 10 %** a day at the same slot (BDLM: negative) |
| P(pass the bound alone), n = 200, α 1.25 %, true net +₹0.5 / +1.0 / +2.0 | σ 12: 0.049 / 0.144 / 0.546; σ 16: 0.036 / 0.087 / 0.318 |
| A1's own optimistic case (30 % persists, so 3.5 pts gross) | net ≈ +0.6 pt ≈ **₹0.3 a unit**: P(pass) ≈ 4 %, barely above α |

σ for a 15-min hold comes from A3's measured random-side Breeze SD: 11.89 (May–Aug) and 15.72 (Sep–Nov) ₹ a unit
(`2026-12-16_A3_models.md`, §2.5 table).

**Is it worth running?**
- **The validation run, as drafted: no.**
  - It spends 1.25 % of a scarce clean α.
  - It has ≈ 4–5 % power for any edge the literature makes plausible.
  - It would end as TOO_FEW anyway.
- **Step 0: yes.** It is free, it uses allowed data, and it closes the C15 gap with evidence instead of an argument.
- Register on 2024–25 only if Step 0 shows a dev edge of the size the validation can detect (gate G3).

## 3. Verdict table

| # | Claim (A1 draft) | Verdict | Evidence |
|---|---|---|---|
| V1 | HP-15 is a new mechanism, not in the registry | **CONFIRMED** (narrowly; R5 family, next to the rejected fixed drift) | F1 |
| V2 | Published evidence for HP-15 is cross-sectional; HKS lose after the spread | **CONFIRMED** | ar5iv §I.A, §II.B, §V |
| V3 | "No index-level evidence was found" | **REFUTED**: BDLM 2021 index futures show a negative same-slot (last half-hour) lag coefficient, 5–40 lags | BDLM §3.3 / Table 4 |
| V4 | Haendler et al. 2025: persists out of sample; open = VWAP, close = MOC | **UNVERIFIED** (abstract only); and both slots are excluded from HP-15 | SSRN abstract |
| V5 | Slot mean when triggered ≥ 10.7 pts | **CONFIRMED** (simulated E\|m\| 11.6 pts at a slot SD of 24; the SD itself UNVERIFIED) | `arith.py` |
| V6 | "30 % persistence beats the hurdle" | **CONFIRMED but irrelevant**: it nets ≈ ₹0.3 a unit, undetectable (MDE ₹2.6–3.5) | F5 |
| V7 | Step 0 gate "≥ 5 of 7 months, dev mean > 0" is a fair filter | **REFUTED**: only 6 months can be scored; no drift control; weak (5–20 % false-continue from the net alone) | F3 |
| V8 | PASS #1: "≥ 300 trades or the A3 minimum at δ ₹1.5" | **REFUTED** as feasible: ≈ 200 trades expected vs 608–1,081 needed, so a certain TOO_FEW | F5 |
| V9 | α split AJ-T 2.5 % / HP-15 1.25 % | **CONFIRMED** acceptable, with the ledger and order conditions | F4 |
| V10 | Pass odds ≈ 2 % | **Not supported**: A4 ≈ 1 % (index-level counter-evidence; power) | F2, F5 |

## 4. Recommendations (ranked)

| Rank | Action | Expected value | Cost | Risk |
|---|---|---|---|---|
| 1 | Run **Step 0 exactly as in §7.1**, once, after 15:45 today or in the 19:02 cycle. A3 builds it, code and tests committed first | Most likely it closes C15 with evidence. P(continue \| no effect) ≲ 1–2 % | ≈ 1 h of code and compute; ₹0 | None (allowed data) |
| 2 | **Do not register** the drafted validation text. Register §7.2 only if G1–G4 all pass, and before AJ-T's run | If real (≈ 1 %), +₹ value per A1's estimate | 1.25 % of the clean-set α | Multiplicity, handled by the ledger |
| 3 | Add an **α ledger row** for the 2024–25 non-expiry set in EXPERIMENT_REGISTRY: AJ-T 2.5 %, HP-15 1.25 % (conditional), cap 5 % | Keeps the last clean set from being spent by small tests | Nothing | — |
| 4 | Record in FAILED_EXPERIMENTS after a Step 0 FAIL: "C15 / HP-15: index-level same-slot periodicity absent (BDLM 2021 index futures negative; Step 0 FAIL)" | Stops re-proposal | Nothing | — |

## 5. Data and files read

- **Docs:** TEAM_RULES.md, DATA_ACCESS_RULES.md (with the correction), AGENT_REVIEWS.md (cycles 1–3),
  EXPERIMENT_REGISTRY.md, FAILED_EXPERIMENTS.md, CANDIDATE_QUEUE.md:40–80, SCALP_RESEARCH.md:170–190, 4225–4270 and
  4823–4870 (plus grep hits for time-of-day terms), `2026-12-16_A1_cycle3_research.md` (whole),
  `2026-12-16_A3_models.md`:125–175, `2026-12-16_A4_cycle2_ajt_review.md`:155–298 (and grep hits).
- **Grep of the code (names only):** `ml_pipeline/history_bench.py:71` (`synthetic_forward`),
  `ml_pipeline/option_backtest.py:74` (`pick_expiry`).
- **Data:** none loaded. File **names** only of `data/history_bench/*.pkl`: 132 files, months
  May 11 / Jun 21 / Jul 23 / Aug 21 / Sep 21 / Oct 20 / Nov 15; the 21st file is 2026-06-12. No protected folder
  was listed or opened, and nothing from 16 Dec.
- **Web:**
  - ar5iv HKS 2010 (read via fetch);
  - Baltussen–Da–Lammers–Martens 2021 PDF (text extracted to scratch `bdlm.txt`);
  - SSRN 5749704 (search summary only);
  - an FMG DP961 hit, which was off-topic (Lou–Polk–Skouras, overnight / intraday equity premium) and is not used.
- **Scratch:** `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A4\c4\` (`arith.py`,
  `bdlm.txt`, `fmg.txt`).

## 6. Limitations

- **Inputs I did not measure (UNVERIFIED):**
  - the slot SD of 24 points;
  - the per-trade σ of ₹12–16, taken from A3's random-side fixed-horizon SDs (selected slots may be more volatile);
  - the ≈ 175 non-expiry validation days, which is A2's count.
- **Trigger rate.** The 1.27 trades a day is a null rate assuming normal returns and independent slots. Fat tails and
  a shared market drift can raise it, maybe to 1.5–2 a day. That still gives far fewer than 600 trades.
- **BDLM.** It tests the **last** half-hour on developed-market index futures, not NIFTY midday 15-min slots. It is the
  closest index-level evidence, not a direct refutation.
- **HKS scale conversion.** My conversion of HKS's 3 bp into SD units is approximate.

## 7. Corrected texts

### 7.1 HP-15 Step 0 — descriptive, single run, the exact gate (commit the code and these lines before the run)

- **When.**
  - Once, outside 09:00–15:45 on weekdays (the CLI refuses otherwise).
  - `assert not REPORT.exists()` runs before any file is opened.
- **Data.**
  - `data/history_bench/*.pkl`, all 132 days.
  - x = `history_bench.synthetic_forward` F (unchanged). No FUT or IDX file.
  - CE_/PE_ prices are used only for the money rows.
- **Slots and returns.**
  - 22 slots with starts 09:30, 09:45, …, 14:45.
  - r_k(d) = F(start + 900 s) − F(start), using the last finite F at or before each time.
  - A slot is "complete" if both values exist within 30 s of their times.
- **Signal for day d.** Over the previous 20 bench days with slot k complete (all weekdays, Tuesdays included):
  - m_k = the mean of r_k, s_k = the SD of r_k, t_k = m_k / (s_k / √20);
  - M(d) = the mean of the 22 m_k(d).
- **Scored days.** Non-expiry days from **2026-06-12** to 2026-11-23. Expiry dates come from the contract table, not
  from the weekday.
- **Rule.**
  - At 09:15 the slots with |t_k| ≥ 2.0 are ranked by |t_k| (ties go to the earlier slot), and the top 3 are kept.
  - Side: CE if m_k > 0, PE otherwise.
  - Strike = 50·round(F(start) / 50), nearest weekly expiry after d; the nearest strike on disk if K is missing
    (counted).
  - Entry: the bar close at start + 1 s, + ₹0.20. Exit: the price at start + 900 s, − ₹0.20, using the last print
    before it if missing. **Never dropped after entry.**
  - `costs.charges_per_unit(entry, exit, day=<run date>, q=65)`.
- **Drift benchmark.** The same entries and exits, with side = sign(M(d)).
- **Computed once.**
  - **S1:** pooled OLS on (scored day, slot) of r_k(d) = a + β_s·(m_k − M) + β_M·M + e, with day-clustered SE.
  - **S2:** HP-15 trades: n and mean net ₹ a unit.
  - **S3:** the benchmark's mean net on the same entries.
- **GATE: all of the following, or C15 is closed (one line in FAILED_EXPERIMENTS, code to `retired/`).**
  - **G1:** β_s > 0 with day-clustered t ≥ 1.65.
  - **G2:** at least 80 HP-15 trades. Otherwise TOO_FEW, which means closed.
  - **G3:** HP-15 mean net ≥ **+₹1.50 a unit**. This is set near the validation's detectable size; under the cost
    null P ≈ 0.05–4 %.
  - **G4:** HP-15 mean net > the benchmark's mean net, **and** HP-15 mean net > 0 in both date halves.
- **Reported, never a gate:**
  - β_M;
  - S1 with r_{k−1}(d), the previous slot today, added (momentum control);
  - net in three buckets: slots 09:30–10:15 / 10:15–14:15 / 14:15–15:00;
  - net at ±₹0.35;
  - CE vs PE count.
- **Never computed:** any other N, threshold, slot length, hold, cap or per-slot table.

### 7.2 HP-15 validation pre-registration (commit only after a Step 0 PASS, and before AJ-T's run)

**Part HP-15: same-slot periodicity, one run on the 2024–25 non-expiry 1-s option files.**
- **Status and evidence.** Pass odds ≈ 1 % (A4), 2 % (A1). The literature is cross-sectional, and BDLM 2021 is
  negative at index level. Step 0 result: [to be filled in from the Step 0 report].
- **Rule.** Exactly as §7.1 (slots, signal, cap, side, strike, ±₹0.20, today's charges, never dropped after entry,
  nearest weekly expiry after the trade day).
- **Days.**
  - Inputs: all 2024-07-08 … 2025-05-30 weekday folders with `_complete`. The 47 expiry days are used only as past
    inputs, with F from the next-week contract; they were partly read by BP and BM, and this is stated.
  - Trades: non-expiry days after the first 20 trading days.
  - Special sessions (1 Nov 2024 Muhurat, 1 Feb 2025) are excluded.
  - Run when all folders through 2025-05-30 are complete, or when ≥ 150 scored non-expiry days exist.
  - The day list and the SHA-256 of every input go into the report header.
- **α.** One-sided **1.25 %**. The ledger: AJ-T 2.5 % + HP-15 1.25 %, with a family cap of 5 %.
- **PASS: all of the following.**
  1. ≥ 150 trades (expected ≈ 200). Otherwise TOO_FEW, which counts as a FAIL.
  2. Mean net per unit > 0.
  3. Day-cluster bootstrap (10,000 resamples, ratio estimator, seed 7): one-sided **1.25 %** point > 0.
  4. > 0 in both date halves and in ≥ 3 of 4 quarters (2024 Q3 from the first scored day).
  5. > 0 at a ±₹0.35 half-spread.
  6. > 0 without the 3 best days.
  7. Mean net > the drift benchmark's mean net on the same entries.
  8. β_s > 0 (S1 on the validation days).
- **Power, stated plainly.** At about 200 trades the detectable net is ₹2.6–3.5 a unit. P(PASS) is ≤ 5 % for a true
  +₹0.5 and ≈ 9–14 % for +₹1.0.
- **Reported only:**
  - the momentum control;
  - the three time buckets;
  - DTE 1–2 vs ≥ 3;
  - CE vs PE;
  - dated-cost net;
  - substituted strikes.
- **After a FAIL.** C15 is closed for good. No slot, bucket, N or threshold may be promoted on any data.
- **After a PASS.** Only a forward paper shadow (a breakage check). Nothing is shown as BUY and nothing goes live
  without the owner's yes.
- **Integrity.** The same as AJ-T §7:
  - synthetic tests: future-perturbation, no drop after entry, STT 0.15 % at the run date, and the |t| ranking uses
    past days only;
  - the CLI time guard;
  - the report-absent assert;
  - SHA-256 of the models before and after;
  - the commit hash in the report;
  - one run.
