# A3 cycle 4: novelty audit of the "net-ATM-premium model with cost-aware abstention" (16 Dec 2026, 11:43–11:50 IST by shell `date`)

Market open: reading and reasoning only. No market data loaded, no model fitted. Only result JSONs and code were read.

## 1. Summary
- **Verdict: tested in substance. No new model is justified.**
- **Part AX** (10 Dec) already tested the core of my cycle-1 specification:
  - label: realised nearest-ATM CE and PE net at fixed 2/5/10/15/20-min holds, no stop;
  - inputs: options-only (34 inputs from the put-call-parity forward F, no futures);
  - model: two regressors (CE net, PE net); trade the better side only when its prediction is > 0, else NO TRADE;
  - walk-forward by month, against RANDOM / always-CE / always-PE on the same rows.
  - Result: **NO_GO at every horizon**. The model was worse than or equal to RANDOM on the same rows: edge −₹0.16 / −0.01 / −0.24 / −0.26 / −0.34 a unit at 2/5/10/15/20 min.
- The parts AX lacked were tested elsewhere, each with a null result:
  - stricter abstention: AW top-decile (M1-top) and AL's day-bootstrap 95 % lower bound on real ATM nets;
  - a low-capacity model: AL ridge and AR logistic regression;
  - longer holds: AZ;
  - a volatility subset, non-overlapping: AY.
- **What is still different:** 2026 STT (0.15 %), non-overlapping trades, n fixed in advance, Sep–Nov months, and a per-row calibrated lower bound. Each of these can only remove false positives or raise costs. None of them adds information. The expected output is NO TRADE nearly always, which AL already showed is the right answer.
- My cycle-1 recommendation 2 (§2.4 spec) is therefore **withdrawn as a new experiment**. The clean 2024–25 non-expiry α stays with AJ-T / HP-15.

## 2. Findings with evidence

### 2.1 The design being audited (my cycle-1 spec, `2026-12-16_A3_models.md:105–123`)
| # | Element |
|---|---|
| D1 | Label: realised net ₹/unit of buying the nearest-ATM CE and PE at a fixed hold (ask in, bid out), charges by date |
| D2 | Inputs: index / options only, causal, no futures |
| D3 | Model: two calibrated, low-capacity regressors (or quantile models) for E[net_CE \| x] and E[net_PE \| x] |
| D4 | Abstention: trade only if the calibrated lower bound of the better side is > 0. NO TRADE by default |
| D5 | Monthly walk-forward, ≥ 6 test months, every month reported |
| D6 | Baselines on the same rows: RANDOM, always-CE, always-PE, month drift |
| D7 | Non-overlapping trades; n fixed beforehand from n = 6.18·σ²/δ²; one primary horizon |

### 2.2 Closest Parts and exactly how each differed
| Part | D1 label | D2 inputs | D3 model | D4 abstention | D5/D6 evaluation | Verdict (evidence) |
|---|---|---|---|---|---|---|
| **AX** (10 Dec) | **Same**: ATM CE and PE net at 2/5/10/15/20 min, no stop. Entry close + ₹0.15, exit close − ₹0.15 (floor 0.05). Charges from `orderflow_features.charges_per_unit`, STT **0.10 %** (`orderflow_features.py:82`), 65 units | **Same class**: 34 AW inputs from the synthetic forward F (options-only, put-call parity; SCALP_RESEARCH.md:2542) | LightGBM, 200 trees, 31 leaves, min 100 per leaf (`model_v2.py:30`). Moderate capacity, uncalibrated | Point prediction of the better side > 0 (`model_v2.py:211–215`, thr 0). Cost-aware through the net label, but **no lower bound** | Monthly expanding walk-forward; test Jun/Jul/Aug, primary Jul+Aug. **76 days** (≤ 31 Aug). Baselines RANDOM, CE, PE, MOM, REV, RV_HIGH on the same rows. Rows every minute, **overlapping**; gate ≥ 100 trades, bootstrap 1 % | **NO_GO, all horizons.** M1 Jul+Aug: −1.290 (847 trades), −1.225 (4,555), −1.493 (8,715), −1.522 (10,162), −1.621 (10,597). Edge vs RANDOM on the same rows: −0.155 / −0.011 / −0.244 / −0.258 / −0.336 (`premium_dev_result.json`). Unconditional random side −1.28 to −1.39 |
| **AW** (10 Dec) | Part Z 5-min label **with an index stop** (+40 / −15) | Same 34 inputs | Same LightGBM | M1: > 0. **M1-top: only above the 90th percentile of out-of-fold predictions** (inner monthly walk-forward) | As AX; plus M2: direction AUC given a big move | **NO_GO.** M1: 4,072 trades, −1.355, edge +0.014. M1-top: 117 trades on 23 days, −1.299, boot5 −3.31, Jul −2.29 / Aug −0.10. Direction AUC given a move 0.508 / 0.475 / 0.497 (`dev_result.json`) |
| **AZ** (10 Dec) | AX labels at 30/60/90/120 min | Same | Same | > 0 | As AX | NO_GO at every horizon (M1 −1.17 to −2.03; SCALP_RESEARCH.md:4278–4285) |
| **AY** (10 Dec) | AX label, 15 min, side-agnostic (CE+PE)/2 | rv300 only | Rule, no model | Trade only when rv300 ≥ the causal 90th percentile | **Non-overlapping**, by month | Stage 1 FAIL: 136 trades, −0.24, −0.86 without the 3 best days (SR:4249–4253). The AX "RV_HIGH" lead came from overlapping rows |
| **AL** (9 Dec) | Money = real ask/bid ATM CE/PE net, full charges. The **model's target is the index move** (30–300 s) | Recorder index / options / stocks (FUT and VIX rows dropped; SR:3052) | **Ridge α = 1 (low capacity)** | **Cost-aware lower-bound gate: a cell opens only if the day-bootstrap one-sided 95 % lower bound of the real net is > 0.** NO TRADE by default | Walk-forward by day, 8 test days, recorder | No edge; the one open cell was a rule defect (1 day). **NO TRADE rows lost −1.26 / −1.14 / −1.05 / −1.26 at 30/60/120/300 s** (SR:3043–3050). Ridge accuracy at 300 s: 0.522 vs 0.594 needed (SR:2928) |
| **AR** (10 Dec) | Barrier label +12 / −8 on F, 600-s time stop; money = net | Options + Angel 1-min ATR + VIX | **Logistic regression** and LightGBM | Quantile thresholds q 0.5–0.9 | Monthly walk-forward Jun/Jul/Aug | NO_GO: LR AUC 0.54; best LR variant −1.56 (q 0.8); no month > 0 in any variant (SR:3812–3826) |
| **V** (7 Dec) | Binary: P1 trade net > 0, ±10 barrier, 5 min | **Futures returns** + Angel 1-min + option | LightGBM + logistic | Probability ≥ 0.55 / 0.60 | Daily walk-forward; P1 triggers only | FAIL (direction after a burst ≈ 50 %) |
| **AE** (8 Dec) | Index direction on "clean" rows chosen by the future | Recorder option-chain inputs | LightGBM | \|p − 0.5\| ≥ 0.05 in the pipeline view | Forward accuracy, not money-first | Running; 0.385 over 3 counted sessions |
| **M** (25 Nov) | Barrier ₹10/15/20 on a **modelled** Black-76 premium | Angel 1-min index | LightGBM | Fixed probability thresholds | Walk-forward blocks of 20 sessions | FAIL: 0 trades; AUC 0.74 = volatility |

### 2.3 Residual differences between my spec and AX ∪ AW ∪ AL ∪ AR, and why none is a new reason
FAILED_EXPERIMENTS.md:6–7: "New data counts as a new reason; new parameters do not."

1. **Calibrated per-row lower bound (D3/D4) instead of a point estimate.**
   - Abstention can only choose a subset of rows. A subset can beat the base rate only if the model ranks rows by future net better than chance, out of sample.
   - The record shows no such ranking at ≥ 2 min:
     - AX edge vs RANDOM is ≤ 0 at every horizon;
     - AW's top decile: 117 trades at −1.30;
     - AR's low-capacity LR at q 0.9: −1.67;
     - AL ridge: 0.52 at 300 s;
     - direction AUC given a move: 0.48–0.51.
   - A calibrated model with no ranking skill predicts about the unconditional net (≈ −₹1.3 a unit) on almost every row. Its lower bound is then never above 0, so the output is NO TRADE.
   - AL already measured NO TRADE as reliably right (its NO TRADE rows would have lost −₹1.05 to −1.26 a unit).
   - For the lower bound to clear zero, the conditional gross would have to exceed the ≈ ₹1.3–1.4 round trip. That needs side accuracy of 0.64 / 0.60 / 0.59 at 5 / 10 / 15 min (my cycle-1 measurement, `A3_models.md:80–82`). The best measured is 0.52–0.54.
2. **Low capacity (D3).** This removes overfitting, which explains why AX was *below* RANDOM. It cannot create information the inputs lack. Low-capacity versions were run: AL ridge and AR logistic. Both were null.
3. **Dated / today's STT 0.15 % (D1).** AX used 0.10 %. The correct 2026 rate (`costs.py:24`) adds 0.05 % of the exit premium, ≈ ₹0.05–0.10 a unit at ₹100–200. This makes every AX number slightly worse.
4. **Non-overlapping trades and n fixed in advance (D7).** These lower the false-PASS rate. They cannot turn −₹1.2 into a positive number. AY did the non-overlapping version of the only AX lead: −0.24.
5. **Sep–Nov months (D5, 132 days instead of 76).**
   - This is "more of the same data", not a new information source.
   - Those 56 days were already opened by BF, BK and BQ, and by my cycle-1 fixed-horizon table.
   - The random side there is −₹1.35 to −1.47 (`A3_models.md:131`), the same fair-bet picture (R9).
   - Always-CE drift ranges from −₹0.16 (Sep) to +₹1.16 (Nov) at 10 min (`A3_models.md:94–96`). Adding these months mainly adds R5 drift that a side model would learn as a fake edge.
6. **Clean confirmation set.** The design would spend α on the 2024–25 non-expiry 1-s files that AJ-T (2.5 %) and HP-15 (1.25 % proposed) need (A1 cycle 3 §5; A4 cycle 2 §7). With a prior close to zero, that α is better kept for them.

**Plain answer to the brief's question:** yes, it has been tested in substance.
- **Part AX** tested the label, the inputs, the side-choice regressors, the monthly walk-forward and the same-row baselines. Verdict: NO_GO, with no edge over RANDOM.
- **Parts AW (M1-top) and AL** tested the cost-aware abstention: null, and NO TRADE confirmed.
- **Parts AL and AR** tested the low-capacity models: null.
- **AZ and AY** covered longer holds and the volatility subset: null.
- No new model is justified.

## 3. Verdict table
| Claim | Verdict | Evidence |
|---|---|---|
| A net-ATM-premium CE/PE model with options-only inputs and a monthly walk-forward has been tested | CONFIRMED | Part AX, SR:4188–4223; `premium_dev_result.json` |
| AX's model beat RANDOM on the same rows at any horizon | REFUTED (edge −0.34 to −0.01) | `premium_dev_result.json` → `models[h].primary.edge_vs_random` |
| Cost-aware abstention (a lower bound on real nets > 0) has been tested | CONFIRMED (AL; AW M1-top as a top-decile variant) | SR:2950–2975, 3004–3050; `dev_result.json` M1_top |
| Low-capacity models were tried on this question | CONFIRMED (AL ridge, AR logistic) | SR:2920–2933, 3812–3826 |
| AX's inputs contain no futures | CONFIRMED (F = median over strikes of K + C − P; FUT never read) | SR:2542–2548; `premium_paths.py:21–43` |
| AX's costs used today's STT | REFUTED (0.10 %, so AX understates costs by ≈ ₹0.05–0.10 a unit) | `orderflow_features.py:82` vs `costs.py:24` |
| An exact replica with every D1–D7 element has been run | REFUTED (per-row calibrated lower bound, Sep–Nov months, STT 0.15 %, non-overlap and fixed n were never combined) | §2.3. Judged not a new reason |

## 4. Recommendations (ranked)
1. **Do not build or register the model.**
   - Value: avoids an experiment whose expected output is NO TRADE (TOO_FEW), and keeps the 2024–25 α.
   - Cost: none. Risk: a tiny false negative, bounded by AX / AW / AL / AR.
   - If the owner still wants it run on the allowed bench as a check, my honest PASS prior is **≤ 1 %**. More than 90 % of the time it would abstain on nearly every row.
2. **Registry line** (for the Project Owner to add): "A3-C4 net-ATM premium model with cost-aware abstention: NOT RUN, covered by AX / AW / AL / AR / AY / AZ (R2, R9)."
   - Value: stops a fifth rediscovery. Cost: 1 minute.
3. **Mark my cycle-1 recommendation 2 (`A3_models.md:192–193`) as superseded** by this audit.
   - The §2.4 spec stays valid as the *minimum standard* any future model must meet. It is not itself a new hypothesis.
4. **What would count as a genuinely new reason** (none is known today):
   - an information source not used by AX / AW / AL with a measured, futures-free, causal premium-direction signal at ≥ 5 min above ≈ 0.59;
   - or a real 0-DTE fair-bet break, which A1's H0DTE-V / Step 0 is already checking.
   - Until one exists, A3 has no model to propose.

## 5. Data and files read
- Docs:
  - `docs/agent_reports/TEAM_RULES.md` and `DATA_ACCESS_RULES.md` (with the correction);
  - `2026-12-16_A3_models.md` §2.4–6, `2026-12-16_A3_cycle3_step0_build.md`;
  - `2026-12-16_A1_cycle3_research.md` (power, §5 HP-15), `2026-12-16_A4_cycle2_ajt_review.md` §7;
  - `docs/FAILED_EXPERIMENTS.md`, `docs/EXPERIMENT_REGISTRY.md`;
  - `docs/SCALP_RESEARCH.md`: Part headings (all), Parts M, V, AE, AI (data section), AL, AR (pre-registration and result), AW, AX, AY, AZ.
- Code (read only):
  - `ml_pipeline/research/model_v2/premium_paths.py`, `model_v2.py` (LGB settings, `decide`, folds);
  - `ml_pipeline/orderflow_features.py:78–82` (charges), `ml_pipeline/costs.py:5–74` (dated STT), `ml_pipeline/config.py:42` (lot 65).
- Result files (read only): `ml_pipeline/research/model_v2/premium_dev_result.json`, `dev_result.json`.
- **No market data of any kind was opened.** No protected folder was touched; nothing from 16 Dec was read.

## 6. Limitations
- The AX / AW numbers come from 76 May–Aug days, overlapping minute rows and STT 0.10 %. I did not re-run them on 132 days (market hours, and not justified). The Sep–Nov statement rests on my cycle-1 random / CE / PE table, not on a model run.
- "≤ 1 % PASS prior" and "> 90 % abstain" are judgments from the evidence above, not a simulation. They are **UNVERIFIED** as numbers.
- AL's lower-bound gate ran on 8 recorder days with an index-move target and cell-level (not row-level) bounds. It is the closest test of D4, not an identical one.
- Breeze spreads in AX are synthetic (±₹0.15). Real spreads (A4: ±₹0.20) would make the results worse, not better.
