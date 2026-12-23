# A3 cycle 4: HP-15 Step 0 built (code + synthetic tests only; NOT run)

Author: Agent 3. Shell `date`: 11:50:58 at the start, 11:57:21 after the last test run (16 Dec 2026, market open).
No market data was loaded. Nothing was committed, started or stopped.

## 1. Summary
- `ml_pipeline/research/hp15_step0/step0.py` implements A4 §7.1 (gate G1–G4) for A1 §5's rule. Every parameter is
  frozen: N 20, |t| ≥ 2.0, 22 slots 09:30–14:45, 15-min hold, cap 3, non-expiry trade days from 2026-06-12, ±₹0.20,
  `charges_per_unit(entry, exit, "2026-12-16", 65)` (STT 0.15 %).
- Output: S1 (b_s, b_M, day-clustered t), S2 (trades, mean net, halves), S3 (drift benchmark on the same entries),
  gate, verdict PASS/FAIL (TOO_FEW → FAIL). Reported only: momentum control, 3 time buckets, ±₹0.35, CE/PE count,
  substituted strikes, stale exits. No per-slot table and no per-trade rows are written.
- Tests: `tests/test_hp15_step0.py`, **26 tests, OK** (5.98 s).

## 2. Run command (once, after 15:45 or in the 19:02 cycle; commit the code first)
`PYTHONPATH="ml_env/Lib/site-packages;." nice -n 10 python -m ml_pipeline.research.hp15_step0.step0`
Writes `data/research_hp15_step0/run_started.json`, `report.json`, `summary.md`. It refuses (exit 2):
- on weekdays 09:00–15:45;
- if any of the three files exists (checked before anything is opened);
- unless exactly 132 bench files lie in 2026-05-14..2026-11-23 and the 21st is 2026-06-12.

It reads one day at a time: the bench `.pkl` (SHA-256 recorded), and, only on scored days with a trade, the CE_/PE_
files of `data/breeze_1s/<day>/` via `history_bench.read_day`. FUT files are never opened. `db/custom.db option_eod`
is opened read-only (`mode=ro`) for the expiry dates.

## 3. Tests (`PYTHONPATH="ml_env/Lib/site-packages;." python -m unittest tests.test_hp15_step0` → `Ran 26 tests ... OK`)
Each check and what it covers:
- **Slot statistic:** a known ramp; the 30-s last-finite rule (26 s stale is complete, 41 s is not).
- **Signal:** m, s, t on known values; < 20 complete days or zero SD gives no signal.
- **Future perturbation:** changing days ≥ 26 leaves the signals of days ≤ 26 unchanged.
- **Ranking:** cap 3, ties go to the earlier slot, |t| = 2.0 is included.
- **Drift side:** sign(M); M ≤ 0 or NaN gives PE.
- **Fills / costs:** +0.20 / −0.20 and ±0.35; the charge formula matches by hand at STT 0.15 %.
- **Exit:** last print before the exit; nothing after entry still gives a trade; prices after the exit are never used;
  the ₹0.05 floor.
- **Strike substitution:** nearest strike on disk.
- **Clustered t:** equals HC1 with singleton clusters; matches a by-hand CR1 meat; day shocks widen the SE more than
  2×.
- **Expiry:** expiry from the table OR the meta, never the weekday; expiry days give no trades but stay in the history.
- **Read-only expiry table:** a missing db is not created.
- **Guards:** single run; the crash marker; refused before any read during market hours.
- **Bench range and count:** enforced.
- **End to end on synthetic bench:** a strong slot is traded every scored day; TOO_FEW gives FAIL.

## 4. Ambiguities resolved (the most conservative reading)
1. **Expiry day.**
   - It is the union of the bhavcopy `option_eod` listing and the bench meta (contract files).
   - A day with neither source is excluded.
2. **F on expiry days.**
   - The bench F is used unchanged (A4 §7.1 "unchanged").
   - The next-week F of A4 F4.3 applies only to the 2024–25 validation.
3. **Signal and scored days.**
   - A slot needs 20 *complete* past days; with fewer it is ineligible.
   - A scored day needs bench index ≥ 20 **and** a date ≥ 2026-06-12.
4. **No replacement slot.** The ranking is fixed at 09:15. A selected slot that cannot be entered is not replaced by
   the 4th, and it is counted. A slot cannot be entered when there is no F within 30 s of the start, or no strike has
   a price at entry. Both happen before entry, so no trade is ever dropped after entry.
5. **Entry and exit prices.**
   - Entry = `bar_series[start+1]`, A1's `e = s+1` convention.
   - Exit = the last finite close in [entry, start+900] with no look-back limit (the stale seconds are counted); sale
     floor ₹0.05.
   - Half-spread ₹0.20 (A4), not A1's earlier 0.15.
6. **Substituted strike.** It is the nearest strike on disk with a price at entry. Ties go to the strike closer to F,
   then to the lower strike.
7. **Drift benchmark leg.**
   - It is priced on its own at the same K and the same times.
   - G4's comparison uses only the trades where both legs exist (paired; the unpaired ones are counted).
   - G3 and the halves use all HP-15 trades.
8. **G4 is exactly A4's text.**
   - The paired HP-15 mean must be > the paired benchmark mean, **and** the HP-15 mean must be > 0 in each date half.
   - The halves split the sorted scored days at len//2 (as in `day_memory.evaluate`). An empty half fails.
   - The benchmark by half is reported only.
9. **S1.**
   - The SE is CR1 (G/(G−1)·(n−1)/(n−p)), which is larger than CR0.
   - The observations are scored days × complete slots with a defined m_k.
   - M(d) is the mean over the defined m_k.
10. **Momentum control.** The 09:30 slot's previous slot is 09:15–09:30. Observations without it are dropped from that
    regression only, which is reported only.
11. **Charge date.** It is fixed at "2026-12-16" (brief). A4 says "run date"; both give STT 0.15 %.
12. **One run.**
    - The marker is written before the first data read, so a crashed run cannot be re-run silently. Only the Project
      Owner may delete it.
    - The outputs are opened with `'x'` and never overwrite.
13. **G2 counts entered trades only.**

## 5. Data read
None from the market. The synthetic files in temporary folders were deleted by the tests. No bench, breeze, db or
protected file was opened.

## 6. Limitations
- **UNVERIFIED on real data:**
  - the `option_eod` coverage of all 132 days (days missing from it fall back to the meta and are counted);
  - that `read_day` finds K for most trades.
- The live CLI refusal check was blocked by the session's permission classifier. Refusal is covered by a unit test
  instead.
