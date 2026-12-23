# DATA_SOURCES_RESEARCH.md — tick-by-tick and order-event data for NIFTY ATM CE/PE (Route 3)

Written 10 Dec 2026, about 13:00, at the owner's request. **Research only: nothing purchased, no account opened, no
lot-size change, scope unchanged (nearest ATM CE/PE buying, 2–20 min).** Prices and fields below are only what the
sources state; unknowns are marked "not confirmed".

## 1. What we have today, and what is missing

**Current feed (Angel SmartAPI, SNAP_QUOTE, recorded every second in `data/flow_1s/`):**
- LTP, last traded quantity, cumulative volume, OI, total buy and sell quantity;
- best 5 bid and ask levels with quantity and order count;
- exchange timestamp in whole seconds.

**Missing** (each one killed a past idea; see `FAILED_EXPERIMENTS.md` R3, R6, R7):
1. **Individual trades.** We see one last trade per second among about 360 lots traded.
2. **Aggressor side** (who crossed the spread: buyer or seller). The LTP sits outside the quote 39 % of the time,
   so inferring it from our snapshot is unreliable (Parts AL, AP).
3. **Order events.** New orders, modifications and cancellations, i.e. *how* the book changed, not just its state
   once a second.
4. **Sub-second timing.** The index lags the options by 1–5 s (R3), and whole-second stamps cannot order events
   inside that window.
5. **History.** Our recorder starts 25 Nov (12 sessions). Breeze history has 1-s bars only, with no book.

## 2. Providers compared

| Source | Trades / aggressor | Order add / modify / cancel | Depth | Timing | History | NIFTY ATM options | Price | Trial / sample |
|---|---|---|---|---|---|---|---|---|
| **NSE historical order & trade data** (NSE Data & Analytics; spec "Historical Data Order and Trade", v1.19, Aug–Sep 2026) | **Every trade** ("all trade ticks"). Earlier layouts link each trade to its buy and sell order numbers, so the aggressor is the later-arriving order (to confirm in v1.19) | **Every order event** ("all order ticks": entry, modify, cancel) | Full book can be rebuilt from the order events | Jiffies (1/65,536 s, about 15 µs) | Historical files by day; how far back is not confirmed | Equity derivatives segment covered (layouts include F&O; a "Trim" F&O trade layout added in v1.19) | **₹12,50,000 a year** (single site; ₹6,25,000 for Students / Researchers), plus taxes — NSE domestic pricing file, Apr 2026 (see §7) | NSE lists sample F&O files and "Data details for F&O" on its historical-data page |
| **NSE real-time tick-by-tick F&O** (MTBT F&O protocol v7.0, Aug 2026) | Every trade, real time | Every order event | Full book | Sub-millisecond, UDP multicast | — | Yes | Paid real-time product. One F&O Level-1 line item reads ₹12,25,000 (probably a year, column not confirmed) | Practically for members / co-location; not a retail option |
| **Fyers TBT socket** ("50 depth") | **No.** Staff say true tick-by-tick is "not supported"; LTP and trade fields are not populated | No | 50 levels, with quantity and order count | Conflated: 300–500 ms flush; whole-second timestamps | None (live only) | Yes (NFO) | Prime plan for 15 symbols; price not stated; reported as a premium add-on | — |
| **Dhan Data API** | Not confirmed (specification not readable) | Not confirmed | 20 levels (Data APIs, ₹499 a month); 200 levels, one instrument per connection (Pro, ₹999 a month) | Not confirmed | Not confirmed | NSE equity and derivatives | ₹499 / ₹999 a month (GST not stated) | — |
| **Upstox V3 full_d30** | LTP and LTQ only, no trade stream | No | 30 levels (no order count); users report getting only 5 levels, or zero asks for options | Not stated; LTT looks like milliseconds | Not stated | NSE_FO keys | Upstox Plus (price not on the page); 50 instruments | — |
| **Zerodha Kite Connect** | No | No | 5 levels; 20-depth not in the API | Not stated | Candles only | Yes | ₹500 a month | — |
| **TrueData / Global Datafeeds** (authorised vendors) | "Tick" history means trade prints (LTP, volume), not aggressor and not order events | No | Mostly level 1 | Vendor-dependent | Tick history short (days to about a month, by request); minute history longer | NIFTY options listed | Current price not found (a 2018 quote was about ₹2,598 a month plus GST; outdated) | On request |

**Plain reading:**
- **Only NSE's own order-and-trade data gives what our failures point to:** true trades, aggressor and order events.
  Every broker feed is a faster or deeper **snapshot** of the same kind we already have.
- **Deeper depth (Dhan, Upstox, Fyers) is the weakest upgrade.** It adds levels 6–50 but no trades and no events,
  and it is conflated at about 0.3–1 s. Our 5-level data already showed no direction value at 2–20 min.

## 3. Which missing information could help, and why it might still fail

| New information | What it could measure | Mechanism (literature) | Our evidence that it might not be enough |
|---|---|---|---|
| Aggressor-signed trades in ATM CE and PE | Net buyer-initiated call minus put volume: informed traders choose options for leverage | Easley, O'Hara and Srinivas (1998): option volume leads the underlying; Pan and Poteshman (2006): signed option volume predicts returns (next day, with open/close flags NSE does not provide) | Most effects are measured over days, not 2–20 min. Our 1-s proxies gave AUC 0.48–0.56 |
| Order-flow imbalance from order events (Cont, Kukanov and Stoikov 2014) | Pressure building at the touch before the price moves | OFI explains *same-period* price change very well; its *forecasting* power is small and short-lived | R2: predictability on our data fades within about 2 min, below the 59–79 % accuracy the costs need |
| Cancellation and modification bursts, large or iceberg orders | Liquidity withdrawal before a move; size traders entering | Studies of spoofing and liquidity withdrawal; mostly seconds-scale | Same horizon problem |
| Sub-second sequence of index, options and synthetic forward | Which leads whom inside the 1–5 s lag (R3) | Price-discovery share of options (Chakravarty, Gulen and Mayhew 2004: about 17 % on average) | A lead of seconds cannot be traded by a retail buyer with 0.2–1 s latency |
| Algo / client-type flags (present in some NSE historical layouts; to confirm in v1.19) | Retail vs proprietary flow | Retail option buyers are on average uninformed (SEBI study: 9 in 10 F&O traders lost money) | Unknown until the sample file is read |

**Honest prior:** better data will very likely **raise accuracy for the next few seconds**. Whether it lifts
**2–20 minute** direction from about 50 % towards the 59–64 % break-even is the open question. My estimate is a
10–20 % chance. Buying data does not solve direction by itself.

## 4. Experiment design (to be pre-registered in `SCALP_RESEARCH.md` before any data arrives)

**Question:** given the same sessions, rows and labels, does order-and-trade information add direction value over
our 1-s snapshot features, enough to matter after costs?

**Phase 0 (free, now).**
1. Read NSE's F&O sample files and the v1.19 layout (the owner downloads them; I read them locally).
2. Confirm four things: NIFTY weekly options are included; trades carry buy and sell order numbers (aggressor
   inference); timestamp resolution; whether algo or client flags exist.
3. Ask NSE for a quote (draft below) for about 40 sessions of F&O order-and-trade data. The owner sends it; nothing
   is bought.

**Phase 1 (only after the owner approves a purchase).** Data for sessions we already hold:
- recorder days from 25 Nov, which have a snapshot baseline on exactly the same seconds;
- plus Breeze development days (May–Aug), which have premium labels.
- **Not** the reserved Sep–Nov days.

**Features (fixed before looking).** For ATM ±2 CE and PE, over the last 10 s, 30 s, 60 s, 120 s and 300 s:
- signed trade volume (buyer- minus seller-initiated), CE minus PE;
- trade count and size distribution;
- OFI at the touch and over 5 levels;
- cancellation-to-add ratio;
- large-order flow (top 1 % by size);
- the lead of options over the synthetic forward in milliseconds.

**Labels.** The Part AW / AX labels:
- direction of the synthetic forward over 2, 5, 10 and 20 min;
- the real ATM CE and PE net at 2–20 min holds, with costs.

**Comparison (nested, same rows).**
- Model A: snapshot features only.
- Model B: A plus the order-and-trade features.
- Chronological split by session; day-block bootstrap.

**GO (fixed before purchase).** All four must hold:
1. ΔAUC (B − A) ≥ 0.03 at the 5- or 10-minute horizon, with its bootstrap 5 % point > 0.
2. Model B's ATM CE/PE net is > 0 after costs on the held-out sessions (≥ 100 trades, bootstrap 5 % > 0).
3. Both halves of the test period agree.
4. The effect survives a 1-second execution delay.

If GO: a forward paper shadow on live data, and only then a decision on any **live** order-event feed. If NO-GO:
stop, with no live feed purchase.

**Power.** About 40 sessions × about 4,000 decision rows; the day-block bootstrap gives roughly ±0.02 on AUC. So a
0.03 gain is detectable; anything smaller would not pay the costs anyway.

**Free check we can run now, without buying:** none adds trade or event information. Our own feed's `ltq` and
volume changes were already used (Parts I–L, AL, AP).

## 5. Recommendation

1. **Do not buy any broker depth upgrade** (Dhan, Upstox, Fyers). It adds book levels but not the missing
   information, and our 5-level evidence says depth alone carries no 2–20 min direction value.
2. **Do Phase 0 now (free):** NSE sample files and layout, plus a price quote. Decide on a Phase 1 purchase only when
   the price is known and the four fields are confirmed.
3. Phase 1 is a **research purchase of history**, not a live feed. A live tick-by-tick F&O feed is not realistic for
   us: member / co-location access and lakhs a year.
4. Expectation: low to medium. The likely result is a measurable gain at seconds, and a smaller or no gain at
   2–20 minutes.

**Draft enquiry for the owner to send to marketdata@nse.co.in** (I do not send messages):
> Subject: Historical order and trade data, equity derivatives (NIFTY weekly options), individual research use
> We would like a quote for NSE Historical Order and Trade data (F&O segment) for about 40 trading days, limited to
> NIFTY index options if possible. Please share the price per day / per segment, the delivery format, eligibility
> for an individual researcher, licence terms (internal research only, no redistribution) and a sample file.

## 6. Constraints kept
No purchase; no lot-size change; scope unchanged; AE / AH forward tests untouched; reserved datasets unopened; no
unvalidated BUY CE / PE signals.

## Sources
- NSE real-time data levels and contact: [Paid Real time data — NSE](https://www.nseindia.in/static/market-data/real-time-data-subscription), [NSE Data & Analytics](https://www.nseindia.com/nsedataandanalytics)
- NSE historical order and trade specification: [v1.19 (Aug 2026)](https://nsearchives.nseindia.com/web/mediaattachment/2026-08/NSE_Hist_Order_Trade_Data_1.19_20260801125146.pdf), [v1.15](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Hist_Order_Trade_Data_1.15.pdf), [layout v1.13](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Hist_Order_data_layout_1.13_0.pdf)
- NSE F&O tick-by-tick protocol: [MTBT F&O NNF protocol 7.0](https://nsearchives.nseindia.com//web/mediaattachment/2026-08/MTBT_FO_NNF_PROTOCOL_7.0_20260817172155.pdf), [CM/CD TBT 6.3](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Realtime_CM_CD_TBT%20ver%206.3.pdf)
- NSE tariffs (not readable from here): [Domestic pricing file, Mar 2026](https://nsearchives.nseindia.com//web/mediaattachment/2026-03/NSE_Pricing_file_-_Domestic_clients_20260309171343.pdf), [EOD / historical subscription page](https://www.nseindia.com/static/market-data/eod-historical-data-subscription)
- Fyers: [TBT socket overview](https://fyers.in/api-docs/v3/api/websockets/tick-by-tick-socket/overview/), [community thread on update frequency and true TBT](https://fyers.in/community/t/tbt-50-depth-socket-update-frequency-timestamp-precision-unused-proto-fields-and-access-to-true-tick-by-tick-data/25043)
- Dhan: [Full market depth docs](https://dhanhq.co/docs/v2/full-market-depth/), [20-depth docs](https://dhanhq.co/docs/v2/20-market-depth), [MarketCalls on Dhan depth](https://www.marketcalls.in/fintech/dhan-full-market-depth-a-game-changer-for-indian-traders.html)
- Upstox: [Market data feed V3](https://upstox.com/developer/api-documentation/v3/get-market-data-feed), [full_d30 returns 5 levels (community)](https://community.upstox.com/t/market-feed-api/11899)
- Zerodha: [Kite WebSocket docs](https://kite.trade/docs/connect/v3/websocket/), [Kite Connect pricing](https://zerodha.com/products/api)
- TrueData: [market data APIs](https://www.truedata.in/market-data-apis), [levels of real-time data](https://www.truedata.in/blog/levels-real-time-data-nse-bse-mcx), [2018 tick-data price thread](https://tradingqna.com/t/nse-tick-data-best-offer/61580)
- Literature named in §3: Easley, O'Hara and Srinivas (1998, *J. Finance*); Pan and Poteshman (2006, *RFS*);
  Cont, Kukanov and Stoikov (2014, *J. Financial Econometrics*); Chakravarty, Gulen and Mayhew (2004, *J. Finance*).


## 7. Phase 0 results (10 Dec 2026, afternoon; owner approved Phase 0; nothing bought, no email sent)

**What was downloaded (all official, free, from nseindia.com / nsearchives.nseindia.com; stored under
`data/nse_sample/`, untracked):**
- the specification "Historical Data Order and Trade Specification" v1.19 (85 pages);
- the F&O Order & Trade sample `Sample_FOsegment.zip` (9.3 MB): 300,000 order records and 300,000 trade records;
- the domestic pricing file (Apr 2026) and the older F&O "Trade data" description.

**Parser and validator:** `ml_pipeline/research/nse_tbt/nse_hist.py`, with tests in `tests/test_nse_hist.py` (6 pass).
It reads both the FULL and the TRIM layouts, checks every record against the specification, converts jiffies to IST,
replays the order and trade files in time order, rebuilds each contract's book and labels each trade's aggressor.
Report: `ml_pipeline/research/nse_tbt/poc_report.json`.

### 7.1 What the specification guarantees (FULL version, F&O)

| Need | In the data? | Field |
|---|---|---|
| Every trade | Yes | Trade file, "all trade ticks": trade number, time, contract, price, quantity |
| Aggressor side | Yes, by inference | Each trade carries the **buy order number and the sell order number**; the order that arrived (or was modified) last is the aggressor |
| Order additions | Yes | Activity type 1 = Order Entry |
| Modifications | Yes | Activity type 4 = Order Mod (new price and quantity) |
| Cancellations | Yes | Activity type 3 = Order Cancel |
| Timestamps | Yes | Jiffies: 1/65,536 s ≈ **15 µs**, on every order event and every trade |
| Order-book reconstruction | Yes | Order number + side + price + quantity on every event; F&O orders are day orders, so the book starts empty each day |
| NIFTY ATM CE/PE | Yes (by spec) | Instrument `OPTIDX`, symbol, expiry, strike, option type `CE` / `PE` |
| Extra | Yes | Market / stop-loss / IOC flags; **Algo flag** (algo vs non-algo) and **Client flag** (custodian / proprietary / client) on orders and on both sides of each trade |

The TRIM version (since 18 May 2026) keeps order number, time, side, activity, contract, quantity, price, and the
buy / sell order numbers on trades, but **drops** the market / stop / IOC / algo / client flags.

### 7.2 What the sample showed

| Check | Result |
|---|---|
| Record lengths (112 / 124 bytes) | 100 % correct |
| Spec value-range violations (22 checks) | **0** |
| Files sorted by time | Yes, both |
| Timestamp resolution | 15.26 µs; 53 % of order events have a distinct jiffy |
| Order activity | 98,997 entries, 141,493 modifications, 59,510 cancellations (modifications are the most common event) |
| Trade → order linkage (in the 12.5 s where both files overlap) | **100 %** of 1,384 trades find both their buy and sell orders |
| Aggressor | The trade is stamped in **the same jiffy** as one order's entry / modify in **100 %** of linked trades. That order is the aggressor; ties were 1.1 % (15 of 1,362). The simple rule "higher order number = aggressor" agrees 99.4 % |
| Book reconstruction (spread orders excluded) | **0 crossed books** in 224,627 checks; 1 overfill; 30 cancels of unseen orders |
| Who trades | Algo 95 % of order events; proprietary 77 %, client 14 %, custodian 9 %; IOC 12 % |

**Limits of the sample (important):**
1. **No NIFTY and no index options.** The sample has only stock futures and stock options (`FUTSTK`, `OPTSTK`;
   2,210 contracts). NIFTY `OPTIDX` coverage is confirmed by the specification only, not by data.
2. The two files are **different slices of 10 Apr 2024**: orders cover only 09:15:00–09:15:12.5, while trades run
   09:15–10:31. Full-day book replay could only be checked on the 12.5 s where they overlap.
3. Spread / multi-leg orders (8 % of events) carry a spread value instead of a price and share one order number
   across legs. They must be kept out of the single-contract book, as the parser does.
4. Volume: 300,000 order events in 12.5 s for stock F&O alone. A full day of NIFTY options will be very large; NSE
   gives no size per day, so this is in the email.

### 7.3 Price, delivery, and what it means for us

| Product (NSE domestic pricing, Apr 2026; taxes extra) | Price | Use to us |
|---|---|---|
| Historical **Order & Trade** Data, F&O | **₹12,50,000 a year** (single site); ₹31,30,000 global | Has everything in §7.1 |
| Same, **Students / Researchers** | **₹6,25,000 a year** | Same data; eligibility to be confirmed |
| Historical **Trade** Data, F&O | ₹1,10,000 a year (₹22,000 for researchers) | **Not useful**: trade time in whole seconds (hh:mm:ss), no order numbers, so no aggressor and no order events |

- **Delivery lag:** full Order files arrive 90 days after the trading day and Trade files after 30 days. Our live
  recorder days (from 25 Nov) would only be available from about late February 2027. The Breeze development days
  (May–Aug 2026) are old enough already.
- **Delivery:** SFTP (needs a static public IP and an SSH key), NSE's Downloader client (JDK 21), or AWS S3 (Mumbai).
- **"Per annum"** is not defined: it is unclear whether it buys a year of back history or a year of daily files.
  This is in the email.

**Cost reality check:** ₹12.5 lakh plus 18 % GST is about ₹14.75 lakh a year, about **₹5,900 for every trading
day**. At 1 lot (65 units), the data alone would need more than ₹90 a unit every day, before any trading cost. Even
the ₹6.25 lakh researcher price is about ₹2,950 a day.

### 7.4 Verdict on Phase 0
- **Data quality: PASS.** The format parses cleanly, trades link to orders, the aggressor is identifiable almost
  without ambiguity, and the book rebuilds without crossing. This is exactly the information our failures pointed
  to (R6).
- **NIFTY coverage: by specification only.** Not seen in the sample.
- **Affordability: FAIL at list price** for a retail 1–5 lot programme. Route 3 is worth pursuing only if NSE sells
  a **NIFTY-options subset or a short back-history period** (for example the 76 development days) at a small price.
- **Recommendation:** send the enquiry (draft: `docs/NSE_ENQUIRY_EMAIL_DRAFT.md`) only to learn the subset and
  short-period price. Do not subscribe at list price. If the subset is not available, close Route 3 and record it as
  uneconomic, not as failed science.


## 8. Owner decision, 10 Dec 2026: ZERO ADDITIONAL COST — Route 3 closed
- No purchase, subscription, paid API, premium feed or paid-data enquiry, however cheap. The NSE email is not sent.
- What stays useful: the NSE parser (`nse_tbt/nse_hist.py`) and the knowledge of what true order-event data would
  add (R6). Route 3 is closed as **uneconomic for us**, not as failed science.
- Zero-cost replacement started the same day: our own **raw message recorder** (`ml_pipeline/raw_recorder.py`).
  It keeps every Angel message instead of one per second. Measured feed rate: about 1.36 messages per instrument
  per second, with whole-second exchange timestamps. So it adds about 36 % more updates and their order inside each
  second, but **cannot** create individual trades, the aggressor or order events, because Angel never sends them.
