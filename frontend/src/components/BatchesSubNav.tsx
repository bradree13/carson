import { NavLink } from 'react-router-dom';
import { CalendarClock, ClipboardList, ShoppingCart } from 'lucide-react';
import type { BatchStatus } from '../api/client';

export function formatBatchCode(batchNumber?: number | null): string {
  if (!batchNumber) return 'NEW';
  return `BTB-${String(batchNumber).padStart(3, '0')}`;
}

export const BATCH_STATUS_META: Record<
  BatchStatus,
  { label: string; badgeClass: string; defaultTab: string }
> = {
  scheduled: {
    label: 'Scheduled',
    badgeClass: 'bg-slate-700/80 text-slate-200 border-slate-600/60',
    defaultTab: 'prep',
  },
  ready_to_prep: {
    label: 'Ready to Prep',
    badgeClass: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    defaultTab: 'prep',
  },
  prepped: {
    label: 'Prepped',
    badgeClass: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    defaultTab: 'brew',
  },
  brewing: {
    label: 'Brew Day',
    badgeClass: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
    defaultTab: 'brew',
  },
  fermenting: {
    label: 'Fermenting',
    badgeClass: 'bg-purple-500/20 text-purple-300 border-purple-500/40',
    defaultTab: 'ferm',
  },
  serving: {
    label: 'Serving',
    badgeClass: 'bg-sky-500/20 text-sky-300 border-sky-500/40',
    defaultTab: 'keg',
  },
  completed: {
    label: 'Completed',
    badgeClass: 'bg-slate-800 text-slate-400 border-slate-700',
    defaultTab: 'keg',
  },
  cancelled: {
    label: 'Cancelled',
    badgeClass: 'bg-red-500/15 text-red-300 border-red-500/30',
    defaultTab: 'recipe',
  },
};

export function BatchesSubNav({
  shortageCount,
  pendingOrdersCount,
}: {
  shortageCount?: number;
  pendingOrdersCount?: number;
}) {
  const tabs = [
    { to: '/batches', label: 'All Batches', icon: ClipboardList, end: true, badge: undefined },
    {
      to: '/batches/schedule',
      label: 'Brew Schedule',
      icon: CalendarClock,
      end: false,
      badge: shortageCount && shortageCount > 0 ? { text: `${shortageCount} short`, red: true } : undefined,
    },
    {
      to: '/batches/orders',
      label: 'Order List',
      icon: ShoppingCart,
      end: false,
      badge: pendingOrdersCount && pendingOrdersCount > 0 ? { text: String(pendingOrdersCount), red: false } : undefined,
    },
  ];

  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-3">
      {tabs.map((t) => {
        const Icon = t.icon;
        return (
          <NavLink
            key={t.to}
            to={t.to}
            end={t.end}
            className={({ isActive }) =>
              `inline-flex items-center gap-2 px-4 py-2.5 min-h-[44px] rounded-xl text-sm font-medium transition-colors border ${
                isActive
                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                  : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-100 hover:bg-slate-800/80'
              }`
            }
          >
            <Icon className="w-4 h-4 shrink-0" />
            <span>{t.label}</span>
            {t.badge && (
              <span
                className={`text-[11px] font-semibold px-1.5 py-0.5 rounded-full ${
                  t.badge.red ? 'bg-red-500/25 text-red-300 border border-red-500/40' : 'bg-amber-500/20 text-amber-300'
                }`}
              >
                {t.badge.text}
              </span>
            )}
          </NavLink>
        );
      })}
    </div>
  );
}
