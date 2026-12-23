'use client';

/**
 * NIFTY 50 Options — Scalping Dashboard (separate from the ATC dashboard at "/").
 * Data: /api/scalp/* → ML server /scalp/* → scalp_engine.py (own paper table, own analytics, own validation).
 * Shares only market data (tick stream, 1-min candles) with the rest of the app. Paper only — no broker orders.
 */
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft, RefreshCw, Zap } from 'lucide-react';
import { AppNav } from '@/components/app-nav';
import type { BoardRow, ScalpAnalytics, ScalpOverview, ScalpTrade } from '@/components/scalping/types';
import { Empty, LiveBadge } from '@/components/scalping/ui';
import { MarketOverview, MomentumPanel } from '@/components/scalping/market-panels';
import { ExpirySelector, OptionBoard } from '@/components/scalping/option-board';
import { OpportunitiesPanel, TradeLevelsPanel } from '@/components/scalping/opportunity-panels';
import { AnalyticsPanel, PnlPanel, PositionsPanel, TradeHistory } from '@/components/scalping/paper-panels';

const OVERVIEW_MS = 2000;
const SLOW_MS = 15000;
const STALE_AFTER_MS = 10000;

async function getJSON<T>(url: string): Promise<T | null> {
  try {
    const r = await fetch(url, { cache: 'no-store' });
    if (!r.ok) return null;
    return (await r.json()) as T;
  } catch {
    return null;
  }
}

export default function ScalpingDetailsPage() {
  const [ov, setOv] = useState<ScalpOverview | null>(null);
  const [trades, setTrades] = useState<ScalpTrade[]>([]);
  const [an, setAn] = useState<ScalpAnalytics | null>(null);
  const [lastOk, setLastOk] = useState<number>(0);
  const [failed, setFailed] = useState(false);
  const [now, setNow] = useState(Date.now());
  const [expiry, setExpiry] = useState<string | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const inflight = useRef(false);

  const loadOverview = useCallback(async () => {
    if (inflight.current) return;
    inflight.current = true;
    const o = await getJSON<ScalpOverview>('/api/scalp/overview');
    inflight.current = false;
    if (o && o.market) { setOv(o); setLastOk(Date.now()); setFailed(false); } else setFailed(true);
  }, []);

  const loadSlow = useCallback(async () => {
    const [t, a] = await Promise.all([
      getJSON<{ trades: ScalpTrade[] }>('/api/scalp/trades?limit=50'),
      getJSON<ScalpAnalytics>('/api/scalp/analytics'),
    ]);
    if (t) setTrades(t.trades || []);
    setAn(a && 'manual' in a ? a : null);
  }, []);

  const refreshAll = useCallback(() => { loadOverview(); loadSlow(); }, [loadOverview, loadSlow]);

  useEffect(() => {
    refreshAll();
    const a = setInterval(loadOverview, OVERVIEW_MS);
    const b = setInterval(loadSlow, SLOW_MS);
    const c = setInterval(() => setNow(Date.now()), 1000);
    return () => { clearInterval(a); clearInterval(b); clearInterval(c); };
  }, [refreshAll, loadOverview, loadSlow]);

  // default expiry = nearest listed; keep the user's choice while it is still listed
  useEffect(() => {
    const ex = ov?.board.expiries.map((e) => e.expiry) ?? [];
    if (ex.length && (!expiry || !ex.includes(expiry))) setExpiry(ex[0]);
  }, [ov, expiry]);

  const selectedRow: BoardRow | null = useMemo(
    () => (token && ov ? ov.board.rows.find((r) => r.token === token) ?? null : null), [ov, token]);

  const dataAgeMs = lastOk ? now - lastOk : Infinity;
  const dashStale = !ov || dataAgeMs > STALE_AFTER_MS;

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      <header className="sticky top-0 z-50 border-b border-gray-800 bg-gray-900/80 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <Zap className="size-5 text-sky-400" />
            <div>
              <h1 className="text-lg font-bold tracking-tight">NIFTY 50 Scalping — Research &amp; Details</h1>
              <p className="text-[11px] text-gray-500">CE / PE buying only · paper trading · independent of ATC</p>
            </div>
            <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">PAPER</span>
          </div>
          <div className="flex items-center gap-3">
            <Link href="/scalping" className="inline-flex items-center gap-1 text-[11px] text-gray-400 hover:text-white"><ArrowLeft className="size-3" />Back to signal</Link>
            <AppNav />
            <LiveBadge live={!dashStale && !!ov?.market.live} label={dashStale ? 'NO DATA' : ov?.market.live ? 'LIVE' : 'STALE'} />
            <span className="hidden text-[10px] text-gray-500 sm:inline">server {ov?.server_time.slice(11) ?? '—'}</span>
            <button onClick={refreshAll} className="rounded-md border border-gray-700 p-1.5 text-gray-400 hover:bg-gray-800" aria-label="Refresh">
              <RefreshCw className="size-3" />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-4 px-4 py-5">
        {dashStale && (
          <Empty tone="red" title={failed ? 'ML server unreachable — nothing on this page is real-time' : 'Waiting for data…'}>
            {lastOk ? `Last successful update ${Math.round(dataAgeMs / 1000)} s ago.` : 'No data received yet.'} The dashboard never shows old values as live; it keeps retrying every 2 s.
          </Empty>
        )}
        {!ov ? null : (
          <div className={`grid gap-4 lg:grid-cols-3 ${dashStale ? 'pointer-events-none opacity-50' : ''}`}>
            <div className="min-w-0 lg:col-span-2"><MarketOverview m={ov.market} /></div>
            <div className="min-w-0 lg:row-span-2"><OpportunitiesPanel o={ov} /></div>
            <div className="min-w-0 lg:col-span-2"><MomentumPanel m={ov.momentum} /></div>
            <div className="min-w-0 lg:col-span-3"><ExpirySelector board={ov.board} expiry={expiry} onExpiry={setExpiry} /></div>
            <div className="min-w-0 lg:col-span-3"><OptionBoard board={ov.board} expiry={expiry} selected={token} onSelect={(r) => setToken(r.token)} /></div>
            <div className="min-w-0 lg:col-span-1"><TradeLevelsPanel o={ov} row={selectedRow} onOpened={refreshAll} /></div>
            <div className="min-w-0 lg:col-span-2"><PositionsPanel o={ov} onChanged={refreshAll} /></div>
            <div className="min-w-0 lg:col-span-3"><PnlPanel o={ov} a={an} /></div>
            <div className="min-w-0 lg:col-span-3"><TradeHistory trades={trades} /></div>
            <div className="min-w-0 lg:col-span-3"><AnalyticsPanel a={an} /></div>
          </div>
        )}
        <footer className="pb-6 text-center text-[10px] text-gray-600">
          Scalping engine is separate from ATC: own signals (none yet), own paper trades, own analytics and validation. No broker orders are ever placed.
        </footer>
      </main>
    </div>
  );
}
