"""LH-1: scalping rules tested on eight years of NIFTY minutes (owner: "Yes, start", 22 Dec 2026). Research only: buyer
only, nothing in the app imports this.

ALL RULES BELOW were written and committed BEFORE any result was seen.

Data   : official 1-min NIFTY / BANKNIFTY candles and daily India VIX (long_history_download). DEV = 2016-2021.
         FINAL = 2022-01-01..2024-06-30, opened ONCE by `final`. Nothing later is read (MR-1 exam days start Jul 2024).
         Days with fewer than 350 NIFTY minutes up to 15:10 are left out.
Prices : no old option prices exist, so the ATM option is priced from the index (Black, no drift). Volatility = previous
         India VIX close x KV[trading days to expiry] (medians of 123 already-used 2026 days), constant during the trade.
         Every day is rescaled to open at 26,000, so premium, strike gap, lot 65 and today's charges are today's.
         Weekly expiry on Thursday (or the trading day before) in all years; it did not exist before Feb 2019, so those
         years test the index behaviour only. On 45 real 2026 trades this method read Rs 769 against Rs 906 real.
Fills  : Rs 0.25 a side, Rs 0.10 on expiry day (stress 0.40 / 0.25); charges at 22 Dec 2026 rates.
Moments: every minute close 09:45..14:50, at most 4 trades a day, one at a time, 1 lot.

RULE 1 : the frozen MR-1 rule, unchanged: VIX >= 13, |5-min move| >= implied, speed >= 1.3, buy the opposite side, 20 min,
         Rs 1,500 loss limit (seen at minute closes here). Descriptive: it changes neither the rule nor its exam.
NEW RULE, searched on DEV only, all compared on 2018-2021:
  G  : 96 simple rules = fade / follow x move window 5, 10, 15, 30 min x size >= 1, 1.5, 2 x speed >= 0, 1.3 x hold 10, 20.
  R  : ridge regression, L : small LightGBM; hold 10 or 20. One function predicts the net Rs of buying a CALL; a PUT is the
       same function on the mirrored market. Inputs: moves over 1..60 min, distance to the day's high and low, BANKNIFTY
       minus 1.2 x NIFTY over 5, 15, 30 min, speed 5 / 15 / 60 min, VIX, time, days to expiry. Buy the side with the higher
       prediction if it is >= Rs 100, else NO TRADE. Walk-forward by year (2018 is predicted from 2016-17, and so on).
CHOICE : eligible = n >= 150, mean >= Rs 100, at least 3 of 4 years > 0, stress mean > 0, total without the best 5 days > 0.
         The highest total without its best 5 days wins; 100 versions are compared, so a lucky winner is likely and only
         FINAL can judge it. Nothing eligible = NO RULE FOUND and FINAL stays closed for new rules.
FINAL  : the winner (R / L refitted on 2016-2021) once. PASS: n >= 60, mean >= Rs 100, 2022, 2023 and 2024 each > 0,
         stress > 0, total without the best 5 days > 0, mean > the average of both sides, luck p <= 0.01 (20,000 day-by-day
         side flips). n < 60 = INCONCLUSIVE. Else FAIL, closed. A PASS only leads to a check on real option prices.
Limit  : `parity` (run before any result, on used 2026 days): signals from yesterday's VIX instead of the live straddle give
         62 trades, 39 of them the same as a real one, Rs 489 against Rs 832 for the real rule. So RULE 1 is tested here in a
         blurred form that reads too low; a clear loss is a serious warning, a small profit is support, neither is proof.
Known  : 1-min direction models failed before on about 250 days (Parts M, AW); the new facts are eight years and BANKNIFTY.

CLI: python -m ml_pipeline.research.long_history parity | rule1 | grid | model | choose | final   (refuses 09:00-15:45)
"""
import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy.special import ndtr

from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT

SRC = PROJECT_ROOT / "data" / "angel_history"
OUT = PROJECT_ROOT / "data" / "research_long_history"
FROZEN = Path(__file__).resolve().parent / "long_history_frozen.json"
LOT, LEVEL, DAY_SEC, NMIN, FROM_M, TO_M, MAX_DAY = 65, 26000.0, 22500, 375, 30, 335, 4
KV = {0: 0.73, 1: 0.87, 2: 0.97, 3: 0.91, 4: 0.93}
SLIP, STRESS = {False: 0.25, True: 0.10}, {False: 0.40, True: 0.25}
CHARGE_DAY, DEV_END, FINAL_END = "2026-12-22", "2021-12-31", "2024-06-30"
MIN_PRED, LOSS_RS, VIX_MIN = 100.0, 1500.0, 13.0
WINDOWS, HOLDS = (1, 3, 5, 10, 15, 30, 60), (10, 20)
SIGNED = [f"r{w}" for w in WINDOWS] + ["bn5", "bn15", "bn30"]
EVEN = ["sp5", "sp15", "sp60", "vix", "m", "L"]
FEATS = SIGNED + ["to_high", "to_low"] + EVEN
MS = np.arange(FROM_M, TO_M + 1)


# ─── data ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _raw(sym: str) -> pd.DataFrame:
    d = pd.concat([pd.read_pickle(p) for p in sorted(SRC.glob(f"{sym}_*.pkl"))], ignore_index=True)
    d["day"] = d["ts"].str[:10]
    assert d["day"].max() <= FINAL_END
    return d.drop_duplicates("ts").sort_values("ts")


def _grid(d: pd.DataFrame) -> Dict[str, Dict[str, np.ndarray]]:
    """{day: c, h, l}; c[m] = price known m minutes after 09:15 (c[0] = first open); h / l = extremes up to m."""
    d = d.assign(k=d["ts"].str[11:13].astype(int) * 60 + d["ts"].str[14:16].astype(int) - 555)
    d = d[(d["k"] >= 0) & (d["k"] < NMIN)]
    out = {}
    for day, g in d.groupby("day", sort=True):
        c, h, l = (np.full(NMIN + 1, np.nan) for _ in range(3))
        k = g["k"].to_numpy() + 1
        c[k], h[k], l[k] = g["close"], g["high"], g["low"]
        if k[0] == 1:
            c[0] = h[0] = l[0] = float(g["open"].iloc[0])
        out[day] = {"c": c, "h": np.fmax.accumulate(h), "l": np.fmin.accumulate(l)}
    return out


def days_to_expiry(days: List[str]) -> Dict[str, int]:
    """Trading days after `day` up to its weekly expiry (Thursday, or the last trading day before a Thursday holiday)."""
    out = {}
    for d in days:
        x = date.fromisoformat(d)
        th = x + timedelta(days=(3 - x.weekday()) % 7)
        for _ in range(3):
            e = [y for y in days if (th - timedelta(days=6)).isoformat() <= y <= th.isoformat()]
            if e and e[-1] >= d:
                out[d] = sum(d < y <= e[-1] for y in e)
                break
            th += timedelta(days=7)
    return out


def load(part: str) -> Dict[str, Dict]:
    """part = 'dev' or 'final'. A day carries: c, h, l, b (BANKNIFTY), vix (previous close), L."""
    N, B, V = _grid(_raw("NIFTY")), _grid(_raw("BANKNIFTY")), _raw("INDIAVIX")
    full = sorted(d for d in N if np.isfinite(N[d]["c"][1:357]).sum() >= 350)
    L, vd, vc = days_to_expiry(full), V["day"].to_numpy(), V["close"].to_numpy(float)
    out = {}
    for d in full:
        i = int(np.searchsorted(vd, d)) - 1
        if (d <= DEV_END) != (part == "dev") or i < 0 or d not in L or d not in B:
            continue
        if (date.fromisoformat(d) - date.fromisoformat(vd[i])).days > 7 or not vc[i] > 0:
            continue
        out[d] = {**N[d], "b": B[d]["c"], "vix": float(vc[i]), "L": min(L[d], 4)}
    return out


# ─── option price and one trade ─────────────────────────────────────────────────────────────────────────────────
def black(F, K, s, cp):
    s = np.maximum(s, 1e-9)
    d1 = np.log(F / K) / s + s / 2
    return cp * (F * ndtr(cp * d1) - K * ndtr(cp * (d1 - s)))


def nets(D: Dict, m: np.ndarray, hold: int, cp: int, slip: float, loss: Optional[float] = None):
    """(net Rs per lot, exit minute) of buying the ATM call (cp 1) or put (cp -1) at minutes m."""
    c = D["c"] * (LEVEL / D["c"][np.isfinite(D["c"])][0])
    v = D["vix"] / 100 / math.sqrt(252 * DAY_SEC) * KV[D["L"]]
    K = np.floor(c[m] / 50 + 0.5) * 50
    left = lambda t: np.maximum(DAY_SEC * (1 + D["L"]) - t * 60, 1)
    buy = black(c[m], K, v * np.sqrt(left(m)), cp) + slip
    bid = lambda t: np.maximum(black(c[t], K, v * np.sqrt(left(t)), cp) - slip, 0.05)
    x, sell = m + hold, bid(m + hold)
    if loss is not None:
        done = np.zeros(len(m), bool)
        for j in range(1, hold):
            b = bid(m + j)
            hit = ~done & ((b - buy) * LOT <= -loss)
            sell, x, done = np.where(hit, b, sell), np.where(hit, m + j, x), done | hit
    return LOT * (sell - buy - costs.charges_per_unit(buy, sell, CHARGE_DAY)), x


# ─── inputs ─────────────────────────────────────────────────────────────────────────────────────────────────────
def day_table(day: str, D: Dict, need_bank: bool = True) -> pd.DataFrame:
    c, m, v = D["c"], MS, D["vix"] / 100 / math.sqrt(252 * DAY_SEC) * KV[D["L"]]
    lr = np.log(c)
    r = {"day": day, "m": m, "L": D["L"], "vix": D["vix"]}
    for w in WINDOWS:
        k = np.minimum(w, m)
        r[f"r{w}"] = (lr[m] - lr[m - k]) / (v * np.sqrt(60.0 * k))
    if need_bank:
        lb = np.log(D["b"])
        for w in (5, 15, 30):
            r[f"bn{w}"] = ((lb[m] - lb[m - w]) - 1.2 * (lr[m] - lr[m - w])) / (v * math.sqrt(60 * w))
    s2 = np.concatenate([[0.0], np.cumsum(np.diff(lr) ** 2)])              # NaN after a missing minute: no trade there
    for w in (5, 15, 60):
        k = np.minimum(w, m)
        r[f"sp{w}"] = np.sqrt((s2[m] - s2[m - k]) / (60.0 * k)) / v
    unit = v * math.sqrt(1200)
    r["to_high"], r["to_low"] = np.log(D["h"][m] / c[m]) / unit, np.log(c[m] / D["l"][m]) / unit
    ex = D["L"] == 0
    for h in HOLDS:
        for cp, n in ((1, "ce"), (-1, "pe")):
            r[f"{n}{h}"] = nets(D, m, h, cp, SLIP[ex])[0]
            r[f"{n}{h}s"] = nets(D, m, h, cp, STRESS[ex])[0]
    for cp, n in ((1, "ce"), (-1, "pe")):
        r[f"{n}lim"], r[f"{n}limx"] = nets(D, m, 20, cp, SLIP[ex], LOSS_RS)
        r[f"{n}lims"], _ = nets(D, m, 20, cp, STRESS[ex], LOSS_RS)
    return pd.DataFrame(r)


def table(part: str) -> pd.DataFrame:
    p = OUT / f"table_{part}.pkl"
    if p.exists():
        return pd.read_pickle(p)
    T = pd.concat([day_table(d, D) for d, D in load(part).items()], ignore_index=True).dropna().reset_index(drop=True)
    OUT.mkdir(parents=True, exist_ok=True)
    T.to_pickle(p)
    return T


# ─── playing a rule: side = +1 call, -1 put, 0 no trade ─────────────────────────────────────────────────────────
def play(T: pd.DataFrame, side: np.ndarray, key: str) -> pd.DataFrame:
    """key = '10', '20' (time exit) or 'lim' (20 min with the loss limit)."""
    i = np.flatnonzero(side)
    day, m, s = T["day"].to_numpy(), T["m"].to_numpy(), side[i]
    col = lambda a: T[a].to_numpy()[i]
    own = np.where(s > 0, col(f"ce{key}"), col(f"pe{key}"))
    oth = np.where(s > 0, col(f"pe{key}"), col(f"ce{key}"))
    st = np.where(s > 0, col(f"ce{key}s"), col(f"pe{key}s"))
    x = np.where(s > 0, col("celimx"), col("pelimx")) if key == "lim" else m[i] + int(key)
    keep, cur, free, n = [], None, 0, 0
    for j, a in enumerate(i):
        if day[a] != cur:
            cur, free, n = day[a], 0, 0
        if n < MAX_DAY and m[a] >= free:
            keep.append(j)
            n, free = n + 1, x[j]
    k = np.array(keep, int)
    return pd.DataFrame({"day": day[i][k], "m": m[i][k], "side": s[k], "rs": own[k], "other": oth[k], "stress": st[k]})


def measure(P: pd.DataFrame) -> Dict:
    if not len(P):
        return {"n": 0, "mean": 0.0, "total": 0.0, "less5": 0.0, "years": {}, "stress": 0.0, "random": 0.0, "win": 0.0}
    by = P.groupby("day")["rs"].sum()
    return {"n": int(len(P)), "mean": float(P["rs"].mean()), "win": float((P["rs"] > 0).mean()), "total": float(P["rs"].sum()),
            "less5": float(P["rs"].sum() - by.nlargest(5).clip(lower=0).sum()), "stress": float(P["stress"].mean()),
            "random": float((P["rs"] + P["other"]).mean() / 2), "worst": float(P["rs"].min()),
            "years": {y: [int(len(g)), round(float(g.mean()), 1)] for y, g in P["rs"].groupby(P["day"].str[:4])}}


def luck_p(P: pd.DataFrame, flips: int = 20000) -> float:
    g = P.groupby("day")[["rs", "other"]].sum().to_numpy()
    rng, hit = np.random.default_rng(7), 0
    for _ in range(flips // 1000):
        f = rng.random((1000, len(g))) < 0.5
        hit += int((np.where(f, g[:, 1], g[:, 0]).sum(axis=1) >= g[:, 0].sum() - 1e-9).sum())
    return (1 + hit) / (flips + 1)


def rule1_side(T: pd.DataFrame) -> np.ndarray:
    on = (T["vix"] >= VIX_MIN) & (T["r5"].abs() >= 1) & (T["sp15"] >= 1.3)
    return np.where(on, -np.sign(T["r5"]), 0).astype(int)


def grid_side(T: pd.DataFrame, v: Dict) -> np.ndarray:
    a = T[f"r{v['w']}"]
    on = (a.abs() >= v["size"]) & (T["sp15"] >= v["speed"])
    return np.where(on, np.sign(a) * (1 if v["how"] == "follow" else -1), 0).astype(int)


GRID = [dict(kind="G", how=h, w=w, size=s, speed=f, hold=x) for h in ("fade", "follow") for w in (5, 10, 15, 30)
        for s in (1.0, 1.5, 2.0) for f in (0.0, 1.3) for x in HOLDS]


# ─── learning versions ──────────────────────────────────────────────────────────────────────────────────────────
def mirror(X: pd.DataFrame) -> pd.DataFrame:
    Y = X.copy()
    Y[SIGNED] = -X[SIGNED]
    Y["to_high"], Y["to_low"] = X["to_low"], X["to_high"]
    return Y


def expand(X: pd.DataFrame) -> np.ndarray:
    """Ridge inputs: capped inputs, plus every signed input times speed."""
    S = X[SIGNED].clip(-3, 3).assign(pos=(X["to_low"] - X["to_high"]).clip(-4, 4))
    sp = X["sp15"].clip(0.3, 2.5).to_numpy()[:, None]
    return np.hstack([S.to_numpy(), S.to_numpy() * (sp - 1), X[EVEN].clip(upper=pd.Series({"vix": 40, "sp5": 3, "sp15": 3,
                      "sp60": 3, "m": 400, "L": 4}), axis=1).to_numpy(float)])


def fit(T: pd.DataFrame, kind: str, hold: int):
    S = T[T["m"] % 3 == 0]
    X = pd.concat([S[FEATS], mirror(S[FEATS])], ignore_index=True)
    y = np.clip(np.concatenate([S[f"ce{hold}"], S[f"pe{hold}"]]), -3000, 3000)
    if kind == "R":
        Z = expand(X)
        mu, sd = Z.mean(axis=0), Z.std(axis=0)
        Z = (Z - mu) / sd
        w = np.linalg.solve(Z.T @ Z + 0.01 * len(Z) * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
        return lambda A: y.mean() + ((expand(A) - mu) / sd) @ w
    import lightgbm as lgb
    b = lgb.train(dict(objective="regression", num_leaves=15, learning_rate=0.03, min_data_in_leaf=3000, lambda_l2=10.0,
                       feature_fraction=0.7, bagging_fraction=0.7, bagging_freq=1, seed=7, deterministic=True,
                       force_row_wise=True, num_threads=3, verbose=-1), lgb.Dataset(X, y), 300)
    return lambda A: b.predict(A[FEATS], num_threads=3)


def model_side(f, T: pd.DataFrame) -> np.ndarray:
    c, p = f(T[FEATS]), f(mirror(T[FEATS]))
    return np.where(np.maximum(c, p) < MIN_PRED, 0, np.where(c >= p, 1, -1)).astype(int)


def walk(T: pd.DataFrame, kind: str, hold: int) -> pd.DataFrame:
    y, parts = T["day"].str[:4], []
    for t in ("2018", "2019", "2020", "2021"):
        now = T[y == t].reset_index(drop=True)
        parts.append(play(now, model_side(fit(T[y < t], kind, hold), now), str(hold)))
    return pd.concat(parts, ignore_index=True)


# ─── choice and verdict ─────────────────────────────────────────────────────────────────────────────────────────
def eligible(a: Dict) -> bool:
    return (a["n"] >= 150 and a["mean"] >= 100 and sum(v[1] > 0 for v in a["years"].values()) >= 3 and a["stress"] > 0
            and a["less5"] > 0)


def verdict(P: pd.DataFrame) -> Dict:
    a = measure(P)
    if a["n"] < 60:
        return {"verdict": "INCONCLUSIVE", **a}
    a["luck_p"] = luck_p(P)
    ok = (a["mean"] >= 100 and len(a["years"]) == 3 and all(v[1] > 0 for v in a["years"].values()) and a["stress"] > 0
          and a["less5"] > 0 and a["mean"] > a["random"] and a["luck_p"] <= 0.01)
    return {"verdict": "PASS" if ok else "FAIL", **a}


def show(name: str, a: Dict) -> None:
    print(f"{name:34s} n {a['n']:5d} mean {a['mean']:7.0f} win {a.get('win', 0):.2f} stress {a['stress']:7.0f} random "
          f"{a['random']:6.0f} less5 {a['less5']:9.0f} {a['years']}", flush=True)


# ─── commands ───────────────────────────────────────────────────────────────────────────────────────────────────
def parity() -> int:
    """Method check on the 123 already-used 2026 days: index-only signals and money against the real option result."""
    from ml_pipeline.research import move_reversal as mr, normal_day_fade as nd, zero_dte_scalp1 as r1
    R, v, cal, side, parts = pd.read_pickle(mr.OUT / "build_rows.pkl"), mr.vix_before(), nd.calendar()["days"], [], []
    for d in mr.build_days():
        c = r1.load_index(d)
        c[0] = c[1]
        L = 0 if d in r1.DAYS else sum(d < x <= mr.expiry_of(d) for x in cal)
        parts.append(day_table(d, {"c": c, "h": np.fmax.accumulate(c), "l": np.fmin.accumulate(c), "vix": v(d), "L": min(L, 4)},
                               need_bank=False))
    T = pd.concat(parts, ignore_index=True).dropna().reset_index(drop=True)
    P = play(T, rule1_side(T), "lim")
    Q = mr.simulate(R[R["day"].map(v) >= VIX_MIN], mr.fade_if(1.3), True)
    show("index-only rule 1, 2026 days", measure(P))
    print("real rule 1, same days: n", len(Q), "mean", round(Q["rs"].mean()))
    near = [any((q.day == p.day) and abs(q.m - p.m) <= 5 and (q.side == ("CE" if p.side > 0 else "PE")) for q in Q.itertuples())
            for p in P.itertuples()]
    print("index-only trades with a real trade within 5 min, same side:", sum(near), "of", len(P))
    return 0


def rule1() -> int:
    T = table("dev")
    P = play(T, rule1_side(T), "lim")
    show("RULE 1 on 2016-2021", measure(P))
    print("luck p", round(luck_p(P), 4))
    return 0


def _dev(cands) -> int:
    T = table("dev")
    E, out = T[T["day"] >= "2018"].reset_index(drop=True), []
    for v in cands:
        P = play(E, grid_side(E, v), str(v["hold"])) if v["kind"] == "G" else walk(T, v["kind"], v["hold"])
        a = measure(P)
        out.append({"version": v, **a, "eligible": eligible(a)})
        if v["kind"] != "G":
            show(json.dumps(v), a)
    k = "_".join(sorted({v["kind"] + ("" if v["kind"] == "G" else str(v["hold"])) for v in cands}))
    (OUT / f"dev_{k}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    if cands[0]["kind"] == "G":
        for r in sorted(out, key=lambda r: -r["mean"])[:12]:
            show(" ".join(str(x) for x in list(r["version"].values())[1:]), r)
        print("eligible", sum(r["eligible"] for r in out), "| mean > 0:", sum(r["mean"] > 0 for r in out), "of", len(out))
    return 0


def choose() -> int:
    if FROZEN.exists():
        print("Refused: already frozen.")
        return 3
    rs = [r for p in sorted(OUT.glob("dev_*.json")) for r in json.loads(p.read_text(encoding="utf-8"))]
    assert len(rs) == 100, len(rs)
    good = [r for r in rs if r["eligible"]]
    win = max(good, key=lambda r: r["less5"]) if good else None
    FROZEN.write_text(json.dumps({"chosen_at": datetime.now().isoformat(timespec="seconds"), "versions": 100,
                                  "eligible": len(good), "winner": win}, indent=1), encoding="utf-8")
    print("eligible", len(good), "winner", win)
    return 0


def final() -> int:
    if (OUT / "final_report.json").exists():
        print("Refused: the final test was already run.")
        return 3
    win = json.loads(FROZEN.read_text(encoding="utf-8"))["winner"]
    T, rep = table("final"), {}
    P = play(T, rule1_side(T), "lim")
    rep["RULE1"] = {**measure(P), "luck_p": luck_p(P)}
    P.to_csv(OUT / "final_rule1.csv", index=False)
    if win:
        v = win["version"]
        side = grid_side(T, v) if v["kind"] == "G" else model_side(fit(table("dev"), v["kind"], v["hold"]), T)
        P = play(T, side, str(v["hold"]))
        P.to_csv(OUT / "final_new.csv", index=False)
        rep["NEW"] = {"version": v, **verdict(P)}
    (OUT / "final_report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep, indent=1))
    return 0


def main(argv) -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    c = argv[1] if len(argv) > 1 else ""
    if c == "model" and len(argv) == 4:
        return _dev([dict(kind=argv[2], hold=int(argv[3]))])
    f = {"parity": parity, "rule1": rule1, "grid": lambda: _dev(GRID), "choose": choose, "final": final}.get(c)
    if f is None:
        print(__doc__)
        return 1
    return f()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
