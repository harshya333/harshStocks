'use client';

/**
 * AlertBanner — red banner on the scalping page while a live-health alert is active (stream, ticks, recording, disk,
 * backup). (The Part U order-flow shadow card was removed in the 14 Dec 2026 clean-up.)
 */
import React, { useEffect, useState } from 'react';
import { AlertTriangle } from 'lucide-react';

interface Alert { key: string; level: 'critical' | 'warning'; message: string; since?: string }
interface Alerts { active: Alert[]; checked_at?: string | null; offline?: boolean }

export function AlertBanner() {
  const [a, setA] = useState<Alerts | null>(null);
  useEffect(() => {
    const load = () => fetch('/api/health-alerts', { cache: 'no-store' }).then((r) => r.json()).then(setA).catch(() => {});
    load();
    const id = setInterval(load, 15000);
    return () => clearInterval(id);
  }, []);
  if (!a || !a.active?.length) return null;
  return (
    <div className="space-y-1">
      {a.active.map((x) => (
        <div key={x.key} role="alert"
          className={`flex items-start gap-2 rounded-xl border px-4 py-2 text-[12px] ${x.level === 'critical'
            ? 'border-red-700 bg-red-950/60 text-red-200' : 'border-amber-700 bg-amber-950/40 text-amber-200'}`}>
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <span>
            <span className="font-semibold">{x.level === 'critical' ? 'PROBLEM' : 'Warning'}:</span> {x.message}
            {x.since ? <span className="text-gray-400"> · since {x.since.slice(11, 16)}</span> : null}
          </span>
        </div>
      ))}
    </div>
  );
}
