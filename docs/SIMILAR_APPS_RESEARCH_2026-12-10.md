# SIMILAR_APPS_RESEARCH — has anyone built an app like ours? (10 Dec 2026)

Desk research only: no account opened, nothing installed, nothing bought, no code from these projects run. Method:
about 20 GitHub repository searches (public API, sorted by stars), 20 READMEs read, plus web searches on commercial
platforms, signal sellers and regulation. Everything a project says about itself is **self-reported**; I did not
re-run anyone's backtest.

## 1. Short answer

- **Yes, many people have built NIFTY/BANKNIFTY option scalping apps** (GitHub search: 47 public repositories match
  "nifty scalping" and 51 "nifty options algo", with overlap; most have 0–20 stars). Typical stack: a broker API (Angel SmartAPI,
  Fyers, Dhan, Shoonya, Kite, Upstox) + indicators (EMA, VWAP, Supertrend, RSI, "ICT") or an ML model + a dashboard.
- **No one shows a validated, after-cost direction edge on ATM option buying.** The projects that test honestly
  report no edge; the projects that report big numbers test on the index (spot) or skip real option costs.
- The two projects closest to ours in method reached **the same conclusion we did**.

## 2. The honest research projects (closest to our method)

| Project | What it is | Their result | What it means for us |
|---|---|---|---|
| [Krishna-44/argona](https://github.com/Krishna-44/argona) | Paper-only research desk for Indian F&O and world markets; India F&O charge model; FastAPI + SQLite + Next.js (our stack) | "Across 38+ strategies, 6 venues and 23 instruments, the answer has been **no** — every time." NIFTY hourly: 0 of 7 strategies pass; the one at p = 0.020 dies on the multiple-testing correction. Live paper ledger: 36 trades, 30.6 % wins, −13.5 % on the book | Independent confirmation of our root causes R1 (cost hurdle) and the multiple-testing trap |
| [VivianSobers/GammaPin](https://github.com/VivianSobers/GammaPin) (same project: [guru-bharadwaj20/GammaPin](https://github.com/guru-bharadwaj20/GammaPin)) | Pre-registered test of whether gamma exposure (GEX) strikes predict NIFTY expiry settlement; free NSE/RBI data; SHA-256 forward predictions | **Not supported** on 94 weekly expiries: the biggest-GEX strike never beat the best simple baseline (max pain / nearest 100 / no move); the US sign convention was significantly worse | Evidence against "OI / gamma walls steer price" — the premise of our paused Part BD |
| [lakshyaverma2414/Order-flow-analysis-on-Bank-Nifty](https://github.com/lakshyaverma2414/Order-flow-analysis-on-Bank-Nifty) | BankNifty options, **true tick data** (trades + top of book), 27 days, 3,174 strike-days; signed flow; spot-adjusted | Mean residual correlation **−0.001** (t ≈ −0.76); no regime with predictive power; flow "follows price formation more than it precedes it" | The trade-by-trade data our feed lacks (R6) still shows nothing. Supports the zero-cost decision not to buy NSE tick data (₹12.5 lakh/yr) |
| [amalerudresh08-ui/nifty50-direction-prediction](https://github.com/amalerudresh08-ui/nifty50-direction-prediction) | Next-day NIFTY direction, logistic regression, held-out test | Accuracy 47.65 %, AUC 0.49 — no better than the majority class | Same as our R4: direction ≈ coin flip |
| [Adhi-opp/GammaLeak](https://github.com/Adhi-opp/GammaLeak) | Upstox protobuf feed, VWAP z-score + order-flow signals, 4 Hz dashboard | 22 % hit rate on 120 confirmed signals (19 sessions); average adverse move larger than favourable | Another live-feed flow system without an edge |

## 3. The showcase projects (big numbers, weak evidence)

| Project | Claim | Why it is not evidence |
|---|---|---|
| [CHRIS5992/NiftyScalpingBot](https://github.com/CHRIS5992/NiftyScalpingBot) and an identical README at [maddy1852005-DS/Regime-Switch-NIFTY-ML-Trading-BOT](https://github.com/maddy1852005-DS/Regime-Switch-NIFTY-ML-Trading-BOT) | 57.07 % win, profit factor 2.04, Sharpe ≈ 4.2 (5-min NIFTY, RandomForest) | Backtest on index bars with a fixed "signal × 0.5 %" return, not option premiums; no forward test; the same README under two accounts |
| [naveenmunikuntla/SFS5-Options-Scalping-Strategy](https://github.com/naveenmunikuntla/SFS5-Options-Scalping-Strategy) | "Monthly returns 25–40 %", win rate 50–55 % | "Expected" figures; the system is a set of AI prompts; no test shown |
| [vivek-vibhuti/fyers-scalper-ai](https://github.com/vivek-vibhuti/fyers-scalper-ai) | SMA + ICT + LightGBM meta-labelling, CE/PE signals with reasons | Honest about it: its backtest is "underlying spot points, not option-premium profit"; no validated result |
| [srikar-kodakandla/fully-automated-nifty-options-trading](https://github.com/srikar-kodakandla/fully-automated-nifty-options-trading) (262 stars, the most popular) | Supertrend + ADX, "rigorously backtested" | Parameters chosen on the same backtest; deprecated |
| [CHRIS5992/NIFTY-Gamma-Scalper](https://github.com/CHRIS5992/NIFTY-Gamma-Scalper) | Straddle-selling after spikes, "+12 pts improvement" from tuning | In-sample optimisation; option selling (out of our scope) |

Other infrastructure-type projects (no performance claims): [marketcalls/openalgo](https://github.com/marketcalls/openalgo)
(open-source broker bridge), [Azhagesan-dev/order-flow-chart](https://github.com/Azhagesan-dev/order-flow-chart)
(Angel One footprint chart), [Rinkesh-1612/ravion-trading-engine](https://github.com/Rinkesh-1612/ravion-trading-engine)
(Rust order-flow engine), [heysanjeevv/mws-charts](https://github.com/heysanjeevv/mws-charts) (charting and paper
trading), [augusten6383/DayTraderSkill-INDIAN](https://github.com/augusten6383/DayTraderSkill-INDIAN) (AI assistant
skills on SmartAPI).

## 4. Commercial platforms and signal sellers

| Type | Examples | What they offer | Validated scalping direction? |
|---|---|---|---|
| Option analytics | Sensibull, Quantsapp, Opstra (Definedge), NiftyTrader, OI Pulse | Option chain, OI build-up, IV, Greeks, payoff, paper/virtual trading; roughly free to ₹3,250 a month | No: analytics, not forecasts |
| No-code algo / backtest | Streak, Tradetron, AlgoTest, Stockmock | Build and backtest rule strategies | No: tools, the user brings the rule |
| Signal / advisory apps | Lemonn BOLT, Univest ("86 % accuracy", unverified), NiftyAlgo | Buy/sell calls | Claims only; no independent audit found |
| Telegram / social tips | many | Calls | SEBI has acted repeatedly (2025–26): bans, penalties, a monitoring team; regulated entities may not work with unregistered finfluencers |

Regulation that applies if our app ever placed orders or gave signals to others: SEBI's retail algo framework
(circular 4 Feb 2025, phased in to 1 Apr 2026): algos only through brokers, providers empanelled with exchanges;
giving buy/sell calls to others needs SEBI registration. Our app is paper-only and for the owner's own use.

## 5. Data options others use (zero-cost check)

| Source | Depth | Cost | Verdict for us |
|---|---|---|---|
| Angel SmartAPI (ours) | 5 levels (SnapQuote); 20-level depth removed 25 Apr 2025 | Free | Already at its ceiling |
| Dhan (DhanHQ) | 20 levels (50 instruments per connection); 200 levels (1 instrument) | Conflicting: free with the Trading API, or ₹499/month unless 25 trades in 30 days | Needs a new account and possibly money or trades; and the BankNifty tick study suggests more depth would not reveal direction. Not recommended |
| Upstox V3 | `full_d30` (30 levels) | Plus plan only (paid) | Out (zero-cost rule) |

## 6. How our app compares

| | Typical GitHub scalper | Argona / GammaPin (best honest peers) | Our app |
|---|---|---|---|
| Data | Broker candles or LTP ticks | Hourly bars / EOD files | Per-second recorder: ATM ±5 strikes with 5-level book, index, VIX, 10 heavy stocks; 1-s Breeze history |
| Option costs | Often ignored (spot points) | Full India charge model | Real ask entry / bid exit + charges on real premiums |
| Validation | In-sample backtest | Pre-registration, random baselines, multiple-testing correction | Pre-registration, frozen models with SHA-256, reserved untouched data, forward tests, 30+ recorded failures |
| Direction edge | Claimed | None found | None found (same conclusion) |
| Validated forecast | — | — | Move size (Part AS) and range warning (Part BC, AUC 0.73–0.75) |

## 7. What to take from this (proposals; nothing changed)

1. **Known-answer controls for our scoring code** (from Argona). Add tests in which the answer is known in advance:
   a coin-flip signal must fail; a signal that peeks at the future must pass; an "always CE" rule on a rising
   synthetic market must not count as skill. Argona's controls caught a bug in its own validator. We already have
   no-look-ahead tests (direction engine, order-flow v2, move hints) and a PERFECT baseline in the reports; what is
   missing is an end-to-end check that the AE / AH look rules themselves return FAIL for a coin flip and PASS for a
   peeking signal on synthetic sessions.
   Test-only change, about 2 hours, after the close. Needs the owner's yes (no-hasty-additions rule).
2. **Part BD: lean NO** (was neutral). GammaPin's pre-registered test found OI/gamma "walls" no better than simple
   baselines on 94 expiries; together with our Part AA and BB, the OI-level premise is weak.
3. **No paid tick data, no extra-depth broker** (confirms the zero-cost decision with outside evidence).
4. **Keep our positioning:** an honest app whose validated parts are size, timing and NO TRADE. Market claims of
   57 % win rates or "86 % accuracy" are not comparable: none is measured on real ATM premiums after costs on unseen
   sessions.

## Sources

GitHub projects are linked in the tables above. Other sources:
- SEBI retail algo framework timeline: https://www.business-standard.com/markets/news/sebi-extends-retail-algo-trading-framework-rollout-to-2026-125093000956_1.html
- SEBI finfluencer enforcement: https://www.business-standard.com/amp/finance/personal-finance/no-more-misleading-stock-tips-sebi-cracks-down-on-fraudulent-influencers-125082700154_1.html
- Telegram tip case: https://www.moneylife.in/article/telegram-stocktip-scam-in-unison-metals-busted-sebi-imposes-365-crore-penalty-on-17-including-2-promoters/79584.html
- Option analytics comparison: https://algotest.in/blog/sensibull-alternatives-india/ ; https://www.strike.money/reviews/sensibull-alternatives
- Signal app claims: https://univest.in/blogs/best-options-advisory-app ; https://lemonn.co.in/blog/fno/fno-signals-app-bolt/
- Dhan 20-level depth: https://dhanhq.co/docs/v2/20-market-depth ; pricing: https://dhan.co/support/platforms/dhanhq-api/what-are-the-available-api-subscription-plans-and-how-can-i-subscribe-to-them/
- Upstox full_d30: https://upstox.com/developer/api-documentation/v3/get-market-data-feed
- Angel 20-depth deprecation: https://smartapi.angelone.in/smartapi/forum/post/18147
