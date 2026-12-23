# Part AK — the analysis scripts (9 Dec 2026)

These are the scripts behind Part AK's development analysis and the description that followed its verdict. They are
kept so every number in `docs/SCALP_RESEARCH.md` Part AK can be traced. Run them from this folder; they read
`db/custom.db` read-only.

- `load.py` — NIFTY 5-minute candles and India VIX daily closes.
- `map.py` — the predictability map by horizon (development days only).
- `deep.py`, `strat.py` — strength, time of day, and trade variants on the development days.
- `optest.py`, `optest2.py`, `halves.py` — option feasibility (Black-76 guide) and strike choice, development days only.
- `valmap.py` — description after the verdict: development against validation, by month, and regime persistence.
