# A4, cycle 7: review of C1 ("volatility demand leads the forward") and C2, 30–60 min ATM direction (16 Dec 2026)

Agent 4 (independent red team, veto). Written 18:39–18:55 IST, 16 Dec 2026 (shell `date`: 18:39:40 at start, 18:46:40
while writing), market closed. Read-only review: no project file other than this report was written, nothing was
committed, no process was touched. **No price statistic was computed on any market data** (the data rule for a review
before development). The only computation is a synthetic-data simulation of the proposed gate and closed-form power
arithmetic (scratch: `C:\Users\HarshadP\AppData\Local\Temp\claude\s\250868507198\scratchpad\agents\A4\c7_gate_sim.py`).
Research only: the owner's 2–20 min trading rule is unchanged and nothing is activated.

## 1. Summary
- **C1: ACCEPT WITH CHANGES (dev check only).** Admissible as new: the spot-residualised ATM-IV change at a fixed 30-min
  clock was never tested. But A1's "only mechanism not tested at any horizon" is **REFUTED in part**: Part AM (9 Dec)
  read ATM-IV response vs the burst's direction (a residual-sign proxy) on the **same Breeze dev days May–Aug** and it
  did not support the C1 sign; AC's `skew_chg` (put demand → down) and BB's IV / VIX changes were chance-level.
- **Nine changes are binding** (§2.3): spot ATM from the DB, single-strike parity IV with trading-time τ, a 60-s gap
  between inputs and entry, pooled β with slot intercepts, expiry days out of fit and trading, primary label = balanced
  index-direction accuracy, 60-min hold not computed, a pre-outcome sanity stage, my gates instead of A1's.
- **C2: REJECT** (a one-sided cut of the failed fade family; too few trades; A1 agrees).
- **Dev gate operating characteristics (synthetic simulation):** false pass under no skill ≈ 8–9 %; pass ≈ 58 % at a
  true break-even accuracy of 0.555; ≈ 80 % at 0.58.
- **Validation is feasible only for an effect clearly above break-even.** Power at a true 0.555 is 0.41 (α 1.25 %) or
  0.52 (α 2.5 %); at 0.58 it is 0.75 / 0.83. Lowering the firing threshold does not help (§4.3). No validation can
  prove money (≈ 1,100–2,400 trades needed; ≈ 344 available).
- **Prior:** P(dev pass) ≈ 12–15 %; P(validation skill PASS) ≈ 2 %; P(MONEY PASS) ≈ 1 %.
- **Cycle-6 correction:** D1's "ATM" was the strike nearest the synthetic forward (= engine's spot ATM on 53 % of
  minutes). It moves p\* by ≤ ≈ 0.01 and changes **no** cycle-6 conclusion; the label and one sentence of my F7 must be
  corrected (§5).

## 2. Findings on C1

### 2.1 Novelty against earlier Parts (evidence: `docs/SCALP_RESEARCH.md` line numbers)
| Part | What touched IV / vol demand | Overlap with C1 | Ruling |
|---|---|---|---|
| **AM** §3 (SR:3119–3124) | ATM IV change over the burst's 3 min, Breeze dev **14 May – 31 Aug 2026**, 1,302 triggers: when vol moved "the unusual way" (rose with an up-burst / fell with a down-burst) continuation at 10 min was 0.484, otherwise 0.451; quintiles 0.42–0.52, not monotonic | "Unusual" = IV moved against the leverage effect = a crude residual sign. C1 would predict reversal there; the reversal was **weaker** there (0.516) than in the rest (0.549) | Closest prior test, **not supportive**, on days that overlap D1. Different conditioning (bursts), horizon (10 min) and no spot regression, so it does not close C1, but it lowers the prior |
| **AC** `skew_chg60/300` (SR:1688) | Risk-reversal change, "puts dearer → bearish": the same demand-pressure logic on the skew | Same mechanism family, different instrument (skew, not ATM level) | STOP at 0.500 (9 sessions). Supports a low prior |
| **BB** (SR:4316, 4351) | ATM IV 60 / 300-s change and VIX change before move onsets, raw, 11 recorder days | Raw changes, no spot residual, onset event study | One pass ("VIX rising over 60 s → DOWN", the C1 sign), within chance for the scan. Neutral |
| **T** (SR:551–555) | `iv_d900` (15-min ATM IV change), `iv_dopen`: 2 of 71 order-flow features | Raw, seconds–minutes target, inside a model | Forward test running, unjudged; cannot be isolated. Y's audit (SR:848): "IV change since the open" carried 12 % of split gain in a model whose direction was a coin flip |
| AL, AX, AW, AZ | No IV change; AW / AZ had a straddle IV **level** proxy | None | No overlap |

**Verdict: genuinely new in two respects (spot-residualised, fixed 30-min clock, unconditional).** It qualifies under the
FAILED_EXPERIMENTS rule because the new reason (residualisation) is written down before any data look. The family has
three weak or negative readings (AM, AC, BB), so the prior is low.

### 2.2 Faults in A1's draft
| # | Issue | Why it matters | Fix (binding) |
|---|---|---|---|
| F1 | IV and trade strike "nearest F(t)" | F − S median +15, p95 up to +95 (A2 §2.1). The F-ATM is a different strike from the engine's ATM 47 % of the time. A strike above the day's range-so-far exists in a dev folder only if the day **later** went there: the cycle-6 F2 look-ahead | Strike = **spot ATM** from DB `candles` NIFTY ONE_MINUTE (last closed minute), for both IV and trade |
| F2 | IV from the multi-strike `history_bench.synthetic_forward` | That F is a median over strikes within 100 pts of F0 (`history_bench.py:71–82`). The set of strikes present depends on the day's later range (tiny look-ahead), and far strikes add stale prints | Single-strike parity: F_K = K + C̃ − P̃ at the spot-ATM strike. IV = `struct_l1.implied_sigma(C̃, F_K, K, τ, call)`: Black-76, r = 0, so CE and PE IV coincide by construction |
| F3 | Calendar-time τ | Calendar τ creates a mechanical intraday IV drift that grows near expiry (my estimate ≈ 0.03 vol pt / 30 min at DTE 4, ≈ 0.1 at DTE 1, UNVERIFIED). Same-clock intercepts pool all DTEs and cannot remove it, so z ≥ 1 (buy PE) would cluster at low DTE, where theta is largest | Trading-time τ: `struct_l1.tau_years` (`step.py:317`, holidays ignored, as already used) |
| F4 | Signal and entry share the same prints | 42 % of Breeze bars carry the last close (A2). A bounce print that lifts or lowers IV(t) can also be the entry fill at t + 1 s. That biases CE signals toward cheap fills and PE signals toward dear fills, and distorts the CE / PE split and the FADE comparison | Inputs end at **t − 60 s**: C̃, P̃ = medians of 1-s closes over (t − 120 s, t − 60 s]. Spot input = close of the minute ending at t − 60 s. Report the share of entries whose fill bar is the same carried print as the signal window |
| F5 | r from F | F and IV come from the same CE / PE prints, so their noise is coupled into the residual | r = ln S(t − 60 s) − ln S(t − 30 min − 60 s) from DB 1-min spot |
| F6 | "OLS on the previous 20 days' same-clock rows" is ambiguous | Per slot, 20 points for 2 parameters plus an sd is noisy | One fit per day: 7 slot intercepts + **one common β** on all rows of the previous 20 eligible days. sd = residual sd **per slot** over the same 20 days (same-clock scaling). At least 15 valid rows per slot are needed, else no decision. Fit days strictly before the decision day |
| F7 | Expiry days in the fit window | On expiry days the engine contract switches to the next weekly (DTE 7, A2), so the IV dynamics differ | Expiry days are excluded from both the fit and the trading. "20 previous eligible days" = 20 previous non-expiry regular sessions. Muhurat is excluded |
| F8 | Gate G1 "≥ 250 trades" | Warm-up eats 20 of the 117 eligible days. Supply = 97 × 7 × ≈ 0.32 ≈ **215** trades (A2's DTE counts: 23 expiry days + Muhurat out of 141), so a count failure was likely regardless of skill | n ≥ 150, else TOO_FEW (closed, no pass) |
| F9 | Premium-sign accuracy as primary | Its base rate is not 0.50 (random side net > 0 = 0.43; both sides lose in 11–12 % of windows, A2 §2.5). It mixes direction with theta and vega, and drifts with the regime | Primary = **balanced index-direction accuracy** (§3). Premium net > 0 share is report-only, against the random side on the same decisions |
| F10 | 60-min "report only" | A2: 60 min cannot be validated (≥ 83 % participation needed even at α 2.5 %). A dev number for it can only tempt a hold switch | **Not computed** |
| F11 | G4 "β < 0 in ≥ 80 % of fits" as a gate | It can kill a real direction effect for a definitional reason, or reveal a bug only after outcomes are seen | Moved to a **pre-outcome sanity stage** (§3, Stage A) |

### 2.3 The IV-relaxation (vega) risk A1 flagged
- At one strike, CE and PE carry the same IV and the same vega (put-call parity), and ΔC − ΔP = ΔF exactly (r = 0).
  - Vega therefore **cancels** in the trade-vs-FADE comparison and in the index-direction label.
  - It does not cancel in money **by side**. z ≥ +1 buys the PE at rich IV, which loses if the residual reverts;
    z ≤ −1 buys the CE at cheap IV, which gains.
  - A1's statement that "premium accuracy can sit below index accuracy" is right for PE signals. Across both sides it is
    a wash only if the reversion is symmetric. **UNVERIFIED** which it is.
- Size: 4-DTE ATM vega ≈ ₹10.9 per vol point (my Black-76: 26,000 × 0.399 × √(4/365)). A 0.3-pt reversion is ≈ ₹3.3
  a unit, the same order as the whole break-even edge.
- Consequence: money is reported **by side**, with the vega part of each trade (entry vega × ΔIV over the hold), and the
  MONEY PASS at validation needs both sides' mean net > −₹1.0 a unit as well as the pooled mean > 0.

### 2.4 Parameters
- C1 has six fixed numbers: lookback 30 min, hold 30 min, |z| ≥ 1.0, fit window 20 eligible days, input median 60 s
  ending 60 s before the clock, and 7 clocks 10:15–13:15.
- All are fixed now. No alternative value of any of them is computed or printed, at dev or at validation.

## 3. Frozen DEVELOPMENT-check protocol (ready-to-commit pre-registration text)

> **Part C1-DEV — Pre-registration: spot-residualised ATM IV change → 30-min ATM direction (development check,
> descriptive, no α). Committed BEFORE any C1 code is written or run. Research only: no signal, no panel, the 2–20 min
> trading rule is unchanged.**
>
> **Data.**
> - D1: Breeze 1-s ATM CE / PE files (`data/breeze_1s/<day>/`, engine expiry `pick_expiry(day, table, "skip0")`) for
>   regular sessions 2026-05-14 … **2026-12-04** only.
> - Spot: `db/custom.db` `candles` NIFTY ONE_MINUTE, opened `mode=ro`, queried with `date <= '2026-12-04'`.
> - No FUT file, no `history_bench_ext`, no folder before 2026-05-14, nothing dated ≥ 2026-12-05 except D2 below.
> - Eligible days: non-expiry regular sessions. Expiry days and Muhurat are excluded from both fitting and trading.
>   The first 20 eligible days are fit-only.
> - D2 (report only): recorder `flow_1s` 2026-11-25 … 2026-12-04, for the execution check of C1 trades on those days
>   (real ask in, bid out, quotes ≤ 10 s old). No file dated ≥ 2026-12-16 is opened.
>
> **Signal.** At clocks t = 10:15, 10:45, 11:15, 11:45, 12:15, 12:45 and 13:15:
> 1. S(t) = DB close of the minute ending at t − 60 s. r = ln S(t) − ln S(t − 30 min).
> 2. K(t) = 50·round(S(t) / 50). C̃, P̃ = medians of the 1-s closes of the K(t) CE and PE over (t − 120 s, t − 60 s].
>    F_K = K + C̃ − P̃. IV(t) = `implied_sigma(C̃, F_K, K, tau_years(day, expiry, i), call)`, where i = the session
>    second of t − 60 s. Same for t − 30 min with its own K. ΔIV = IV(t) − IV(t − 30 min). If any input is NaN, there is
>    no decision (counted).
> 3. Each day, fit ΔIV = a_slot + β·r by OLS on all valid rows of the previous 20 eligible days. sd_slot = residual sd of
>    that slot's rows. A slot needs ≥ 15 valid rows, else no decision. e = ΔIV − a_slot − β·r and z = e / sd_slot.
> 4. z ≥ +1.0 → buy the spot-ATM K(t) weekly **PE**; z ≤ −1.0 → buy the **CE**; otherwise no trade. FADE = the
>    opposite option, same strike and timing, reported only and **never adopted**.
>
> **Labels.**
> - **Primary, direction:** hit = 1 if sign(S_x − S_e) matches the predicted side (CE ↔ up, PE ↔ down). S_e = DB close
>   of the minute ending at t, S_x = DB close of the minute ending at t + 30 min. A change of exactly 0 is excluded
>   (counted).
>   - **Balanced accuracy BA** = ½ × (accuracy of PE signals + accuracy of CE signals), which cancels the period's drift
>     to first order.
> - **Money:** entry = the 1-s close known at t + 1 s, plus A2's half-spread (side × DTE group 1–2 / 3–4 / 5–8). Exit =
>   the last close at or before t + 30 min (+1 s), minus the half-spread, floor ₹0.05. Net per unit = exit − entry −
>   `costs.charges_per_unit(entry, exit, '2026-12-16')` at 1 lot.
>   - Trades are sequential: the exit second equals the next clock's entry second, and the two never overlap.
>
> **Run discipline.**
> - The script refuses to start 09:00–15:45 IST Mon–Fri (shell clock).
> - Single run: before any data is read it writes `data/research_c1_dev/run_started.json` (mode `'x'`) with the git
>   hash, the script's sha256 and the start time. Outputs are opened `'x'`.
> - **Stage A (inputs only, written before any outcome is computed):** valid-decision share, firing rate overall / by
>   slot / by side, β of each daily fit, IV NaN share.
>   - If β < 0 in fewer than 50 % of fits, or the firing rate is outside 0.20–0.55, or the IV NaN share is > 10 %, the
>     run **stops** as a suspected bug.
>   - A code fix is then allowed, because no outcome has been seen. It is logged, and the rerun keeps the same marker
>     history.
> - **Stage B:** outcomes. Printed statistics are exactly those listed here.
>
> **Gates (all must hold; else C1 is CLOSED with no variant — no other threshold, lookback, hold, sign or filter).**
> - G0: ≥ 150 scored trades, else TOO_FEW (closed).
> - G1: BA ≥ 0.530, and the PE-signal and CE-signal accuracies are each ≥ 0.50.
> - G2: mean(trade net − FADE net) ≥ +₹1.5 a unit (half of the ≈ ₹3 that break-even needs at 30 min).
> - G3: BA > 0.50 in each date half (split at the median scored day), and plain accuracy > 0.50 in at least ⌈⅔⌉ of the
>   calendar months that have ≥ 15 trades.
>
> **Report only (cannot rescue a failure):**
> - C1 mean net and net > 0 share against the random side on the same decisions, at 1× and 2× half-spread;
> - by side, with the vega / delta / theta split;
> - by DTE group;
> - Stage A items;
> - D2 execution check (modelled vs real fills, n stated);
> - share of carried-print entries.
>
> **PASS** (all of G0–G3) means only that a validation run may be pre-registered with this exact code. It is not
> evidence of profit.

**Operating characteristics of G0–G3** (synthetic simulation, 3,000 runs per row, 97 days × 7 slots, ≈ 215 trades,
day-level drift with sign ICC ≈ 0.03; `c7_gate_sim.py`; model-based, UNVERIFIED against real data):

| True BA at \|z\| ≥ 1 | 0.50 | 0.53 | 0.555 (≈ break-even) | 0.58 | 0.60 |
|---|---|---|---|---|---|
| P(pass G0–G3) | 0.08–0.09 | 0.31 | 0.57–0.58 | 0.80 | 0.91 |

- The results were the same with an IV-reversion (vega) term.
- A premium net > 0 gate added nothing, so it is report-only.

## 4. Validation plan (only if the dev gate passes)

### 4.1 Data and timing
- **Data:** the 175 clean non-expiry 2024–25 days. Breeze 1-s ATM CE / PE, with spot from each folder's `IDX_1m`;
  that source switch is pre-registered. The 47 expiry days stay out.
- **Warm-up and supply:** the first 20 eligible days are fit-only, leaving 155 scored days. Expected supply is
  155 × 7 × 0.317 ≈ **344 trades**, with DE ≈ 1.04 (≈ 2.2 trades a day, ICC 0.03).
- **Availability:** 0 of 175 days are on disk. The ETA is Feb–Apr 2027 (A2, UNVERIFIED, owner's tokens).
  - Reordering downloads (history first, ≈ 13–14 batches) is the owner's trade-off against BC-2.
  - **C1's prior alone does not justify reordering.** C1 together with AJ-T, which waits for the same days, might.
- **2024–25 differences to state in the pre-registration:**
  - Thursday expiries, so the DTE-by-weekday pattern differs from 2026;
  - lot sizes of 25 / 75 at the time; costs are computed at today's charges and 1 lot of 65 for comparability;
  - spreads in 2024–25 are UNVERIFIED, so results are shown at 1× and 2×.

### 4.2 α ledger and gates
- **My ruling on α:** HP-15's 1.25 % **returns to the pool**. It failed Step 0, its validation never ran, and no
  2024–25 file was opened for it. α is spent by looking, not by reserving.
- The pool is then 5 % cap − 2.5 % AJ-T = 2.5 % unallocated.
- **Assign C1 1.25 % one-sided** and keep 1.25 % for 2–20 min hypotheses. That set exists for those hypotheses, and
  C1 lies outside the owner's 2–20 min rule. The owner may raise C1 to 2.5 %, which leaves nothing for other
  hypotheses on that set.
- **Primary (α-bearing):** BA > 0.50, one-sided, day-cluster bootstrap (4,000 resamples), p < 0.0125.
  - Stage A first: if < 250 scored trades, the result is INCONCLUSIVE, no outcome is computed, and the α is unspent.
- **SKILL PASS:** primary met, BA ≥ 0.550, each side ≥ 0.50, and BA > 0.50 in both halves.
- **MONEY PASS:** SKILL PASS, plus mean net > 0 at 1×, > −₹0.5 at 2×, > 0 in both halves, and each side > −₹1.0 a
  unit.
- Only a MONEY PASS goes to the owner as a candidate. Even then it **does not prove profit**, and using it would need
  the owner to change the 2–20 min rule plus a forward paper shadow.

### 4.3 Is validation feasible? Plainly: only for an effect clearly above break-even
| True BA at \|z\| ≥ 1 | 0.546 | 0.555 | 0.58 | 0.60 |
|---|---|---|---|---|
| Power, α 1.25 % (n ≈ 344) | 0.29 | **0.41** | 0.75 | 0.92 |
| Power, α 2.5 % | 0.39 | 0.52 | 0.83 | 0.95 |

- MONEY PASS power at a true break-even effect is lower still, about 0.2–0.3 (rough, UNVERIFIED).
- Proving mean net > 0 needs ≈ 1,100–2,400 trades (A1 §6, A2 §2.4). That is out of reach.
- **A lower firing threshold would not make it feasible.**
  - For a linear signal, the test's information is ∝ E[|z| | fire] × √(fire share): 0.798 trading every slot, 0.896
    at |z| ≥ 0.5, 0.900 at 0.6 (the maximum), and 0.859 at 1.0.
  - So |z| ≥ 1.0 is within 5 % of the best possible.
  - A lower threshold also cuts per-trade accuracy below the money hurdle: at ρ = 0.09, BA is 0.555 at |z| ≥ 1 but
    0.541 at 0.5.
  - The limit is ρ and the 155 days, not the threshold. **No change is justified.**
- **The only lever is more days.**
  - Adding the BA extension days would take BC-2's protected set; I do not recommend it.
  - Forward recording conflicts with AE / AH / BE.
- So a validation run is worth doing only as a cheap detector of a strong effect (BA ≥ 0.58). The owner should be told
  that before any α is reserved.

## 5. Correction to the cycle-6 records (F-based vs spot ATM)
- **Fact (A2, PO-verified):** STRUCT-L1 D1 took ATM = 50·round(F / 50). This equals the engine's spot ATM
  (`scalp_engine.py:263`) on 52.8 % of D1 minutes. When it differs, it is mostly one strike higher: a spot-OTM1 CE and a
  spot-ITM1 PE.
- **Effect bound.**
  - Within D2 (real index, spot ATM), p\* differs by ≤ 0.016 across all five strikes. ITM1 / OTM1 random nets differ
    from ATM by about −0.15 / +0.11 a unit (cycle-6 review §3a, §5).
  - A 47 % mixture of ITM1-PE and OTM1-CE therefore moves D1's random net by ≈ −0.01 a unit and p\* by ≤ ≈ 0.008.
  - My figures are p\* 0.546 at 30 m and 0.531 at 60 m (unbiased D1). They should carry **± 0.01 extra uncertainty**,
    which is inside the ≈ 1-point agreement already reported.
- **No cycle-6 conclusion changes:**
  - direction skill binds at every hold;
  - no cell has positive net;
  - ATM is the default strike;
  - D2 conclusions are untouched, because D2 used the real index.
- **Record changes:**
  1. Relabel D1 "ATM" in the STRUCT-L1 summary and the registry row as "forward-ATM (strike nearest synthetic F; equals
     spot ATM on 53 % of minutes)".
  2. Replace my F7 sentence "D1 'spot' is the synthetic forward … immaterial to net" with: "D1 used the forward-ATM
     strike, which differs from the engine's spot ATM 47 % of the time. This explains D1 b = 0.50 against D2 0.52–0.54.
     The effect on net is ≈ −0.01 a unit and on p\* ≤ 0.01."
  3. **UNVERIFIED, possible small residual look-ahead in D1 "all entries" ATM rows:**
     - With basis up to +95 (p95, 3 Dec), the F-ATM strike can sit above the day's range-so-far. It is then present in
       a dev folder only if the day later rose there.
     - Entries dropped for a missing contract would then select on the future, biasing CE up and PE down; the random
       side roughly cancels.
     - I did not trace the per-hold drop reasons in `report.json`, and the scale is ≤ ≈ 2.5 % of entries.
- All future D1 work must use DB spot for ATM (A2 recommendation 1), as the C1 protocol does.

## 6. C2: REJECT
- It is a one-sided cut of rules that already failed on the same dev days: AU stretch-fade (AUC 0.506), H3, and
  P2 / AV FADE. AM shows only a slight post-burst reversal with no edge. Choosing the "falls only" half after seeing
  those failures is the selection trap R7.
- The mechanism (monthly DII / SIP flows) has no intraday evidence.
- The validation window holds the Oct 2024 – Mar 2025 FII sell-off, where falls continued.
- Supply is ≈ 195 trades, so power is ≈ 25–33 % at break-even.
- After a fall IV is up, so the CE is bought rich (vega).
- A1 itself does not recommend it. Not registered; no α.

## 7. Prior (honest)
- **Belief about the effect:** no usable effect (ρ ≈ 0) ≈ 70 %; a real but sub-break-even effect (ρ 0.03–0.08) ≈ 25 %;
  ρ ≥ 0.09 (BA ≥ 0.555 at |z| ≥ 1) ≈ 3–5 %.
  - This is lowered by AM's non-supportive reading on overlapping days, AC and BB at chance, R2 / R3 (options price
    information within seconds), and noisy last-trade IV.
- **P(dev pass)** ≈ 0.70 × 0.085 + 0.25 × ≈ 0.25 + 0.04 × ≈ 0.65 ≈ **12–15 %**.
- **P(validation SKILL PASS)** ≈ **2 %**, and **P(MONEY PASS)** ≈ **1 %**. Even then, profit is not proven.

## 8. Verdict table
| # | Claim | Verdict | Evidence |
|---|---|---|---|
| V1 | C1 is untested "at any horizon" | **REFUTED in part**: AM read a residual-sign proxy on May–Aug Breeze (not supportive). The residualised 30-min form is new | SR:3119–3124 |
| V2 | C1's residualisation is look-ahead-free as drafted | **CONFIRMED** for fit timing (previous days only). **REFUTED** for the strike / F definition (F-ATM coverage, multi-strike F) → fixed by F1 / F2 | §2.2; `history_bench.py:71` |
| V3 | Vega drag makes premium accuracy < index accuracy overall | **UNVERIFIED**. It cancels in trade-vs-FADE and in index direction; by side it hurts PE and helps CE | §2.3 |
| V4 | Dev supply ≈ 300 trades | **REFUTED**: ≈ 215 after the 20-day warm-up and removing expiry days | §2.2 F8 |
| V5 | 2024–25 validation can detect a break-even effect | **REFUTED** (power 0.41 at α 1.25 %); it detects BA ≥ 0.58 with ≈ 0.75–0.83 | §4.3 |
| V6 | HP-15's 1.25 % returns to the pool | **CONFIRMED** (ruling): never spent | §4.2 |
| V7 | The F-vs-spot ATM issue changes a cycle-6 conclusion | **REFUTED**: p\* ≤ ≈ 0.01, labels and wording only | §5 |
| V8 | C2 merits a test | **REFUTED** | §6 |

## 9. Recommendations (ranked)
1. **Commit §3 as the C1-DEV pre-registration before any code is written.** A3 builds it with synthetic-data tests;
   A5 does QA; it runs once, after 15:45 or before 09:00.
   - Value: a cheap closure at ≈ 85–88 % odds, or a filtered candidate.
   - Cost: about 1 build session.
   - Risk: low (no α, dev data only).
2. **Apply the §5 record corrections** to the STRUCT-L1 summary, the registry row and my cycle-6 F7. Cost: minutes.
3. **Reserve no validation α until a dev PASS.** If C1 passes, register at 1.25 % and tell the owner the power table
   (§4.3) before he spends download batches.
4. **Do not reorder the downloads for C1 alone.**
5. Reject C2 and close it in the registry, one line.

## 10. Data and files read
- **Docs:**
  - A1 cycle-7 and A2 cycle-7 reports;
  - `TEAM_RULES.md`, `DATA_ACCESS_RULES.md`;
  - `FAILED_EXPERIMENTS.md`, `EXPERIMENT_REGISTRY.md`;
  - my cycle-6 STRUCT-L1 review;
  - `SCALP_RESEARCH.md`: lines 534–575 (T), 840–860 (Y), 1680–1700 (AC), 2905–2930 (AL), 3070–3135 (AM), 4127–4145
    (AW), 4267–4290 (AZ), 4304–4368 (BB), plus a grep for IV terms.
- **Code:** `ml_pipeline/history_bench.py:71–90`, `ml_pipeline/research/struct_l1/step.py:301–330` and a grep of
  lines 8–28 and 200–205.
- **Results:** `data/research_struct_l1/report.json`, keys and per-day entry counts only (an existing result file, no
  new statistic).
- **No market data** (Breeze, recorder, DB) was opened. No protected path was touched.

## 11. Limitations
- The gate pass rates come from a stylised Gaussian simulation: move SD 37, day-drift SD 7.4, R − W ≈ 30. Real tails,
  noisy IV and regime shifts will change them (UNVERIFIED).
- The calendar-τ drift magnitudes are my arithmetic, not measured.
- The F-vs-spot bound uses D2 strike differences and cycle-6 random-net offsets. An exact spot-ATM D1 rerun was not made
  (single-run rule).
- The prior is judgement.
- The 2024–25 ETA, the spreads and the 2027 holidays are UNVERIFIED.
