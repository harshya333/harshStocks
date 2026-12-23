# Part AP — pre-burst direction scripts (9 Dec 2026)

See docs/SCALP_RESEARCH.md Part AP (pre-registered in 3530088 before any code). `pre_burst.py` runs the data audit
(11 recorder sessions) and the chronological development test (8 sessions with book levels 2-5; test sessions
3-9 Dec) once, and writes `result.json` here. Reads Part AL's row cache read-only for the ATM nets. No Breeze data,
no FUT / VIX rows. Not imported by anything.

    python -m ml_pipeline.research.part_ap_analysis.pre_burst
