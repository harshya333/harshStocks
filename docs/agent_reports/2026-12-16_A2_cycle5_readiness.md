# A2 cycle 5: readiness of the 2024–25 download, the two Step 0 scripts, and the spread reconciliation (16 Dec 2026)

Agent 2 (market data and microstructure). Work done 12:19–12:35 IST (shell `date`), market open: only listings, small
read-only DB queries, code reading and my own scratch files, all with `nice -n 10`. No 1-second data file was opened.
Scratch files: `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A2\` (`listing.txt`,
`q2.py`, `q3.py`, `q5.py`, `q7.py`, `recon.py`).

## 1. Summary
- **2024–25 history: 222 days planned, 47 folders started (only the 1-minute index file, already read by Part BP), 0 complete.**
  The download starts only after the 144 remaining Part BA extension days. A non-expiry history day needs about 369 calls
  (median; 23 calls × 2 × strikes, with the ± 1 strike padding from 421d777, plus 1 index call).
- **The target "≥ 200 non-expiry history days" cannot be reached.** The range holds only **175** non-expiry days
  (222 − 47 expiry days).
- **Expected dates** (one 4,800-call batch on every weekday from today, 16 Dec):
  - BC-2's 100 extension days: batch 4, **Mon 21 Dec**.
  - 100 non-expiry history days: **7 Jan 2027**.
  - All 175 non-expiry days: **18 Jan 2027** (200 days of any type: 14 Jan).
  - At the observed rate (about 60 % of weekdays), the dates are **24 Dec / 25 Jan / 9 Feb 2027**.
  - With the remaining extension days moved after the history, all 175 arrive by about **7 Jan**. That is a code change for the owner.
- **HP-15 Step 0 is ready.**
  - All 132 bench files are on disk, and the 21st is 2026-06-12.
  - option_eod covers **all 132 days, with no gap**. It shows 28 expiry days, 3 of them shifted to Monday, which leaves 88 scored days.
  - Every bench day has a complete Breeze folder.
- **0-DTE Step 0 is ready.**
  - The 3 recorder files are on disk (57–59 MB gz). The recorder audit shows the nearest expiry = the day itself, so the expiring contract is in the files.
  - Each file has about 1.03–1.08 M rows. Expected run: a few minutes, under 0.5 GB of memory (UNVERIFIED).
- **Spread ₹0.40 vs ₹0.30: the cause is the contract choice, nothing else.**
  - A4 used the nearest expiry, which is the expiring contract (₹0.10–0.15) on 1, 8 and 15 Dec.
  - A2 used the engine's contract, which is the next weekly (₹0.50–0.70) on those days.
  - Recomputed from A2's own histograms, A4's contract and window give **exactly 0.30 / 0.30 (mean 0.324 / 0.279)**.
  - The time window, 1 s vs 5 s sampling, and mid vs LTP do not matter.

## 2. Findings

### 2.1 Task 1: the 2024–25 history download

**What the downloader does** (`ml_pipeline/breeze_history.py`):
- `extend` = `_extend_days() + _history_days()` (`:365`). It works newest first and does **all** remaining extension days before any history day. Reserve-B is excluded (`:264`).
- `HISTORY_RANGE = ("2024-07-08", "2025-05-30")` (`:53`). History days are the option_eod dates in that range (`:246–252`).
- `DAILY_CAP = 4800` per calendar day (`:42`, `_spend` `:113–126`). Every retry is a budgeted call (`:144–147`).
- One instrument-day takes **23 calls**: 09:15:00–15:30:00 in 1,000-second chunks (`fetch_day` `:164–180`). FUT and IDX 1-second data are not fetched (`INCLUDE_FUT = False`, `INCLUDE_INDEX = False`).
- History days (no candles) cost **1 extra call** for the 1-minute index range, which is cached as `IDX_1m.csv.gz` (`_idx_range` `:228–243`).
- **Padding (commit 421d777):** `k_lo − 50 … k_hi + 50` applies when `d < 2025-06-02` and the day is not yet complete (`:215–216`). All 222 history days qualify, so each gets +2 strikes = +92 calls. That is about 20,400 calls in total, or about 4.3 batches.
- On an expiry day the plan uses the next weekly (`pick_expiry(..., "skip0")`, `:191`).

**What is on disk** (listing `data/breeze_1s`, 220 folders; names, sizes and markers only):

| Set | Days planned | Folders started | `_complete` |
|---|---|---|---|
| Part BA extension 2025-06-02 … 2026-05-12, without Reserve-B | 174 (`_extend_days` replicated read-only) | 31 | **30** (2025-12-29 … 2026-05-12). 2025-12-26 is partial: `_plan.json` + 7 files |
| 2024–25 history | **222** = 175 non-expiry + 47 expiry (option_eod, `date = expiry`) | 47: exactly the 47 expiry days, each holding only `IDX_1m.csv.gz` (8 KB) | **0** |
| 2026-05-14 … 2026-12-04 | — | 141 | 141 |

- No folder exists for Reserve-B or before 2024-07-08.
- Budget record (`_budget.json`): batches ran on 25, 27, 29, 30 Nov and 1, 2, 3, 6, 7, 10, 15 Dec. That is 11 batches in 21 calendar days, 9 of them on the 15 weekdays. 25 Nov (4,447) and 1 Dec (3,117) were partial.
- Last log (`_extend_log.txt`, 15 Dec 16:00–16:53; the file is overwritten each run): 13 new days plus 7 files of 2025-12-26, then it stopped at `BUDGET`.
  - The log has 4,279 "response" lines against 4,800 budgeted calls. About 520 calls are unexplained: retries, or an earlier call that day (**UNVERIFIED**). So I also model an effective 4,300 calls per batch.
- The scheduled task `breeze-history-extend` (SKILL.md, read-only) runs weekdays at 15:50 and stops if the owner has not refreshed the token. It runs BC-2 (`range_warning.py:137`, `BC2_MIN_DAYS = 100`, counted over the `_extend_days` that are complete) in the same session as the batch that reaches 100.

**Calls still needed.** I estimated each day's strike count without opening any protected file:
- Extension days: from the `candles` 1-/5-minute NIFTY range, the same rule as `_day_plan`, no padding.
- History days: from the Yahoo daily high/low in `data/index_history/`, plus padding.

| Remaining | Days | Calls total | Calls per day median (min–max) |
|---|---|---|---|
| Extension | 144 (incl. the partial 2025-12-26) | 31,027 | 230 (92–414) |
| History, all | 222 | 81,595 | 323 (184–691); mean 368 |
| History, non-expiry only | 175 | 64,575 | 369 |

Assumption: the Yahoo daily range is close to Breeze's 09:15–15:30 1-minute range. It can differ by one strike on some days (**UNVERIFIED**).

**Projected dates** (simulation `q5.py` / `q7.py`; batch 1 = today's 15:50 run if the token is valid; current order):

| Milestone | Batch # (4,800 / 4,300 effective) | Every weekday, 4,800 | Every weekday, 4,300 | ~60 % of weekdays, 4,800 |
|---|---|---|---|---|
| BC-2: 100 extension days complete (+70) | 4 / 4 | **Mon 21 Dec 2026** | 21 Dec | ~24 Dec |
| All 174 extension days | 7 / 8 | 24 Dec | 25 Dec | ~31 Dec |
| 100 non-expiry history days | 17 / 19 | 7 Jan 2027 | 11 Jan | ~25 Jan |
| 150 non-expiry history days | 22 / 24 | 14 Jan | 18 Jan | ~4 Feb |
| 200 history days of any type | 22 / 25 | 14 Jan | 19 Jan | ~4 Feb |
| All 175 non-expiry (= all 222) | 24 / 27 | **18 Jan 2027** | 21 Jan | ~9 Feb |

- The weekday dates include 25 Dec and 1 Jan. A batch needs only the API and the owner's token, not an open market, but whether the owner refreshes the token on holidays is **UNVERIFIED**.
- **"≥ 200 non-expiry history days": not reachable**. The maximum is 175. The other 47 are expiry days, whose index path is already seen (BP, BM; DATA_ACCESS_RULES correction).

Options that change only the order (owner's decision, small code change, `q7.py`, every weekday at 4,800):

| Order | 100 non-expiry | 175 non-expiry |
|---|---|---|
| Current (all extension, then history incl. expiry days) | #17, 7 Jan | #24, 18 Jan |
| A: 70 extension (BC-2), then history, then the other 74 extension days | #13, 1 Jan | #21, 13 Jan |
| B: 70 extension, then history **non-expiry first**, then the rest | **#11, 30 Dec** | **#17, 7 Jan** |
| C: current, but history expiry days last | #15, 5 Jan | #20, 12 Jan |

### 2.2 Task 2: HP-15 Step 0 (`ml_pipeline/research/hp15_step0/step0.py`, not run)

What the script reads (code):
- Bench pickles: `bench_days` (`:294–302`) checks the range and that there are exactly 132. It refuses unless `days[20] == "2026-06-12"` (`:374–375`).
- Expiry days: `expiry_table_ro` reads `option_eod` read-only (`SELECT DISTINCT date, expiry … optionType IN ('CE','PE') AND date in [2026-05-14, 2026-11-23]`, `:318–330`). `is_expiry_day` uses the table OR the bench meta (`:333–341`).
- Price files: for scored days with a trade only, `history_bench.read_day` (CE_/PE_ files of `data/breeze_1s/<day>/`).

Checks (`q2.py`, read-only):

| Check | Result |
|---|---|
| `data/history_bench/*.pkl` | **132** files, 2026-05-14 … 2026-11-23, 2.04–2.14 MB each (270 MB total), no other files |
| 21st bench day | **2026-06-12** = `SCORE_FROM` |
| Bench days absent from option_eod | **none** (option_eod has no symbol column; it holds NIFTY only per schema; max date 2026-12-15) |
| Expiry days per option_eod | **28** = 25 Tuesdays + 3 Mondays (2026-10-19, 11-09, 11-23: holiday-shifted). No bench Tuesday is missing from the table. |
| option_eod dates in range that are not bench days | 2026-11-08 (Sunday, presumably Muhurat trading). Harmless: bench days come from the pickles. |
| Bench days without a complete `data/breeze_1s/<day>/` | **none** (132 / 132 have `_complete`) |
| Expected scored non-expiry days from 2026-06-12 | 112 − 24 = **88** (my count; the script's count is **UNVERIFIED** until it runs) |
| Output folder `data/research_hp15_step0/` | absent, so the run will not be refused for an existing report or marker |

- **Why the table matters.** The bench meta alone would miss every expiry day. Meta `expiry` is the expiry of the folder's files (`history_bench.py:106–136`), and on expiry days the downloader stores the **next** weekly (skip0). So meta says `expiry_day = False` there. The union works only because option_eod covers all 132 days, which it does.
- Not checked: that every pickle's `F` has 22,501 seconds (`:313–314`, it would raise). That needs loading the pickles (**UNVERIFIED**). The uniform file sizes are consistent with one structure.
- The script writes `run_started.json` **before** the loop (`:379–381`), so a crash blocks any rerun until the owner removes the marker. Run `tests/test_hp15_step0.py` first.
- Run time and memory: one 2 MB pickle in memory at a time, plus up to 88 `read_day` calls (about 10–26 small gz files each). Estimate: a few minutes and well under 1 GB (**UNVERIFIED**).

### 2.3 Task 3: 0-DTE Step 0 (`ml_pipeline/research/zero_dte_step0/step0.py`, not run)

The script reads `data/flow_1s/<day>.csv.gz`, not `flow_raw`. It keeps IDX rows and CE/PE rows with `expiry ≥ day`, then the nearest such expiry (`read_raw` `:122–147`, `load_day` `:149–173`). It skips a day if that expiry ≠ day (`:519–523`).

| Day | File | Size | Rows (recorder audit) | Nearest expiry (audit) | Index coverage, longest gap |
|---|---|---|---|---|---|
| 2026-12-01 | `data/flow_1s/2026-12-01.csv.gz` | 59,276,955 B | 1,032,523 (CE 408k, PE 408k, IDX 20.5k) | **2026-12-01** (expiries 12-01, 12-08) | 0.910; 1,633 s |
| 2026-12-08 | `data/flow_1s/2026-12-08.csv.gz` | 61,933,689 B | 1,075,141 | **2026-12-08** (12-08, 12-15) | 0.922; 1,604 s; first index tick 09:17:05 |
| 2026-12-15 | `data/flow_1s/2026-12-15.csv.gz` | 59,778,543 B | 1,053,415 | **2026-12-15** (12-15, 12-22) | 0.906; 1,554 s |

Row counts and expiries are from `ml_pipeline/research/data_audit/recorder_audit.json`, written 15 Dec 16:06. I did not open the files.

- **The expiring contract is recorded (CONFIRMED twice):**
  - Code: `live_data_feeder._option_universe` keeps `exp >= today` and the 2 nearest expiries (`:195–200`). `tick_stream._recentre_options` streams ATM ± 5 of that universe (`:184–208`). `flow_recorder.record_second` stores every fresh streamed instrument. This code has been unchanged since 25 Nov (`git log -S`). The uncommitted diff of `live_data_feeder.py` does not touch these lines.
  - Data: the audit lists the expiring contract as the nearest expiry on all 3 days. ATM two-sided quotes are present within 10 s on 0.999 of seconds.
- The ~26–27 minute standby gap (around 14:15) is excluded by the script's ≤ 5 s forward-fill rule. That is expected, not a break.
- Run time and memory (estimate, **UNVERIFIED**):
  - A3 traced a synthetic 2 M-row day at 43 s and 195 MB peak. The real days have about 1.05 M rows (not "3× larger" as A3 assumed), read in 400k-row chunks with 8 columns kept.
  - Expect about 1–2 min per day and about 3–6 min in total. Peak memory should stay below about 0.5 GB.
  - `data/research_zero_dte_step0/` is absent, so the run will not be refused.

### 2.4 Task 4: ATM spread, ₹0.40 (A2 cycle 1) vs ₹0.30 (A4)

| Factor | A2 cycle 1 (`rec_quality.py`, `pool.py`) | A4 (`r2_build.py`, `costs_check.py`) | Effect |
|---|---|---|---|
| Contract | Engine's `_choose_contract`: nearest weekly, **next weekly on expiry day** (`rec_quality.py:106`; same as `scalp_engine.py:724–731`) | **Nearest expiry ≥ day** = the expiring contract on 1, 8, 15 Dec (`r2_build.py:48–50`) | **The whole difference** |
| Window | 09:15–15:30 | 09:30–15:00 (`r2_build.py:61`) | none on the median |
| Sampling | every second, per contract | every 5 s, rows with both CE and PE mid finite | none |
| Quote | ask − bid, two-sided, ffill ≤ 10 s | ask − bid, `ask > bid`, ffill ≤ 10 s | same |
| Mid vs LTP | not used for the spread | not used for the spread | none |

Evidence (`recon.py`, from A2 cycle 1's own per-day histograms `rec_2026-*.json`; no data file opened):

| Contract, window | CE p50 / mean | PE p50 / mean | CE+PE p50 / mean |
|---|---|---|---|
| Engine contract, 09:15–15:30 (A2's published number) | 0.40 / 0.432 | 0.35 / 0.358 | **0.40 / 0.395** |
| Engine contract, 09:30–15:00 | 0.45 / 0.432 | 0.35 / 0.361 | 0.40 / 0.396 |
| Nearest expiry, 09:15–15:30 | 0.30 / 0.322 | 0.25 / 0.277 | 0.30 / 0.299 |
| Nearest expiry, 09:30–15:00 (A4's definition) | **0.30 / 0.324** | **0.30 / 0.279** | 0.30 / 0.301 |

- The last row reproduces A4's "median 0.30 for CE and PE, mean 0.32 / 0.28" exactly. The two contracts differ only on the 3 expiry days (3 of 14 days). There the engine's 7-DTE CE spread is ₹0.60–0.70, against ₹0.10–0.15 for the expiring contract.
- **Which number applies:** the paper engine trades the engine contract, so its cost is **₹0.40** (the scalp_paper_trades check below confirms this). ₹0.30 applies only to research that trades the nearest expiry, including the expiring contract.
- Independent check, read-only `scalp_paper_trades`: `entry_ask − entry_bid` at the 73 real paper entries before 16 Dec (8 days) has median **₹0.45**, mean ₹0.467. The engine's own entries pay at least the ₹0.40 figure.
- A4's open ₹0.3 Breeze-vs-recorder gap at 20 minutes is a different question. It is LTP (Breeze close) vs mid. Not addressed here.

**One definitive measurement, after 15:45 (spec, not run):**
- **Data:** `data/flow_1s/2026-11-25 … 2026-12-15` (14 files, IDX/CE/PE only, one day at a time, `nice -n 10`). Nothing from 16 Dec on.
- **Two contracts, always labelled and never pooled together:**
  - **T** = `scalp_engine._choose_contract`: the app's cost reference.
  - **N** = nearest expiry ≥ day: the research convention.
- **Strike:** ATM = 50·round(index/50) at each second, with the index forward-filled ≤ 2 s.
- **Valid quote:** bid > 0, ask > bid, and the quote no more than **2 s** old (stricter than the 10 s used by both earlier runs; a 10 s-old quote is not executable).
- **Window:** 09:30:00–15:00:00 (engine window), every second.
- **Output:**
  - The spread by DTE group (0 expiring / 1–2 / 3–4 / 5–7) × side × 30-minute bucket: p50, mean, p90.
  - **Day-weighted** values (the median of the daily means), besides the pooled ones.
  - The **realised round-trip spread cost** (ask − mid at entry + mid − bid at exit) for holds of 2 / 5 / 10 / 20 min.
  - The `scalp_paper_trades` entry spreads as a cross-check.
- **Acceptance:** T, pooled, 10 s rule must reproduce 0.40 / 0.396. N must reproduce 0.30 / 0.301. Any other result means a code difference.
- **Value to adopt:** the T day-weighted mean for each DTE group, in the cost model and in all Breeze research instead of the flat ± ₹0.15.
- Cost: about 5–10 minutes of CPU. Risk: none (development days).

## 3. Verdict table

| Claim | Verdict | Evidence |
|---|---|---|
| 2024–25 history: 222 planned, 0 complete, 47 folders hold only `IDX_1m` | **CONFIRMED** | listing, option_eod query |
| History download begins only after the 144 remaining extension days | **CONFIRMED** | `breeze_history.py:365` |
| ± 1 strike padding active for all 222 history days (+92 calls a day) | **CONFIRMED** (code) | `:215–216` |
| ≥ 200 non-expiry history days possible | **REFUTED**: maximum 175 | option_eod: 222 − 47 |
| BC-2 at 100 extension days ≈ 21 Dec; all history ≈ 18 Jan (every weekday) | **UNVERIFIED** (projection; depends on daily token refresh) | `q5.py` |
| HP-15: option_eod covers all 132 bench days; 21st day 2026-06-12; all Breeze folders complete | **CONFIRMED** | `q2.py` |
| HP-15: every pickle has 22,501 seconds | **UNVERIFIED** (not loaded) | — |
| 0-DTE: 3 files exist and contain the expiring contract | **CONFIRMED** | listing, `recorder_audit.json`, code |
| 0-DTE: run time a few minutes, < 0.5 GB | **UNVERIFIED** (estimate) | row counts, A3 trace |
| Spread gap is due to the contract choice (expiry days) | **CONFIRMED** | `recon.py` reproduces both numbers |

## 4. Recommendations (ranked)
1. **Run both Step 0 scripts after 15:45 as planned.** No data gap blocks either one. Run their tests first (`tests/test_hp15_step0.py`, `tests/test_zero_dte_step0.py`), because HP-15's start marker blocks any rerun after a crash. Value: two pending verdicts. Cost: under 15 minutes. Risk: low.
2. **Correct the history target to "175 non-expiry days".** Say whether AJ-T and HP-15 can run at 100 or 150 (pre-registered) or must wait for all 175. Value: no impossible milestone. Cost: none.
3. **Owner decision: reorder the download** (option B: 70 extension days for BC-2, then history non-expiry days, then the rest). All 175 clean days arrive about 11 weekdays earlier (#17 vs #24, 7 Jan vs 18 Jan). Cost: a few lines and a test in `breeze_history.py`. Risk: the 74 non-BC-2 extension days arrive later. They have no registered use.
4. **Adopt the per-DTE spread table**, using the engine contract for app costs, after the definitive measurement in 2.4. Stop quoting one pooled number. Value: correct cost hurdles (₹0.40–0.45 engine vs ₹0.30 nearest). Cost: about 10 minutes. Risk: none.
5. Write the extend log with a dated name instead of overwriting it, and log calls including retries, so the 4,279-vs-4,800 gap can be audited. Cost: trivial (owner change).

## 5. Data read
- **Listings only** (names, sizes, `_complete` / `_plan.json` / `IDX_1m` presence): every `data/breeze_1s/<day>/` folder (220). File names were listed inside `2025-12-26/` and `2024-07-11/`. No file in a protected folder was opened.
- `data/breeze_1s/_budget.json` and `data/breeze_1s/_extend_log.txt` (top-level downloader log).
- `data/history_bench/` names and sizes only (no pickle loaded). `data/flow_1s/` and `data/flow_raw/` listing only.
- `ml_pipeline/research/data_audit/recorder_audit.json` (read-only).
- `db/custom.db` (read-only URI):
  - `option_eod`: schema; distinct (date, expiry) for 2024-07-08 … 2025-05-30 and 2026-05-14 … 2026-11-23.
  - `candles`: NIFTY daily MIN(low) / MAX(high) per remaining extension day, used only for strike counts. This is an allowed daily table, but it covers the BC-2 validation dates. Only aggregate call counts are reported.
  - `scalp_paper_trades`: entry_bid / entry_ask, opened before 16 Dec.
- `data/index_history/NIFTY_daily_yahoo.csv`: daily high/low for 2024-07-08 … 2025-05-30, used only for strike counts. These are daily-level data already used by BN and BO. No intraday 2024–25 data was touched.
- My own cycle-1 outputs: `scratchpad/agents/A2/rec_2026-*.json` histograms.
- A4's scratch code `A4/costs_check.py`, `A4/r2_build.py` (code only, not its pickles).
- Code:
  - `ml_pipeline/breeze_history.py`, `history_bench.py`, `flow_recorder.py`, `tick_stream.py`, `live_data_feeder.py` (`_option_universe`), `scalp_engine.py` (`_choose_contract`), `option_backtest.py` (`expiry_table`, `pick_expiry`), `research/chain_anatomy/range_warning.py`.
  - Both `step0.py` files.
  - The scheduled-task SKILL.md, `git log` / `git show --stat` / `git diff --stat` (read-only).

## 6. Limitations
- The dates are projections. They assume each batch spends its full cap on useful calls and that the owner refreshes the token. History: 9 of 15 weekdays had a batch (25 Nov – 15 Dec). The Yahoo-range strike estimate can be off by a strike on some days.
- I could not explain the 521 budgeted calls missing from the 15 Dec log.
- The HP-15 pickle structure and both scripts' run times are unverified until they run.
- The spread reconciliation uses A2's 1-second histograms. The definitive measurement with ≤ 2 s quote age has not been run.
