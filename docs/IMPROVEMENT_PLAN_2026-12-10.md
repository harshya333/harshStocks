# IMPROVEMENT_PLAN — final plan with expected improvements (10 Dec 2026, after the close)

> **Superseded as the plan to follow by `FINAL_PLAN_2026-12-10.md`** (same evening): it adds the production-readiness
> audit and the STT finding (costs here use the old 0.10 % rate, so the money figures below understate losses by about
> ₹0.05–0.10 a unit). This file stays as the evidence for the accuracy odds in section 3.

Version 2 (replaces the first draft of the same day, dcad02d). Written under the owner's Option B (no new
experiments) and the zero-cost rule. Every number below is either copied from a named project report or measured
today, read-only, from existing data; nothing was tuned and no running test was touched. Items marked **Owner** need a
yes. Analysis scripts: scratchpad only (`power/ae_sessions.py`, `power/power.py`); they read data and wrote nothing
into the project.

## 0. Summary in five lines

1. Direction accuracy will not be raised by another model on the data we have. The running tests are the only honest
   route, and their realistic odds are now measured (section 3): Part AE has a fair chance only if its 0.59 is real;
   Part AH is very unlikely to pass.
2. The largest certain gain is unblocking Part BC-2 (Breeze token, about 1 minute a day): today it has 0 of the 100
   days it needs, so without the token it never gives a verdict.
3. The largest money effect on development data comes from **not trading outside high-activity times**: a random-side
   ATM buy loses about ₹1.31–1.40 a unit outside the range warning and ₹0.07–0.80 inside it (Part BC). This becomes a
   "market condition" panel, not a BUY signal.
4. The only safety limit that changes the *expected* result is a cap on trades per day (fewer trades = less cost).
   Stop-after-losses and loss limits change the worst day, not the average.
5. Two corrections to the first draft: the clock fix matters much less for accuracy than I said; and safety limits do
   not raise profit on a coin-flip strategy.

## 1. Corrections to the first draft (honesty first)

| First draft said | What the data shows now | Evidence |
|---|---|---|
| The PC clock error "can smear the only window where skill exists" | Overstated. Every recorded row is stamped by the same PC clock (`ts` = receipt time), so the index, options and stocks stay aligned with each other. The offset (median tick age −3.9 s to +1.0 s by day) mainly distorts quote-age checks and joins with exchange-stamped data (Angel candles, Breeze). Still worth fixing; small effect on accuracy | `data/flow_1s` header (`ts`, `exch_ts_ms`, `recv_ms`); `Part Z read_session` uses `ts`; recorder audit |
| Guardrails "before any real money" as a profit item | On a coin-flip strategy no stopping rule changes the average result (it only reshapes good and bad days). Only fewer trades cuts the cost drag | Paper-trade replay, section 4C |

## 2. Evidence base

### Our own data (all out-of-sample unless marked)

| Fact | Number | Source |
|---|---|---|
| Direction predictable only for 1 s – 2 min | 0.54–0.60, then about 0.50 | Part AL |
| Accuracy an ATM round trip needs | 64–79 % at 2–10 min; about 59 % for Part Z's +40/−15 shape | Parts AL, Z |
| Premium is a fair bet before costs at 2–20 min | gross ≈ 0; net = −cost (₹1.2–1.4 a unit at 1 lot) | Parts AW, AX, AY (R9) |
| Range warning (direction-free) confirmed on unseen data | AUC 0.725–0.752; every month 0.63–0.70; 932 onsets, 76 days | Part BC (a) |
| Random-side ATM buy, warning ON vs OFF (90th pct, development) | ON −₹0.80 / −0.31 / −0.07 / +0.15 at 5 / 10 / 15 / 20 min; OFF −₹1.31 / −1.35 / −1.38 / −1.40; ON is 4.2 % of rows; ON's bootstrap 5 % points −1.08 to −1.24 | `range_warning_report.json` (b), avg_leg |
| Candle size forecast | ρ 0.46–0.63, passed validation | Part AS |
| Session coverage, 11 full recorder days | mean 0.91 of 09:15–15:30; commute gap 1,433–1,874 s on 9 of 11 days (10 Dec: 14:25–14:56); late starts 3 of 12 days; 9 Dec battery sleep 620 s | recorder audit; `/data/flow-status` 10 Dec |
| Breeze extension for BC-2 | 0 of 100 days on disk; last Breeze download 4 Dec | `data/breeze_1s` (first day 2026-05-13 = before the extension range ends); HEALTH_LOG 9 Dec |
| Free feed ceiling | App already uses Angel SnapQuote (5 levels); 20-level depth was removed by Angel on 25 Apr 2025 | `tick_stream.py`; SmartAPI forum notice |
| Paper practice so far | 64 closed trades (P1 54, P2 10), net +₹326, 7 days; day results from −₹1,869 to +₹2,219 | `scalp_paper_trades` |

### Outside research (why the plan leans to "trade less, trade only when active")

| Finding | Relevance |
|---|---|
| SEBI: 91 % of individual F&O traders lost money in FY25 (net loss about ₹1.06 lakh crore); 87.7 % in FY26; about 90 % of two-year losers lost again; most losses from options | The default outcome for retail option buying is a loss; a NO-TRADE default is the rational baseline |
| SEBI intraday cash study (FY23): 71 % lost; 80 % among those with > 500 trades a year; loss-makers spent an extra 57 % of their trading loss on costs | More trades → more loss; costs are a major part of it |
| Beckmeyer, Branger & Gayda (2023), US 0DTE options: retail lost on average, with transaction costs (spreads) a large part of the loss | Same mechanism as our R9: the buyer pays the spread every round trip |
| Bryzgalova, Pavlova & Sikorskaya (J. Finance 2023): retail favours cheap short-dated options with very wide relative spreads and loses; "the more they trade, the more they lose" | Supports capping trade count and not trading quiet, cost-dominated periods |

## 3. Realistic odds of the running tests (measured today)

### Part AE (frozen LightGBM direction)
Method: per-session data from the nine Part AC sessions (leave-one-session-out LightGBM, Part AC's own `loso`; pooled
0.590, which reproduces Part AC's recorded 0.590) plus 9 Dec (the frozen model, truly forward: 20 of 33, 6 episodes).
Each session's accuracy is shifted to a "true accuracy" scenario keeping the real spread between sessions (0.30–0.85);
4,000 simulated looks, each with Part AE's own session bootstrap. Checked: ≥ 60 episodes, accuracy ≥ 0.58, bootstrap
2.5 % > 0.52, both halves ≥ 0.55. (The fourth rule, pipeline net > 0, is not simulated, so real chances are lower.)

| True accuracy of the model | P(pass) at look 10 (~22 Dec) | P(pass) at look 20 (early Jan) |
|---|---|---|
| 0.50 (no skill) | 0.01 | 0.00 |
| 0.55 | 0.12 | 0.07 |
| 0.59 (as it looked in Part AC) | 0.52 | 0.67 |
| 0.62 | 0.74 | 0.94 |

Reading: the test is fair (a skill-less model almost never passes). But 0.59 was the best of about 17 descriptions on
nine sessions, so the true value is probably lower; and 0.59 is right at the 58.7 % break-even of its own trade
shape. A PASS would send it to Part AO (real ATM profit check), not to a signal.

### Part AH (Day memory)
Method: per-trade edge spread calibrated on Part AI (707 trades, 132 Breeze days: edge +₹0.045, 0.625 % point −0.83 →
SD ≈ ₹9.3 a trade); normal approximation; PASS needs ≥ 60 trades and the 0.625 % point of the edge > 0.

| True edge per unit | Look 10, 5.4 trades/day (Breeze rate) | Look 10, 9 trades/day (9 Dec rate) | Look 20, 9 trades/day |
|---|---|---|---|
| +0.05 (what Breeze showed) | 0.01 | 0.01 | 0.01 |
| +1.0 | 0.04 | 0.07 | 0.15 |
| +2.5 | 0.30 | 0.52 | 0.87 |

Also: at the Breeze trade rate, look 10 has about 54 trades, so only a 22 % chance of even reaching 60. Reading: AH
will almost certainly not pass; plan for its failure.

### Part BC-2 (range warning, CE + PE, 15 / 20 min)
Cannot run until 100 extension days exist; today 0. Its odds are unknown; on development the ON straddle was −₹0.14 /
+₹0.30 with July + and August −, so a GO needs a better result on new days.

## 4. The final plan, with expected improvements

### Phase 1 — this week: unblock the verdicts (**Owner**, about 15 minutes in all, zero cost)

| # | Action | Expected improvement | Confidence |
|---|---|---|---|
| 1.1 | Refresh the ICICI Breeze token each weekday (task `breeze-history-extend` downloads after 15:59; about 13 days per token day) | BC-2: from "never runs" to a verdict after about 8 token days (around 22 Dec if done daily) | High (mechanical) |
| 1.2 | Charger in during market hours; power plan: sleep on battery and lid close = Never 09:00–15:35 (old values saved in `power_settings_backup.txt`) | Removes battery sleeps like 9 Dec (620 s lost) | High |
| 1.3 | Phone hotspot on during the commute, lid open | Session coverage from about 0.91 to about 0.98–0.99 (the commute gap is 1,433–1,874 s on 9 of 11 days): about 7–8 % more labelled rows per session, about one extra session's worth of data per 12 | High for coverage; small for the verdict dates (sessions already count at ≥ 75 %) |
| 1.4 | Laptop on and connected by 09:10 | Opening captured every day (3 of 12 days started at 10:01–11:30). The opening half hour carries most move skill (leave-one-session-out AUC 0.64 vs 0.50 after 09:45) | Medium–high |
| 1.5 | Start the Windows Time service and resync | Correct quote ages and exchange alignment; small effect on accuracy (section 1) | High for the fix itself |

### Phase 2 — weekend 12–13 Dec, after a yes: make the page say what the data supports (**Owner**)

| # | Action | Expected improvement | Confidence |
|---|---|---|---|
| 2.1 | **Market condition panel** on `/scalping`: range warning ON / quiet (Part BC rule, causal), expected candle size (Part AS, live), cost meter (points needed to break even at today's spread), default NO TRADE with the reason | On development data, a random-side ATM buy taken only when the warning is ON loses ₹0.07–0.80 a unit instead of ₹1.31–1.40 (₹0.51–1.55 a unit less, about ₹33–101 per 1-lot trade, depending on hold), and the warning is ON only about 4 % of the time, so it mainly says "wait". Not a profit claim: ON's bootstrap 5 % points are still negative and months differ; BC-2 re-checks it on new days. The warning's AUC itself is independently confirmed | Warning: high. Money effect: medium (development only) |
| 2.2 | **Scoreboard** for AE, AH, BC-2: sessions counted, running numbers marked "too few to judge", next look date, pass bars, and the odds in section 3 | No accuracy change; stops early numbers (AE 0.606 on 6 episodes) being read as results | High |
| 2.3 | P2 practice: label "warning ON / OFF" on each practice call (no change to the rule or its exits) | Lets Part BC (c)'s pre-registered split be read at the first AE/AH look | High (labelling only) |

Rules for Phase 2: read-only use of Part BC and AS code, no change to AE / AH / BC-2 / ATC / recorder, tests first,
no restart during market hours.

### Phase 3 — before any real money: limit the cost drag (**Owner**, capital decision)

Replay of all 64 closed practice trades (7 days), description only:

| Rule | Trades kept | Net ₹ | Worst day ₹ |
|---|---|---|---|
| None | 64 | +326 | −1,869 |
| Max 5 trades a day | 35 | +303 | −841 |
| Stop after 2 losses in a row | 33 | −1,835 | −1,134 |
| Daily loss limit ₹1,000 | 55 | −619 | −1,589 |

- **Use a trade cap.** With no edge, the expected loss is proportional to the number of trades (about ₹85 a 1-lot trade
  at ₹1.3 a unit), so a cap of 5 instead of 10 halves the expected cost drag. In the replay it kept the net and halved
  the worst day.
- **Do not use "stop after 2 losses"**: in the replay it cut days that later recovered. A daily loss limit is a
  capital-protection choice, not a profit tool; the owner sets it.
- Cost per unit falls with lots per order (1 lot ₹1.17–1.40, 5 lots ₹0.59–0.82), but with gross ≈ 0 this only shrinks
  losses; it is the owner's capital decision.

### Phase 4 — engineering (low risk, after the close)

| # | Action | Expected improvement | Evidence |
|---|---|---|---|
| 4.1 | Re-measure `/scalp/signal` during market hours and profile it if it is still slow | Less CPU competition with the 0.2 s recorder loop → fewer recording delays | After the 15:36 restart it still took 0.49–0.70 s per call (measured after the close, possibly while the EOD build ran, so re-measure live); the page polls it every second |
| 4.2 | Dashboard `next build` + `next start` (**Owner**) | Removes 0.2–0.9 s of dev-server overhead per request and the dev-cache 404s | Today: `/api/scalp/signal` 0.65–1.56 s via Next vs 0.49–0.70 s direct |
| 4.3 | Mask frozen index stretches in research readers; remove the retired lead-lag step from the health task (**Owner** for the task) | Cleaner future studies; fewer false alerts | Recorder audit; HEALTH_LOG |

### Phase 5 — decision points (pre-registered; nothing to tune)

| When | Event | Then |
|---|---|---|
| ~22 Dec | AE / AH look 10 | AE PASS → Part AO profit check; AH almost certainly CONTINUE or FAIL |
| ~22 Dec – early Jan | BC-2 runs once (if the token was refreshed) | GO → owner decides about CE + PE in warning-ON times (paper first); NO GO → the warning stays a "when to wait" panel |
| Early Jan | AE / AH look 20 | Both final → `CONSOLIDATED_ASSESSMENT.md` |
| After that | If nothing passed | The app's honest role: market-condition panel + NO TRADE default + capped paper practice + journal. Direction research resumes only with genuinely new data (the raw message recorder from 11 Dec, after about 20 sessions) |

Part BD (previous-day OI walls; pre-registered and coded, paused by Option B) stays the owner's call: it is the only
untested information class, costs minutes to run, and would use Reserve-A once if it passed development.
Updated after `SIMILAR_APPS_RESEARCH_2026-12-10.md`: lean NO. GammaPin's pre-registered public test found OI/gamma
"walls" no better than simple baselines on 94 NIFTY expiries.

## 5. Expected improvement — one table

| Change | Improves | Expected size | Certainty |
|---|---|---|---|
| Breeze token daily | BC-2 verdict | 0 → 100 days in about 8 token days | High |
| Awake + connected + on by 09:10 | Data per session, opening coverage | +7–8 % labelled rows; opening on all days | High |
| Clock sync | Quote age, exchange alignment | Small for accuracy | High (for the fix) |
| Market condition panel | Loss per trade for anyone who trades | ₹0.51–1.55 a unit less loss on development data; ON about 4 % of the time | Medium (BC-2 pending) |
| Scoreboard | Honest reading of results | No accuracy change | High |
| Trade cap 5 / day | Expected cost drag | About half of the drag at 10 / day | High (arithmetic) |
| Engineering 4.1–4.2 | Responsiveness, fewer delays | 0.2–0.9 s per request; less contention | Medium |
| **Direction accuracy** | — | **No credible increase from anything in this plan**; only AE (fair chance if its 0.59 is real) or new data can change that | — |

## 6. Not to do

| Idea | Why not |
|---|---|
| Another direction model on recorder or Breeze development days | 30+ failures; more tries → more lucky passes |
| Paid tick-by-tick data | Zero-cost rule; R2 says microstructure fades within about 2 min |
| 20-level depth | Removed by Angel on 25 Apr 2025 |
| Longer holds (30–120 min) | Part AZ NO_GO |
| Stop-after-losses as a profit tool | Hurt in the replay; cannot change the average on a coin flip |
| Changing AE / AH / BC-2 rules after seeing numbers | Invalidates them |

## Sources

- SEBI FY25 F&O study (press): https://www.business-standard.com/markets/capital-market-news/sebi-sees-dip-in-derivatives-turnover-91-of-retail-traders-lose-money-in-fy25-125070800660_1.html
- SEBI FY26 F&O study (press): https://www.businesstoday.in/personal-finance/story/87-7-of-fo-traders-lost-money-in-fy26-despite-sebi-curbs-why-retail-investors-keep-losing-567419-2026-11-14
- SEBI intraday cash study, FY23: https://www.sebi.gov.in/media-and-notifications/press-releases/jul-2024/sebi-study-finds-that-7-out-of-10-individual-intraday-traders-in-equity-cash-segment-make-losses_84948.html
- Beckmeyer, Branger & Gayda, 0DTE retail losses (summary): https://www.wealthmanagement.com/equities/retail-investors-are-in-love-with-same-day-options
- Bryzgalova, Pavlova & Sikorskaya, J. Finance 2023: https://lbsresearch.london.edu/id/eprint/2827
- Angel SmartAPI 20-depth deprecation: https://smartapi.angelone.in/smartapi/forum/post/18147
