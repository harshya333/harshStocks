import sys, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
rows = pd.read_pickle(sys.argv[1]); out = sys.argv[2]
PRE, BIN = 180, 10
w = np.arange(-PRE, 180)
CE, PE, TXT, TXT2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
def binned(a):                       # per-move 10-s means, then median across moves
    return np.nanmedian(a.reshape(a.shape[0], -1, BIN).mean(axis=2), axis=0)
xb = w.reshape(-1, BIN)[:, 0] + BIN / 2
stats = {}
fig, ax = plt.subplots(2, 2, figsize=(12, 7.2), sharex=True, gridspec_kw={"height_ratios": [1.6, 1]})
for j, (sg, name) in enumerate(((1, "VARI move (UP): +20 points, −5 aadhi"), (-1, "KHALI move (DOWN): −20 points, +5 aadhi"))):
    R = [r for r in rows if r["dir"] == sg]
    ce, pe, ix = (np.vstack([r[k] for r in R]) for k in ("ce", "pe", "ix"))
    pre = slice(PRE - 60, PRE)
    stats[sg] = (len(R), float(np.mean(ce[:, pre].mean(1) > pe[:, pre].mean(1))))
    a = ax[0, j]
    a.plot(xb, binned(ce), color=CE, lw=2, label="ATM CE volume")
    a.plot(xb, binned(pe), color=PE, lw=2, label="ATM PE volume")
    a.axhline(1, color=TXT2, lw=1, ls=":")
    a.axvline(0, color=TXT, lw=1)
    a.set_title(f"{name}   ({len(R)} moves)", fontsize=11, color=TXT, loc="left")
    a.text(-175, 1.02, "normal = 1", color=TXT2, fontsize=8, va="bottom")
    a.text(0.02, 0.03, f"Move chya aadhi 60 s madhe CE volume > PE volume: {stats[sg][1]*100:.0f} % moves",
           transform=a.transAxes, fontsize=9, color=TXT, va="bottom", bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
    b = ax[1, j]
    b.plot(xb, np.nanmedian(ix.reshape(ix.shape[0], -1, BIN).mean(axis=2), axis=0), color=TXT, lw=2)
    b.axhline(0, color=TXT2, lw=1, ls=":"); b.axvline(0, color=TXT, lw=1)
    b.set_xlabel("Seconds (0 = move suru)", color=TXT2)
for a in ax.ravel():
    a.grid(True, color=GRID, lw=0.8); a.set_axisbelow(True)
    for s in ("top", "right"): a.spines[s].set_visible(False)
    for s in ("left", "bottom"): a.spines[s].set_color("#bbbbbb")
    a.tick_params(colors=TXT2, labelsize=9)
ax[0, 0].set_ylabel("Volume (× normal)", color=TXT2); ax[1, 0].set_ylabel("NIFTY points", color=TXT2)
lo = min(ax[0, 0].get_ylim()[0], ax[0, 1].get_ylim()[0]); hi = max(ax[0, 0].get_ylim()[1], ax[0, 1].get_ylim()[1])
for a in ax[0]: a.set_ylim(lo, hi)
lo = min(ax[1, 0].get_ylim()[0], ax[1, 1].get_ylim()[0]); hi = max(ax[1, 0].get_ylim()[1], ax[1, 1].get_ylim()[1])
for a in ax[1]: a.set_ylim(lo, hi)
ax[0, 0].legend(frameon=False, fontsize=9, loc="upper left", bbox_to_anchor=(0.0, 0.9))
fig.suptitle("Mothya moves chya aadhi ani nantar ATM CE / PE volume — 11 recorder divas (25 Nov – 9 Dec 2026)",
             fontsize=12.5, color=TXT, x=0.01, ha="left")
fig.text(0.01, 0.005, "Volume = pratyek contract cha 10-s volume ÷ tyacha move aadhicha 30-min saraasari (median of moves). "
         "Fakt varnan; test nahi.", fontsize=8, color=TXT2)
fig.tight_layout(rect=(0, 0.02, 1, 0.96))
fig.savefig(out, dpi=140)
print(stats)
for sg in (1, -1):
    R = [r for r in rows if r["dir"] == sg]
    ce, pe = (np.vstack([r[k] for r in R]) for k in ("ce", "pe"))
    for lo_, hi_ in ((-180, -120), (-120, -60), (-60, 0), (0, 60), (60, 120)):
        s = slice(lo_ + 180, hi_ + 180)
        print(sg, lo_, hi_, "CE", round(float(np.median(ce[:, s].mean(1))), 2), "PE", round(float(np.median(pe[:, s].mean(1))), 2),
              "CE>PE", round(float(np.mean(ce[:, s].mean(1) > pe[:, s].mean(1))), 3))
