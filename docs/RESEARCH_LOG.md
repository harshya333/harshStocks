# Scalping research log (ideas only)

Each entry is reading or desk research. **Nothing here is evidence that a strategy works.** An idea becomes a test only
through a pre-registered Part in `docs/SCALP_RESEARCH.md`, judged on data not used to find it.

## 2026-11-26

**Who makes money in Indian F&O.**
- SEBI's studies say over 91% of individual F&O traders lost money in FY25, with net losses of about ₹1.06 lakh crore.
- The later study (Aug 2026) says proprietary traders had the largest gross profit, and 99% of FPI and proprietary
  profit came from algo entities.
- Reading: the winners are mostly fast market makers and arbitrageurs, who earn the spread and have very low costs. They
  are not directional option buyers.
- Consequence for us: our edge, if any, must be at horizons where speed does not matter: tens of seconds to minutes.
- Sources: Business Standard (FY25), SEBI PDF Aug 2026, Open Magazine (FY26).

**Order-flow predictability.**
- OFI explains price changes over the same interval robustly (Cont, Kukanov and Stoikov).
- Its *forecasting* power decays as the horizon lengthens (CSI 300 futures study; trade-flow imbalance work).
- Deeper book levels add information (Cont, Cucuringu and Zhang: multi-level OFI).
- Kolm, Turiel and Westray ("Deep Order Flow Imbalance") extract alpha at several horizons, but it is strongest at the
  shortest ones.
- Consequence for us: ₹10 in 5 min may be beyond the useful horizon, which favours testing the y15/y20 candidates. These
  are already in Part L.

**Options-specific channels.**
- Futures led options and cash by about 10 minutes in a 1998 AEX study. Newer 1-minute studies find options can lead.
  The result depends on the market, which is why Part Q tests it on NIFTY.
- "Volatility buy pressure" (aggressive buying in calls AND puts together) predicted volatility changes up to 5 minutes
  ahead in a QQQ options study.
- An option buyer gains when implied volatility rises. Our features have per-option aggressor share but no combined
  CE+PE "volatility demand" across strikes. **Candidate feature for the next Part.**

**Cost arithmetic (our own numbers, `charges_per_unit`, premium ₹200, ±₹10 with ₹0.5 stop slip).**

| Lots | Cost per trade | Win rate needed to break even |
|---|---|---|
| 1 | ₹72 | 56.6% |
| 2 | ₹97 | 54.8% |
| 5 | ₹173 | 53.7% |

- Brokerage is fixed per order, so more lots cut cost per unit. The break-even win rate falls only about 3 points,
  because spread and slippage, not brokerage, are most of the hurdle.
- Lot size is the owner's risk decision, not a research result.

**Ideas queued (each needs its own pre-registration before any test):**
1. Heavy-stock lead and VIX features (Part S data, from 27 Nov).
2. CE+PE combined volatility-demand feature.
3. Passive (limit) entry at the bid instead of buying at the ask. It saves about ₹0.65 spread, but beware adverse
   selection; measure fill likelihood from recorded trades.
4. Meta-labelling of P1 bursts.

## 2026-11-26 (second entry, scheduled daily research)

**Day vs night option returns (is an intraday option buyer on the right side?).**
- Muravyev and Ni (*J. Financial Economics* 136, 2020) look at delta-hedged S&P 500 index options.
  - They lose about 0.7% per day in total: about −1% overnight and about **+0.3% intraday**.
  - The same sign pattern holds across maturities, moneyness, equity and ETF options.
  - Their explanation is that option prices underweight how much more volatile the day is than the night.
- Bhat, Pandey and Rao (*J. Futures Markets* 44(8), 2024) find the same asymmetry in **NIFTY options** (NSE, 2017–2020).
  - Short-option positions gain overnight and lose during the day.
  - The effect is weaker on days with large index jumps.
  - The authors say the S&P "volatility bias" explanation does not fit NIFTY. Their reading is that sellers are paid
    mainly for overnight risk.
- Caveats:
  - The NIFTY sample ends in 2020, which is before weekly expiry moved to Tuesday and before the retail-options boom.
  - The returns are **delta-hedged** and daily. Our scalps are directional, unhedged and last minutes.
  - I read only the abstracts and summaries, not the full papers.
- Size check against our costs: a full intraday session's +0.3% is far below our hurdle. One 1-lot round trip costs
  about ₹72 plus ₹0.65 spread, which is roughly 0.8–0.9% of a ₹200 ATM premium. A scalp held for a few minutes collects
  only a small slice of that 0.3%.
- Consequence for us:
  - This is a mild **tailwind, not an edge**. Buying options only intraday avoids the expensive overnight part, and the
    engine already goes flat by 15:14. That rule should never be relaxed.
  - It also suggests ATM implied volatility tends to **drift up during the session**. That drift (if NIFTY has it) helps a
    buyer, and our feature set does not measure it directly.
- Sources: [Muravyev & Ni 2020 (IDEAS)](https://ideas.repec.org/a/eee/jfinec/v136y2020i1p219-238.html),
  [CXO summary](https://www.cxoadvisory.com/equity-options/intraday-versus-overnight-option-returns/),
  [Bhat, Pandey & Rao 2024 (IDEAS)](https://ideas.repec.org/a/wly/jfutmk/v44y2024i8p1320-1337.html).

**Gamma hedging and intraday momentum or reversal (expiry-day flows).**
- Baltussen, Da, Lammers and Martens (*JFE* 142, 2021) test more than 60 futures from 1974 to 2020.
  - The return of the rest of the day predicts the **last 30 minutes** in the same direction.
  - The effect reverses over the next days.
  - They link it to hedgers who are **short gamma**, such as option market makers and leveraged ETFs, because those
    hedgers must trade with the move.
- Gao, Han, Li and Zhou find first-half-hour → last-half-hour predictability in SPY, with out-of-sample tests.
- The mechanism is **contested**:
  - Dim, Eraker and Vilkov (2024, SPX 0DTE) find no evidence that 0DTE open-interest gamma raises index volatility.
  - Another summarised study finds that **positive** net dealer gamma predicts intraday *reversal* in E-mini order
    flow, and that this fades within about 1 hour.
  - Cboe reports small net market-maker exposure in 0DTEs.
  - A 2026 Princeton thesis rejects gamma feedback as the main channel.
  - I read the 0DTE papers only through secondary summaries.
- I found **no NIFTY study** of last-half-hour momentum or of dealer gamma. Indian dealer positioning is not public, so
  its sign would have to be guessed from open interest by strike. That guess is a weak assumption.
- Consequence for us:
  - The documented horizon (≈30 min, end of day) sits at the top of our range. It also overlaps **ATC (Afternoon Trend
    Continuation)**, which must stay untouched. Any test here must be a separate scalping Part and must not alter ATC or
    its records.
  - The more relevant angle for us is the *conditional* one: on **expiry Tuesdays**, large ATM open interest may make
    moves near heavy strikes either stall (pinning or reversal) or run (short gamma). That is a regime filter for the
    existing order-flow model, not a stand-alone signal.
  - Both directions are claimed in the literature, so this is pure hypothesis.
- Sources: [Baltussen et al. 2021 (working paper PDF)](https://www3.nd.edu/~zda/intramom.pdf),
  [Alpha Architect on Gao et al.](https://alphaarchitect.com/2014/08/attention-prop-traders-the-first-half-hour-of-trading-predicts-the-last-half-hour/),
  [Quantpedia on 0DTE and volatility](https://quantpedia.com/do-sp500-0dtes-options-increase-market-volatility/),
  [Cboe "Much Ado About 0DTEs"](https://www.cboe.com/insights/posts/volatility-insights-evaluating-the-market-impact-of-spx-0-dte-options/).

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
5. **Intraday ATM IV drift feature:** ATM implied volatility now minus its value at 09:20 (or over the last 15 min), from
   the Angel recordings. It would be a feature for the order-flow model, judged only on sessions recorded after the
   Part's commit.
6. **Expiry-day gamma regime:**
   - On the weekly expiry day, measure the share of total open interest within ±1 strike of spot, from Breeze 1-s open
     interest (history) or Angel (live).
   - Use it as a conditioning split: are order-flow trade outcomes different in high- versus low-concentration sessions?
   - The direction of the effect is unknown, so the pre-registration must test both signs with a correction.
7. **Last-30-min continuation as a scalp (low priority):**
   - Only as a scalping test on Breeze history, separate from ATC and with ATC untouched.
   - It must report its overlap with ATC days and trades before anyone reads any result.

## 2026-11-27

**Do option buyers get paid for volatility at intraday horizons? (Same-day options and the intraday variance premium.)**
- Vilkov ("0DTE Trading Rules", 2023) looks at SPX same-day options from 09/2016 to 05/2023. Implied variance was
  **above** realized variance up to expiry on average: the variance risk premium (VRP) is positive and significant,
  but small. Simple unhedged strategies seldom paid even before costs.
- Almeida et al. (2025 working paper) find that delta-hedged ATM calls and straddles on 0DTE have **significantly
  negative** average returns. Buyers pay a premium for variance risk.
- An HKUST paper on 0DTE volatility arbitrage (2020–2024) finds large premia, but **transaction costs and estimation
  risk** make the strategies' Sharpe ratios economically insignificant.
- OptionMetrics finds a positive mean and median intraday VRP on SPX and large-cap 0DTEs.
- Caveats:
  - These are all US results. I read only abstracts and secondary summaries, not the full papers.
  - This seems to contradict last entry's Muravyev–Ni "+0.3% intraday" for buyers. It may not: those were multi-day
    options measured only over the trading session, and same-day options also price that day's gap and expiry risk.
  - On NIFTY the sign is **unknown** for our case (weekly options, minutes-long holds).
- **Volatility is forecastable, but that does not make it profitable.** The RLIQ paper (Istanbul exchange) says a
  relative-liquidity measure from the order book forecasts **15-minute-ahead** volatility with an out-of-sample R² of
  12.9%. Adding spread tightness gives over 24%. ML studies (e.g. DeepVol) also report good out-of-sample intraday
  realized-volatility forecasts.
- Consequence for us:
  - This matches our own results. Part M's skill was **volatility only**, and the Part N straddle failed after costs.
    Knowing the market will move is not enough. A buyer profits only when the **realized** move beats the move already
    priced in the premium, plus about ₹72 + ₹0.65 spread.
  - The open question is not "will it move?" but "**will it move more than the option price assumes?**" Our features
    have ATM IV (Part T, `iv_atm`) and order-book depth, but no feature compares a *forecast* of 5–15-min realized
    movement with the IV-implied movement over that window.
  - Base expectation, given the US 0DTE evidence: buying ATM options blindly on expiry day is a **negative-premium**
    position. Any gain has to come from timing, not from holding long volatility.
- Sources: [Vilkov 2023 (CXO summary)](https://www.cxoadvisory.com/?p=45017),
  [Hull Tactical: "0DTE options: tiny edge, huge distribution"](https://hulltactical.com/2026/07/08/0dte-options-tiny-edge-huge-distribution/),
  [Almeida et al. (FMA 2025 PDF)](https://fmai.memberclicks.net/assets/docs/Derivatives2025/Almeida.pdf),
  [HKUST: "Are 0DTE options mispriced?"](https://bm.hkust.edu.hk/bizinsight/2026/04/are-0dte-options-mispriced),
  [OptionMetrics on 0DTE VRP](https://optionmetrics.com/?p=3155),
  [RLIQ paper (LSE PDF)](https://stats.lse.ac.uk/fryzlewicz/rliq/rliq.pdf),
  [DeepVol (arXiv)](https://arxiv.org/pdf/2210.04797).

**Round numbers and stop-loss cascades (do moves speed up through NIFTY's 100-point levels?).**
- Osler (NY Fed staff reports 125 and 150) uses FX dealer order books:
  - Stop-loss sell orders cluster just **below** round numbers, and stop-loss buy orders just **above**.
  - Take-profit orders sit exactly **at** round numbers.
  - In minute data, trends speed up after crossing a round number (cascades) and reverse more often at the number
    itself. The effect lasted hours, not days.
  - She says herself that this does not prove causality.
- In stock **indices** the evidence is weak and mixed:
  - Studies of "psychological barriers" find some barriers in Korea and Taiwan and little in Singapore, China or Italy.
  - Several authors say uneven last digits alone do not prove a barrier.
  - Almost all use **daily** closes.
  - I found **no intraday study on index futures and no NIFTY study**.
- Consequence for us:
  - This is a price-level rule, which is the family that has failed every time so far (SCALP_RESEARCH Parts B/D).
    Low prior.
  - The only version worth anything is as a **conditioning feature** for the order-flow model: does order-flow imbalance
    predict better just after the future crosses a 100-point level? It is not a stand-alone signal.
  - NIFTY strikes are 50 points apart and the heavy-OI strikes are round numbers. So this overlaps queued idea 6
    (expiry-day open-interest concentration). Any test must keep the two separate or test them jointly with a correction.
- Sources: [Osler, "Stop-loss orders and price cascades in currency markets" (NY Fed SR150)](https://www.newyorkfed.org/research/staff_reports/sr150.html),
  [Osler, "Currency orders and exchange-rate dynamics" (NY Fed SR125)](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr125.html),
  [Asian indices barriers study (IDEAS)](https://ideas.repec.org/a/usm/journl/aamjaf01501_83-106.html),
  [MPRA 40960 on barriers](https://mpra.ub.uni-muenchen.de/40960/1/MPRA_paper_40960.pdf).

**Side note: RBI policy mornings.**
- Shaikh and Padhi (2013) find that India VIX tends to **rise before** scheduled macro announcements, including RBI
  policy.
- The RBI working paper 03/2024 (Sensex, daily data) finds that policy surprises move volatility, and that returns
  react only to the "path" (guidance) part of the surprise.
- Press reports (not verified) describe VIX swings on the mornings before RBI's 10:00 decisions in 2026.
- For a buyer this means **IV is likely bid up before 10:00 and may fall after**. A trade opened just before the
  announcement can lose on IV even when its direction is right.
- There are only about 6 such days a year, far too few to test. At most this is an operational no-trade window. Even
  that is the owner's choice and needs a written rule before use.
- Sources: [Shaikh & Padhi 2013 (IDEAS)](https://ideas.repec.org/a/spr/trstrv/v19y2013i4p445-460.html),
  [RBI WP 03/2024 PDF](https://website.rbi.org.in/documents/87730/30842423/WPS+No.+03+2024+Equity+Markets+and+Monetary+Policy+Surprises.pdf).

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
8. **Realized-vs-implied move gap:**
   - At each decision second, compute a forecast of the future's absolute move over the next 5 / 15 min from past data
     only. Candidates: recent realized volatility, spread tightness and 5-level depth, as in RLIQ.
   - Subtract the move implied by ATM IV over the same window (σ·√t·F).
   - Use it (a) as a model feature, or (b) as a pre-registered gate: trade only when forecast > implied + cost buffer.
   - Judge it only on sessions after the Part's commit. It must state in advance which variant is primary.
9. **Round-number crossing (low priority):**
   - A flag for whether the future crossed a 100-point multiple of NIFTY in the last 30 / 60 s, plus the signed
     distance to the nearest 100-point multiple.
   - Use only as a conditioning split of order-flow trade outcomes.
   - Test on Breeze 1-s futures history or on new sessions, with its overlap with idea 6 declared.
10. **Scheduled-event window (operational, owner's decision):** a no-new-entry window around RBI policy releases,
    written down before use. It cannot be validated statistically with about 6 events a year, so it must be labelled a
    risk rule, not an edge.

## 2026-11-29

**Option market-maker inventory: does order imbalance in the option itself push its price?**
- Muravyev ("Order Flow and Expected Option Returns", *J. Finance* 71(2), 2016, US equity options):
  - Option market makers cannot hedge perfectly with the underlying, so they charge for carrying inventory.
  - The inventory part of a trade's price impact is larger than the information part. With an instrumental-variable
    method, a typical inventory shock moves the option price by about 3.7% the same day, about five times the usual
    estimate.
  - Among more than 50 predictors, past order imbalance predicted the **next-day** option return best: one standard
    deviation more imbalance gave about 1% higher return the next day.
- Da, Goyenko and Zhang ("Intraday Option Return: A Tale of Two Momentum", working paper, Jan 2025):
  - Delta-neutral straddles on US stocks show morning and afternoon "momentum" in their intraday returns.
  - They attribute the afternoon part to option market makers managing inventory over the day. Portfolios with
    negative end-of-day market-maker inventory earn more in the afternoon, that day and the next.
- Garcia-Ares and Muravyev (2025) find that market makers absorb large one-sided imbalances around **expiration**,
  with price pressure.
- Caveats:
  - These are US results at **daily or half-day** horizons, on delta-hedged returns. Our holds are minutes and
    unhedged.
  - US data have signed trades (buyer or seller known). Ours do not: Angel gives last trade price and the book, so a
    trade's side must be guessed by comparing it with the bid and ask (Lee–Ready style), and Breeze history has no
    bid/ask at all, so it cannot be signed.
  - I read only abstracts and summaries, not the full papers. I could not extract text from the two PDFs.
- Consequence for us:
  - Part P already has per-option short-window aggressor share and order-flow imbalance. What it lacks is a **slow,
    cumulative** measure: how one-sided the day's buying has been in one strike since the open. That is the inventory
    proxy these papers use.
  - The price pressure in these papers works at daily horizons. Our 5–15-min horizon may be too short to collect much of
    it, and the size (about 1% a day) is small against our ≈0.8–0.9% cost per round trip. Low-to-medium prior; at most a
    feature.
  - On expiry Tuesdays it overlaps queued idea 6 (open-interest concentration). A test must keep the two separate or
    test them together with a correction.
- Sources: [Muravyev 2016 (abstract, vLex)](https://law-journals-books.vlex.com/vid/order-flow-and-expected-855678134),
  [AFA listing](https://afajof.org/management/viewp.php?n=12068),
  [Da, Goyenko & Zhang (Notre Dame PDF)](https://www3.nd.edu/~zda/IntraOption.pdf),
  [OptionMetrics listing](https://optionmetrics.com/?p=2307),
  [Garcia-Ares & Muravyev (FMA 2025 PDF)](https://fmai.memberclicks.net/assets/docs/Derivatives2025/GarciaAres.pdf),
  [Bali, Goyal, Mörke & Weigert, CFR WP 26-02](https://cfr-cologne.de/download/workingpaper/cfr-26-02.pdf).

**Passive (limit) entry: does saving the spread survive adverse selection? (Follow-up on queued idea 3.)**
- Fu, Li and Musto ("Hope at a Reasonable Price", SEC DERA working paper, March 2025, SPXW same-day options):
  - Much of retail-sized 0DTE volume comes from customer **non-marketable limit orders**, and these execute at low
    cost compared with paying the quoted spread.
  - Even a mechanical rule did well: wait about one second for a limit order to fill, then send a market order if it
    has not. Customer gains from that rule were described as substantial.
  - The paper's own figures were not in what I could read, apart from a snippet mentioning a $0.05 half-spread and an
    adverse-selection cost of about $0.006–0.007. Treat those numbers as unverified.
- Albers, Cucuringu, Howison and Shestopaloff ("The Market Maker's Dilemma", arXiv 2502.18625, v2 Nov 2025; crypto
  order-book data):
  - The chance that a resting order fills and its return after filling are **negatively** related. Orders that fill
    easily tend to lose right after the fill; orders that would have gained tend not to fill.
  - The workable cases they find are **contrarian** to the current book imbalance.
- Consequence for us:
  - This is a direct conflict with our own model. Our order-flow model buys when it expects the option to rise. A bid
    placed then fills mostly when the expectation is **wrong** (price comes down to us), and misses when it is right
    (price runs away). So passive entry could save ₹0.65 on the losers and lose the winners.
  - The SEC result is for SPXW, where most passive orders are not driven by a short-term signal, and US routing differs
    from NSE's price-time queue. It does not transfer automatically.
  - The "wait 1 s, then cross" rule is the cheap version worth measuring. With our 1-s recording, it can only be
    simulated conservatively: count a fill only when the ask trades down **through** our price, because our place in
    the queue is unknown.
  - Exits: a target exit is naturally a resting sell at the target, so there the spread is already saved by design.
    Before any test, check how the engine's cost model treats target exits versus stop exits, so the ₹0.65 is not counted
    twice.
- Sources: [Fu, Li & Musto, SEC DERA WP (PDF)](https://www.sec.gov/files/dera-hope-reasonable-prc-2503.pdf),
  [SEC DERA working papers list](https://sec.gov/about/divisions-offices/division-economic-risk-analysis/working-papers),
  [Albers et al. (arXiv)](https://arxiv.org/abs/2502.18625v2).

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
11. **Cumulative session imbalance per strike (inventory proxy):**
    - From the Angel recordings only: signed volume since 09:15 for each recorded CE/PE, with the side guessed from
      trade price against the prior second's bid/ask. Report the share of volume that cannot be signed.
    - Use as a feature for the order-flow model, or as a split of its trade outcomes. Judge only on sessions after the
      Part's commit. The direction is not fixed in advance (pressure could mean continuation or reversal), so both signs
      need a correction.
12. **Passive-entry simulation for model signals (refines idea 3):**
    - For every signal the order-flow model would have traded, simulate (a) market entry at the ask and (b) a bid limit
      for 1 s / 3 s / 5 s, then cross if unfilled. Fill only when the ask trades through the limit price.
    - Primary measure, fixed in advance: net ₹ per signal after costs, (b) minus (a), including the missed winners.
      Also report outcomes of filled versus unfilled signals separately, since that is where adverse selection shows.
    - Descriptive and on new sessions only. A positive result would change execution, not the model, and still needs
      paper-trading confirmation.

## 2026-11-30

**Put-call parity gaps: do option quotes lead, or just lag? (Option-implied future versus the real future.)**
- Muravyev, Pearson and Broussard ("Is There Price Discovery in Equity Options?", *JFE* 107(2), 2013; tick data, 39
  liquid US stocks):
  - They study moments when the stock price implied by put-call parity disagrees with the actual stock price.
  - Option quotes carry **no economically meaningful information** about future stock prices beyond the current stock
    price. When the two disagree, it is the **option quotes that move** to close the gap; stock quotes behave as if
    there were no gap. Most gaps start with a stock move.
  - A larger set of more loosely defined gaps gave the same answer.
- Cremers and Weinbaum (*JFQA* 2010) find that stocks with relatively expensive calls (call IV above put IV at the same
  strike) beat stocks with expensive puts by about 50 bp a week, but this predictability **shrank over their sample**.
  It is a weekly, cross-sectional stock result. For S&P 500 **index** options, a later study finds the IV spread relates
  *negatively* to aggregate returns, so even the sign is not stable for an index.
- NIFTY: Nandan and Agrawal (2018, ten years of NIFTY options) find frequent parity violations but small mispricing. A
  study of about 1.6 million intraday call-put-futures triplets finds **asymmetric** violations (puts relatively
  overpriced) that shrank after short selling was allowed. Neither measures which market leads at the seconds horizon.
- Caveats: I read abstracts and summaries only (the JFE and Inderscience full texts are paywalled). US single-stock
  options are much less liquid than NIFTY ATM weeklies, so on NIFTY the option side might matter more; that is untested.
- Consequence for us:
  - The best evidence says a parity gap is **option staleness, not option information**: the option catches up with the
    underlying. For a CE/PE buyer that is the same channel as Part Q (futures → option lead), but measured directly in
    rupees instead of through lagged returns.
  - Part T already computes F = K + C − P to get ATM IV. The gap **g = (K + C − P) − (real future − its usual basis)**
    is therefore almost free. If g < 0 (synthetic below the real future), the CE is cheap and the PE rich relative to
    the future, so the expected catch-up favours buying CE (and the reverse for PE).
  - Speed is the main doubt. If NIFTY option quotes close gaps within one second (likely for ATM, given algo market
    makers), our 1-s data and retail latency will see a gap only after it is gone. The first question is descriptive:
    **how long do gaps larger than the ₹0.65 spread last**, in seconds.
  - Second use, as execution rather than signal: at a given moment, buy the side (CE or PE) whose quote is relatively
    cheaper in parity terms. That could save part of the spread, but it needs measuring, not assuming.
- Sources: [Muravyev, Pearson & Broussard 2013 (EconPapers)](https://econpapers.repec.org/RePEc:eee:jfinec:v:107:y:2013:i:2:p:259-283),
  [Illinois thesis abstract](https://www.ideals.illinois.edu/items/32247),
  [Cremers & Weinbaum (JFQA)](https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/deviations-from-putcall-parity-and-stock-return-predictability/D9BA8F97580328AAFD7988B092FE5D50),
  [Nandan & Agrawal 2018 (IDEAS)](https://ideas.repec.org/a/ids/gbusec/v20y2018i4p485-502.html),
  [NIFTY put-call-futures parity and short selling (vLex)](https://law-journals-books.vlex.com/vid/options-pricing-and-shortselling-855664310).

**Jumps and drift bursts: does a sudden move with no news reverse?**
- Christensen, Oomen and Renò ("The Drift Burst Hypothesis", *J. Econometrics* 227(2), 2022):
  - Short, locally explosive trends ("drift bursts") occur about **once a week** per asset, across equities, bonds,
    currencies and commodities.
  - **Most are followed by reversion**, i.e. they behave like small flash crashes. Reversion is stronger for
    **negative** bursts with **heavy volume**, which the authors read as a temporary demand for immediacy.
- Xiao, Yin and Zhao ("Jumps, News, and Subsequent Return Dynamics", *J. Financial Research* 43(3), 2020; US index ETFs):
  - 57% of intraday jumps have no macro news.
  - **No-news jumps reverse for at least 60 minutes**; negative jumps reverse more than positive ones.
  - Scheduled-news jumps also reverse; **unscheduled-news jumps continue** (momentum).
- A EuroStoxx 50 futures study (Cogent 2024) finds intraday returns anti-persistent. I found **no NIFTY study** of
  post-jump returns.
- Caveats:
  - Our own **H3 "burst fade" (Parts A/B) failed** on minute index candles (n ≈ 1000, −2.1 points per trade, PF 0.63),
    and H2 momentum burst failed too. Fading big moves is the price-rule family that keeps failing for us. Low prior.
  - The papers measure reversion in the **underlying**. A buyer fading a down-burst buys a CE right after a shock, when
    IV has just jumped. If IV falls back as the price reverts, vega loss can eat the delta gain. Costs are not in these
    papers.
  - I read abstracts and summaries only.
- Consequence for us:
  - The only version that differs from H3 is a **narrow one**: a statistically detected burst on the **1-s future**
    (not a minute ATR multiple), split by volume and sign, with "news" approximated by known event times. That is
    still a price rule, so at most a **conditioning split** of order-flow model outcomes, or a "do not chase the burst"
    guard, not a stand-alone strategy.
  - The option-side measurement matters more than the index side: after a burst, what happens to the ATM CE/PE **mid**
    (delta plus IV) over the next 1–10 minutes? That is where a buyer actually gains or loses.
- Sources: [Christensen, Oomen & Renò 2022 (EconPapers)](https://econpapers.repec.org/RePEc:eee:econom:v:227:y:2022:i:2:p:461-497),
  [arXiv version](https://arxiv.org/abs/2601.08974),
  [Xiao, Yin & Zhao 2020 (IDEAS)](https://ideas.repec.org/a/bla/jfnres/v43y2020i3p705-731.html),
  [EuroStoxx 50 futures persistence (DOAJ)](https://doaj.org/article/2ee761231df844d0b5b686a88081f164).

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
13. **Parity-gap lifetime and catch-up (descriptive first):**
    - From the Angel recordings only, each second: g = (K + C − P from ATM mids) − (future mid − its rolling 15-min
      median basis). Pre-register the basis definition before looking at any value.
    - Step 1 (descriptive): how often |g| exceeds ₹0.65 and how many seconds such gaps last. If almost none last ≥ 2 s,
      drop the idea; we cannot act on it.
    - Step 2 (only if step 1 survives): add side-signed g as a feature to the order-flow model, judged only on sessions
      after that Part's commit. It overlaps Part Q's lead-lag; the pre-registration must say how the two are kept apart.
    - Breeze history cannot be used: it has no bid/ask, so mids and gaps are not reliable.
14. **Post-burst option behaviour (low priority, conditioning only):**
    - Detect bursts on the 1-s future with a fixed rule (e.g. 30-s move ≥ k × rolling 1-s volatility, k fixed in
      advance), split by sign and by volume above/below the session median.
    - Describe ATM CE/PE mid change and IV change over 1, 5 and 10 minutes after each burst, net of costs. Then, only by
      pre-registration, use "minutes since last burst" and burst sign as conditioning splits of order-flow trade
      outcomes. It must declare its overlap with the failed H2/H3 and must not reuse their data for selection.

## 2026-11-30 (second entry, scheduled daily research)

**Deep-learning order-book forecasts: does accuracy turn into tradeable signals? (A check on how we judge our own model.)**
- Prata et al. ("LOB-Based Deep Learning Models for Stock Price Trend Prediction: A Benchmark Study", *Artificial
  Intelligence Review* 2024; LOBCAST framework):
  - They re-ran 15 published deep-learning order-book models in one common framework.
  - **All of them lost a lot of performance on new data**, compared with the figures in their original papers. The
    authors question whether they work in real markets at all and point to a simulation-to-reality gap.
  - Their trading simulation exists, but I could not confirm from the abstract whether costs were included.
- Briola, Bartolucci and Aste ("Deep limit order book forecasting: a microstructural guide", *Quantitative Finance*
  25(7), 2025; 15 NASDAQ stocks, 2017–2019, 10-level tick data):
  - "High forecasting power does not necessarily correspond to actionable trading signals." Standard ML scores (accuracy,
    MCC, AUC) are called inadequate for this. They propose a trade-level measure instead: the chance that a forecast
    becomes a **complete, correct transaction** (entry and exit both right).
  - Predictability depends mainly on **tick size relative to price**. Large-tick stocks (spread usually one tick, thick
    queues at the best quotes) were far more predictable than small-tick stocks. A secondary summary of the paper gives
    mean MCC of about 0.26–0.36 for large-tick against about 0.01–0.11 for small-tick, with the small-tick figure
    falling towards zero at longer horizons. Treat those numbers as unverified; I could not read the results section.
  - Horizons were 10–100 order-book **events**, not seconds, which in liquid stocks is usually well under a minute.
  - A summary says costs were not modelled and that usefulness depends on low-latency infrastructure. Not verified.
- Consequence for us:
  - Both papers back the rule we already follow: judge the order-flow model on **net rupees per trade after costs on
    sessions after the commit**, never on AUC alone. Our V12 lesson (AUC ≈ 0.50) and this literature point the same way.
  - The tick-size result is a **warning about our instruments**. The NIFTY future (tick ₹0.10 on a price near 26,000) is
    an extreme small-tick instrument. An ATM weekly option (tick ₹0.05 on about ₹200, with a spread of several ticks) is
    also small-tick. On this paper's evidence, order-book features should be **weakest exactly where we use them**.
    Low prior for book-shape signals; flow over longer windows (Part P OFI, Part T) is more plausible than queue shape.
  - Our data are 1-second snapshots, not every event. Many book events within a second are lost, so we cannot copy
    event-time methods, and our horizons (minutes) are longer than those in these papers, where predictability was
    already fading.
  - Practical addition for the next model report: alongside net ₹, a "complete correct trade" rate (signal → target hit
    before stop, after costs), so model quality is stated in trade terms. This is a reporting change, but it must be
    written into a Part before any session it is used on.
- Sources: [Prata et al. (arXiv 2308.01915)](https://arxiv.org/abs/2308.01915v2),
  [Springer (AI Review)](https://link.springer.com/article/10.1007/s10462-024-10715-4),
  [Briola, Bartolucci & Aste (IDEAS)](https://ideas.repec.org/a/taf/quantf/v25y2025i7p1101-1131.html),
  [arXiv 2403.09267](https://arxiv.org/html/2403.09267v4),
  [PMC open copy](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12315853/).

**Order-flow "toxicity" (VPIN): does it forecast short-term volatility once you control for activity?**
- Easley, López de Prado and O'Hara proposed VPIN, a volume-time measure of buy/sell imbalance, as a real-time warning
  of toxic order flow. They report that it correlates with future short-term volatility (E-mini, flash crash).
- Andersen and Bondarenko (*J. Financial Markets* 17, 2014; *Review of Finance* 19, 2015) disagree:
  - VPIN is a **poor predictor** of short-run volatility. It peaked **after**, not before, the flash crash.
  - Its apparent predictive power is mostly **mechanical**: it tracks trading intensity and current volatility.
    Controlling for those, it adds **no incremental forecasting power**.
  - The "bulk volume classification" (BVC) used to guess buy or sell side from bar price changes **misclassifies more
    when volatility is high**, which creates a spurious link between "imbalance" and volatility.
  - Neither side reports a clean out-of-sample trading test. This is a dispute about incremental information, not about
    profits.
- Consequence for us:
  - **Directly relevant to queued idea 11** (cumulative signed volume per strike). Our trades are unsigned; we guess the
    side from price against the prior second's bid/ask. Any guessing error that grows with volatility would make a
    "flow" feature look predictive when it is only measuring volatility. A pre-registration must (a) report the
    unsigned share by volatility tercile and (b) judge the feature by its **incremental** value over current volume and
    1-s realized volatility, not on its own.
  - The same control applies to Part T's "volatility demand" and to idea 8's realized-vs-implied gap. If a feature only
    restates current activity, it cannot beat what IV already prices (see 27 Nov entry).
  - Breeze 1-s history has no bid/ask, so any signing there would have to be BVC-style. On this evidence, **do not use
    BVC-signed Breeze volume as an order-flow feature**.
- Sources: [Andersen & Bondarenko 2014 (EconPapers)](https://econpapers.repec.org/RePEc:eee:finmar:v:17:y:2014:i:c:p:1-46),
  [Andersen & Bondarenko 2015 (EconPapers)](https://econpapers.repec.org/RePEc:oup:revfin:v:19:y:2015:i:1:p:1-54.),
  [Kellogg summary "VPIN and the Flash Crash"](https://www.kellogg.northwestern.edu/academics-research/research/detail/2014/vpin-and-the-flash-crash/),
  [CREATES RP 2013-42 (PDF)](https://repec.econ.au.dk/repec/creates/rp/13/rp13_42.pdf).

**Searched but no usable evidence:** intraday theta decay of NIFTY weeklies on expiry day. Results were broker blogs and
forum posts with unsourced time-of-day tables; I found no measured study. Not logged as a finding.

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
15. **Trade-level model scoring:** add a "complete correct trade" rate and net ₹ per signal to the order-flow model
    report, fixed in a Part before the sessions it is applied to. Reporting only; it cannot make a failed model pass.
16. **Incremental-value control for flow features (amends ideas 2, 8, 11 when they are pre-registered):** each flow
    feature is judged against a baseline that already contains current 1-s volume and realized volatility; report the
    side-guessing error rate by volatility level. No BVC signing of Breeze volume.
17. **Expiry-day intraday decay, measured from our own recordings (descriptive, low priority):** on Tuesday sessions,
    ATM CE+PE mid change per 15 minutes with the future's move removed (delta-adjusted), to know the holding cost per
    minute of a scalp. Descriptive only; it would size the time stop, not create a signal.

## 2026-12-01

**Spot-volatility asymmetry: does the same index move pay a CE buyer and a PE buyer the same?**
- Wallmeier ("Smile in motion: An intraday analysis of asymmetric implied volatility", *Algorithmic Finance* 4, 2015;
  Fribourg working paper 427, 2012; EuroStoxx 50 options 2000–2011 and DAX options 1995–2011, about 14 million trades):
  - About 99% of the **intraday** variation of implied volatility is explained by moneyness plus the index level change.
  - The working-paper abstract says the index return moves implied volatility **1.3 to 1.5 times more** than the
    "sticky strike" rule predicts. The published abstract says the intraday smile does not follow the traders' rules of
    thumb (sticky strike or sticky delta). I could not read the full text; the 1.3–1.5 figure is from the abstract only.
- A minute-level S&P 500 index option study (arXiv 1810.12200) finds **delayed, gradual and persistent** implied-
  volatility moves after return jumps, especially after **negative** jumps. Abstract only.
- An intraday return-volatility asymmetry study (AUT working paper, 1- to 60-minute horizons) reports the asymmetry
  grows with the horizon and is strongest at daily frequency; at 1 minute the summary is ambiguous (none in plain
  regressions, present in quantile regressions). Not verified.
- NIFTY: Thenmozhi and Chandra (NSE working paper 9, 2013) and an RBI publication find India VIX changes are negatively
  related to NIFTY returns and **larger after falls than after rises**; during sharp rallies the two move almost
  independently. Siddiqui and Roy (*Decision* 2019) find the asymmetry strongest in the tails. These use **daily** data;
  I found no intraday NIFTY study.
- Size check (my own rough arithmetic, not a measurement): a weekly ATM option a few days from expiry has vega of very
  roughly ₹8–10 per 1 IV point (much less on expiry day). So an IV change of 0.5–1 point during a scalp is ₹4–10, the
  same size as our ₹10 target.
- Consequence for us:
  - When NIFTY falls, IV tends to rise: a PE buyer gains on delta **and** vega, a CE buyer's loss is cushioned. When
    NIFTY rises, IV tends to fall: a CE buyer's gain is **reduced**, a PE buyer loses on both. If this holds intraday on
    NIFTY, a fixed ₹10 target needs a **larger index move for a CE than for a PE**, and CE and PE trades from the same
    order-flow signal should not be expected to have the same hit rate.
  - Our model trains CE and PE together (ATM ±2) and reports them together. A pooled result could hide that one side
    works and the other does not. This is a reporting split, not a new signal.
  - It also bears on the post-burst idea (14) and the IV drift idea (5): after a fall, a PE bought late pays an IV that
    has already risen and may give some back.
  - Measuring it needs only the Angel recordings (ATM mids, future, Part T `iv_atm`, VIX from 27 Nov). Breeze history
    has no bid/ask, so its IVs from last-trade prices would be noisy; use it only as a cross-check, if at all.
- Sources: [Wallmeier 2015 (IDEAS)](https://ideas.repec.org/a/ris/iosalg/0039.html),
  [Wallmeier working paper 427 (IDEAS)](https://ideas.repec.org/p/fri/fribow/fribow00427.html),
  [IOS Press listing](https://content.iospress.com/articles/algorithmic-finance/af048),
  [S&P 500 minute-level IV after jumps (arXiv 1810.12200)](https://arxiv.org/pdf/1810.12200),
  [Intraday return-volatility asymmetry (AUT PDF)](https://acfr.aut.ac.nz/__data/assets/pdf_file/0011/29945/Ihsan-B-Intraday_Return_Volatility.pdf),
  [Thenmozhi & Chandra, NSE WP 9 (PDF)](https://nsearchives.nseindia.com/research/content/res_WorkingPaper9.pdf),
  [Siddiqui & Roy 2019 (IDEAS)](https://ideas.repec.org/a/spr/decisn/v46y2019i3d10.1007_s40622-019-00218-5.html),
  [RBI publication](https://rbi.org.in/Scripts/PublicationsView.aspx?id=21337).

**Time of day and the cost hurdle: are spreads the same all session?**
- NSE stock studies (Asian Economics 28, 2013; Moscow WP 2012-34, both using NIFTY constituent stocks' trade and quote
  data) find a **U-shape**: volume and spreads are high at the open and close, and wide spreads can coincide with high
  volume.
- Options elsewhere differ: FTSE 100 index options did **not** show the US U-shape (attributed to market structure); a
  CBOE equity-options thesis found an **L-shape** (spreads widest in the morning, then flat).
- An NSE study of NIFTY F&O day traders reports day trades are about 46% of option trades.
- I found **no study of intraday spreads on NIFTY index options**. Everything above is indirect.
- Consequence for us:
  - Our cost model uses one spread figure (≈ ₹0.65) all day. If the ATM spread is, say, twice that in the first minutes
    and on expiry afternoons, the break-even win rate (56.6% at 1 lot) is higher exactly then, and a model that is
    flat-out break-even on average can lose at those times and look fine elsewhere.
  - We already record the ATM book every second, so this is a **descriptive measurement**, not a literature question:
    median and 90th-percentile ATM CE/PE spread by 15-minute bucket, split by expiry day vs other days.
  - Activity also drives most of our flow features (see the VPIN entry, 30 Nov). A U-shaped day means a raw feature can
    look predictive just by encoding the time of day. Time-of-day must be in the baseline that flow features are judged
    against (extends idea 16).
  - A no-entry window (e.g. 09:15–09:20) based on measured spreads would be an **execution/risk rule**, decided by the
    owner and written down before use, not an edge.
- Sources: [NSE intraday liquidity paper (Asian Economics, EconPapers)](https://econpapers.repec.org/RePEc:eee:asieco:v:28:y:2013:i:c:p:99-114),
  [Moscow WP 2012-34 (EconPapers)](https://econpapers.repec.org/RePEc:mos:moswps:2012-34),
  [MPRA 35968 (PDF)](https://mpra.ub.uni-muenchen.de/35968/1/MPRA_paper_35968.pdf),
  [FTSE 100 options spreads (Southampton)](https://eprints.soton.ac.uk/37372),
  [CBOE equity options spread thesis (USask)](https://harvest.usask.ca/handle/10388/8317?show=full),
  [NSE NIFTY F&O day-trader paper (PDF)](https://nsearchives.nseindia.com/content/research/comppaper128.pdf).

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
18. **CE/PE asymmetry split of model results:** report order-flow model outcomes separately for CE and PE trades and for
    up vs down future moves, fixed in a Part before the sessions it is applied to. Reporting only; a side that "works"
    in-sample must be re-tested on later sessions before it is used alone.
19. **Intraday IV-to-return beta (descriptive):** from Angel recordings, regress 1-min and 5-min changes in `iv_atm` on
    the future's return, separately for up and down moves, per session. Pre-register the windows and the IV source
    first. If the down-move beta is clearly larger, consider (by a later Part) side-specific targets in index points.
20. **Spread by time of day (descriptive):** median / p90 ATM spread per 15-min bucket, expiry vs non-expiry days, from
    the recordings. Use it to (a) set a time-varying spread in the cost model for future tests, and (b) add time-of-day
    to the baseline in idea 16. Any no-entry window is the owner's risk decision.

**Searched but no usable evidence:** intraday bid-ask spread patterns specific to NIFTY index options. None found.

## 2026-12-02

**Do the heavy NIFTY stocks lead the NIFTY future? (Literature for queued idea 1 and Part T's heavy-stock features.)**
- Huth and Abergel ("High Frequency Lead/lag Relationships – Empirical facts", *J. Empirical Finance* 26, 2014; arXiv
  1111.7103; European stocks and index futures, tick data):
  - Lead-lag is strong at high frequency and **fades at longer time scales**.
  - The **most liquid** instruments (short time between trades, narrow spread, high turnover) lead the less liquid ones.
    The index future is usually the most liquid of all, so in their data it is the future that tends to lead stocks, not
    the other way round.
  - The effect has intraday seasonality and shifts around the US open and macro announcements.
  - Their forecast of the lagging asset's **next mid-quote move** was right about 60% of the time, but the authors say a
    simple market-order strategy **cannot profit** from it because of the bid/ask spread.
- Cont, Cucuringu and Zhang ("Cross-impact of order flow imbalance in equity markets", *Quantitative Finance* 23(10),
  2023; arXiv 2112.13213; US stocks):
  - Once a stock's own multi-level order-flow imbalance (OFI) is used, other stocks' **same-interval** OFI adds nothing to
    explaining its price change.
  - **Lagged** OFI of other stocks does improve forecasts of future returns, in R² and in economic value, but the gain is
    concentrated at **very short horizons and decays quickly**. I read the abstract only; I did not check the horizons in
    seconds or whether costs were included.
- NIFTY: studies on 5-minute and high-frequency data (Sundararajan and Balasubramanian, *IJOEM* 2023; NSE research paper
  183) find the **futures lead the spot index** in price discovery, with the offshore future contributing most in the
  older sample. An NSE paper (Mukherjee and Mishra) finds the lead-lag weakens around firm-specific announcements. One
  unverified study of NIFTY and 41 stocks reports futures leading for about half the stocks and spot leading for the
  other half. I found **no study showing that Reliance, HDFC Bank or other heavyweights lead the NIFTY future** at a
  seconds horizon; that claim appears only in trading blogs.
- Consequence for us:
  - The prior for "heavy stock moves first, NIFTY future follows" is **low**. The NIFTY near future is more liquid than any
    single stock, so on this evidence it should lead or move together with them, not lag. A heavy-stock lead, if it exists
    at all, is most likely **under one second**, which our 1-s snapshots and retail latency cannot use.
  - The version that still makes sense is the Cont–Cucuringu–Zhang one: **lagged order-flow imbalance** across the 10
    heavy stocks (book recorded since 27 Nov) as extra information about the next 1–5 minutes of the future. Even then
    their result says the gain is small and short-lived, so it can only be a feature, never a stand-alone signal.
  - The "60% accurate but not tradeable" result is the same lesson as the 30 Nov deep-order-book entry: a direction
    forecast of the next tick is not money after the spread. Our hurdle (option spread ≈ ₹0.65 plus ≈ ₹72 costs) is
    higher still.
  - Part T already pre-registers heavy-stock features. Nothing here changes Part T; it only lowers expectations and argues
    for a **descriptive lead-lag check** before more heavy-stock features are added in any later Part.
- Sources: [Huth & Abergel (arXiv 1111.7103)](https://www.arxiv.org/abs/1111.7103v1),
  [Huth & Abergel (HAL)](https://hal.archives-ouvertes.fr/hal-00645685),
  [Cont, Cucuringu & Zhang (arXiv 2112.13213)](https://arxiv.org/abs/2112.13213v4),
  [Cont, Cucuringu & Zhang (IDEAS)](https://ideas.repec.org/a/taf/quantf/v23y2023i10p1373-1393.html),
  [Sundararajan & Balasubramanian 2023 (IDEAS)](https://ideas.repec.org/a/eme/ijoemp/ijoem-07-2022-1097.html),
  [NSE research paper 183 (PDF)](https://nsearchives.nseindia.com/content/research/comppaper183.pdf),
  [Mukherjee & Mishra, NSE paper 155 (PDF)](https://nsearchives.nseindia.com/content/research/comppaper155.pdf).

**Stop-losses after costs: when does a tight stop help, and when does it only add cost?**
- Kaminski and Lo ("When Do Stop-Loss Rules Stop Losses?", *J. Financial Markets* 18, 2014):
  - If prices follow a **random walk**, a simple stop-loss rule **always lowers** expected return. A stop can add value
    only when returns are predictable, e.g. when there is **momentum** after losses.
  - Their empirical test is monthly US equities (1950–2004), far from our horizon; it shows the mechanism, not a size
    for us.
- Lo and Remorov ("Stop-loss strategies with serial correlation, regime switching, and transaction costs", *J. Financial
  Markets* 2017):
  - On a large sample of US stocks, **tight stops underperformed** buy-and-hold, mainly because of **trading costs**.
    They helped only for stocks with sufficiently high positive serial correlation.
  - Downside risk fell only modestly.
  - A secondary summary says a **delayed** stop (executed a little after it is hit) did somewhat better than an immediate
    one, mainly for tight stops, because part of the move **reverted** during the delay. Not verified in the full text.
  - Daily-frequency stock results; I read abstracts and summaries only.
- Consequence for us:
  - Our scalps use a fixed ₹ target and ₹ stop, and the break-even win rate (56.6% at 1 lot) assumes the stop slips
    ₹0.5. This literature says the stop's value depends on **what the option premium does in the seconds after a stop
    would be hit**: if it tends to continue (momentum), the stop saves money; if it tends to bounce back (short noise), a
    tight stop locks in losses and pays spread and slippage on trades that would have recovered.
  - This is not a new signal. It is a question about **exit design**, which Part H studied on minute data. It can be
    measured descriptively from the per-second recordings.
  - Danger: tuning stops on past data is a classic way to overfit a strategy that has no entry edge. With no validated
    entry signal yet, better stops cannot create profit; they only change how a zero edge loses. Any change to the
    order-flow model's exits must be pre-registered and judged on later sessions, like any other change.
- Sources: [Kaminski & Lo (MIT DSpace)](https://dspace.mit.edu/handle/1721.1/114876),
  [Kaminski & Lo (EconPapers)](https://econpapers.repec.org/RePEc:eee:finmar:v:18:y:2014:i:c:p:234-254),
  [Lo & Remorov (MIT DSpace)](https://dspace.mit.edu/handle/1721.1/107017),
  [Lo & Remorov (EconBiz)](https://econbiz.de/Record/stop-loss-strategies-with-serial-correlation-regime-switching-and-transactions-costs-andrew/10013011284),
  [CXO summary](https://www.cxoadvisory.com/equity-premium/stop-losses-on-stock-positions-in-depth).

**Searched but no usable evidence:** a seconds-level study showing individual NIFTY heavyweights leading the NIFTY
future. Only blogs; not logged as a finding.

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
21. **Heavy-stock → future lead-lag (descriptive, before any new heavy-stock feature):** from Angel recordings since 27
    Nov, cross-correlation of weighted heavy-stock 1-s mid returns and 1-s OFI with the future's mid return, at lags of
    1–10 s and 1–5 min. Pre-register the lags, the weights and the rule "drop the idea if no lag of 2 s or more adds
    information beyond the future's own OFI". Kept separate from Part T's registered features, which must not be re-tuned
    on this.
22. **Stop-hit aftermath (descriptive, exits only):** from the recordings, every time an ATM CE/PE mid drops ₹X (X fixed in
    advance, e.g. our current stop) from a reference second, the distribution of its mid 5 / 15 / 30 / 60 s later, split
    by expiry vs non-expiry day. It tells whether short drops continue or revert. Any exit change (wider stop, delayed
    stop) needs its own Part and later sessions, and is worth considering only once an entry signal passes.

## 2026-12-03

**How much of a short-horizon option trader's loss is just cost? (Retail 0DTE and SEBI FY26.)**
- Beckmeyer, Branger and Gayda ("Retail Traders Love 0DTE Options… But Should They?", SSRN 4404704, March 2023; SPX
  same-day options, a little over two years):
  - About 75% of retail S&P 500 option trades were in 0DTE contracts by the end of the sample.
  - Retail traders lost more than $70 million in total, and more than $50 million of that (about 70%) was **transaction
    costs**. Average daily retail losses rose from $184,000 to $358,000 after daily expiries began (May 2022).
  - A summary says long retail positions lost on average while short positions were profitable even after fees. Another
    summary gives "about 60%" of daily losses from costs and 60% from 0DTE puts; the figures conflict, so treat all
    percentages as approximate.
  - Retail effective spreads were actually **narrower** than non-retail ones; the burden came from **how often** they
    traded, not from paying unusually wide spreads.
  - I could read only press coverage and the SSRN listing, not the paper. I found no breakdown by moneyness or holding
    period.
- SEBI's FY25–FY26 studies (Aug 2026, as summarised by Policy Edge; the 26 Nov entry used the earlier study):
  - Individuals paid about **₹24,859 crore** in transaction costs in FY26; STT was ₹6,645 crore (27%). Brokerage,
    exchange charges and GST are named but not broken out in the summary.
  - About **4.4 lakh traders were profitable before costs and loss-making after costs.**
  - Traders active on more than 100 days were 42% of the behavioural sample, 94% of turnover and 87% of losses.
  - 93% of that sample were exclusively option **buyers**, and options were 92% of individual losses.
  - The studies are descriptive and do not show cause. I could not read the SEBI PDFs or the Moneylife article (blocked).
- Consequence for us:
  - Two independent sources say the same thing: for frequent short-horizon option trading, **cost is the main loss
    channel**, often larger than bad direction. This matches our own Part Q finding that about 2 points per unit of cost
    is what kills scalps.
  - So a model can have a real but small **gross** edge and still be a net loser, and we would never see the gross edge
    in a net-only report. Reporting **gross (before costs)** and **net** results side by side tells us whether a failed
    candidate is "no signal at all" or "signal too small for our costs". Those two failures call for different next
    steps: drop the idea versus look for fewer, larger moves.
  - Trade frequency is itself a cost lever. The order-flow test already caps trades at 10 a session with a 60 s
    cooldown. These sources favour the larger-target candidates (y15/y20), where the fixed ≈ ₹72 + ₹0.65 is a smaller
    share of each winner. That is a prior, not a result; the pre-registered test decides.
  - Nothing here suggests a way round costs that is open to us: the owner has withdrawn limit entries (Part W), and lot
    size stays the owner's decision.
- Sources: [Beckmeyer, Branger & Gayda (SSRN 4404704)](https://ssrn.com/abstract=4404704),
  [WealthManagement coverage](https://www.wealthmanagement.com/equities/retail-investors-are-in-love-with-same-day-options),
  [Bloomberg coverage](https://www.bloomberg.com/news/articles/2023-04-21/day-traders-lose-358-000-per-day-gambling-on-zero-day-options),
  [Bank Underground on 0DTE](https://bankunderground.co.uk/2024/12/04/zero-day-options-and-financial-market-vulnerability/),
  [Policy Edge summary of the Aug 2026 SEBI studies](https://www.policyedge.in/p/nearly-9-in-10-individual-fo-traders-lost-money-as-participation-fell-18-sebi-studies),
  [SEBI PDF (Aug 2026)](https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1787233506209.pdf),
  [Business Standard (FY25)](https://www.business-standard.com/markets/news/net-losses-of-traders-in-fo-widens-in-fy25-sebi-study-125070701221_1.html).

**How many tries have we made, and what does that do to a future "pass"? (Multiple testing and backtest overfitting.)**
- Bailey and López de Prado ("The Deflated Sharpe Ratio", *J. Portfolio Management* 2014; SSRN 2460551):
  - The best result out of many tried variants is biased upwards just by selection. The deflated Sharpe ratio raises
    the bar according to the **number of trials** and the skew and fat tails of the returns.
- Bailey, Borwein, López de Prado and Zhu ("The Probability of Backtest Overfitting", SSRN 2326253):
  - They estimate, with combinatorially symmetric cross-validation, the chance that the variant chosen as best
    in-sample does worse than the median variant out of sample. Their demonstration paper shows that trying enough
    variants on the same data makes a Sharpe ratio of 1 or more likely by chance alone.
- Harvey and Liu ("Backtesting", *J. Portfolio Management* Fall 2015):
  - They convert a Sharpe ratio to a t-ratio, correct its p-value for the number of tests, and convert back. A t of 3.0
    is significant for one test but may not be after many.
  - The haircut is **not** a flat 50%: it is large for low Sharpe ratios and small for high ones, so marginal strategies
    are hit hardest.
- These are general methods, not market findings; they are well established and widely cited. I read abstracts and
  summaries, not the full derivations.
- Consequence for us:
  - Pre-registration and testing on later sessions (our rule since Part A) already protect each test from in-sample
    tuning. What they do **not** protect against is the **number of separate tests**. Counting only from the headings of
    SCALP_RESEARCH.md: the 9 rules plus D1 (Parts B/D), Part M, Part N, Part Q, Part V, and the order-flow test with three
    candidates (y10/y15/y20) judged at three looks. That is already well over a dozen tries, and the research log has
    queued 22 more ideas, many of them "conditioning splits".
  - If several of those splits are run on the same order-flow trades, each split is another trial. Sooner or later one
    will look good by chance. A split that "works" is exactly the marginal, low-Sharpe case where Harvey–Liu's haircut
    is biggest.
  - The order-flow test's own looks already have a stricter bootstrap percentile (0.5 / 0.5 / 1.5) and Part W halved it
    for a second family, so the idea of spending significance is already in our rules. What is missing is one **running
    count of trials across all Parts**, so that any future pass is judged against the true number of tries.
  - Our samples are small (at most 10 trades a session, 30 sessions at the last look). Minimum-backtest-length
    arguments say small samples with many tries make false passes more likely, which is another reason not to add
    splits casually.
- Sources: [Deflated Sharpe Ratio (SSRN 2460551)](https://papers.ssrn.com/abstract=2460551),
  [Probability of Backtest Overfitting (SSRN 2326253)](https://papers.ssrn.com/abstract=2326253),
  [Backtest overfitting demonstration (eScholarship PDF)](https://escholarship.org/content/qt4hn4t174/qt4hn4t174_noSplash_2bb6c5b6dbbb66bcadbc3d0a05e3af6b.pdf),
  [Harvey & Liu, "Backtesting" (Duke PDF)](https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF),
  [CFA Institute digest](https://rpc.cfainstitute.org/research/cfa-digest/2016/03/backtesting-digest-summary),
  [Man Institute summary](https://www.man.com/maninstitute/backtesting).

**Searched but no usable evidence:** a breakdown of Beckmeyer et al.'s retail 0DTE losses by moneyness or holding
period. Not found in anything I could read.

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
23. **Gross-versus-net reporting for every candidate:** for each order-flow candidate, report mean ₹ per trade
    **before** costs and spread alongside the net figure, and the share of gross profit eaten by costs. Fixed in a Part
    before the sessions it is applied to. Reporting only: a positive gross with negative net is still a FAIL, but it
    says whether to drop the idea or to look for larger moves.
24. **Trial ledger (methodology, applies to all later Parts):** a table in SCALP_RESEARCH.md listing every hypothesis,
    candidate and conditioning split ever tested or registered, including failed and withdrawn ones. Any future Part
    states its trial number and applies a multiple-testing correction (Holm or a deflated-Sharpe check, chosen in
    advance) on top of its own pass bars. It must not change the bars of tests already running.
25. **Limit on conditioning splits:** ideas 6, 9, 14, 18 and similar splits should not each become a separate test on
    the same order-flow trades. If any are used, pre-register them together as one family with one correction, and
    treat a split that passes only as a lead for a fresh test on later sessions.

## 2026-12-04

Today's two angles both concern the new Part X ("moment-start" model, pre-registered 4 Dec). Part X is already
committed and nothing below changes it. Below: background, plus reporting ideas that would need their own amendment.

**Can the order book warn of a big move before it starts? (Jump and large-move prediction.)**
- Mäkinen, Kanniainen, Gabbouj and Iosifidis ("Forecasting jump arrivals in stock prices: new attention-based network
  architecture using limit order book data", *Quantitative Finance* 19(12), 2019; arXiv 1810.10845):
  - Five liquid US stocks, 18 months of order-book data, a ConvLSTM-with-attention network.
  - Order-book inputs improve **jump-arrival** prediction "clearly or marginally, depending on the stock". The target is
    *whether* a jump comes, not its direction. No trading test or costs as far as the abstract shows.
- Boudt and Petitjean ("Intraday liquidity dynamics and news releases around price jumps", *J. Financial Markets* 17,
  2014; DJIA stocks):
  - Jumps coincide with higher trading costs and more demand for immediacy. **Shocks to effective spreads and trade
    counts** are the main drivers of whether a jump happens. Order imbalance is the most informative liquidity variable
    for price discovery, mainly after news.
  - Liquidity supply stays fairly resilient. "The book empties before a jump" is not their headline finding.
- Kong, Zhu and Azencott ("Predicting intraday jumps in stock prices using liquidity measures and technical indicators",
  *J. Forecasting* 40(3), 2021; arXiv 1912.07165):
  - Level-2 data for 1,271 Shenzhen stocks, 5-minute intervals, random forest best. They say jump arrival **and
    direction** are predictable.
  - I found no accuracy or AUC numbers in what I could read, and no cost or trading test. The market is single stocks
    with retail-heavy flow and price limits, very unlike a NIFTY index future. I treat the direction claim as weak
    evidence for us.
- A European Systemic Risk Board working paper on price dislocations (wp152) says predicting them is "extremely hard"
  even with private trade-repository data added to public order-book data. I saw this only in a search summary.
- Consequence for us:
  - The literature mostly supports forecasting **that** a large move or volatility burst is coming (spread, activity and
    trade-count shocks, volatility clustering). It is much thinner on forecasting **which way**. Part X's Part A
    (P(MOVE)) is the better-supported half; Part B (P(UP | MOVE)) is the doubtful half.
  - The jump studies work on tick or event data at sub-second resolution. Part X uses 1-s snapshots on a 5-s grid, so
    the earliest warning signs may already be gone by the time we see them. No source tells us how much survives at
    our speed.

**Is direction predictable just because volatility is? (Direction-of-change forecasting.)**
- Christoffersen and Diebold ("Financial asset returns, direction-of-change forecasting, and volatility dynamics",
  *Management Science* 52(8), 2006; NBER w10009):
  - Volatility that can be forecast produces sign predictability **only when the expected return is not zero**. The
    effect is strongest at intermediate horizons (weeks to months in their setting), and fades at very short horizons,
    where the expected return is negligible next to volatility.
  - Sign dependence is nonlinear and does not show up in autocorrelation or runs tests.
- Christoffersen, Diebold, Mariano, Tay and Tse (*J. Financial Forecasting* 1(2), 2007; Penn WP 06-016): with daily
  MSCI data for developed markets (1980–2004) the approach had "some success" on Brier scores. Daily data, no costs; I
  could not read their numbers.
- Our own arithmetic (not from any paper): Part X's label is +40 before −15 within 300 s. For a **driftless** random
  walk, the chance of hitting +40 before −15 is 15 / (40 + 15) ≈ **27 %**, and that does **not depend on volatility**.
  Higher volatility only cuts the cases where neither barrier is hit in 300 s. So a perfect volatility forecast with
  coin-flip direction tops out at about 27 % success, which is Part X's own break-even. The 45 % pass bar can only be
  met by real **directional** skill in the minutes after the signal (drift or continuation), not by timing volatility.
  This ignores NIFTY's discreteness and jumps, so it is approximate.
- Consequence for us:
  - If Part X fails, the useful question is *which half* failed. A working P(MOVE) with a coin-flip P(UP | MOVE) would
    say "we can see moves coming but not their direction". That calls for a different next step than "we can see
    nothing".
  - A buyer can use a forecast with no direction only through both legs (a straddle). That doubles costs (about 2 ×
    ₹72 + two spreads), and the minute-data straddle (Part N) already failed. So a "volatility only" result is not a
    trading route by default.
  - Part X counts as one more trial in the running count (queued idea 24).
- Sources: [Mäkinen et al. (arXiv 1810.10845)](https://arxiv.org/abs/1810.10845),
  [Mäkinen et al. (RePEc, Quant. Finance 2019)](https://econpapers.repec.org/RePEc:taf:quantf:v:19:y:2019:i:12:p:2033-2050),
  [Boudt & Petitjean (RePEc, JFM 2014)](https://econpapers.repec.org/RePEc:eee:finmar:v:17:y:2014:i:c:p:121-149),
  [Kong, Zhu & Azencott (arXiv 1912.07165)](https://arxiv.org/abs/1912.07165),
  [ESRB working paper 152](https://www.esrb.europa.eu/pub/pdf/wp/esrb.wp152.en.pdf),
  [Christoffersen & Diebold (NBER w10009)](https://www.nber.org/papers/w10009),
  [Christoffersen et al., direction-of-change, international evidence (Penn WP 06-016)](https://www.econ.upenn.edu/sites/default/files/filevault/working-papers/06-016.pdf).

**Searched but no usable evidence:** any study of large-move or jump prediction on index futures with 1-second (rather
than tick) data, or any that reports results after trading costs. Not found.

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
26. **Part X two-half diagnostic (reporting only):** a pre-registered amendment, committed before Part X's first look,
    that reports on the test sessions (a) the skill of P(MOVE) against the MOVE base rate (AUC, Brier) and (b) the
    success rate of P(UP | MOVE) on rows where MOVE = 1 against 50 %. Information only: it must not change Part X's
    label, features, threshold, signal rule, pass rules or look dates.
27. **Driftless benchmark for Part X (reporting only):** next to Part X's success rate, report the rate a random-side
    signal at the same times would get (CE or PE by coin flip, or both sides counted). This separates "we picked busy
    moments" from "we picked the right side". Same rule: fixed before the first look, no change to pass rules, and it
    goes in the trial ledger (idea 24) as part of Part X, not as a new test.

## 2026-12-06

**What does our slowness cost? (The cost of latency, and what it means for a 1-second retail trader.)**
- Moallemi and Sağlam ("The Cost of Latency in High-Frequency Trading", *Operations Research* 61(5), 2013):
  - In their model, an investor who must trade decides from prices that are already old by the time the order arrives.
    Latency cost has a closed form that **rises with the asset's volatility and with its bid-offer spread**.
  - On NYSE stocks from 1995 to 2005, median latency cost roughly **tripled**. Going from human-speed to low-latency
    trading saved about as much as the other execution costs of the cheapest institutional traders.
  - I read the abstract, the Columbia summary and Moallemi's SEC comment letter, not the derivation. I could not check
    the exact formula, including whether it scales with the square root of the delay.
- Aït-Sahalia and Sağlam (NBER w19531) model fast liquidity providers who **pull back when volatility rises**. That is
  the same moment a slower trader most wants to get in. This is a theory paper; I read the abstract only.
- Our own arithmetic (not from any paper, rough):
  - With NIFTY near 26,000 and about 12% annual volatility, one second of movement has a standard deviation of about
    **1.3 index points**. That is about **₹0.65 on an ATM option** (delta 0.5), the same size as our assumed spread.
  - Over a 2–3 s delay (signal second, then our order, then the broker's fill), the noise is about ₹0.9–1.1. On average
    this noise costs nothing.
  - The **systematic** cost appears only if the signal is right about direction *and* the move has begun when we see it
    (momentum, bursts, OFI). Then the part of the move that happens during our delay is lost on every winning trade.
    That loss is a cost the backtest never sees if it fills at the signal second's ask.
- Consequence for us:
  - Our backtests and the order-flow test fill at the ask **of the signal second**. A live retail order reaches the
    exchange a second or more later. For a signal built on the last few seconds of flow, a fill at the signal second is
    the **best case, not a neutral one**.
  - This literature says the hidden cost is largest exactly when volatility is high and spreads are wide. Those are the
    moments that Part X and the OFI model are built to pick.
  - Nothing here changes a registered test. It argues that any candidate that passes should also be **reported at
    delayed entries** (t+1, t+2, t+3 s). An edge that disappears at t+2 s is not usable at our speed, whatever its pass
    result.
- Sources: [Moallemi & Sağlam 2013 (EconPapers)](https://econpapers.repec.org/RePEc:inm:oropre:v:61:y:2013:i:5:p:1070-1086),
  [Columbia research summary](https://business.columbia.edu/faculty/research/cost-latency-high-frequency-trading),
  [Moallemi SEC comment letter (PDF)](https://www.sec.gov/comments/s7-02-10/s70210-135.pdf),
  [Aït-Sahalia & Sağlam (NBER w19531)](https://www.nber.org/papers/w19531.pdf).

**Who moves the index on expiry day? (SEBI's Jane Street order, the new intraday limits, and expiry pinning.)**
- SEBI's interim order (3 July 2025) against Jane Street entities, as reported (I read news and a law-blog summary, not
  the order; the figures differ between sources and the firm disputes the findings):
  - SEBI alleges that on expiry days the group **bought index futures and constituent stocks in the morning** to lift
    the index while holding large option positions, then **sold aggressively after noon** to influence the close.
  - A second pattern was large short positions built in the **last two hours**. The main sample is Bank Nifty from 2023
    to March 2025, with a few NIFTY expiry days flagged too (one in May 2025). The disgorgement order was about ₹4,844 crore.
  - The firm says these were ordinary index-arbitrage trades. This is an allegation, not a proven finding.
- SEBI's response:
  - Since 1 Oct 2025, index-option positions are measured **intraday on a delta (futures-equivalent) basis**: ₹5,000
    crore net and ₹10,000 crore gross per entity, checked at random snapshots at least four times a day.
  - **Expiry-day breaches** carry extra deposits or penalties.
  - Weekly NIFTY expiry also moved from Thursday to Tuesday (1 Sep 2025). A Dec 2025 consultation proposed further
    changes; I did not check its outcome.
- Pinning evidence:
  - Ni, Pearson and Poteshman (*JFE* 78, 2005) find US optioned **stocks** close at strike prices on expiry dates more
    often than chance. They blame both market-maker hedge rebalancing and manipulation by proprietary traders.
  - A US study cited in that literature finds pinning in S&P 500 futures but **not** in SPX index options.
  - For NIFTY, the only academic work I found is an old IIM Bangalore project (about 2010). It found pinning in single
    stocks but did not confirm "max pain". The many "NIFTY expires near max pain" claims come from broker blogs with no
    stated method. **I treat them as unverified marketing.**
- Consequence for us:
  - This is not a signal. It is a warning about **regime breaks in our history**. Breeze expiry-day data before Sep 2025
    are Thursday expiries. Data before Oct 2025 come before the intraday delta limits. Data before July 2025 come from a
    period when, on SEBI's account, at least one large player was pushing index levels on some expiry days. Expiry-day
    behaviour in older Breeze history may not describe today's Tuesdays. Any Part using Breeze must **declare these
    dates in advance** and report expiry-day results before and after them separately. It must not merge them silently.
  - The pattern SEBI describes (morning push, afternoon reversal on expiry day) is a price path that reverses within the
    day. If something like it still happens, a buyer following morning momentum on a Tuesday would be on the wrong side
    after noon. That fits the "conditioning split" family already limited by idea 25, so it must not become another
    separate test on the same trades.
  - Pinning near heavy strikes is already queued (idea 6). Today's sources add nothing NIFTY-specific to it.
- Sources: [Oxford Business Law Blog on the SEBI order](https://blogs.law.ox.ac.uk/oblb/blog-post/2025/07/jane-street-and-expiry-day-trap-unpacking-sebis-crackdown-algorithmic),
  [Business Standard](https://www.business-standard.com/amp/markets/news/sebi-bars-jane-street-orders-rs-4844-cr-disgorgement-market-manipulation-125070400081_1.html),
  [Moneylife](https://www.moneylife.in/article/jane-street-accused-of-massively-rigging-of-indias-derivatives-market-sebi-orders-ban-escrow-of-rs4843-crore-illegal-gains/77585.html),
  [Business Standard on intraday limits (Sep 2025)](https://www.business-standard.com/amp/markets/news/sebi-stricter-intraday-position-limits-options-market-regulation-125090200971_1.html),
  [NSE surveillance circular (PDF)](https://nsearchives.nseindia.com/content/circulars/SURV70553.pdf),
  [SEBI consultation paper Dec 2025 (PDF)](https://www.sebi.gov.in/sebi_data/attachdocs/dec-2025/1764859538149.pdf),
  [Ni, Pearson & Poteshman 2005 (IDEAS)](https://ideas.repec.org/a/eee/jfinec/v78y2005i1p49-87.html),
  [IIM Bangalore repository](https://repository.iimb.ac.in/handle/2074/21032?mode=full).

**Searched but no usable evidence:** a peer-reviewed study of NIFTY weekly-expiry pinning or "max pain", or any
measurement of how NIFTY expiry-day intraday paths changed after the July 2025 order and the Oct 2025 limits. Only
broker blogs; not logged as findings.

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
28. **Entry-delay decay (reporting only):** for any order-flow or Part X candidate, report net ₹ per trade with entry at
    the ask of t+1, t+2 and t+3 s after the signal second, beside the registered t+0 result. Fixed in an amendment before
    the sessions it is applied to. It must not change any pass rule. A candidate whose net result turns negative by t+2 s
    is flagged "not usable at retail speed" even if it passes. Also measure our real signal-to-order delay in paper mode,
    from logs only.
29. **Regime-break dates for Breeze expiry days (methodology):** any Part that uses Breeze history on expiry days fixes
    in advance the break dates of 1 Sep 2025 (Thursday to Tuesday expiry), 3 July 2025 (SEBI order) and 1 Oct 2025
    (intraday delta limits). It reports results before and after the breaks separately, and the after-break sample is
    primary. No new signal; it counts in the trial ledger (idea 24) only if a split is actually tested.

## 2026-12-07

**Does the time of day repeat? (Same-half-hour return seasonality in stocks, and now in options.)**
- Heston, Korajczyk and Sadka ("Intraday Patterns in the Cross-Section of Stock Returns", *JF* 65(4), 2010; all NYSE
  stocks 2001–2005, 13 half-hour intervals a day):
  - A stock that did well in a given half-hour tends to do well **in the same half-hour on later days**. The effect is
    about **3 bp per half-hour** (top minus bottom decile, gross) and lasts up to **40 trading days**.
  - It is strongest in the first and last half-hours but still significant mid-day. It is not explained by size, beta,
    S&P 500 membership, calendar effects, or by the matching daily patterns in volume, order imbalance and volatility.
  - Returns one half-hour apart **reverse** (bid-ask bounce and short liquidity imbalances).
  - **Costs:** the authors frame the result as cheaper execution ("timing trades can reduce execution costs by the
    equivalent of the effective spread") for someone who must trade anyway. A summary of the later sections, which I
    could not check against the text, says a strategy that pays the spread **loses money**. It is a **cross-sectional**
    result for single stocks; the paper has no index, futures or ETF test.
- Da, Goyenko and Zhang ("Intraday Option Return: A Tale of Two Momentum", working paper, OptionMetrics page dated Jan
  2025, PDF version Oct 2025):
  - **Delta-neutral straddles** on stocks show the same pattern: a straddle's return in a half-hour predicts its return
    in the same half-hour the next day, strongest at the open ("morning momentum") and the close ("afternoon momentum").
  - Their explanations: underreaction to volatility shocks in the morning, and option market makers managing inventory
    over several days in the afternoon.
  - I read only the abstract and search snippets. The PDF could not be extracted, so I do not know the sample,
    magnitudes, or whether anything survives option spreads. A related CFR working paper (Bali et al.) returned a 404.
- Market level: Gao, Han, Li and Zhou's first-half-hour → last-half-hour result (logged 26 Nov, idea 7) is the
  market-level relative of this. Bogousslavsky (2016) explains both with investors who **rebalance infrequently at fixed
  times**. For NIFTY I found only volatility and opening-effect studies (U-shaped hourly volatility in NIFTY futures
  2011–2018; a significant first-20-minute effect in the cash index). There is **no NIFTY test of same-half-hour return
  seasonality**.
- Consequence for us:
  - **As a signal for us: weak.** Effects are a few bp per half-hour, cross-sectional and gross. One NIFTY index has no
    cross-section to rank, and a 3 bp NIFTY move (about 8 points) is roughly ₹4 on an ATM option, well below our ₹72 +
    spread round trip.
  - **As a warning for our models: real.** Volume, spread, volatility, order imbalance and (per Da et al.) option
    returns all repeat by time of day. An order-flow model that knows the clock, or whose features carry the clock
    (activity, spread, VIX level), can look skilful partly because it has learned the **time of day**, not the flow. Our
    model's skill should be judged against a **time-of-day-only baseline** trained on the same sessions.
  - The straddle result relates to the volatility-demand features already registered in Part T. If it
    held for NIFTY ATM straddles it would be a volatility (both-sides) effect, not a direction for a CE-or-PE buyer.
- Sources: [Heston, Korajczyk & Sadka (arXiv 1005.3535)](https://arxiv.org/abs/1005.3535),
  [JF version (IDEAS)](https://ideas.repec.org/a/bla/jfinan/v65y2010i4p1369-1407.html),
  [Kellogg Insight summary](https://insight.kellogg.northwestern.edu/article/picking_up_pennies_for_profit),
  [Da, Goyenko & Zhang (OptionMetrics page)](https://optionmetrics.com/?p=2307),
  [Da, Goyenko & Zhang (PDF)](https://www3.nd.edu/~zda/IntraOption.pdf),
  [Gao, Han, Li & Zhou (PDF)](https://www3.nd.edu/~zda/intramom.pdf),
  [Singh & Gangwar, intraday volatility of NIFTY futures (MPRA 89689)](https://mpra.ub.uni-muenchen.de/89689/),
  [NIFTY 50 intraday return patterns (Asian Journal of Management)](https://indianjournals.com/article/ajm-8-3-082).

**Self-exciting order flow (Hawkes processes): is "activity breeds activity" usable at 1 second?**
- Hawkes models treat each order or trade as raising the short-term chance of more orders. They are the standard
  academic model for event clustering in order books. What I found, with how strong it is:
  - Nittur Anantha and Jain (arXiv 2408.03594, 2024; **NSE NIFTY futures**, tick data with exchange order IDs): Hawkes
    models forecast **next-minute OFI** better than Poisson and VAR (Hansen SPA test, 315 rolling forecasts). But it is
    **one day** (19 Sep 2018), the target is OFI, not price, and no trading or costs are evaluated.
  - Nittur Anantha, Jain and Maiti (arXiv 2507.22712, 2025; **NSE BANKNIFTY futures**, three days in Jan 2023): a
    diagnostic study, not a forecast. Filtering out short-lived and often-modified orders changes how strongly book
    imbalance relates to **same-window** returns. According to the extracted summary, the correlations for book-based
    imbalance are tiny (about 0.01), and the authors call trade-based measures "mechanically strong". No out-of-sample
    test and no costs.
  - Cestari et al. (arXiv 2312.16190, 2023; USDT/USD crypto book, 25 days): a Hawkes timing forecast plus imbalance
    beats naive and moving-average timing for **return sign**. They drop the ~80% of events with zero return, report
    results only as charts, and compute profit **without fees**.
  - Morariu-Patrichi and Pakkanen (arXiv 1809.08060) and Sfendourakis and Muni Toke (arXiv 2107.12872) show that
    excitation **depends on the book state** (spread, queue imbalance). These are model-fit papers, not trading tests.
- Consequence for us:
  - **Evidence for profit after costs: none.** The best results forecast **activity or OFI**, not where the price ends
    up net of the spread. Forecasting activity is a volatility channel again, which we already know does not pay an
    option buyer by itself (Parts M and N; the 27 Nov and 30 Nov notes).
  - **Data fit is poor.** Hawkes models need event timestamps (each order, cancel or trade). Angel gives 1-second
    snapshots, so many events fall into one row and their order is lost. We could only build a rough proxy, such as
    decaying counts of seconds with a mid change or traded volume, and Part T's activity features already do much of
    that.
  - The two NSE papers are useful as **proof that exchange order-ID data exist for NSE research**. Their one-day and
    three-day samples are far too small to support anything.
- Sources: [Nittur Anantha & Jain 2024 (arXiv 2408.03594)](https://arxiv.org/abs/2408.03594),
  [Nittur Anantha, Jain & Maiti 2025 (arXiv 2507.22712)](https://arxiv.org/abs/2507.22712),
  [Cestari et al. 2023 (arXiv 2312.16190)](https://arxiv.org/html/2312.16190v1),
  [Morariu-Patrichi & Pakkanen (arXiv 1809.08060)](https://arxiv.org/abs/1809.08060v3),
  [Sfendourakis & Muni Toke (arXiv 2107.12872)](https://arxiv.org/abs/2107.12872v2).

**Searched but no usable evidence:** a study of same-time-of-day return seasonality in NIFTY futures or NIFTY options,
and any head-to-head test of a Hawkes model against plain order-flow imbalance on price direction, out of sample and
net of costs.

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
30. **Time-of-day baseline (reporting only, methodology):** next to every order-flow, Part X or Part Y result, report a
    baseline model that sees **only the clock** (15-min bucket, expiry-day flag), with the same training sessions,
    targets and trade rule. Fixed in an amendment before the sessions it is applied to; it changes no pass rule. If the
    real model's net ₹ per trade does not clearly beat the clock-only baseline, it is flagged "skill may be time of
    day". Counts in the trial ledger (idea 24) only as a report, not as a new hypothesis.
31. **Same-half-hour seasonality of the ATM straddle (descriptive, low priority):** from Breeze 1-second history,
    regress each NIFTY ATM straddle's half-hour return on its return in the same half-hour on the previous 1–5 days.
    Report gross only (Breeze has no bid/ask) and split at the idea-29 break dates. Even a positive result is a
    volatility effect, not a CE/PE direction, and could become a trade only through its own later pre-registration.
32. **Hawkes-style activity intensity (not recommended now):** a decaying count of active seconds (mid change or
    traded volume) on the future and ATM options as a flow feature. Queued only so the idea is not repeated. Our
    1-second snapshots cannot support a true Hawkes fit, and the literature shows no net-of-cost gain over plain OFI.
    Any later use must pass the incremental-value control (idea 16).

## 2026-12-07 (second entry, owner-requested deep search: can direction be found at all?)

After Part Y's Stage 0 failed, the owner asked for a deeper search. Question: is there any documented way to tell
NIFTY's short-term **direction** that we have not tried yet?

**Short horizons: the size of a move is predictable, its direction is not.**
- Portnaya ("The Bounce Has No Direction", arXiv 2606.29591, June 2026, v1, not peer-reviewed; six US instruments
  1993–2026 plus a 21-instrument panel): SPY's lag-1 autocorrelation (ρ ≈ −0.08) comes from the **size** of returns.
  A test on signs alone is not significant (p = 0.11). Abstract only; return frequency and costs not checked.
- Tripathi, Dixit and Vipul (*Finance Research Letters* 41, 2021; 195 most active NSE stocks): order imbalance makes
  short-term returns predictable, most strongly in the first five minutes. The effect is gone within thirty. Abstract
  only.
- Mesfin (arXiv 2605.04004, revised Sep 2026; 947 days of 5-minute MNQ futures, 2021–2025, expanding walk-forward):
  - Five pass rules, including net T ≥ 2 and the same sign in each year.
  - None of 14 OHLCV signal families passed. Eleven had gross moves below the cost floor.
  - Opening-range breakout long reached net T = 0.88, and gap continuation short reached T = 1.46.
  - Abstract only.
- An informal replication of the opening-range breakout on five index CFDs (2015–2026) reproduced the gross effect. Net
  of costs, none differed from zero.
- Consequence for us: Part Y's Stage 0 shows the usual short-horizon pattern, not a coding defect. Held out, MOVE had
  AUC 0.578 and direction 46.9 %. More modelling of the 1-second book for 5-minute direction is not recommended.

**Longer horizons: intraday momentum is common but not universal, and India is untested.**
- Li, Sakkas and Urquhart (*Journal of Financial Markets*, 2022; 16 developed markets): the first half-hour return
  predicts the last half-hour return in 12 of 16 markets, with out-of-sample tests.
- Limkriangkrai and Chai ("Market intraday momentum: APAC evidence", *Pacific-Basin Finance Journal* 80, 2023; ETFs):
  present in China and Japan, weak in South Korea, absent in Hong Kong and Singapore. India is not in the sample.
- Zarattini, Aziz and Barbon ("Beat the Market", SFI 24-97): an intraday "noise area" breakout on SPY.
  - Entries only on the hour and half-hour, a VWAP trailing stop, and flat by the close.
  - The authors' own backtest reports a net Sharpe ratio of 1.33 over 2007–2024.
  - Community re-implementations exist, but I found no independent audit.
  - It is a hold-to-close trend rule, and our own 30-minute momentum-burst tests (Part D) failed.
- An informal NIFTY backtest (The Algo Bench, 25 Nov 2026):
  - Rule: trade the synthetic future in the direction of a large 09:15–09:29 move, from 14:45 to 15:29, with no stop.
  - Over 524 trades (Nov 2022 – Aug 2026) it made +3.0 points a trade after a 2-point cost (t = 1.48).
  - By period: −9.0 points a trade (Dec 2022 – May 2023), +0.5 (Jun 2023 – Jul 2025) and +14.2 (Aug 2025 – Jul 2026).
  - The page reports 240 versions tried and calls the result not beyond luck.
- Consequence for us: this horizon belongs to ATC, which stays untouched, and last-30-minute momentum stays off our
  list. The lesson is that NIFTY's continuation **changes sign over time**, as Part Y's coefficients changed sign from
  day to day.

**What could set the regime? Hedgers' positions, and the data is already in our database.**
- Baltussen, Da, Lammers and Martens (*JFE* 142, 2021) link intraday momentum to hedgers who are short gamma.
- Ni, Pearson, Poteshman and White (*RFS* 34, 2021) find that volatility is lower when delta-hedgers' net gamma is
  positive and higher when it is negative.
- I read both through abstracts and an early draft. Contrary evidence is logged on 26 Nov (Dim, Eraker and Vilkov 2024;
  Cboe).
- There is no peer-reviewed NIFTY study. The search found only vendor GEX pages with unverified claims, and one GitHub
  project that plans such a test and says it knows of no study.
- **Correction to the 26 Nov note** ("Indian dealer positioning is not public"):
  - NSE publishes participant-wise open interest every evening for Client, DII, FII and Pro: long and short positions
    in index futures, index calls and index puts. It is not split by strike and not intraday.
  - Our database already holds it in `participant_oi`: 377 sessions, 2 Jun 2025 – 7 Dec 2026.
  - For the same 377 sessions, `option_eod` holds NIFTY option open interest by strike and expiry, with settlement
    prices.
  - The `candles` table holds NIFTY 5-minute bars for 377 sessions and 1-minute bars for 262 sessions (from 17 Nov 2025).
- Consequence for us:
  - A next-day regime estimate can be built from public data and checked on about 370 sessions, not 6.
  - The gamma sign would still rest on an assumption: that each group holds the same mix of strikes.
  - Indian option sellers may also not delta-hedge the way US dealers do.
- Link note: `nd.edu/~zda/intramom.pdf`, labelled "Gao, Han, Li & Zhou (PDF)" in the first 7 Dec entry, is on co-author
  Zhi Da's page and is listed as the Baltussen et al. paper. Gao et al. is SSRN 2440866.
- Sources: [Portnaya (arXiv 2606.29591)](https://arxiv.org/abs/2606.29591),
  [Tripathi, Dixit & Vipul (IDEAS)](https://ideas.repec.org/a/eee/finlet/v41y2021ics1544612320316779.html),
  [Mesfin (arXiv 2605.04004)](https://arxiv.org/abs/2605.04004),
  [ORB replication on five indices (MQL5 blog)](https://www.mql5.com/en/blogs/post/776235),
  [Li, Sakkas & Urquhart (ScienceDirect)](https://www.sciencedirect.com/science/article/abs/pii/S138641812100001X),
  [Limkriangkrai & Chai (IDEAS)](https://ideas.repec.org/a/eee/pacfin/v80y2023ics0927538x2300152x.html),
  [Zarattini, Aziz & Barbon (SFI 24-97)](https://www.sfi.ch/de/publications/n-24-97-beat-the-market-an-effective-intraday-momentum-strategy-for-s-p500-etf-spy),
  [The Algo Bench, NIFTY intraday momentum](https://thealgobench.com/strategies/nifty-intraday-momentum/),
  [Baltussen et al. (RePEc)](https://econpapers.repec.org/RePEc:eee:jfinec:v:142:y:2021:i:1:p:377-403),
  [Ni, Pearson, Poteshman & White (IDEAS)](https://ideas.repec.org/a/oup/rfinst/v34y2021i4p1952-1986..html),
  [NIFTY expiry gamma project (GitHub)](https://github.com/ShockXR/Nifty-Expiry-Gamma-Exposure),
  [Participant-wise OI explained (AlgoTest)](https://algotest.in/blog/participant-wise-open-interest/),
  [Lim, Chen & Yap (RePEc)](https://econpapers.repec.org/RePEc:eee:finmar:v:42:y:2019:i:c:p:29-55).

**Searched but no usable evidence:**
- Any NIFTY study of intraday momentum, dealer gamma or opening-gap fill rates.
- Any test of the NSE pre-open auction imbalance as a predictor of the opening move.
- Any study of intraday implied-skew changes predicting index direction minutes ahead. The nearest, Lim, Chen and Yap
  (*JFM* 42, 2019), forecasts option skew for skew trades, not direction.

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
33. **Next-day regime map from public positioning (needs the owner's yes first; description before any trade):**
    - Each evening, from `participant_oi` and `option_eod` only, estimate whether the main option sellers are short or
      long gamma near spot for the next session. The method is fixed in advance.
    - Stage A, description only: on about 370 history sessions, does NIFTY's 15- and 30-minute continuation differ
      between the two groups of sessions?
      - Report both signs with a correction, and split at the idea-29 dates.
      - Compare against a naive regime: "did yesterday trend?"
    - It is a regime filter for later direction rules, not a trade. Any option P&L would need its own later Part.
    - It must not change ATC, Part X or the old order-flow test. It must report its overlap with ATC hours, and it
      counts in the trial ledger (idea 24).

## 2026-12-07 (third entry, owner's assignment: why the model sees movement but not direction)

The owner pasted a research assignment: diagnose the direction problem and report **before any code change**. The full
report is in `docs/DIRECTION_RESEARCH.md`.
- Basis: read-only diagnostics on sessions already seen. Nothing is pre-registered, and no app code, running test or
  recorder setting changed.
- **The move half is mostly the clock.**
  - Leave-one-session-out move AUC is 0.64 at 09:15–09:45 and 0.50 within sessions after 09:45.
  - Plain 300-s realised volatility does better: AUC 0.73.
  - 13 of Part X's 14 test signals fell at 09:20–09:49.
- **Direction** is 46.6–53.2 % leave-one-session-out across feature sets; none differs from 50 %.
- **Why.**
  - The order-flow signals predict the spot index 5–120 s ahead (7 of 7 sessions), because the index lags the ATM
    options by 1–5 s.
  - On the ATM synthetic forward (what a CE/PE buyer trades), after a 2-s reaction, the same signals are about 0, then
    slightly negative.
  - Their correlation with the forward's past 30 s is 0.56–0.87: they describe what is already priced.
- **Money.**
  - After 09:45, even perfect direction on every clean 40-point move loses with any selection we have. About 93 % of
    the picks are non-moves.
  - In the opening half hour, perfect direction earns +₹2.79 a unit, and the break-even accuracy is about 68 %.
  - Buying both legs pays +₹0.54 a unit even with perfect knowledge that a move is coming (as Part N found).
- **Owner's new rule (7 Dec).** No futures data or futures-derived features in new work.
  - The running tests (old order-flow test, Part X) keep theirs, unchanged.
  - Idea 33 would use only the option columns of `participant_oi` and `option_eod`.
- **Proposed, each awaiting the owner's yes and its own pre-registration:**
  - E1: an outcome ledger, reporting only. It records outcomes on the index, on the synthetic forward and as real CE/PE
    net, with fixed baselines and NO TRADE as the default.
  - E2: idea 33, options-only, Stage A.
  - E3: opening-half-hour direction, developed on Breeze history, with the verdict on new sessions only.
  - E4 (optional): record ATP.

## 2026-12-07 (fourth entry: E1 and E2 run at the owner's yes)

- **E1 → Part Z, outcome ledger** (pre-registration 34ac279, code 154f32a). It is a measuring tool only.
  - Every baseline loses after costs.
  - A plain causal volatility filter is followed by a clean 40-point move 35 % of the time. There a direction rule
    would need about 59 % accuracy (62.5 % after 09:45).
- **E2 → Part AA, idea 33, options only** (pre-registration 5a895e6, code fec6f7f, one run at 23:14).
  - It used the FII + Pro share of near-spot NIFTY gamma from public option positioning, split against the previous
    60 sessions' median.
  - On 290 sessions (1 Oct 2025 – 7 Dec 2026), it did not separate next-session 15- or 30-minute continuation:
    - 15 min: Δ +0.040, Holm p 0.24;
    - 30 min: Δ −0.007, Holm p 0.85.
  - **Idea 33 is closed.** Details: `docs/SCALP_RESEARCH.md`, "Part AA — Stage A result".
- E3 (opening-half-hour direction) and E4 (record ATP) still await the owner's yes.

## 2026-12-07 (fifth entry: E3 run at the owner's yes)

- **E3 → Part AB, opening-half-hour direction** (pre-registration 46206dc, code 180a369, one run at 23:44).
  - Stage 1 ran on 139 Breeze sessions (14 May – 4 Dec 2026), using the index and options only.
  - The best candidate, LOGIT3, scored 59.5 % [52.7, 66.3]. Fading the move since 09:15 alone scored 59.0 %.
  - 68 % was needed, so E3 closes at Stage 1. There is no verdict stage.
  - The opening's clean-move share is a volatility-regime effect: 1.5–6 % in Jun–Sep and 26–29 % in Oct–Dec. In calm
    months even a perfect side loses at the open.
  - Details: `docs/SCALP_RESEARCH.md`, "Part AB — Stage 1 result".
- **Direction research so far:**
  - E1 is built as a measuring tool (Part Z).
  - E2 (idea 33, Part AA) and E3 (Part AB) are closed.
  - E4 (record ATP) still awaits a yes; it is not expected to fix direction.

## 2026-12-08 (Direction Engine, Part AC, and Basket Flow, Part AD)

- **Part AC — Direction Engine, Stage 0: STOP** (pre-registration 2a4107e, code ae6ccf5, one run at 15:54).
  - Ten option-chain inputs (chain flow, skew change, OI build-up, ATM flow, synthetic lead, momentum, stock breadth)
    in a mirrored logistic engine, leave one session out over nine sessions.
  - First-row accuracy 0.500 [0.441, 0.571] on 232 episodes; pipeline view −4.48 per unit.
  - Found after the result: first-row scoring is biased toward fading (the first row follows a short counter-move).
  - LightGBM on the same inputs held 0.59–0.61 on every row set. That is a description, not a pass. It can be tested
    only on new sessions, with the owner's yes.
- **Part AD — Basket Flow** (pre-registered 15:45 before the Part AC run; amendment A after it).
  - Direction from the ten heavy stocks' executed trades: aggressor-signed rupees over 60/300/900 s, breadth and
    persistence. Fixed signs, nothing fitted on labels.
  - It is scored on all clean rows, because of the first-row bias.
- Details: `docs/SCALP_RESEARCH.md`, "Part AC — Stage 0 result" and "Part AD amendment A".
- **Part AD — Basket Flow, Stage 0: STOP** (code b0c80ef, one run at 16:04).
  - All clean rows 0.516 [0.415, 0.628]; the 1.25 % point 0.393; first rows 0.451; pipeline view −0.67 per unit.
  - Session accuracies range from 0.03 to 0.77: no stable lean.
- **Where direction research stands.** Option chain (AC) and cash-basket flow (AD) both fail on the recorded sessions.
  The one open lead is AC's LightGBM description (0.59–0.61 on every row set). It may be judged only on new sessions,
  and only with the owner's yes.
- **Part AE — LightGBM forward shadow test started at the owner's yes** (pre-registration 47f9e12, code f093018, model
  frozen at 17:06 and committed in b9883aa).
  - It is judged only on full sessions from 9 Dec 2026. The primary measure is all clean rows.
  - Looks at 10 and 20 sessions (about 22 Dec and early January). PASS needs accuracy ≥ 0.58 with bootstrap > 0.52,
    both halves ≥ 0.55, pipeline net > 0 and at least 60 episodes.
- **Part AE amendment A** (4063d8c, before the first test session): a test session counts if ≥ 75 % of its decision
  rows are labelled. The daily commute gap (about 14:15–14:42) leaves 0.85–0.91, so commute days count.
- **Part AF — Absorption, Stage 0: STOP** (pre-registration 02b5073, code d6d0b77, one run at 17:57).
  - Do the ten heavy stocks' hit bid/ask levels hold for 10 s? Support holding and resistance breaking was to mean UP.
  - All clean rows 0.394 [0.348, 0.440] on 8 sessions (8 Dec untouched: 0.320); pipeline −2.17 per unit.
  - Its reverse (0.606) appears only deep inside clean runs (0.494 at the first row) and makes no money in the
    pipeline (−1.69 against RANDOM −1.93), so it is not tested further.
- **Part AG — Liquidity sweep and reclaim, Stage 0: TOO_FEW, closed** (pre-registration 0f25a34, code d4d1df9, one run
  at 18:21).
  - A pierce of the 30-minute low (high) by ≥ 2 points, reclaimed within 2 minutes, was to mean UP (DOWN).
  - 425 events but only 118 clean called rows (< 150). Accuracy 0.305, with FADE at 0.627 on the same rows: the break
    usually resumed. Pipeline −1.80 per unit over 188 trades, against RANDOM −1.97.
  - From now on, new direction ideas are forward-only: the ten recorded sessions have been used four times.
- **Failed code retired** (71cde9e): the nine failed or closed modules (Parts M, N, Q, V, AA, AB, AD, AF and AG) moved to
  `ml_pipeline/retired/` with their tests in `tests/retired/`. Nothing was deleted; reports and this record stay. None was
  ever used by the app. `direction_engine.py` and `orderflow_v2.py` stay until Part AE ends, because AE needs them.
- **Part AH — Day memory, forward-only** (pre-registration 9b99f3c; first test session 9 Dec).
  - At a 15-point, 60-second push, look at today's earlier pushes in the same direction. If most went on, follow; if most
    came back, fade; otherwise no call. The sign is learned fresh each day, because Part Y saw it flip between days.
  - Money-first gate at 10 and 20 counted sessions: at least 60 trades, mean net > 0, the 0.625 % bootstrap point of the
    edge over a random side > 0, and the edge > 0 in both halves.
  - Counts-only dry run on the old sessions: about 25 pushes and 8 calls per session. No net or accuracy was computed.
- **Part AI — Day memory on six months of Breeze history: FAIL** (pre-registration 06b1d76, code 8c25a3c, one run at 23:40).
  - Part AH's rule unchanged, on 132 Breeze days (14 May – 23 Nov). The path is the synthetic forward from put-call
    parity, with no futures read.
  - 707 trades: mean net −1.26 per unit against RANDOM −1.31, edge +0.04. No money and no direction skill (0.474 on
    clean called rows).
  - Part AH's forward test continues as registered, with low expectation.
  - New tool: `ml_pipeline/history_bench.py` judges an index-path idea on 132 days in minutes.

## 2026-12-08 (second entry, scheduled daily research)

**Does a market outside NSE lead NIFTY during Indian hours? (GIFT Nifty, Asian indices, USD/INR.)**
- Sarkar, Guha Deb and Panda ("Information Transmission Performance of the GIFT Nifty Futures: Evidence from
  High-Frequency Data", *JRFM* 18(9), 527, 2025):
  - One-minute prices, 29 Dec 2023 – 27 Jun 2024 (180 trading days). GIFT Nifty futures against the **NIFTY cash
    index** only; NSE NIFTY futures are not in the comparison.
  - Outside NSE hours the last index price is carried forward, which the authors admit adds non-synchronous prices.
    The 09:15–15:30 overlap is not analysed on its own.
  - Hasbrouck information share for GIFT Nifty: 39.8 % or 83.8 % depending on the ordering (midpoint 61.8 %);
    Gonzalo–Granger component share 68 %. Granger causality runs **both ways**. No lag length in minutes is reported.
  - No out-of-sample forecast, no trading test, no costs.
- The earlier 5-minute SGX Nifty result (Sundararajan and Balasubramanian 2023, logged 2 Dec) points the same way: the
  offshore future contributes most to price discovery, then the NSE future, then the spot index.
- Asian markets: Mukherjee and Mishra (MPRA 12788) find same-day intraday return spillovers between India and Hong Kong,
  Korea, Singapore and Thailand, mostly **contemporaneous** (no delay). A 2024 study of Sensex/Nifty against six Asian
  indices finds the link mainly at **the Indian open**. Both are abstract-level reads; neither tests minute-ahead
  prediction or trading.
- USD/INR: no formal minute-level lead-lag study against NIFTY found. Only broker commentary and a TradingView idea, with
  no evidence.
- Consequence for us:
  - **Weak as a direction source.** Every "lead" found is a futures contract leading the **cash index**. Our own
    3 Dec / 7 Dec diagnostics showed the index lags the ATM options by 1–5 s, so any series measured against the stale
    index will look like a leader. What a CE/PE buyer trades is the option, which already moves with the futures. None
    of these papers shows a lead over the **option-implied forward**, and none tests money after costs.
  - **Data and rules.** GIFT Nifty, Hang Seng and USD/INR are not in our recordings; adding them means new feeds, and
    GIFT Nifty and USD/INR are futures, which the owner's 7 Dec rule excludes from new work. Any test would need the
    owner's yes first.
  - The only plausible window is the **open**, where Asian moves are already in the 09:15 gap. Part AB (opening-half-hour
    direction, 59.5 % < 68 %) already covered what our data can say there.
- Sources: [Sarkar, Guha Deb & Panda 2025 (MDPI)](https://mdpi.com/1911-8074/18/9/527),
  [same paper (IDEAS)](https://ideas.repec.org/a/gam/jjrfmx/v18y2025i9p527-d1753205.html),
  [Mukherjee & Mishra (MPRA 12788)](https://mpra.ub.uni-muenchen.de/12788/1/MPRA_paper_12788.pdf),
  [India–Asia return and volatility spillover (JEFAS)](https://www.emerald.com/insight/content/doi/10.1108/JEFAS-06-2021-0082/full/html),
  [SGX Nifty and US indices during Indian closure (Emerald MF-04-2022-0191)](https://emerald.com/insight/content/doi/10.1108/MF-04-2022-0191/full/html).

**Published deep-RL trading on NIFTY and on intraday options: does anything survive an honest test?**
- Mishra, Sharma, Gadhavi, Pant and Kumar ("A Deep Reinforcement Learning Framework for Strategic Indian NIFTY 50
  Index Trading", *AI* (MDPI) 6(8), 183, 2025):
  - 15-minute candles (called "high-frequency"), training Apr 2015 – Apr 2024, one test year May 2024 – Apr 2025, one
    fixed split, no walk-forward.
  - Nine model variants (DQN / DDQN / Dueling DDQN × 3), hyperparameters by "manual trial and error"; the variants are
    compared on the same test year that is reported.
  - Headline results rest on tiny counts: Dueling DDQN V3 Sharpe 1.23 with a 100 % win rate on **3 trades**; DDQN V3
    73 % on **15 trades**. Brokerage "factored in" without a figure; **no slippage and no bid-ask**. Futures-style
    sizing (lot 75), but the series traded is the index.
  - Verdict: not evidence. With 3–15 trades and nine variants judged on the test year, these numbers are what selection
    noise looks like.
- Chang ("A Reinforcement Learning Approach to Backtesting for Options Trading", TU Delft MSc thesis, 2025; S&P 500
  options, PPO agents, eight reward designs): the abstract says many agents "fail to generalize" their training returns
  out of sample. The best reward design gives "small positive test returns". The PDF is embargoed until Sep 2027, so
  frequency, costs and magnitudes are unknown.
- Other RL option papers found (arXiv 2512.12420, 2407.21138) are about **hedging** an option book with costs, not
  short-horizon option buying.
- Consequence for us:
  - Nothing here gives a tested edge for NIFTY CE/PE buying. The one honest out-of-sample report (the thesis) says
    the agents mostly do not generalise, matching our own Parts M, Y and AC.
  - RL adds a decision layer on top of a forecast. Where the forecast has no direction skill (our 7 Dec diagnosis), RL
    has nothing to exploit, and its many tunable parts make overfitting easier.
  - The useful lesson is a **screening rule** for outside claims (idea 35 below).
- Sources: [Mishra et al. 2025 (MDPI AI)](https://www.mdpi.com/2673-2688/6/8/183),
  [Chang 2025 (TU Delft repository)](https://repository.tudelft.nl/record/uuid:82c3edd6-21eb-4bff-8663-85735080c26f),
  [Deep hedging with RL (arXiv 2512.12420)](https://arxiv.org/abs/2512.12420),
  [Deep hedging with IV-surface feedback (arXiv 2407.21138)](https://arxiv.org/abs/2407.21138).

**Searched but no usable evidence:** a minute-level test of GIFT Nifty, Asian indices or USD/INR leading the NIFTY
option-implied forward (rather than the cash index); any peer-reviewed RL or deep-learning study of NIFTY **options**
trading with bid-ask costs and a walk-forward test.

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
34. **External-market lead against the option forward (not recommended now; needs the owner's yes):** if GIFT Nifty or
    an Asian index feed were ever recorded, a descriptive test of whether its lagged 1–60 s returns predict the ATM
    synthetic forward (not the cash index) beyond the forward's own past. It conflicts with the 7 Dec no-futures rule
    for GIFT Nifty and needs a new data feed. Queued only so the idea is not repeated.
35. **Screening rule for outside claims (methodology):** before any paper, app, video or vendor claim becomes a
    pre-registration candidate, record whether it (a) trades something we can trade (NIFTY options, not the cash
    index), (b) states costs and bid-ask in ₹ or bp, (c) has a walk-forward or untouched test period, (d) has at least
    about 100 test trades, and (e) says how many variants were tried. A claim failing two or more is logged as "not
    evidence" and not tested. It changes no pass rule and counts in the trial ledger (idea 24) only as a filter.

## 2026-12-09 (Part AJ, Trend day)
- **Owner, 9 Dec:** "1 algo vr depend nako" — keep building new direction algorithms.
- **Part AJ — Trend day** (pre-registration 5c85fd2, code 4a64c33):
  - Mechanism: institutions' VWAP / TWAP execution leaves a straight 45-minute path. The rule buys the drift side's
    ATM option when ER ≥ 0.40 and the net move is ≥ 40 points.
  - One run on the 132-day Breeze bench: **FAIL**. 507 trades; mean net −0.74 per unit against RANDOM −1.29 and FADE
    −1.83. Edge +0.54 (positive in both halves) but its 0.5 % bootstrap point is −0.46.
  - The trend side is right 75 % of the time on the 9 % of calls that had a clean move. The other 91 % ended at the
    stop or the time exit, so the 5-minute +40 / −15 trade does not fit a slow drift.
  - Retired to `ml_pipeline/retired/`. The Breeze direction-test count is now five (Q, V, AB, AI, AJ).
- **Forward tests, first session 9 Dec:** Part AE and Part AH each scored 1 of 10 counted sessions. No look yet.
- **Part AK — Midday Trend, full analysis** (owner: stop one-off experiments; learn from the failures; build the
  strongest algorithm, well tested). Pre-registration d67693d, code 6d0e25c.
  - Learned from the failures: the 5-minute frame needs about 62 % direction just to cover costs; a horizon of hours
    needs about 55 %.
  - Mapped predictability by horizon on 226 development days (Jun 2025 – Apr 2026, 5-minute index candles). Only one
    pattern stood out: the day's trend → the rest of the day (0.57; 0.60–0.65 for strong trends at midday).
  - Chose an in-the-money strike at the open to cut theta. Validated once on untouched days: **FAIL**.
    - Index direction 0.525 on 80 trades (1 May – 9 Dec 2026).
    - Breeze option net +4.2 per unit, but −17.3 in the first half and +19.8 in the second.
  - Afterwards, description only: the plain effect fell from 0.573 to 0.498. It switches on and off by month, and
    the switching is not predictable from recent days (correlation ≈ 0).
  - Retired. The Breeze direction-test count is now six (Q, V, AB, AI, AJ, AK).
- **Part AL — data audit, failure diagnosis, cost-hurdle Trade Gate** (owner: one final, carefully researched
  approach; a reliable NO TRADE beats a fabricated direction). Pre-registration 90eb3a1, code e15e0a8.
  - **Audit.** The recorder cannot see trade-by-trade aggression: one last trade per second among about 360 lots;
    the LTP is outside the quote 39 % of the time. Aggregated pressure still tracks the index (same-window
    correlation 0.46–0.75).
  - **Diagnosis.** Direction is predictable for seconds to about 2 minutes (0.54–0.60 on unseen days, stable on 11 of
    11 days), but an ATM round trip needs 0.64–0.79. At ≤ 10 s even a perfect call loses. The cause is cost against
    decay, not overfitting (in-sample is only 0.5–1 point above unseen) and not the extraction.
  - **Walk-forward (8 days).** The label is EDGE_FOUND, but it comes from a rule defect. All 37 trades were on one
    day, where a day-bootstrap cannot measure doubt. The trade t-statistic is 0.38, and that cell's own full record
    was −2.24 that day. **No edge.**
  - **NO TRADE was reliably right.** Avoided losses averaged −1.05 to −1.26 per unit at every horizon, with 95 %
    points < 0.
  - **Next.** Forward check only, from 10 Dec: ≥ 30 trades on ≥ 5 days. A NO-TRADE gate panel is proposed to the
    owner.
- **Part AM — Burst direction audit** (owner: keep the movement detector, solve only UP/DOWN after it fires; description
  only).
  - **After the live P1 trigger, NIFTY continues 0.47–0.50 of the time** over 2–20 min (261 sessions, 5,578 triggers;
    mean ±0.3 points). The detector finds a move that has happened, not the next one's direction.
  - **At the trigger, nothing beat 0.52–0.55 in a stable way:**
    - recorder book features (0.44–0.58, unstable);
    - option writers' ATM OI on 72 Breeze development days (0.51–0.55; 37 of 72 days);
    - CE/PE volume during the burst;
    - the implied-vol response.
  - No candidate survived development, so the untouched Breeze days (1 Sep – 24 Nov) stay unspent.
  - **Validated direction after a burst: UNCERTAIN.** Parts AE and AH remain the forward judges.

## 2026-12-09 (second entry, scheduled daily research)

Both topics follow from Part AL's diagnosis: direction is predictable at 0.54–0.60 for seconds to about 2 minutes, but
an ATM round trip needs 0.64–0.79. Today's question is whether the gap can be closed from the **cost side** (paying
less per trade) or the **selection side** (trading only the most confident calls).

**Execution timing: do skilled option traders really pay the quoted spread?**
- Muravyev and Pearson ("Options Trading Costs Are Lower than You Think", *Review of Financial Studies* 33(11), 2020;
  working paper 2015):
  - Tick data for 37 US stocks and 2 ETFs plus their options, Apr 2003 – Oct 2006 (882 days). These are equity
    options, not index options.
  - The "fair value" of an option is estimated by a regression on recent **underlying price changes** and other
    high-frequency public information, not taken as the quote midpoint.
  - Imminent option quote changes are predictable from the underlying's recent moves. Traders who time their orders
    buy when fair value is near the ask, and sell when it is near the bid.
  - Measured against fair value, timed trades paid an effective spread of about 1.3 cents. The conventional effective
    spread was 6.2 cents and the average quoted spread 8.1 cents. Untimed trades paid the conventional spread. About
    40 % of trades were timed (54 % in the last month), mostly by proprietary and institutional traders.
  - The summaries I could read do not state the catch-up horizon in seconds. They also have no test of whether a
    1-second trader could capture the gain. The authors say the timing is likely beyond most individuals.
  - I read only secondary summaries (CXO Advisory, the publisher's abstract), not the full paper. The numbers above come
    from the 2015 working-paper summary and may differ slightly in the published version.
- No study was found that measures how many seconds NIFTY (or any index) option quotes take to catch up with the
  underlying. The closest are stale-quote papers on index option–futures arbitrage, which say the gaps are short-lived.
- Consequence for us:
  - **The saving is capped by our cost structure.** Timing can shrink only the spread part (≈ ₹0.65 round trip). The
    fixed ≈ ₹72 per lot of brokerage and charges does not change. Even a perfect timer recovers part of the ₹0.65,
    so the 0.64–0.79 hurdle would drop only modestly. That is not enough on its own to reach the 0.54–0.60 we see.
  - **Our own data already points the same way.** The 3 Dec / 7 Dec diagnostics found the index lags the ATM options by
    1–5 s, and the 30 Nov parity-gap entry found option gaps are mostly staleness. That fits Muravyev–Pearson, but it
    also means the **index** is too slow to serve as the fair-value anchor. The fast input in their design is the
    underlying, which for us would be the near future. The owner's 7 Dec rule bars futures-derived features in new
    work, so an options-only anchor (the synthetic forward from other strikes) would be needed. Whether it is fast
    enough is unknown.
  - It differs from Part W (passive limit entry, rejected by the owner on 2 Dec): this keeps marketable orders and only
    shifts the entry second.
  - At best a cost-trimming layer for a trade that already has an edge. It cannot create one.
- Sources: [Muravyev & Pearson 2020 (IDEAS)](https://ideas.repec.org/a/oup/rfinst/v33y2020i11p4973-5014..html),
  [same paper (EconPapers)](https://econpapers.repec.org/RePEc:oup:rfinst:v:33:y:2020:i:11:p:4973-5014.),
  [CXO Advisory summary of the 2015 working paper](https://www.cxoadvisory.com/equity-options/timing-option-trades-to-suppress-trading-frictions/),
  [Index options–futures arbitrage with bid/ask data (EconBiz)](https://www.econbiz.de/Record/index-options-futures-arbitrage-a-comparative-study-with-bid-ask-and-transaction-data/10012787661).

**Trading only the confident calls: how much accuracy does abstention buy?**
- Chalkidis and Savani ("Trading via Selective Classification", ICAIF 2021, arXiv 2110.14914):
  - Five CME metal futures, 30-minute bars from tick data, Feb 2011 – May 2019; anchored walk-forward.
  - Classifiers may abstain (stay flat). Binary up/down models at 37–63 % coverage gained only **1.4–2.9 accuracy
    points**: logistic regression 53.2 → 54.6 % (63 % coverage) and 53.5 → 55.8 % (48 %); LSTM 53.7 → 56.5 % (38 %).
  - A three-class version with a "small move" class reached 63 % accuracy, but only at **18 % coverage**. Its backtests
    were **worse** than the binary ones despite the higher accuracy.
  - Costs: slippage in ticks (0.3 ticks in the main table), no commissions, and a constant cost per trade the authors
    call fit only for relative comparison. Sharpe ratios are mostly negative for random forests and LSTMs; the best
    positive one is 0.33. There are no trade counts, no significance tests, and many variants (4 model families × 4
    feature sets × 12 hyperparameter sets × label schemes). The authors call it a proof of concept.
  - Screening rule (idea 35): it fails (a) (futures, not options), (b) (no ₹ or bp costs) and (d) (no trade counts).
    **Not evidence.** It is useful only as a rough measure of how much abstention can lift accuracy.
- Consequence for us:
  - Our 0.54–0.60 would need to rise to 0.64–0.79. The published lift from abstention is **2–3 points**, not 5–20.
    Getting to the 60s took dropping to under a fifth of the calls, and even then the money got worse. That is because
    the confident calls cluster where the cost-to-move ratio is not better.
  - This agrees with Part AL: the cost-hurdle gate found NO TRADE reliably right, but no trading subset with an edge.
    A confidence threshold on the existing direction scores is unlikely to be the missing piece. Any threshold must be
    set before the test, since choosing it afterwards is the variant-selection problem of idea 24.
- Sources: [Chalkidis & Savani 2021 (arXiv)](https://arxiv.org/abs/2110.14914),
  [HTML version (ar5iv)](https://ar5iv.labs.arxiv.org/html/2110.14914).

**Searched but no usable evidence:** a seconds-level measurement of NIFTY option quote staleness against the future or
the index; a study of NIFTY option bid-ask spreads by moneyness at intraday frequency (only a 2024 pricing-accuracy
paper noting ATM and OTM contracts are more liquid); a high-frequency abstention study with costs in ₹ or bp and an
out-of-sample test.

**Ideas queued (adds to the list above; each needs its own pre-registration before any test):**
36. **Entry-second timing against an options-only fair value (descriptive first; needs the owner's yes):** from the
    Angel recordings, estimate an ATM CE/PE fair value from the synthetic forward of other strikes (no futures inputs),
    and measure how often the ask sits below fair value by more than ₹0.10 and for how many seconds. Report the ₹ per
    trade it would save on Part AE / AH / AL forward signals, against the ≈ ₹0.65 spread and the fixed ≈ ₹72 per lot.
    It is a cost layer only; it must not be reported as an edge.
37. **Coverage–accuracy curve for any existing direction score (reporting only):** for Part AE and Part AL scores,
    report accuracy and net ₹ at fixed coverages (100 / 50 / 25 / 10 %), chosen before the look, next to the
    random-side benchmark (idea 27). No threshold may be picked from these results for trading without a fresh
    pre-registration on untouched days.

- **9 Dec 2026, 19:42 — Part AN (move start, description only): NO_CANDIDATE.**
  - 854 big clean moves (+20 before −5 within 10 min) on 11 recorder days.
  - No order-book or flow input told UP from DOWN at the start (best: `lead_chg5` 0.588 < 0.60).
  - The price path's 0.33 is a selection effect: starts sit at turns.
  - `lead_chg5` is the options leading the index: strong signals lose ₹1.30–1.71 per unit on ATM CE/PE, 0/11 days
    positive, even in-sample.
  - Nothing to the app. AE and AH forward tests continue.

- **9 Dec 2026, 20:50 — Part AP (pre-burst direction; owner's pasted brief): NO_PREDICTIVE_VALUE.**
  - **Data audit:** 1-s snapshots hide the inside of the second (88 % of stock and ~100 % of ATM option traded
    seconds hold several trades). Executions vs cancellations are separable in only 3 % of stock queue falls and 0 %
    of option ones. Timestamps are whole seconds. No event sequence exists in this feed.
  - **102 P1 bursts:** walk-forward LR 0.493 and COMPOSITE 0.410 at the burst window's start. Top-decile trades
    lost ₹1.39–2.73 per unit, 0/5 test days positive.
  - **Timing:** direction is visible only after the burst starts (0.67 at +60 s, 0.95 at +120 s).

- **10 Dec 2026, 01:25 — Part AQ (early confirmation entry; owner's pasted brief): NO_EDGE.**
  - Point-in-time triggers after 1 or 2 minutes of a move (|move| ≥ 1, 1.5 or 2 × ATR, EMA agreeing), with P1
    (3 minutes) as the reference; 194 development and 67 validation index days; ATM CE/PE nets on 75 Breeze
    development days and 11 recorder sessions. Reserved Breeze days not read.
  - Continuation after confirmation: 0.46–0.50 on development at 2–20 minutes; validation mostly 0.52–0.55 at 10–20
    minutes only, the month-to-month swing seen in Parts AM and AK.
  - 40 % of 1-minute triggers became bursts and continued 0.80; the other 60 % continued 0.30. Real time cannot tell
    them apart. That is where Part AP's 0.67 / 0.95 came from.
  - ATM nets: −₹1.2 to −1.8 per unit at every hold; 0 of 35 combinations pass. A perfect hindsight exit would give
    +₹8.5–12.3, so the premium moves, but no fixed or rule-based exit keeps it.

- **10 Dec 2026, 01:39 — Part AR (the "real start" model; owner: "catch the move before, give 100 %"): NO_GO.**
  - A start trigger in the first seconds of a move (a 60-s move ≥ 1 × ATR at a new extreme, on the 1-s synthetic
    forward). A model with 21 inputs (move shape, breakouts, regime, trend, option volume and straddle, time, day
    memory) then judged each start: real (+12 before −8) or false.
  - 75 Breeze development days: 655 starts, only 26 % real. Logistic and LightGBM, monthly walk-forward: out-of-sample
    AUC 0.54 / 0.51. The best variant lifted the real share to about 0.31, where about 0.5 is needed. Every variant
    lost ₹1.6–2.5 per unit, in every month.
  - The reserved Breeze days were not opened. Nothing goes to the app.

- **10 Dec 2026, 02:30 — Part AS (next 3-min / 5-min candle SIZE; owner: "pudhchi candle kashi bannar"): PASS; panel added.**
  - At each candle's open, a three-input forecast of its high − low (last 3 candles, today's average, usual size at
    that time) with a band meant to hold about 6 of 10 candles. Colour (direction) is not forecast: 48–49 % green.
  - Breeze May–Aug walk-forward (65 out-of-sample days): rank correlation 0.63, band held 57 %, 31 % better than the
    time-of-day typical size. One-time validation on the 11 recorder days (live index): 0.46, band 58–60 %, 26 %
    better. Reserved Breeze days not read.
  - "NEXT CANDLE SIZE" panel on /scalping, size only, no signal; daily forward log in `data/candle_range/`.

## 2026-12-10 (owner's permanent master instruction: full ownership; records; data audit)
- **Owner, 10 Dec about 02:40:** take complete ownership (owner / CTO / lead quant). Keep six records; report with
  evidence; carry the highest-priority work forward; ask only for paid services, scope changes, live orders and capital.
- **Records created:** `PROJECT_STATUS.md`, `FAILED_EXPERIMENTS.md` (root causes R1–R8 and every failed part),
  `NEXT_ACTIONS.md`, `MODEL_PERFORMANCE.md`, `ARCHITECTURE.md` (this log already existed).
- **Recorder data audit** (`ml_pipeline/research/data_audit/recorder_audit.py`, 11 days, engineering check):
  - Good: 0 duplicate rows, 0 crossed quotes, ATM CE/PE two-sided quotes in 99.5–100 % of seconds.
  - **Defect 1, index freeze:** on 5 of 11 days the index LTP stayed identical for 795–897 s from about 15:15, while
    exchange timestamps advanced and options traded. The page showed it as live. Fixed for display: an index-freeze
    guard in `scalp_engine.py` (≥ 60 s → NOT LIVE, logged; P2 and the candle panel stop). Tick stream unchanged.
  - **Defect 2, clock:** the Windows Time service is stopped; recv − exchange time is −3.9 s to +1.1 s by day; the PC
    is 1.6 s behind NTP. Fix needs the owner's OK (system setting).
  - **Defect 3, monitoring:** Part X's daily scoring had not run since 7 Dec. Caught up (5 test sessions, 20 signals,
    5 % success against a 45 % pass bar; first look at 10 sessions) and added to the daily scoring task, together
    with the Part AS forward check and the audit.
- **Honest position on direction:** unchanged. No new direction experiment was started, because no genuinely new
  input exists on the data we have. Next steps and the two owner decisions (a new data source; the horizon) are in
  `NEXT_ACTIONS.md`.

## 2026-12-10 (second entry: post-mortem of the 09:30 fall; descriptive, no test, no new rule)
- **Owner's question (about 10:35):** PE moved strongly today; was there a hint in the data beforehand?
- **What happened:** NIFTY rose from 25,946 at 09:15 to about 26,008 at 09:30, then fell about 130 points to 25,878
  by 09:55 (recorder 1-min closes).
- **What the running models said beforehand** (`data/live_shadow/2026-12-10.pkl`, order-flow shadow test, ATM rows):
  - 09:20–09:31: the model leaned PE. PE p_y20 was 0.47–0.58 and CE's 0.21–0.31; PE p_y15 was 0.44–0.58 and CE's
    0.21–0.47. Only one reading, PE p_y20 0.582 at 09:25, crossed the pre-registered 0.575 threshold.
  - 10:08–10:16 it leaned CE (CE p_y20 0.43–0.53); NIFTY did not rise in that window.
- **Why this is not evidence of a hint:** the same model's leans on its 5 unseen test sessions (2–9 Dec,
  `orderflow_model_report.json`, 9 Dec 18:54) were:
  - y15: AUC 0.52 (lower bound 0.43), 16 trades, −₹381 a lot on average;
  - y20: AUC 0.48, 7 trades, −₹560 a lot.
  - Picking the day after the move and finding a lean is the selection trap R7. The forward test judges it at 10 test
    sessions; it is not changed.
- **CE/PE payoff asymmetry** (queued ideas 18–19, 1 Dec): Part Z's table already shows near-symmetric payoffs per unit
  (clean up: CE +24.06; clean down: PE +22.10), and "always PE" lost. ATM IV barely moved today (13.4–13.8). No case
  for a separate study now.
- **Clock sync:** the elevated prompt was cancelled at 10:28; the owner will run the four commands himself (offset
  then +1.79 s). Status in `NEXT_ACTIONS.md` #3 unchanged until verified.

## 2026-12-10 (third entry: Part AT hint check, at the owner's "Ho, jod")
- Pre-registered (1b59554), coded (7fe6540, fix 3d5e015), run once at about 10:55 on 2–10 Dec; added to the daily
  scoring task. Reporting only.
- 47 big moves (≥ 40 points in 15 min). The order-flow model's 10-minute lean pointed right before 11, wrong before
  4–5, and showed no lean before 31–32.
- In lean minutes, a same-direction big move followed about twice as often as the base rate (PE lean 16.5–17.1 % vs
  8.8 %; CE lean 14.7–18.2 % vs 7.8 %), and opposite moves less often than the base.
- But the lean is mostly a day-long tilt on about 5 days (4 favourable, 1 even), the same "which way is the day going"
  effect that failed on history (Parts AI, AK), and the model's own threshold trades lost money. Watched daily; no
  rule, no signal. Details: `docs/SCALP_RESEARCH.md`, "Part AT — first run".

## 2026-12-10 (fourth entry: Part AU discovery scan, at the owner's push to find pre-move hints)
- Scanned 134 features before 2–10 Dec big moves. The clear hint: **moves snapped back toward the day's open**
  (down moves from near the day high, up moves from near the low). On 76 Breeze history days it does not hold
  (fade right 48.6 %; June yes, July–August the opposite). The mode switches over days (25–30 Nov follow, 1–9 Dec
  fade) and earlier days do not forecast it. Smaller consistent flow item: CE aggressor share. No rule.
- Amendment 3 (regime drivers known by 09:30, at the owner's "Ho, shodh"): only yesterday's net move kept its sign
  in May–Jul, Aug and the recorder days (after an up day, snap-back days more likely; correlation +0.16 to +0.33).
  Implied volatility, expiry distance, gap and the opening range flipped between periods. No reliable regime
  forecast yet.

## 2026-12-10 (fifth entry: P2 audit, Part AV, after two P2 losses in a sideways market)
- The exact P2 rule on 73 Breeze days: −₹1.23 a unit, win 40 %, no better than a random side. Its worst trap is
  FOLLOW in a choppy market (−₹3.55, win 30 %) and calls at a new day high/low (−₹2.92). Candidate chop guard
  awaits the owner's yes.

## 2026-12-10 (sixth entry: owner's DEEP RESEARCH MISSION — Parts AW, AX, AY)
- **AW (Model v2):** predicted the CE and PE net directly with 34 causal context inputs (stretch, range position,
  chop, candle size, fade memory, gap, yesterday, IV proxy). July + August unseen: −₹1.36 a unit, same as random.
  Direction given a big move: AUC 0.48–0.51.
- **AX:** real premium of the exact strike, held 2–20 min with no stop: NO_GO at every horizon. One lead: buying in
  volatility bursts looked positive (+₹0.37 to +0.59 at 10–20 min).
- **AY:** that lead, pre-registered as a non-overlapping rule: −₹0.24 a unit, −₹0.86 without the best 3 days. Failed
  at stage 1; reserved days unopened.
- **Diagnosis (new root cause R9):** the measured losses (−₹1.2 to −1.4) equal the round-trip cost of one lot
  (₹1.21–1.40). Before costs, buying the ATM option is a fair bet in every slice checked. A buyer needs a direction
  edge the data does not show, or lower costs (at 5 lots per order the cost is ₹0.63–0.82 a unit).

## 2026-12-10 (seventh entry: Route 3, data sources, at the owner's decision; no purchase)
- Compared NSE historical order and trade data, the NSE real-time F&O tick-by-tick feed, Fyers TBT, Dhan 20 / 200
  depth, Upstox 30 depth, Kite, TrueData / Global Datafeeds. Details and sources: `docs/DATA_SOURCES_RESEARCH.md`.
- Only NSE's own historical order and trade files carry true trades, the aggressor (by order linkage) and order
  events, with jiffy timestamps. Broker feeds are faster or deeper snapshots of what we already have.
- Recommendation: no broker depth upgrade; Phase 0 (free: NSE sample files, layout check, price quote); a pre-
  registered nested test (snapshot model A vs A + order / trade features B) before any purchase decision.
- Part AZ (30–120 min holds, research only): NO_GO at every horizon; the premium stays a fair bet before costs and
  the side is not learnable from our inputs. The 2–20 min scope stays; longer holds are not a way out on this data.

## 2026-12-10 (eighth entry: Route 3 Phase 0, NSE spec + sample + parser; nothing bought, no email sent)
- Downloaded NSE's specification v1.19, the free F&O Order & Trade sample (300k orders, 300k trades) and the
  pricing file. Built `ml_pipeline/research/nse_tbt/nse_hist.py` (parser, field checks, book replay, aggressor).
- Data quality PASS: 0 spec violations; 100 % trade → order linkage where the files overlap; aggressor stamped in
  the same jiffy as its order in 100 % of linked trades; 0 crossed books in 224,627 checks.
- Sample has no NIFTY (stock F&O only), and its order and trade files are different time slices.
- Price: ₹12.5 lakh a year (₹6.25 lakh for researchers) plus taxes; trade-only product (₹1.1 lakh) lacks order
  numbers. Full Order files arrive 90 days late. Email draft `docs/NSE_ENQUIRY_EMAIL_DRAFT.md` waits for the owner.

## 2026-12-10 (ninth entry: owner rule ZERO ADDITIONAL COST; Route 3 closed; own raw recording)
- Owner: no paid data, feeds, APIs or enquiries, ever. The NSE email draft is marked "do not send".
- Measured the free Angel feed live: ~1.36 messages per instrument per second; exchange timestamps whole seconds.
  flow_1s keeps one row per second, so about a quarter of updates were overwritten.
- Built `ml_pipeline/raw_recorder.py` (every message, receive time in ms, own folder `data/flow_raw/`; 4 tests).
  Hooked into `tick_stream._on_message` behind try/except; live after the 15:35 restart, first data 11 Dec.
- Breeze probe for pre-May-2026 1-second history blocked: the session key has expired (owner refreshes `.env`).
- Breeze probe after the owner refreshed the token: 1-second option history is free for 2025, 2024, 2023, 2021. Part
  BA pre-registered: 174 extension days (Jun 2025 – May 2026) for development; Reserve-B (Jan–Mar 2026) not
  downloaded. Development data would grow from 76 to about 250 days.
- Part BB (owner: deep look at what changes before a move): the whole option chain scanned on 207 move onsets.
  Only the 10-minute range warns of a move (AUC ~0.70, direction-free); no direction hint beyond chance. Strong
  whole-day "patterns" (book, skew, put OI) were hindsight and vanish with past-only scaling.
- Part BC: the 10-minute range warning is CONFIRMED on 76 independent Breeze days (932 moves, AUC 0.73–0.75, every
  month) — the first independently confirmed signal, but direction-free. Buying CE + PE when it is ON improves the
  straddle from −₹2.8 to about break-even at 15–20 min (90th percentile), with July + and August −: NO GO. Re-check
  pre-registered (BC-2) on the Breeze extension days.

## 2026-12-15 (worldwide search for a BUY-side edge; owner: "search world wide ... do it seriously")
- **Option buyers lose on average, worldwide and in India.** NIFTY implied volatility exceeds later realised
  volatility by about 2–3 points on ~80 % of days ([SSRN 7733420](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7733420)).
  SEBI FY25: ~91 % of individual F&O traders lost money ([Business Standard](https://www.business-standard.com/markets/news/net-losses-of-traders-in-fo-widens-in-fy25-sebi-study-125070701221_1.html)).
  In the FY26 follow-up, 97 % of the behavioural sample were mainly option buyers ([Policy Edge](https://www.policyedge.in/p/nearly-9-in-10-individual-fo-traders-lost-money-as-participation-fell-18-sebi-studies)).
- **The one structural direction effect:** end-of-day momentum from short-gamma hedging.
  - Sources: [Baltussen et al. 2021, JFE](https://www3.nd.edu/~zda/intramom.pdf); [Gao et al. 2018, JFE](https://www.sciencedirect.com/science/article/abs/pii/S0304405X18301351);
    [Li et al., 16 markets](http://wp.lancs.ac.uk/fofi2020/files/2020/04/FoFI-2020-092-Zeming-Li.pdf); [India study](https://www.researchgate.net/publication/383567351_Hedging_Demand_and_Intraday_Momentum_within_the_Indian_Stock_Market).
  - Part AK (all days, from midday) failed validation in 2026.
  - New today: on expiry days the 15:00 → 15:25 continuation was 60 % (65 days, candles) and +₹162 per lot on 28
    real-price trades (Breeze), against 51.5 % and −₹129 on other days. Pre-registered as **Part BM**; the 2024–25
    holdout runs after today's close.
- **Rejected:**
  - Max-pain pinning: no reliable NIFTY evidence ([Strota](https://strota.in/expiry-day-analysis), [CXO](https://www.cxoadvisory.com/equity-options/stock-price-pinning-at-options-expiration/)).
  - Order-book deep learning: paid data and speed (R6).
  - A fixed 15:00 fall: only 9 of 16 months.
- **Consequence for us:** the ranked list now lives in `docs/CANDIDATE_QUEUE.md`. The daily research task is back on
  (owner's instruction overrides the 10 Dec pause for desk research only) and adds to it every evening.
- **Later, 15:41 — Part BM holdout: FAIL.**
  - On 47 never-used expiry days (Jul 2024 – May 2025), the index continued the day's direction from 15:00 to 15:25
    on only 13 (28 %). The next-week ATM buy lost −₹207 per lot (total −₹9,752). In 2025–26 the index had continued
    on 60 % of expiry days.
  - Expiry-day rules and players changed between the two periods: SEBI's measures of 1 Oct 2024, and SEBI's interim
    order of 3 Jul 2025 on expiry-day index trading by one large firm
    ([SEBI](https://www.sebi.gov.in/enforcement/orders/jul-2025/interim-order-in-the-matter-of-index-manipulation-by-jane-street-group_95040.html),
    [Oxford Business Law Blog](https://blogs.law.ox.ac.uk/oblb/blog-post/2025/07/jane-street-and-expiry-day-trap-unpacking-sebis-crackdown-algorithmic)).
  - Lesson: an expiry-day close effect on NIFTY depends on who trades that day; it is not a stable law. The
    close-momentum family is closed, and the queue has only BC-2 left.
- **Evening — Part BN pre-registered** (owner: "find another buying method that gives profit").
  - The buyer's hurdle, by holding time, from our own results: 2–20 minutes needs about 60 % direction. One day,
    never holding an expiring contract, needs about 53 % (about ₹305 per lot of decay and charges against a
    ₹5,200 typical move).
  - Worldwide evidence for daily direction:
    - Time-series momentum in Indian equities ([Singh et al. 2022, JEFAS](https://ideas.repec.org/a/eme/jefasp/jefas-08-2021-0159.html)).
    - Moving-average rules on NIFTY ([Chakrabarti and Sen 2013](https://econpapers.repec.org/RePEc:spr:spbchp:978-81-322-1127-3_4)).
    - Turn of the month in NIFTY 50, 2007–2023 ([Satish and Bheemanagouda 2023](https://rfb.ase.ro/Vol15-2023/dec2a.asp));
      NIFTY 1994–2005 ([Mangala and Sharma 2007](https://ideas.repec.org/a/sae/padigm/v11y2007i2p9-15.html)).
    - Mixed: one NIFTY 2007–2017 study found no seasonality.
  - The test needs free NIFTY daily history (Yahoo `^NSEI`), downloaded only on the owner's yes.
- **Part BN result (about 16:10; the owner said yes to the download): FAIL.**
  - The trend rule failed on 17 years of index history.
  - The month turn was real in 2007–2024 (+0.16 % a day) but absent in 2024–26. Buying CE on those days lost −₹838
    per lot (115 trades).
  - This is the second pattern in one day (after BM) that worked for years and broke in 2024–26.
  - Measured cost of time: a 2-week ATM option held one day lost ₹387 (CE) and ₹129 (PE) per lot a day in 2024–26.
- **Part BO result (about 16:25): FAIL.**
  - Panic-day and losing-streak CE buys were ≈ 0 % on 2007–2024.
  - The pre-holiday CE was +0.23 % a day in 2007–2024 but lost −₹2,280 per lot on real 2024–26 prices (34 trades).
  - This is the third old pattern that broke in 2024–26.
- **Evening — NSE closing rules changed in 2026 (owner: "find new idea or algorithm for profitable trade buy").**
  - **3 Aug 2026:** NSE started a closing auction for F&O stocks, 15:15–15:35. Expiry settled on the auction
    closing prices.
  - **7 Dec 2026 (rules now):**
    - the auction runs 15:30–15:40;
    - expiring index contracts settle on the index value from the constituents' 15:00–15:30 VWAPs, with an
      indicative value published during the window;
    - expiring index contracts stop trading at 15:30; other derivatives trade until 15:45.

    Sources: [Tick2Trade](https://www.tick2trade.com/blogs/sebi-revises-nse-closing-auction-session-rules),
    [AIR News](https://www.airnews.in/articles/5099c71abb-nse-trims-closing-auction-to-10-minutes-from-december-7),
    [Insights on India](https://www.insightsonindia.com/2026/08/05/the-closing-auction-session-cas/).
    [Multibagg](https://www.multibagg.ai/market-pulse/articles/nse-fo-closing-auction-hours-cmscwd1a610h00zqox7g9fa3o)
    disagrees on hours. Confirm against NSE's 3 Dec 2026 circulars before relying on exact times.
  - **Our data agrees.**
    - Before August, the official close was the 15:00–15:29 average (median error 1.3 points on 143 days).
    - On 8 Dec, `settle` = 25,930.51 against a 15:00–15:29 average of 25,930.70 and an auction close of
      25,935.35.
  - **Consequence for us.** On expiry days after 3 Aug 2026, use `option_eod.settle`, not `underlying`, as the
    settlement value.
- **Part BP result: FAIL (too few).** The settlement average is real, but the expiring ATM price already follows it.
  At 15:20 on 47 expiry days (Jul 2024 – May 2025), settlement value minus price was about ₹0 a unit. A ₹5 gap
  appeared on only 2 days.
- **Part BQ result: FAIL at development.**
  - Buying before the first-rules auction (15:14:59 → 15:29:59, Aug–Sep 2026) lost money: always-CE −₹301 per
    lot, day-direction −₹177.
  - The future barely moved in the auction window.
  - Queue change: today's auction (15:30–15:40) is now rank 1 as a lead only. It needs option prices after 15:30,
    which we do not have.
- **Part BR (about 16:55; owner: "Yes, download"): closed.**
  - The free Breeze download (15:25–15:50, 7–14 Dec) shows NIFTY options and futures already price the auction
    before 15:30; only the cash index print jumps.
  - Buying the CE at 15:29:59 lost −₹278 per lot on average (2 of 6 won).
  - The queue is back to BC-2 only.

## 2026-12-15 (nightly search-and-test task, 19:40; Part A only, no test run)
- **Pre-FOMC drift (US Fed decision days).** Lucca & Moench found large index gains in the 24 hours before Fed
  decisions, also abroad ([NY Fed SR512](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.pdf)).
  NIFTY rose 0.20 % on FOMC days vs 0.03 % otherwise, 2000–2018 ([NSE-NYU, Lakdawala](https://nsearchives.nseindia.com/research/content/nse_nyu/white_paper_2017_18_7.pdf)).
  But the drift disappeared after 2015 ([Kurov, Wolfe & Gilbert 2021](https://ideas.repec.org/a/eee/finlet/v40y2021ics1544612320315956.html)),
  and 2024–26 has only about 20 events. Rejected: weak current evidence, too few trades.
- **RBI policy-day drift.** No systematic announcement-day return in Indian studies; equity moves only on the
  path surprise ([RBI WP 03/2024](https://website.rbi.org.in/documents/87730/30842423/WPS+No.+03+2024+Equity+Markets+and+Monetary+Policy+Surprises.pdf),
  [Sasidharan 2009, MPRA](https://mpra.ub.uni-muenchen.de/24190/1/MPRA_paper_24190.pdf)). Rejected.
- **FII index-futures long/short extremes.** Only a broker claim of short-covering rallies after very low ratios,
  no sample size or test ([Business Standard](https://www.business-standard.com/markets/news/fiis-hold-10-short-bets-for-every-long-trade-in-index-futures-125080700077_1.html)).
  Multi-day holds failed in Part BL; positioning regimes are on the do-not list (AA). Rejected.
- **Day vs night NIFTY option returns** (2017–20): option sellers earn intraday, so buyers lose intraday
  ([vLex abstract](https://law-journals-books.vlex.com/vid/the-asymmetry-in-day-1115554990)). Agrees with R9;
  close→open tests on bhavcopy opens are biased (Part BG recheck). Rejected.
- **Part B:** no test tonight. The only queue item, BC-2, needs 100 Part BA extension days; 31 are on disk.
- **Consequence for us:** no new candidate; the app is unchanged. Calendar and announcement effects keep failing the
  "must hold in 2024–26" bar. Next nights should look for mechanisms tied to today's market structure (2024–26
  rule changes, weekly-expiry flows) that can be developed on 2024–26 data and held out within it.

## 2026-12-15 (main session, 22:30; owner: "ok now find real profitable buy method")
- **Fresh search, four angles.** No study shows NIFTY option buyers profiting after costs in 2024–26. A recent
  blog backtest on NIFTY 1-minute data found 0 of 10,368 buyer settings profitable after all costs (not
  peer-reviewed). US 0DTE studies: retail buyers lose, about 60 % of it costs. The only pro-buyer item is an
  exchange white paper on one product (Nasdaq, NDX one-day straddles).
- **Day vs night (Bhat 2024, J. Futures Markets, NIFTY 2017–20).** Sources disagree on the intraday sign (the
  abstract: sellers lose intraday; a summary: insignificant). Our own data settles it for 2026: the ATM CE + PE
  held from the morning to 15:15 lost value on about 3 days in 4 (Part BF, 75 days May–Aug 2026; a day buyer
  loses more than ₹336 per lot a day). Rejected.
- **0DTE first minutes (JPMorgan note, US SPX).** Gains sat in the first minute of the US session. NIFTY's opening
  spreads are wide and opening rules are on the do-not list (AB). Rejected.
- **End-of-day momentum when dealers are short gamma (Baltussen et al. 2021 JFE).** No India evidence; our
  expiry-day versions (BM, BQ, BR) failed or flipped sign, and the closing rules changed on 3 Aug and 7 Dec 2026.
  Queued as rank 2, waiting for data: judge it only on sessions under the 7 Dec rules (about 60, ≈ March 2027).
- **Consequence for us:** no buy method qualifies for a test today; nothing was run and the app is unchanged (NO
  TRADE). The forward tests (AE, AH), BC-2 and the nightly search continue.
- Sources: [Bhat 2024 (Wiley)](https://onlinelibrary.wiley.com/doi/10.1002/fut.22512?af=R) · [Muravyev & Ni, internet appendix](https://www.dmurav.com/MuravyevNi_WhyDoOptionReturnsChangeSign_IA.pdf) · [Baltussen et al. (EUR)](https://pure.eur.nl/en/publications/hedging-demand-and-market-intraday-momentum/) · [NIFTY buyer vs seller backtest (blog)](https://dev.to/shashank_tickjury/does-an-option-strategy-work-better-for-the-buyer-or-the-seller-5fic) · [Bloomberg on 0DTE retail losses](https://www.bloomberg.com/news/articles/2023-04-21/day-traders-lose-358-000-per-day-gambling-on-zero-day-options) · [WealthManagement on 0DTE](https://www.wealthmanagement.com/equities/retail-investors-are-in-love-with-same-day-options) · [Nasdaq NDX straddle paper](https://www.nasdaq.com/articles/new-white-paper-explores-ndx-straddle-performance-day-week)

## 2026-12-16 (main session, 01:45–03:35; owner's MISSION: five-agent team)
- Cycle 1: five subagents audited research, data, models, claims and execution; reports in `docs/agent_reports/`,
  cross-checks and decisions in `docs/AGENT_REVIEWS.md`. Result: no qualifying buy method; R2 refuted as worded;
  engine bugs B1–B3 fixed; P1 paper record restated; daily laptop standby found as the cause of the afternoon feed gap.
- New records: AGENT_REVIEWS.md, EXPERIMENT_REGISTRY.md.

## 2026-12-16 (scheduled agent cycle 8, 19:04–20:03)
- A1 tested one new mechanism: does a sudden ATM implied-volatility change carry on (Da, Goyenko & Zhang,
  https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5018430) or reverse (Muravyev 2016, Journal of Finance,
  "Order Flow and Expected Option Returns") over the next 5–20 min? On 140 allowed Breeze days (7,736 entries) neither:
  correlation +0.005..+0.023, every decile × hold loses ₹1.18–1.75 / unit. Break-even ₹1.485 / unit (≥ 0.127 vol pt).
- Six other angles refused before testing (report §2.1). Result: none qualifies; nothing registered.
- Report: docs/agent_reports/2026-12-16_A1_cycle8_research.md; review: AGENT_REVIEWS.md cycle 8.

## 2026-12-17 (scheduled agent cycle 9, 14:48–16:08)
- A1 tested two new mechanisms on 140 allowed Breeze days (14 May – 4 Dec 2026):
  - clock-tick algorithm flow (intraday periodicity in algorithmic trading, JIFMIM 30, 2014,
    https://ideas.repec.org/a/eee/intfin/v30y2014icp196-204.html; FX fix studies, FCA occasional paper 46): index
    activity rises at ticks but the ATM premium does not move; net after a tick equals off-tick (−₹1.46..−1.62 / unit);
  - strike-switch re-centring (option demand pressure, Garleanu, Pedersen & Poteshman 2009 RFS,
    https://www.nber.org/papers/w11843): no IV dip at the new ATM over 2,325 switches; net −₹1.33..−1.42 / unit.
- Break-even ₹1.48 / unit (₹96 / lot); hit rate needed 0.71 / 0.64 / 0.59 / 0.57 at 2 / 5 / 10 / 20 min.
- Result: none qualifies; nothing registered. Report: docs/agent_reports/2026-12-17_A1_cycle9_research.md.

## 2026-12-18 (scheduled cycle 10, 14:29–14:35; one lead, market hours, web search only)
- Searched intraday dealer-gamma pressure and NIFTY intraday option cheapness. Findings: customer 0DTE flow in SPX is
  balanced, net MM gamma hedging tiny (https://www.cboe.com/insights/posts/volatility-insights-evaluating-the-market-impact-of-spx-0-dte-options ;
  https://www.numerix.com/sites/default/files/file/2026-01/Numerix_White_Paper_Gamma_Hedging_of_ODTE_Options.pdf);
  NSE day/night option returns: sellers' premium is mainly overnight
  (https://law-journals-books.vlex.com/vid/the-asymmetry-in-day-1115554990). Both agree with R9. None qualifies.

## 2026-12-18 (scheduled cycle 11, 19:04–19:06; one lead, web search only)
- Searched intraday option-return momentum. Da, Goyenko & Zhang 2024 (https://www3.nd.edu/~zda/IntraOption.pdf):
  half-hour periodicity in delta-neutral straddle returns (volatility, R4; straddles out of scope). Bali, Goyal, Mörke &
  Weigert 2026 (https://cfr-cologne.de/download/workingpaper/cfr-26-02.pdf): 0.22–0.45 % per half-day, ≤ ₹0.68 / unit
  at ATM ₹150 vs ₹1.48 break-even. None qualifies; nothing registered.

## 2026-12-21 (scheduled cycle 12, 15:03–15:06; one lead, web search only)
- Five searches (result summaries read, not full papers): European-open spillover, broker auto square-off, put-call
  parity gaps, drift bursts, SPY noise-area momentum. No NIFTY 2–20 min evidence in any; all already covered here.
- Sources: https://www3.nd.edu/~zda/intramom.pdf ;
  https://www.kotakneo.com/support/what-are-the-auto-square-off-timings-for-open-intraday-positions/ ;
  https://research-api.cbs.dk/ws/portalfiles/portal/60755923/306868_Trading_on_deviations_from_put_call_parity_and_mean_reversion.pdf ;
  https://arxiv.org/pdf/2601.08974 ;
  https://www.sfi.ch/de/publications/n-24-97-beat-the-market-an-effective-intraday-momentum-strategy-for-s-p500-etf-spy
- None qualifies; nothing registered.

## 2026-12-21 (scheduled cycle 13, 19:48–19:49; one lead, web search only)
- Four searches (result summaries read, not full papers): SENSEX-expiry spillover, heavy-stock results in market hours,
  large-option-trade reversal, minute-level index option predictability after costs. No usable NIFTY 2–20 min evidence.
- Sources: https://www.sahi.com/blogs/nse-vs-bse-expiry-shake-up-what-traders ;
  https://www.emerald.com/insight/content/doi/10.1108/AJAR-04-2019-0023/full/html ;
  https://bauer.uh.edu/hdoshi/docs/DPS_May_2025.pdf ; https://ideas.repec.org/p/zbw/cfrwps/336775.html
- None qualifies; nothing registered.


## 22 Dec 2026, 14:42 — cycle 14 search (scheduled, market hours, reading only)
- Searched: informed index-option buying minutes ahead (emerging markets); NIFTY market-maker inventory / quote skew.
- Found only known work: Muravyev & Ni 2020 (US intraday long options), Bhat, Pandey & Rao 2024 (NIFTY day vs night,
  https://law-journals-books.vlex.com/vid/the-asymmetry-in-day-1115554990), Agarwal et al. 2025 retail draft,
  KOSPI 200 market-maker inventory (https://www.cfr-cologne.de/download/workingpaper/cfr-25-09.pdf, summary only).
- Verdict: no new mechanism; nothing registered.

## 22 Dec 2026, 19:34 — cycle 15 search (scheduled, one lead, web search only)
- Three searches (result summaries read, not full papers): SEBI intraday position-limit snapshots, peak-margin snapshots,
  reversal after sharp 5-min index moves. No NIFTY price-effect study found for either snapshot idea.
- Reversal: a Nasdaq-100 study reports 31 % of an extreme 1-min return reversed in the next minute; an NSE paper covers one
  large stock's crash recovery. Weak outside support for the fade family; not NIFTY evidence and not a new idea.
- Sources: https://nsearchives.nseindia.com/content/circulars/SURV70553.pdf ;
  https://nsearchives.nseindia.com/content/circulars/SURV77779.pdf ;
  https://support.zerodha.com/category/trading-and-markets/margins/margin-reporting-and-margin-penalty/articles/peak-margin-on-hedged-positions ;
  https://opus.bibliothek.uni-augsburg.de/opus4/files/94257/1-s2.0-S1062976921000922-main.pdf ;
  https://par.nsf.gov/servlets/purl/10312490
- None qualifies; nothing registered.

## 23 Dec 2026, 02:06 — cycle 16 search (scheduled, one lead, web search only)
- Five searches (result summaries read, not full papers): afternoon block-deal window, round-number stop cascades, USDINR
  lead, mutual-fund cut-off flow, 2026 papers on intraday index-option buying. No usable NIFTY 2–20 min evidence.
- Sources: https://nsearchives.nseindia.com//web/mediaattachment/2025-12/FAQs_on_Block_Deal_Session_20251205105730.pdf ;
  https://nsearchives.nseindia.com/content/research/NSE_Proposal_216_Final_Paper.pdf ;
  https://www.newyorkfed.org/research/staff_reports/sr150 ; https://arxiv.org/pdf/2610.34787 ;
  https://rbi.org.in/Scripts/PublicationsView.aspx?id=21336 ;
  https://www.kotaksecurities.com/investing-guide/mutual-funds/what-is-mutual-fund-cut-off-time ;
  https://rsisinternational.org/journals/ijrsi/article.php?id=17302
- None qualifies; nothing registered.
