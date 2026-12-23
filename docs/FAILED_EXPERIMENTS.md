# FAILED_EXPERIMENTS.md — what failed, why, and what it taught

Last updated: 15 Dec 2026, 16:55. Full pre-registrations and results: `docs/SCALP_RESEARCH.md` (Part letter).
Narrative: `docs/RESEARCH_LOG.md`. Retired code: `ml_pipeline/retired/` (nothing deleted).

**Rule:** do not rerun any of these, or a close variant, without a genuinely new reason, written down first. New
data counts as a new reason; new parameters do not.

## 1. Cross-cutting root causes (read this first)

| # | Root cause | Evidence | Consequence for any new idea |
|---|---|---|---|
| R1 | **Cost hurdle.** An ATM CE/PE round trip (spread about ₹0.50, charges, slippage, theta) needs 59–79 % direction accuracy at a 2–10 minute horizon. | Parts H, AL, Z; break-even tables in H and L | A 55 % signal loses money. Any candidate must state its break-even before it is tested. |
| R2 | **Direction is only predictable for seconds.** 54–60 % for 1 s to about 2 min, stable on 11 of 11 days, then about 50 %. **16 Dec red team (A4): this is the INDEX direction (options lead the index, R3); on the ATM premium it is 0.50–0.51 to 60 s; best side vs random +₹0.12–0.26 / unit gross at 1–2 min, net −₹1.08 to −1.26.** | Part AL diagnosis | The predictable window is shorter than the time costs need to be recovered. |
| R3 | **The index lags the ATM options by 1–5 s.** Order-flow signals predict the index but not the synthetic forward the buyer trades; they describe what is already priced. | DIRECTION_RESEARCH.md (7 Dec), Part AN `lead_chg5` | Measure every direction signal on the forward / premium, not on the index LTP. |
| R4 | **Size is predictable, colour is not.** Volatility clusters (AUC 0.64–0.73; Part AS ρ 0.46–0.63); direction 46.6–53.2 %. | Parts M, X, AS, DIRECTION_RESEARCH | A model with a good AUC on "move" is usually measuring volatility. |
| R5 | **Regimes switch by month and cannot be predicted.** Effects appear and vanish (midday trend 0.573 → 0.498; opening clean-move share 1.5–6 % in Jun–Sep, 26–29 % in Oct–Dec). | Parts AB, AK | Any edge must hold in each month separately. |
| R6 | **The feed cannot see the inside of a second.** 1-s snapshots, one last trade per second among about 360 lots, LTP outside the quote 39 % of the time, whole-second timestamps, no aggressor flag. | Parts AL, AP audits | Microstructure ideas (queue, sweep, absorption, aggressor) cannot be built on this feed. |
| R7 | **Look-ahead and selection traps.** First-row bias toward fading (AC); confirmation that is known only after the fact (AP's 0.67 / 0.95 → AQ's coin flip); starts that sit at turns (AN 0.33). | Parts AC, AN, AP, AQ | Every event definition must be checked for being known at decision time. |
| R8 | **The premium does move; no rule captures it.** A hindsight exit would make +₹8.5–12.3 a unit; every fixed or rule exit lost ₹1.2–1.8. | Part AQ | Exits alone do not fix a coin-flip entry. |

| R9 | **The ATM premium is a fair bet before costs.** Over 2–20 minute holds, either side, any volatility state or days to expiry, the gross result is about zero; every rule's loss equals the round-trip cost (₹1.2–1.4 a unit at 1 lot). | Parts AW, AX, AY (76 Breeze days, real premium paths) | Only a genuine direction edge or a cost reduction can make buying pay; volatility timing alone does not. |

## 2. Failed or closed experiments

| Part | Date | Idea | Data | Result | Failure mechanism |
|---|---|---|---|---|---|
| H8 (A1 c8) | 16 Dec | ATM IV-shock continuation / reversal, 5–20 min buy | 140 Breeze dev days | Closed at the descriptive check (no IV predictability; all cells −₹1.18..−1.75 / unit) | R9: the premium stays a fair bet after an IV shock; R1 |
| B / D | 25 Nov | Five simple option-buying rules (H1 opening-range breakout, H2 momentum burst, H3 burst fade, H4 option-volume surge, H5 opening straddle), then round 2 variants H6–H7 | Angel 250 days + 30 sessions of real premiums | 0 of 5 passed (250-day nets −2.1 to −2.9 pts / trade); H6B −3.13 out-of-sample | R1: a random entry costs −2.0 to −2.3 pts / trade; no rule beat that reliably |
| M | 25 Nov | LightGBM on 1-minute candles | Angel 250 days | FAIL | R4: skill was volatility (ATR alone gave the same AUC) |
| N | 25 Nov | ATM straddle on predicted volatility | Angel history | FAIL | R1: two legs double the cost; even a known move pays about +₹0.54 |
| Q | 1 Dec | Futures → option lead-lag | Breeze 1 s (60 days) | FAIL (about −2 pts / unit) | R1, R3; also futures now out of scope |
| V | 7 Dec | Meta-labelling of P1 bursts | Breeze 136 days | FAIL | R2, R7: after the burst, direction is about 50 % |
| W | 2 Dec | Passive (limit) entry | — | WITHDRAWN by the owner | Do not re-propose |
| Y | 7 Dec | Order-flow v2: direction from the full book | Recorder | FAIL at Stage 0 | R3, R6 |
| AA | 7 Dec | Next-session regime from public option positioning | 290 sessions | Closed (Holm p 0.24 / 0.85) | No separation |
| AB | 7 Dec | Opening-half-hour direction | Breeze 139 sessions | Closed (59.5 % < 68 % needed) | R1, R5; fading the open alone gives 59 % |
| AC | 8 Dec | Direction Engine: 10 option-chain inputs | 9 recorder sessions | STOP (0.500) | R3, R7 (first-row bias). Its LightGBM lead became Part AE |
| AD | 8 Dec | Basket flow: heavy stocks' executed trades | Recorder | STOP (0.516) | R6; session accuracies 0.03–0.77 |
| AF | 8 Dec | Absorption at heavy-stock price levels | Recorder | STOP (0.394) | R6; its reverse makes no money |
| AG | 8 Dec | 30-min sweep and reclaim | Recorder | TOO_FEW, closed (0.305) | The break usually resumed |
| AI | 8 Dec | Day memory (AH's rule) on history | Breeze 132 days | FAIL (net −₹1.26 vs random −₹1.31) | No direction skill (0.474). The AH forward test continues anyway |
| AJ | 9 Dec | Trend day: straight 45-min path | Breeze 132 days | FAIL (edge 0.5 % point −0.46) | The trade's horizon does not fit a slow drift; 91 % stop or time exits |
| AK | 9 Dec | Midday trend into the afternoon | 226 dev days + untouched | FAIL (0.525; halves −17.3 / +19.8) | R5 |
| AL | 9 Dec | Cost-hurdle Trade Gate | 8 recorder days | No edge (EDGE_FOUND came from a rule defect; 37 trades on one day) | R1, R2. NO TRADE itself was reliably right |
| AM | 9 Dec | Direction after the P1 trigger | 261 sessions | UNCERTAIN (0.47–0.50) | The detector finds a move that has happened |
| AN | 9 Dec | What precedes a big clean move | 11 recorder days | NO_CANDIDATE | R3, R7 |
| AP | 9 Dec | Pre-burst pressure and book events | 102 bursts | NO_PREDICTIVE_VALUE (0.49 / 0.41) | R6, R7 |
| AQ | 10 Dec | Enter 1–3 min into a move (confirmation) | 194 + 67 days; Breeze 75 | NO_EDGE (0 / 35 combinations) | R2, R7, R8 |
| AR | 10 Dec | "Real start" model in the first seconds | Breeze 75 days | NO_GO (real share 0.26 → 0.31, about 0.5 needed) | R2 |
| AU | 10 Dec | Discovery scan: what differs before big moves; stretch-from-open fade; fade/follow mode persistence | 7 recorder days (134 features); Breeze 76 dev days | Stretch-fade strong on 2–10 Dec but AUC 0.506 on history (Jun 0.57, Jul 0.44, Aug 0.36); mode persistence coin flip | R5 (regime); flow items small (R2) |
| AV | 10 Dec | P2 / Day-memory audit by market type | Breeze 73 days | −₹1.23, no edge; FOLLOW in chop −₹3.55 | Guard added to P2 practice (not a fix) |
| AW | 10 Dec | Model v2: LightGBM predicting CE and PE net directly, 34 context inputs | Breeze 76 days, walk-forward | NO_GO (Jul+Aug −₹1.36 vs random −₹1.37); direction AUC given a move 0.48–0.51 | R2, R9 |
| AX | 10 Dec | Premium model with 2–20 min time exits, no stop | Breeze 76 days, real premium paths | NO_GO at every horizon (−₹1.23 to −1.62) | R9 |
| AY | 10 Dec | Volatility-burst ATM buy, 15-min hold | Breeze dev, non-overlapping | Stage 1 FAIL (−₹0.24; −0.86 without best 3 days); reserved unopened | R9 (the AX lead was overlap) |
| AZ | 10 Dec | 30–120 min holds (research only) | Breeze 76 days, real premium paths | NO_GO at every horizon (M1 −₹1.17 to −2.03; random −1.0 to −1.5) | R9, R5 (month drift) |
| BB | 10 Dec | Whole option chain before move onsets (IV, skew, term, OI ladder, writing, volume ladder, chain book, breadth, VIX) | Recorder 11 days, 207 onsets | No direction hint beyond chance; algorithm 0 trades; whole-day profile 'hints' vanish with past-only scaling (look-ahead) | R2 (no lead), new trap: whole-day normalisation look-ahead |
| BR | 15 Dec | Closing auction under today's rules (from 7 Dec 2026): buy the next-week ATM CE at 15:29:59, sell at 15:44:50 | Breeze 1-s 15:25–15:50, 6 days 7–14 Dec (owner's yes; development look) | NO_GO: the official close was up to +76 points above the 15:29 index, but futures and options did not move (future −19 to +14); CE −₹278 per lot on average, 2 of 6 won | R9: derivatives already price the auction; only the cash index print jumps |
| BQ | 15 Dec | Closing auction (first rules, 3 Aug – 4 Dec 2026): buy the next-week ATM CE (or the day-direction leg) at 15:14:59, sell at 15:29:59 | Breeze 1-s options + futures, 42 development days Aug–Sep 2026 | FAIL at development: always-CE −₹301 per lot (24 % winners), day-direction −₹177 (31 %); future moved +0.16 points on average in the window | R1, R9: no imbalance to capture; holdout Oct–Nov unread |
| BP | 15 Dec | Expiry day: at 15:20 / 15:25 buy the expiring ATM CE or PE priced ≥ ₹5 below its value at the 15:00–15:30 settlement average, hold to settlement | Breeze 1-s expiring ATM CE/PE + index 1-min, 47 expiry days Jul 2024 – May 2025 | TOO_FEW: the market already prices the average (settlement value − price ≈ ₹0 a unit); a ₹5 gap on only 2 of 47 days (both won, +₹289 / +₹313 per lot) | R9: the expiring premium is fair even at the settlement window |
| TREND-1b / ITM-HOLD | 18 Dec | Descriptive checks, not pre-registered: (a) do 20-day CE breakouts beat random days with the same hold? (b) hold a ~2 % in-the-money monthly CE and roll it | Yahoo NIFTY 2007–2026; NSE bhavcopy Jul 2024–Dec 2026 | (a) NO: breakouts +0.60 % vs random +0.71 % (p 0.59, 118 trades) — breakout CE = market drift; (b) −₹2,89,333 per lot over 38 rolls while NIFTY rose 24,321 → 25,901 (+₹1,02,703 per 65 units); time value paid ≈ ₹7.6 lakh. **Corrected 21 Dec:** that run had no volume or expiry-length filter and counted time value bought but not what was sold back; with traded contracts only, 25–45 days to expiry: −₹2,02,766 per lot over 33 rolls, time value bought ₹6.54 lakh, sold back ₹1.15 lakh. Conclusion unchanged | R9: a buyer pays more time value than the up-drift returns; the in-the-money idea is dropped before a full test |
| ORB-J | 17 Dec | github.com/jakeschincariol/day-trader-skill opening-range breakout (stop = range middle, target 2R, flat by close) on NIFTY ATM CE | DB NIFTY 5/1-min 377 days + Breeze real CE prices 92 trades | FAIL: index +0.05 R per trade (t 0.58); real CE +₹28 / lot per trade (t 0.08) — zero edge; target hit only 23.5 %, stop 51 % | R2: the break of the opening range does not predict the rest of the day |
| TREND-1 | 17 Dec | 20-day breakout → buy ATM CE / PE (expiry ≥ 14 days, rolled), exit on the opposite 10-day level | Yahoo NIFTY 2007–2026 + NSE bhavcopy 2024–26 | FAIL: index edge only +0.055 % per trade (negative 2014–19); options −₹7,426 / lot per trade over 29 trades, win 21 %; CE breakouts gain on the index but the option premium decay eats it | R9: a ~12-day ATM hold needs a bigger move than breakouts deliver; PE breakouts fight NIFTY's long-run up-drift |
| VIX-1 | 17 Dec | Buy ATM CE for 5 days after an India VIX spike (VIX ≥ 1.15 × 20-day mean) | INDIAVIX + NSE bhavcopy Jul 2024–Dec 2026 | FAIL: 19 trades, +₹597 / lot average but t 0.13; second half −₹6,652 / trade; 5 of 11 spike months positive; two 2025 rallies carried it | R5: fear unwind works in some episodes and not others (Mar 2026 kept falling); too few independent episodes |
| VOL-1 | 17 Dec | Multi-day long ATM straddle when IV is cheap vs last-10-day realised vol (hold 3/5/10 days) | NSE bhavcopy Jul 2024–Dec 2026 (606 days) | FAIL: holdout −₹824 / lot per trade (29 trades); the cheapness signal has zero forecasting power (corr −0.05); always buying the straddle loses ≈ ₹2,200 / lot per 5 days | R9: NIFTY options are priced at or above the volatility that follows; timing by past volatility does not change that |
| C1-DEV | 16 Dec | 30-min ATM IV residual (IV change not explained by the index move) → buy PE when IV rose too much, CE when it fell; hold 30 min (owner's 30–60 min research request) | Breeze 1-s dev 91 days (19 Jun–4 Dec), 186 trades | FAIL: direction 0.451 (coin flip or worse), −₹2.38/unit after costs (≈ −₹155 a lot a trade), worse than a random side; all gates G1–G3 failed | R2: no direction skill at 30 min; losses = direction (delta −0.8 to −0.9) + time decay (theta −1.8 to −2.0); vega was +0.9 to +1.0 |
| BO | 15 Dec | One-day CE buys: after a panic day (≤ −1.5 sd), after 4+ down closes, the day before a holiday | Yahoo NIFTY 2007–2024 (Stage 1); NSE bhavcopy 2024–26 (Stage 2) | Panic and streak failed Stage 1 (≈ 0 %). Pre-holiday passed Stage 1 (+0.23 %, hit 0.62) but FAILED on real prices: −₹2,280 per lot, total −₹77,520 over 34 trades | R5: the pre-holiday effect reversed in 2024–26 (−0.18 %, up 35 %) |
| BN | 15 Dec | One-day CE/PE buys (2-week ATM): R-TREND (200-day average) and R-TOM (CE on the last day + first 3 days of a month) | Yahoo NIFTY 2007–2024 (Stage 1); NSE bhavcopy 2024–26 (Stage 2) | TREND failed Stage 1 (hit 0.52, +0.019 %/day). TOM passed Stage 1 (+0.16 %/day, hit 0.55) but FAILED on real prices: −₹838 per lot, total −₹96,340 over 115 trades, both halves negative | R5: the 17-year month-turn effect was absent in 2024–26 (−0.01 %/day); buying costs about ₹260 per lot a day |
| BM | 15 Dec | Expiry day: at 15:00 buy the next-week ATM CE/PE in the day's direction, sell at 15:25 (pre-registered) | Breeze 1-s, 47 expiry days Jul 2024–May 2025 (holdout, never used) | FAIL: index continued on 13 of 47 days (0.28); −₹207 per lot, total −₹9,752; all 4 checks failed (2026 dev had 0.59, +₹162) | R5: the expiry-day close direction flips across years (turned back 72 % in 2024–25, continued 60 % in 2025–26) |
| BL | 14 Dec | Buy one ATM CE/PE for 1–5 days on a daily follow / reverse signal (12 versions) | NSE bhavcopy Jun 2025–Mar 2026 (dev) | NO_GO at dev: nothing beat always-PE (the period drift); win 29–45 %, worst trades −₹15–24k | R5 (drift), theta + gaps replace the intraday cost wall |
| BK | 14 Dec | Buy CE+PE together when the range warning is ON, 15/20 min | Breeze Sep–Nov 2026 (56 days) | NO_GO: −₹139 per trade, 25 % winners, every month lost | R1: two legs cost about ₹140 per lot; the move pays about ₹0 |
| BC | 10 Dec | 10-min range warning: buy CE+PE / single leg when ON | Breeze 76 dev days | Warning itself CONFIRMED (AUC 0.73–0.75, every month); trading it NO GO (straddle p90 15–20 min ≈ break-even, July + / August −, bootstrap < 0); re-check BC-2 on extension days | R9, R5 |
| BD | 10 Dec | Previous-day OI walls decide FOLLOW / FADE after the P1 trigger (pre-registered) | 144 days, 1,488 triggers (81 near a wall) | NO_GO at direction stage: APPROACH-fade 0.44 (n 39), BREAK-follow 0.43 (n 42), both under shuffle p95; economics not run | R2, R5; too rare (≈0.6 a day) |

## 3. Owner's "do not re-propose" list

- Limit / passive entry (Part W).
- Minute-candle direction models (M).
- Straddles (N).
- Opening gap, move or flow rules (AB).
- Public-positioning regimes without new data (AA).
- Move-start or pre-burst studies on recorder book / flow data (AN, AP).
- Confirmation or momentum entry after a move (AQ).
- Real-start meta-labelling on the same data (AR).

## 4. What is NOT a failure

- **Part AS (candle size):** PASS on development and on validation. It forecasts size, not direction.
- **NO TRADE** was right at every horizon (Part AL): avoided losses averaged −₹1.05 to −₹1.26 a unit.
- **Running forward tests** (not judged yet): Part AE (LightGBM), Part AH (Day memory), the order-flow test
  (Parts I/K/L/O), the Trade Gate forward check, P2 paper practice. See `MODEL_PERFORMANCE.md`.
