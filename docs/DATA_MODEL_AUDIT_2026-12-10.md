# DATA and MODEL AUDIT + final plan (10 Dec 2026, about 17:00–18:00, after the close)

Questions from the owner: (1) is the collected data enough? (2) do the models use it correctly? (3) why can firms
build working algo apps and we not? (4) has anyone built something similar (GitHub, Google, Vercel, everywhere)?
(5) the final plan with improvements and a solution.

Everything here was measured read-only from the project's data. Scratch scripts are in the session scratchpad and
wrote nothing into the project. Nothing in the app or in the running tests was changed. This file adds to
`FINAL_PLAN_2026-12-10.md` (production readiness) and does not replace it.

## 0. Short answers

1. **Data:** you have plenty of *rows* but few *sessions*. 12 recorded sessions (about 11 full-session equivalents
   at 0.90 coverage) can show a big edge but not a realistic one. To confirm a 5-point accuracy edge you need about
   35–70 sessions; a 3-point edge needs about 100–200. To confirm ₹1 a unit of profit you need about 680 trades.
   The Breeze history (155 days, 175 more coming) has enough days but no bid/ask or order book, so it can test
   price ideas only.
2. **Model use of data:** mostly correct. Gaps, fills, entry/exit prices, the train/test split and the lot size are
   handled properly; the spread assumption on Breeze matches the real recorded spread on average. Three real issues:
   the STT rate (0.10 % instead of 0.15 %), the direction model's headline 0.59 being measured only on hindsight-chosen
   moments, and a forward start that is weak so far (2 sessions).
3. **One correction to my earlier plan:** measured on every moment the live detector would really trade, the frozen
   direction model (Part AE) was **positive** on the development sessions: +₹3.63 a unit over 52 trades. Random side
   on the same moments: −₹1.00; 5 of 8 sessions positive. This is development data, not proof. The first 2 forward
   sessions are negative (8 trades, −₹6.49 a unit): far too few to judge.
4. **Firms:** they win with things a retail option *buyer* on a laptop cannot have. These are speed (microseconds vs
   our 23 ms median and 971 ms tail), market making (they *earn* the spread we pay), option *selling* (the volatility
   premium) and scale. SEBI: 99 % of the profits of proprietary traders and foreign funds came from algo entities;
   about 92 % of individuals' losses came from options.
5. **Similar apps:** many, again none with an independent after-cost record (section 5).
6. **Solution:** (a) fix the costs; (b) keep recording every session at full coverage, because sessions are the
   bottleneck; (c) let Part AE reach its looks without touching it; (d) finish production Level 1; (e) one scope
   question only the owner can answer: stay buy-only, or study defined-risk option *selling* (section 6).

## 1. What data you have (inventory, 10 Dec)

| Data | Amount | Contents | Use |
|---|---|---|---|
| Own per-second recording `data/flow_1s` | **12 sessions** (25 Nov – 10 Dec), 540 MB, about 1 M rows a day | Index, VIX, ATM ± 5 strikes CE/PE with 5-level book, bid/ask, volume, OI, exchange and receive times; 10 heavy stocks; near future (recorded, not used in new work) | All order-flow and live tests |
| Raw message recorder `data/flow_raw` | Starts 11 Dec | Every Angel message, ms receive time | Future microstructure work |
| ICICI Breeze 1-second history `data/breeze_1s` | **155 days** (22 Apr – 4 Dec 2026): development 14 May – 31 Aug, **Reserve-A 1 Sep – 24 Nov (unopened)**, extension running (8 days downloaded today, about 175 to come; Reserve-B Jan–Mar 2026 excluded by code) | 1-second OHLC, volume, OI per option; **no bid/ask, no depth** | Price-only studies; synthetic book close ± ₹0.15 |
| Index candles (SQLite) | 1-min since 17 Nov 2025 (97,764), 5-min since 2 Jun 2025 (28,217), VIX daily since Jan 2024 | Index OHLC | Regime / trend studies |
| Option candles 1-min | 43 days (since 9 Oct 2026) | Option OHLC | ATC, checks |
| Option EOD + participant OI | 2 Jun 2025 – 9 Dec 2026 | Daily bhavcopy, FII/DII/Pro/Client OI | Daily OI studies (Part BD) |
| Paper trades | 68 (P1 54, P2 10, shadow 4) | Real bid/ask fills | Practice record |

## 2. Is it sufficient? (measured)

The unit that decides validity is the **session**, not the row: rows inside a day are strongly linked. The per-session
accuracy of the direction model varied from 0.30 to 0.85 (SD 0.15 across 9 sessions), so many sessions are needed.

| To show, at 95 % confidence | Sessions needed (95 %) | With 80 % power | We have |
|---|---|---|---|
| Accuracy 8 points above break-even | 14 | 28 | 12 |
| 5 points above | 35 | 71 | 12 |
| 3 points above | 96 | 195 | 12 |

| To show a profit per unit (trade SD ₹9.3, Part AI) | Trades needed (80 % power) | At 5 trades a day |
|---|---|---|
| ₹1.00 | 679 | about 136 sessions |
| ₹0.50 | 2,713 | about 540 sessions |
| ₹0.25 | 10,850 | not reachable |

**Verdict:** the recording is good *quality* (0 duplicates, 0 % crossed quotes, ATM quoted 99.5–100 % of seconds),
but 12 sessions are enough only to reject large effects. Realistic edges (3–5 points) need **3–9 more months of daily
recording at ≥ 0.98 coverage**. Every lost session (late start, commute gap, sleep) pushes the answer out. The Breeze
history has the days but not the order book, so it cannot replace the recording for order-flow ideas.

## 3. Do the models use the data correctly? (deep check)

| # | Check | What I looked at | Result |
|---|---|---|---|
| 1 | Gaps | `orderflow_features.frames`: forward fill at most 10 s; `_labels`: a label is blank if any second of its horizon is missing | **Correct.** Commute gaps cannot create fake flat prices or fake wins |
| 2 | Entry/exit realism | Entry at the ask one second after the decision; target/stop judged on the bid; stop slippage added | **Correct** |
| 3 | Train/test separation | `direction_engine.loso`: each session scored by a model trained on the other sessions' rows; the volatility threshold is computed causally | **Correct** |
| 4 | Late-day index freeze | Decisions 09:20–15:00; labels use option bid/ask, not the frozen index | **Not affected** |
| 5 | Lot size | `config.LOT_SIZE_NIFTY = 65` (NSE: 65 from the Jan 2026 series) | **Correct.** Minor: a legacy route `src/app/api/signal-proxy` falls back to 75 if a lookup fails (not the scalping path) |
| 6 | Spread on Breeze days | Research uses close ± ₹0.15 (spread ₹0.30). Real near-expiry ATM spread from the recorder: mean ₹0.12–0.49 by day, about ₹0.31 overall; wider (₹0.40–0.49) 4–5 days before expiry, ₹0.12–0.14 on expiry day | **Correct on average**; slightly optimistic on high-premium days |
| 7 | **STT** | All scalping cost code uses 0.10 %; NSE: 0.15 % since 1 Apr 2026 | **Wrong.** About ₹6.4 a 1-lot trade; practice net +₹326 → about −₹82 (fix E1 in `FINAL_PLAN`) |
| 8 | **What the 0.59 accuracy means** | Part AC/AE score accuracy on "clean" rows: moments that, *in hindsight*, were followed by a clean +40/−15 move. Live, the detector (`RV_HIGH`) fires and 65 % of its moments have no clean move | **The headline is not the live number.** The right money test is Part AE's rule 4 (pipeline net > 0), which is already in the pre-registration |
| 9 | **The pipeline view, measured today** | Part AC's leave-one-session-out LightGBM on all 2,309 detector moments, one trade at most every 300 s, real Part Z nets | **+₹3.63 a unit** over 52 trades (session bootstrap 95 %: +0.51 to +6.41). Random side −₹1.00; perfect +₹8.16. 5 of 8 sessions positive; dropping any one session leaves +₹2.38 to +₹4.31. At 0.15 % STT about +₹3.5 |
| 10 | Forward so far (Part AE) | `lgb_shadow status`, 2 counted sessions | 9 Dec 0.606, 10 Dec 0.250 accuracy; pooled 0.327 on 153 clean rows; pipeline 8 trades −₹6.49. **Too few to judge** (look 10 needs 60 episodes) |
| 11 | Futures dependency | The older order-flow model (Parts I–L) needs the futures rows; without them it builds nothing | Works today; a weak point if the futures stream stops. New work does not use futures (owner rule) |
| 12 | Clock | All rows share the PC clock | Small effect on accuracy; sync recommended (FINAL_PLAN O3) |

**Correction to `IMPROVEMENT_PLAN` v2:** v2 said Part AE's 0.59 sits at its own 58.7 % break-even. That break-even
is for clean episodes. On the moments the live detector would really trade, the development pipeline was positive
(check 9). Part AE is therefore the one live candidate with a positive development money result. Caveats: it was the
best of about 17 descriptions on 9 sessions (selection), it is development data, and the forward start is weak.
Nothing changes in the test: its rules were fixed on 8 Dec.

## 4. Why firms make it work, and what that means for us

| What firms use | Evidence | Can we copy it? |
|---|---|---|
| **Speed:** servers inside the exchange (co-location), exchange response about 100 µs, round trips of about 10 µs | NSE co-location pages; NSE nanosecond upgrade (2026); BSE co-lo figures | No. Our feed: median 23 ms, 99th percentile 971 ms, 1-second snapshots; orders via a broker API |
| **Market making:** quoting both sides and *earning* the bid-ask spread | Industry practice; SEBI order on Jane Street describes the market-maker role | No. We *pay* the spread on every round trip (R9: our loss ≈ cost) |
| **Option selling:** collecting the volatility premium (implied volatility above realised on average) with large capital and hedging | NIFTY studies on the variance risk premium (Bhat; Chakrabarti) | Not under the buy-only rule; a scope decision (section 6) |
| **Scale and order data:** full order-by-order feeds, many strategies, large capital | SEBI: 99 % of proprietary/FPI gross profits from algo entities | Paid data was ruled out (zero-cost rule); peers found trade-by-trade data did not help direction either |
| **Expiry-day index moves** (alleged) | SEBI interim order against Jane Street (Jul 2025), disputed | Not legal for us and not possible at our size |

Meaning: firms are not better at *guessing direction* minutes ahead. They profit from structure (speed, spread,
selling volatility, size). A buy-only ATM scalper sits on the paying side of all of those, which is why about 9 in 10
individuals lose. A workable app for us must either find a real short-term direction edge (Part AE is the only
candidate) or change what is traded (owner's decision).

## 5. Similar applications (update to `SIMILAR_APPS_RESEARCH_2026-12-10.md`)

New searches (Vercel-hosted sites, Play Store, signal services):
- Vercel sites: `nifty-signals` (technical signals, FastAPI backend), `nifty-oi-tracker` (OI tracker),
  `options-playbook` (18-signal weekly scoring), `signal-desk` (AI dashboard), a Pine Script scalper site. All are
  dashboards or indicators; none publishes an independent after-cost record.
- A GitHub project tested a 09:15 NIFTY option-buying signal on real premiums: its 2026 results were flat, and its
  rules were chosen on the same two years.
- Play Store "NiftyAlgo" and AI signal sites: claims without verified, timestamped records.
- Conclusion unchanged: many apps, no validated after-cost NIFTY option-buying edge anywhere public. Our app is
  stricter than all of them in method.

## 6. Final plan and solution

### A. Correctness (first; needs the yes already asked for)
- E1: one charges module with dated STT rates; page, engine and research at 0.15 %; AE/AH amendment before look 10
  (a PASS must also hold at 0.15 %). Practice history shown with the corrected total.
- Fix the legacy fallback lot size 75 → 65 (`signal-proxy` route; not ATC logic).

### B. Data: the biggest lever is more sessions (owner, zero cost)
- Record every trading day, on by 09:10, hotspot on the commute, clock synced (FINAL_PLAN O1–O3).
  Target coverage ≥ 0.98. Expected: about 20 sessions a month instead of about 18 usable ones, so the
  35-session mark arrives around mid-January.
- Breeze token daily: the extension (about 175 days) and BC-2 finish in about 8 token days.
- Back up `flow_raw` (FINAL_PLAN E4).

### C. Validation timeline (no changes to the tests)
| When | What decides | If PASS | If FAIL |
|---|---|---|---|
| ~22 Dec | AE look 10 (60 episodes, accuracy, both halves, pipeline net > 0, also at 0.15 % STT) | Part AO profit check on real premiums → 20 paper sessions → manual-order pilot (FINAL_PLAN Level 2) | Continue to look 20 |
| Early Jan | AE look 20; AH looks; BC-2 | Same | `CONSOLIDATED_ASSESSMENT.md`; the app's role becomes the market-condition panel + NO TRADE default |

### D. Production Level 1 (FINAL_PLAN E1–E10, about 2 weeks, zero cost)
Live alert, restart labels, production dashboard under the watchdog, preflight tests, atomic writes, backups with a
restore test, known-answer controls, runbook, market panel and scoreboard.

### E. The scope question (owner only; I make no change without a yes)
| Option | What the evidence says | Cost / risk |
|---|---|---|
| **Stay buy-only ATM scalping** (current) | Gross ≈ 0 before costs at 2–20 min; only AE is alive | Zero; likely result: no validated edge unless AE passes |
| **Defined-risk option selling** (e.g. credit spreads), research only | The structural premium firms collect; studies show NIFTY sellers earn a variance premium, mainly overnight | Breaks the owner's buy-only rule; needs margin (spreads much less than naked); losses in shocks. Would need its own pre-registered study on Breeze development days |
| **Longer holds / trend** | Part AZ NO_GO | — |

My recommendation: A + B + C + D now; decide E only after the AE look-10 result (about 22 Dec).

## 7. Expected improvements

| Item | Today | Expected after | Confidence |
|---|---|---|---|
| Cost accuracy | ₹6.4 a trade understated | Exact (dated rates) | High |
| Usable sessions a month | about 18 (0.90 coverage, late starts) | about 20 (≥ 0.98) | High if O2 is done |
| Sessions to a 5-point verdict (35) | about 23 more | reached around mid-January | Medium |
| Time to know if AE works | — | look 10 ~22 Dec (about 50 % pass chance if its development level is real, far less if not); look 20 early Jan | Medium |
| Direction accuracy | 0.59 on hindsight rows, +₹3.63 a unit pipeline on development | **Unknown until the forward looks**; no change in this plan can raise it honestly | — |
| Reliability (Level 1) | See FINAL_PLAN section 3 | Alerts < 2 min, 0 unlabelled restarts, tested backups | High |

## Sources

- SEBI study FY25–FY26 (Aug 2026): https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1787233506209.pdf
- Moneylife on the SEBI study (92 % of individual losses from options; 99 % algo share of prop/FPI profits): https://www.moneylife.in/article/92-percentage-of-aggregate-losses-incurred-by-individuals-are-from-options-trading-sebi-study/81429.html
- SEBI interim order on Jane Street (press): https://www.business-standard.com/amp/markets/news/sebi-bars-jane-street-orders-rs-4844-cr-disgorgement-market-manipulation-125070400081_1.html
- NSE co-location facility: https://www.nseindia.com/static/trade/platform-services-co-location-facility
- NSE nanosecond upgrade (2026): https://www.businesstoday.in/markets/stocks/story/nse-to-slash-trading-latency-to-nanoseconds-from-apr-11-targets-100-mn-transactions-per-second-517444-2026-02-22
- BSE co-location latency figures: https://bseindia.com/static/members/colocation.aspx
- NIFTY option variance risk premium, day vs night (Bhat): https://law-journals-books.vlex.com/vid/the-asymmetry-in-day-1115554990
- Variance risk premium in India (Chakrabarti): https://acfr.aut.ac.nz/__data/assets/pdf_file/0006/34854/Prasenjit-644769-An-Empirical-Investigation-Prasenjit-Chakrabarti.pdf
- NSE STT circular FATAX/73524: https://nsearchives.nseindia.com/content/circulars/FATAX73524.pdf
- NIFTY lot size 65: https://hdfcsky.com/news/nse-revises-market-lot-sizes-for-major-index-derivatives-effective-january-2026
- Vercel / GitHub projects: https://github.com/jayeshchaudhari2426-lgtm/NiftySignals, https://github.com/anish891/nifty-oi-tracker,
  https://options-playbook-v6.vercel.app/, https://github.com/babypigbump2009-droid/signal-desk3,
  https://thescalper-ashish.vercel.app/, https://github.com/ramanauday1561/commodities-trading/pull/72
- Play Store NiftyAlgo: https://play.google.com/store/apps/details?id=com.frshr.niftyalgo&hl=en_IN
