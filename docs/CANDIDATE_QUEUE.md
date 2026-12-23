# CANDIDATE_QUEUE.md — ranked buy-side ideas from the worldwide search

Started 15 Dec 2026 on the owner's instruction: "you continuously search what will make it profitable, search world
wide and make app workable, do it seriously". The daily research task adds to this list; the main session tests the top
idea when its data exists. Nothing here is evidence until it passes a pre-registered test on unseen data.

**Fixed limits:** BUY NIFTY ATM CE / PE only (no selling, no futures, no other underlyings); zero additional cost (free
data only); paper only; every test pre-registered before its data is looked at; ideas already in
`FAILED_EXPERIMENTS.md` come back only with a genuinely new reason (new data or new evidence, not new parameters).

**What the world already knows (15 Dec search):**
- Option buyers lose on average. NIFTY implied volatility is above later realised volatility by about 2–3 points on
  ~80 % of days (SSRN 7733420), and SEBI's FY25 study found ~91 % of individual F&O traders lost money; in the FY26
  follow-up, 97 % of the behavioural sample were mainly option buyers. A buyer needs real direction skill.
- Ultra-short direction is predictable (order book, seconds) but does not survive costs without exchange-grade data
  and speed (DeepLOB-type studies; our R2, R6).
- The best-documented direction effect with a structural cause is end-of-day momentum from short-gamma hedging
  (Baltussen et al. 2021 JFE; Gao et al. 2018 JFE; Li et al. 2020, 12 of 16 markets; an India study). It is strongest
  when dealers are most short gamma.
- **Our own holdout (15 Dec):** on NIFTY expiry days the 15:00 → 15:25 direction turned back on 72 % of 2024–25 days
  and continued on 60 % of 2025–26 days. Expiry-day close effects change with the market's rules and players. Any new
  expiry-day idea must hold in both periods (description) before it earns a forward test.
- **15 Dec, three in one day:** the expiry-day close (BM), the month turn (BN) and the pre-holiday day (BO) each held
  for years and broke in 2024–26. History-only evidence is not enough. Judge every new idea first on recent data
  (develop on 2024–26, confirm forward). Old history can only rank ideas, not validate them.

## Ranked queue

After Part BM failed (15 Dec), the queue held no strong candidate. Part BN was added the same evening, on the cost
math: a one-day buy needs only about 53 % direction, against about 60 % for 2–20 minutes. The daily research task
looks for new ones. An idea enters this table only with a structural reason and free data.

| Rank | Idea | Mechanism | Evidence | Status here | Data (free) |
|---|---|---|---|---|---|
| 1 | 10-min range warning + CE/PE straddle (BC-2) | Volatility clustering | BC dev ≈ break-even; BK Sep–Nov −₹139 per trade | Pre-registered BC-2 runs once at 100 extension days; low hope | Breeze extension |
| 2 | End-of-day momentum when dealers are short gamma (Baltussen et al. 2021) | Dealers' delta hedging near the close trades with the day's move | 60+ futures markets; no India test; our expiry-day versions failed or flipped (BM, BQ, BR) | Waits for data: judge only on sessions under the 7 Dec 2026 closing rules (about 60, ≈ March 2027); pre-register before then; low–medium hope | Recorder + bhavcopy OI (free, on disk daily) |
| 3 | After a sharp 5-min NIFTY move: did India VIX confirm it? (23 Dec 2026; owner: "keep on finding new ideas") | A fall without a rise in fear (or a rise without a drop in fear) may be a short rush that turns back; a confirmed move may be real | Weak: 5-min NIFTY / India VIX changes are negatively related (Chakrabarti and Kumar 2020), but no study tests the turn-back; only broker articles claim it. Near ideas failed here: C1-DEV (30-min IV change at any time) and cycle 8 (IV shocks) | **Rechecked the same day: lowered, wait until the MR-1 exam and BS-1 are done.** (1) The LH-1 estimated prices hold volatility constant during a trade, so 2022–24 money cannot judge a fear signal; only the 123 used 2026 days have real prices. (2) C1-DEV is close: right side only 45 % of the time. (3) No INDIAVIX minutes are on disk. Needs the owner's yes. Then: check that free Angel 1-min INDIAVIX candles go back to Jan 2022, then pre-register with the BS-1 periods; low hope | Angel 1-min INDIAVIX (free, not downloaded) |

Part BN (one-day buys on trend / month turn) was tested the same evening and FAILED (see the closed table).
**Nightly search, 15 Dec 2026:** four angles checked, none ranked (see the closed table). BC-2 still waits: only
31 of the 174 Part BA extension days are on disk (100 needed).

Yahoo `^NSEI` daily history (2007–2026) is now on disk (`data/index_history/`) for any later daily idea.

## Rejected or closed (with reason)

| Idea | Why not |
|---|---|
| Clock-tick algorithm flow (H9a) and strike-switch re-centring (H9b) — cycle 9, 17 Dec | 140 dev days: ticks raise index activity but not the ATM premium (−₹0.03); new-ATM IV shows no dip (0.00–0.01 vol pt); every cell nets −₹1.33..−1.62 / unit (R9) |
| ATM IV-shock continuation (Da–Goyenko–Zhang) / reversal (Muravyev 2016) — cycle 8, 16 Dec | Descriptive check on 140 dev days: past IV change does not predict future IV change (corr ≤ 0.023); every decile × hold loses ₹1.18–1.75 / unit |
| Day-long ATM CE + PE buy (day/night asymmetry, Bhat 2024) — 15 Dec main session | Our 2026 data: the pair lost value on about 3 days in 4 (Part BF, 75 days); a day buyer loses more than ₹336 per lot a day |
| 0DTE first-minutes buy (JPMorgan note, US) — 15 Dec main session | US-only; NIFTY opening spreads are wide; opening rules are on the do-not list (AB) |
| Pre-FOMC drift: CE bought the Indian day before a US Fed decision (nightly search, 15 Dec) | US effect (Lucca & Moench 2015) disappeared after 2015 (Kurov, Wolfe & Gilbert 2021); no NIFTY test of the pre-window found; only about 20 events in 2024–26, too few for a holdout |
| RBI policy-day drift (nightly search, 15 Dec) | Indian studies find no systematic announcement-day return (Sasidharan 2009; Prabu et al. 2016); about 14 events in 2024–26 |
| FII index-futures long/short extremes → short-covering rally (nightly search, 15 Dec) | Broker claim only (no sample size or out-of-sample test); multi-day hold like the failed Part BL; positioning regimes are on the owner's do-not list (AA) without new data |
| Buying intraday vs overnight (day/night option-return asymmetry, NIFTY 2017–20) | Buyers lose intraday (consistent with R9); close→open tests on bhavcopy opens are biased (Part BG recheck: the open sits above tradeable prices) |
| Closing auction under today's rules (Part BR) | Only the cash index print jumps; futures and options priced the auction before 15:30 (CE −₹278 per lot on 6 development days, owner-approved free download) |
| Closing-auction buy under the first rules (Part BQ) | Aug–Sep 2026: always-CE −₹301, day-direction −₹177 per lot; the future did not move in the auction window (+0.16 points) |
| Expiry-day settlement-average buy (Part BP) | The 15:00–15:30 settlement average is real, but the screen price already follows it; a ₹5 gap on only 2 of 47 expiry days |
| One-day CE buys after panic days / losing streaks (Part BO) | 2007–2024 index: ≈ 0 % next day, hit 0.47–0.53 |
| One-day CE buys the day before a holiday (Part BO) | Real in 2007–2024 (+0.23 % a day) but reversed in 2024–26 (−0.18 %); on real option prices −₹2,280 per lot over 34 trades |
| One-day buys on the 200-day trend (Part BN) | 2007–2024 index: hit 0.52, +0.019 % a day, below the +0.04 % a one-day buy needs |
| One-day CE buys on the month turn (Part BN) | Real in 2007–2024 (+0.16 % a day) but absent in 2024–26 (−0.01 %); on real option prices −₹838 per lot, total −₹96,340 over 115 trades |
| Expiry-day close momentum (Part BM) | Holdout 2024–25 FAILED (15 Dec). The index continued the day's direction from 15:00 to 15:25 on only 13 of 47 expiry days; −₹207 per lot, total −₹9,752. The direction flips across years (2025–26: continued 60 %) |
| Positioning-conditioned close momentum | Rests on the same effect as BM. All 2024–26 close data is now seen, so only a forward check (one trade a week) would be clean; not scheduled |
| All-day close momentum on 2024–25 | Part AK failed on all days; the expiry day, where the effect should be strongest, failed in BM |
| Max-pain / pinning to the biggest-OI strike on expiry | No reliable NIFTY evidence (Strota: 47 of 120 expiries; NSE closes near a multiple of 50: 43 % vs 40 % by chance); BD (OI walls) failed here |
| Buying when implied volatility is "cheap" (VRP timing) | NIFTY VRP is positive on ~80 % of days; N, BC and BK (straddle buys on volatility forecasts) all lost |
| Order-book deep learning (DeepLOB etc.) | Needs exchange tick-by-tick data (paid) and speed; our feed cannot see inside a second (R6) |
| Fixed time-of-day drift (e.g. 15:00 → 15:25 fall) | −6.7 points on average in Jun 2025 – Dec 2026, but only 9 of 16 months negative: regime, not a rule |
| Opening gap / opening-range rules | Owner's do-not-re-propose list (AB, H1) |
| Weekend or holiday option mispricing (Jones & Shemesh 2018) | Says buyers lose more over non-trading periods; only a warning for holds, not an entry rule |
| Multi-day CE/PE buys on daily signals | Part BL: nothing beat the period's drift |
| Selling (straddles, iron flies, expiry-eve) | Owner is a buyer only (14 Dec) |
| Intraday cheap premium from dealer gamma (18 Dec, cycle 10) | SPX 0DTE flow balanced (Cboe 2025); NSE seller premium is overnight, intraday ≈ fair (R9) |
| Intraday option-return momentum / seasonality (18 Dec, cycle 11) | Straddle (size) effect, or ≤ ₹0.68 / unit per half-day vs ₹1.48 break-even; stock options, not 2–20 min |
| European open, auto square-off, parity gap, drift burst, SPY noise area (21 Dec, cycle 12) | All repeats of refused or logged ideas; no NIFTY 2–20 min evidence found |
| SENSEX-expiry spillover, heavy-stock results in market hours, large-option-trade reversal, minute-level option predictability (21 Dec, cycle 13) | Three repeat refused ideas (C12, H8b, cycle 11); the results idea has no NIFTY evidence and no release-time data |
| Position-limit snapshot and peak-margin snapshot forced cuts (22 Dec, cycle 15) | No price study found; snapshot times are random and the side that must cut is not visible, so there is no entry rule |
| Afternoon block-deal window, mutual-fund cut-off flow, USDINR lead, round-level stop cascades (23 Dec, cycle 16) | No NIFTY minutes evidence found for any; the first two give no knowable side; round levels were refused before (BD family) |
| Midcap index not following a NIFTY move; one-minute jump against gradual move; USDINR / sector spillover (23 Dec, main session) | NIFTY leads midcaps and the gap is mostly stale prices (Camilleri and Green); jump shape uses the index minutes already searched in LH-1..LH-4; no NIFTY minutes evidence for USDINR or sectors |
| News or no news behind a sharp NIFTY move, free GDELT 15-min counts (23 Dec, main session; data check only, owner's yes) | The news comes too late: on 4 May 2022 (surprise RBI hike, NIFTY 16,930 at 14:02 to 16,771 at 14:10) the count of Indian market articles was 8, 7, 4, 6 from 14:00 to 14:45 and rose only from 15:15 (9, 10, 16). For 10 Dec 2026 only 3 articles in the whole day, so the real-price days cannot be tested. One request in several is refused. One event, broad words. The effect itself (Xiao, Yin, Zhao 2020) is not disproved; it needs a fast news feed (paid) |
| "Trend Rider": buy the ATM option when NIFTY leaves its 14-day normal zone from the open, hold while it runs, out by 15:15 (Zarattini, Aziz, Barbon 2024 on SPY) (23 Dec, main session; not tested for profit) | Proposed and lowered the same day after a recheck: (1) 2016–21 NIFTY was outside the zone at a half hour 10:30–14:30 on 71 % of days and already at 10:30 on 42 %, so it is mostly an opening-direction rule (AB, H1: do not re-propose); (2) a 3-hour hold costs a buyer about ₹730–790 a lot with 3–4 days to expiry and ₹1,494 on expiry day (22–40 NIFTY points) if NIFTY stands still; (3) the published result is in-sample, uses up to 4x leverage and fell 25 % at worst; no NIFTY proof; (4) moves went on in 2018–21 and turned back from 2022, as with the LH-1 winner; (5) outside the owner's 10–20 min |
