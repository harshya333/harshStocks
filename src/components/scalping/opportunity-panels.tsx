'use client';
// Sections 3 (live CE/PE opportunities + strategy validation status) and 6 (entry / target / stop-loss + paper ticket).
import React, { useState } from 'react';
import { Ban, FlaskConical, Loader2 } from 'lucide-react';
import type { BoardRow, ScalpOverview, ScalpResearch } from './types';
import { Empty, Section, Stat, estCharges, fmtNum, fmtRs, signColor } from './ui';

export function OpportunitiesPanel({ o }: { o: ScalpOverview }) {
  const s = o.strategy;
  const rd = s.research_data;
  return (
    <Section n={3} title="Live CE and PE Opportunities"
      right={<span className="rounded-md border border-gray-700 bg-gray-800 px-1.5 py-0.5 text-[10px] text-gray-300">NO TRADE</span>}>
      <div className="flex items-start gap-3 rounded-lg border border-gray-700 bg-gray-950/50 px-3 py-3">
        <Ban className="mt-0.5 size-5 shrink-0 text-gray-400" />
        <div>
          <div className="text-sm font-semibold text-gray-100">No valid scalping opportunity</div>
          <div className="text-[11px] text-gray-400">{o.opportunities.reason}</div>
        </div>
      </div>
      <div className="mt-4">
        <div className="mb-2 flex items-center gap-2 text-[11px] font-semibold text-gray-300">
          <FlaskConical className="size-3.5 text-sky-400" /> Strategy validation — {s.stage_name ?? (s.active_strategy?.join(', ') || '—')}
        </div>
        <ol className="space-y-1.5">
          {s.gates.map((g) => {
            const cur = g.stage === s.stage;
            return (
              <li key={g.stage} className={`flex gap-2 rounded-md px-2 py-1.5 text-[11px] ${cur ? 'bg-sky-500/10 text-sky-200' : 'text-gray-500'}`}>
                <span className={`mt-px flex size-4 shrink-0 items-center justify-center rounded-full border text-[9px] ${cur ? 'border-sky-400 text-sky-300' : 'border-gray-700'}`}>{g.stage}</span>
                <span><span className={cur ? 'font-semibold' : 'text-gray-400'}>{g.name}</span> — {g.rule}</span>
              </li>
            );
          })}
        </ol>
        {s.message && <p className="mt-2 text-[11px] text-gray-500">{s.message}</p>}
        {s.research && <ResearchTable r={s.research} />}
        {rd?.real_1min_option_candles != null && (
          <p className="mt-1 text-[10px] text-gray-500">
            Research data on hand: {rd.real_1min_option_candles.toLocaleString('en-IN')} real 1-min option candles ({rd.from} → {rd.to}).
          </p>
        )}
      </div>
    </Section>
  );
}

const STATUS_CLS: Record<string, string> = { PASS: 'text-emerald-400', FAIL: 'text-red-400', 'NOT PROVEN': 'text-amber-300' };

function ResearchTable({ r }: { r: ScalpResearch }) {
  return (
    <div className="mt-3 space-y-2">
      {r.blocks.map((b) => (
        <div key={b.label} className="rounded-lg border border-gray-800 bg-gray-950/40 p-2">
          <div className="mb-1 px-1 text-[11px] font-semibold text-gray-300">
            {b.label} — {b.n_days} sessions ({b.days?.[0]} → {b.days?.[1]})
          </div>
          <div className="-mx-2 overflow-x-auto px-2">
            <table className="w-full min-w-[440px] text-[10px]">
              <thead>
                <tr className="text-gray-500">
                  <th className="px-1 py-1 text-left font-medium">Idea</th>
                  <th className="px-1 text-right font-medium">Trades</th>
                  <th className="px-1 text-right font-medium">Pts/trade</th>
                  <th className="px-1 text-right font-medium">PF</th>
                  <th className="px-1 text-right font-medium">250-day model</th>
                  <th className="px-1 text-left font-medium">Result</th>
                </tr>
              </thead>
              <tbody>
                {b.rows.map((x) => (
                  <tr key={x.id} className="border-t border-gray-800/70 font-mono tabular-nums" title={`Failed: ${x.failed_checks.join(' · ') || 'none'} · p=${x.p ?? '—'}`}>
                    <td className="px-1 py-1 font-sans text-gray-300">{x.id} {x.title}</td>
                    <td className="px-1 text-right text-gray-400">{x.n ?? '—'}</td>
                    <td className={`px-1 text-right ${signColor(x.exp_pts)}`}>{x.exp_pts != null ? x.exp_pts.toFixed(2) : '—'}</td>
                    <td className="px-1 text-right text-gray-400">{x.pf != null ? x.pf.toFixed(2) : '—'}</td>
                    <td className={`px-1 text-right ${signColor(x.model_exp_pts)}`}>{x.model_exp_pts != null ? `${x.model_exp_pts.toFixed(2)} (n ${x.model_n})` : '—'}</td>
                    <td className={`px-1 font-sans font-semibold ${STATUS_CLS[x.status] ?? 'text-gray-400'}`}>{x.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-1 px-1 text-[10px] text-gray-500">
            Random entries: {b.random_baseline_exp_pts != null ? b.random_baseline_exp_pts.toFixed(2) : '—'} pts/trade (the cost of scalping without an edge).
          </div>
        </div>
      ))}
      <div className="px-1 text-[10px] text-gray-500">
        Points per unit, net of spread and all charges. Pass rules were fixed before testing ({r.doc}). Hover a row for failed checks.
      </div>
    </div>
  );
}

export function TradeLevelsPanel({ o, row, onOpened }: { o: ScalpOverview; row: BoardRow | null; onOpened: () => void }) {
  const [lots, setLots] = useState(1);
  const [tgt, setTgt] = useState('');
  const [stp, setStp] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const lot = o.config.lot;
  const qty = lots * lot;
  const ask = row?.ask ?? null;
  const canTrade = !!row && row.live && ask != null && row.bid != null && o.market.live;
  const tPts = parseFloat(tgt), sPts = parseFloat(stp);
  const outcome = (exitPx: number) => (ask != null ? (exitPx - ask) * qty - estCharges(ask, exitPx, qty) : null);

  async function submit() {
    if (!row) return;
    setBusy(true); setMsg(null);
    try {
      const r = await fetch('/api/scalp/paper/open', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: row.token, lots, target_pts: tPts > 0 ? tPts : null, stop_pts: sPts > 0 ? sPts : null }),
      });
      const j = await r.json();
      if (j.ok) { setMsg({ ok: true, text: `Paper BUY ${j.symbol} ×${lots} filled at ask ₹${fmtNum(j.fill)}` }); onOpened(); }
      else setMsg({ ok: false, text: j.error || j.detail || 'Refused' });
    } catch (e: any) {
      setMsg({ ok: false, text: String(e?.message || e) });
    } finally { setBusy(false); }
  }

  return (
    <Section n={6} title="Entry Price, Target and Stop-Loss">
      <Empty title="Strategy levels: none">
        No entry, target or stop is suggested — there is no validated scalping strategy. Levels below are only for a paper trade you choose yourself.
      </Empty>
      <div className="mt-4 rounded-lg border border-gray-800 bg-gray-950/40 p-3">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-[11px] font-semibold text-gray-300">Manual paper ticket <span className="font-normal text-gray-500">(separate from strategy validation)</span></span>
          <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">PAPER</span>
        </div>
        {!row ? <div className="text-[11px] text-gray-500">Select a contract in the option board (section 5).</div> : (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Stat label="Contract" value={<span className={row.type === 'CE' ? 'text-emerald-400' : 'text-red-400'}>{fmtNum(row.strike, 0)} {row.type}</span>} sub={row.expiry} />
              <Stat label="Entry = live ask" value={fmtNum(ask)} sub={`bid ${fmtNum(row.bid)} · spread ${fmtNum(row.spread)}`} />
              <Stat label="Break-even bid (1 lot)" value={fmtNum(row.breakeven_exit_bid)} sub="bid needed to net ₹0 after charges" />
              <Stat label="Quantity" value={`${qty}`} sub={`${lots} lot × ${lot}`} />
            </div>
            <div className="mt-3 grid grid-cols-3 gap-2">
              <label className="text-[10px] text-gray-500">Lots
                <input type="number" min={1} max={o.config.max_lots} value={lots} onChange={(e) => setLots(Math.max(1, Math.min(o.config.max_lots, parseInt(e.target.value || '1', 10))))}
                  className="mt-1 w-full rounded-md border border-gray-700 bg-gray-900 px-2 py-1 font-mono text-[12px] text-white" />
              </label>
              <label className="text-[10px] text-gray-500">Target (+pts, optional)
                <input type="number" min={0} step={0.5} value={tgt} onChange={(e) => setTgt(e.target.value)} placeholder="none"
                  className="mt-1 w-full rounded-md border border-gray-700 bg-gray-900 px-2 py-1 font-mono text-[12px] text-white" />
              </label>
              <label className="text-[10px] text-gray-500">Stop (−pts, optional)
                <input type="number" min={0} step={0.5} value={stp} onChange={(e) => setStp(e.target.value)} placeholder="none"
                  className="mt-1 w-full rounded-md border border-gray-700 bg-gray-900 px-2 py-1 font-mono text-[12px] text-white" />
              </label>
            </div>
            {ask != null && (tPts > 0 || sPts > 0) && (
              <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
                {tPts > 0 && <div>Target premium <span className="font-mono text-white">{fmtNum(ask + tPts)}</span> → net <span className={`font-mono ${signColor(outcome(ask + tPts))}`}>{fmtRs(outcome(ask + tPts))}</span></div>}
                {sPts > 0 && <div>Stop premium <span className="font-mono text-white">{fmtNum(ask - sPts)}</span> → net <span className={`font-mono ${signColor(outcome(ask - sPts))}`}>{fmtRs(outcome(ask - sPts))}</span></div>}
              </div>
            )}
            <div className="mt-3 flex items-center gap-3">
              <button disabled={!canTrade || busy} onClick={submit}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[12px] font-semibold ${canTrade && !busy
                  ? (row.type === 'CE' ? 'bg-emerald-600 hover:bg-emerald-500' : 'bg-red-600 hover:bg-red-500') + ' text-white' : 'cursor-not-allowed bg-gray-800 text-gray-500'}`}>
                {busy && <Loader2 className="size-3 animate-spin" />}Paper BUY {row.type} at ask
              </button>
              {!canTrade && <span className="text-[10px] text-red-300">Disabled: quote is not live.</span>}
            </div>
            <p className="mt-2 text-[10px] text-gray-500">
              Fills at the live ask, exits at the live bid; brokerage, STT, exchange, SEBI, GST and stamp duty are charged. Open
              positions are force-closed at {o.config.force_exit}. Entries {o.config.entry_window[0]}–{o.config.entry_window[1]}. No broker order is ever sent.
            </p>
          </>
        )}
        {msg && <div className={`mt-2 rounded-md px-2 py-1.5 text-[11px] ${msg.ok ? 'bg-emerald-500/10 text-emerald-300' : 'bg-red-500/10 text-red-300'}`}>{msg.text}</div>}
      </div>
    </Section>
  );
}
