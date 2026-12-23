# A1, cycle 8: new mechanism search for 2–20 min nearest-ATM CE/PE buying (16 Dec 2026, evening)

Agent 1 (Quant Research). Shell `date`: start 19:04:48 IST. Descriptive run 20:00:13–20:01:39 IST. Analysis 20:01 IST.
The market was closed. No project file was edited except this new report. No process other than my own scratch job was
started or stopped: I stopped my first, too-slow version of the script at 19:59. No protected data was opened (§5).

## 1. Summary
1. **None qualifies.** I tested the one genuinely new mechanism I found and it is null. No candidate is proposed for
   pre-registration.
2. **The mechanism tested: "ATM implied-volatility shocks carry over or reverse within 5–20 minutes".** It is a vega
   route, not a direction route. There were two opposite versions:
   - H8a, underreaction / continuation (Da, Goyenko & Zhang, morning straddle momentum);
   - H8b, market-maker inventory reversal (Muravyev 2016 JF; Da et al., afternoon).

   Who would lose: in H8a the option sellers who underreact to a volatility shock; in H8b the impatient seller whose
   price impact reverts. It is not in the registry or the failure list. Cycle 3 closed it only by arithmetic, not by data.
3. **Break-even** (`costs.py`, ATM ≈ ₹152, IV 13.0 %, 5 DTE, spread ₹0.40): ₹1.485 a unit. That needs an ATM IV rise of
   **≥ 0.127 vol point** within the hold, before theta.
4. **Result on 140 allowed Breeze days (7,736 entries, 10:00–14:40 every 5 min):**
   - corr(past 10/30-min ΔIV, next 5/10/20-min ΔIV) = **+0.005 to +0.023**.
   - Mean future ΔIV is **−0.000 to −0.049 vol pt in every decile**, against +0.127 needed.
   - Random-side net is **−₹1.22 to −1.75 a unit in all 80 decile × hold cells**.
   - Both tails' day-bootstrap 97.5 % bounds are below −0.85.
   - So neither continuation nor reversal exists. R9 holds conditional on past IV shocks too.
5. **Disclosure (possible contamination of C1-DEV's development data).** The pre-registered C1-DEV (not run) uses the
   same days and a related input: the *residualised* IV change with a 30-min hold. My table shows the raw lowest past-30-min ΔIV decile
   (index up +25 pts, IV down) with CE +₹0.62 / PE −₹3.07 at 20 min. It is one cell of many, a plain past-move
   effect, not residualised, and not C1's hold. I did not compute C1's residual or its 30-min hold. A4 / Project Owner decide
   whether this matters.

## 2. Findings with evidence

### 2.1 Angles screened (genuinely new vs already covered)
| # | Angle | Mechanism (who loses) | Literature | Verdict |
|---|---|---|---|---|
| 1 | **IV-shock continuation (H8a)** | Sellers underreact to vol news; the buyer collects the vega catch-up | Da, Goyenko & Zhang, "Intraday Option Return: A Tale of Two Momentum" (SSRN 5018430; [PDF](https://www3.nd.edu/~zda/IntraOption.pdf); [summary](https://harbourfrontquant.substack.com/p/momentum-in-the-option-market-intraday)). This is equity straddles and across-day; index evidence is UNVERIFIED | **Tested, null** (§2.3) |
| 2 | **IV-dip / spike reversal (H8b)** | The market maker shades IV to unload inventory; the impact reverts | Muravyev 2016 JF, inventory risk dominates option price impact ([vLex](https://law-journals-books.vlex.com/vid/order-flow-and-expected-855678134)); Da et al., afternoon inventory reversal | **Tested, null** (§2.3) |
| 3 | Same-interval straddle periodicity across days (Da et al.) | Repeated MM inventory schedules | as above | HP-15's vol twin; HP-15 FAILED and AY's by-hour cells are all negative. Not re-proposed |
| 4 | Round-number stop cascades (Osler-type) | Stop-loss clusters beyond round levels | FX literature only | BD (OI walls; BREAK-follow 0.43) is the same trigger family. Rejected |
| 5 | Asian afternoon reopen (CN/HK 10:30 IST) lead | Information arrives with the reopen | no NIFTY study found | Other markets are not allowed inputs (cycle 7 §5); no free intraday history on disk. Rejected |
| 6 | NSE block-deal windows (08:45–09:00, 14:05–14:20) | Institutions steer VWAP before the block | none found | Stock-level effect, too weak for the index; tiny n. Rejected (UNVERIFIED that the windows still apply) |
| 7 | Stale-quote pick-off when the index jumps | Slow MM quotes | latency literature | R3 (options lead the index), R6 (1-s feed). Rejected |
| 8 | PE-over-CE by the leverage effect | Vega tailwind on falls | — | R9: random CE and PE are both about −₹1.3 to −1.6 (also §2.3). Rejected |

### 2.2 Break-even (costs.py)
- Command: `PYTHONPATH="ml_env/Lib/site-packages;." python .../A1/c8_analyse.py .../A1/c8_out.pkl`.
- Output: `prem 152.2 vega/volpt 11.67 charges 1.085 +spread 0.40 = 1.485`; `needed IV rise (excl. theta) 0.127 vol pt`.
- Charges come from `ml_pipeline.costs.charges_per_unit(prem+0.2, prem−0.2, "2026-12-16")`, at 1 lot with STT 0.15 %.
- Empirical theta is in the "g" (gross) column below and is ≈ 0, so the hurdle is ≈ 0.13 vol pt.

### 2.3 Descriptive check (no α, no PASS/FAIL)
Method (script `c8_ivshock.py`):
- ATM IV = mean of the Black-76 IVs of the CE and PE at K = 50·round(F/50).
- F is the project's synthetic forward (`history_bench.synthetic_forward`). Prices are the 30-s trailing median.
- Entry at close + ₹0.20 (the ask), exit at close − ₹0.20 (the bid). Same K throughout.
- Expiry days are excluded.

Unconditional random-side net: −1.454 / −1.460 / −1.467 / −1.495 a unit at 5 / 10 / 15 / 20 min. Gross is −0.002 to
−0.043. This reproduces R9.

Past-30-min ΔIV deciles (selected; full table in `c8_analyse.log`):

| Decile | past ΔIV (vol pt) | past dF (pts) | h10 net | h20 net | future ΔIV h20 (vol pt) |
|---|---|---|---|---|---|
| d0 (IV fell most) | −0.57 | +25.4 | −1.27 | −1.22 | −0.028 |
| d4 | −0.11 | +1.1 | −1.40 | −1.43 | −0.020 |
| d9 (IV rose most) | +0.59 | −29.9 | −1.39 | −1.42 | −0.030 |

- Tail bootstraps (2,000 day-resamples):
  - d0 h20: −1.22 [−1.60, −0.85];
  - d9 h20: −1.42 [−1.83, −0.96].
- Every month in both tails is negative (−0.72 to −2.48).
- The past-10-min deciles give the same picture: all −1.18 to −1.75.
- Correlations: corr(div30, fiv5/10/20) = +0.005 / +0.016 / +0.006; corr(div10, ·) = +0.007 / +0.023 / +0.015 (n ≈ 7,600).

**Conclusion.** No exploitable IV autocorrelation exists at 5–20 min. The needed +0.127 vol pt is ≈ 5× larger than any
decile's mean move, and all of those moves are negative.

### 2.4 Side note (not a candidate)
In d0 of past-30-min ΔIV (the index rose ≈ 25 pts and IV fell), CE h20 was +0.62 and PE −3.07.
- This is past-move continuation, the AQ / AK / HP-15 family, which is closed or on the do-not list.
- It is one cell out of 2 windows × 10 deciles × 4 holds × 2 sides.
- It overlaps C1-DEV's negative branch (see Summary item 5).

I do not propose it.

## 3. Verdict table
| Claim | Verdict |
|---|---|
| Past ATM IV change predicts the next 5–20 min IV change (either sign) on NIFTY ATM | **REFUTED** on dev data (corr ≤ 0.023) |
| Any past-ΔIV decile has a random-side net ≥ 0 at 5–20 min | **REFUTED** (best −1.18) |
| Da et al.'s intraday straddle momentum applies to NIFTY index options | **UNVERIFIED** in the literature; not supported here |

## 4. Recommendations (ranked)
1. **Register nothing from this cycle.** EV 0, cost 0, risk 0. Add the "IV-shock continuation / reversal (vega route)" row
   to EXPERIMENT_REGISTRY / FAILED_EXPERIMENTS as a descriptive null, with root cause R9.
2. **A4 should note §1 item 5 before C1-DEV runs.** The cost is a few minutes. The risk if ignored is a small
   dev-data snooping bias in C1.
3. Keep the clean 2024–25 non-expiry validation set for AJ-T / C1 / BC-2. Spend none of it on H8a/H8b.

## 5. Data read
- `data/breeze_1s/<day>/CE_*.csv.gz` and `PE_*.csv.gz` (FUT never opened), via `history_bench.read_day`.
- The days were all complete weekday folders from **2026-05-14 to 2026-12-04**:
  - 140 non-expiry days were used (list in `...\scratchpad\agents\A1\c8_out.days.json`);
  - expiry-day folders in the same range were opened by `read_day` and skipped.
- Code/docs read: TEAM_RULES, DATA_ACCESS_RULES, EXPERIMENT_REGISTRY, FAILED_EXPERIMENTS, CANDIDATE_QUEUE, A1 cycle 3/5/6/7 reports,
  `history_bench.py`, `costs.py`, `outcome_ledger.second_grid`, `research/model_v2/premium_paths.py`.
- No protected data: nothing before 2026-05-14, nothing from history_bench_ext or breeze_bm, nothing from 16 Dec on. No db access.
- Scratch: `C:\Users\HarshadP\AppData\Local\Temp\claude\s\712997536251\scratchpad\agents\A1\` (`c8_ivshock.py`, `c8_analyse.py`,
  `c8_out.pkl`, `c8_run.log`, `c8_analyse.log`).

## 6. Limitations
- The book is a proxy (close ± ₹0.20), not real quotes. Measured spreads on 5–7 DTE CE are ≈ ₹0.50, which would make
  every net worse.
- The bench has only 5 strikes a day. Rows where the ATM was off the grid were dropped (coverage bias as in A4's
  STRUCT-L1 note).
- IV uses calendar time to 15:30 on expiry and no rates. Intraday ΔIV is barely affected.
- Decile cut points are pooled over the whole sample (in-sample). This is fine for a null; it would be look-ahead for a
  rule.
- The literature (Da et al.) could not be read in full: the PDF did not parse. The findings are from abstracts and a
  secondary summary.
- The 0-DTE expiring contract was not examined (cycle 2 covers it).
