# Part AQ — early confirmation entry (10 Dec 2026)

See docs/SCALP_RESEARCH.md Part AQ. `early_confirm.py` asks: after 1 or 2 minutes of a move (point-in-time triggers on
Angel 1-minute index candles; P1 = 3 minutes as the reference), is there still enough move left to make money on the
nearest ATM CE/PE with holds of 2-20 minutes, real prices and all charges?

- Index outcomes: development <= 31 Aug 2026, validation 1 Sep - 9 Dec 2026.
- Option nets: Breeze development days 14 May - 31 Aug 2026 (gate) and recorder sessions 25 Nov - 9 Dec (validation).
  Breeze days 1 Sep - 24 Nov 2026 are reserved and never read. FUT files are never read.
- `--dry` writes `dry_check.json` (counts only). The single run writes `result.json` and refuses a second run.
- Research only: nothing imports this script; no signal, no order, no app change.
