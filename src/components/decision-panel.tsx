'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  ShieldAlert, ShieldCheck, Compass, Newspaper, CalendarClock, Target, TrendingUp, TrendingDown,
  Activity, AlertTriangle, Gauge, LogOut, RefreshCw,
} from 'lucide-react';

/* V13 Decision-support panel — reads /api/ml-signal?ep=decision (ML server /decision). */

type Any = Record<string, any>;

const pct = (v?: number | null) => (v == null ? '—' : `${(v * 100).toFixed(0)}%`);
const num = (v?: number | null, d = 1) => (v == null || Number.isNaN(v) ? '—' : Number(v).toFixed(d));

function Section({ icon, title, children, right }: { icon: React.ReactNode; title: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <div className="rounded-lg bg-gray-800/40 border border-gray-700/40 p-3">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-gray-400 font-semibold">{icon}{title}</div>
        {right}
      </div>
      {children}
    </div>
  );
}

function reactionBadge(r?: string) {
  const map: Record<string, string> = {
    REFLECTED: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
    MARKET_DISAGREES: 'bg-purple-500/15 text-purple-300 border-purple-500/30',
    NO_REACTION: 'bg-gray-700 text-gray-400 border-gray-600',
    PENDING: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  };
  return <Badge className={`text-[8px] px-1 py-0 border ${map[r || ''] || 'bg-gray-700 text-gray-400 border-gray-600'}`}>{(r || '—').replace('_', ' ')}</Badge>;
}

function OptionSetup({ s }: { s: Any }) {
  const st: string = s.status || 'INACTIVE';
  const v = s.validation || {};
  const ev = s.evidence || {};
  const p = s.option_plan;
  const tone = st === 'ACTIVE' ? (s.side === 'CE' ? 'border-emerald-500/40 bg-emerald-500/5' : 'border-red-500/40 bg-red-500/5')
    : st === 'WATCH' || st === 'WAIT_SLOT' ? 'border-amber-500/30' : 'border-gray-700/40';
  return (
    <div className={`rounded-lg border p-3 ${tone}`}>
      <div className="flex items-center justify-between flex-wrap gap-1 mb-2">
        <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-gray-400 font-semibold">
          <Target className="size-3" />Option setup — {s.title} ({s.setup})
        </div>
        <div className="flex gap-1">
          <Badge className={`text-[9px] border ${st === 'ACTIVE' ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' : 'bg-gray-800 text-gray-300 border-gray-700'}`}>
            {st}{s.side ? ` · BUY ${s.side}` : ''}{s.strength && s.side ? ` · ${s.strength}` : ''}
          </Badge>
          <Badge className={`text-[9px] border ${v.validated ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' : 'bg-amber-500/15 text-amber-300 border-amber-500/30'}`}>
            {v.validated ? 'VALIDATED' : `CANDIDATE · paper ${v.paper_trades ?? 0}/${v.required ?? 30}`}
          </Badge>
        </div>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-1 mb-2">
        {(s.conditions || []).map((c: Any, i: number) => (
          <div key={i} className={`text-[10px] rounded px-2 py-1 border ${c.pass ? 'border-emerald-500/30 text-emerald-300' : 'border-gray-700 text-gray-400'}`}>
            {c.pass ? '✓' : '✗'} {c.name}: <span className="font-mono">{String(c.value)}</span>
          </div>
        ))}
      </div>
      {p && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[10px] mb-2">
          <div><div className="text-gray-500">Option</div><div className="font-mono text-white">{p.instrument}</div><div className="text-gray-500">{p.days_to_expiry} sessions to expiry</div></div>
          <div><div className="text-gray-500">Premium (model / live ask)</div><div className="font-mono text-white">{num(p.premium_model)} / {num(p.ask ?? p.premium_live)}</div><div className="text-gray-500">IV {num(p.iv_used_pct)}%</div></div>
          <div><div className="text-gray-500">Stop / exit</div><div className="font-mono text-red-300">{num(p.stop_premium)} (−35%)</div><div className="text-gray-500">exit {p.exit_time}, no targets</div></div>
          <div><div className="text-gray-500">Greeks</div><div className="font-mono text-gray-300">Δ {num(p.greeks?.delta, 2)} · Θ {num(p.greeks?.theta_session)}/day</div><div className="text-gray-500">break-even move {num(p.breakeven_index_move_by_exit, 0)} pts · lots by risk {p.lots_by_risk} (₹{num(p.risk_per_lot_rs, 0)}/lot)</div></div>
        </div>
      )}
      <div className="text-[9px] text-gray-500">
        Backtest (option premiums, costs incl.): {ev.all ? `${ev.all.expectancy_pts > 0 ? '+' : ''}${ev.all.expectancy_pts} pts/trade, win ${pct(ev.all.win_rate)}, PF ${ev.all.profit_factor}, n=${ev.all.n}` : '—'}
        {ev.pessimistic ? ` · pessimistic pricing ${ev.pessimistic.expectancy_pts > 0 ? '+' : ''}${ev.pessimistic.expectancy_pts}` : ''}
        {ev.real_premium?.n ? ` · on REAL premiums ${ev.real_premium.expectancy_pts > 0 ? '+' : ''}${ev.real_premium.expectancy_pts} (n=${ev.real_premium.n}${ev.real_premium.n < 30 ? ' — too few to judge' : ''})` : ''}
        {v.paper_trades ? ` · live paper: ${v.expectancy_pts > 0 ? '+' : ''}${v.expectancy_pts} pts/trade, PF ${v.profit_factor ?? '—'}` : ''}
        . Becomes a real BUY only after {v.required ?? 30} real-quote paper trades with positive expectancy and PF ≥ 1.2.
      </div>
    </div>
  );
}

export function DecisionPanel() {
  const [d, setD] = useState<Any | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [advice, setAdvice] = useState<Any | null>(null);
  const [entrySpot, setEntrySpot] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await fetch('/api/ml-signal?ep=decision', { signal: AbortSignal.timeout(45000) });
      const j = await r.json();
      if (j?.available === false) setErr(j.reason || 'ML server offline'); else { setD(j); setErr(null); }
    } catch { setErr('Decision engine unreachable'); } finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); const i = setInterval(load, 15000); return () => clearInterval(i); }, [load]);  // V13-A: 15 s (ticks)

  const checkPosition = async () => {
    if (!d?.plan) return;
    const p = d.plan; const side = String(p.direction).startsWith('CE') ? 'CE' : 'PE';
    const body = {
      side, entry_spot: Number(entrySpot || d.spot), entry_premium: p.entry?.aggressive?.premium || 0,
      stop: p.stop_loss.index, t1: p.targets[0].index, t2: p.targets[1].index, t3: p.targets[2].index,
      entry_time: d.decided_for_candle,
    };
    const r = await fetch('/api/ml-signal?ep=advice', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    setAdvice(await r.json());
  };

  if (err && !d) {
    return <div className="rounded-2xl border border-gray-700/50 bg-gray-900/50 p-4 text-[11px] text-gray-500">Decision support: {err}</div>;
  }
  if (!d) return <div className="rounded-2xl border border-gray-800 bg-gray-900 p-4 text-[11px] text-gray-500">Loading decision support…</div>;

  const action: string = d.action || 'NO_TRADE';
  const isTrade = action !== 'NO_TRADE';
  const isCE = action === 'BUY_CE';
  const plan = d.plan || {};
  const sc = d.scenarios || {};
  const rg = d.regime || {};
  const dq = d.data_quality || {};
  const risk = d.risk || {};

  return (
    <div className={`rounded-2xl border bg-gray-900 p-4 space-y-3 ${isTrade ? (isCE ? 'border-emerald-500/40' : 'border-red-500/40') : 'border-amber-500/20'}`}>
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <Compass className="size-4 text-amber-400" />
          <span className="text-sm font-bold text-white">Decision Support</span>
          <Badge className="text-[9px] bg-gray-800 text-gray-300 border border-gray-700">candle {String(d.decided_for_candle || '').slice(11, 16)}</Badge>
          {d.paper_mode && <Badge className="text-[9px] bg-amber-500/15 text-amber-400 border border-amber-500/30">PAPER</Badge>}
        </div>
        <div className="flex items-center gap-1.5">
          <Badge className={`text-[9px] border ${dq.candles_fresh ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' : 'bg-red-500/10 text-red-400 border-red-500/30'}`}>
            candles {dq.candles_fresh ? 'LIVE' : 'STALE'}
          </Badge>
          <Badge className={`text-[9px] border ${dq.quotes_freshness === 'LIVE' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' : 'bg-red-500/10 text-red-400 border-red-500/30'}`}>
            quotes {dq.quotes_freshness || '—'}
          </Badge>
          <Badge className={`text-[9px] border ${dq.tick_stream?.live ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' : 'bg-gray-800 text-gray-400 border-gray-700'}`}>
            ticks {dq.tick_stream?.live ? `LIVE ${num(dq.tick_stream.index_tick_age_sec)}s` : dq.tick_stream?.connected ? 'IDLE' : 'OFF'}
          </Badge>
          <Badge className="text-[9px] border bg-gray-800 text-gray-400 border-gray-700">global DELAYED</Badge>
          <Button variant="outline" size="sm" className="h-6 px-2 border-gray-700 text-gray-400" onClick={load}><RefreshCw className={`size-3 ${loading ? 'animate-spin' : ''}`} /></Button>
        </div>
      </div>

      {/* Action */}
      <div className={`rounded-xl p-3 border ${isTrade ? (isCE ? 'bg-emerald-500/10 border-emerald-500/30' : 'bg-red-500/10 border-red-500/30') : 'bg-gray-800/60 border-gray-700/50'}`}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            {isTrade ? <ShieldCheck className={`size-5 ${isCE ? 'text-emerald-400' : 'text-red-400'}`} /> : <ShieldAlert className="size-5 text-amber-400" />}
            <span className={`text-xl font-black font-mono ${isTrade ? (isCE ? 'text-emerald-400' : 'text-red-400') : 'text-amber-300'}`}>{action.replace('_', ' ')}</span>
          </div>
          <div className="text-right text-[10px] text-gray-400">
            Bias <span className={d.bias === 'BULLISH' ? 'text-emerald-400' : d.bias === 'BEARISH' ? 'text-red-400' : 'text-gray-300'}>{d.bias}</span>
            <div className="text-gray-500">{(d.bias_reasons || []).join(' · ') || 'no directional evidence'}</div>
          </div>
        </div>
        {(d.no_trade_reasons || []).length > 0 && (
          <ul className="mt-2 space-y-0.5">
            {d.no_trade_reasons.map((r: string, i: number) => (
              <li key={i} className="text-[10px] text-amber-200/90 flex gap-1"><AlertTriangle className="size-3 mt-0.5 flex-shrink-0 text-amber-400" />{r}</li>
            ))}
          </ul>
        )}
        {(d.warnings || []).length > 0 && (
          <ul className="mt-1 space-y-0.5">{d.warnings.map((w: string, i: number) => <li key={i} className="text-[10px] text-gray-400">• {w}</li>)}</ul>
        )}
      </div>

      {d.live && (
        <div className={`rounded-lg border p-2 text-[10px] ${d.live.stop_breached_now ? 'border-red-500/40 bg-red-500/10' : d.live.confirmation_crossed_now ? 'border-emerald-500/40 bg-emerald-500/10' : 'border-gray-700/40 bg-gray-800/40'}`}>
          <span className="text-gray-400">LIVE TICKS: </span>
          <span className="font-mono text-white">NIFTY {num(d.live.spot)}</span>
          <span className="text-gray-400"> ({d.live.move_since_last_close_pts >= 0 ? '+' : ''}{d.live.move_since_last_close_pts} since last close) · confirmation {num(d.live.confirmation_level)}: </span>
          <span className={d.live.confirmation_crossed_now ? 'text-emerald-400 font-bold' : 'text-gray-300'}>{d.live.confirmation_crossed_now ? 'CROSSED (early warning)' : 'not yet'}</span>
          {d.live.stop_breached_now && <span className="text-red-400 font-bold"> · STOP LEVEL BREACHED</span>}
          <div className="text-gray-500">{d.live.note}</div>
        </div>
      )}

      {/* V14: option-buying setup judged on real option P&L */}
      {d.option_setup && <OptionSetup s={d.option_setup} />}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {/* Regime */}
        <Section icon={<Gauge className="size-3" />} title="Market regime">
          <div className="flex flex-wrap gap-1 mb-2">
            {[['Intraday', rg.intraday], ['Trend', rg.trend], ['Volatility', rg.volatility], ['Risk', rg.risk_appetite], ['Event-driven', rg.event_driven ? 'YES' : 'no']].map(([k, v]) => (
              <Badge key={String(k)} className="text-[9px] bg-gray-800 text-gray-300 border border-gray-700">{k}: {String(v ?? '—')}</Badge>
            ))}
          </div>
          <p className="text-[10px] text-gray-400">{rg.strategy_note}</p>
          {rg.sector_rotation && <p className="text-[10px] text-blue-300 mt-1">{rg.sector_rotation}</p>}
          {rg.breadth?.advancers != null && <p className="text-[10px] text-gray-500 mt-1">Breadth {rg.breadth.advancers}↑ / {rg.breadth.decliners}↓ · heavyweights {num(rg.breadth.heavyweight_contribution_pct, 2)}%</p>}
          {(rg.risk_drivers || []).length > 0 && <p className="text-[10px] text-gray-500 mt-1">{rg.risk_drivers.join(' · ')}</p>}
        </Section>

        {/* Early detection */}
        <Section icon={<Activity className="size-3" />} title="Early movement detection">
          {Object.keys(d.early_detection?.stages || {}).length === 0 && <p className="text-[10px] text-gray-500 mb-1">No early / confirmed / trap / exhaustion pattern on the last candle.</p>}
          {Object.entries(d.early_detection?.stages || {}).map(([k, v]: [string, any]) => (
            <div key={k} className="mb-1.5">
              <div className="text-[10px]"><span className={k === 'bullish' ? 'text-emerald-400' : 'text-red-400'}>{k.toUpperCase()} {v.stage}</span> <span className="text-gray-500">— {v.meaning}</span></div>
              <div className="text-[9px] text-gray-500">History (unseen half): {v.historical_H2?.n ? `${v.historical_H2.avg > 0 ? '+' : ''}${v.historical_H2.avg} pts/trade, win ${pct(v.historical_H2.win)}, n=${v.historical_H2.n}` : '—'} · {v.validated_edge ? <span className="text-emerald-400">validated edge</span> : <span className="text-amber-400">no proven edge</span>}</div>
            </div>
          ))}
          <ul className="space-y-0.5">{(d.early_detection?.evidence || []).map((e: string, i: number) => <li key={i} className="text-[10px] text-gray-400">• {e}</li>)}</ul>
        </Section>
      </div>

      {/* Plan */}
      <Section icon={<Target className="size-3" />} title={`Trade plan — ${plan.instrument || ''} ${plan.direction || ''}`}
        right={plan.hypothetical ? <Badge className="text-[9px] bg-gray-700 text-gray-300 border border-gray-600">HYPOTHETICAL — not a signal</Badge> : <Badge className="text-[9px] bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">ACTIVE</Badge>}>
        {plan.note && <div className="text-[10px] text-amber-300 mb-2">⚠ {plan.note}</div>}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[10px]">
          <div><div className="text-gray-500">Aggressive entry</div><div className="font-mono text-white">{plan.entry?.aggressive?.index_range?.join(' – ')}</div><div className="text-gray-500">prem ≈ {num(plan.entry?.aggressive?.premium)}</div></div>
          <div><div className="text-gray-500">Conservative entry</div><div className="font-mono text-white">{plan.entry?.conservative?.index_range?.join(' – ')}</div><div className="text-gray-500">prem ≈ {num(plan.entry?.conservative?.premium)}</div></div>
          <div><div className="text-gray-500">Stop-loss</div><div className="font-mono text-red-400">{num(plan.stop_loss?.index)} <span className="text-gray-500">({num(plan.stop_loss?.risk_index_pts)} pts)</span></div><div className="text-gray-500">prem ≈ {num(plan.stop_loss?.premium)}</div></div>
        </div>
        <div className="text-[10px] text-gray-300 mt-2"><span className="text-gray-500">Confirmation: </span>{plan.entry?.confirmation}</div>
        <table className="w-full text-[10px] mt-2">
          <thead><tr className="text-gray-500"><th className="text-left">Target</th><th className="text-right">NIFTY</th><th className="text-right">Premium</th><th className="text-right">R:R</th><th className="text-right">Hit rate (hist.)</th><th className="text-left pl-2">Then</th></tr></thead>
          <tbody>{(plan.targets || []).map((t: Any) => (
            <tr key={t.name} className="border-t border-gray-700/30"><td>{t.name}</td><td className="text-right font-mono">{num(t.index)}</td><td className="text-right font-mono">{num(t.premium)}</td><td className="text-right">1:{t.rr}</td><td className="text-right">{pct(t.p_hit_hist)}</td><td className="pl-2 text-gray-400">{t.action}</td></tr>
          ))}</tbody>
        </table>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-2 text-[10px]">
          <div><div className="text-gray-500">Position size</div><div className="text-gray-300">{plan.position?.lots} lot(s) × {plan.position?.lot_size} · risk/lot ₹{plan.position?.risk_per_lot_rs} · max ₹{plan.position?.max_risk_rs} ({plan.position?.rule})</div>
            <div className="text-gray-500 mt-1">Holding</div><div className="text-gray-300">{plan.holding_period}</div></div>
          <div><div className="text-gray-500">Invalidation</div><ul>{(plan.invalidation || []).map((x: string, i: number) => <li key={i} className="text-gray-400">• {x}</li>)}</ul>
            <ul className="mt-1">{(plan.do_not || []).map((x: string, i: number) => <li key={i} className="text-red-300/80">✗ {x}</li>)}</ul></div>
        </div>
      </Section>

      {/* Scenarios */}
      <Section icon={<TrendingUp className="size-3" />} title={`Scenarios (next ~30 min) — from ${sc.sample_size ?? '—'} similar historical bars`}>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          {(['best', 'base', 'worst'] as const).map((k) => {
            const s = sc[k] || {};
            const col = k === 'best' ? 'text-emerald-400' : k === 'worst' ? 'text-red-400' : 'text-gray-300';
            return (
              <div key={k} className="rounded-md bg-gray-900/60 border border-gray-700/40 p-2 text-[10px]">
                <div className={`font-bold uppercase ${col}`}>{k} case</div>
                <div className="text-gray-400">{s.what}</div>
                <div className="font-mono text-white mt-1">{s.index_range ? s.index_range.join(' – ') : num(s.index_level)}</div>
                <div className="text-gray-500">historical probability {pct(s.probability_hist)}</div>
                <div className="text-gray-300 mt-1">{s.action}</div>
              </div>
            );
          })}
        </div>
        {sc.calibration_on_unseen_days && (
          <p className="text-[9px] text-gray-500 mt-2">Calibration on unseen days: actual outcome inside the 10–90% band {pct(sc.calibration_on_unseen_days.q10_q90_coverage)} of the time (target 80%). Hit-rate probabilities are base rates — they did not beat a constant in testing.</p>
        )}
      </Section>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {/* News */}
        <Section icon={<Newspaper className="size-3" />} title="News & market reaction (context only)">
          {(d.news || []).length === 0 && <p className="text-[10px] text-gray-500">No high-impact items in the last 18 h.</p>}
          <ul className="space-y-1">{(d.news || []).slice(0, 6).map((n: Any, i: number) => (
            <li key={i} className="text-[10px]">
              <div className="flex items-center gap-1">
                <span className={n.polarity > 0 ? 'text-emerald-400' : n.polarity < 0 ? 'text-red-400' : 'text-gray-400'}>{n.polarity > 0 ? '▲' : n.polarity < 0 ? '▼' : '•'}</span>
                <span className="text-gray-500">{String(n.published_at).slice(11, 16)}</span>
                <span className="text-gray-500">[{n.category} · {num(n.impact)}]</span>
                {reactionBadge(n.reaction)}
              </div>
              <div className="text-gray-300">{n.url ? <a href={n.url} target="_blank" rel="noreferrer" className="hover:underline">{n.title}</a> : n.title}</div>
              <div className="text-[9px] text-gray-600">{n.source}</div>
            </li>
          ))}</ul>
        </Section>

        {/* Events + risk */}
        <div className="space-y-3">
          <Section icon={<CalendarClock className="size-3" />} title="Scheduled events">
            {(d.events || []).length === 0 && <p className="text-[10px] text-gray-500">None in the next 30 h.</p>}
            <ul>{(d.events || []).map((e: Any, i: number) => (
              <li key={i} className="text-[10px] text-gray-300">{e.impact === 'HIGH' ? '⚠️' : '•'} {e.name} <span className="text-gray-500">({e.minutes_away >= 0 ? `in ${Math.round(e.minutes_away / 60)}h` : `${-e.minutes_away} min ago`}{e.verified === false ? ', date unverified' : ''})</span></li>
            ))}</ul>
          </Section>
          <Section icon={<ShieldAlert className="size-3" />} title="Risk state">
            <div className="grid grid-cols-2 gap-1 text-[10px] text-gray-300">
              <div>Equity ₹{risk.equity?.toLocaleString('en-IN')}</div><div>P&L today ₹{risk.pnl_today}</div>
              <div>Trades today {risk.trades_today}</div><div>Loss streak {risk.loss_streak_today}/{risk.limits?.max_consec_losses}</div>
              <div>Drawdown {risk.drawdown_pct}% / {risk.limits?.max_drawdown_pct}%</div><div>Max risk/trade ₹{risk.max_risk_per_trade_rs}</div>
            </div>
            {risk.halted && <p className="text-[10px] text-red-400 mt-1">TRADING HALTED: {(risk.halt_reasons || []).join('; ')}</p>}
          </Section>
        </div>
      </div>

      {/* Exit advisor */}
      <Section icon={<LogOut className="size-3" />} title="Exit advisor (if you hold the plan's position)">
        <div className="flex items-center gap-2 text-[10px]">
          <span className="text-gray-500">Your NIFTY level at entry</span>
          <input value={entrySpot} onChange={(e) => setEntrySpot(e.target.value)} placeholder={String(d.spot)}
            className="w-24 bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-gray-200 font-mono" />
          <Button size="sm" variant="outline" className="h-6 text-[10px] border-gray-700 text-gray-300" onClick={checkPosition}>Check position</Button>
        </div>
        {advice && (
          <div className="mt-2 text-[10px]">
            <span className="font-bold text-amber-300">{advice.action}</span>
            {advice.new_stop != null && <span className="text-gray-400"> · stop → {advice.new_stop}</span>}
            <ul>{(advice.reasons || []).map((r: string, i: number) => <li key={i} className="text-gray-400">• {r}</li>)}</ul>
          </div>
        )}
      </Section>

      <p className="text-[9px] text-gray-600 flex items-center gap-1"><TrendingDown className="size-3" />Decision support, not investment advice. BUY appears only for setups with a validated out-of-sample edge; today none qualifies.</p>
    </div>
  );
}
