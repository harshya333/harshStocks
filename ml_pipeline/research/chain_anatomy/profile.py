"""Part BB description: average path of every chain parameter from 600 s before to 300 s after a move onset,
UP and DOWN separately, in control-standardised units (z = (value - day control mean) / day control std).
Descriptive only (Part BB pre-registration). Uses the cached features from anatomy.py.
Run: python -m ml_pipeline.research.chain_anatomy.profile
"""
import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline.research.chain_anatomy import anatomy as A

TAUS = list(range(-600, 301, 30))
OUT = A.HERE / "anatomy_profile.json"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = []
    for day in A.DISCOVERY + A.CONFIRM:
        P = A.load_day(day)
        Fd = pd.read_pickle(A.CACHE / f"{day}_feat.pkl").set_index("s")
        cols = A.feat_cols(Fd.reset_index())
        on = A.onsets(P["X"], A.UP, A.DN)
        times = np.array([t for t, _ in on])
        ctl_idx = [c for c in range(A.FIRST, A.LAST_ONSET + 1, A.CTRL_EVERY)
                   if c in Fd.index and (not len(times) or np.min(np.abs(times - c)) >= A.CTRL_AWAY)]
        C = Fd.loc[ctl_idx, cols]
        mu, sd = C.mean(), C.std().replace(0, np.nan)
        for t0, dr in on:
            for tau in TAUS:
                g = (t0 + tau) // A.STEP * A.STEP
                if g in Fd.index:
                    z = ((Fd.loc[g, cols] - mu) / sd).to_dict()
                    rows.append({"day": day, "set": "discovery" if day in A.DISCOVERY else "confirm", "dir": dr,
                                 "tau": tau, **z})
    R = pd.DataFrame(rows)
    cols = [c for c in R.columns if c not in ("day", "set", "dir", "tau")]
    prof = {}
    for f in cols:
        prof[f] = {}
        for name, d in (("UP", 1), ("DOWN", -1)):
            for st in ("discovery", "confirm"):
                m = R[(R.dir == d) & (R.set == st)].groupby("tau")[f].mean()
                prof[f][f"{name}_{st}"] = [None if not np.isfinite(v) else round(float(v), 3) for v in m.reindex(TAUS)]
    n = R.drop_duplicates(["day", "dir", "tau"]).groupby(["set", "dir"]).size().to_dict()
    OUT.write_text(json.dumps({"taus": TAUS, "profiles": prof,
                               "onsets": {f"{s}_{'UP' if d > 0 else 'DOWN'}": int(R[(R.set == s) & (R.dir == d)]
                                                                               .drop_duplicates(["day"]).shape[0]) for s, d in n},
                               }, indent=1))
    # simple text: mean z in the 120 s before onset vs at onset, per direction, both sets
    out = []
    for f in cols:
        rec = {"feature": f}
        for name, d in (("UP", 1), ("DOWN", -1)):
            for st in ("discovery", "confirm"):
                s = R[(R.dir == d) & (R.set == st)]
                rec[f"{name}_{st}_pre"] = round(float(s[(s.tau >= -120) & (s.tau <= -30)][f].mean()), 2)
                rec[f"{name}_{st}_at"] = round(float(s[s.tau == 0][f].mean()), 2)
        out.append(rec)
    T = pd.DataFrame(out)
    T["pre_gap_disc"] = T.UP_discovery_pre - T.DOWN_discovery_pre
    T["pre_gap_conf"] = T.UP_confirm_pre - T.DOWN_confirm_pre
    print(T.sort_values("pre_gap_disc", key=abs, ascending=False).to_string(index=False))


if __name__ == "__main__":
    main()
