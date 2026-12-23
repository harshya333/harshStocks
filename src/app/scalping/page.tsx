'use client';

/**
 * NIFTY 50 SCALPING — minimal decision page (paper mode).
 * Shows only the final decision from the backend scalping engine (ml_pipeline/scalp_engine.signal_view):
 *   BUY CE / BUY PE with contract, entry, target, stop, exit advice, signal time and status — or
 *   "NO TRADE — WAIT FOR A VALID OPPORTUNITY". Active positions show entry, current, target, stop and HOLD / EXIT.
 *   Clean-up 14 Dec 2026 (owner: "Yes, clean it up"): only proven or factual parts are shown. Practice (unvalidated)
 *   signals and trades, the movement alert, the support tool, the order-flow shadow card and the post-mortem are
 *   no longer on this page; the backend still records them for the running forward tests.
 *   22 Dec 2026 (owner: "Yes, add it"): one exception, the frozen MR-1 rule (strategy MR1), marked NOT PROVEN, PAPER ONLY.
 * All analysis stays in the backend. Research details live at /scalping/details. Separate from ATC.
 */
import React, { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowDownRight, ArrowUpRight, Ban, ChevronRight, Clock, Zap } from 'lucide-react';
import { AppNav } from '@/components/app-nav';
import { AlertBanner } from './live-panels';

interface Signal {
  action: string; contract: string; strike: number; expiry: string; side: 'CE' | 'PE';
  entry: number; target: number | null; stop: number | null; signal_time: string; exit_by: string | null;
  current: number | null; quote_live: boolean; status: 'HOLD' | 'EXIT'; exit_recommendation: string; strategy: string;
  practice?: boolean; note?: string | null;
}
interface Position {
  id: number; source: string; symbol: string; side: 'CE' | 'PE'; strike: number; expiry: string; lots: number;
  opened_at: string; entry_price: number; target_price: number | null; stop_price: number | null; exit_by?: string | null;
  bid_now: number | null; quote_live: boolean; unrealized_net_rs?: number; advice: 'HOLD' | 'EXIT';
}
interface Closed { id: number; source?: string; strategy?: string | null; symbol: string; exit_reason: string; net_rs: number; closed_at: string }
interface TrialSum { n: number; wins: number; net_rs: number | null }
interface Trial {
  enabled: boolean; text?: string; evidence?: string; today?: TrialSum; all?: TrialSum;
  last_signal?: { time: string; side: 'CE' | 'PE'; action: string } | null;
}
interface SignalView {
  server_time: string; decision: string; reason: string; signal: Signal | null;
  market: { live: boolean; spot: number | null; chg_pct: number | null; chg_pts: number | null; day_high: number | null; day_low: number | null; age_sec: number | null };
  atm: { strike: number | null; ce_ltp: number | null; pe_ltp: number | null; expiry: string | null };
  positions: Position[]; closed_today: Closed[]; mode: string; validation: { tested: number; passed: string[] };
  practice?: { mr1?: Trial };
}
const TRIAL = 'MR1';       // the only unproven rule allowed on this page

const POLL_MS = 1000;      // decision refresh; engine evaluates ~1 s after each 1-min bar close
const STALE_MS = 10000;
const CONNECT_MS = 45000;
/** Weekday 09:15-15:30 on the engine's own clock (holidays still show NO DATA). */
const inSession = (iso: string) => {
  const day = new Date(iso.slice(0, 10) + 'T00:00:00').getDay();
  const hm = iso.slice(11, 16);
  return day >= 1 && day <= 5 && hm >= '09:15' && hm <= '15:30';
};
const rs = (v: number | null | undefined, d = 2) =>
  v == null || !Number.isFinite(v) ? '—'
    : `${v < 0 ? '−' : ''}₹${Math.abs(v).toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d })}`;
const t5 = (iso?: string | null) => (iso ? iso.slice(11, 16) : '—');

function Field({ label, value, cls = 'text-white' }: { label: string; value: React.ReactNode; cls?: string }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wider text-gray-500">{label}</div>
      <div className={`font-mono text-lg font-bold tabular-nums ${cls}`}>{value}</div>
    </div>
  );
}

function StatusBadge({ s }: { s: 'HOLD' | 'EXIT' }) {
  return (
    <span className={`rounded-lg border px-3 py-1 text-sm font-bold ${s === 'EXIT'
      ? 'border-red-500/40 bg-red-500/15 text-red-300' : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'}`}>{s}</span>
  );
}

type CandleSize = {
  status?: string; candle?: string; seconds_left?: number; forecast_pts?: number; band_lo?: number; band_hi?: number;
  typical_pts?: number; label?: 'active' | 'normal' | 'quiet'; so_far_pts?: number | null;
  today_done?: number; today_in_band?: number;
};
type CandleSizeView = { ok: boolean; reason?: string; direction?: string; evidence?: string; '3m'?: CandleSize; '5m'?: CandleSize };

function CandleSizeCard({ name, d }: { name: string; d?: CandleSize }) {
  if (!d || d.status !== 'ok') {
    return (
      <div className="rounded-lg border border-gray-800 bg-gray-950/50 p-3">
        <div className="text-[11px] font-semibold text-gray-400">{name}{d?.candle ? ` · ${d.candle}` : ''}</div>
        <div className="mt-1 text-[11px] text-gray-500">{d?.status ?? 'no forecast'}</div>
      </div>
    );
  }
  const lab = d.label === 'active' ? 'border-orange-500/40 bg-orange-500/15 text-orange-300'
    : d.label === 'quiet' ? 'border-gray-600 bg-gray-700/30 text-gray-300' : 'border-sky-500/40 bg-sky-500/10 text-sky-300';
  const left = d.seconds_left ?? 0;
  return (
    <div className="rounded-lg border border-gray-800 bg-gray-950/50 p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold text-gray-300">{name} · {d.candle} <span className="font-normal text-gray-500">· {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')} left</span></span>
        <span className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${lab}`}>{d.label}</span>
      </div>
      <div className="mt-1 font-mono text-lg font-bold tabular-nums text-white">{d.band_lo}–{d.band_hi} pts <span className="text-[11px] font-normal text-gray-400">(middle {d.forecast_pts})</span></div>
      <div className="mt-0.5 font-mono text-[11px] text-gray-400">So far {d.so_far_pts ?? '—'} pts · usual at this time {d.typical_pts} pts</div>
      <div className="mt-0.5 font-mono text-[10px] text-gray-500">Today: actual size inside the band {d.today_in_band ?? 0} of {d.today_done ?? 0} candles</div>
    </div>
  );
}

export default function ScalpingPage() {
  const [v, setV] = useState<SignalView | null>(null);
  const [cs, setCs] = useState<CandleSizeView | null>(null);
  const [lastOk, setLastOk] = useState(0);
  const [now, setNow] = useState(Date.now());
  const [openedAt] = useState(() => Date.now());
  const busy = useRef(false);

  const load = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    try {
      const r = await fetch('/api/scalp/signal', { cache: 'no-store' });
      if (r.ok) {
        const j = await r.json();
        if (j && j.decision) { setV(j); setLastOk(Date.now()); }
      }
      const c = await fetch('/api/scalp/candle-size', { cache: 'no-store' });
      if (c.ok) setCs(await c.json());
    } catch { /* keep last; staleness banner below */ } finally { busy.current = false; }
  }, []);

  useEffect(() => {
    load();
    const a = setInterval(load, POLL_MS);
    const b = setInterval(() => setNow(Date.now()), 1000);
    return () => { clearInterval(a); clearInterval(b); };
  }, [load]);

  const stale = !v || now - lastOk > STALE_MS;
  const connecting = !v && now - openedAt < CONNECT_MS;      // first load can take a while: not an engine failure
  const closedNow = !stale && !v!.market.live && !inSession(v!.server_time);
  const live = !stale && !!v?.market.live;
  const m = v?.market;
  // Unvalidated practice signals are not shown (clean-up 14 Dec 2026), except the MR1 paper trial (owner, 22 Dec 2026).
  const sig = !stale && v?.signal && (!v.signal.practice || v.signal.strategy === TRIAL) ? v.signal : null;
  const trial = !stale && v?.practice?.mr1?.enabled ? v.practice.mr1 : null;
  const decision = stale ? 'NO_DATA' : v!.decision;
  const positions = !stale ? v!.positions.filter((p) => p.source !== 'PRACTICE') : [];
  const closed = !stale ? v!.closed_today.filter((c) => c.source !== 'PRACTICE' || c.strategy === TRIAL) : [];
  const up = (m?.chg_pts ?? 0) >= 0;

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      <header className="sticky top-0 z-50 border-b border-gray-800 bg-gray-900/80 backdrop-blur-sm">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <Zap className="size-5 text-sky-400" />
            <div>
              <h1 className="text-lg font-bold tracking-tight">NIFTY 50 SCALPING</h1>
              <p className="text-[11px] text-gray-500">CE / PE buying · paper mode · separate from ATC</p>
            </div>
            <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">PAPER</span>
          </div>
          <div className="flex items-center gap-3">
            <AppNav />
            <span className="flex items-center gap-1.5 text-[10px] font-medium">
              <span className={`size-2 rounded-full ${live ? 'bg-emerald-500 animate-pulse' : 'bg-red-500'}`} />
              <span className={live ? 'text-emerald-400' : 'text-red-400'}>{live ? 'LIVE' : connecting ? 'CONNECTING' : stale ? 'NO DATA' : closedNow ? 'CLOSED' : 'STALE'}</span>
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-4 px-4 py-5">
        <AlertBanner />

        {/* Price strip */}
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-gray-800 bg-gray-900/80 p-4">
          <div className="flex items-center gap-4">
            <div>
              <div className="text-[10px] uppercase tracking-wider text-gray-500">NIFTY 50</div>
              <div className={`font-mono text-3xl font-bold tabular-nums ${live ? (up ? 'text-emerald-400' : 'text-red-400') : 'text-gray-500'}`}>
                {m?.spot != null ? m.spot.toLocaleString('en-IN', { minimumFractionDigits: 2 }) : '—'}
              </div>
            </div>
            {m?.chg_pct != null && (
              <span className={`flex items-center font-mono text-sm font-semibold ${up ? 'text-emerald-400' : 'text-red-400'}`}>
                {up ? '+' : ''}{m.chg_pct.toFixed(2)}%{up ? <ArrowUpRight className="size-3.5" /> : <ArrowDownRight className="size-3.5" />}
              </span>
            )}
          </div>
          <div className="flex items-center gap-6 text-center">
            <div><div className="text-[9px] uppercase text-gray-500">ATM {v?.atm.strike ?? ''} CE</div><div className="font-mono text-lg font-bold text-emerald-400">{rs(v?.atm.ce_ltp)}</div></div>
            <div><div className="text-[9px] uppercase text-gray-500">ATM {v?.atm.strike ?? ''} PE</div><div className="font-mono text-lg font-bold text-red-400">{rs(v?.atm.pe_ltp)}</div></div>
            <div className="hidden sm:block"><div className="text-[9px] uppercase text-gray-500">High / Low</div><div className="font-mono text-xs text-gray-400">{m?.day_high?.toFixed(1) ?? '—'} / {m?.day_low?.toFixed(1) ?? '—'}</div></div>
          </div>
        </div>

        {/* Decision */}
        <section className="rounded-2xl border border-gray-800 bg-gray-900/80 p-6">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-xl font-bold">Signal</h2>
            <span className="flex items-center gap-1 text-[11px] text-gray-500"><Clock className="size-3" />{v ? t5(v.server_time) + v.server_time.slice(16, 19) : '—'}</span>
          </div>

          {sig ? (
            <div className={`rounded-xl border p-5 ${sig.side === 'CE' ? 'border-emerald-500/40 bg-emerald-500/5' : 'border-red-500/40 bg-red-500/5'}`}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <span className={`rounded-lg px-4 py-1.5 text-2xl font-extrabold ${sig.side === 'CE' ? 'bg-emerald-600' : 'bg-red-600'}`}>BUY {sig.side}</span>
                  <div>
                    <div className="font-mono text-lg font-semibold">{sig.contract}</div>
                    <div className="text-[11px] text-gray-400">Strike {sig.strike} · Expiry {sig.expiry} · signal {t5(sig.signal_time)}</div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {sig.practice && <span className="rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1 text-sm font-bold text-amber-300">NOT PROVEN · PAPER ONLY</span>}
                  <StatusBadge s={sig.status} />
                </div>
              </div>
              <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-5">
                <Field label="Entry" value={rs(sig.entry)} />
                <Field label="Current (bid)" value={rs(sig.current)} cls={sig.current != null && sig.current >= sig.entry ? 'text-emerald-400' : 'text-red-400'} />
                {sig.target != null && <Field label="Target" value={rs(sig.target)} cls="text-emerald-400" />}
                <Field label="Stop-loss" value={rs(sig.stop)} cls="text-red-400" />
                <Field label="Time exit" value={t5(sig.exit_by)} />
              </div>
              <div className="mt-4 rounded-lg bg-gray-950/60 px-3 py-2 text-sm text-gray-200">{sig.exit_recommendation}</div>
              <div className="mt-2 text-[10px] text-amber-300">PAPER signal — not a real-money recommendation until validated.</div>
              {sig.note && <div className="mt-1 font-mono text-[11px] text-gray-400">{sig.note}</div>}
            </div>
          ) : (
            <div className="flex flex-col items-center gap-2 rounded-xl border border-gray-800 bg-gray-950/50 px-4 py-10 text-center">
              <Ban className="size-8 text-gray-500" />
              <div className="text-xl font-extrabold tracking-tight text-gray-100 sm:text-2xl">
                {connecting ? 'CONNECTING…' : closedNow ? 'MARKET CLOSED' : decision === 'NO_DATA' ? 'NO DATA — NOT REAL-TIME' : 'NO TRADE — WAIT FOR A VALID OPPORTUNITY'}
              </div>
              <div className="max-w-xl text-[12px] text-gray-400">
                {connecting ? 'Waiting for the first reply from the scalping engine.'
                  : closedNow ? `${m?.spot != null ? 'The price shown is the last one received. ' : ''}Live data starts at 09:15 on market days.`
                  : stale ? 'The scalping engine is not reachable. Nothing on this page is live; retrying every second.'
                  : trial ? 'No signal right now. One rule is on paper trial below; no method is proven yet.'
                  : 'No method has passed its test on unseen data with real costs yet, so the app does not trade.'}
              </div>
            </div>
          )}

          {trial && (
            <div className="mt-4 text-[12px] text-gray-400">
              <div><span className="font-semibold text-amber-300">Paper trial, not proven:</span> after a very fast NIFTY move, buy the opposite side. {trial.text}</div>
              {trial.last_signal && <div>Last signal {trial.last_signal.time}, {trial.last_signal.side}: {trial.last_signal.action}.</div>}
              <div className="font-mono">
                Today {trial.today?.n ?? 0} trades, {rs(trial.today?.net_rs, 0)} · Total {trial.all?.n ?? 0} trades, {trial.all?.wins ?? 0} won, {rs(trial.all?.net_rs, 0)} (1 lot, after charges)
              </div>
            </div>
          )}
        </section>

        {!stale && cs && (
          <div className="rounded-xl border border-sky-500/20 bg-sky-500/5 px-4 py-3 text-[12px]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-sky-300">NEXT CANDLE SIZE <span className="font-normal text-gray-400">· how big the candle in progress may get (high − low) · size only</span></span>
              <span className="rounded border border-gray-600 px-2 py-0.5 text-[10px] font-bold text-gray-300">DIRECTION: NOT FORECAST · about 50/50</span>
            </div>
            {cs.ok ? (
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                <CandleSizeCard name="3-min candle" d={cs['3m']} />
                <CandleSizeCard name="5-min candle" d={cs['5m']} />
              </div>
            ) : (
              <div className="mt-2 text-[11px] text-gray-400">Not running now ({cs.reason ?? 'no data'}). Forecasts start at 09:30 on market days.</div>
            )}
            <div className="mt-1 text-[10px] text-gray-500">Band = where about 6 of 10 candles end up. Not a BUY/SELL signal; use it to size target / stop and to see whether the market is active or quiet. {cs.evidence}</div>
          </div>
        )}

        {/* Active positions */}
        {positions.length > 0 && (
          <section className="space-y-3">
            {positions.map((p) => (
              <div key={p.id} className="rounded-2xl border border-gray-800 bg-gray-900/80 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className={`font-mono text-base font-semibold ${p.side === 'CE' ? 'text-emerald-400' : 'text-red-400'}`}>{p.symbol}</div>
                    <div className="text-[11px] text-gray-500">Active position · {p.source === 'MANUAL' ? 'your paper trade' : 'strategy paper trade'} · opened {t5(p.opened_at)} · {p.lots} lot</div>
                  </div>
                  <StatusBadge s={p.advice} />
                </div>
                <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-5">
                  <Field label="Entry" value={rs(p.entry_price)} />
                  <Field label="Current (bid)" value={p.quote_live ? rs(p.bid_now) : 'not live'} cls={p.bid_now != null && p.bid_now >= p.entry_price ? 'text-emerald-400' : 'text-red-400'} />
                  <Field label="Target" value={rs(p.target_price)} cls="text-emerald-400" />
                  <Field label="Stop-loss" value={rs(p.stop_price)} cls="text-red-400" />
                  <Field label="P&L (net)" value={rs(p.unrealized_net_rs, 0)} cls={(p.unrealized_net_rs ?? 0) >= 0 ? 'text-emerald-400' : 'text-red-400'} />
                </div>
              </div>
            ))}
          </section>
        )}

        {closed.length > 0 && (
          <div className="rounded-xl border border-gray-800 bg-gray-900/60 px-4 py-3 text-[12px] text-gray-400">
            {closed.map((c) => (
              <div key={c.id} className="flex justify-between font-mono">
                <span>{t5(c.closed_at)} {c.symbol} — {c.exit_reason}</span>
                <span className={c.net_rs >= 0 ? 'text-emerald-400' : 'text-red-400'}>{rs(c.net_rs, 0)}</span>
              </div>
            ))}
          </div>
        )}

        <div className="flex items-center justify-between text-[11px] text-gray-500">
          <span>Validation: {v?.validation.tested ?? '—'} ideas tested · {v?.validation.passed.length ?? '—'} passed · paper only, no broker orders</span>
          <Link href="/scalping/details" className="inline-flex items-center gap-0.5 hover:text-gray-300">Research &amp; details<ChevronRight className="size-3" /></Link>
        </div>
      </main>
    </div>
  );
}
