"""
Part AB — opening-half-hour direction (E3), Stage 1: development on history. Pre-registered in docs/SCALP_RESEARCH.md
Part AB (7 Dec 2026, 46206dc), committed BEFORE this code; every number below is fixed by that text.

Question: in 09:20-09:45, can GAP, MOVE or FLOW (or a small logistic model on all three) tell the side of the next clean
40-point index move often enough to pay? Part Z measured the opening break-even: 68 % right on clean moves.

Reads (read-only):
  data/breeze_1s/<day>/_plan.json and the CE/PE 1-second files of the opening ATM strike (no other file is opened);
  db/custom.db — NIFTY ONE_MINUTE bars 09:15-09:48 and NIFTY FIVE_MINUTE bars (previous close).
Writes: ml_pipeline/models/opening_direction/opening_direction_report.json, once.
No signal, no order. Nothing imports this module (ML server, recorder, Breeze downloader, UI, ATC, Parts X/Z/AA).

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.opening_direction run       # Stage 1 runs once: refuses if the report already exists
  python -m ml_pipeline.opening_direction status
"""
import json
import logging
import math
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .config import DB_PATH, MODELS_DIR, PROJECT_ROOT

logger = logging.getLogger("OpeningDirection")

BREEZE_DIR = PROJECT_ROOT / "data" / "breeze_1s"
REPORT_DIR = MODELS_DIR / "opening_direction"
REPORT = REPORT_DIR / "opening_direction_report.json"
VERSION = 1                                         # Part AB Stage 1 as committed in 46206dc

FIRST_DAY, LAST_DAY = "2026-05-14", "2026-12-04"
OPEN_BARS = 34                                      # one-minute bars 09:15 .. 09:48
FIRST_DECISION_BAR, LAST_DECISION_BAR = 4, 28       # bars 09:19 .. 09:43 -> decisions 09:20:00 .. 09:44:00
HORIZON_BARS = 5                                    # 300 s
UP_PTS, STOP_PTS = 40.0, 15.0
STRIKE_STEP = 50
BREAKEVEN = 0.68                                    # Part Z, 09:20-09:45: accuracy needed on clean moves
N_BOOT, SEED = 2000, 7
LOGIT_C = 1.0
MEASURES = ("gap", "move", "flow")
CANDIDATES = ("GAP_FOLLOW", "GAP_FADE", "MOVE_FOLLOW", "MOVE_FADE", "FLOW_FOLLOW", "FLOW_FADE", "LOGIT3")
CLASSES = ("clean_up", "clean_down", "two_sided", "none")
NEVER = 10 ** 9


# ─── loading (read-only) ────────────────────────────────────────────────────────────────────────────────────────
def load_minutes(con) -> Dict[str, pd.DataFrame]:
    m = pd.read_sql("SELECT timestamp, open, high, low, close FROM candles WHERE symbol = 'NIFTY' "
                    "AND timeframe = 'ONE_MINUTE' AND substr(timestamp, 12, 5) BETWEEN '09:15' AND '09:48' "
                    "ORDER BY timestamp", con)
    if m.empty:
        return {}
    m["timestamp"] = m["timestamp"].astype(str)
    m["day"] = m["timestamp"].str[:10]
    return {d: g[["timestamp", "open", "high", "low", "close"]].reset_index(drop=True)
            for d, g in m.groupby("day", sort=True)}


def load_prev_close(con) -> Dict[str, float]:
    """Session -> the previous session's last five-minute close."""
    f = pd.read_sql("SELECT timestamp, close FROM candles WHERE symbol = 'NIFTY' AND timeframe = 'FIVE_MINUTE' "
                    "ORDER BY timestamp", con)
    if f.empty:
        return {}
    f["day"] = f["timestamp"].astype(str).str[:10]
    last = f.groupby("day", sort=True)["close"].last()
    days = list(last.index)
    return {days[i]: float(last.iloc[i - 1]) for i in range(1, len(days))}


def full_open(bars: Optional[pd.DataFrame]) -> bool:
    return (bars is not None and len(bars) == OPEN_BARS and bars["timestamp"].iloc[0][11:16] == "09:15"
            and bars["timestamp"].iloc[-1][11:16] == "09:48")


def breeze_days(breeze_dir: Path) -> List[str]:
    """Complete Breeze day folders inside the Stage 1 range."""
    if not Path(breeze_dir).exists():
        return []
    return sorted(d for d in os.listdir(breeze_dir)
                  if len(d) == 10 and d[4] == "-" and d[7] == "-" and FIRST_DAY <= d <= LAST_DAY
                  and (Path(breeze_dir) / d / "_complete").exists())


def expiry_flags(breeze_dir: Path, days: List[str]) -> Dict[str, bool]:
    """A session is a weekly expiry day when the previous Breeze folder's weekly expires on it, or when its own folder
    holds a weekly 7 or more days away (Breeze keeps the next weekly on expiry days). Descriptive split only."""
    root = Path(breeze_dir)
    folders = sorted(d for d in os.listdir(root) if len(d) == 10 and d[4] == "-" and d[7] == "-"
                     and (root / d / "_plan.json").exists()) if root.exists() else []
    plans = {d: str(json.loads((root / d / "_plan.json").read_text(encoding="utf-8"))["expiry"]) for d in folders}
    out = {}
    for d in days:
        if d not in plans:
            out[d] = False
            continue
        i = folders.index(d)
        out[d] = bool((i > 0 and plans[folders[i - 1]] == d) or (pd.Timestamp(plans[d]) - pd.Timestamp(d)).days >= 7)
    return out


def opening_strike(px: float) -> float:
    """Nearest multiple of 50; an exact tie goes to the lower strike."""
    return float(STRIKE_STEP * math.floor(px / STRIKE_STEP + 0.5 - 1e-9))


def tick_signs(px: np.ndarray) -> np.ndarray:
    """Up = +1, down = -1, unchanged = the previous sign; 0 before the first change."""
    px = np.asarray(px, float)
    s = np.zeros(len(px))
    last = 0.0
    for i in range(1, len(px)):
        if px[i] > px[i - 1]:
            last = 1.0
        elif px[i] < px[i - 1]:
            last = -1.0
        s[i] = last
    return s


def read_leg(path: Path, day: str) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Seconds after 09:15:00, tick-signed volume and volume, 09:15:00-09:45:00, from a Breeze 1-second file."""
    x = pd.read_csv(path, usecols=["datetime", "close", "volume"])
    x["datetime"] = x["datetime"].astype(str)
    x = x[(x["datetime"] >= f"{day} 09:15:00") & (x["datetime"] < f"{day} 09:45:00")].sort_values("datetime")
    sec = ((pd.to_datetime(x["datetime"]) - pd.Timestamp(f"{day} 09:15:00")).dt.total_seconds()).to_numpy(int)
    vol = x["volume"].to_numpy(float)
    return sec, tick_signs(x["close"].to_numpy(float)) * vol, vol


def flow_share(sec: np.ndarray, signed: np.ndarray, vol: np.ndarray, at: np.ndarray) -> np.ndarray:
    """(buy - sell) / total volume over the seconds before each decision second in `at`; NaN without volume."""
    at = np.asarray(at)
    out = np.full(len(at), np.nan)
    if len(sec) == 0:
        return out
    cs, cv = np.cumsum(signed), np.cumsum(vol)
    last = np.searchsorted(sec, at, side="left") - 1
    ok = last >= 0
    tot = np.where(ok, cv[np.maximum(last, 0)], 0.0)
    good = ok & (tot > 0)
    out[good] = cs[last[good]] / tot[good]
    return out


# ─── label and session rows ─────────────────────────────────────────────────────────────────────────────────────
def minute_label(high: np.ndarray, low: np.ndarray, R: float) -> str:
    """Changli label on one-minute bars: a bar that holds both the target and the stop is not clean."""
    high, low = np.asarray(high, float), np.asarray(low, float)

    def first(mask):
        idx = np.flatnonzero(mask)
        return int(idx[0]) if idx.size else NEVER

    if first(high >= R + UP_PTS) < first(low <= R - STOP_PTS):
        return "clean_up"
    if first(low <= R - UP_PTS) < first(high >= R + STOP_PTS):
        return "clean_down"
    if (high >= R + UP_PTS).any() or (low <= R - UP_PTS).any():
        return "two_sided"
    return "none"


def build_session(day: str, bars: pd.DataFrame, prev_close: float, ce: Tuple, pe: Tuple) -> pd.DataFrame:
    o, h = bars["open"].to_numpy(float), bars["high"].to_numpy(float)
    lo, c = bars["low"].to_numpy(float), bars["close"].to_numpy(float)
    gap = math.log(o[0] / prev_close) if prev_close > 0 and o[0] > 0 else np.nan
    b = np.arange(FIRST_DECISION_BAR, LAST_DECISION_BAR + 1)
    at = (b + 1) * 60                                                # decision second after 09:15:00
    flow = flow_share(*ce, at) - flow_share(*pe, at)
    rows = []
    for j, bi in enumerate(b):
        m = 9 * 60 + 15 + int(bi) + 1
        nxt = slice(bi + 1, bi + 1 + HORIZON_BARS)
        rows.append({"day": day, "bar": int(bi), "time": f"{m // 60:02d}:{m % 60:02d}",
                     "cls": minute_label(h[nxt], lo[nxt], c[bi]),
                     "gap": gap, "move": math.log(c[bi] / o[0]), "flow": float(flow[j])})
    return pd.DataFrame(rows)


def episodes(rows: pd.DataFrame) -> pd.DataFrame:
    """First decision of each run of consecutive decisions with the same clean class; truth +1 up, -1 down."""
    out = []
    for _, g in rows.groupby("day", sort=True):
        prev = None
        for r in g.sort_values("bar").to_dict("records"):
            cls = r["cls"] if r["cls"] in ("clean_up", "clean_down") else None
            if cls is not None and cls != prev:
                out.append(r)
            prev = cls
    E = pd.DataFrame(out, columns=list(rows.columns))
    E["truth"] = np.where(E["cls"] == "clean_up", 1, -1) if len(E) else pd.Series(dtype=int)
    return E.reset_index(drop=True)


# ─── candidates ─────────────────────────────────────────────────────────────────────────────────────────────────
def rule_side(E: pd.DataFrame, name: str) -> np.ndarray:
    """Sign rules: +1 = CE, -1 = PE, 0 = no side (a measure exactly 0 or missing)."""
    col = {"GAP": "gap", "MOVE": "move", "FLOW": "flow"}[name.split("_")[0]]
    s = np.sign(np.nan_to_num(E[col].to_numpy(float), nan=0.0))
    return s if name.endswith("_FOLLOW") else -s


def _fit(X: np.ndarray, y: np.ndarray):
    from sklearn.linear_model import LogisticRegression
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd = np.where(sd > 0, sd, 1.0)
    model = LogisticRegression(C=LOGIT_C, max_iter=1000).fit((X - mu) / sd, y)
    return model, mu, sd


def logit_loso(E: pd.DataFrame) -> np.ndarray:
    """LOGIT3, leave one session out: fitted on the other sessions' clean-episode first decisions."""
    side = np.zeros(len(E))
    if not len(E):
        return side
    X = E[list(MEASURES)].to_numpy(float)
    y = (E["truth"].to_numpy() == 1).astype(int)
    ok = np.isfinite(X).all(axis=1)
    days = E["day"].to_numpy()
    for d in np.unique(days):
        test, train = (days == d) & ok, (days != d) & ok
        if not test.any() or not train.any():
            continue
        if len(np.unique(y[train])) < 2:
            side[test] = 1.0 if y[train][0] == 1 else -1.0
            continue
        model, mu, sd = _fit(X[train], y[train])
        p = model.predict_proba((X[test] - mu) / sd)[:, 1]
        side[test] = np.where(p >= 0.5, 1.0, -1.0)
    return side


def logit_full_fit(E: pd.DataFrame) -> Dict:
    """Coefficients on all sessions (reported only; Stage 1 scores the leave-one-session-out predictions)."""
    if not len(E):
        return {}
    X = E[list(MEASURES)].to_numpy(float)
    y = (E["truth"].to_numpy() == 1).astype(int)
    ok = np.isfinite(X).all(axis=1)
    if ok.sum() < 2 or len(np.unique(y[ok])) < 2:
        return {}
    model, mu, sd = _fit(X[ok], y[ok])
    return {"intercept": float(model.intercept_[0]),
            "coef_standardised": {m: float(v) for m, v in zip(MEASURES, model.coef_[0])},
            "mean": {m: float(v) for m, v in zip(MEASURES, mu)}, "sd": {m: float(v) for m, v in zip(MEASURES, sd)},
            "episodes": int(ok.sum())}


# ─── scoring ────────────────────────────────────────────────────────────────────────────────────────────────────
def score(E: pd.DataFrame, side: np.ndarray, days: List[str], boot: np.ndarray) -> Dict:
    """Episode accuracy, a whole-session bootstrap interval and the two halves (older / newer by date)."""
    correct = (np.asarray(side) == E["truth"].to_numpy()).astype(float) if len(E) else np.array([])
    per = (pd.DataFrame({"day": E["day"].to_numpy() if len(E) else [], "c": correct})
           .groupby("day")["c"].agg(["sum", "count"]).reindex(days, fill_value=0))
    s, n = per["sum"].to_numpy(float), per["count"].to_numpy(float)

    def acc(a, b):
        return float(a.sum() / b.sum()) if b.sum() > 0 else np.nan

    res = {"accuracy": acc(s, n), "episodes": int(n.sum()), "no_side": int((np.asarray(side) == 0).sum()),
           "ci95": [np.nan, np.nan], "older": np.nan, "newer": np.nan}
    if n.sum() > 0 and len(boot):
        bs = s[boot].sum(axis=1) / np.maximum(n[boot].sum(axis=1), 1)
        res["ci95"] = [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]
    half = len(days) // 2
    res["older"], res["newer"] = acc(s[:half], n[:half]), acc(s[half:], n[half:])
    return res


def go_no_go(cands: Dict[str, Dict], base: Dict[str, Dict]) -> Dict:
    """The fixed Stage 1 rule: the best candidate must reach 0.68, a lower bound above 0.50, both halves above 0.50
    and beat both constant sides."""
    def key(k):
        a = cands[k]["accuracy"]
        return (a if np.isfinite(a) else -1.0, -CANDIDATES.index(k))

    best = max(CANDIDATES, key=key)
    t = cands[best]
    const = max(base["ALWAYS_CE"]["accuracy"], base["ALWAYS_PE"]["accuracy"])
    fin = lambda v: v is not None and np.isfinite(v)                    # noqa: E731
    c = {"accuracy_at_least_0.68": bool(fin(t["accuracy"]) and t["accuracy"] >= BREAKEVEN),
         "lower_bound_above_0.50": bool(fin(t["ci95"][0]) and t["ci95"][0] > 0.5),
         "both_halves_above_0.50": bool(fin(t["older"]) and fin(t["newer"]) and t["older"] > 0.5
                                        and t["newer"] > 0.5),
         "above_both_constant_sides": bool(fin(t["accuracy"]) and fin(const) and t["accuracy"] > const)}
    go = all(c.values())
    return {"selected": best, **c, "stage2_opens": go,
            "verdict": (f"Stage 2 opens for {best}: freeze it in a Stage 2 commit before any verdict session is scored"
                        if go else "Part AB (E3) closes at Stage 1: no futures-free opening-direction rule worth a "
                                   "verdict")}


# ─── the analysis ───────────────────────────────────────────────────────────────────────────────────────────────
def session_rows(con, breeze_dir: Path) -> Tuple[pd.DataFrame, List[str], List[Dict], int]:
    minutes, prev = load_minutes(con), load_prev_close(con)
    listed = breeze_days(breeze_dir)
    flags = expiry_flags(breeze_dir, listed)
    tables, used, skipped = [], [], []
    for d in listed:
        bars = minutes.get(d)
        if not full_open(bars):
            skipped.append({"day": d, "reason": "one-minute bars 09:15-09:48 incomplete"})
            continue
        if d not in prev:
            skipped.append({"day": d, "reason": "no previous close"})
            continue
        plan = json.loads((Path(breeze_dir) / d / "_plan.json").read_text(encoding="utf-8"))
        expiry = str(plan["expiry"])
        k0 = opening_strike(float(bars["open"].iloc[0]))
        paths = [Path(breeze_dir) / d / f"{side}_{int(k0)}_{expiry}.csv.gz" for side in ("CE", "PE")]
        if not all(p.exists() for p in paths):
            skipped.append({"day": d, "reason": f"opening ATM {int(k0)} CE/PE file missing"})
            continue
        T = build_session(d, bars, prev[d], read_leg(paths[0], d), read_leg(paths[1], d))
        T["expiry_day"] = flags.get(d, False)
        T["strike"] = k0
        tables.append(T)
        used.append(d)
    cols = ["day", "bar", "time", "cls", "gap", "move", "flow", "expiry_day", "strike"]
    rows = pd.concat(tables, ignore_index=True) if tables else pd.DataFrame(columns=cols)
    return rows, used, skipped, len(listed)


def analyse(con, breeze_dir: Path = BREEZE_DIR, n_boot: int = N_BOOT) -> Dict:
    rows, days, skipped, listed = session_rows(con, breeze_dir)
    E = episodes(rows)
    boot = (np.random.default_rng(SEED).integers(0, len(days), size=(n_boot, len(days)))
            if days else np.zeros((0, 0), int))
    sides = {k: rule_side(E, k) for k in CANDIDATES[:-1]} if len(E) else {k: np.array([]) for k in CANDIDATES[:-1]}
    sides["LOGIT3"] = logit_loso(E)
    cands = {k: score(E, v, days, boot) for k, v in sides.items()}
    ones = np.ones(len(E))
    base = {"ALWAYS_CE": score(E, ones, days, boot), "ALWAYS_PE": score(E, -ones, days, boot)}
    exp_days = sorted(set(rows.loc[rows["expiry_day"].astype(bool), "day"])) if len(rows) else []
    by_expiry = {}
    for label, keep in (("expiry_days", exp_days), ("other_days", [d for d in days if d not in set(exp_days)])):
        m = E["day"].isin(keep).to_numpy() if len(E) else np.array([], bool)
        sub = E[m].reset_index(drop=True)
        by_expiry[label] = {"sessions": len(keep),
                            **{k: score(sub, v[m], keep, np.zeros((0, 0), int))["accuracy"] for k, v in sides.items()}}
    n = len(rows)
    shares = {c: float((rows["cls"] == c).mean()) if n else np.nan for c in CLASSES}
    per_session = (E.groupby("day")["truth"].agg(up=lambda t: int((t == 1).sum()), down=lambda t: int((t == -1).sum()))
                   .reindex(days, fill_value=0) if len(E) else pd.DataFrame(0, index=days, columns=["up", "down"]))
    sess_info = (rows.groupby("day").agg(gap=("gap", "first"), strike=("strike", "first"),
                                         expiry_day=("expiry_day", "first")) if n else pd.DataFrame())
    per = []
    for d in days:
        per.append({"day": d, "gap": sess_info.at[d, "gap"], "strike": sess_info.at[d, "strike"],
                    "expiry_day": bool(sess_info.at[d, "expiry_day"]),
                    "clean_up_episodes": int(per_session.at[d, "up"]),
                    "clean_down_episodes": int(per_session.at[d, "down"])})
    corr = rows[list(MEASURES)].astype(float).corr(method="spearman") if n else pd.DataFrame()
    ep = E[["day", "time", "cls", "gap", "move", "flow"]].copy() if len(E) else pd.DataFrame()
    for k, v in sides.items():
        if len(E):
            ep[k] = v.astype(int)
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "protocol": "docs/SCALP_RESEARCH.md Part AB (46206dc) — Stage 1, development on history; no signal, no order",
        "version": VERSION,
        "sessions": {"listed_complete_breeze_days": listed, "used": len(days),
                     "first": days[0] if days else None, "last": days[-1] if days else None,
                     "expiry_days": len(exp_days), "skipped": skipped},
        "decisions": n,
        "flow_missing_decisions": int(rows["flow"].isna().sum()) if n else 0,
        "class_shares": shares,
        "clean_episodes": {"total": int(len(E)), "up": int((E["truth"] == 1).sum()) if len(E) else 0,
                           "down": int((E["truth"] == -1).sum()) if len(E) else 0,
                           "per_session_mean": float(len(E) / len(days)) if days else np.nan,
                           "sessions_without": int(sum(1 for p in per if p["clean_up_episodes"] +
                                                       p["clean_down_episodes"] == 0))},
        "spearman": {a: {b: float(corr.at[a, b]) for b in MEASURES} for a in MEASURES} if n else {},
        "candidates": cands,
        "baselines": base,
        "by_expiry": by_expiry,
        "logit_full_fit": logit_full_fit(E),
        "go_no_go": go_no_go(cands, base),
        "rules": ["Stage 1 only chooses a rule; it is not a verdict and nothing here becomes a signal",
                  "Stage 2 (only if opened) freezes the rule first and judges it on 40 recorder sessions recorded "
                  "after that commit, with the 1-second label and the executable net"],
        "per_session": per,
        "episodes": ep.to_dict("records") if len(E) else [],
    }


# ─── run / report ───────────────────────────────────────────────────────────────────────────────────────────────
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return round(float(o), 6) if np.isfinite(o) else None
    if o is None or (not isinstance(o, str) and pd.isna(o)):
        return None
    return o


def run(report: Path = REPORT, db: Path = DB_PATH, breeze_dir: Path = BREEZE_DIR, n_boot: int = N_BOOT) -> Dict:
    if report.exists():
        raise FileExistsError(f"{report} exists: Part AB Stage 1 runs once")
    con = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        rep = analyse(con, breeze_dir, n_boot)
    finally:
        con.close()
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(_clean(rep), indent=1), encoding="utf-8")
    return rep


def _f(v, fmt="{:.3f}") -> str:
    return "n/a" if v is None or (isinstance(v, float) and not np.isfinite(v)) else fmt.format(v)


def print_summary(rep: Dict) -> None:
    rep = _clean(rep)
    s, e = rep["sessions"], rep["clean_episodes"]
    print(f"Opening direction (Part AB, Stage 1), {rep['generated_at']} — {s['used']} sessions {s['first']} .. "
          f"{s['last']} ({s['expiry_days']} expiry days); {rep['decisions']} decisions")
    print("Classes: " + "  ".join(f"{k} {_f(v)}" for k, v in rep["class_shares"].items()))
    print(f"Clean episodes: {e['total']} (up {e['up']}, down {e['down']}; {_f(e['per_session_mean'], '{:.2f}')} a "
          f"session)")
    print("\nEpisode accuracy [95 % session interval]  older / newer half")
    for k, t in {**rep["candidates"], **rep["baselines"]}.items():
        print(f"  {k:<12} {_f(t['accuracy'])} [{_f(t['ci95'][0])}, {_f(t['ci95'][1])}]  "
              f"{_f(t['older'])} / {_f(t['newer'])}  no side {t['no_side']}")
    g = rep["go_no_go"]
    print(f"\nSelected: {g['selected']}; " + "; ".join(f"{k} {v}" for k, v in g.items()
                                                    if k not in ("selected", "verdict", "stage2_opens")))
    print(f"Verdict: {g['verdict']}")


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "run":
        if _market_hours(datetime.now()):
            print("Refused: run Part AB after 15:45 on weekdays.")
            return 2
        if REPORT.exists():
            print(f"Refused: {REPORT} exists — Part AB Stage 1 runs once.")
            return 2
        print_summary(run(REPORT))
        return 0
    if cmd == "status":
        if not REPORT.exists():
            print("No Part AB report yet. Run after 15:45: python -m ml_pipeline.opening_direction run")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
