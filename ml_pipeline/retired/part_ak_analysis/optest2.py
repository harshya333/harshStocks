"""Structure choice on DEV days (Black-76 guide): ATM vs one strike ITM vs the strike nearest the day's open."""
import sys, io, contextlib, numpy as np, pandas as pd
with contextlib.redirect_stdout(io.StringIO()):
    import strat as S
    import optest as OT
from ml_pipeline.option_pricing import b76
from ml_pipeline.orderflow_features import charges_per_unit
def money(T, how, half_spread):
    out = []
    for r in T.itertuples():
        c = S.C.loc[r.day].to_numpy(float); op = S.O.loc[r.day].to_numpy(float)[0]; v = S.vixp.loc[r.day] / 100 * 0.91
        F0, F1 = c[r.s], c[S.EXIT_S]; cp = 1 if r.dir > 0 else -1
        atm = round(F0 / 50) * 50
        K = {"ATM": atm, "ITM1": atm - 50 * cp, "OPEN": round(op / 50) * 50}[how]
        exp = OT.next_expiry(r.day)
        t_in = OT.tau(r.day, f"{9 + (15 + 5*(r.s+1))//60}:{(15 + 5*(r.s+1))%60:02d}", exp); t_out = OT.tau(r.day, "15:20", exp)
        p0, p1 = float(b76(F0, K, t_in, v, cp)), float(b76(F1, K, t_out, v, cp))
        buy, sell = p0 + half_spread, max(p1 - half_spread, 0.05)
        out.append({"day": r.day, "itm": (F0 - K) * cp, "prem": p0, "net": sell - buy - float(charges_per_unit(buy, sell))})
    return pd.DataFrame(out)
for name, T in (("E1 12:00 |z|>=0.5", S.run(S.S12, 0.5)), ("E2 11:30-13:30 |z|>=0.75", S.run(S.W, 0.75))):
    for how in ("ATM", "ITM1", "OPEN"):
        for hs in (0.15, 0.5):
            M = money(T, how, hs)
            t = M.net.mean() / (M.net.std(ddof=1) / np.sqrt(len(M)))
            print(f"{name:26s} {how:4s} half-spread {hs:4.2f}: itm~{M.itm.median():4.0f} prem~{M.prem.median():4.0f} "
                  f"net mean {M.net.mean():6.2f} med {M.net.median():6.2f} hit {(M.net>0).mean():.3f} t={t:4.2f}")
