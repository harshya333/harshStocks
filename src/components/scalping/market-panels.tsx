'use client';
// Sections 1 (market overview) and 2 (direction & momentum — descriptive only).
import React from 'react';
import { ArrowDownRight, ArrowUpRight } from 'lucide-react';
import type { ScalpMarket, ScalpMomentum } from './types';
import { Empty, LiveBadge, Section, Stat, fmtNum, fmtSigned, signColor } from './ui';

export function MarketOverview({ m }: { m: ScalpMarket }) {
  const up = (m.chg_pts ?? 0) >= 0;
  return (
    <Section n={1} title="NIFTY 50 Live Market Overview" right={<LiveBadge live={m.live} age={m.age_sec} />}>
      {m.note && <div className="mb-3"><Empty title="Not real-time" tone="red">{m.note}</Empty></div>}
      <div className="flex flex-wrap items-end gap-x-8 gap-y-3">
        <div>
          <div className="text-[10px] uppercase tracking-wider text-gray-500">NIFTY 50 spot</div>
          <div className={`font-mono text-3xl font-bold tabular-nums ${m.live ? 'text-white' : 'text-gray-500'}`}>{fmtNum(m.spot)}</div>
          <div className={`flex items-center gap-1 font-mono text-sm ${signColor(m.chg_pts)}`}>
            {up ? <ArrowUpRight className="size-3.5" /> : <ArrowDownRight className="size-3.5" />}
            {fmtSigned(m.chg_pts)} ({fmtSigned(m.chg_pct)}%)
          </div>
        </div>
        <div className="grid flex-1 grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
          <Stat label="Open" value={fmtNum(m.day_open)} />
          <Stat label="High / Low" value={<>{fmtNum(m.day_high, 0)} / {fmtNum(m.day_low, 0)}</>} />
          <Stat label="India VIX" value={fmtNum(m.vix)} sub={m.vix_chg_pct != null ? `${fmtSigned(m.vix_chg_pct)}%` : undefined} />
          <Stat label="Futures basis" value={fmtSigned(m.basis)} sub="input only — futures never traded" />
        </div>
      </div>
      <div className="mt-3 text-[10px] text-gray-500">Exchange time {m.exchange_time?.slice(11) ?? '—'} · prev close {fmtNum(m.prev_close)}</div>
    </Section>
  );
}

function Move({ label, pts, atr }: { label: string; pts?: number | null; atr?: number }) {
  return <Stat label={label} value={<span className={signColor(pts)}>{fmtSigned(pts, 1)}</span>} sub={atr != null ? `${fmtSigned(atr, 1)} × ATR` : 'pts'} />;
}

export function MomentumPanel({ m }: { m: ScalpMomentum }) {
  if (!m.available) {
    return <Section n={2} title="Market Direction and Momentum"><Empty title="No momentum data">{m.reason}</Empty></Section>;
  }
  const trend = (m.ema9_1m ?? 0) > (m.ema21_1m ?? 0) ? 'above' : 'below';
  return (
    <Section n={2} title="Market Direction and Momentum"
      right={<LiveBadge live={!!m.fresh} label={m.fresh ? `bar ${m.last_bar}` : `OLD bar ${m.last_bar}`} />}>
      {m.note && <div className="mb-3"><Empty title="Momentum is not current" tone="red">{m.note}</Empty></div>}
      <div className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
        <Move label="From open" pts={m.from_open_pts} />
        <Move label="Last 1 min" pts={m.ret_1m_pts} />
        <Move label="Last 5 min" pts={m.ret_5m_pts} atr={m.ret_5m_atr} />
        <Move label="Last 15 min" pts={m.ret_15m_pts} atr={m.ret_15m_atr} />
        <Move label="Last 30 min" pts={m.ret_30m_pts} />
        <Stat label="1-min ATR (14)" value={fmtNum(m.atr_1m_pts, 1)} sub="pts per minute bar" />
        <Stat label="EMA 9 vs 21 (1-min)" value={<span className={trend === 'above' ? 'text-emerald-400' : 'text-red-400'}>9 {trend} 21</span>}
          sub={`${fmtNum(m.ema9_1m, 0)} / ${fmtNum(m.ema21_1m, 0)}`} />
        <Stat label="Same-direction 1-min closes" value={<span className={signColor(m.consecutive_1m_closes)}>{fmtSigned(m.consecutive_1m_closes, 0)}</span>} />
        <Stat label="Realised vol (30 min)" value={m.realised_vol_30m_pct != null ? `${fmtNum(m.realised_vol_30m_pct, 1)}%` : '—'} sub="annualised" />
        <Stat label="Position in day range" value={m.pos_in_day_range_pct != null ? `${fmtNum(m.pos_in_day_range_pct, 0)}%` : '—'} sub={`range ${fmtNum(m.day_range_pts, 0)} pts`} />
        <Stat label="Futures vs VWAP" value={<span className={signColor(m.fut_vs_vwap_pts)}>{fmtSigned(m.fut_vs_vwap_pts, 1)}</span>}
          sub={m.fut_vwap ? `VWAP ${fmtNum(m.fut_vwap, 0)} · input only` : 'no futures volume yet'} />
        <Stat label="Source" value={<span className="text-gray-300">{m.source === 'ONE_MINUTE_TICK' ? 'tick bars' : 'Angel 1-min'}</span>} sub={`${m.bars} bars today`} />
      </div>
      <p className="mt-3 rounded-md bg-gray-950/50 px-3 py-2 text-[11px] text-gray-400">
        Descriptive numbers only — they are <span className="text-gray-200">not</span> a buy/sell signal. Scalping signals appear only after a strategy passes validation.
      </p>
    </Section>
  );
}
