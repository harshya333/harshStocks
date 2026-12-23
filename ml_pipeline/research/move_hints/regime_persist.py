"""Part AU amendment 2: does the fade/follow mode persist across days? (Breeze dev days <= 31 Aug + recorder 2-10 Dec)
Per day: fade_right = share of big-move minutes whose direction is back toward the open. Predictor: mean fade_right
of the previous K qualifying days (K = 3, 5). Discovery only; no rule, no signal.
Run: python -m ml_pipeline.research.move_hints.regime_persist
"""
import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline.research.move_hints import move_hints as mh
from ml_pipeline.research.move_hints.stretch_history import rows as dev_rows
from ml_pipeline.research.part_as_analysis.candle_size import dev_days

OUT = mh.ROOT / "ml_pipeline" / "models" / "move_hints" / "regime_persist_report.json"


def day_score(S):
    fo, r = S["from_open"].to_numpy(), S["ret15"].to_numpy()
    dn, up = r <= -mh.MOVE_PTS, r >= mh.MOVE_PTS
    big = dn | up
    if big.sum() < 5:
        return None, int(big.sum())
    right = (((fo > 0) & dn) | ((fo < 0) & up))[big]
    return float(right.mean()), int(big.sum())


def rec_rows(day):
    x = mh.index_seconds(day)
    mv = mh.minute_values(x)
    at = np.r_[np.nan, mv]
    r = mh.ret15(mv)
    out = []
    for t in range(mh.FIRST_T, min(mh.LAST_T, len(r) - 1) + 1):
        past = at[1:t + 1]
        if not np.isfinite(r[t]) or not np.isfinite(at[t]) or np.isfinite(past).sum() < 5:
            continue
        out.append({"day": day, "t": t, "ret15": r[t], "from_open": at[t] - past[np.isfinite(past)][0]})
    return out


def persistence(D, K):
    s = D.dropna(subset=["fade_right"]).reset_index(drop=True)
    prev, cur = [], []
    for i in range(K, len(s)):
        prev.append(s.fade_right.iloc[i - K:i].mean())
        cur.append(s.fade_right.iloc[i])
    prev, cur = np.array(prev), np.array(cur)
    if len(cur) < 8:
        return None
    hi = prev > 0.5
    return {"days": len(cur), "corr": round(float(np.corrcoef(prev, cur)[0, 1]), 3),
            "after_fade_mode": {"days": int(hi.sum()), "mean_fade_right_today": round(float(cur[hi].mean()), 3) if hi.any() else None},
            "after_follow_mode": {"days": int((~hi).sum()), "mean_fade_right_today": round(float(cur[~hi].mean()), 3) if (~hi).any() else None},
            "same_mode_share": round(float(((cur > 0.5) == hi).mean()), 3)}


def main():
    dev = pd.DataFrame([r for d in dev_days() for r in dev_rows(d)])
    D = [{"day": d, "src": "breeze", **dict(zip(("fade_right", "big_minutes"), day_score(S)))} for d, S in dev.groupby("day")]
    rec_days = sorted(p.name[:10] for p in mh.FLOW_DIR.glob("2026-*.csv.gz") if p.name[:10] >= "2026-11-25")
    R = pd.DataFrame([r for d in rec_days for r in rec_rows(d)])
    D += [{"day": d, "src": "recorder", **dict(zip(("fade_right", "big_minutes"), day_score(S)))} for d, S in R.groupby("day")]
    D = pd.DataFrame(D)
    rep = {"part": "AU-A2", "status": "DISCOVERY CHECK",
           "breeze": {f"K{K}": persistence(D[D.src == "breeze"], K) for K in (3, 5)},
           "recorder_days": D[D.src == "recorder"][["day", "fade_right", "big_minutes"]].round(3).to_dict("records")}
    OUT.write_text(json.dumps(rep, indent=1, default=float))
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(rep, indent=1, default=float))


if __name__ == "__main__":
    main()
