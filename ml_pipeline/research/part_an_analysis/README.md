# Part AN — move start audit script (9 Dec 2026)

Description only; see docs/SCALP_RESEARCH.md Part AN (pre-registered in a8fe63d before this script).
`move_start.py` finds every recorder row (25 Nov - 9 Dec 2026) from which NIFTY got +20 points before -5 within 600 s
(or the mirror for DOWN), and measures whether Part AL's order-book and flow inputs, centred on their own last 30
minutes, already pointed the right way at that moment. One run; writes `result.json` here. Reads Part AL's row cache
read-only. No Breeze data, no FUT / VIX rows. Not imported by anything.

    python -m ml_pipeline.research.part_an_analysis.move_start

Post-hoc descriptions, written after seeing the result and NOT part of the verdict:
`post_live_view.py` (at any row, how often an UP- or DOWN-start follows given an input's sign) and `post_opt_view.py`
(strong `lead_chg5` rows -> ATM CE / PE with Part AL's executable nets). Run from the project root with
`PYTHONPATH="ml_env/Lib/site-packages;."`.
