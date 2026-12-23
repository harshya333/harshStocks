'use client';

import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { Progress } from '@/components/ui/progress';
import {
  TrendingUp, TrendingDown, RefreshCw, ArrowUpRight, ArrowDownRight,
  Minus, XCircle, Radio, Target, Zap, Clock, Activity, AlertTriangle,
  CircleDot, Lock, Unlock, CheckCircle2, Shield, Flame, Timer, Eye,
  BarChart3,
} from 'lucide-react';
import { io, Socket } from 'socket.io-client';
import { MLSignalPanel, MLSignalData } from '@/components/ml-signal-panel';
import { DecisionPanel } from '@/components/decision-panel';
import { AppNav } from '@/components/app-nav';

// ─── Types ───────────────────────────────────────────────────────────────────

interface OIAnalysis {
  pcr: number; pcr_label: string; max_pain: number;
  support: number; resistance: number; support_oi: number; resistance_oi: number;
  total_ce_oi: number; total_pe_oi: number;
  smart_money: string; smart_money_strength: number;
  india_vix: number | null; vix_signal: string; oi_score: number;
  top_ce_oi: Array<{ strike: number; oi: number; oiChg: number; ltp: number }>;
  top_pe_oi: Array<{ strike: number; oi: number; oiChg: number; ltp: number }>;
}

interface OptionsSignal {
  symbol: string; index_price: number; change_percent: number; atm_strike: number;
  expiry: string; lot_size: number; ce_symbol: string; pe_symbol: string;
  call: OptionSide; put: OptionSide; signal: string; overall_score: number;
  confidence: number; days_to_expiry: number; scalping_mode: boolean;
  trade_locked: boolean; is_stable: boolean; is_confluence: boolean;
  intraday_momentum: string; entry_confirmed: boolean;
  consecutive_bullish: number; consecutive_bearish: number;
  indicators: Record<string, any>; reasons: string[]; timestamp: number; data_source: string;
  oi_analysis: OIAnalysis | null; oi_confluence: boolean;
}

interface OptionSide {
  ltp: number; action: string; entry: number; target: number; stop_loss: number;
  risk_reward: number; potential_profit_pct: number; potential_loss_pct: number;
  expected_profit: number; expected_loss: number; signal_strength: string;
  hold_time: string; reasons: string[]; price_source: string; net_change: number; pct_change: number;
}

interface PriceUpdate {
  index_price: number; change_percent: number; high?: number; low?: number;
  ce_ltp: number; pe_ltp: number; ce_source: string; pe_source: string; timestamp: number;
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

function formatINR(v: number): string {
  if (v == null) return '—';
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 0, maximumFractionDigits: 2 }).format(v);
}
function formatPercent(v: number): string { return v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`; }
function getScoreColor(s: number): string {
  if (s >= 40) return 'bg-emerald-500'; if (s >= 15) return 'bg-emerald-600';
  if (s >= -15) return 'bg-yellow-500'; if (s >= -40) return 'bg-red-600'; return 'bg-red-500';
}
function formatOI(oi: number): string {
  if (oi >= 10000000) return `${(oi / 10000000).toFixed(1)}Cr`;
  if (oi >= 100000) return `${(oi / 100000).toFixed(1)}L`;
  if (oi >= 1000) return `${(oi / 1000).toFixed(1)}K`;
  return String(oi);
}

function getPriceSourceLabel(source: string): { text: string; color: string } {
  switch (source) {
    case 'angel_one': return { text: 'LIVE', color: 'text-emerald-400' };
    case 'live_ltp': return { text: 'REAL-TIME LTP', color: 'text-emerald-300' };
    case 'angel_one_daily': return { text: 'Daily', color: 'text-yellow-400' };
    case '1min_candle': return { text: '1-MIN', color: 'text-yellow-400' };
    case 'black_scholes': return { text: 'EST', color: 'text-red-400' };
    default: return { text: source || '—', color: 'text-gray-500' };
  }
}

async function apiFetch<T>(url: string, opts?: RequestInit): Promise<T | null> {
  try { const r = await fetch(url, { ...opts, signal: AbortSignal.timeout(45000) }); if (!r.ok) return null; return await r.json() as T; } catch { return null; }
}

// ─── Components ──────────────────────────────────────────────────────────────

function ScoreBar({ score }: { score: number }) {
  const pct = ((score + 100) / 200) * 100;
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-[10px] text-gray-500"><span>-100</span><span className="text-gray-400 font-semibold">Score: {score}</span><span>+100</span></div>
      <div className="relative h-1.5 w-full rounded-full bg-gray-800">
        <div className="absolute left-1/2 top-0 bottom-0 w-px bg-gray-600 z-10" />
        <div className={`absolute top-0 h-full rounded-full transition-all duration-500 ${getScoreColor(score)}`} style={{ left: `${Math.min(pct, 50)}%`, width: `${Math.abs(pct - 50)}%` }} />
      </div>
    </div>
  );
}

function PriceRow({ label, value, color, suffix }: { label: string; value: number; color: string; suffix?: string }) {
  return (
    <div className="flex justify-between items-center">
      <span className="text-[11px] text-gray-500">{label}</span>
      <div className="flex items-center gap-1.5">
        <span className={`text-sm font-mono font-semibold ${color}`}>{formatINR(value)}</span>
        {suffix && <span className={`text-[9px] font-mono ${color}`}>{suffix}</span>}
      </div>
    </div>
  );
}

function OptionSideCard({ side, type, accent, lotSize }: { side: OptionSide; type: string; accent: string; lotSize: number }) {
  const isActive = side.action !== 'AVOID';
  const isGreen = accent === 'emerald';
  return (
    <div className={`rounded-xl border p-4 ${isActive ? (isGreen ? 'bg-emerald-500/5 border-emerald-500/20' : 'bg-red-500/5 border-red-500/20') : 'bg-gray-800/30 border-gray-700/50'}`}>
      <div className="flex items-center justify-between mb-2">
        <span className={`text-[10px] font-bold uppercase tracking-widest ${isActive ? (isGreen ? 'text-emerald-400' : 'text-red-400') : 'text-gray-500'}`}>ATM {type}</span>
        {isActive ? (
          <div className="flex gap-1">
            {(side as any).paper && <Badge className="text-[10px] px-2 py-0.5 bg-amber-500/15 text-amber-300 border border-amber-500/30">PAPER</Badge>}
            <Badge className={`text-[10px] px-2 py-0.5 ${isGreen ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30' : 'bg-red-500/15 text-red-400 border border-red-500/30'}`}>{side.signal_strength} BUY</Badge>
          </div>
        ) : (
          <Badge className="text-[10px] px-2 py-0.5 bg-gray-700/50 text-gray-500 border border-gray-600/30">AVOID</Badge>
        )}
      </div>
      <div className="flex items-end gap-2 mb-3">
        <div className="text-2xl font-bold font-mono text-white">{formatINR(side.ltp)}</div>
      </div>
      {isActive ? (
        <>
          <div className="space-y-2">
            <PriceRow label="Entry" value={side.entry} color="text-white" />
            {side.target > 0
              ? <PriceRow label="Target" value={side.target} color="text-emerald-400" suffix={`(+${side.potential_profit_pct}%)`} />
              : <div className="flex justify-between items-center"><span className="text-[11px] text-gray-500">Target</span><span className="text-[11px] font-semibold text-emerald-400">{side.hold_time || 'Hold to 15:10'}</span></div>}
            <PriceRow label="Stop Loss" value={side.stop_loss} color="text-red-400" suffix={`(-${side.potential_loss_pct}%)`} />
          </div>
          <div className="mt-3 pt-3 border-t border-gray-700/50">
            <div className="flex justify-between text-[10px] mb-2">
              <span className="text-gray-500">Risk:Reward</span>
              <span className={side.risk_reward >= 1.5 ? 'text-emerald-400' : 'text-yellow-400'}>{side.risk_reward > 0 ? `1:${side.risk_reward.toFixed(2)}` : 'trend hold (no fixed target)'}</span>
            </div>
            <div className="flex justify-between items-center text-[10px]">
              <span className="text-emerald-400 font-semibold">{side.expected_profit > 0 ? `+${side.expected_profit.toLocaleString('en-IN')}` : 'open upside'}</span>
              <span className="text-red-400 font-semibold">-{side.expected_loss.toLocaleString('en-IN')}</span>
            </div>
          </div>
          {side.reasons.length > 0 && (
            <div className="mt-3 space-y-1">
              {side.reasons.slice(0, 3).map((r, i) => (
                <div key={i} className="text-[9px] text-gray-400 flex items-center gap-1">
                  <CheckCircle2 className="size-2.5 text-emerald-500 flex-shrink-0" />{r}
                </div>
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="text-center py-3"><div className="text-lg font-mono text-gray-600">{formatINR(side.ltp)}</div><div className="text-[10px] text-gray-600">No signal</div></div>
      )}
    </div>
  );
}

function TradeLockBanner({ onClose }: { onClose: () => void }) {
  const [elapsed, setElapsed] = useState('0:00');
  useEffect(() => { const i = setInterval(() => { const s = Math.floor((Date.now() - tradeLockStart) / 1000); setElapsed(`${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`); }, 1000); return () => clearInterval(i); }, []);
  return (
    <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 space-y-3">
      <div className="flex items-center gap-2">
        <Lock className="size-4 text-amber-400" />
        <span className="text-sm font-bold text-amber-300">TRADE LOCKED — Waiting for Execution</span>
        <span className="text-[10px] text-amber-500 font-mono ml-auto">{elapsed}</span>
      </div>
      <p className="text-[11px] text-gray-400">Signal is locked. No new trades until you close this one. Prices update in real-time.</p>
      <p className="text-[10px] text-gray-500">Your lock is saved in this browser for today, so switching to Scalping or refreshing keeps it. ATC&apos;s 30-trade paper validation is counted automatically by the server, with or without your lock.</p>
      <Button variant="outline" size="sm" className="border-red-500/30 text-red-400 hover:bg-red-500/10 text-xs w-full" onClick={onClose}>
        <Unlock className="size-3 mr-1" /> Close Trade & Unlock
      </Button>
    </div>
  );
}

// Track lock start time at module level
let tradeLockStart = 0;

// The lock is the user's own record of a trade they took. It is kept in this browser for the trading day so it
// survives switching to the Scalping page or a refresh. (ATC's 30-trade paper validation is recorded automatically
// by the server in option_paper_trades — it does not depend on this lock.)
const LOCK_KEY = 'atc_trade_lock_v1';
interface StoredLock { day: string; lockedAt: number; signal: OptionsSignal }
function todayIST(): string {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
}
function loadLock(): StoredLock | null {
  try {
    const raw = window.localStorage.getItem(LOCK_KEY);
    if (!raw) return null;
    const l = JSON.parse(raw) as StoredLock;
    if (!l || !l.signal || l.day !== todayIST()) { window.localStorage.removeItem(LOCK_KEY); return null; }
    return l;
  } catch { return null; }
}
function saveLock(l: StoredLock) {
  try { window.localStorage.setItem(LOCK_KEY, JSON.stringify(l)); } catch { /* storage unavailable: lock lives in memory only */ }
}
function clearLock() {
  try { window.localStorage.removeItem(LOCK_KEY); } catch { /* ignore */ }
}

function SignalConfirmBanner({ signal, score, confidence, onConfirm, onDismiss }: { signal: string; score: number; confidence: number; onConfirm: () => void; onDismiss: () => void }) {
  const isBull = signal.includes('CALL');
  return (
    <div className={`rounded-xl border p-4 space-y-3 ${isBull ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-red-500/30 bg-red-500/5'}`}>
      <div className="flex items-center gap-2">
        <Shield className={`size-4 ${isBull ? 'text-emerald-400' : 'text-red-400'}`} />
        <span className={`text-sm font-bold ${isBull ? 'text-emerald-300' : 'text-red-300'}`}>NEW SIGNAL DETECTED — Confirm?</span>
      </div>
      <div className="flex items-center gap-3 text-[11px]">
        <Badge className={isBull ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30' : 'bg-red-500/15 text-red-400 border border-red-500/30'}>{signal.replace('_', ' ')}</Badge>
        <span className="text-gray-400">Score: {score}</span>
        <span className="text-gray-400">Conf: {confidence}%</span>
      </div>
      <div className="flex gap-2">
        <Button size="sm" className={`flex-1 text-xs ${isBull ? 'bg-emerald-600 hover:bg-emerald-500 text-white' : 'bg-red-600 hover:bg-red-500 text-white'}`} onClick={onConfirm}>
          <CheckCircle2 className="size-3 mr-1" /> Confirm Trade
        </Button>
        <Button variant="outline" size="sm" className="flex-1 text-xs border-gray-700 text-gray-400" onClick={onDismiss}>
          <XCircle className="size-3 mr-1" /> Dismiss
        </Button>
      </div>
    </div>
  );
}

// ─── Main App ────────────────────────────────────────────────────────────────

export default function Home() {
  const [optNifty, setOptNifty] = useState<OptionsSignal | null>(null);
  const [livePrice, setLivePrice] = useState<PriceUpdate | null>(null);
  const [isUpdating, setIsUpdating] = useState(true);
  const [lastUpdate, setLastUpdate] = useState('');
  const [lastPriceUpdate, setLastPriceUpdate] = useState('');
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [tradeLocked, setTradeLocked] = useState(false);
  const [pendingSignal, setPendingSignal] = useState<OptionsSignal | null>(null);
  const [confirmedSignal, setConfirmedSignal] = useState<OptionsSignal | null>(null);
  const [mlSignal, setMlSignal] = useState<MLSignalData | null>(null);
  const [mlLoading, setMlLoading] = useState(false);
  const socketRef = useRef<Socket | null>(null);
  const priceAnimRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [priceFlash, setPriceFlash] = useState<'up' | 'down' | null>(null);

  const tradeLockedRef = useRef(false);
  const confirmedSignalRef = useRef<OptionsSignal | null>(null);
  tradeLockedRef.current = tradeLocked;
  confirmedSignalRef.current = confirmedSignal;
  const lastIndexPrice = useRef(0);
  const [feedLive, setFeedLive] = useState(false);
  const [feedNote, setFeedNote] = useState('CHECKING');
  useEffect(() => {
    const check = async () => {
      const s = await apiFetch<any>('/api/ml-signal?ep=data-status');
      if (!s) { setFeedLive(false); setFeedNote('ML OFFLINE'); return; }
      setFeedLive(!!s.data_fresh);
      setFeedNote(s.data_fresh ? 'LIVE' : s.session_today === false ? 'MARKET CLOSED' : !s.market_open ? 'MARKET CLOSED' : `STALE ${Math.round(s.stale_minutes ?? 0)}m`);
    };
    check(); const i = setInterval(check, 30000); return () => clearInterval(i);
  }, []);

  const fetchMLSignal = useCallback(async () => {
    setMlLoading(true);
    try {
      const ml = await apiFetch<MLSignalData>('/api/ml-signal');  // V12: never bypass time/stale-data guards
      if (ml) setMlSignal(ml);
    } catch {
      /* ML server offline */
    } finally {
      setMlLoading(false);
    }
  }, []);

  const fetchSignal = useCallback(async () => {
    setIsUpdating(true);
    try {
      const n = await apiFetch<OptionsSignal>('/api/signal-proxy/options-signal/NIFTY');
      if (n) {
        setOptNifty(n);
        setLastUpdate(new Date().toLocaleTimeString('en-IN'));
        setFetchError(null);
        // Auto-confirm if stable and not locked
        if (!tradeLockedRef.current && n.signal !== 'AVOID' && n.is_stable && !confirmedSignalRef.current) {
          setPendingSignal(n);
        } else if (n.signal === 'AVOID') {
          setPendingSignal(null);
        }
      }
    } catch { setFetchError('Failed'); } finally { setIsUpdating(false); }
  }, []);

  // Restore a lock taken earlier today (survives page switches / refresh)
  useEffect(() => {
    const l = loadLock();
    if (l) {
      setConfirmedSignal(l.signal);
      setTradeLocked(true);
      setPendingSignal(null);
      tradeLockStart = l.lockedAt;
    }
  }, []);

  const closeTrade = useCallback(async () => {
    await apiFetch('/api/signal-proxy/trade-reset', { method: 'POST', headers: { 'Content-Type': 'application/json' } });
    clearLock();
    setTradeLocked(false);
    setConfirmedSignal(null);
    setPendingSignal(null);
    tradeLockStart = 0;
  }, []);

  const confirmTrade = useCallback(() => {
    if (pendingSignal) {
      setConfirmedSignal(pendingSignal);
      setTradeLocked(true);
      tradeLockStart = Date.now();
      saveLock({ day: todayIST(), lockedAt: tradeLockStart, signal: pendingSignal });
      setPendingSignal(null);
    }
  }, [pendingSignal]);

  const dismissSignal = useCallback(() => { setPendingSignal(null); }, []);

  // WebSocket for real-time prices (connect once, no state dependencies)
  useEffect(() => {
    // V13: the price-stream socket only exists behind the Caddy proxy (port 81) with the
    // mini-service running; elsewhere it retried forever. Polling covers prices otherwise.
    if (typeof window !== 'undefined' && window.location.port !== '81') return;
    const socket = io('/?XTransformPort=3100', {
      transports: ['websocket', 'polling'],
      reconnection: true,
      reconnectionAttempts: Infinity,
      reconnectionDelay: 2000,
      reconnectionDelayMax: 10000,
      timeout: 10000,
    });
    socketRef.current = socket;

    socket.on('connect', () => console.log('[WS] Connected to price stream'));
    socket.on('connect_error', (err) => console.warn('[WS] Connection error:', err.message));
    socket.on('disconnect', (reason) => console.log('[WS] Disconnected:', reason));

    socket.on('prices', (data: PriceUpdate) => {
      setLivePrice(data);
      setLastPriceUpdate(new Date().toLocaleTimeString('en-IN'));
      // Flash animation based on price direction
      if (lastIndexPrice.current > 0) {
        if (data.index_price > lastIndexPrice.current) setPriceFlash('up');
        else if (data.index_price < lastIndexPrice.current) setPriceFlash('down');
      }
      lastIndexPrice.current = data.index_price;
      if (priceAnimRef.current) clearTimeout(priceAnimRef.current);
      priceAnimRef.current = setTimeout(() => setPriceFlash(null), 1000);
    });

    socket.on('signal', (data: OptionsSignal) => {
      setOptNifty(data);
      setLastUpdate(new Date().toLocaleTimeString('en-IN'));
      if (!tradeLockedRef.current && data.signal !== 'AVOID' && data.is_stable && !confirmedSignalRef.current) {
        setPendingSignal(data);
      } else if (data.signal === 'AVOID') {
        setPendingSignal(null);
      }
    });

    return () => { socket.disconnect(); socketRef.current = null; };
  }, []);

  // Initial signal fetch + fallback polling for both signals and prices
  useEffect(() => {
    fetchSignal();
    // Also fetch prices directly as backup
    const fetchPrices = async () => {
      const p = await apiFetch<PriceUpdate>('/api/signal-proxy/prices/NIFTY');
      if (p && p.index_price > 0) {
        setLivePrice(p);
        setLastPriceUpdate(new Date().toLocaleTimeString('en-IN'));
        if (lastIndexPrice.current > 0) {
          if (p.index_price > lastIndexPrice.current) setPriceFlash('up');
          else if (p.index_price < lastIndexPrice.current) setPriceFlash('down');
        }
        lastIndexPrice.current = p.index_price;
      }
    };

    if (!autoRefresh) return;

    // Initial ML fetch
    fetchMLSignal();

    // V9: Poll signals every 30s (was 15s, caused Angel One rate limits)
    const signalInterval = setInterval(() => {
      if (!socketRef.current?.connected) fetchSignal();
    }, 30000);

    // V9: Poll ML signal every 30s (was 20s, staggered with signal poll)
    const mlInterval = setInterval(() => {
      fetchMLSignal();
    }, 30000);

    // V9: Poll prices every 15s as backup (was 5s, too aggressive for Angel One)
    const priceInterval = setInterval(() => {
      if (!socketRef.current?.connected) fetchPrices();
    }, 15000);

    return () => { clearInterval(signalInterval); clearInterval(priceInterval); clearInterval(mlInterval); };
  }, [fetchSignal, fetchMLSignal, autoRefresh]);

  const displayData = confirmedSignal || optNifty;
  const displayIndexPrice = livePrice?.index_price || displayData?.index_price || 0;
  const displayChange = livePrice?.change_percent || displayData?.change_percent || 0;
  const displayCeLtp = livePrice?.ce_ltp || displayData?.call?.ltp || 0;
  const displayPeLtp = livePrice?.pe_ltp || displayData?.put?.ltp || 0;

  return (
    <div className="min-h-screen flex flex-col bg-gray-950 text-white">
      {/* Header */}
      <header className="border-b border-gray-800 bg-gray-900/80 backdrop-blur-sm sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Radio className="size-5 text-emerald-400" />
            <div>
              <h1 className="text-lg font-bold tracking-tight">NIFTY Options — ATC Dashboard</h1>
              <p className="text-[11px] text-gray-500">Afternoon Trend Continuation · paper validation</p>
            </div>
            <div className="hidden md:block ml-2"><AppNav /></div>
          </div>
          <div className="flex items-center gap-2">
            {/* V13: only say LIVE when the candle feed is actually fresh */}
            <span className="relative flex size-2">{feedLive && <span className="absolute inset-0 rounded-full bg-emerald-400 animate-ping opacity-75" />}<span className={`relative rounded-full size-2 ${feedLive ? 'bg-emerald-500' : 'bg-red-500'}`} /></span>
            <span className={`font-medium text-[10px] ${feedLive ? 'text-emerald-400' : 'text-red-400'}`}>{feedLive ? 'LIVE' : feedNote}</span>
            <button onClick={() => setAutoRefresh(!autoRefresh)} className={`flex items-center gap-1 text-[10px] px-2 py-1 rounded-md border transition-colors ${autoRefresh ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400' : 'bg-gray-800 border-gray-700 text-gray-500'}`}>
              <CircleDot className="size-3" />{socketRef.current?.connected ? 'Live' : 'Poll'}
            </button>
            <div className="hidden sm:flex items-center gap-1 text-[10px] text-gray-500"><Clock className="size-3" />{lastPriceUpdate || '...'}</div>
            <Button variant="outline" size="sm" className="border-gray-700 text-gray-400 h-7 px-2" onClick={fetchSignal}>
              <RefreshCw className={`size-3 ${isUpdating ? 'animate-spin' : ''}`} />
            </Button>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-7xl mx-auto w-full px-4 py-5 space-y-4">
        <div className="md:hidden"><AppNav /></div>
        {/* Live Price Ticker */}
        <div className={`rounded-xl border bg-gray-900/80 p-4 flex items-center justify-between ${priceFlash === 'up' ? 'border-emerald-500/30' : priceFlash === 'down' ? 'border-red-500/30' : 'border-gray-800'}`}>
          <div className="flex items-center gap-4">
            <div>
              <div className="text-[10px] text-gray-500 uppercase tracking-wider">NIFTY 50</div>
              <div className={`text-3xl font-bold font-mono transition-colors ${priceFlash === 'up' ? 'text-emerald-400' : priceFlash === 'down' ? 'text-red-400' : 'text-white'}`}>
                {formatINR(displayIndexPrice)}
              </div>
            </div>
            <div>
              <span className={`text-sm font-semibold font-mono ${displayChange >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                {formatPercent(displayChange)}
              </span>
              {displayChange >= 0 ? <ArrowUpRight className="inline size-3 text-emerald-400 ml-1" /> : <ArrowDownRight className="inline size-3 text-red-400 ml-1" />}
            </div>
          </div>
          <div className="flex items-center gap-6">
            <div className="text-center">
              <div className="text-[9px] text-gray-500 uppercase">CE LTP</div>
              <div className="text-lg font-bold font-mono text-emerald-400">{formatINR(displayCeLtp)}</div>
            </div>
            <div className="text-center">
              <div className="text-[9px] text-gray-500 uppercase">PE LTP</div>
              <div className="text-lg font-bold font-mono text-red-400">{formatINR(displayPeLtp)}</div>
            </div>
            {livePrice?.high ? (
              <div className="hidden sm:block text-center">
                <div className="text-[9px] text-gray-500 uppercase">High / Low</div>
                <div className="text-xs font-mono text-gray-400">{formatINR(livePrice.high ?? 0)} / {formatINR(livePrice.low ?? 0)}</div>
              </div>
            ) : null}
          </div>
        </div>

        {/* Trade Lock Banner */}
        {tradeLocked && <TradeLockBanner onClose={closeTrade} />}

        {/* Pending Signal Confirmation */}
        {pendingSignal && !tradeLocked && (
          <SignalConfirmBanner signal={pendingSignal.signal} score={pendingSignal.overall_score} confidence={pendingSignal.confidence} onConfirm={confirmTrade} onDismiss={dismissSignal} />
        )}

        {/* Signal Card */}
        {displayData && (
          <div className={`rounded-2xl border bg-gray-900 p-5 overflow-hidden relative ${displayData.signal !== 'AVOID' ? (displayData.signal.includes('CALL') ? 'border-emerald-500/25' : 'border-red-500/25') : 'border-gray-800'}`}>
            {displayData.signal !== 'AVOID' && <div className={`absolute top-0 left-0 right-0 h-1 ${displayData.signal.includes('CALL') ? 'bg-gradient-to-r from-emerald-500 to-emerald-400/30' : 'bg-gradient-to-r from-red-500 to-red-400/30'}`} />}

            <div className="flex items-center justify-between gap-2 mb-4">
              <div className="flex items-center gap-2">
                <h2 className="text-xl font-bold text-white">Signal</h2>
                <span className="flex items-center gap-1 px-2.5 py-1 rounded-lg border text-[11px] font-bold uppercase tracking-wider bg-gray-800 border-gray-700 text-gray-300">
                  {displayData.signal === 'AVOID' ? <Minus className="size-3" /> : displayData.signal.includes('CALL') ? <TrendingUp className="size-3 text-emerald-400" /> : <TrendingDown className="size-3 text-red-400" />}
                  {displayData.signal.replace(/_/g, ' ')}
                </span>
              </div>
              <div className="flex items-center gap-2">
                {displayData.is_confluence && <Badge className="bg-purple-500/15 text-purple-400 border border-purple-500/30 text-[9px]"><Shield className="size-2.5 mr-1" />Confluence</Badge>}
                {displayData.is_stable && <Badge className="bg-blue-500/15 text-blue-400 border border-blue-500/30 text-[9px]"><Eye className="size-2.5 mr-1" />Stable</Badge>}
                {displayData.entry_confirmed && <Badge className="bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 text-[9px]"><CheckCircle2 className="size-2.5 mr-1" />Confirmed</Badge>}
              </div>
            </div>

            <div className="mb-4"><ScoreBar score={displayData.overall_score} /></div>

            <div className="flex items-center gap-4 mb-4 text-[10px]">
              <span className="text-gray-400">Confidence: <span className="text-white font-semibold">{displayData.confidence}%</span></span>
              <span className="text-gray-400">Momentum: <span className={displayData.intraday_momentum?.includes('up') ? 'text-emerald-400' : displayData.intraday_momentum?.includes('down') ? 'text-red-400' : 'text-gray-300'}>{displayData.intraday_momentum || 'neutral'}</span></span>
              {displayData.consecutive_bullish >= 2 && <span className="text-emerald-400"><Flame className="inline size-3" /> {displayData.consecutive_bullish} bullish candles</span>}
              {displayData.consecutive_bearish >= 2 && <span className="text-red-400"><Flame className="inline size-3" /> {displayData.consecutive_bearish} bearish candles</span>}
            </div>

            <div className="grid grid-cols-2 gap-3 mb-4">
              <OptionSideCard side={{ ...displayData.call, ltp: displayCeLtp }} type="CE" accent={displayData.signal.includes('CALL') && displayData.signal !== 'AVOID' ? 'emerald' : 'gray'} lotSize={displayData.lot_size} />
              <OptionSideCard side={{ ...displayData.put, ltp: displayPeLtp }} type="PE" accent={displayData.signal.includes('PUT') && displayData.signal !== 'AVOID' ? 'red' : 'gray'} lotSize={displayData.lot_size} />
            </div>

            {/* Signal Reasons */}
            {displayData.reasons?.length > 0 && (
              <div className="rounded-lg bg-gray-800/50 p-3">
                <div className="text-[10px] text-gray-500 uppercase tracking-wider mb-2">Signal Reasons <span className="normal-case text-gray-600">(first line = ML engine; the rest are legacy rule-engine indicators — unvalidated context)</span></div>
                <div className="flex flex-wrap gap-1.5">
                  {displayData.reasons.slice(0, 8).map((r, i) => (
                    <Badge key={i} variant="outline" className="text-[9px] border-gray-700 text-gray-400 font-normal">{r}</Badge>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Loading skeleton */}
        {!displayData && (
          <div className="rounded-2xl border border-gray-800 bg-gray-900 p-5 space-y-4">
            <Skeleton className="h-6 w-40 bg-gray-800" />
            <div className="grid grid-cols-2 gap-4"><Skeleton className="h-56 rounded-xl bg-gray-800" /><Skeleton className="h-56 rounded-xl bg-gray-800" /></div>
          </div>
        )}

        {/* OI Analysis Panel */}
        {displayData?.oi_analysis && (
          <OIAnalysisPanel oi={displayData.oi_analysis} oiConfluence={displayData.oi_confluence} />
        )}

        {/* V13 Decision Support */}
        <DecisionPanel />

        {/* ML Signal Panel */}
        <MLSignalPanel ml={mlSignal} loading={mlLoading} />

        {/* Info Cards */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <InfoCard icon={<Zap className="size-4 text-emerald-400" />} label="Intraday RSI" value={displayData?.indicators?.intraday_rsi != null ? displayData.indicators.intraday_rsi.toFixed(1) : (displayData?.indicators?.rsi != null ? displayData.indicators.rsi.toFixed(1) : '—')} />
          <InfoCard icon={<Activity className="size-4 text-blue-400" />} label="ADX" value={displayData?.indicators?.adx != null ? displayData.indicators.adx.toFixed(1) : '—'} />
          <InfoCard icon={<Target className="size-4 text-purple-400" />} label="ATM Strike" value={displayData?.atm_strike ? ("₹" + displayData.atm_strike.toLocaleString("en-IN")) : "—"} />
          <InfoCard icon={<Timer className="size-4 text-amber-400" />} label="Expiry" value={displayData?.days_to_expiry != null ? (displayData.days_to_expiry + " days") : (displayData?.expiry || "—")} />
        </div>
      </main>

      <footer className="border-t border-gray-800 bg-gray-900/50 mt-auto">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between text-[10px] text-gray-600">
          <span>v6.0 · Multi-Tier ML Ensemble (LGB+XGB+CatBoost) + Confluence · Paper Trading</span>
          <span className="flex items-center gap-1"><AlertTriangle className="size-3" /> For educational purposes only</span>
        </div>
      </footer>
    </div>
  );
}

function InfoCard({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="rounded-lg border border-gray-800 bg-gray-900/50 p-3 flex items-center gap-3">
      {icon}
      <div><div className="text-[9px] text-gray-500 uppercase">{label}</div><div className="text-sm font-mono font-semibold text-white">{value}</div></div>
    </div>
  );
}

function OIAnalysisPanel({ oi, oiConfluence }: { oi: OIAnalysis; oiConfluence: boolean }) {
  const pcrColor = oi.pcr >= 1.2 ? 'emerald' : oi.pcr < 0.7 ? 'red' : 'amber';
  const pcrPct = Math.min(oi.pcr / 2.5, 1) * 100;
  const smartMoneyColor = oi.smart_money.toLowerCase().includes('bull') ? 'emerald' : oi.smart_money.toLowerCase().includes('bear') ? 'red' : 'gray';
  const vixColor = oi.india_vix != null ? (oi.india_vix > 18 ? 'red' : oi.india_vix < 13 ? 'emerald' : 'amber') : 'gray';

  return (
    <div className="rounded-2xl border border-gray-800 bg-gray-900 p-4 space-y-3">
      {/* Panel Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <BarChart3 className="size-4 text-blue-400" />
          <h3 className="text-sm font-bold text-white">OI Analysis</h3>
          <Badge className="bg-blue-500/15 text-blue-400 border border-blue-500/30 text-[9px] px-1.5">Score: {oi.oi_score}</Badge>
        </div>
        {oiConfluence && (
          <Badge className="bg-purple-500/15 text-purple-400 border border-purple-500/30 text-[9px]">
            <Shield className="size-2.5 mr-1" />OI Confluence
          </Badge>
        )}
      </div>

      {/* Row 1: PCR Meter + Smart Money / VIX */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {/* PCR Meter */}
        <div className="rounded-lg bg-gray-800/50 p-3">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[10px] text-gray-500 uppercase tracking-wider">Put-Call Ratio</span>
            <Badge className={`text-[9px] px-1.5 py-0 ${pcrColor === 'emerald' ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30' : pcrColor === 'red' ? 'bg-red-500/15 text-red-400 border border-red-500/30' : 'bg-amber-500/15 text-amber-400 border border-amber-500/30'}`}>
              {oi.pcr_label}
            </Badge>
          </div>
          <div className="text-2xl font-bold font-mono text-white mb-2">{oi.pcr.toFixed(2)}</div>
          <div className="relative h-2 w-full rounded-full bg-gray-700 overflow-hidden">
            <div className="absolute left-1/2 top-0 bottom-0 w-px bg-gray-600 z-10" />
            <div className={`h-full rounded-full transition-all duration-500 ${pcrColor === 'emerald' ? 'bg-emerald-500' : pcrColor === 'red' ? 'bg-red-500' : 'bg-amber-500'}`} style={{ left: `${Math.min(pcrPct, 50)}%`, width: `${Math.abs(pcrPct - 50)}%` }} />
          </div>
          <div className="flex justify-between text-[9px] text-gray-600 mt-1">
            <span>0</span><span>0.7</span><span>1.0</span><span>1.2</span><span>2.5+</span>
          </div>
        </div>

        {/* Smart Money + VIX */}
        <div className="rounded-lg bg-gray-800/50 p-3 space-y-2.5">
          {/* Smart Money */}
          <div>
            <div className="text-[10px] text-gray-500 uppercase tracking-wider mb-1.5">Smart Money</div>
            <div className="flex items-center gap-2">
              <Badge className={`text-[10px] px-2 py-0.5 ${smartMoneyColor === 'emerald' ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30' : smartMoneyColor === 'red' ? 'bg-red-500/15 text-red-400 border border-red-500/30' : 'bg-gray-700/50 text-gray-400 border border-gray-600/30'}`}>
                {smartMoneyColor === 'emerald' ? <TrendingUp className="size-3 mr-1" /> : smartMoneyColor === 'red' ? <TrendingDown className="size-3 mr-1" /> : <Minus className="size-3 mr-1" />}
                {oi.smart_money}
              </Badge>
              <span className="text-[10px] text-gray-400">Strength: <span className={`font-semibold ${smartMoneyColor === 'emerald' ? 'text-emerald-400' : smartMoneyColor === 'red' ? 'text-red-400' : 'text-gray-300'}`}>{oi.smart_money_strength}%</span></span>
            </div>
          </div>
          {/* India VIX */}
          <div>
            <div className="text-[10px] text-gray-500 uppercase tracking-wider mb-1.5">India VIX</div>
            {oi.india_vix != null ? (
              <div className="flex items-center gap-2">
                <span className={`text-lg font-bold font-mono ${vixColor === 'red' ? 'text-red-400' : vixColor === 'emerald' ? 'text-emerald-400' : 'text-amber-400'}`}>{oi.india_vix.toFixed(2)}</span>
                <Badge className={`text-[9px] px-1.5 py-0 ${vixColor === 'red' ? 'bg-red-500/15 text-red-400 border border-red-500/30' : vixColor === 'emerald' ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30' : 'bg-amber-500/15 text-amber-400 border border-amber-500/30'}`}>
                  {oi.vix_signal}
                </Badge>
              </div>
            ) : (
              <span className="text-xs text-gray-600">N/A</span>
            )}
          </div>
        </div>
      </div>

      {/* Row 2: Support → Resistance with Max Pain */}
      <div className="rounded-lg bg-gray-800/50 p-3">
        <div className="text-[10px] text-gray-500 uppercase tracking-wider mb-2">Key Levels</div>
        <div className="flex items-center gap-2 flex-wrap">
          {/* Support */}
          <div className="flex items-center gap-1.5 bg-emerald-500/10 border border-emerald-500/20 rounded-lg px-3 py-2">
            <TrendingUp className="size-3.5 text-emerald-400" />
            <div>
              <div className="text-[9px] text-emerald-500">Support</div>
              <div className="text-sm font-mono font-bold text-emerald-400">{oi.support}</div>
            </div>
            <div className="ml-1.5 pl-1.5 border-l border-emerald-500/20">
              <div className="text-[9px] text-emerald-500/70">PE OI</div>
              <div className="text-[11px] font-mono text-emerald-300">{formatOI(oi.support_oi)}</div>
            </div>
          </div>

          {/* Arrow + Max Pain in middle */}
          <div className="flex items-center gap-2">
            <ArrowUpRight className="size-3 text-gray-600" />
            <div className="text-center">
              <div className="text-[9px] text-gray-500">Max Pain</div>
              <div className="text-sm font-mono font-bold text-amber-400">{oi.max_pain}</div>
            </div>
            <ArrowUpRight className="size-3 text-gray-600" />
          </div>

          {/* Resistance */}
          <div className="flex items-center gap-1.5 bg-red-500/10 border border-red-500/20 rounded-lg px-3 py-2">
            <TrendingDown className="size-3.5 text-red-400" />
            <div>
              <div className="text-[9px] text-red-500">Resistance</div>
              <div className="text-sm font-mono font-bold text-red-400">{oi.resistance}</div>
            </div>
            <div className="ml-1.5 pl-1.5 border-l border-red-500/20">
              <div className="text-[9px] text-red-500/70">CE OI</div>
              <div className="text-[11px] font-mono text-red-300">{formatOI(oi.resistance_oi)}</div>
            </div>
          </div>

          {/* Total OI info */}
          <div className="flex items-center gap-3 ml-auto text-[10px] text-gray-500">
            <span>CE: <span className="text-red-400 font-mono">{formatOI(oi.total_ce_oi)}</span></span>
            <span>PE: <span className="text-emerald-400 font-mono">{formatOI(oi.total_pe_oi)}</span></span>
          </div>
        </div>
      </div>

      {/* Row 3: Top OI Strikes Table */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {/* Top CE OI */}
        <div className="rounded-lg bg-gray-800/50 p-3">
          <div className="flex items-center gap-1.5 mb-2">
            <div className="size-1.5 rounded-full bg-red-400" />
            <span className="text-[10px] text-gray-500 uppercase tracking-wider font-semibold">Top CE OI Strikes</span>
          </div>
          <div className="max-h-48 overflow-y-auto">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="text-[9px] text-gray-600 uppercase">
                  <th className="text-left pb-1.5 font-medium">Strike</th>
                  <th className="text-right pb-1.5 font-medium">OI</th>
                  <th className="text-right pb-1.5 font-medium">OI Chg</th>
                  <th className="text-right pb-1.5 font-medium">LTP</th>
                </tr>
              </thead>
              <tbody>
                {oi.top_ce_oi?.slice(0, 5).map((row, i) => (
                  <tr key={i} className="border-t border-gray-700/30">
                    <td className="py-1.5 font-mono font-semibold text-white">{row.strike}</td>
                    <td className="py-1.5 text-right font-mono text-red-400">{formatOI(row.oi)}</td>
                    <td className={`py-1.5 text-right font-mono ${row.oiChg >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                      {row.oiChg >= 0 ? '+' : ''}{formatOI(row.oiChg)}
                    </td>
                    <td className="py-1.5 text-right font-mono text-gray-300">{row.ltp}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Top PE OI */}
        <div className="rounded-lg bg-gray-800/50 p-3">
          <div className="flex items-center gap-1.5 mb-2">
            <div className="size-1.5 rounded-full bg-emerald-400" />
            <span className="text-[10px] text-gray-500 uppercase tracking-wider font-semibold">Top PE OI Strikes</span>
          </div>
          <div className="max-h-48 overflow-y-auto">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="text-[9px] text-gray-600 uppercase">
                  <th className="text-left pb-1.5 font-medium">Strike</th>
                  <th className="text-right pb-1.5 font-medium">OI</th>
                  <th className="text-right pb-1.5 font-medium">OI Chg</th>
                  <th className="text-right pb-1.5 font-medium">LTP</th>
                </tr>
              </thead>
              <tbody>
                {oi.top_pe_oi?.slice(0, 5).map((row, i) => (
                  <tr key={i} className="border-t border-gray-700/30">
                    <td className="py-1.5 font-mono font-semibold text-white">{row.strike}</td>
                    <td className="py-1.5 text-right font-mono text-emerald-400">{formatOI(row.oi)}</td>
                    <td className={`py-1.5 text-right font-mono ${row.oiChg >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                      {row.oiChg >= 0 ? '+' : ''}{formatOI(row.oiChg)}
                    </td>
                    <td className="py-1.5 text-right font-mono text-gray-300">{row.ltp}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
