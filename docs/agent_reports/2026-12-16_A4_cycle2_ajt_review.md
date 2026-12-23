# A4 — Red-team review of A1's draft pre-registration "AJ-T" (cycle 2, 16 Dec 2026)

Author: Agent 4 (independent red-team validator). Written 10:55–11:20 IST, 16 Dec 2026 (shell `date`), during market
hours. Reading and reasoning only. Two tiny scripts ran on A1's 1.6 MB scratch CSV and on folder *names*, under
`nice -n 10`, a few seconds each. No protected file was opened. No project file was edited. No process was touched.

## 1. Summary

**Verdict: ACCEPT WITH CHANGES.** AJ-T can be a fair test only after eight changes (C1–C8). Without them I reject it.

1. **This is a rescue, not a fair re-test.** The 15-minute exit and the "no stop" rule were chosen after 5 horizons
   were tried on the very 132 days where AJ failed. Fresh data keeps the type-I error of a single run honest, but the
   expected effect must be shrunk. The data window must also be spent sparingly. So the bar goes up: a one-sided
   **2.5 %** day-bootstrap, not 5 %.
2. **A1's development number does not match A1's own day set.** A1 quotes +₹1.46 a unit, but the draft excludes expiry
   days. On the development data, the matching days (Tuesdays, next-week contract) were the best bucket. Without them
   the mean is **+₹0.76** (217 trades). The mean is also **−₹0.52 without the best 5 days**.
3. **The validation days differ in DTE.** In 2024–25 the expiry was on Thursday, so 3 of the 4 non-expiry weekdays
   are 1–3 DTE. In development, the 55 trades at 1–3 DTE averaged **≈ −₹0.23**.
4. **There is a selection bias in the data.** The downloader fetches only strikes from round(day low) to round(day high).
   The docstring promises ±1 strike, but the code has none. An UP call at the day's eventual top can find its ATM
   strike missing, and A1's script then drops the trade silently. Losing trades are removed, a mild look-ahead.
   Fix C4.
5. **Costs.** Judge at today's charges (STT 0.15 %, run-date `costs.py`, q = 65). Use a ±₹0.20 half-spread, the more
   conservative of the two open spread measurements.
6. **Power is low.** My estimate of the pass chance is ≈ 5–10 %, below A1's 10–15 %. The owner should approve knowing
   that a FAIL is the likely outcome and that it closes AJ for good.

## 2. Findings with evidence

### F1. Forking paths: what was chosen after looking (question 1)
- **Chosen on the same days that failed AJ** (SCALP_RESEARCH.md:2703–2737):
  - the horizon, 15 min out of 2 / 5 / 10 / 15 / 20 (A1 §4 table);
  - no stop;
  - spacing equal to the horizon;
  - the expiry-day exclusion.
  At 20 min the mean was higher (+1.63), so 15 was picked for its tighter bound (−0.91 against −1.23). That is still
  a choice made on the outcomes.
- **Not re-tuned:** ER ≥ 0.40, |net| ≥ 40 and the 45-minute window are AJ's own pre-registered constants (2669–2680).
  That is the strongest point in the draft's favour.
- **Prior evidence is against it.**
  - AK (a related multi-hour trend mechanism) failed validation: the halves were −17.33 / +19.81, and the index hit
    was 0.498 on fresh days against 0.573 in development (2848–2893).
  - In P5 (A1 §2.1), trend and calendar effects switch sign between periods.
- **What this means for the bar.**
  - One fixed rule run once on unseen days keeps the nominal false-PASS rate, so the forking paths do not inflate α
    on the validation itself.
  - They do inflate the expected effect (winner's curse), and this is a rescue. So: a one-sided **2.5 %** bound (not
    5 %), no other horizon ever computed on the window, and an explicit ban on later re-cuts (C8).
- **A1's draft is wrong on one point.** It says the 2.5 % level applies only "if it shares the window with BC-2". BC-2
  never uses 2024–25: SCALP_RESEARCH.md:4819 says "BC-2 still uses only the 174 extension days". The condition is moot.
  The 2.5 % level is needed on its own merits.

### F2. Fragility and the right development reference
Command: `PYTHONPATH=… nice -n 10 python …\agents\A4\ajt_dev_stats.py …\agents\A1\aj_rows.csv` and `edge_strike.py`.
These are A1's 15-minute AJ rows; allowed data only.

**Overall**
- 269 trades on 109 days.
- Mean +1.456, SD 20.27. Cluster SE 1.219, design effect (DE) 0.97.
- Trades per day: 1 → 32 days, 2 → 34, 3 → 20, 4 → 12, ≥ 5 → 11.

**Without the best k days (and the worst k)**

| k | Mean without best k | Mean without worst k |
|---|---|---|
| 1 | +0.80 | +1.71 |
| 3 | +0.03 | +2.11 |
| 5 | −0.52 | +2.47 |
| 10 | −1.69 | +3.38 |

**By quarter**

| Quarter | Mean | Trades |
|---|---|---|
| 2026 Q2 | +0.85 | 63 |
| 2026 Q3 | +2.70 | 120 |
| 2026 Q4 | +0.17 | 86 |

**By contract DTE** (calendar days, taken from file names)

| DTE | Trades | Mean |
|---|---|---|
| 1 | 44 | −2.48 |
| 3 | 11 | +8.78 |
| 4 | 53 | +3.26 |
| 5 | 55 | −0.86 |
| 6 | 60 | +1.34 |
| 7 | 41 | +5.61 |
| 8 | 5 | −6.33 |

Grouped:
- 1–3 DTE: 55 trades, ≈ −0.23 (UP −0.49, DOWN +0.27).
- 4–6 DTE: 168 trades, ≈ +1.22.
- 7–8 DTE: 46 trades, ≈ +4.31.

**Excluding Tuesdays (2026 expiry days, traded with the next-week contract): 217 trades, mean +0.76.** A1's draft
excludes expiry days, so its development reference should be +0.76, not +1.46.

**The validation DTE mix is unlike development.**
- 2024–25, Thursday expiry: Fri 6 DTE, Mon 3, Tue 2, Wed 1, Thu next week 7.
- 2026, Tuesday expiry: Mon 1, Tue next week 7, Wed 6, Thu 5, Fri 4.

Three of the four 2024–25 non-expiry weekdays fall in the bucket where development is ≈ 0.

### F3. Reproducibility and look-ahead (question 2)

**Causal, checked in the code:**
- `history_bench.bar_series` places each 1-s bar's close one second later (`history_bench.py:57–66`).
- F(s) uses only bars that are complete by s (`synthetic_forward`, 69–80).
- The state uses F(s − 60k), k = 0…45. Entry is c[s + 1], the close of the bar of second s, so the trade is entered
  one second after the decision. Exit is c[s + 1 + 900].
- K = 50·round(F(s) / 50) is known at s.
- No future information enters the signal.

**Defects that must be fixed before a validation run:**

| # | Defect | Effect |
|---|---|---|
| L1 | **Strike-set survivorship.** `breeze_history._day_plan` downloads only k_lo = round(day low / 50)·50 … k_hi = round(day high / 50)·50 (`breeze_history.py:209–213`). The docstring at 183 says "± 1 strike", but the code has no margin. F sits above spot by the carry (up to ≈ 30 points at 6–7 DTE), so at the day's eventual high K can be k_hi + 50 and not on disk. A1's script then does `continue` (`aj_time_exit_desc.py:33–35`): the losing UP call at the top is dropped, and a later row can enter. | Removes losers. On development, 48 of 129 UP trades already sit at the folder's top strike, so the boundary is hit often. The size of the bias is **UNVERIFIED** (it needs F; not run during market hours). |
| L2 | **Exit-availability filter.** The script skips a trade if c[j] or p[j] is not finite (line 37), and requires the *other* side too. Whether a trade exists depends on data after entry. | Small; must not exist in the validation code. |
| L3 | **Stale entry.** `bar_series` forward-fills up to 10 s, and zero-volume bars are not filtered (Part BP used "volume > 0", SCALP_RESEARCH.md:5014–5015). In a drift, a stale ask understates the price of a trend-side entry. | Small for liquid ATM weeklies; report it. |
| L4 | **Day eligibility.** AJ counted days with Part Z "labelled share ≥ 0.75". Labels are built from future windows. | Use a coverage rule on F only. |
| L5 | **Costs depend on the day.** `charges_per_unit(ent, ex, d)` uses the trade date, which gives 0.0625 % / 0.10 % STT on 2024–25 days. | The date must be fixed explicitly to the run date. |

The spacing, the decision grid and K selection otherwise reproduce exactly. A1's h = 2 sanity check found 509 trades,
against AJ's 507.

### F4. The validation data (question 3)

**Contamination.**
- No Part has used the 1-s option files of the non-expiry 2024–25 days.
- `data/breeze_1s` has **47** folders before 2025-06-01. They are exactly the expiry Thursdays, each holding only
  `IDX_1m.csv.gz` (listing: 47 × 1 file). Part BP loaded these 1-min index files (SCALP_RESEARCH.md:5006).
- Part BM read the next-week ATM CE/PE at 15:00–15:25 on those 47 days from `data/breeze_bm` (4836–4840; folder
  names listed). Its result is known: the index turned back after 15:00 on 34 of 47 days.
- Daily 2024–25 data (`option_eod`) was used by BJ, BN and BO, so the period's daily drift is known. AJ is symmetric
  UP/DOWN, so that knowledge does not favour it.
- **Correction to DATA_ACCESS_RULES.md:** the 2024–25 history days are not entirely "never opened". The 47
  expiry-day IDX_1m files were read by BP.

**Should expiry days be in the primary set?** Yes, I recommend including them (with the next-weekly contract, as
`pick_expiry(..., "skip0")` and the development days did). Reasons:
- Development included the analogous Tuesdays.
- The only prior knowledge about those days (turn-back after 15:00) works *against* a trend rule, so including them is
  conservative.
- They add about 25 % more trades.
- AJ-T's fixed rule cannot have been tuned on them.

Report expiry against non-expiry days separately, as description.

**Comparability.**
- The contract: nearest weekly, next weekly on expiry day; strikes every 50; expiries from the bhavcopy table
  (`breeze_history.py:187–188`). This is the same rule.
- The expiry weekday is Thursday all through 8 Jul 2024 – 30 May 2025, so the DTE mix differs (F2).
- The lot changed from 25 to 75 in that period. That does not matter when results are measured per 65 units.

**Costs.**
- The verdict is judged at **today's** charges: STT 0.15 %, `costs.py` called with the run date, q = 65, one lot.
- The dated STT (0.0625 % before 1 Oct 2024, then 0.10 %) flatters the result by ≈ ₹0.07–0.12 a unit at ₹134. The
  question is whether the rule pays now.
- The dated-cost result is reported as description only.

**Power.** Per-trade effective SD ≈ ₹20 (development, DE ≈ 1).

| Trades | P(pass the bound) if the true mean is +1.46 | +1.00 | +0.73 | +0.50 |
|---|---|---|---|---|
| 300 | 0.24 (5 %: 0.35) | 0.14 | 0.09 | 0.06 |
| 400 | 0.31 (5 %: 0.43) | 0.17 | 0.11 | 0.07 |

- Values are for the one-sided 2.5 % bound alone. The stability checks cut them further.
- Expected trades: ≈ 2.04 a day (269 / 132). That is ≈ 450 trades on about 222 days with expiry days included, or
  ≈ 357 without them.
- A realistic true effect is ≈ ₹0.5–0.8, after shrinkage and the DTE mix, so power is about 10 %. **Overall pass
  chance ≈ 5–10 %.**

### F5. The pass criteria in the draft
- **"≥ 2/3 of calendar months > 0" (11 months, about 40 trades each, SE ≈ ₹3) mostly measures noise.** Replace it
  with **≥ 3 of 4 calendar quarters**.
- **"5 % one-sided": raise it to 2.5 %** (F1).
- **The worse-fill check stays.** Its base becomes the ±₹0.20 half-spread (open item 11 in AGENT_REVIEWS: A2 measured
  ₹0.40, A4 ₹0.30). The worse case is ±₹0.35.
- **"Without the 3 best days" stays.** It targets exactly F2's fragility.

## 3. Verdict table

| Claim (A1) | Verdict | Evidence |
|---|---|---|
| AJ's state is reproduced (509 vs 507) | CONFIRMED (script logic) | F3 |
| The signal uses only past data; entry at +1 s | CONFIRMED | `history_bench.py:57–80`; F3 |
| Trades are free of data-availability selection | **REFUTED** (L1, L2); size UNVERIFIED | `breeze_history.py:183, 209–213`; `aj_time_exit_desc.py:33–37` |
| Development reference +1.46 for the draft's day set | **REFUTED**: +0.76 without expiry-day analogues | F2 |
| "Same as BC-2 window → 2.5 %" | **REFUTED** (BC-2 does not use 2024–25) | SCALP_RESEARCH.md:4819 |
| 2024–25 history days never opened | **PARTLY REFUTED** (47 expiry-day IDX_1m files read by BP; next-week ATM 15:00–15:25 read by BM from `breeze_bm`) | F4 |
| Pass odds 10–15 % | **Not supported**; A4 estimates 5–10 % | F4 power |
| Re-test only on unseen days respects AJ's closure text | CONFIRMED (2737 bans re-cuts "on these days") | SCALP_RESEARCH.md:2737 |

## 4. Recommendations (ranked)

| Rank | Action | Expected value | Cost | Risk |
|---|---|---|---|---|
| 1 | Commit AJ-T only in the corrected form (§7), and only if the owner accepts a pass chance of ≈ 5–10 % | Small chance of the first buy-side PASS; otherwise AJ is closed for good | About 1 h compute after the download; no money | Uses up the 2024–25 window for any trend/momentum hypothesis |
| 2 | Fix the downloader's strike margin (code to ±1 strike, as its docstring says) **before** the history phase downloads the days | Removes L1 at the source | A few lines (A5 / Project Owner); does not change any running test | None. Already-complete extension days stay as they are; AJ-T still applies C4 |
| 3 | Correct DATA_ACCESS_RULES: the 47 expiry-day folders hold BP-read IDX_1m files | Accurate records | Minutes | None |
| 4 | If the owner declines, write "AJ closed, nothing to add" in FAILED_EXPERIMENTS | Honest state | None | None |

## 5. Data read
- A1's scratch file `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A1\aj_rows.csv`.
  It is derived from the 132 allowed bench days, 2026-05-14 … 2026-11-23.
- File **names only** in `data/breeze_1s/<day>/` for the 109 development days with AJ trades (to get strikes and
  expiry), and for the 47 pre-2025-06 folders (one name each).
- Folder and file names in `data/breeze_bm/2024-07-11`.
- No file contents of any protected folder.
- Code: `history_bench.py:1–140`, `breeze_history.py:10–30, 180–245`, `option_backtest.py:74–80`, `costs.py`, A1's
  three scripts.
- Docs: TEAM_RULES, DATA_ACCESS_RULES, A1 research report, A3 models report, AGENT_REVIEWS, my cycle-1 report
  (grep), SCALP_RESEARCH.md Parts AJ, AK, BA, BC (follow-up), BL, BM, BP.
- My scripts: `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A4\ajt_dev_stats.py`,
  `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A4\edge_strike.py`.

## 6. Limitations
- **L1's size is UNVERIFIED.** Measuring it needs F for every ON row: about 132 pickle loads, which is not allowed in
  market hours.
- **DTE buckets are small and noisy** (55 trades at 1–3 DTE). They are a warning, not evidence.
- **DTE comes from file-name expiries.** Holiday shifts are already in the file names.
- **Power uses a normal approximation** with SD from in-sample trades.
- **2024–25 spreads are unknown.** The Breeze ±₹0.15 / ±₹0.20 proxy may be wrong in either direction.

## 7. Corrected pre-registration text (to commit before any 2024–25 1-s option file is opened)

**Part AJ-T — re-test of Part AJ's trend state with a 15-minute time exit, one run on the 2024–25 Breeze history days.**

- **Status.** A rescue of a failed idea, disclosed.
  - The exit (15 min, no stop, spacing 900 s) was chosen after 5 horizons were tried on the 132 AJ days (A1 report §4).
  - Development reference for this day set: +₹1.46 a unit over 269 trades. It is +0.76 without expiry-day analogues,
    and −0.52 without the best 5 days.
  - A1's pass estimate is 10–15 %; A4's is 5–10 %.
  - After a FAIL, the AJ family is closed on all data for good.
- **State.** Exactly AJ: decisions every 5 s, 10:00:00–15:00:00, on Part Z's grid. x = the Breeze synthetic forward F
  (`history_bench.synthetic_forward` of `bar_series`, unchanged). ON when ER ≥ 0.40 and |net| ≥ 40 points over the 46
  one-minute points x(i − 60k), k = 0…45, all finite. Direction = sign(net). FUT and IDX files are never read.
- **Trade.**
  - Buy the trend-side CE / PE at strike K = 50·round(F(i) / 50), contract `pick_expiry(day, table, "skip0")`.
  - **If K is not on disk, use the nearest available strike** (count and report these). A decision row is never
    dropped for a missing strike.
  - Entry at the bar close of second i placed at i + 1, plus a ₹0.20 half-spread. The trend side must have a finite
    price at i + 1 and a premium above ₹0.50. Otherwise no trade, and the next 5-s row is checked. This uses
    entry-time information only.
  - Exit at the trend-side price at entry + 900 s, minus ₹0.20, floored at ₹0.05.
  - **If that price is missing, use the last print before it**, or failing that the first print after it. **A trade is
    never dropped after entry.**
  - Next call ≥ 900 s after the previous decision. No stop, no target. The other side is needed only for the fade and
    random descriptions.
- **Costs.**
  - `ml_pipeline/costs.charges_per_unit(entry, exit, day=<run date>, q=65)` for every trade, which gives today's STT
    of 0.15 % and the then-current `costs.py` rates. Results are in ₹ per unit and per 65 units, one lot.
  - Dated charges are reported as description only.
- **Days.**
  - All weekday folders 2024-07-08 … 2025-05-30 with `_complete`, from the Part BA history phase. Expiry days are
    included and traded with the next weekly.
  - A day counts if F is finite on ≥ 75 % of the 09:15–15:30 grid seconds. This is a coverage rule only, with no Part
    Z labels.
  - Special sessions (Muhurat 1 Nov 2024, Saturday 1 Feb 2025) are excluded.
  - **Run only when ≥ 200 such days are counted.** Before the run, the day list and the SHA-256 of every input file are
    written to the report header.
- **PASS: all of the following, on the single run.**
  1. ≥ 300 trades. Otherwise TOO_FEW, which counts as a FAIL.
  2. Mean net per unit > 0.
  3. Day-cluster bootstrap (10,000 resamples of whole days, ratio estimator, seed 7): one-sided **2.5 %** point of
     the mean net > 0.
  4. Mean net > 0 in both date halves, and in **≥ 3 of 4** calendar quarters (2024 Q3 from 8 Jul, 2024 Q4, 2025 Q1,
     2025 Q2 to 30 May).
  5. Mean net > 0 at a ±₹0.35 half-spread (worse fills).
  6. Mean net > 0 without the 3 best days (by day total).

  Otherwise FAIL.
- **Reported, never a gate.**
  - Fade side; random (CE + PE) / 2 on the same rows.
  - UP vs DOWN; by month; DTE 1–3 vs 4–7; expiry vs non-expiry days; time buckets 10:00–11:30 / 11:30–13:30 /
    13:30–15:00.
  - Dated-cost net; the result at ±₹0.15.
  - Count and net of substituted-strike trades; share of entries whose price was forward-filled (stale).
  - **No other horizon, ER, net size, window or stop is computed on these days.**
- **After a FAIL.** AJ and AJ-T are closed for good. No subset (afternoon, DTE, expiry type, direction) may be promoted
  on any data. The code moves to `retired/`.
- **After a PASS.** Only a forward paper shadow on recorder sessions (real ask in, bid out), as a breakage check at 60
  trades: mean net > 0. A3 shows the forward test cannot confirm a small edge. Then the owner decides. Never a live
  order without the owner's yes.
- **Run integrity.**
  - Code and synthetic tests are committed first. The tests cover:
    - a future-perturbation test: data after i changes nothing at i;
    - strike substitution;
    - no drop after entry;
    - STT = 0.15 % at the run date.
  - The CLI refuses 09:00–15:45 on weekdays.
  - `assert not REPORT.exists()` runs before any data file is opened, and it refuses if the report exists.
  - SHA-256 fingerprints of `ml_pipeline/models/*` and `*/*` are taken before and after.
  - The commit hash goes into the report. One run only.
