# Scalping Dashboard — architecture (25 Nov 2026)

One application, two independent dashboards:

| | ATC Dashboard (`/`) | Scalping Dashboard (`/scalping`) |
|---|---|---|
| Strategy | Afternoon Trend Continuation (unchanged) | **none yet** — research not started |
| Engine | `ml_pipeline/option_setups.py` | `ml_pipeline/scalp_engine.py` |
| Paper table | `option_paper_trades` | `scalp_paper_trades` |
| Validation | 30 real-quote trades, expectancy > 0, PF ≥ 1.2 | 4 gates: research → backtest on real 1-min premiums (≥ 200 trades) → ≥ 100 strategy paper trades (PF ≥ 1.2) → validated (still paper) |
| API | `/setups`, `/setups/paper`, `/api/signal-proxy/*` | `/scalp/overview`, `/scalp/trades`, `/scalp/analytics`, `POST /scalp/paper/open`, `POST /scalp/paper/close` → Next `/api/scalp/*` |
| Loop | `OptionSetupLoop` (20 s) | `ScalpLoop` (1 s, manages scalping paper positions only) |

Shared (market data only): Angel tick stream (`tick_stream.py`: index, VIX, near future, ATM ± 2 CE/PE of the two
nearest weeklies with best bid/ask), 1-minute candles in SQLite, contract list. `tick_stream.watch()` keeps the contract
of an open scalping position subscribed after ATM moves away. Nothing in the scalping engine reads or writes ATC
signals, positions or performance.

## Page sections (`src/app/scalping/page.tsx`, components in `src/components/scalping/`)
1. Market overview (`market-panels.tsx`) — spot, change, OHLC, VIX, futures basis (input only); LIVE / STALE badge with tick age.
2. Direction & momentum — descriptive numbers from 1-min tick bars (moves in pts and × 1-min ATR, EMA 9/21, realised vol,
   futures vs VWAP). Explicitly *not* a signal.
3. Live CE/PE opportunities (`opportunity-panels.tsx`) — shows **"No valid scalping opportunity"** until a strategy passes
   validation; validation gates and current stage.
4. Strike & expiry selection (`option-board.tsx`) — the two nearest weeklies, DTE, expiry-day flag, forward (put-call parity).
5. Premium, IV, Greeks, liquidity — live bid/ask, spread (TIGHT / OK / WIDE), IV from the mid (calendar time),
   delta, gamma, theta/day, vega, OI, volume, quote age; rows older than 5 s dimmed and not tradeable.
6. Entry / target / stop — "Strategy levels: none"; manual paper ticket (fills at live ask, your optional target/stop in pts,
   break-even bid after charges).
7. Live paper positions (`paper-panels.tsx`) — live bid, unrealized net, best/worst bid, close at live bid.
8. Unrealized / realized P&L — net of brokerage, STT, exchange, SEBI, GST, stamp duty.
9. Trade history. 10. Analytics — strategy trades (count toward validation) and manual trades (never counted) kept apart.

## Safety rules enforced in code
* NIFTY CE/PE buying only; paper only; no broker order path exists.
* No fill on a quote older than 5 s; entries 09:16–15:15; forced exit 15:20 (at the last live bid if the feed drops).
* `STRATEGY` source trades are refused unless the strategy is registered in `STRATEGIES` (empty).
* Dashboard greys out and shows "not real-time" when the ML server or tick stream is not live.

## Update — minimal decision page (25 Nov 2026)
* `/scalping` (`src/app/scalping/page.tsx`) now shows only the decision: **BUY CE / BUY PE** card (contract, strike, expiry,
  entry, target, stop, time exit, exit advice, signal time, HOLD/EXIT) or **"NO TRADE — WAIT FOR A VALID OPPORTUNITY"** with the
  reason; active positions with entry / current bid / target / stop / P&L / HOLD-EXIT. Data from `GET /scalp/signal`.
* The previous 10-section page moved to `/scalping/details` (research tables, option board, manual paper ticket).
* Engine heartbeat in `/scalp/signal` → `engine` (last bar evaluated, seconds after bar close, last trigger per candidate).
* Silent forward test (`source='SHADOW'`) in `scalp_paper_trades`; excluded from the page, positions and P&L.
* Order-flow recorder (`flow_recorder.py`, thread `FlowRecorder`, table `option_flow_1m`, `GET /data/flow-status`) — research
  data only; tick stream now also parses depth quantities and order counts (best level and 5-level totals).

## Update — Practice mode (user-approved 25 Nov 2026, 12:08)
* `scalp_engine.PRACTICE["P1"]`: VISIBLE paper-only signals from the momentum-burst trigger (shared code
  `scalp_research.r2_trigger`): ATM CE/PE of the nearest expiry, target +₹10, stop −₹10, time exit 5 min, 09:30–15:00,
  max 10/day, 2-min cooldown. Auto paper trades at live ask/bid with full charges (`source='PRACTICE'`).
* The page labels them **"PRACTICE — NOT PROVEN"** (the trigger lost money in testing) and shows today's / all-time practice
  results. A validated STRATEGY signal (none yet) always takes priority and is shown without that label.
* Practice trades are separate from validation: they never count toward the order-flow model or STRATEGY gates.
