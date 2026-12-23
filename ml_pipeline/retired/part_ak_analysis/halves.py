import io, contextlib, numpy as np, pandas as pd
with contextlib.redirect_stdout(io.StringIO()):
    import strat as S
    import optest2 as O2
T = S.run(S.W, 0.75)
M = O2.money(T, "OPEN", 0.40).merge(T[["day", "pts", "s"]], on="day")
days = sorted(S.days); half = days[len(days)//2]
for name, g in (("dev first half", M[M.day < half]), ("dev second half", M[M.day >= half]), ("all dev", M)):
    print(f"{name:16s} n={len(g):3d} index hit {(g.pts>0).mean():.3f} index mean {g.pts.mean():6.1f} | option net mean {g.net.mean():6.2f} med {g.net.median():6.2f} hit {(g.net>0).mean():.3f} sd {g.net.std():5.1f}")
print("entry time distribution:", T.s.map(lambda s: f"{9 + (15 + 5*(s+1))//60}:{(15 + 5*(s+1))%60:02d}").value_counts().sort_index().to_dict())
print("trade days share", round(len(T)/len(days), 3), "| worst 5 option nets", sorted(M.net.round(1))[:5], "| best 5", sorted(M.net.round(1))[-5:])
