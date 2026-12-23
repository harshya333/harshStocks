'use client';
// Sections 7 (live paper positions), 8 (P&L), 9 (trade history), 10 (performance analytics) — scalping table only.
import React, { useState } from 'react';
import { Loader2, X } from 'lucide-react';
import type { ScalpAnalytics, ScalpMetrics, ScalpOverview, ScalpTrade } from './types';
import { Empty, LiveBadge, Section, Stat, fmtNum, fmtRs, fmtSigned, hm, signColor } from './ui';

export function PositionsPanel({ o, onChanged }: { o: ScalpOverview; onChanged: () => void }) {
  const [busy, setBusy] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function close(id: number) {
    setBusy(id); setErr(null);
    try {
      const r = await fetch('/api/scalp/paper/close', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id }) });
      const j = await r.json();
      if (!j.ok) setErr(j.error || j.detail || 'Refused'); else onChanged();
    } catch (e: any) { setErr(String(e?.message || e)); } finally { setBusy(null); }
  }
  return (
    <Section n={7} title="Live Paper Trading Positions"
      right={<span className="text-[10px] text-gray-500">{o.positions.length}/{o.config.max_open_positions} open</span>}>
      {o.positions.length === 0 ? <Empty title="No open scalping positions" /> : (
        <div className="space-y-2">
          {o.positions.map((p) => <PositionCard key={p.id} p={p} busy={busy === p.id} onClose={() => close(p.id)} />)}
        </div>
      )}
      {err && <div className="mt-2 rounded-md bg-red-500/10 px-2 py-1.5 text-[11px] text-red-300">{err}</div>}
    </Section>
  );
}

function PositionCard({ p, busy, onClose }: { p: ScalpTrade; busy: boolean; onClose: () => void }) {
  return (
    <div className="rounded-lg border border-gray-800 bg-gray-950/40 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className={`font-mono text-sm font-semibold ${p.side === 'CE' ? 'text-emerald-400' : 'text-red-400'}`}>{p.symbol}</span>
          <span className="rounded bg-gray-800 px-1.5 py-0.5 text-[10px] text-gray-300">{p.source}</span>
          <LiveBadge live={!!p.quote_live} age={p.quote_age_sec} label={p.quote_live ? 'BID LIVE' : 'BID STALE'} />
        </div>
        <button onClick={onClose} disabled={busy || !p.quote_live}
          className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] ${p.quote_live && !busy ? 'border-gray-600 text-gray-200 hover:bg-gray-800' : 'cursor-not-allowed border-gray-800 text-gray-600'}`}>
          {busy ? <Loader2 className="size-3 animate-spin" /> : <X className="size-3" />}Close at bid
        </button>
      </div>
      <div className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-6">
        <Stat label="Entry (ask)" value={fmtNum(p.entry_price)} sub={`${hm(p.opened_at)} · ${p.lots} lot`} />
        <Stat label="Bid now" value={fmtNum(p.bid_now)} />
        <Stat label="Move" value={<span className={signColor(p.unrealized_pts)}>{fmtSigned(p.unrealized_pts)}</span>} sub="pts" />
        <Stat label="Unrealized net" value={<span className={signColor(p.unrealized_net_rs)}>{fmtRs(p.unrealized_net_rs)}</span>} sub="after exit charges" />
        <Stat label="Your target / stop" value={<>{fmtNum(p.target_price)} / {fmtNum(p.stop_price)}</>} />
        <Stat label="Best / worst bid" value={<>{fmtNum(p.max_bid)} / {fmtNum(p.min_bid)}</>} />
      </div>
    </div>
  );
}

export function PnlPanel({ o, a }: { o: ScalpOverview; a: ScalpAnalytics | null }) {
  const allNet = (a?.manual.net_rs ?? 0) + (a?.strategy.net_rs ?? 0);
  return (
    <Section n={8} title="Real-Time Unrealized and Realized P&L" right={<span className="text-[10px] text-gray-500">scalping paper only · net of charges</span>}>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Stat label="Unrealized (open)" value={<span className={signColor(o.pnl_today.unrealized_rs)}>{fmtRs(o.pnl_today.unrealized_rs)}</span>} />
        <Stat label="Realized today" value={<span className={signColor(o.pnl_today.realized_rs)}>{fmtRs(o.pnl_today.realized_rs)}</span>} />
        <Stat label="Total today" value={<span className={signColor(o.pnl_today.total_rs)}>{fmtRs(o.pnl_today.total_rs)}</span>} />
        <Stat label="All-time realized" value={<span className={signColor(allNet)}>{fmtRs(allNet)}</span>} sub="manual + strategy" />
      </div>
    </Section>
  );
}

export function TradeHistory({ trades }: { trades: ScalpTrade[] }) {
  return (
    <Section n={9} title="Trade History" right={<span className="text-[10px] text-gray-500">last {trades.length}</span>}>
      {trades.length === 0 ? <Empty title="No closed scalping paper trades yet" /> : (
        <div className="-mx-4 overflow-x-auto px-4">
          <table className="w-full min-w-[760px] text-[11px]">
            <thead>
              <tr className="text-[10px] uppercase tracking-wider text-gray-500">
                {['#', 'Date', 'Contract', 'Source', 'Lots', 'In → Out', 'Held', 'Exit reason', 'Charges', 'Net'].map((h) => (
                  <th key={h} className={`py-1 px-2 font-medium ${['Lots', 'In → Out', 'Charges', 'Net'].includes(h) ? 'text-right' : 'text-left'}`}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {trades.map((t) => {
                const mins = t.closed_at ? (new Date(t.closed_at).getTime() - new Date(t.opened_at).getTime()) / 60000 : null;
                return (
                  <tr key={t.id} className="border-t border-gray-800/70 font-mono tabular-nums">
                    <td className="px-2 py-1.5 text-gray-500">{t.id}</td>
                    <td className="px-2 text-gray-400">{t.opened_at.slice(0, 10)} {hm(t.opened_at).slice(0, 5)}</td>
                    <td className={`px-2 ${t.side === 'CE' ? 'text-emerald-400' : 'text-red-400'}`}>{t.symbol}</td>
                    <td className="px-2 text-gray-400">{t.source}</td>
                    <td className="px-2 text-right text-gray-300">{t.lots}</td>
                    <td className="px-2 text-right text-gray-300">{fmtNum(t.entry_price)} → {fmtNum(t.exit_price)}</td>
                    <td className="px-2 text-gray-400">{mins != null ? `${mins.toFixed(1)} m` : '—'}</td>
                    <td className="px-2 text-gray-400">{t.exit_reason}</td>
                    <td className="px-2 text-right text-gray-400">{fmtRs(t.costs_rs)}</td>
                    <td className={`px-2 text-right font-semibold ${signColor(t.net_rs)}`}>{fmtRs(t.net_rs)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

function Equity({ eq }: { eq: number[] }) {
  if (eq.length < 2) return null;
  const w = 300, h = 56, lo = Math.min(0, ...eq), hi = Math.max(0, ...eq), span = hi - lo || 1;
  const pts = eq.map((v, i) => `${(i / (eq.length - 1)) * w},${h - ((v - lo) / span) * h}`).join(' ');
  const zeroY = h - ((0 - lo) / span) * h;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-14 w-full" preserveAspectRatio="none" role="img" aria-label="Cumulative net P&L">
      <line x1={0} x2={w} y1={zeroY} y2={zeroY} stroke="currentColor" className="text-gray-700" strokeDasharray="3 3" />
      <polyline points={pts} fill="none" strokeWidth={1.5} className={eq[eq.length - 1] >= 0 ? 'stroke-emerald-400' : 'stroke-red-400'} />
    </svg>
  );
}

function MetricsBlock({ title, m, note }: { title: string; m: ScalpMetrics; note?: string }) {
  return (
    <div className="rounded-lg border border-gray-800 bg-gray-950/40 p-3">
      <div className="mb-2 text-[11px] font-semibold text-gray-300">{title}</div>
      {m.n === 0 ? <div className="text-[11px] text-gray-500">{note ?? 'No closed trades.'}</div> : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="Trades" value={m.n} sub={`${m.win_pct}% winners`} />
            <Stat label="Net" value={<span className={signColor(m.net_rs)}>{fmtRs(m.net_rs)}</span>} sub={<>charges {fmtRs(m.costs_rs)}{m.net_rs_current_charges != null && Math.abs(m.net_rs_current_charges - (m.net_rs ?? 0)) >= 1 ? <> · at current STT (0.15 %): <span className={signColor(m.net_rs_current_charges)}>{fmtRs(m.net_rs_current_charges)}</span></> : null}</>} />
            <Stat label="Per trade" value={<span className={signColor(m.avg_net_rs)}>{fmtRs(m.avg_net_rs)}</span>} sub={`${fmtSigned(m.avg_net_pts)} pts`} />
            <Stat label="Profit factor" value={m.profit_factor != null ? fmtNum(m.profit_factor) : '—'} />
            <Stat label="Avg win / loss" value={<>{fmtRs(m.avg_win_rs)} / {fmtRs(m.avg_loss_rs)}</>} />
            <Stat label="Max drawdown" value={fmtRs(m.max_drawdown_rs)} />
            <Stat label="Avg hold" value={m.avg_hold_min != null ? `${fmtNum(m.avg_hold_min, 1)} min` : '—'} />
            <Stat label="Avg MFE / MAE" value={<>{fmtNum(m.avg_mfe_pts, 1)} / {fmtNum(m.avg_mae_pts, 1)}</>} sub="best / worst bid vs entry, pts" />
          </div>
          {m.equity_rs && <div className="mt-2"><Equity eq={m.equity_rs} /></div>}
        </>
      )}
    </div>
  );
}

export function AnalyticsPanel({ a }: { a: ScalpAnalytics | null }) {
  return (
    <Section n={10} title="Scalping Strategy Performance Analytics">
      {!a ? <Empty title="Analytics unavailable" tone="red">ML server not reachable.</Empty> : (
        <div className="space-y-3">
          <div className="rounded-md bg-gray-950/50 px-3 py-2 text-[11px] text-gray-400">
            Validation progress: <span className="font-mono text-gray-200">{a.validation.strategy_paper_trades}/{a.validation.required}</span> strategy paper trades. {a.validation.note}
          </div>
          <MetricsBlock title="Strategy trades (count toward validation)" m={a.strategy} note="No strategy trades — no scalping strategy is active yet." />
          <MetricsBlock title="Manual paper trades (your practice — never counted as validation)" m={a.manual} />
        </div>
      )}
    </Section>
  );
}
