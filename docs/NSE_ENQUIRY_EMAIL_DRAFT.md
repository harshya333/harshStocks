# CLOSED — DO NOT SEND. Owner decision 10 Dec 2026: zero additional cost; no paid-data enquiries. Kept only as a record.

**To:** marketdata@nse.co.in
**Subject:** Price enquiry — Historical Order & Trade Data (F&O), NIFTY 50 index options only, individual research use

Dear NSE Data & Analytics team,

I am an individual researcher studying intraday order flow in NIFTY 50 index options for internal, non-commercial
research. I have read the "Historical Data Order and Trade Specification" (v1.19) and the F&O Order & Trade sample
files on your website, and your domestic pricing file (April 2026), which lists Historical Order & Trade Data for
Futures & Options at ₹12,50,000 per annum (single site) and ₹6,25,000 per annum for Students / Researchers.

Before deciding on a subscription, I would be grateful for answers to the following:

**1. Historical coverage**
   a. From which date are full F&O Order files and Trade files available, and is there any gap?
   b. Can I buy a fixed past period only — for example the trading days from 14 May 2026 to 31 August 2026 —
      rather than an ongoing annual subscription? If yes, what is the price per day or per month of history?
   c. Does "per annum" in the pricing file mean twelve months of ongoing daily files, twelve months of back history,
      or both?

**2. Fields and completeness**
   a. Please confirm that the FULL version for F&O contains every order entry, modification and cancellation (activity
      types 1, 4, 3) and every trade, with the buy and sell order numbers on each trade, for all NIFTY weekly and
      monthly index option contracts (instrument OPTIDX), for the whole session 09:15–15:30.
   b. Are stop-loss trigger events, IOC orders that are cancelled immediately, and market orders included as
      separate order records?
   c. Are spread / multi-leg order records the only records whose price field is not an order price?
   d. Is any field masked, rounded or anonymised in the delivered files compared with the specification?
   e. Is the Algo Indicator and Client Identity Flag available in the FULL version for every record?

**3. Delivery format and granularity**
   a. Please confirm the timestamp resolution (jiffies, 1/65,536 second) for both order and trade records.
   b. What is the typical compressed and uncompressed size of one day's F&O Order and Trade files, in total, and
      for NIFTY index options only?
   c. Which delivery channels are available for an individual (SFTP needs a static public IP; the Downloader client;
      AWS S3)? Is the Downloader client available without a static IP?
   d. The FAQ mentions a 90-day lag for Order files and a 30-day lag for Trade files. Does this lag apply only to
      ongoing daily delivery, or also to back-history purchases?

**4. Subscription and licensing**
   a. Total cost including taxes for (i) the F&O Order & Trade product and (ii) the Students / Researchers price.
   b. Who qualifies for the Students / Researchers price — must the buyer be enrolled at, or employed by, an
      educational institution, or can an independent individual researcher qualify? What proof is required?
   c. Licence terms: I would use the data only on one computer for internal research, with no redistribution and no
      display to others. Is a Data Usage Agreement or undertaking required (I saw the "Historical Order & Trade Data
      Undertaking" document)?

**5. Minimum subscription period**
   a. What is the minimum period that can be subscribed? Is a one-month or one-quarter subscription possible, and
      at what price?
   b. Is there a one-time fee, set-up fee or extra fee for an additional delivery channel?

**6. NIFTY index options as a subset**
   a. Can the data be licensed for a specific subset only — NIFTY 50 index options (OPTIDX, symbol NIFTY) — rather
      than the whole F&O segment? If so, what is the price per day, per month or per year?
   b. If a subset is not possible, can a single trading day of full F&O data (real, not a sample) be purchased as a
      trial, and at what price?

Thank you. I look forward to your reply.

Regards,
[Your name]
[City]
[Phone — optional]
