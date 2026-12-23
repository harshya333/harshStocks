"""Trade-level check on DEVELOPMENT days only (index points; one trade per day at most)."""
import numpy as np, pandas as pd
from load import load5
DEV_END = "2026-05-01"
C, O, H, L, vix = load5()
good = C.notna().sum(axis=1) >= 70
C, O = C[good].ffill(axis=1), O[good]
C, O = C[C.index < DEV_END], O[O.index < DEV_END]
days = list(C.index); vixp = vix.reindex(days).shift(1)
EXIT_S = 72                                   # close of the 15:15 bar = 15:20
def z_at(c, op, s, v):
    sig = v / 100 * c[s] / np.sqrt(252) * np.sqrt((s + 1) / 75)
    return (c[s] - op) / sig
def run(entry, zmin=0.5, mom60=None, stop_open=False):
    out = []
    for d in days:
        c = C.loc[d].to_numpy(float); op = O.loc[d].to_numpy(float)[0]; v = vixp.loc[d]
        if not np.isfinite(v): continue
        s0 = None
        for s in entry:
            z = z_at(c, op, s, v)
            if abs(z) < zmin: continue
            if mom60 is not None:
                agree = np.sign(c[s] - c[s - 12]) == np.sign(z)
                if agree != mom60: continue
            s0 = s; break
        if s0 is None: continue
        dr = np.sign(c[s0] - op); ex = EXIT_S; why = "time"
        if stop_open:
            for s in range(s0 + 1, EXIT_S + 1):
                if dr * (c[s] - op) <= 0: ex, why = s, "open"; break
        out.append({"day": d, "s": s0, "dir": dr, "pts": dr * (c[ex] - c[s0]), "why": why})
    return pd.DataFrame(out)
def show(name, T):
    if not len(T): print(name, "no trades"); return
    m = T.groupby(T.day.str[:7]).pts.mean()
    t = T.pts.mean() / (T.pts.std(ddof=1) / np.sqrt(len(T)))
    print(f"{name:42s} n={len(T):3d} hit={(T.pts>0).mean():.3f} mean={T.pts.mean():6.1f} med={T.pts.median():6.1f} "
          f"sd={T.pts.std():5.1f} t={t:4.2f} months+={int((m>0).sum())}/{len(m)} stop_share={(T.why=='open').mean():.2f}")
S12 = [35]                                     # 12:00 close (bar 11:55)
W = list(range(29, 54))                        # 11:30 .. 13:30 closes, every 5 min
for zmin in (0.5, 0.75):
    print(f"--- zmin {zmin}")
    show("E1 12:00 fixed", run(S12, zmin))
    show("E2 first in 11:30-13:30", run(W, zmin))
    show("E2 + stop at the open", run(W, zmin, stop_open=True))
    show("E3 E2 + last 60 min agrees", run(W, zmin, mom60=True))
    show("E4 E2 + last 60 min against (pullback)", run(W, zmin, mom60=False))
    show("E5 first in 10:30-13:30", run(list(range(17, 54)), zmin))
