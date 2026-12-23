# A4 — Cycle 6 review of STRUCT-L1 (single run, 16 Dec 2026)

Agent 4 (independent red-team, veto). Written 18:12–18:35 IST, 16 Dec 2026 (shell `date`), market closed.

**What I did and did not do**
- This is a read-only review. No project code was edited and the study was not rerun.
- My check scripts are in `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A4\`:
  `sl1_read.py`, `sl1_cells.py`, `sl1_ci.py`, `sl1_relabel.py`, `sl1_bs.py`, `sl1_cond.py`.
  - They read `data/research_struct_l1/report.json`, the existing result files of AZ, AX, HP-15, AE, AH and BE,
    `ml_pipeline/costs.py`, and the header lines of one allowed D2 file (2026-12-04) and one allowed D1 file
    (2026-11-20), to check timestamp formats.
- No protected file was opened.
- `tests/test_struct_l1.py`: 33 tests pass.

**What I reviewed**
- Frozen spec: my protocol §7.1 / §4.1 (`2026-12-16_A4_cycle6_protocol.md`, commit 50773ec).
- Code: `ml_pipeline/research/struct_l1/step.py` at 3c3ba75. Its sha256 5538cbfd… matches `report.json` and
  `run_started.json`, and the working tree has no changes to it.
- A3's write-up: `2026-12-16_A3_cycle6_struct_l1.md`.

## 1. Summary
- **Verdict: ACCEPT WITH CORRECTIONS.**
  - The code follows the frozen spec, with small, disclosed deviations.
  - The two post-commit fixes are legitimate. The crashed launch computed nothing, so the rerun is not a forking path.
  - **The owner-facing table is wrong in two places:**
    - the binding-constraint labels at 60 min and longer;
    - the D1 ±1 / ATM rows at 10 min and longer.
- **Which constraint binds (corrected): direction skill, at every hold.** By hold band:
  - **2–20 min:**
    - Costs are the second wall. A buyer with no skill (accuracy 0.50) loses about ₹1.45–1.97 a unit at 1 lot.
    - Even a 0.52 premium-direction accuracy loses at every strike: p* is 0.545–0.67.
    - Zero cost would only bring a no-skill buyer to break-even (gross ≈ 0).
  - **30–120 min:**
    - p* at 1 lot is ≈ 0.53 on unbiased D1 and 0.545–0.59 on D2.
    - The premium-direction accuracy measured at these holds is ≈ 0.50 or worse. AZ's model won no more often than
      random, and lost to it at 90–120 min.
    - So direction skill binds. The frozen rule's label "none (p* 1 lot already below accuracy)" is a **look-ahead
      artefact combined with an unmeasured 0.52 fallback**.
  - **To 15:20:** direction skill binds, and theta makes it worse. Net is −₹3.19 a unit (unbiased D1) and −₹8.31 (D2).
- **No cell shows positive net expectancy.**
  - No net confidence interval (1 lot, 2 lots, 5 lots or worse fill; CE, PE or random; D1 or D2) lies entirely above
    zero.
  - All 40 D2 random cells are negative. Their highest upper CI is −0.90.
  - Only the look-ahead-biased D1 gross rows have intervals above zero.
- **The protocol flaw is mine.** §4.1 measured the coverage bias on ATM but marked only the ±2 rows as BIASED. The
  measured bias is the ATM row's own bias, so every D1 full-support row at 10 min and longer is biased.
  - **My ruling on A3's question:** BIASED applies to every D1 full-support row at holds of 10 min or more.
  - The ATM row is replaced by its all-entries value. The ±1 rows are replaced by the pre-entry-range diagnostic, with
    D2 as the real-quote check.
  - This is a correction of my own spec's reading, made after the run. It is stated openly, and it can only make the
    reported results **worse** for the buyer. It promotes nothing.

## 2. Findings with evidence

### F1. Spec fidelity (check 1)
| Item | Spec | Code / report | Status |
|---|---|---|---|
| Grid | 5 moneyness × 8 holds × CE / PE / random; ATM = 50·round(F or S / 50) | `MONEYNESS`, `HOLDS`, `contract_grid` | OK |
| Entries | 400 / day, uniform 09:20:00–13:15:00, seed 20261216 | `entry_seconds`: second indices 300–14400 inclusive; `default_rng([20261216, yyyymmdd])` per day | OK. The per-day seeding is an implementation detail committed before the run. 141 × 400 = 56,400 drawn |
| Timing | Known price at t = close of t − 1; entry at t + 1 | D1: bar labelled s is known at s + 1, so `px[t+1]` = close of bar t; ATM from F[t], built only from bars ≤ t − 1. D2: ATM from index ≤ t − 1; entry quote ≤ t + 1 (≤ 10 s old) | OK |
| Exit | Fixed time; last print before it; never dropped after entry | D1 uses the last close at or before the exit | **Minor deviation:** D1 drops an entry if F at the exit is more than 30 s stale (dS NaN). That is 2 of 19,577 at 120 m. D2 drops exits in **any** recorder outage over 10 s, not only the 14:13–14:39 standby gap: 11–45 per hold, and 593 at 120 m (mostly the standby gap). All are counted in `D2_exit_drops`. Not material |
| Charges | `charges_per_unit(entry, exit, '2026-12-16')`, 1 lot | `COST_DAY = '2026-12-16'`; STT 0.0015 in the report | OK |
| Half-spread | D2, by moneyness × side × DTE group, time-weighted mean | Within 0.001–0.005 of A2's table in all 10 cells; 0 fallback rows | OK |
| Worse fill | max(p90, mean + 0.15) | `table_value` | OK (D1 only; D2 uses the real book) |
| 5-lot book walk | D2 | `walk_book`; book never ran short. **Covers only the 11 days with depth** (25–27 Nov have no levels 2–5) | OK, but the 5-lot column is **not on the same days** as D2's 1-lot column (n 4,003 vs 4,986 at 2 m) |
| Bootstrap | Day clusters, 4,000 resamples, seed 7 | `boot_weights(D, 4000, 7)`, ratio estimator | OK |
| Accuracy reference | "0.52 at ≤ 20 min; AZ values beyond" | `ACC_REF` = 0.52 at **every** hold; 30 m and longer marked "fallback … (UNVERIFIED)" in `report.json` only, **not in summary.md** | **Deviation**, see F3 |

**The two post-commit fixes.**
- **6e63439 (day list).**
  - Removing the weekday filter adds Sunday 2026-11-08 (Muhurat), which makes the protocol's 141 days.
  - The day gives no entries: 56,000 entries have a forward out of 56,400 drawn (400 lost = that day), and
    `D1_days_with_entries` = 140.
  - The first launch refused at the day-count check. That check runs before the marker, and only folder names had
    been listed, so nothing was read. Legitimate.
- **3c3ba75 (no depth on 25–27 Nov).**
  - Launch 2 (marker 17:59:58, git 6e63439) was certain to crash on the first D2 day. `read_flow` silently omits the
    missing depth columns, and `build_book` then indexed `ask_px2`.
  - D2 is processed before D1, and `build_book` runs before any statistic. Nothing could have been computed or
    printed: the progress line prints only after a day finishes, and `report.json` / `summary.md` are opened with
    `'x'` only at the end.
  - The fix is limited to reading missing columns as NaN and skipping 2- and 5-lot fills on those days. Legitimate.
    **Not a forking path.**

### F2. Look-ahead in the D1 ±1 / ATM rows (check 2)
- **The full-support rule selects on the future.**
  - Breeze folders hold the strikes the *day's* range touched. Requiring all 10 contracts (ATM ± 100) to exist keeps
    entries on days that later moved a lot.
  - 48 of 140 days have zero full-support entries.
  - Coverage by month: Jul–Sep 17–18 %, Oct–Dec 57–68 %.
- **The ATM bias is the bias of the primary ATM row itself.**
  - Random net, full-support minus all entries: +0.12 (10 m), +0.30 (20 m), +0.40 (30 m), +0.67 (60 m), +1.20 (120 m)
    and +2.53 (to 15:20).
  - CE is biased up and PE down: +3.29 / −1.95 at 60 m.
- **The ±1 rows carry the same bias.** The pre-entry-range diagnostic (`report_only.D1_pre_entry_range_random_net1`)
  needs both strikes inside the range *already traded* before entry, so it has no look-ahead.

  | Random net, ₹ / unit | 20 m | 60 m | 120 m | to 15:20 |
  |---|---|---|---|---|
  | ITM1: full support → pre-range | −1.34 → −1.64 | −0.92 → −1.59 | −0.36 → −1.59 | −0.83 → −2.52 |
  | ATM: full support → all entries | −1.21 → −1.51 | −0.78 → −1.45 | −0.22 → −1.41 | −0.66 → −3.19 |
  | OTM1: full support → pre-range | −1.10 → −1.40 | −0.67 → −1.33 | −0.11 → −1.33 | −0.54 → −2.21 |

- **Ruling.**
  - The ATM-only check is **not enough to trust the ±1 rows**. The rule (mine) mislabelled the ±1 / ATM rows as
    clean.
  - The "gross > 0" result at 20–60 m (CI above zero in D1 full support) is entirely this bias. Unbiased gross is
    ≈ 0: ATM all-entries net −1.45 at 60 m plus cost 1.48 gives +0.03. This matches R9 and fair pricing.
  - A3's facts (1), (2), (3) and (5) are **CONFIRMED** from `report.json`.

### F3. The binding-constraint labels (check 3, the key one)
- **What the code used.**
  - `ACC_REF = {h: 0.52 for every hold}` (`step.py:116`).
  - For 2–20 m the source is my cycle-1 R2 check (`2026-12-16_A4_redteam.md:181–185`). That check used a
    leave-one-day-out ridge on 14 recorder days. Premium-direction accuracy at a 5 s reaction was 0.511 (1 m),
    0.517 (2), 0.523 (5), 0.509 (10), 0.506 (15) and 0.516 (20).
    - That is a **development** figure, not a tradable or out-of-sample signal.
    - Its executable edge over random was significant only at 1–2 min.
    - So 0.52 is the top of a 0.506–0.523 range: generous.
  - For 30 m, 60 m, 120 m and to 15:20 the code says "fallback 0.52: AZ accuracy not recorded (UNVERIFIED)".
    - I checked `long_hold_dev.json`. It holds no direction accuracy, only `win` (the share of trades with net > 0).
    - **The 0.52 at long holds was never measured anywhere.**
- **What the evidence says for 30–120 m.**

  | AZ hold (M1 = Part AW's model, July + August) | M1 win | RANDOM win | M1 edge vs random | M1 net |
  |---|---|---|---|---|
  | 30 m | 0.408 | 0.420 | +0.07 | −1.31 |
  | 60 m | 0.406 | 0.417 | +0.15 | −1.17 |
  | 90 m | 0.403 | 0.412 | −0.53 | −1.67 |
  | 120 m | 0.408 | 0.402 | −0.91 | −2.03 |

  - AZ's model won no more often than random; its edge over random was small at 30–60 m and negative at 90–120 m.
  - AK (0.525 index hit rate) failed with halves of −17.3 and +19.8.
  - BL, BN and BO (day-plus holds) failed on real prices.
  - **The honest reference at 30 m and longer is 0.50** (no demonstrated skill).
- **Why "none" is wrong.** It needs p*(1 lot) < 0.52. At 60 m and longer this comes from three things:
  - (a) the unmeasured 0.52;
  - (b) p* taken from the biased full-support rows (0.502–0.517); unbiased D1 is ≈ 0.52–0.53 and D2 is 0.545–0.59;
  - (c) p* intervals that contain 0.52 anyway (ATM 60 m [0.502, 0.532]).
- **Corrected labels.** I applied the same `binding_label` function to:
  - D2 for every strike (real quotes, no look-ahead, one consistent dataset);
  - A = 0.52 at ≤ 20 m (as frozen) and A = 0.50 beyond.

  The result is:
  - 2–20 m: "costs" for all 5 strikes;
  - 30 m to 15:20: "direction skill" for all 5 strikes.

  With A = 0.50 everywhere (no validated skill at any hold), every cell is "direction skill".
- **The "strike" labels are also artefacts.** They appear at ITM2 60 / 120 / to 15:20 and OTM2 120 / to 15:20.
  - They come from comparing D2 ±2 rows with the biased D1 ±1 / ATM rows: two datasets and two regimes.
  - Within D2, p* at 60 m is 0.545–0.550 across all five strikes. No strike change helps.

### F4. D1 against D2 (check 4, owner item 3)
**ATM random, 1 lot, ₹ / unit**

| Hold | D1 full support (biased) | D1 all entries (unbiased) | D2 1 lot (14 days) | D2 5 lots (11 days) | AZ / AX random (76 days, May–Aug) |
|---|---|---|---|---|---|
| 20 m | −1.21 | −1.51 [−1.65, −1.36] | −1.97 [−2.28, −1.60] | −1.35 [−1.65, −0.98] | AX −1.39 |
| 60 m | −0.78 | −1.45 [−1.88, −0.96] | −2.68 [−3.73, −1.39] | −2.17 [−3.34, −0.72] | AZ −1.48 |
| 120 m | −0.22 | −1.41 [−2.37, −0.37] | −5.53 [−7.42, −3.36] | −4.80 [−6.79, −2.49] | AZ −1.28 |
| to 15:20 | −0.66 | −3.19 [−5.61, −0.54] | −8.31 [−12.87, −3.99] | −6.35 [−10.28, −2.04] | — |

(D2 intervals: the ATM random-row CIs in `report.json`.)

The gap between D1 full support and D2 at 60 m is −1.90. It splits into three parts:
- **Look-ahead: ≈ 0.67.** This is full support against all entries.
- **Regime: ≈ 1.2.**
  - D2's mid-to-mid gross is −1.13 at 60 m, against ≈ +0.03 for unbiased D1.
  - CE −5.27 / PE −0.09: Nov–Dec had a falling drift, and theta beat gamma. D2's intercept *a* is −3.35 against
    −2.50 in D1.
  - The D2 time buckets swing from −0.03 to −3.54.
- **Costs: ≈ 0.07.** D2 at 1 lot pays 0.40 spread + 1.14 charges against D1's 0.39 + 1.09.
- **Lots are not the cause.** On D2, 5 lots are *better* than 1 lot by about ₹0.5 a unit, because brokerage is fixed
  per order. The summary puts D1's 1-lot number next to D2's 5-lot number, which suggests the opposite. That is a
  presentation error.

**Which to trust:**
- For "what does a no-skill buyer pay": D1 all entries. It covers 141 days and 7 months, agrees with AZ and AX within
  ≈ ₹0.1–0.2, and its D2 check uses real quotes and the D2 spread table.
- D2 shows that a recent 14-day regime can be far worse. It is one regime, not the average.
- **Never use D1 full support at holds of 10 min or more.**

**Statistical reliability of D2 (owner item 3).**
- 95 % CI widths of D2 random net at 1 lot:
  - 2 m: 0.18–0.22
  - 20 m: 0.68–0.74
  - 60 m: 2.28–2.44
  - 120 m: 3.9–4.1
  - to 15:20: 8.2–8.9
- With only 14 day clusters, percentile bootstrap intervals are too narrow; true coverage is below 95 % (**UNVERIFIED
  by how much**).
- The SE of a D2 level at 60 m is ≈ 0.6. Telling D2 (−2.68) from unbiased D1 (−1.45) is only ≈ 2 SE.
- **Strike comparisons within D2** are paired: same entries and same days. Their level differences (≈ ₹0.1–0.3) are
  mostly the cost schedule. The paired-difference intervals were not stored, so their precision is **UNVERIFIED**.
- **ITM2 / OTM2 against ±1 / ATM across datasets is not interpretable.**
- **The 5-lot column** is the charge arithmetic: ₹1.07 → ₹0.48 a unit at a premium of ₹143.7 (my `costs.py` check).
  The book walk adds ≈ 0, since depth never ran short. It is reliable as arithmetic, but it covers 11 days, not 14.

### F5. Any positive net? (check 5)
- **None.** I scanned every cell, row (CE / PE / random) and net measure (net1, net2, net5, worse fill) on D1 and D2.
  No lower 95 % bound is above zero. The pre-entry-range rows also have none.
- Only D1 full-support random **gross** has CIs above zero (2 m and 20–60 m), and that is the look-ahead (F2).
- A3's fact (4) is **CONFIRMED**: all 40 D2 random cells have net < 0, and the maximum upper CI is −0.8999.

### F6. Sanity checks: Black-Scholes, theta and p* (check 6)
- **Cost arithmetic** (`costs.py`, 2026-12-16):
  - charges at 1 lot are ₹0.96 (premium 100), ₹1.065 (143.7) and ₹1.13 (170);
  - the measured ATM charges of ₹1.09 imply an average premium of ≈ ₹135, which is consistent.
- **Spread + charges:** 1.48 measured against my F2 estimate of 1.465.
- **Theta.**
  - Black-Scholes ATM at 4 trading days, IV 11 %: −0.96 (20 m), −2.90 (60 m), −5.87 (120 m). These are my F2 figures.
  - Measured *a*: D1 −0.82, −2.50, −5.27; D2 −1.38, −3.35, −7.00.
  - D1's *a* is ≈ 0.65 × the per-entry Black-76 cross-check, and D2's is ≈ 0.83–1.03 ×.
  - The cross-check uses a trading-time clock. Part of real decay happens overnight, so a trading-time Θ overstates
    intraday decay. D1's full-support selection (IV firming on big-range days) also lowers *a*.
  - The sign and magnitude are plausible. The D1 *a* is itself from the biased subset.
- **Convexity.** ½Γ for ATM at 4 days ≈ 0.00055. D2 *c* = 0.0005–0.00065 (consistent). D1 *c* = 0.0008 (inflated by
  the same selection).
- **p* identity.** p* = −W / (R − W) = 0.5 − net_random / (R − W). This holds exactly in the report: ATM 60 m gives
  0.5165 both ways, and (R + W) / 2 equals the random net.
- **Against my F2.**
  - 5 m: 0.604 / 0.599 (D1 / D2) against 0.588. My cycle-1 recorder value was 0.596.
  - 20 m: 0.545 (biased) / ≈ 0.556 (unbiased) / 0.563 (D2) against 0.544.
  - 60 m: ≈ 0.531 unbiased against 0.525.
  - 120 m: ≈ 0.520 unbiased against 0.518.
  - **The unbiased measurements match the illustration within about 1 accuracy point.**
- **Hurdle check.** ATM 20 m: 0.00078u² + 0.499u − 2.296 = 0 gives u = 4.57, against the reported 4.568.

### F7. Consistency of timestamps, pricing, spreads and execution (owner item 4)
- **Timestamps.**
  - D1 Breeze bars are naive IST exchange-second labels (`2026-11-20 09:15:00`).
  - D2 `ts` is naive IST, derived from the PC receive clock. On 2026-12-04 the first IDX row reads ts 09:15:00 with
    `exch_ts_ms` = 09:15:02 IST, so the PC clock runs ≈ 1.5–3 s behind the exchange.
  - Within D2, index and options share one clock, so they are consistent.
  - Between D1 and D2 there is a 2–3 s offset. It cannot bias the mean of random entries at holds of 2 min or more,
    and moves the 15:20 exit by 2–3 s.
  - No UTC mixing was found: a UTC-naive `ts` would have produced no seconds at all, whereas D2 has 12–22 k index
    seconds a day.
- **Pricing.**
  - D1 uses the Breeze **last-trade close** as the mid. This adds bid-ask bounce noise but no mean bias for random
    entries.
  - D1 "spot" is the synthetic forward. D2 uses the index, so D2's b ≈ 0.52–0.54 (spot-ATM is slightly ITM to the
    forward) against D1's b = 0.50. This is immaterial to net.
- **Spreads.**
  - D1 applies the **Nov–Dec** recorder half-spread table to May–Dec days. May–Oct spreads were not measured on
    real quotes, so their level is **UNVERIFIED**.
  - A2's half-spread table matches within ₹0.005.
- **Charges.** Both datasets use `costs.charges_per_unit(…, '2026-12-16')` with STT 0.15 %.
- **Execution.** D2 uses the real ask in and bid out, walking the book. D1 uses close ± half-spread with a sell floor of
  0.05. Neither has latency beyond the 1 s entry delay.
- **Older studies.** AX and AZ (10 Dec) were priced before the 14 Dec STT fix. Their STT basis is **UNVERIFIED**; the
  difference is ≈ ₹0.07 a unit.

### F8. Reconciliation with the failed long-hold experiments (owner item 2)
- **AX** (2–20 m, 76 days, May–Aug): random −1.28 to −1.39. STRUCT-L1 D1 all-entries ATM: −1.45 to −1.51. The
  difference of ≈ ₹0.15 is cost assumptions:
  - AX used a ±₹0.15 half-spread; STRUCT-L1 uses 0.18–0.22;
  - AX used the older STT.
- **AZ** (30–120 m): random −1.48 / −1.48 / −1.28 (30 / 60 / 120). STRUCT-L1 all entries: −1.50 / −1.45 / −1.41.
  **Agreement within ₹0.13.**
- **The only "different-looking" numbers are the D1 full-support rows** (−1.10 / −0.78 / −0.22). They differ because of
  the look-ahead, not because long holds behave differently.
- **AK, BL, BN, BO** are signal tests or day-plus holds, outside the intraday grid. They are consistent with STRUCT-L1's
  to-15:20 row: unbiased net −3.19, D2 −8.31, with gross turning negative as theta accumulates.
  - BN month turn: −₹838 / lot ≈ −₹12.9 / unit.
  - BO pre-holiday: −₹2,280 / lot ≈ −₹35 / unit.
  - Overnight gaps add to the loss.
- **Nothing in STRUCT-L1 contradicts any recorded failure.**

## 3. The three tables the owner asked for (₹ per unit, net after all costs)

### (a) Random-entry baseline (STRUCT-L1; development data; no signal)
| Hold | ATM D1 all entries, n = 54,586, 140 days, May–Dec 2026, dev [95 % CI] | ATM D2 real quotes, 1 lot, n ≈ 4,950, 14 days Nov–Dec, dev [CI] | ATM D2, 5 lots, 11 days |
|---|---|---|---|
| 2 m | −1.45 [−1.48, −1.42] | −1.57 [−1.66, −1.48] | −1.02 [−1.13, −0.90] |
| 5 m | −1.47 [−1.51, −1.42] | −1.60 [−1.69, −1.48] | −1.05 [−1.16, −0.90] |
| 10 m | −1.49 [−1.56, −1.42] | −1.73 [−1.89, −1.55] | −1.15 [−1.32, −0.96] |
| 20 m | −1.51 [−1.65, −1.36] | −1.97 [−2.28, −1.60] | −1.35 [−1.65, −0.98] |
| 30 m | −1.50 [−1.72, −1.27] | −2.14 [−2.68, −1.50] | −1.53 [−2.14, −0.85] |
| 60 m | −1.45 [−1.88, −0.96] | −2.68 [−3.73, −1.39] | −2.17 [−3.34, −0.72] |
| 120 m | −1.41 [−2.37, −0.37] | −5.53 [−7.42, −3.36] | −4.80 [−6.79, −2.49] |
| to 15:20 | −3.19 [−5.61, −0.54] | −8.31 [−12.87, −3.99] | −6.35 [−10.28, −2.04] |

- ITM1 and OTM1 differ from ATM by roughly the cost difference: about −0.15 and +0.11 at 1 lot.

### (b) Existing model-generated signals (project records only; no new runs)
| Signal | Hold | Net ₹ / unit | n | CI / note | Source | Dev or untouched |
|---|---|---|---|---|---|---|
| AJ state (AJ-T reference) | 15 m | +0.76 | 217 non-expiry trades | Lower CI < 0; −0.52 without the best 5 days; the hold was chosen after 5 looks | `2026-12-16_A4_cycle2_ajt_review.md:97`; registry row AJ-T | **Dev**, the same Breeze bench as D1 |
| AJ (as registered) | 45-min path | −0.74 | — | FAIL (0.5 % point −0.46) | EXPERIMENT_REGISTRY AJ | Dev |
| HP-15 Step 0 | 15 m | +0.17 | 103 | FAIL G1 / G3 / G4. Halves −2.04 / +1.25; −0.13 with worse fill; paired bench −0.66 | `data/research_hp15_step0/report.json` | **Dev** |
| Part AX premium model M1 | 2 / 5 / 10 / 15 / 20 m | −1.29 / −1.23 / −1.49 / −1.52 / −1.62 | 847 / 4,555 / 8,715 / 10,162 / 10,597 | NO_GO; edge vs random −0.16 to −0.34 at 2, 10–20 m | `premium_dev_result.json` | Dev, walk-forward Jul + Aug; pre-STT-fix charges |
| Part AZ M1 | 30 / 60 / 90 / 120 m | −1.31 / −1.17 / −1.67 / −2.03 | 8,242 / 8,852 / 9,086 / 9,166 | NO_GO; 1 % bound −2.8 to −7.1 | `long_hold_dev.json` | Dev, walk-forward; pre-STT-fix charges |
| P1 practice alerts | various | ≈ −0.25 (−₹889 total at dated STT ÷ 54 trades ÷ 65 units; assumes 1 lot, **UNVERIFIED**) | 54 | Restated 16 Dec (A5) | `docs/MODEL_PERFORMANCE.md:54` | **Forward paper (untouched)**, NOT VALIDATED |
| P2 day-memory practice | various | ≈ −1.96 (−₹1,911 ÷ 15 ÷ 65; 1 lot assumed, **UNVERIFIED**) | 15 | Switched off 15 Dec | `docs/MODEL_PERFORMANCE.md:55` | Forward paper |
| AE frozen LightGBM (pipeline, dated charges) | AE's own | −5.55 [−6.65, −5.22] | 33 | Clean accuracy 0.385 (418 rows) | `data/lgb_shadow/running.json`, `data/ae_money/running.json` | **Forward, untouched**, 3 sessions |
| BE (AE-money) | AE's own | −5.22 | 25 | 1 counted session | `data/ae_money/running.json` | Forward, untouched |
| AH day memory | AH's own | −0.81 [−2.36, +0.44] | 23 | Edge vs always-follow +0.53; 3 sessions | `data/day_memory/running.json` | Forward, untouched |
| AS | — | not a direction signal (size only); no net P&L | — | PASS for size only | Registry AS | Dev + validation |

**Reading.**
- Every *untouched* figure is negative.
- The only positive figures (AJ +0.76, HP-15 +0.17) are development numbers with forking paths. Their lower CIs are
  below 0, and HP-15 failed its own gate.
- None is a validated edge.

### (c) Direction-conditioned ATM: a hindsight ceiling, not a signal
- R = the net of the side that agreed with the realised index move; W = the net of the other side.
- net(p) = p·R + (1 − p)·W. This assumes accuracy is the same for big and small moves. A real signal usually does
  worse than this, because its hits cluster on small moves.
- "Unbiased D1": R and W rebuilt from the all-entries net and the full-support R − W, which over-states R − W. So these
  rows are **optimistic**, and p* is a lower bound.

| Hold | Source | R (ceiling, p = 1) | W | p* | net @0.50 | @0.52 | @0.55 | @0.60 |
|---|---|---|---|---|---|---|---|---|
| 2 m | D1 unbiased | +2.91 | −5.81 | 0.666 | −1.45 | −1.28 | −1.02 | −0.58 |
| 2 m | D2 1 lot | +3.41 | −6.55 | 0.658 | −1.57 | −1.37 | −1.07 | −0.58 |
| 5 m | D1 unbiased | +5.40 | −8.33 | 0.607 | −1.47 | −1.19 | −0.78 | −0.09 |
| 5 m | D2 1 lot | +6.48 | −9.68 | 0.599 | −1.60 | −1.28 | −0.79 | +0.01 |
| 10 m | D1 unbiased | +8.15 | −11.13 | 0.577 | −1.49 | −1.11 | −0.53 | +0.44 |
| 10 m | D2 1 lot | +9.58 | −13.05 | 0.577 | −1.73 | −1.28 | −0.60 | +0.53 |
| 20 m | D1 unbiased | +12.03 | −15.04 | 0.556 | −1.51 | −0.97 | −0.16 | +1.20 |
| 20 m | D2 1 lot | +13.62 | −17.55 | 0.563 | −1.97 | −1.34 | −0.41 | +1.15 |
| 30 m | D1 unbiased | +14.96 | −17.96 | 0.546 | −1.50 | −0.84 | +0.14 | +1.79 |
| 30 m | D2 1 lot | +17.40 | −21.68 | 0.555 | −2.14 | −1.36 | −0.19 | +1.76 |
| 60 m | D1 unbiased | +22.20 | −25.10 | 0.531 | −1.45 | −0.50 | +0.92 | +3.28 |
| 60 m | D2 1 lot | +25.38 | −30.73 | 0.548 | −2.67 | −1.55 | +0.13 | +2.94 |
| 120 m | D1 unbiased | +34.05 | −36.87 | 0.520 | −1.41 | +0.01 | +2.13 | +5.68 |
| 120 m | D2 1 lot | +26.31 | −37.36 | 0.587 | −5.53 | −4.25 | −2.34 | +0.84 |
| to 15:20 | D1 unbiased | +50.28 | −56.65 | 0.530 | −3.19 | −1.05 | +2.16 | +7.51 |
| to 15:20 | D2 1 lot | +29.82 | −46.45 | 0.609 | −8.31 | −6.79 | −4.50 | −0.69 |

- D2 at 5 lots lowers p* by 0.5–5 points at ≤ 60 m (for example 0.607 at 2 m and 0.543 at 60 m), over 11 days.
- **Reading.**
  - A buyer pays at 1 lot only with a premium-direction accuracy of about 0.55 or more at 30–60 m, or 0.58–0.60 at
    5–10 m, sustained across regimes.
  - The best accuracy this project has measured on the premium is 0.51–0.52 (dev, ≤ 20 m). At ≥ 30 m it is ≈ 0.50 or
    below (AZ).
  - The forward models are far below 0.50: AE has a clean accuracy of 0.385.
  - The gap between the ceiling (R) and the measured skill is the whole problem.

## 4. Verdict table
| # | Claim | Verdict | Evidence |
|---|---|---|---|
| V1 | Code implements §7.1 / §4.1 (grid, timing, seed, costs, spreads, worse fill, book walk, bootstrap) | **CONFIRMED** with minor disclosed deviations (D2 outage drops beyond the standby gap; 2 D1 entries dropped at 120 m; 5-lot column on 11 of 14 days) | F1 |
| V2 | The day-list and crash fixes are legitimate, and the rerun is not a forking path | **CONFIRMED** | F1 |
| V3 | D1 ITM1 / ATM / OTM1 rows are free of look-ahead | **REFUTED**: biased +0.12 (10 m) to +2.53 (to 15:20) | F2 |
| V4 | "none (p* 1 lot already below accuracy)" at ≥ 60 m for ±1 / ATM | **REFUTED**: the 0.52 is unmeasured (AZ: no skill), and p* comes from biased rows. Correct label: **direction skill** | F3 |
| V5 | "strike" labels at ITM2 / OTM2 long holds | **REFUTED**: a cross-dataset artefact; within D2 the strikes are equal | F3 |
| V6 | "costs" labels at 2–20 m | **CONFIRMED under the frozen A = 0.52**. With no validated skill (A = 0.50), direction skill binds and costs are second | F3 |
| V7 | Any cell shows positive net expectancy | **REFUTED**: no net CI is above 0 anywhere | F5 |
| V8 | D2 and D1 disagree because of lots | **REFUTED**: 5 lots help by ≈ ₹0.5. The gap is look-ahead (≈ 0.67) plus regime (≈ 1.2) | F4 |
| V9 | STRUCT-L1 contradicts AZ / AX / AK / BL / BN / BO | **REFUTED**: unbiased numbers agree with AZ / AX within ₹0.15 | F8 |
| V10 | Theta *a*, c, H and p* are consistent with Black-Scholes and my F2 | **CONFIRMED** within ≈ 1 accuracy point (unbiased rows) | F6 |
| V11 | A3 facts (1)–(5) | **CONFIRMED** (all five) | F2, F3, F5 |
| V12 | D1 spreads (Nov–Dec table) represent May–Oct | **UNVERIFIED** | F7 |
| V13 | D2 CIs have nominal 95 % coverage with 14 clusters | **UNVERIFIED** (probably too narrow) | F4 |
| V14 | P1 / P2 per-unit restatements | **UNVERIFIED** (lot count assumed 1) | §3(b) |

## 5. Corrected binding-constraint statement (strike × hold)
Primary sources: D2 for every strike (real quotes). D1 all-entries / pre-range is the long-run check. The accuracy
reference is 0.52 at ≤ 20 m (frozen, development-only, generous) and 0.50 at ≥ 30 m (AZ: no skill).

| Hold | ITM2 | ITM1 | ATM | OTM1 | OTM2 |
|---|---|---|---|---|---|
| 2–20 m | costs, then direction skill* | costs, then direction skill* | costs, then direction skill* | costs, then direction skill* | costs, then direction skill* |
| 30 m | direction skill | direction skill | direction skill | direction skill | direction skill |
| 60 m | direction skill | direction skill | direction skill | direction skill | direction skill |
| 120 m | direction skill | direction skill | direction skill | direction skill | direction skill |
| to 15:20 | direction skill (+ theta) | direction skill (+ theta) | direction skill (+ theta) | direction skill (+ theta) | direction skill (+ theta) |

\* "Costs" is the label only because a development-only 0.52 is assumed. With zero costs, a 0.52 signal would just
clear the bar. No such tradable signal exists, so in substance **direction skill binds everywhere**.

**Structural default strike (protocol use b): ATM.**
- p* differs by ≤ 0.016 across strikes at 2–60 m on D2.
- OTM1 is ≈ ₹0.1 cheaper per unit, which is not material.
- No strike lowers the hurdle.

**Required corrections to the owner-facing table:**
1. Replace the "binding" column with §5.
2. Mark every D1 full-support row at ≥ 10 m as **BIASED (look-ahead)**:
   - show ATM all-entries and ±1 pre-range values in its place;
   - remove any reading of "gross > 0".
3. Show D2 1-lot net beside D2 5-lot net, and state that the 5-lot column covers 11 days.
4. Mark the ≥ 30 m accuracy reference "unmeasured; AZ shows ≈ 0.50".
5. Add the line: "Random entries measure cost, not signal potential. See tables (b) and (c)."
6. Layer 2 admission (protocol use a) is **unchanged**: no signal enters (R3 holds; no α is spent).

## 6. Limitations
- I did not recompute ±1 / ATM p* on all entries. The "unbiased D1" p* and R/W values are built from stored nets and
  the full-support R − W, so they are optimistic lower bounds on p*.
- An exact all-entries p* would need a new pass over D1. I did not run one: single-run rule.
- Even the pre-range diagnostic may lean toward volatile days (volatility clustering). It has no look-ahead.
- D2 is 14 days in one regime (late Nov – Dec, falling CE). Its bootstrap CIs with 14 clusters probably under-cover.
- The AZ "win" figure is the share of trades with net > 0, not premium-direction accuracy. My inference "≈ 0.50 or
  less" rests on M1's win rate not exceeding RANDOM's on the same rows, plus negative edges at 90–120 m.
- (b) mixes charge bases: AX / AZ were priced before the STT fix. P1 / P2 per-unit values assume 1 lot.
- The PC-clock lag (≈ 1.5–3 s) was read from one file header row only.
- I committed nothing. The coordinator should commit this file with the cycle's records.
