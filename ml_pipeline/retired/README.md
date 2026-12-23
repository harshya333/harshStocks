# Retired research code

Moved here on 8 Dec 2026, on the owner's question: "do failed algorithms get removed?"

Each file below is an algorithm that failed its pre-registered test. None was ever part of the app: the ML server,
the recorder, the EOD job and the UI never imported any of them.

This folder has no `__init__.py`, so nothing can import these files and they cannot run from here. Their tests moved
to `tests/retired/`, which unittest discovery does not enter.

The record stays as it was:
- each pre-registration and result in `docs/SCALP_RESEARCH.md`;
- each report under `ml_pipeline/models/`;
- the code itself, here and in git history.

Nothing was deleted.

| File | Part | What it tried | Verdict | Report |
|---|---|---|---|---|
| `scalp_minute_model.py` | M | LightGBM on 1-minute NIFTY candles | FAIL (skill was only volatility) | `models/scalp_minute_model.json` |
| `scalp_straddle_model.py` | N | ATM straddle on predicted volatility | FAIL | `models/scalp_straddle_model.json` |
| `scalp_leadlag.py` | Q | Futures → option lead-lag (Breeze 1 s) | FAIL (about −2 pts/unit) | `models/scalp_leadlag_report.json` |
| `scalp_meta.py` | V | Meta-labelling of PRACTICE P1 bursts | FAIL | `models/scalp_meta_report.json` |
| `regime_map.py` | AA | Next-session regime from public option positioning | closed (Holm p 0.24 / 0.85) | `models/regime_map/` |
| `opening_direction.py` | AB | Opening-half-hour direction (gap / move / flow) | closed (59.5 % < 68 %) | `models/opening_direction/` |
| `basket_flow.py` | AD | Heavy stocks' executed-trade flow | STOP (0.516) | `models/basket_flow/` |
| `absorption.py` | AF | Do the heavy stocks' hit price levels hold? | STOP (0.394) | `models/absorption/` |
| `sweep_reclaim.py` | AG | 30-minute low / high sweep and reclaim | TOO_FEW, closed (0.305) | `models/sweep_reclaim/` |
| `trend_day.py` | AJ | Straight 45-minute path (institutions' slow execution), Breeze bench | FAIL (net −0.74, edge 0.5 % point −0.46) | `models/trend_day/` |
| `midday_trend.py` | AK | Day's trend carries into the afternoon; ITM strike at the open, 15:20 exit | FAIL on untouched days (index hit 0.525; option net −17.3 / +19.8 by half) | `models/midday_trend/` |

Two failed modules are **not** moved, because the running Part AE test needs them:
- `direction_engine.py` (Part AC). Part AE's frozen LightGBM uses its input builder.
- `orderflow_v2.py` (Part Y). Part AC's code uses its helpers.

Move them here once Part AE ends.

To bring a file back, move it (and its test) back to `ml_pipeline/` and `tests/`.
