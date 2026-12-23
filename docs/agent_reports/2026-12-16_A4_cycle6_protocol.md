# A4 — Cycle 6 protocol: holding duration × strike choice, without forking paths (16 Dec 2026)

Agent 4 (independent red-team). Written 12:55–13:00 IST, 16 Dec 2026 (shell `date`), market open: reading and arithmetic
only. No market data was loaded. Two small scripts compute illustrative Black-Scholes numbers and power tables:
`C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A4\c6_struct.py` (output `c6_struct.txt`)
and `...\A4\c6_pstar.py` (output `c6_pstar.txt`). They import only `ml_pipeline/costs.py`. No project file was edited.

## 1. Summary
- The owner's question splits into two questions. Each needs a different kind of test:
  - **"Which constraint binds?"** This is structural. It is answered **without any signal and without spending any
    validation data** (Layer 1, descriptive, no PASS/FAIL possible).
  - **"Does a signal pay better at another strike or hold?"** This is a signal question. It is answered only for
    signals that already exist, are frozen and clear an admission gate. Their cells are tested once on untouched data,
    within a fixed α family (Layer 2).
- **Pre-stated expectation (arithmetic, not data).** Black-Scholes at 1 lot with today's charges gives the
  break-even accuracy as p* ≈ 0.5 + (cost ÷ Δ) / (2·E|ΔS|):
  - **Strike barely matters.** Cost per unit of delta is 2.91–3.20 index points from ITM2 to OTM2 at 4 days to
    expiry. Within ±2 strikes all five contracts are "near the money" (±100 points ≈ 0.3 expiry-SD).
  - **Hold matters.** p* falls from ≈ 0.64 (2 min) to ≈ 0.54 (20 min), 0.525 (60 min) and 0.518 (120 min).
  - Layer 1 measures this on real prices.
- **Likely binding constraint: direction skill on the premium**, not the strike and not the hold:
  - the measured premium accuracy is 0.50–0.52 at 1–20 min (my cycle-1 R2 check);
  - the long holds where p* approaches 0.52 already failed (AZ, AK, BL, BN, BO).
- **Layer 2 admission today: one candidate at most.** That is AJ's state at ITM1, 15 min. Its expected gain over
  AJ-T's ATM cell is only ≈ ₹0.05–0.15 a unit, and the two are almost perfectly correlated. At the 1.25 % α left in
  the 2024–25 ledger its power is ≈ 9–12 % even for a true +₹1 a unit.
- **My recommendation:** run Layer 1; **spend no α in cycle 6**. Add a fixed, non-gated ITM1 / OTM1 companion report to
  AJ-T's single run.
- **Honest prior:**
  - P(any cycle-6 cell passes validation) ≈ **≤ 2 %**;
  - P(a strike or hold change turns a failed signal into a pass) **< 1 %**;
  - P(Layer 1 shows a positive random-direction net anywhere) **< 1 %**.

## 2. Findings with evidence

### F1. The forking-paths danger is concrete
- The grid has 5 strikes × 8 holds × 2 sides = 80 cells per signal. Searching it on any data that later "validates"
  would find a positive cell by chance.
  - Under the null, with day-bootstrap noise, the best of 80 cells is about +2.4 standard errors (the expected maximum
    of 80 normals).
  - Per-trade SD is ₹4–24 a unit (A3 §2.5: 4.43 at 2 min to 13.92 at 20 min for ATM; larger at long holds and on
    trend days). So the "best" dev cell routinely shows +₹1–3 a unit from nothing.
- The project already paid for this once. AJ-T's 15-min exit was picked after 5 horizons on failed days, so a rescue
  bar of 2.5 % was imposed (`2026-12-16_A4_cycle2_ajt_review.md` F1). The same logic applies to strikes.
- AJ-T's committed-to-be text already forbids more holds on its days: "No other horizon, ER, net size, window or stop
  is computed on these days" (`2026-12-16_A4_cycle2_ajt_review.md:283`).

### F2. Illustrative structure: strike is a second-order lever, hold is the first-order one (`c6_struct.txt`, `c6_pstar.txt`)
Assumptions (not data):
- S = 26,000, IV 11 %, r = 0, theta accrues in trading minutes.
- Half-spreads are **assumed**: ITM2 0.30, ITM1 0.25, ATM 0.20, OTM1 0.18, OTM2 0.15. They are replaced by the
  recorder table in Layer 1.
- Charges are `costs.charges_per_unit(p, p, '2026-12-16')`, at 1 lot.

| 4 trading days to expiry | Premium | Δ | Cost ₹/unit | Cost ÷ Δ (pts) | p* 2 m | 5 m | 10 m | 20 m | 30 m | 60 m | 120 m |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ITM2 | 199.0 | 0.61 | 1.796 | 2.93 | 0.640 | 0.588 | 0.562 | 0.544 | 0.536 | 0.526 | 0.518 |
| ITM1 | 170.0 | 0.56 | 1.627 | 2.92 | 0.639 | 0.588 | 0.562 | 0.544 | 0.536 | 0.525 | 0.518 |
| ATM | 143.7 | 0.50 | 1.465 | 2.91 | 0.639 | 0.588 | 0.562 | 0.544 | 0.536 | 0.525 | 0.518 |
| OTM1 | 120.3 | 0.45 | 1.370 | 3.06 | 0.646 | 0.592 | 0.565 | 0.546 | 0.538 | 0.527 | 0.519 |
| OTM2 | 99.5 | 0.39 | 1.261 | 3.20 | 0.653 | 0.597 | 0.568 | 0.548 | 0.539 | 0.528 | 0.520 |

At 1 trading day to expiry (expiry-SD 180 points), the strikes separate more:
- cost ÷ Δ is 2.30 (ITM2), 2.58 (ATM) and 3.79 (OTM2);
- p* at 15–20 min is ≈ 0.535 (ITM2) against 0.539 (ATM) and 0.557 (OTM2).

**Sanity check against data.** The 5-min ATM p* of 0.588 is close to my cycle-1 recorder measurement of 0.596
(`2026-12-16_A4_redteam.md:100`, official charges, 1 lot).

**Reading.**
- Cheaper OTM premiums do not lower the hurdle: cost per delta is higher.
- ITM lowers it by ≤ 1 accuracy point except near expiry.
- The theta drag per unit is almost the same for all five strikes: ₹0.96 / unit over 20 min, ₹5.6–5.9 over 120 min.
- In expectation, theta is offset by gamma for random entries. Under fair pricing ½ΓS²σ² = −Θ, and R9 confirms gross
  ≈ 0.
- So theta is a drag only for signals that pick quiet periods.
- **No strike can turn a 0.50–0.52 signal into a profitable one at ≤ 20 min.**

### F3. Size-only signals cannot gain from a strike change (theory)
- For a single leg with an unknown side, the expected P&L is the convexity term ½ΓS²(σ_realised² − σ_implied²)·dt.
- Γ per unit peaks at ATM, while about 70 % of the 1-lot charges (₹0.726 of ₹1.042 a unit) is fixed (brokerage + GST; AGENT_REVIEWS
  cycle 5). So ATM maximises a volatility bet per rupee of cost.
- The negative spot–volatility correlation makes OTM puts richer, which makes OTM worse for a buyer.
- Hence moneyness variants of BC, AS, AY or the P1 burst used as a size bet have no hypothesis.

### F4. The 2024–25 validation data limits the strike grid
- History days are downloaded with one extra strike each side (commit 421d777; `2026-12-16_A2_cycle5_readiness.md:43`).
- So only ITM1 / ATM / OTM1 are reliably on disk. ITM2 / OTM2 exist only when the day's (future) range reaches them.
- The development bench has **no padding** (`breeze_history.py:209–213`, AGENT_REVIEWS cycle 2). There even ±1 strike
  depends on the future range.
- A cell that exists only when the day later moves ≥ 100 points is a **look-ahead selection toward high realised
  volatility**, which flatters long options. Layer 1 must measure and disclose this (rule L1-C below).

### F5. Power: the 2024–25 set cannot validate a small improvement (`c6_struct.txt`)
One-sided test, 80 % power, n = (z_α + 0.842)² σ² / δ² (A3's formula).

| Family α, K cells | Per-cell α | n for σ 20, δ ₹1.0 | n for σ 20, δ ₹2.0 | Power of the bound alone at n = 450 (σ 20), true +₹1.0 / +₹2.0 |
|---|---|---|---|---|
| 1.25 %, K = 1 | 1.25 % | 3,803 | 951 | 0.119 / 0.452 |
| 1.25 %, K = 2 | 0.625 % | 4,461 | 1,116 | 0.075 / 0.353 |
| 1.25 %, K = 4 | 0.3125 % | 5,116 | 1,279 | 0.047 / 0.270 |
| 2.5 % (AJ-T), K = 1 | 2.5 % | 3,140 | 785 | 0.184 / 0.564 |

- AJ produces ≈ 2 trades a day: 269 trades on 132 dev days (A1). So ≈ 450 trades on 222 history days, or ≈ 370 on 175
  non-expiry days.
- The detectable edge at n = 450, α 1.25 %, σ 20–24 is **₹2.9–3.5 a unit**. That is 4–5 times AJ's non-expiry dev mean
  of +₹0.76.
- A strike variant's expected *difference* from ATM (≈ ₹0.1) is undetectable at any feasible n.

### F6. α ledger state (2024–25 non-expiry clean set)
- AJ-T 2.5 % + HP-15 1.25 % (conditional on its Step 0 tonight). The cap is 5 %, so **1.25 % remains**
  (`2026-12-16_A4_cycle4_hp15_review.md:140`). No test may borrow.
- Spending the last 1.25 % on a cell with ≈ 10 % power would close the clean set for every future idea.

## 3. Verdict table
| # | Claim / option | Verdict | Evidence |
|---|---|---|---|
| V1 | A hold × strike grid searched and then "validated" on the same data is valid | **REFUTED** (forking paths) | F1 |
| V2 | Moving away from ATM within ±2 strikes materially lowers the cost hurdle | **REFUTED** (illustrative: ≤ 1 accuracy point at 4 DTE; ≤ 2 points ITM2 at 1 DTE); to be measured in Layer 1 | F2 |
| V3 | Cheaper OTM options improve a buyer's expectancy | **REFUTED** (higher cost ÷ Δ; theory and smile) | F2, F3 |
| V4 | Longer holds lower the accuracy hurdle | **CONFIRMED** (illustrative; 0.64 → 0.52 from 2 → 120 min) | F2 |
| V5 | A known signal clears that lower hurdle at long holds | **REFUTED on existing evidence** (AZ NO_GO 30–120 min; AK halves −17.3 / +19.8; BL, BN, BO R5) | FAILED_EXPERIMENTS.md:43, :55, :63 |
| V6 | A cycle-6 cell can be validated on 2024–25 with useful power | **REFUTED** (power ≤ 12 % at +₹1) | F5 |
| V7 | Layer 1 (random direction, dev data) is a safe way to answer "which constraint binds" | **CONFIRMED** (no signal, no validation data, no PASS state) | §4 |
| V8 | Real 2024–25 strike coverage for ITM2 / OTM2 | **UNVERIFIED** (protected; padding is ±1 only) | F4 |

## 4. The protocol

### 4.1 Layer 1 — STRUCTURAL (descriptive; no selection; no PASS/FAIL)
- **Question.** For a buyer with no direction skill, what does each strike × hold cell cost, and what accuracy or
  index move would it need?
- **Data (allowed development only).**
  - D1: Breeze 1-s, the 141 allowed days 2026-05-14 … 2026-12-04 (`data/history_bench/*.pkl` + `data/breeze_1s/<day>/`
    dated ≥ 2026-05-14). These are the same days as my cycle-1 R9 check.
  - D2: recorder `data/flow_1s` / `flow_raw` 2026-11-25 … 2026-12-15. These have real bid/ask and depth, and ATM ±5
    strikes, so ±2 is always present.
  - **Never:** any 2024–25 file, any `breeze_1s` folder before 2026-05-14, `history_bench_ext`, `breeze_bm`, anything
    recorded from 16 Dec on.
- **Fixed grid (no other cell is ever computed).**
  - Moneyness is relative to the engine's ATM = 50·round(NIFTY spot / 50):
    - CE: ITM2 = ATM − 100, ITM1 = ATM − 50, ATM, OTM1 = ATM + 50, OTM2 = ATM + 100;
    - PE: mirrored.
  - Hold ∈ {2, 5, 10, 20, 30, 60, 120 min, to 15:20:00} = 40 cells × {CE, PE}.
  - Contract: the engine's choice (`pick_expiry(day, table, "skip0")`, the next weekly on expiry day). 0-DTE is A1's
    separate Step 0 and is not repeated.
- **Entries.**
  - 400 random seconds a day, uniform in **09:20:00–13:15:00**, the same seconds for every cell (common random numbers,
    so cell differences are paired). Seed 20261216.
  - The price known at t is the bar close of t − 1. Entry at t + 1.
  - Exit at the fixed time. A missing exit takes the last print before it (as AJ-T); a trade is never dropped after
    entry.
- **Direction.** Report CE, PE and **random = (CE + PE) / 2**: the exact expectation under a fair coin. Also report the
  split by realised index direction over the hold: R = the side that agreed with the move, W = the side that did not.
- **Costs.**
  - Charges: `costs.charges_per_unit(entry, exit, '2026-12-16')`, today's rates, for 1 lot.
  - Spread: a half-spread table by moneyness × side × DTE group (1–2 / 3–4 / 5–7), measured on D2 (time-weighted mean,
    A2's method). On D1 the Breeze close is treated as the mid ± that half-spread.
  - Worse fill: the recorder p90 half-spread, or the table value + ₹0.15, whichever is larger.
  - Lots 1 / 2 / 5: on D2 only, filled by walking the recorded 5-level book. This is a sensitivity column, not a cell.
- **Measures per cell** (day-bootstrap 95 % CI, 4,000 resamples, seed 7):
  1. gross ₹/unit;
  2. spread cost;
  3. charges;
  4. net (1 lot), and net at 5 lots (D2);
  5. **theta drag** = the intercept *a* of ΔP = a + b·ΔS + c·ΔS², fitted per cell with day-clustered errors, plus a
     Black-Scholes Θ·h at the entry IV as a cross-check;
  6. convexity *c*;
  7. **hurdle in index points** H = the smallest favourable x with a + b·x + c·x² ≥ cost;
  8. **required accuracy** p* = −W / (R − W) (Part AL's formula), at 1 lot, at 5 lots and at zero cost;
  9. the share of entries with a favourable |ΔS| ≥ H;
  10. stale-price share: entry or exit from a bar with no trade in the previous 30 s.
- **L1-C coverage guard (look-ahead).**
  - Primary D1 numbers use only entries where all 10 contracts exist at entry and exit.
  - The ATM cell is also computed on all entries; bias = ATM(full support) − ATM(all).
  - If |bias| > ₹0.10 / unit at any hold, or more than 25 % of entries are lost, every ITM2 / OTM2 D1 row is labelled
    **BIASED** and D2 becomes primary for those rows.
  - A stale-price share > 10 % labels the row **STALE**.
- **"Which constraint binds"** is answered by one fixed rule. For each cell, compare p* at 1 lot, at 5 lots and at zero
  cost with the best premium-direction accuracy already measured at that horizon:
  - 0.50–0.52 at 1–20 min (`2026-12-16_A4_redteam.md` Task 3);
  - the AZ / AX values at 30–120 min.
  - The binding constraint is the first one whose removal brings p* below that accuracy: **costs → lots → strike →
    hold → direction skill**. If even zero-cost p* is above the measured accuracy, **direction skill binds**.
- **Forbidden in Layer 1:**
  - any signal or feature conditioning, other than report-only DTE-group and time-bucket rows;
  - any other strike, hold, entry window or stop;
  - any "best cell" highlighting.
  - Layer 1 can **never** promote a trade.
  - It may be used for exactly two things: (a) Layer 2's admission gate; (b) fixing a *default strike for future
    signals from structure alone* (lowest p* at the signal's registered hold). That is a signal-free choice and
    therefore not fishing.
- **When.** After 15:45 or before 08:45, at `nice -n 10`, in the 19:02 or 02:02 cycle.
  - Run size: 141 days × 400 entries × 10 contracts × 8 holds.
  - D2 is 14 days. Exits that fall inside the clock-driven standby gap (14:13–14:39) are dropped and counted, because
    they are exogenous to price.

### 4.2 Layer 2 — SIGNAL (existing pre-registered signals only)
- **Admission gate.** A signal enters only if all four hold:
  - (i) its rule is frozen in a commit dated before cycle 6, with no new parameter;
  - (ii) its development evidence **on the premium** exceeds the Layer-1 p* (or its dev net is > 0) at its own
    registered hold;
  - (iii) it can be computed on the validation days from CE / PE files only (no FUT, no book, no recorder features);
  - (iv) it is not closed by a FAIL with a no-subset clause.
- **Today's admissions:**

| Signal | Admitted? | Why |
|---|---|---|
| AJ state (AJ-T) | ATM 15 min is already AJ-T (own α 2.5 %). Strike companions only, at **15 min** | Other holds are banned by AJ-T's own text (C8, `:283`) |
| HP-15 | Only if Step 0 G1–G4 pass tonight, and then ATM only (its own 1.25 %) | No α left for variants |
| P1 bursts | **No** | Direction after P1 is 0.47–0.50 (AM); V and AY failed; below every p* in F2 |
| AH day memory | **No** | AI 0.474 on history; its forward test must stay untouched |
| AE LightGBM | **No** | Needs recorder inputs, not on Breeze; its forward test must stay untouched |
| BC range warning / AS size / AY | **No** (moneyness) | Size bets: F3; BK and N straddles failed / out of scope |

- **Family and K.**
  - Family "SIG-6" on the 2024–25 non-expiry set, α_fam = the ledger remainder, ≤ **1.25 %**, one-sided.
  - At most **K = 2** cells, Holm within the family: the smaller p-value is tested at α_fam / 2 and the second at
    α_fam.
  - Bonferroni across families holds through the ledger, under any dependence.
- **Selecting cells on development data.**
  - For an admitted signal, compute on dev **only** {ITM1, ATM, OTM1} × the signal's own registered hold. Report all
    three cells.
  - Pick at most K by a rule fixed now: the highest dev day-bootstrap one-sided 2.5 % bound, **and** dev mean net > 0.
  - **A selected cell is validated exactly once.** No re-cut, re-run or other cell of that signal is ever computed on
    the validation days after a FAIL.
- **Power floor for registration.**
  - A cell may be registered only if the expected validation trade count gives power ≥ 20 % at δ = ₹1.5 a unit,
    with the cell's dev σ and its per-cell α.
  - Otherwise it is **REFUSED as underpowered**: it would spend scarce α at near-zero power.
  - By F5, AJ × ITM1 (σ ≈ 20–24, n ≈ 450, α 1.25 %) has power ≈ 0.18–0.26 at δ 1.5. It is at the floor, while its
    expected gain over AJ-T is ≈ ₹0.1.

### 4.3 PASS criteria per Layer-2 cell (all required, single run)
1. Trades ≥ max(300, the n from the power formula at δ = ₹2.0, dev σ and per-cell α). Otherwise TOO_FEW = FAIL.
2. Mean net per unit > 0, at today's charges (`charges_per_unit(..., '<run date>')`), with the recorder half-spread for
   that moneyness × DTE group.
3. Day-cluster bootstrap (10,000 resamples, ratio estimator, seed 7): the one-sided **Holm-adjusted** lower bound is
   > 0.
4. Mean net > 0 in both date halves, and in ≥ 3 of 4 calendar quarters.
5. Mean net > 0 with worse fills (the p90 half-spread or + ₹0.15, whichever is larger).
6. Mean net > 0 without the 3 best days.
7. Strike substitution (cell strike missing, so the nearest strike on disk is used) ≤ 2 % of trades; otherwise the
   cell is INVALID = FAIL. A trade is never dropped after entry.

### 4.4 Reporting format (no cherry-picking)
- Every computed cell is shown, including failures, in **fixed grid order** (never sorted by result), with no bold or
  colour on any number.
- **Layer 1 table** (40 cells × CE / PE / random). Columns: n, gross [95 % CI], spread, charges, net 1 lot [CI], net
  5 lots (D2), theta *a* [CI], convexity *c*, H (points), p* (1 lot / 5 lots / zero cost), share |ΔS| ≥ H, stale %,
  and a BIASED / STALE flag.
- **Layer 2 table.** One row per dev cell (all 3 per signal) and per validation cell. Columns: n, days, gross, net [95 %
  CI], per-cell α, Holm bound, halves, quarters, worse fill, without best 3, substitution %, power at δ 1.5, verdict.
- **Disclosure line:** "cells computed on dev = X; on validation = Y; α spent = Z; ledger left = W".
- Companion rows (§5, R2) are printed under a heading "REPORT-ONLY — never a gate, never promotable".

## 5. Recommendations (ranked)
| # | Recommendation | Expected value | Cost | Risk |
|---|---|---|---|---|
| R1 | Run **Layer 1** once on D1 + D2 (text §7.1) | Answers the owner's "which constraint binds" with real prices and costs; fixes a structural default strike for future signals | ≈ 1 h compute off-market; 0 α | None (dev data, no PASS state) |
| R2 | Add to AJ-T, **before its run**, report-only companion rows: ITM1 and OTM1 at the same 15 min, same rows, recorder spreads by moneyness | Shows the owner the strike effect on untouched data for free | 0 α; a few lines in AJ-T code | Later promotion; blocked by "never a gate, never promotable" + AJ-T's no-subset clause |
| R3 | **Do not** register SIG-6 cells now. Keep the 1.25 % in the ledger | Preserves the last clean α for a genuinely new signal | — | Owner may see this as "doing nothing"; the honest answer is that power is ≤ 12 % at +₹1 (≤ 26 % at +₹1.5) for an expected gain of ≈ ₹0.1 |
| R4 | Register SIG-6 (text §7.2) only if Layer 1 shows a strike with p* ≥ 2 points below ATM at AJ's hold **and** the power floor holds | Conditional | 1.25 % α (last of the ledger) | Exhausts the clean set |
| R5 | Refuse the variations in §6 | Avoids false PASSes | — | — |

## 6. Refused as fishing or repeats vs genuinely different hypotheses
**Refused:**
- Long holds (30 / 60 / 120 min, to 15:20) for any existing direction signal, beyond Layer 1's description. Covered by
  AZ (NO_GO at every horizon), AX, AK and R9; for AJ, banned by AJ-T C8.
- Any hold other than 15 min for AJ on 2024–25 (`2026-12-16_A4_cycle2_ajt_review.md:283`).
- P1 burst × any strike or hold: AM (0.47–0.50), V, AY.
- Size signals × moneyness (BC, AS, AY, P1-as-size): F3; and BK, N (two legs) are failed and out of scope.
- OTM "because it is cheaper": no hypothesis; cost ÷ Δ is higher (F2). Literature on index-option buyers points the
  same way (Coval & Shumway 2001, *Expected option returns*, J. Finance; SEBI's F&O loss studies 2023 / 2024). These
  were cited from memory and not re-read today: **UNVERIFIED**.
- Target / stop grids per cell: R8 (AQ), AJ's exit mismatch, Part L.
- Time-of-day or DTE subsets as selectable axes: AK, AJ's afternoon split (A1 §4), BM / BP. These are report-only rows.
- Lot size or limit orders as a "cell": W is on the do-not list; A1 cycle 5 showed execution alone cannot fix a random
  buyer. Lots appear only as a Layer-1 sensitivity column.
- Day-long or overnight holds: BL, BN, BO.
- Any straddle, spread or selling: out of scope.

**Genuinely different (allowed):**
- H-S1: choosing the strike **by structure** (cost ÷ Δ and p* from Layer 1), not by a signal backtest. This is
  signal-free.
- H-S2: matching the hold to a **new** signal's mechanism horizon, stated at its registration (never a grid search).
- H-S3: a put-side volatility kick (index down → IV up), measured descriptively in Layer 1 as the R-side gross for PE
  vs CE per index point. Report only; it still needs a direction signal.

## 7. Ready-to-commit pre-registration texts

### 7.1 "STRUCT-L1" — Layer 1, descriptive (no α spent)
> **Part STRUCT-L1 — strike × hold cost structure for a no-skill buyer (descriptive only; registered 16 Dec 2026
> before any computation).**
> - **Purpose.** To show, cell by cell, the cost, theta drag, index-point hurdle and accuracy hurdle of buying NIFTY
>   weekly options with no direction skill. There is no PASS / FAIL, and no cell can be promoted to trading.
> - **Data.**
>   - D1: Breeze 1-s, allowed days 2026-05-14 … 2026-12-04 (`data/history_bench/*.pkl` and
>     `data/breeze_1s/<day>/` with day ≥ 2026-05-14).
>   - D2: recorder 2026-11-25 … 2026-12-15.
>   - No other file. FUT files are never read.
> - **Grid (fixed).**
>   - Moneyness ITM2 / ITM1 / ATM / OTM1 / OTM2 around ATM = 50·round(spot / 50), CE and PE mirrored.
>   - Hold 2 / 5 / 10 / 20 / 30 / 60 / 120 min / to 15:20:00.
>   - Contract `pick_expiry(day, table, "skip0")`.
> - **Entries.** 400 uniform random seconds a day in 09:20:00–13:15:00, seed 20261216, shared by all cells. The price
>   at t is the close of bar t − 1, entry at t + 1, exit at the fixed time (last print before it if missing). No trade
>   is dropped after entry. No stop, no target.
> - **Costs.**
>   - `costs.charges_per_unit(entry, exit, '2026-12-16')`, 1 lot.
>   - Half-spread by moneyness × side × DTE group from D2 (time-weighted mean); worse fill = max(p90, table + ₹0.15).
>   - On D2, 1 / 2 / 5-lot fills by walking the recorded book.
> - **Outputs (all cells, fixed order, day-bootstrap 95 % CI, 4,000 resamples, seed 7).**
>   - CE, PE and random (CE + PE) / 2: gross, spread, charges, net (1 and 5 lots).
>   - Theta intercept *a* and convexity *c* from ΔP = a + b·ΔS + c·ΔS² (day-clustered).
>   - Hurdle H in index points; p* = −W / (R − W) at 1 lot, 5 lots and zero cost; share with favourable |ΔS| ≥ H;
>     stale-price share.
>   - DTE-group and time-bucket rows are report-only.
> - **Coverage guard.**
>   - Primary D1 rows use entries where all 10 contracts exist at entry and exit.
>   - ATM is also reported on all entries. If |ATM(full) − ATM(all)| > ₹0.10 / unit at any hold, or more than 25 % of
>     entries are lost, ITM2 / OTM2 D1 rows are marked BIASED and D2 is primary for them.
>   - A stale share > 10 % is marked STALE.
> - **Constraint rule (fixed).** The binding constraint for a cell is the first of costs → lots → strike → hold whose
>   removal brings p* below the measured premium-direction accuracy at that hold (0.52 at ≤ 20 min, A4 cycle 1; AZ
>   values beyond). Otherwise the binding constraint is direction skill.
> - **Use.** Only (a) Layer-2 admission, and (b) a structural default strike for future signals. No other strike,
>   hold, window or stop is computed. Runs once, off market hours, `nice -n 10`. The code is committed before the run,
>   with an `assert not REPORT.exists()` guard.

### 7.2 "SIG-6" — Layer 2 family (register only under R4; otherwise not registered)
> **Part SIG-6 — strike choice for an existing frozen signal, one validation run (registered before any 2024–25 1-s
> option file is opened, and before AJ-T's run).**
> - **Family.** Existing signals that pass the STRUCT-L1 admission gate (frozen rule, dev premium evidence above p*,
>   CE / PE-only inputs, not closed). At registration this is AJ's state at its registered 15-min hold. ATM is excluded
>   because it is AJ-T.
> - **Cells.** At most K = 2 from {ITM1, OTM1} × 15 min. They are chosen on the 132 dev days by the highest one-sided
>   2.5 % day-bootstrap bound with dev mean net > 0. All dev cells are reported.
> - **Power floor.** A cell is registered only if power ≥ 20 % at δ = ₹1.5 / unit (dev σ, per-cell α); otherwise it is
>   refused.
> - **α.** α_fam = 1.25 % one-sided: the last of the 2024–25 cap of 5 % (AJ-T 2.5 %, HP-15 1.25 %). Holm within the
>   family (α_fam / 2, then α_fam). Nothing is borrowed. After this, the 2024–25 non-expiry set is closed to new tests.
> - **Validation data.** The 2024–25 non-expiry Breeze days with `_complete`, the same day list as AJ-T. Run once,
>   when ≥ 200 counted days exist (AJ-T's coverage rule).
> - **Trade rule.** AJ-T's §7 rule word for word, except the strike: ATM ∓ 50 for ITM1, ATM ± 50 for OTM1, on the side
>   of the trend. A missing strike uses the nearest on disk; substitutions > 2 % make the cell INVALID.
> - **PASS (all).**
>   1. n ≥ max(300, the power-formula n at δ ₹2.0);
>   2. mean net > 0 at today's charges with the recorder half-spread for the moneyness;
>   3. the Holm-adjusted one-sided day-bootstrap bound (10,000 resamples, seed 7) > 0;
>   4. both halves > 0 and ≥ 3 of 4 quarters > 0;
>   5. > 0 with worse fills;
>   6. > 0 without the 3 best days;
>   7. substitution ≤ 2 %.
>
>   Otherwise FAIL.
> - **After a FAIL.** The cell, and every other strike or hold of that signal, is closed on all data. No subset is
>   promoted.
> - **After a PASS.** Only a forward paper shadow (real ask in, bid out); the owner decides. Nothing goes live without
>   the owner's yes.

## 8. Data read
- Documents only: `docs/agent_reports/TEAM_RULES.md`, `DATA_ACCESS_RULES.md`, `docs/AGENT_REVIEWS.md`,
  `docs/EXPERIMENT_REGISTRY.md`, `docs/FAILED_EXPERIMENTS.md`, `2026-12-16_A4_redteam.md`,
  `2026-12-16_A4_cycle2_ajt_review.md`, `2026-12-16_A4_cycle4_hp15_review.md`, `2026-12-16_A3_models.md` §2.5,
  `2026-12-16_A1_research.md` §4–5, and `2026-12-16_A2_data.md` / `2026-12-16_A2_cycle5_readiness.md` (grep only).
- Code: `ml_pipeline/costs.py` (imported).
- **No market data, no database, no protected folder was opened.**

## 9. Limitations
- F2 is Black-Scholes with **assumed** half-spreads and one IV level. It ignores the smile, fat tails and intraday
  volatility seasonality. It sets expectations only; Layer 1 replaces it with measured numbers.
- σ for ITM / OTM cells at AJ's hold is extrapolated (ATM SD × Δ ratio). The power figures are approximate (normal,
  independent trades; A3 measured ICC ≤ 0.022).
- The 2024–25 strike coverage beyond ±1 is **UNVERIFIED** (protected; inferred from the downloader code).
- The SIG-6 power floor sits at the boundary for AJ × ITM1. My recommendation R3 rests on its tiny expected gain, not
  on the floor alone.
- The literature in §6 is from memory: **UNVERIFIED** today.
