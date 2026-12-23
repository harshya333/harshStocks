# A1, cycle 9: new mechanism search for 2–20 min nearest-ATM CE/PE buying (17 Dec 2026)

Agent 1 (Quant Research).
- Timeline (shell `date`): start 14:49 IST. Reading and web research only until 15:45. Descriptive job 15:45–15:59 IST
  (`nice -n 10`). Analysis 15:59–16:06 IST. Report written about 16:10 IST.
- Repository HEAD at writing: `85aaf4a`.
- I edited no project file except this new report. I started or stopped no process except my own scratch jobs, and I
  opened no protected data (§5).

## 1. Summary
1. **None qualifies.** I found two mechanisms that are new against the registry, the failure list, the queue and A1
   cycles 1–8. I checked both on development data, and both are null for a buyer. No pre-registration is proposed.
2. **H9a, clock-tick flow.** Retail and institutional algorithms fire at round clock times (hh:00/15/30/45).
   - Hypothesis: their crossing orders push the ATM premium, and the push reverts. The losers would be the scheduled
     algorithms that pay the impact.
   - The activity spike is real: in the 35 s around a tick, |ΔF| is +0.89 index points larger than at off-tick
     times (95 % CI [+0.70, +1.08]).
   - It carries no premium dislocation: the straddle change is −₹0.03 [−0.08, +0.03].
   - What follows a tick is the same as off-tick: random-side net −₹1.46 to −1.62 a unit, against −₹1.50 to −1.62.
3. **H9b, strike-switch re-centring.** When the nearest ATM strike changes, re-centring short-straddle algorithms
   would sell the new ATM.
   - Hypothesis: the new ATM's IV dips, then recovers (a vega gain for the buyer). The losers would be the
     re-centring sellers.
   - Over 2,325 switches there is no IV kink at the new strike: switch − control is 0.00–0.01 vol pt, against
     0.127 vol pt needed.
   - There is no IV recovery afterwards.
   - The random-side net is −₹1.33 to −1.42 a unit. That is about ₹0.13 better than controls at 10 min (CI
     [+0.03, +0.24]) because switches come in more volatile spells (R4), but it is still deeply negative.
4. **Break-even** (`costs.py`, 17 Dec charges, STT 0.15 %, ATM ≈ ₹150, spread ₹0.40):
   - The round trip is **₹1.48 a unit (₹96 a lot)**, or ≈ 3.0 index points at Δ 0.5.
   - On my control rows the needed direction hit-rate is **0.71 / 0.64 / 0.59 / 0.57 at 2 / 5 / 10 / 20 min**.
5. R9 holds again, now conditional on clock ticks and on strike switches. I recommend registering nothing.

## 2. Findings with evidence

### 2.1 Break-even
Command, run from the live root:

`PYTHONPATH="ml_env/Lib/site-packages;." python -c "from ml_pipeline.costs import charges_per_unit as c; ..."`
(entry = p + spread/2, exit = p − spread/2, day 2026-12-17)

| ATM premium ₹ | Spread ₹ | Charges ₹/unit | Total ₹/unit | Index points at Δ 0.5 |
|---|---|---|---|---|
| 120 | 0.40 | 1.009 | 1.409 | 2.82 |
| **150** | **0.40** | **1.080** | **1.480** | **2.96** |
| 180 | 0.40 | 1.150 | 1.550 | 3.10 |
| 60 (expiry-day contract) | 0.15 | 0.868 | 1.018 | 2.04 |
| 30 (expiry-day contract) | 0.10 | 0.797 | 0.897 | 1.79 |

**Needed hit rate from the data.** These are the 2,979 off-tick control rows of §2.2, with entry at the close + ₹0.20
and exit at the close − ₹0.20. The approximation is p\* = 0.5 + cost / (2·E|leg gross|), with symmetric win and loss
sizes (`c9_analyse.log`, last block).

| Hold | E\|leg gross\| ₹ | Cost incl. spread ₹ | p\* |
|---|---|---|---|
| 2 min | 3.47 | 1.45 | 0.709 |
| 5 min | 5.23 | 1.45 | 0.639 |
| 10 min | 7.83 | 1.45 | 0.593 |
| 20 min | 10.92 | 1.45 | 0.566 |

This is consistent with R1 (59–79 %).

**Vega route.** The cycle-8 figure applies: ≥ 0.127 vol pt of ATM IV gain within the hold, before theta
(`2026-12-16_A1_cycle8_research.md` §2.2).

### 2.2 H9a — clock-tick flow (new; descriptive only)
**Mechanism and literature**
- Trading activity spikes by about 20 % at regular 5/10-minute marks. Broussard & Nikiforov 2014, "Intraday
  periodicity in algorithmic trading", JIFMIM 30 ([RePEc](https://ideas.repec.org/a/eee/intfin/v30y2014icp196-204.html);
  [CFA digest](https://rpc.cfainstitute.org/research/cfa-digest/2014/07/intraday-periodicity-in-algorithmic-trading-digest-summary)).
- Crypto futures show bursts and order-flow / return dependence at quarter-hour openings ("The Quarter-Hour Effect",
  [arXiv 2607.09426](https://arxiv.org/abs/2607.09426); abstract only, the sign of the effect is not stated there).
- Fix-time price pressure with a short reversal: the FX 4 pm fix (Evans et al., FCA Occasional Paper 46,
  [FCA](https://www.fca.org.uk/publications/occasional-papers/occasional-paper-no-46-fixing-fix-assessing-effectiveness-4pm-fix);
  Panagiotou, [EFMA PDF](https://www.efmaefm.org/0efmameetings/efma%20annual%20meetings/2017-athens/phd/The%20WMR%20Fix%20and%20its%20Impact%20on%20Currency%20Markets%20-%20Panagiotou.pdf)).
- Inventory-driven option price impact that reverts: Muravyev 2016 JF (cited in cycle 8).
- Indian retail algorithms are built around fixed clock entries, for example the "9:20 straddle" and 9:21 Tradetron
  strategies ([AlgoTest](https://algotest.in/blog/the-920-straddle-strategy-defined)). SEBI's retail-algo framework
  became fully mandatory on 1 Apr 2026 ([Business Standard](https://www.business-standard.com/markets/news/sebi-extends-retail-algo-trading-framework-rollout-to-2026-125093000956_1.html)).
  I found no study of the effect of clock-time entries on the NIFTY ATM premium.

**Why H9a is new**
- HP-15 / C15 tested whether a 15-minute slot repeats its **direction across days**.
- H9a tests a **seconds-scale premium dislocation at the tick itself and its reversion**.
- 09:20 and the opening are excluded (do-not list, AB / C13).

**Method** (`c9_desc.py`, part A)
- Days: 140 allowed non-expiry Breeze days.
- Ticks: hh:00/15/30/45 from 09:45 to 15:00 (2,986 rows). Controls: hh:07/22/37/52 (2,979 rows).
- K = 50·round(F/50) at T−10 s, where F is the project's synthetic forward.
- Impact = straddle (C+P) change from T−5 s to T+30 s.
- Then buy each leg at T+30 s at the close + ₹0.20, sell at T+30 s+h at the close − ₹0.20, less dated charges.

**Key output** (`c9_analyse.log`). Day-bootstrap CIs use 2,000 resamples, seed 7.

| Measure | Tick | Off-tick | Tick − off-tick [95 % CI] |
|---|---|---|---|
| \|ΔF\| T−5 → T+30 s (pts) | 4.66 | 3.77 | **+0.89 [+0.70, +1.08]** (activity spike is real) |
| Straddle change T−5 → T+30 s ₹ | −0.021 | +0.007 | −0.03 [−0.08, +0.03] (no dislocation) |
| Straddle change next 5 min ₹ | −0.014 | −0.093 | +0.08 [−0.08, +0.23] |
| Random-side net 5 min ₹/unit | −1.460 | −1.498 | +0.04 [−0.04, +0.12] |
| Random-side net 20 min ₹/unit | −1.617 | −1.624 | +0.01 [−0.08, +0.09] |

Further output:
- **By slot:** the random-side net at 10 min is −₹1.19 to −1.88 in every slot.
- **15:00 slot:** the only large tick dislocation is 15:00 (straddle −₹0.83, |ΔF| 9.5 pts). That is the
  closing-window family (BQ, BR, rejected fixed 15:00–15:25 drift), not new.
- **By month:** tick − off-tick straddle impact is −0.18 to +0.10, with no consistent sign.
- **Largest tick dips:** in the bottom decile of tick impact (pooled cut, ≤ −₹1.30, n 304), the straddle recovers
  +₹0.35 / +0.46 / +0.54 / +0.09 at 2 / 5 / 10 / 20 min. The random-side net is still −₹1.32 / −1.26 / −1.22 / −1.45.
- A single leg gets about half of a straddle rebound. To pay, the rebound would need to be ≈ ₹3 at ATM. The largest
  observed is ₹0.54.

**Verdict: REFUTED as a buyer edge** on development data.

### 2.3 H9b — strike-switch re-centring (new; descriptive only)
**Mechanism and literature**
- End-user demand raises the price of the demanded option and of options whose unhedgeable parts covary with it.
  Selling pressure does the reverse. Garleanu, Pedersen & Poteshman 2009 RFS ([NBER w11843](https://www.nber.org/papers/w11843)).
- MM inventory impact reverts (Muravyev 2016).
- Indian retail short-straddle algorithms re-centre or "shift strikes" when the index moves (AlgoTest
  [short straddle](https://algotest.in/blog/short-straddle-strategy/); Tradetron listings with an "adjustment
  feature"). That they re-centre **at the switch** is practitioner material only and **UNVERIFIED**.
- Prediction: the new ATM's IV dips relative to its neighbours at the switch and recovers within minutes. The buyer
  of either leg collects the vega.

**Why H9b is new**
- Cycle 8 (H8b) conditioned on past ATM-IV changes on a fixed 5-minute grid.
- H9b is an event-time, strike-specific test: the kink relative to K±50, at the moment the nearest strike changes.
- The decision is known at decision time (the new strike has held for 10 s; the old one had held ≥ 60 s), so there
  is no R7 problem.

**Method** (`c9_desc.py`, part B)
- 2,325 switches, 09:45–15:00, at most one every 5 min.
- 5,243 controls: a 5-min grid from 10:00 to 14:40 with no strike change in the prior 120 s and ≥ 120 s from any
  switch.
- IV is the mean of the Black-76 IVs of the CE and PE on 15-s trailing medians.
- Kink = IV(K) − mean(IV(K−50), IV(K+50)).
- Each leg is bought at s+1 at the close + ₹0.20.

**Key output** (IV in fraction units: 0.0001 = 0.01 vol pt)

| Measure | Switch | Control | Switch − control [95 % CI] |
|---|---|---|---|
| ATM IV at entry | 0.1414 | 0.1303 | (switches sit in more volatile spells, R4) |
| Kink at entry | −0.0001 | −0.0002 | 0.0000 [0.0000, 0.0001] (no dip) |
| IV change +5 min | 0.0000 | −0.0001 | 0.0001 [0.0000, 0.0001] |
| IV change +20 min | −0.0003 | −0.0002 | −0.0001 [−0.0002, 0.0000] |
| Random-side gross 10 min ₹ | +0.121 | −0.040 | — |
| Random-side net 10 min ₹/unit | −1.350 | −1.484 | +0.13 [+0.03, +0.24] |
| Random-side net 20 min ₹/unit | −1.416 [−1.59, −1.20] | −1.478 [−1.62, −1.33] | +0.06 [−0.11, +0.22] |

Further output:
- Needed: +0.00127 IV (0.127 vol pt). The observed recovery is ≤ 0.0001, more than 10× too small.
- **By direction at 20 min (net ₹/unit):**
  - Up-switch (n 1,100): CE −0.72, PE −2.09.
  - Down-switch (n 1,225): CE −1.20, PE −1.65.
  - The momentum leg (CE after an up-switch, PE after a down-switch) averages ≈ −1.19.
  - Every split is negative.
- **By month:** the random-side net at 20 min is −0.83 to −1.72 in all 8 months.

**Verdict: REFUTED.** There is no re-centring IV footprint at all. The small net improvement against controls is the
volatility state (R4), not a dislocation, and it stays ≈ ₹1.35 below zero.

### 2.4 Other angles examined (not tested with data)
See the table in §3.

## 3. Angle table with verdicts

| # | Angle (mechanism: who loses) | Literature / source | Overlap check | Verdict |
|---|---|---|---|---|
| H9a | Clock-tick algo flow dislocates the ATM premium, then reverts (scheduled algos pay impact) | Broussard & Nikiforov 2014; arXiv 2607.09426; FX-fix reversal (FCA OP 46, Panagiotou); Muravyev 2016 | New (HP-15 is direction across days) | **REFUTED** (§2.2): spike in \|ΔF\| real, no premium dislocation, nets −1.46..−1.62 |
| H9b | Strike-switch re-centring sellers depress the new ATM IV (demand pressure, GPP 2009) | GPP 2009 RFS; Muravyev 2016; AlgoTest / Tradetron (practice) | New (H8b is a grid, not event-time and strike-specific) | **REFUTED** (§2.3): kink and IV recovery ≈ 0; nets −1.33..−1.42 |
| 3 | Broker auto square-off (15:10–15:25) forces retail option sales | none | Already rejected in A1 cycle 1 (BQ window) | Rejected (duplicate) |
| 4 | Retail premium stop-loss cascades at round premium levels (₹50 / ₹100) | Osler-type, FX only | A fade of a premium move = a fade of an index move (AU, H3, V) plus BD's round-level family | Rejected (do-not / failed family, R7) |
| 5 | Equity MF 15:00 NAV cut-off: managers deploy cash at the close | none found | Closing-auction family (BQ, BR: derivatives already price it) | Rejected |
| 6 | SEBI intraday position-limit snapshots (random times, ≥ 4 a day) force trimming | SEBI 2025 circular (**UNVERIFIED** detail) | Snapshot times are random, so there is no clock to trade; no direction sign | Rejected |
| 7 | F&O pre-open / opening auction | — | Opening (AB, do-not list); futures out of scope | Rejected |
| 8 | Passive or limit exit to save half the spread | — | Part W family; a cost cut alone cannot beat R9 (gross ≈ 0) | Rejected |
| 9 | Multi-lot sizing to dilute brokerage | `costs.py` (brokerage per order) | Lowers the hurdle only; R9 gross ≈ 0 (AY conclusion) | Not a hypothesis |
| 10 | Option price-band (DPR) hits on fast moves give a stale premium | — | Rare in NIFTY ATM (**UNVERIFIED**); R3 / R6 | Rejected (no sample) |

## 4. Recommendations (ranked)
1. **Register nothing from cycle 9.**
   - Add H9a and H9b to EXPERIMENT_REGISTRY / FAILED_EXPERIMENTS as descriptive nulls (root cause R9; for H9b also R4).
   - EV 0, cost a few minutes, risk 0.
   - The 2024–25 non-expiry α stays unspent.
2. **Treat "event-conditioned vega" as closed** for the 7-DTE ATM. Three independent conditioners (past ΔIV in
   cycle 8, clock ticks, strike switches) all leave IV changes ≥ 10× below the 0.127 vol-pt hurdle.
3. **Draft pre-registration: none qualifies.** No candidate earned one. The only remaining routes are a genuine
   direction edge with p\* ≥ 0.57–0.71 (R1/R2 say none exists at 2–20 min) or the 0-DTE cost structure (cycle 2,
   0DTE-S0, already in progress).

## 5. Data read
**Loaded**
- `data/breeze_1s/<day>/CE_*.csv.gz` and `PE_*.csv.gz` through `history_bench.read_day` (FUT never opened).
- Days: the 140 non-expiry complete weekday days 2026-05-14 .. 2026-12-04. This is the same list as cycle 8, copied
  to `c9_days.json`, and the script asserts the date range.
- Expiry-day folders were not in the list.

**Not touched**
- Nothing before 2026-05-14.
- `history_bench_ext`, `breeze_bm`, recorder data and anything from 16 Dec 2026 on.
- The DB.

**Docs and code read**
- TEAM_RULES, DATA_ACCESS_RULES (with its Correction).
- EXPERIMENT_REGISTRY, FAILED_EXPERIMENTS, CANDIDATE_QUEUE.
- A1 cycle 1 / 2 / 3 / 7 / 8 angle tables.
- SCALP_RESEARCH Part AY.
- `costs.py`, `history_bench.py`, `outcome_ledger.second_grid`.

**Scratch**
Folder: `C:\Users\HarshadP\AppData\Local\Temp\claude\s\755802216070\scratchpad\agents\A1\`

Files: `c9_desc.py`, `c9_analyse.py`, `c9_days.json`, `c9_run.log`, `c9_analyse.log`, `c9_out_A.pkl`, `c9_out_B.pkl`.

Commands:
- `PYTHONPATH="ml_env/Lib/site-packages;." nice -n 10 python <S>/c9_desc.py <S>/c9_days.json <S>/c9_out.pkl` (15:45–15:59 IST)
- `... python <S>/c9_analyse.py <S>/c9_out_A.pkl <S>/c9_out_B.pkl` (15:59–16:06 IST)

## 6. Limitations
- **Fills.** Fills are 1-s bar closes ± ₹0.20, not real quotes. The measured ATM spread is ≈ ₹0.40–0.50, so real nets
  would be the same or worse.
- **Timing.** 1-s bars cannot see impact inside a second (R6). A dislocation that lasts under 1–2 s would be missed,
  but it could not be traded on this feed anyway.
- **No volume.** I did not read Breeze bar volume. "Activity spike" is measured as |ΔF| only.
- **H9b IV inputs.** IV uses calendar time and no rates. The neighbour strikes need to exist in the folder, so the
  kink has n = 1,846 of 2,325 switches.
- **Tick-dip decile.** Its cut is pooled (in-sample). That is acceptable for a null; it would be look-ahead for a rule.
- **Literature.**
  - Read from abstracts and summaries only (arXiv 2607.09426, GPP 2009, FCA OP 46).
  - The re-centring practice of Indian algorithms is practitioner material, **UNVERIFIED** as to size or timing.
- **Data period.** Development data only (May–Dec 2026, 7-DTE contracts). Expiry-day (0-DTE) contracts were not
  examined; cycle 2 covers them.
