# A3 cycle 3: build of the 0-DTE "Step 0" (descriptive), 16 Dec 2026, 11:18–11:30 IST (shell `date`)

## 1. Summary
- Built `ml_pipeline/research/zero_dte_step0/step0.py` (A1 cycle 2 §6) and `tests/test_zero_dte_step0.py`.
- **13 / 13 synthetic tests OK** (`Ran 13 tests in 17.312s … OK`). No real market data was loaded; the script has **not** been run.
- The script reads the expiring contract at the nearest ATM strike each second, with the same rule as `outcome_ledger.read_session`. A test checks this against `read_session`.
- It describes (a) implied vs realised volatility, (b) random-entry nets for the ATM CE and the ATM PE, and (c) the side chosen by A1's size rule plus a replay of the H0DTE-V draft. It gives no verdict.
- **Run after 15:45** from the project root:
  `PYTHONPATH="ml_env/Lib/site-packages;." nice -n 10 python -m ml_pipeline.research.zero_dte_step0.step0 2026-12-01 2026-12-08 2026-12-15`
  It writes `data/research_zero_dte_step0/report.json` and `summary.md`. A synthetic day the size of 2 M rows took 43 s with 195 MB peak memory (traced). Real days are about 3× larger, so expect a few minutes in total. **UNVERIFIED** on real files.

## 2. What the code does (evidence: the file itself; tests named below)
- **Loading.** It reads `data/flow_1s/<day>.csv.gz` in 400 k-row chunks, keeping only the `ts`, `token`, `kind`, `strike`, `expiry`, `ltp`, bid and ask columns.
  - It keeps IDX rows and CE/PE rows with expiry ≥ day. FUT, EQ and VIX rows are dropped while reading.
  - Expiry = the nearest expiry ≥ day. If that is not the day itself, the day is reported and skipped.
  - ATM strike = 50·round(index/50) at the decision second.
  - Tests: `test_expiring_contract_selected_on_expiry_day`, `test_nearest_atm_each_second`, `test_same_selection_as_outcome_ledger`, `test_non_expiry_day_picks_nearest_expiry`.
  - It uses `flow_1s` only. `flow_raw` exists for 15 Dec only and has a different format.
- **Gaps.** A value is carried forward only across ≤ 5 missing seconds. In a longer gap, nothing is filled: `outcome_ledger` fills the first 10 s, this script fills none.
  - Gaps of more than 5 s in the index are listed for each day.
  - Any window that touches a missing index second is excluded, with status `gap` or `no_index`.
  - Tests: `test_strict_ffill`, `test_standby_gap_detected_and_excluded` (simulated 14:15:00–14:44:59 standby).
- **Decisions.** Every 5 s from 09:20:00 to 14:59:55, 4,080 a day. This is the expectation over random entry times, not a random sample.
  - The windows overlap, so `se_naive` understates uncertainty. There are only 3 days.
- **(a) Implied vs realised volatility.**
  - Implied: a Black-76 straddle, undiscounted, with r = 0 intraday. The forward is F = K + CE mid − PE mid (put-call parity, no futures). Total volatility s is solved by bisection. Implied s.d. over h minutes = F·s·√(60h/T).
  - Two clocks for T:
    - `to_1530`: seconds to 15:30, as in the brief.
    - `settle_eff`: seconds to 15:00 + 600 s, the variance weight of the 15:00–15:30 settlement average.
  - Realised: the index change over 5, 10 and 20 min. RV/IV = √mean(ΔS²) / √mean(implied s.d.²), by half-hour, per day and pooled. A 10-s path measure and A1's 0.399 approximation are also reported.
  - Tests: `test_iv_on_known_price` (recovers s to 1e-8 relative), `test_iv_per_second_recovered_from_quotes` (within 1 %).
- **(b) Random entry.**
  - Buy at the ask 1 s after the decision. Sell at the bid of the same strike 2, 5, 10 or 20 min later.
  - Charges from `costs.charges_per_unit(ask, bid, day)` (STT 0.15 %), 65 units.
  - Worse fill: ask + 0.10 in, bid − 0.10 out, floor 0.05.
  - Gross (bid − ask) and mid change are reported separately.
  - Tests: `test_fill_ask_in_bid_out_dated_charges` (hand formula), `test_build_day_enters_one_second_after_decision`.
- **(c) Size rule.**
  - A1's side rule: the sign of index(t) − index(t − 300 s). The state is RV15/IV ≥ 1.30, with RV15 from 10-s changes over 900 s and IV on the `to_1530` clock.
  - Nets are given for: all times, state on, state off, 12:00–14:50, 12:00–14:50 with state on, and the opposite side.
  - Plus a sequential replay of the draft: hold 600 s, 600 s cool-down, strike from F. It reports the number of trades and missing quotes.
- **Guards.**
  - Days are refused unless they are in {2026-12-01, 2026-12-08, 2026-12-15}, and duplicates are refused.
  - The run is refused if `report.json` or `summary.md` exists, checked before any read, and the files are written with mode `x`.
  - The run is refused on weekdays 09:00–15:45.
  - Tests: `test_day_and_hour_guards`, `test_existing_report_refused_before_reading`, `test_single_run_end_to_end` (a second run raises).

## 3. Verdict table
| Claim | Status | Evidence |
|---|---|---|
| Contract selection = `read_session` (expiring contract, nearest expiry ≥ day) | CONFIRMED on synthetic data | `test_same_selection_as_outcome_ledger` |
| IV method recovers a known volatility | CONFIRMED (synthetic) | two IV tests |
| The standby gap is never bridged | CONFIRMED (synthetic) | gap test |
| Behaviour and run time on the real recorder files | UNVERIFIED | not run (market hours) |

## 4. Recommendations
1. Run the command above after 15:45, once, then have A4 read `report.json`. Cost: minutes. Risk: none (development data).
2. Read (a) first, using **both** clocks. A1's gate (RV/IV ≥ 1.1 in some half-hour) is listed under `gate_facts` as facts only, with no verdict.

## 5. Data read
None. The only data were synthetic files written in temporary folders and in the scratch folder `...\scratchpad\agents\A3c3\`. A CLI check of the refusals on the real day names was blocked by the permission classifier and was not run.

## 6. Limitations
- **Model.** Black-76 with uniform intraday variance, no skew and no jumps. On a 0-DTE contract the clock choice matters a lot near 15:00, which is why both clocks are reported.
- **Mid-quote IV.** The spread (≈ ₹0.13) is a noticeable share of a ₹20–50 straddle late in the day.
- **Index-ATM strike.** Strikes follow the index; F differs from S by only a few points at 0 DTE. The replay uses A1's F-based strike.
- **Sample.** 3 days with overlapping windows: description only, never evidence of an edge.
- **Gap rule.** The strict ≤ 5 s rule may drop seconds where a quote was simply unchanged for more than 5 s. The recorder writes a row only on change, so such drops show up as `no_entry` / `no_exit` counts in the report.
- **Side effect of (c).** Running (c) makes these 3 days H0DTE-V development days, which A1 already planned.
