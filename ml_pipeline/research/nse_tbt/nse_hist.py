"""Parser + data-validation proof of concept for NSE Historical Order & Trade data, F&O segment.

Layouts: NSE "Historical Data Order and Trade Specification" v1.19 (Sep 2026), section 3.1.3 / 3.1.4 (FULL:
order 112 bytes, trade 124 bytes) and 2.1.3 / 2.1.4 (TRIM: order 91, trade 103). Each record ends with LF.
Time: jiffies, 65536 per second, counted from 1 Jan 1980 00:00 IST (Unix 315513000).

Research only. Reads files under data/nse_sample/ (or any path given); never touches trading models or
reserved data.  Run:  python -m ml_pipeline.research.nse_tbt.nse_hist [data/nse_sample/fo_sample/FAO]
"""
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

JIFFY = 65536
EPOCH_1980_IST = 315513000          # Unix seconds of 1 Jan 1980 00:00 IST (spec section 4)
IST = timezone(timedelta(hours=5, minutes=30))
HERE = Path(__file__).parent
OUT = HERE / "poc_report.json"

ORDER_FULL = [("rec", 2), ("seg", 4), ("ord", 16), ("jif", 14), ("bs", 1), ("act", 1), ("sym", 10), ("inst", 6),
              ("exp", 9), ("strike", 8), ("opt", 2), ("vdisc", 8), ("vorig", 8), ("price", 8), ("trig", 8),
              ("mkt", 1), ("onstop", 1), ("ioc", 1), ("spread", 1), ("algo", 1), ("client", 1), ("lpi", 1)]
TRADE_FULL = [("rec", 2), ("seg", 4), ("tno", 17), ("jif", 14), ("sym", 10), ("inst", 6), ("exp", 9),
              ("strike", 8), ("opt", 2), ("price", 8), ("qty", 8), ("bord", 16), ("balgo", 1), ("bcli", 1),
              ("sord", 16), ("salgo", 1), ("scli", 1)]
ORDER_TRIM = [("rec", 2), ("seg", 4), ("ord", 16), ("jif", 14), ("bs", 1), ("act", 1), ("sym", 10), ("inst", 6),
              ("exp", 9), ("strike", 8), ("opt", 2), ("vorig", 8), ("price", 8), ("spread", 1), ("lpi", 1)]
TRADE_TRIM = [("rec", 2), ("seg", 4), ("jif", 14), ("sym", 10), ("inst", 6), ("exp", 9), ("strike", 8),
              ("opt", 2), ("price", 8), ("qty", 8), ("bord", 16), ("sord", 16)]
LAYOUTS = {"order": {112: ORDER_FULL, 91: ORDER_TRIM}, "trade": {124: TRADE_FULL, 103: TRADE_TRIM}}
NUMERIC = {"ord", "jif", "strike", "vdisc", "vorig", "price", "trig", "tno", "qty", "bord", "sord"}
for _k, _v in LAYOUTS.items():
    for _n, _lay in _v.items():
        assert sum(w for _, w in _lay) == _n, (_k, _n)


def to_ist(jif):
    """Jiffies -> aware IST datetime (spec section 4 formula)."""
    return datetime.fromtimestamp(jif / JIFFY + EPOCH_1980_IST, tz=timezone.utc).astimezone(IST)


def read_fixed(path, kind):
    """Read a fixed-width order/trade file -> (dict of numpy columns, record length). Validates every line."""
    raw = Path(path).read_bytes()
    if not raw.strip():
        lay = max(LAYOUTS[kind].items())[1]                 # empty file: empty FULL-layout columns
        return {n: np.array([], dtype=np.int64 if n in NUMERIC else "<U1") for n, _ in lay}, max(LAYOUTS[kind])
    nl = raw.find(b"\n")
    rl = nl if nl > 0 and raw[nl - 1:nl] != b"\r" else nl - 1
    lay = LAYOUTS[kind].get(rl)
    if lay is None:
        raise ValueError(f"{path}: record length {rl} not in spec for {kind}")
    step = nl + 1
    if len(raw) % step:
        raise ValueError(f"{path}: size {len(raw)} is not a multiple of {step}; ragged records")
    arr = np.frombuffer(raw, dtype=[(n, f"S{w}") for n, w in lay] + [("eol", f"S{step - rl}")])
    if not (arr["eol"] == raw[rl:step]).all():
        raise ValueError(f"{path}: line terminators misaligned")
    cols = {}
    for n, _ in lay:
        c = arr[n]
        cols[n] = c.astype(np.int64) if n in NUMERIC else np.char.decode(c, "ascii")
    return cols, rl


def contract_keys(c):
    if len(c["sym"]) == 0:
        return np.array([], dtype="<U1")
    return np.char.add(np.char.add(np.char.add(np.char.add(np.char.replace(c["sym"], "b", ""), "|"),
                                               c["inst"]), np.char.add("|", c["exp"])),
                       np.char.add(np.char.add("|", c["strike"].astype(str)), np.char.add("|", c["opt"])))


def field_checks(O, T):
    """Valid-range checks from the spec; returns {check: number of violating rows}."""
    v = {
        "order_rec_ind": int((~np.isin(O["rec"], ["RM", "PO"])).sum()),
        "order_segment": int((O["seg"] != "FAOb").sum()),
        "order_bs": int((~np.isin(O["bs"], ["B", "S"])).sum()),
        "order_activity": int((~np.isin(O["act"], ["1", "3", "4"])).sum()),
        "order_instrument": int((~np.isin(O["inst"], ["FUTIDX", "OPTIDX", "FUTSTK", "OPTSTK"])).sum()),
        "order_opt_type": int((~np.isin(O["opt"], ["CA", "PA", "CE", "PE", "FF"])).sum()),
        "order_qty_nonpositive": int((O["vorig"] <= 0).sum()),
        "order_price_negative": int((O["price"] < 0).sum()),
        "trade_rec_ind": int((~np.isin(T["rec"], ["RM", "PO"])).sum()),
        "trade_segment": int((T["seg"] != "FAOb").sum()),
        "trade_price_nonpositive": int((T["price"] <= 0).sum()),
        "trade_qty_nonpositive": int((T["qty"] <= 0).sum()),
        "trade_same_order_both_sides": int((T["bord"] == T["sord"]).sum()),
    }
    for f, ok in (("mkt", "YN"), ("onstop", "YN"), ("ioc", "YN"), ("algo", "0123"), ("client", "123")):
        if f in O:
            v[f"order_flag_{f}"] = int((~np.isin(O[f], list(ok))).sum())
    for f, ok in (("balgo", "0123"), ("salgo", "0123"), ("bcli", "123"), ("scli", "123")):
        if f in T:
            v[f"trade_flag_{f}"] = int((~np.isin(T[f], list(ok))).sum())
    return v


def replay(O, T, ok, tk, t_end=None):
    """Merge order events and trades in time order; rebuild each contract's book; infer the aggressor.

    Book rules: entry adds the order (limit, non-stop) at its price/qty; modify sets the new price and total qty
    (remaining = new qty - filled so far); cancel removes it; a trade reduces both orders' remaining quantity.
    Aggressor: the side whose order's latest entry/modify happened later (it arrived and crossed the resting one).
    """
    spread = O["spread"] != "*"
    ev = [(int(O["jif"][i]), 0, i) for i in range(len(O["jif"])) if not spread[i]]
    ev += [(int(T["jif"][j]), 1, j) for j in range(len(T["jif"])) if t_end is None or T["jif"][j] <= t_end]
    st = Counter(spread_order_events_skipped=int(spread.sum()))
    ev.sort()
    live = {}                       # ord -> [key, side, price, total, filled, last_jif, mkt, stop]
    book = defaultdict(lambda: {"B": defaultdict(int), "S": defaultdict(int)})
    agg = Counter()
    agg_rule_agree = Counter()
    lag = []
    crossed_checks = Counter()
    last_jif_per_key = {}

    def rem(o):
        return max(o[3] - o[4], 0)

    def put(o, sign):
        if o[6] == "Y" or o[7] == "Y":
            return
        r = rem(o)
        if r > 0:
            lv = book[o[0]][o[1]]
            lv[o[2]] += sign * r
            if lv[o[2]] <= 0:
                del lv[o[2]]

    def check_cross(key):
        b, s = book[key]["B"], book[key]["S"]
        if b and s:
            crossed_checks["checked"] += 1
            if max(b) >= min(s):
                crossed_checks["crossed"] += 1
                if key in touched:
                    crossed_checks["crossed_in_contracts_with_linked_trades"] += 1
            if key in touched:
                crossed_checks["checked_in_contracts_with_linked_trades"] += 1

    pending = set()
    touched = set()
    prev_j = None
    for j, kind, i in ev:
        if prev_j is not None and j != prev_j:
            for key in pending:
                check_cross(key)
            pending.clear()
        prev_j = j
        if kind == 0:
            on, act, key = int(O["ord"][i]), O["act"][i], ok[i]
            if act == "1":
                if on in live:
                    st["entry_duplicate"] += 1
                    continue
                live[on] = [key, O["bs"][i], int(O["price"][i]), int(O["vorig"][i]), 0, j,
                            O["mkt"][i] if "mkt" in O else "N", O["onstop"][i] if "onstop" in O else "N"]
                put(live[on], +1)
                st["entry"] += 1
            elif act == "4":
                o = live.get(on)
                if o is None:
                    st["modify_unknown_order"] += 1
                    continue
                put(o, -1)
                o[2], o[3], o[5] = int(O["price"][i]), int(O["vorig"][i]), j
                if O["bs"][i] != o[1]:
                    st["modify_side_changed"] += 1
                if "mkt" in O:
                    o[6], o[7] = O["mkt"][i], O["onstop"][i]
                put(o, +1)
                st["modify"] += 1
            else:
                o = live.pop(on, None)
                if o is None:
                    st["cancel_unknown_order"] += 1
                    continue
                put(o, -1)
                st["cancel"] += 1
            pending.add(key)
        else:
            bo, so, q, key = int(T["bord"][i]), int(T["sord"][i]), int(T["qty"][i]), tk[i]
            ob, os_ = live.get(bo), live.get(so)
            st["trade"] += 1
            if ob is None or os_ is None:
                st["trade_order_missing"] += 1
            for o, side in ((ob, "B"), (os_, "S")):
                if o is None:
                    continue
                if o[0] != key:
                    st["trade_contract_mismatch"] += 1
                if o[1] != side:
                    st["trade_side_mismatch"] += 1
                put(o, -1)
                o[4] += q
                if o[4] > o[3]:
                    st["overfill"] += 1
                put(o, +1)
            if ob is not None and os_ is not None:
                touched.add(key)
                if ob[5] > os_[5]:
                    a = "BUY"
                elif os_[5] > ob[5]:
                    a = "SELL"
                else:
                    a = "TIE"
                agg[a] += 1
                if a != "TIE":
                    agg_rule_agree["order_number_rule_agrees" if (bo > so) == (a == "BUY") else "order_number_rule_disagrees"] += 1
                    lag.append((j - max(ob[5], os_[5])) / JIFFY)
                for o, oid in ((ob, bo), (os_, so)):
                    if rem(o) == 0 and o[3] > 0:
                        live.pop(oid, None)
            pending.add(key)
    for key in pending:
        check_cross(key)
    lag = np.array(lag) if lag else np.array([np.nan])
    return {"events": dict(st), "aggressor": dict(agg), "aggressor_vs_order_number": dict(agg_rule_agree),
            "trade_minus_aggressor_event_s": {"p50": float(np.nanmedian(lag)), "p95": float(np.nanpercentile(lag, 95)),
                                              "share_same_jiffy": float(np.mean(lag == 0))},
            "book_crossed_after_events": dict(crossed_checks), "live_orders_at_end": len(live)}


def run(folder):
    folder = Path(folder)
    of = sorted(folder.glob("*Orders*"))
    tf = sorted(folder.glob("*Trades*"))
    O, orl = read_fixed(of[0], "order")
    T, trl = read_fixed(tf[0], "trade")
    ok, tk = contract_keys(O), contract_keys(T)
    oj, tj = O["jif"], T["jif"]
    first, last = to_ist(int(min(oj.min(), tj.min()))), to_ist(int(max(oj.max(), tj.max())))
    inst = Counter(O["inst"].tolist())
    idx_opts = int(((O["inst"] == "OPTIDX") & (np.char.replace(O["sym"], "b", "") == "NIFTY")).sum())
    entries = O["act"] == "1"
    eo, ej = O["ord"][entries], O["jif"][entries]
    srt = np.argsort(ej, kind="stable")
    mono = float(np.mean(np.diff(eo[srt]) > 0)) if entries.sum() > 1 else None
    known = set(O["ord"].tolist())
    rep = {
        "files": {"orders": of[0].name, "trades": tf[0].name, "order_record_len": orl, "trade_record_len": trl,
                  "layout": "FULL" if orl == 112 else "TRIM", "orders": int(len(oj)), "trades": int(len(tj))},
        "coverage": {"instrument_counts": dict(inst), "contracts_in_orders": int(len(set(ok.tolist()))),
                     "contracts_in_trades": int(len(set(tk.tolist()))), "nifty_index_option_orders": idx_opts,
                     "underlyings": sorted(set(np.char.replace(O["sym"], "b", "").tolist()))[:40]},
        "time": {"first_ist": first.isoformat(), "last_ist": last.isoformat(),
                 "orders_sorted_by_time": bool((np.diff(oj) >= 0).all()), "trades_sorted_by_time": bool((np.diff(tj) >= 0).all()),
                 "resolution_us": 1e6 / JIFFY,
                 "distinct_jiffies_share_orders": float(len(np.unique(oj)) / len(oj)),
                 "inside_market_hours_share": float(np.mean([(9, 0) <= (to_ist(int(x)).hour, to_ist(int(x)).minute) <= (15, 30) for x in oj[:: max(1, len(oj) // 2000)]]))},
        "activity": {"entry": int((O["act"] == "1").sum()), "modify": int((O["act"] == "4").sum()), "cancel": int((O["act"] == "3").sum())},
        "flags": {f: dict(Counter(O[f].tolist())) for f in ("mkt", "onstop", "ioc", "algo", "client") if f in O},
        "field_violations": field_checks(O, T),
        "linkage": {"trade_buy_order_in_order_file": float(np.mean(np.isin(T["bord"], list(known)))),
                    "trade_sell_order_in_order_file": float(np.mean(np.isin(T["sord"], list(known))))},
        "order_number_increases_with_entry_time": mono,
    }
    t_end = int(oj[(oj > np.quantile(oj, 0.001))].max())          # orders window end; trades after it lack orders
    rep["spread_orders"] = dict(Counter(O["spread"].tolist()))
    rep["overlap_window_ist"] = [to_ist(int(np.quantile(oj, 0.001))).isoformat(), to_ist(t_end).isoformat()]
    inwin = (tj >= np.quantile(oj, 0.001)) & (tj <= t_end)
    rep["linkage_in_overlap_window"] = {"trades": int(inwin.sum()),
                                        "buy_order_known": float(np.mean(np.isin(T["bord"][inwin], list(known)))),
                                        "sell_order_known": float(np.mean(np.isin(T["sord"][inwin], list(known)))),
                                        "both_known": float(np.mean(np.isin(T["bord"][inwin], list(known)) & np.isin(T["sord"][inwin], list(known))))}
    rep["replay"] = replay(O, T, ok, tk, t_end)
    OUT.write_text(json.dumps(rep, indent=1, default=str))
    return rep


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    r = run(sys.argv[1] if len(sys.argv) > 1 else "data/nse_sample/fo_sample/FAO")
    print(json.dumps(r, indent=1, default=str))
