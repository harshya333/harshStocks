"""Part AU amendment 1: does the 'stretch from open' hint hold on Breeze development history (May-Aug 2026)?
Synthetic forward F from the history cache (index-free, no futures). Discovery check only; no rule, no signal.
Run: python -m ml_pipeline.research.move_hints.stretch_history
"""
import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline.research.move_hints import move_hints as mh
from ml_pipeline.research.move_hints.discover import auc
from ml_pipeline.research.part_as_analysis.candle_size import dev_days, dev_series

OUT = mh.ROOT / "ml_pipeline" / "models" / "move_hints" / "stretch_history_report.json"
STRETCH = 40.0


def rows(day):
    x = np.asarray(dev_series(day), float)[:mh.N]
    mv = mh.minute_values(x)
    at = np.r_[np.nan, mv]
    r = mh.ret15(mv)
    out = []
    for t in range(mh.FIRST_T, min(mh.LAST_T, len(r) - 1) + 1):
        past = at[1:t + 1]
        if not np.isfinite(r[t]) or not np.isfinite(at[t]) or np.isfinite(past).sum() < 5:
            continue
        op = past[np.isfinite(past)][0]
        hi, lo = np.nanmax(past), np.nanmin(past)
        out.append({"day": day, "month": day[:7], "t": t, "ret15": r[t], "from_open": at[t] - op,
                    "pos": (at[t] - lo) / (hi - lo) if hi > lo else np.nan})
    return out


def summary(S):
    r, fo = S["ret15"].to_numpy(), S["from_open"].to_numpy()
    dn, up = r <= -mh.MOVE_PTS, r >= mh.MOVE_PTS
    hiS, loS = fo >= STRETCH, fo <= -STRETCH
    d = {"days": int(S.day.nunique()), "minutes": int(len(S)),
         "base_down": round(float(dn.mean()), 4), "base_up": round(float(up.mean()), 4),
         "auc_dir_from_open": None if auc(fo[dn], fo[up]) is None else round(auc(fo[dn], fo[up]), 3)}
    for name, k, same, opp in (("stretched_up(>=+40)", hiS, dn, up), ("stretched_down(<=-40)", loS, up, dn)):
        n = int(k.sum())
        d[name] = {"minutes": n, "fade_move_share": round(float((k & same).sum() / n), 4) if n else None,
                   "follow_move_share": round(float((k & opp).sum() / n), 4) if n else None}
    # per-day direction accuracy among big-move minutes: fade side right?
    big = dn | up
    if big.any():
        right = ((fo > 0) & dn) | ((fo < 0) & up)
        d["fade_right_share_on_big_moves"] = round(float(right[big].mean()), 4)
        d["big_move_minutes"] = int(big.sum())
    return d


def main():
    T = pd.DataFrame([r for d in dev_days() for r in rows(d)])
    rep = {"part": "AU-A1", "status": "DISCOVERY CHECK", "series": "Breeze synthetic forward F, dev days <= 2026-08-31",
           "all": summary(T), "by_month": {m: summary(S) for m, S in T.groupby("month")}}
    per_day = []
    for d, S in T.groupby("day"):
        fo, r = S.from_open.to_numpy(), S.ret15.to_numpy()
        dn, up = r <= -40, r >= 40
        if dn.sum() + up.sum() >= 5:
            right = (((fo > 0) & dn) | ((fo < 0) & up))[dn | up].mean()
            per_day.append(right)
    pdy = np.array(per_day)
    rep["per_day_fade_right"] = {"days_with_moves": len(pdy), "median": round(float(np.median(pdy)), 3),
                                 "share_days_above_half": round(float((pdy > 0.5).mean()), 3)}
    OUT.write_text(json.dumps(rep, indent=1))
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "by_month"}, indent=1))
    for m, v in rep["by_month"].items():
        print(m, v["days"], "auc", v["auc_dir_from_open"], "fade right", v.get("fade_right_share_on_big_moves"),
              "| up-stretch fade/follow", v["stretched_up(>=+40)"], "| down-stretch", v["stretched_down(<=-40)"],
              "| base", v["base_down"], v["base_up"])


if __name__ == "__main__":
    main()
