'use client';

/**
 * App navigation — switches between the two independent dashboards of the same application.
 *   /          ATC Dashboard (Afternoon Trend Continuation — existing strategy + 30-trade paper validation)
 *   /scalping  Scalping Dashboard (separate engine, separate paper trades and analytics)
 */
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Radio, Zap } from 'lucide-react';

const ITEMS = [
  { href: '/', label: 'ATC Dashboard', icon: Radio },
  { href: '/scalping', label: 'NIFTY 50 Scalping', icon: Zap },
];

export function AppNav() {
  const path = usePathname() || '/';
  return (
    <nav aria-label="Dashboards" className="flex items-center gap-1 rounded-lg border border-gray-800 bg-gray-950/60 p-0.5">
      {ITEMS.map(({ href, label, icon: Icon }) => {
        const active = href === '/' ? path === '/' : path.startsWith(href);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? 'page' : undefined}
            className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
              active ? 'bg-gray-800 text-white' : 'text-gray-400 hover:text-gray-200 hover:bg-gray-900'
            }`}
          >
            <Icon className="size-3" />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
