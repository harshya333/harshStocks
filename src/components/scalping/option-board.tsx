'use client';
// Sections 4 (strike & expiry selection) and 5 (premium, IV, Greeks, liquidity) — live tick data only.
import React, { useMemo } from 'react';
import type { BoardRow, ScalpBoard } from './types';
import { Empty, Section, fmtCompact, fmtNum, fmtSigned, signColor } from './ui';

const LIQ: Record<string, string> = {
  TIGHT: 'text-emerald-400 bg-emerald-500/10', OK: 'text-yellow-300 bg-yellow-500/10', WIDE: 'text-red-400 bg-red-500/10',
};

export function ExpirySelector({ board, expiry, onExpiry }: { board: ScalpBoard; expiry: string | null; onExpiry: (e: string) => void }) {
  if (!board.available || !board.expiries.length) {
    return <Section n={4} title="Option Strike and Expiry Selection"><Empty title="No live contracts">{board.reason}</Empty></Section>;
  }
  return (
    <Section n={4} title="Option Strike and Expiry Selection"
      right={<span className="text-[10px] text-gray-500">ATM {fmtNum(board.atm, 0)} · spot {fmtNum(board.spot)}</span>}>
      <div className="grid gap-2 sm:grid-cols-2">
        {board.expiries.map((e) => (
          <button key={e.expiry} onClick={() => onExpiry(e.expiry)}
            className={`rounded-lg border px-3 py-2 text-left transition-colors ${expiry === e.expiry ? 'border-sky-500/50 bg-sky-500/10' : 'border-gray-800 bg-gray-950/40 hover:border-gray-700'}`}>
            <div className="flex items-center justify-between">
              <span className="font-mono text-sm font-semibold text-white">{e.expiry}</span>
              {e.is_expiry_day && <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300">EXPIRY TODAY</span>}
            </div>
            <div className="mt-0.5 text-[11px] text-gray-400">{e.dte_days} calendar day{e.dte_days === 1 ? '' : 's'} to expiry · forward {fmtNum(e.forward, 1)}</div>
            <div className="text-[10px] text-gray-500">forward from {e.forward_source}</div>
          </button>
        ))}
      </div>
      <p className="mt-3 text-[11px] text-gray-500">
        Strikes shown: ATM ± 2 (the contracts streamed live). Click a row in the board below to load it into the paper ticket.
        No strike is recommended — there is no validated scalping strategy yet.
      </p>
    </Section>
  );
}

function Row({ r, selected, onSelect }: { r: BoardRow; selected: boolean; onSelect: (r: BoardRow) => void }) {
  const tag = r.moneyness === 0 ? 'ATM' : r.moneyness > 0 ? `ITM${r.moneyness}` : `OTM${-r.moneyness}`;
  return (
    <tr onClick={() => onSelect(r)}
      className={`cursor-pointer border-t border-gray-800/70 font-mono tabular-nums transition-colors ${selected ? 'bg-sky-500/10' : 'hover:bg-gray-800/40'} ${r.live ? '' : 'opacity-50'}`}>
      <td className="py-1.5 pl-2 pr-2 text-left">
        <span className={r.type === 'CE' ? 'text-emerald-400' : 'text-red-400'}>{fmtNum(r.strike, 0)} {r.type}</span>
        <span className={`ml-1.5 text-[9px] ${r.moneyness === 0 ? 'text-sky-300' : 'text-gray-500'}`}>{tag}</span>
      </td>
      <td className="px-2 text-right text-white">{fmtNum(r.ltp)}</td>
      <td className={`px-2 text-right ${signColor(r.chg_pct)}`}>{fmtSigned(r.chg_pct, 1)}%</td>
      <td className="px-2 text-right text-gray-300">{fmtNum(r.bid)}</td>
      <td className="px-2 text-right text-gray-300">{fmtNum(r.ask)}</td>
      <td className="px-2 text-right">
        {fmtNum(r.spread)}
        {r.liquidity && <span className={`ml-1 rounded px-1 text-[9px] ${LIQ[r.liquidity]}`}>{r.liquidity}</span>}
      </td>
      <td className="px-2 text-right text-gray-300">{r.iv_pct != null ? `${fmtNum(r.iv_pct, 1)}%` : '—'}</td>
      <td className="px-2 text-right text-gray-300">{fmtNum(r.delta, 2)}</td>
      <td className="px-2 text-right text-gray-400">{r.gamma != null ? r.gamma.toFixed(4) : '—'}</td>
      <td className="px-2 text-right text-red-300">{fmtNum(r.theta_day, 1)}</td>
      <td className="px-2 text-right text-gray-400">{fmtNum(r.vega, 1)}</td>
      <td className="px-2 text-right text-gray-400">{fmtCompact(r.oi)}</td>
      <td className="px-2 text-right text-gray-400">{fmtCompact(r.volume)}</td>
      <td className="py-1.5 pl-2 pr-2 text-right text-[10px] text-gray-500">{r.age_sec != null ? `${r.age_sec.toFixed(1)}s` : '—'}</td>
    </tr>
  );
}

export function OptionBoard({ board, expiry, selected, onSelect }: {
  board: ScalpBoard; expiry: string | null; selected: string | null; onSelect: (r: BoardRow) => void;
}) {
  const rows = useMemo(() => board.rows.filter((r) => r.expiry === expiry), [board.rows, expiry]);
  const stale = rows.filter((r) => !r.live).length;
  return (
    <Section n={5} title="Option Premium, IV, Greeks and Liquidity"
      right={<span className="text-[10px] text-gray-500">{expiry ?? '—'} · {rows.length} contracts{stale ? ` · ${stale} not live` : ''}</span>}>
      {!board.available ? <Empty title="No live option quotes">{board.reason}</Empty> : (
        <>
          <div className="-mx-4 overflow-x-auto px-4">
            <table className="w-full min-w-[860px] text-[11px]">
              <thead>
                <tr className="text-[10px] uppercase tracking-wider text-gray-500">
                  <th className="py-1 pl-2 text-left font-medium">Contract</th>
                  <th className="px-2 text-right font-medium">LTP</th>
                  <th className="px-2 text-right font-medium">Chg</th>
                  <th className="px-2 text-right font-medium">Bid</th>
                  <th className="px-2 text-right font-medium">Ask</th>
                  <th className="px-2 text-right font-medium">Spread</th>
                  <th className="px-2 text-right font-medium">IV</th>
                  <th className="px-2 text-right font-medium">Delta</th>
                  <th className="px-2 text-right font-medium">Gamma</th>
                  <th className="px-2 text-right font-medium">Theta/day</th>
                  <th className="px-2 text-right font-medium">Vega</th>
                  <th className="px-2 text-right font-medium">OI</th>
                  <th className="px-2 text-right font-medium">Volume</th>
                  <th className="pr-2 text-right font-medium">Age</th>
                </tr>
              </thead>
              <tbody>{rows.map((r) => <Row key={r.token || r.symbol} r={r} selected={selected === r.token} onSelect={onSelect} />)}</tbody>
            </table>
          </div>
          <p className="mt-3 text-[10px] text-gray-500">
            IV and Greeks are computed from the live bid/ask mid ({board.iv_convention}). Theta in premium points per calendar day; vega per 1 IV point.
            {' '}{board.liquidity_note} Rows older than 5 s are dimmed and cannot be paper traded.
          </p>
        </>
      )}
    </Section>
  );
}
