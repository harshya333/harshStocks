'use client';
// Small shared building blocks for the Scalping Dashboard.
import React from 'react';

export function fmtNum(v: number | null | undefined, d = 2): string {
  if (v == null || !Number.isFinite(v)) return '—';
  return v.toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d });
}
export function fmtSigned(v: number | null | undefined, d = 2): string {
  if (v == null || !Number.isFinite(v)) return '—';
  return `${v >= 0 ? '+' : ''}${fmtNum(v, d)}`;
}
export function fmtRs(v: number | null | undefined, d = 0): string {
  if (v == null || !Number.isFinite(v)) return '—';
  return `${v < 0 ? '−' : ''}₹${Math.abs(v).toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d })}`;
}
export function fmtCompact(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return '—';
  if (v >= 1e7) return `${(v / 1e7).toFixed(2)}Cr`;
  if (v >= 1e5) return `${(v / 1e5).toFixed(1)}L`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
  return String(Math.round(v));
}
export function signColor(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v) || v === 0) return 'text-gray-300';
  return v > 0 ? 'text-emerald-400' : 'text-red-400';
}
export function hm(iso: string | null | undefined): string {
  return iso ? iso.slice(11, 19) : '—';
}

export function Section({ n, title, right, children, className = '' }: {
  n?: number; title: string; right?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  return (
    <section className={`rounded-xl border border-gray-800 bg-gray-900/70 ${className}`}>
      <header className="flex items-center justify-between gap-2 border-b border-gray-800/80 px-4 py-2.5">
        <h2 className="flex items-baseline gap-2 text-[13px] font-semibold text-gray-200">
          {n != null && <span className="font-mono text-[11px] text-gray-500">{String(n).padStart(2, '0')}</span>}
          {title}
        </h2>
        {right}
      </header>
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Stat({ label, value, sub, valueClass = 'text-white' }: {
  label: string; value: React.ReactNode; sub?: React.ReactNode; valueClass?: string;
}) {
  return (
    <div className="min-w-0">
      <div className="text-[10px] uppercase tracking-wider text-gray-500">{label}</div>
      <div className={`font-mono text-sm font-semibold tabular-nums ${valueClass}`}>{value}</div>
      {sub != null && <div className="text-[10px] text-gray-500">{sub}</div>}
    </div>
  );
}

export function LiveBadge({ live, age, label }: { live: boolean; age?: number | null; label?: string }) {
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-md border px-1.5 py-0.5 text-[10px] font-medium ${
      live ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400' : 'border-red-500/30 bg-red-500/10 text-red-400'}`}>
      <span className={`size-1.5 rounded-full ${live ? 'bg-emerald-400 animate-pulse' : 'bg-red-400'}`} />
      {label ?? (live ? 'LIVE' : 'STALE')}
      {age != null && <span className="text-gray-500">{age.toFixed(1)}s</span>}
    </span>
  );
}

export function Empty({ title, children, tone = 'gray' }: { title: string; children?: React.ReactNode; tone?: 'gray' | 'amber' | 'red' }) {
  const c = tone === 'amber' ? 'border-amber-500/30 bg-amber-500/5 text-amber-300'
    : tone === 'red' ? 'border-red-500/30 bg-red-500/5 text-red-300' : 'border-gray-800 bg-gray-950/40 text-gray-300';
  return (
    <div className={`rounded-lg border px-3 py-3 ${c}`}>
      <div className="text-[12px] font-semibold">{title}</div>
      {children && <div className="mt-1 text-[11px] text-gray-400">{children}</div>}
    </div>
  );
}

/** Client-side estimate of the same charges as scalp_engine.charges() (ml_pipeline/costs.py) — for the ticket
 *  preview only. STT on the option sale is 0.15 % of premium from 1 Apr 2026 (NSE circular FATAX/73524). */
export function estCharges(entry: number, exit: number, qty: number): number {
  const buy = entry * qty, sell = exit * qty;
  const brokerage = 40, stt = 0.0015 * sell, exch = 0.0003503 * (buy + sell), sebi = 1e-6 * (buy + sell);
  return brokerage + stt + exch + sebi + 0.18 * (brokerage + exch + sebi) + 0.00003 * buy;
}
