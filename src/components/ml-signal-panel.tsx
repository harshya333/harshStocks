'use client';

import React from 'react';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';
import { Skeleton } from '@/components/ui/skeleton';
import {
  Brain, Cpu, FlaskConical, CheckCircle2, XCircle,
  Wifi, WifiOff, TrendingUp, TrendingDown, Minus, Zap,
} from 'lucide-react';

export interface MLSignalData {
  available: boolean;
  signal?: 'BUY_CE' | 'BUY_PE' | 'NO_TRADE' | 'WAIT';
  confidence?: number;
  signal_quality?: 'HIGH' | 'MEDIUM' | 'GOOD' | 'LOW' | 'AVOID' | 'UNVALIDATED' | 'BUILDING';
  validated?: boolean;
  watch?: 'BUY_CE' | 'BUY_PE';
  candle_closed_at?: string;
  model_report?: { oos_auc_ce?: number; oos_auc_pe?: number; gate_reasons?: string[]; holdout_period?: string;
                   holdout?: { n: number; avg_net_pts: number; profit_factor: number; win_rate: number } };
  advice?: string;
  probabilities?: { NO_TRADE: number; BUY_CE: number; BUY_PE: number };
  dynamic_targets?: { target_pct: number; sl_pct: number; hold_time: string; vol_ratio: number };
  entry_premium?: number;
  target_price?: number;
  sl_price?: number;
  paper_mode?: boolean;
  model_version?: string;
  cv_precision_ce?: number;
  cv_precision_pe?: number;
  signal_confirmation?: {
    rsi_confirms: boolean | null;
    macd_confirms: boolean | null;
    candles_confirm: boolean | null;
    total: number;
    rsi_val?: number;
    adx_val?: number;
  };
  session_phase?: number;
  market_regime?: {
    regime: string;
    description: string;
    recommended_style: string;
    metrics?: { rsi_14: number; atr_pct: number; is_squeeze: boolean };
  };
  timestamp?: string;
  server_time?: string;
  _proxy_time?: string;
  predict_latency_ms?: number;
  detection_mode?: string;
  spot_price?: number;
  reason?: string;
}

function DataFreshnessIndicator({ data }: { data: MLSignalData }) {
  // V11: Use server_time (from ML server) or _proxy_time (from Next.js) for freshness
  // This fixes the "disconnected X min ago" issue — candle timestamp is naturally 0-5 min old
  // but server_time tells us when the server ACTUALLY processed the request
  // V13: "server answered" is NOT "data is live" — show STALE when the engine says so
  if ((data as any).stale) {
    return (
      <div className="flex items-center gap-1 text-[9px] px-1.5 py-0.5 rounded-full border bg-red-500/10 text-red-400 border-red-500/30">
        <WifiOff className="size-2.5" /><span>STALE DATA</span>
      </div>
    );
  }
  const serverTime = data.server_time || data._proxy_time;
  
  if (serverTime) {
    // Server responded recently = connected. Use server time for freshness.
    const serverTs = new Date(serverTime);
    const ageSec = Math.round((Date.now() - serverTs.getTime()) / 1000);
    
    // If server responded within last 2 minutes = definitely connected
    if (ageSec < 120) {
      return (
        <div className="flex items-center gap-1 text-[9px] px-1.5 py-0.5 rounded-full border bg-emerald-500/10 text-emerald-400 border-emerald-500/30">
          <Wifi className="size-2.5" />
          <span>LIVE</span>
        </div>
      );
    }
  }
  
  // Fallback: use candle timestamp (but with relaxed thresholds for 5-min candle system)
  const ts = data.timestamp;
  if (!ts) return null;
  
  const candleTs = new Date(ts.replace(' ', 'T'));
  const staleMins = Math.round((Date.now() - candleTs.getTime()) / 60000);
  
  // V11: 5-min candle system means data is naturally 0-5 mins behind
  // Fresh: within 15 min (3 candle cycles)
  // Stale: beyond 30 min (6 cycles = real disconnect during market hours)
  const isFresh = staleMins < 15;
  const isStale = staleMins >= 30;

  return (
    <div className={`flex items-center gap-1 text-[9px] px-1.5 py-0.5 rounded-full border ${isFresh
        ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
        : isStale
          ? 'bg-red-500/10 text-red-400 border-red-500/30 animate-pulse'
          : 'bg-amber-500/10 text-amber-400 border-amber-500/30'
      }`}>
      {isFresh ? <Wifi className="size-2.5" /> : <WifiOff className="size-2.5" />}
      <span>{isFresh ? 'LIVE' : isStale ? `STALE ${staleMins}m` : `${staleMins}m ago`}</span>
    </div>
  );
}

export function MLSignalPanel({ ml, loading }: { ml: MLSignalData | null; loading: boolean }) {
  if (loading && !ml) {
    return (
      <div className="rounded-2xl border border-purple-500/20 bg-gray-900 p-4">
        <div className="flex items-center gap-2 mb-3">
          <Cpu className="size-4 text-purple-400 animate-pulse" />
          <span className="text-sm font-bold text-white">ML Ensemble Engine</span>
          <Badge className="text-[9px] bg-purple-500/15 text-purple-400 border border-purple-500/30">Loading...</Badge>
        </div>
        <Skeleton className="h-16 bg-gray-800" />
      </div>
    );
  }

  if (!ml) return null;

  if (!ml.available) {
    return (
      <div className="rounded-2xl border border-gray-700/50 bg-gray-900/50 p-4">
        <div className="flex items-center gap-2">
          <Brain className="size-4 text-gray-500" />
          <span className="text-sm font-semibold text-gray-500">ML Engine</span>
          <Badge className="text-[9px] bg-gray-700 text-gray-400 border border-gray-600">OFFLINE</Badge>
        </div>
        <p className="text-[11px] text-gray-500 mt-2">
          Start ML Server: <code className="text-purple-400">python -m ml_pipeline.api_server</code>
        </p>
      </div>
    );
  }

  const sig = ml.signal || 'NO_TRADE';
  const qual = ml.signal_quality || 'AVOID';
  const conf = ml.confidence || 0;
  const isCE = sig === 'BUY_CE';
  const isPE = sig === 'BUY_PE';
  const isActive = isCE || isPE;

  const qualBadgeClass =
    qual === 'HIGH' ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30' :
      qual === 'MEDIUM' ? 'bg-blue-500/15 text-blue-400 border-blue-500/30' :
        qual === 'GOOD' ? 'bg-cyan-500/15 text-cyan-400 border-cyan-500/30' :
          qual === 'LOW' ? 'bg-amber-500/15 text-amber-400 border-amber-500/30' :
          qual === 'UNVALIDATED' ? 'bg-orange-500/15 text-orange-400 border-orange-500/30' :
          qual === 'BUILDING' ? 'bg-blue-500/15 text-blue-300 border-blue-500/30' :
            'bg-gray-700 text-gray-400 border-gray-600';

  const sigColor = isCE ? 'text-emerald-400' : isPE ? 'text-red-400' : 'text-gray-400';
  const borderCol = isCE ? 'border-emerald-500/30 shadow-emerald-500/5 shadow-lg'
    : isPE ? 'border-red-500/30 shadow-red-500/5 shadow-lg'
      : 'border-purple-500/20';

  const confObj = ml.signal_confirmation;
  const probs = ml.probabilities;
  const dyn = ml.dynamic_targets;
  const regime = ml.market_regime;
  const detMode = ml.detection_mode;

  const regimeIcon =
    regime?.regime?.includes('BULL') ? <TrendingUp className="inline size-3 mr-1 text-emerald-400" /> :
      regime?.regime?.includes('BEAR') ? <TrendingDown className="inline size-3 mr-1 text-red-400" /> :
        regime?.regime?.includes('VOLATILE') ? <Zap className="inline size-3 mr-1 text-amber-400" /> :
          <Minus className="inline size-3 mr-1 text-gray-400" />;

  return (
    <div className={`rounded-2xl border bg-gray-900 p-4 space-y-3 ${borderCol}`}>

      {/* ── Header ── */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Brain className="size-4 text-purple-400" />
          <span className="text-sm font-bold text-white">ML Ensemble</span>
          <span className="text-[9px] px-1.5 py-0.5 rounded bg-gray-700/60 text-gray-300 border border-gray-600" title="V12 direction model tested negative in real option P&L (CE -4.1 / PE -2.0 pts per trade). The top signal follows the ATC option setup.">INFO ONLY — top signal uses ATC</span>
          {ml.paper_mode && (
            <Badge className="text-[9px] bg-amber-500/15 text-amber-400 border border-amber-500/30">
              <FlaskConical className="size-2.5 mr-1" />PAPER
            </Badge>
          )}
          <Badge className="text-[9px] bg-purple-500/15 text-purple-400 border border-purple-500/30">
            {ml.model_version || 'v3.1'}
          </Badge>
        </div>
        <div className="flex items-center gap-1.5">
          <DataFreshnessIndicator data={ml} />
          <Badge className={`text-[10px] px-2 py-0.5 border ${qualBadgeClass}`}>{qual}</Badge>
        </div>
      </div>

      {ml.validated === false && (
        <div className="rounded-lg border border-orange-500/30 bg-orange-500/5 p-2 text-[10px] text-orange-300">
          Model has NOT passed out-of-sample validation
          {ml.model_report?.holdout ? ` (holdout: ${ml.model_report.holdout.n} trades, ${ml.model_report.holdout.avg_net_pts >= 0 ? '+' : ''}${ml.model_report.holdout.avg_net_pts} pts/trade after costs)` : ''}.
          Signals are for paper trading only.
        </div>
      )}

      {/* ── Signal Display ── */}
      <div className={`rounded-xl p-3 border ${isCE ? 'bg-emerald-500/8 border-emerald-500/20' :
          isPE ? 'bg-red-500/8 border-red-500/20' :
            'bg-gray-800/50 border-gray-700/40'
        }`}>
        <div className="flex items-center justify-between">
          <div>
            <div className={`text-xl font-black font-mono tracking-tight ${sigColor}`}>
              {isCE ? '\u25B2 BUY CE' : isPE ? '\u25BC BUY PE' : sig === 'WAIT' && ml.watch ? `WATCH ${ml.watch === 'BUY_CE' ? 'CE' : 'PE'}` : '\u2014 NO TRADE'}
            </div>
            {ml.advice && (
              <p className="text-[10px] text-gray-400 mt-0.5">{ml.advice}</p>
            )}
            {ml.reason && (
              <p className="text-[10px] text-gray-500 mt-0.5">{ml.reason}</p>
            )}
            {/* V11: Show detection mode for active signals */}
            {isActive && detMode && (
              <span className="text-[9px] text-purple-400 font-mono">Mode: {detMode}</span>
            )}
          </div>
          <div className="text-right">
            <div className={`text-2xl font-black font-mono ${isActive ? sigColor : 'text-gray-500'}`}>
              {conf.toFixed(0)}<span className="text-sm font-normal">%</span>
            </div>
            <div className="text-[9px] text-gray-500">confidence</div>
          </div>
        </div>
        {isActive && (
          <Progress
            value={conf}
            className="h-1 mt-2 bg-gray-800"
          />
        )}
      </div>

      <div className="grid grid-cols-2 gap-2">
        {/* ── Probabilities ── */}
        {probs && (
          <div className="rounded-lg bg-gray-800/50 p-2.5">
            <div className="text-[9px] text-gray-500 uppercase tracking-wider mb-1.5">Model Probs</div>
            <div className="space-y-1">
              <div className="flex justify-between items-center">
                <span className="text-[10px] text-emerald-400">CE</span>
                <div className="flex items-center gap-1">
                  <div className="w-14 bg-gray-700 rounded-full h-1">
                    <div className="bg-emerald-500 h-1 rounded-full" style={{ width: `${Math.min(probs.BUY_CE, 100)}%` }} />
                  </div>
                  <span className="text-[10px] font-mono text-emerald-400 w-8 text-right">{probs.BUY_CE.toFixed(1)}%</span>
                </div>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-[10px] text-red-400">PE</span>
                <div className="flex items-center gap-1">
                  <div className="w-14 bg-gray-700 rounded-full h-1">
                    <div className="bg-red-500 h-1 rounded-full" style={{ width: `${Math.min(probs.BUY_PE, 100)}%` }} />
                  </div>
                  <span className="text-[10px] font-mono text-red-400 w-8 text-right">{probs.BUY_PE.toFixed(1)}%</span>
                </div>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-[10px] text-gray-400">NT</span>
                <div className="flex items-center gap-1">
                  <div className="w-14 bg-gray-700 rounded-full h-1">
                    <div className="bg-gray-500 h-1 rounded-full" style={{ width: `${Math.min(probs.NO_TRADE, 100)}%` }} />
                  </div>
                  <span className="text-[10px] font-mono text-gray-400 w-8 text-right">{probs.NO_TRADE.toFixed(1)}%</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ── Targets or Precision ── */}
        {dyn && isActive ? (
          <div className="rounded-lg bg-gray-800/50 p-2.5">
            <div className="text-[9px] text-gray-500 uppercase tracking-wider mb-1.5">ATR Targets</div>
            <div className="space-y-1">
              <div className="flex justify-between text-[10px]">
                <span className="text-emerald-400">Target</span>
                <span className="font-mono text-emerald-400">+{dyn.target_pct}%</span>
              </div>
              <div className="flex justify-between text-[10px]">
                <span className="text-red-400">Stop Loss</span>
                <span className="font-mono text-red-400">-{dyn.sl_pct}%</span>
              </div>
              <div className="flex justify-between text-[10px]">
                <span className="text-gray-400">Hold</span>
                <span className="font-mono text-gray-300">{dyn.hold_time}</span>
              </div>
            </div>
            {ml.entry_premium != null && ml.entry_premium > 0 && (
              <div className="mt-1.5 pt-1.5 border-t border-gray-700/50 space-y-0.5">
                <div className="flex justify-between text-[10px]">
                  <span className="text-gray-400">Entry &#x20B9;</span>
                  <span className="font-mono text-white">{ml.entry_premium.toFixed(2)}</span>
                </div>
                {ml.target_price != null && ml.target_price > 0 && (
                  <div className="flex justify-between text-[10px]">
                    <span className="text-emerald-400">{'\u2192'} Target &#x20B9;</span>
                    <span className="font-mono text-emerald-400">{ml.target_price.toFixed(2)}</span>
                  </div>
                )}
                {ml.sl_price != null && ml.sl_price > 0 && (
                  <div className="flex justify-between text-[10px]">
                    <span className="text-red-400">SL &#x20B9;</span>
                    <span className="font-mono text-red-400">{ml.sl_price.toFixed(2)}</span>
                  </div>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="rounded-lg bg-gray-800/50 p-2.5">
            <div className="text-[9px] text-gray-500 uppercase tracking-wider mb-1.5">Holdout hit rate</div>
            <div className="space-y-1">
              <div className="flex justify-between text-[10px]">
                <span className="text-emerald-400">CE</span>
                <span className={`font-mono ${(ml.cv_precision_ce || 0) >= 60 ? 'text-emerald-400' : 'text-amber-400'}`}>
                  {ml.cv_precision_ce ? `${ml.cv_precision_ce.toFixed(1)}%` : '--'}
                </span>
              </div>
              <div className="flex justify-between text-[10px]">
                <span className="text-red-400">PE</span>
                <span className={`font-mono ${(ml.cv_precision_pe || 0) >= 60 ? 'text-emerald-400' : 'text-amber-400'}`}>
                  {ml.cv_precision_pe ? `${ml.cv_precision_pe.toFixed(1)}%` : '--'}
                </span>
              </div>
              <div className="flex justify-between text-[10px]">
                <span className="text-gray-400">Phase</span>
                <span className="font-mono text-gray-300">
                  {ml.session_phase === 1 ? 'Opening' : ml.session_phase === 3 ? 'Closing' : 'Mid-Session'}
                </span>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* ── Market Regime ── */}
      {regime && (
        <div className="rounded-lg bg-gray-800/40 px-3 py-2 flex items-center justify-between">
          <div className="text-[10px] text-gray-400">
            {regimeIcon}
            <span className="font-semibold text-gray-300">{regime.regime?.replace(/_/g, ' ')}</span>
          </div>
          <span className="text-[9px] text-gray-500">{regime.recommended_style?.replace(/_/g, ' ')}</span>
        </div>
      )}

      {/* ── Confirmation Checks ── */}
      {confObj && isActive && (
        <div className="rounded-lg bg-gray-800/50 p-2.5">
          <div className="text-[9px] text-gray-500 uppercase tracking-wider mb-1.5">
            Tech Confirmation ({confObj.total}/3)
          </div>
          <div className="flex gap-3 flex-wrap text-[10px]">
            <span className={confObj.rsi_confirms ? 'text-emerald-400' : 'text-gray-600'}>
              {confObj.rsi_confirms
                ? <CheckCircle2 className="inline size-3 mr-0.5" />
                : <XCircle className="inline size-3 mr-0.5" />}
              RSI{confObj.rsi_val != null ? ` ${confObj.rsi_val.toFixed(0)}` : ''}
            </span>
            <span className={confObj.macd_confirms ? 'text-emerald-400' : 'text-gray-600'}>
              {confObj.macd_confirms
                ? <CheckCircle2 className="inline size-3 mr-0.5" />
                : <XCircle className="inline size-3 mr-0.5" />}
              MACD
            </span>
            <span className={confObj.candles_confirm ? 'text-emerald-400' : 'text-gray-600'}>
              {confObj.candles_confirm
                ? <CheckCircle2 className="inline size-3 mr-0.5" />
                : <XCircle className="inline size-3 mr-0.5" />}
              Candles
            </span>
          </div>
        </div>
      )}

      {/* ── Spot Price Footer ── */}
      {ml.spot_price != null && (
        <div className="flex justify-between text-[9px] text-gray-600">
          <span>NIFTY Spot: <span className="text-gray-400 font-mono">{ml.spot_price.toFixed(2)}</span></span>
          {ml.predict_latency_ms != null && (
            <span className="text-gray-600">{ml.predict_latency_ms.toFixed(0)}ms</span>
          )}
        </div>
      )}
    </div>
  );
}
