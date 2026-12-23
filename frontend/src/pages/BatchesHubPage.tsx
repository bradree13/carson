import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Beer,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  Flame,
  Plus,
  Search,
  ShoppingCart,
  Thermometer,
} from 'lucide-react';
import { api, getLocalDateIso, type BatchStatus, type BatchSummary } from '../api/client';
import { BATCH_STATUS_META, BatchesSubNav, formatBatchCode } from '../components/BatchesSubNav';
import { SrmSwatch } from '../components/SrmSwatch';

const STATUS_FILTERS: Array<{ value: string; label: string }> = [
  { value: 'all', label: 'All' },
  { value: 'active', label: 'Active' },
  { value: 'scheduled', label: 'Scheduled' },
  { value: 'prepped', label: 'Prepped' },
  { value: 'brewing', label: 'Brew Day' },
  { value: 'fermenting', label: 'Fermenting' },
  { value: 'serving', label: 'Serving' },
  { value: 'completed', label: 'Completed' },
];

function stageIcon(status: BatchStatus) {
  switch (status) {
    case 'prepped':
      return ClipboardCheck;
    case 'brewing':
      return Flame;
    case 'fermenting':
      return Thermometer;
    case 'serving':
      return Beer;
    case 'completed':
      return CheckCircle2;
    default:
      return CalendarClock;
  }
}

export function BatchesHubPage() {
  const [statusFilter, setStatusFilter] = useState('all');
  const [search, setSearch] = useState('');

  const { data: batches = [], isLoading } = useQuery({
    queryKey: ['batches'],
    queryFn: () => api.listBatches({ include_completed: true }),
  });
  const { data: schedule } = useQuery({
    queryKey: ['schedule', getLocalDateIso()],
    queryFn: () => api.getSchedule(getLocalDateIso()),
  });
  const { data: orders } = useQuery({
    queryKey: ['orders'],
    queryFn: () => api.listOrders(false),
  });

  const filtered = batches.filter((b) => {
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      const code = formatBatchCode(b.batch_number).toLowerCase();
      if (!b.name.toLowerCase().includes(q) && !b.style_name.toLowerCase().includes(q) && !code.includes(q)) {
        return false;
      }
    }
    if (statusFilter === 'all') return true;
    if (statusFilter === 'active') {
      return ['ready_to_prep', 'prepped', 'brewing', 'fermenting', 'serving'].includes(b.status);
    }
    if (statusFilter === 'scheduled') {
      return b.status === 'scheduled' || b.status === 'ready_to_prep';
    }
    return b.status === statusFilter;
  }).sort((a, b) => {
    const da = (a.brewed_at?.slice(0, 10) || a.scheduled_brew_date || a.created_at.slice(0, 10));
    const db = (b.brewed_at?.slice(0, 10) || b.scheduled_brew_date || b.created_at.slice(0, 10));
    const cmp = db.localeCompare(da);
    return cmp !== 0 ? cmp : b.batch_number - a.batch_number;
  });

  const counts = {
    scheduled: batches.filter((b) => b.status === 'scheduled' || b.status === 'ready_to_prep').length,
    prepBrew: batches.filter((b) => b.status === 'prepped' || b.status === 'brewing').length,
    fermenting: batches.filter((b) => b.status === 'fermenting').length,
    serving: batches.filter((b) => b.status === 'serving').length,
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Batches</h1>
          <p className="text-sm text-slate-400">
            5-Stage Brew Lifecycle: Schedule → Prep → Brew Day → Fermentation → Serving
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/batches/orders"
            className="inline-flex items-center gap-2 px-4 py-2.5 min-h-[44px] rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium"
          >
            <ShoppingCart className="w-4 h-4 text-amber-400" />
            Order List
            {orders && orders.needed_count + orders.ordered_count > 0 && (
              <span className="text-xs px-1.5 py-0.5 rounded-full bg-amber-500/20 text-amber-300 font-semibold">
                {orders.needed_count + orders.ordered_count}
              </span>
            )}
          </Link>
          <Link
            to="/batches/schedule"
            className="inline-flex items-center gap-2 px-4 py-2.5 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
          >
            <Plus className="w-4 h-4" />
            Plan Brew Schedule
          </Link>
        </div>
      </div>

      <BatchesSubNav
        shortageCount={schedule?.shortage_count}
        pendingOrdersCount={orders ? orders.needed_count + orders.ordered_count : 0}
      />

      {/* Lifecycle Summary KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Link
          to="/batches/schedule"
          className="bg-slate-900 border border-slate-800 hover:border-amber-500/40 rounded-2xl p-4 transition-colors"
        >
          <div className="text-xs uppercase tracking-wider text-slate-400">Scheduled</div>
          <div className="mt-1.5 flex items-baseline justify-between">
            <span className="text-2xl font-bold">{counts.scheduled}</span>
            {schedule && schedule.shortage_count > 0 ? (
              <span className="text-xs font-semibold text-red-400">{schedule.shortage_count} shortages</span>
            ) : (
              <CalendarClock className="w-4 h-4 text-slate-500" />
            )}
          </div>
        </Link>
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">Prep / Brew Day</div>
          <div className="mt-1.5 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-amber-300">{counts.prepBrew}</span>
            <Flame className="w-4 h-4 text-amber-400/80" />
          </div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">Fermenting</div>
          <div className="mt-1.5 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-purple-300">{counts.fermenting}</span>
            <Thermometer className="w-4 h-4 text-purple-400/80" />
          </div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">On Tap / Serving</div>
          <div className="mt-1.5 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-sky-300">{counts.serving}</span>
            <Beer className="w-4 h-4 text-sky-400/80" />
          </div>
        </div>
      </div>

      {/* Filter & Search Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {STATUS_FILTERS.map((f) => (
            <button
              key={f.value}
              type="button"
              onClick={() => setStatusFilter(f.value)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors border ${
                statusFilter === f.value
                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                  : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-100'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
        <div className="relative w-full md:w-64">
          <Search className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search batch or BTB-#..."
            className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm focus:outline-none focus:border-amber-500/50"
          />
        </div>
      </div>

      {/* Batch List */}
      {isLoading ? (
        <div className="text-center py-12 text-slate-400">Loading batches…</div>
      ) : filtered.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center space-y-3">
          <div className="text-slate-300 font-medium">
            {batches.length === 0 ? 'No batches planned yet.' : 'No batches match the selected filter.'}
          </div>
          <p className="text-sm text-slate-400 max-w-md mx-auto">
            Start in the <strong>Brew Schedule</strong> to queue multiple recipes from My Recipes, check live inventory
            shortages, and generate supplier order lists.
          </p>
          <Link
            to="/batches/schedule"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
          >
            <CalendarClock className="w-4 h-4" />
            Open Brew Schedule
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {filtered.map((b: BatchSummary) => {
            const meta = BATCH_STATUS_META[b.status] ?? BATCH_STATUS_META.scheduled;
            const Icon = stageIcon(b.status);
            const abv = b.actual_abv_pct ?? b.target_abv_pct;
            const og = b.actual_og ?? b.target_og;
            return (
              <Link
                key={b.id}
                to={`/batches/${b.id}?tab=${meta.defaultTab}`}
                className="bg-slate-900 border border-slate-800 hover:border-amber-500/40 rounded-2xl p-4 transition-colors flex flex-col justify-between gap-3"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-3 min-w-0">
                    <SrmSwatch srm={b.target_color_srm} />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-mono text-xs font-bold text-amber-400">
                          {formatBatchCode(b.batch_number)}
                        </span>
                        <span className={`text-[11px] px-2 py-0.5 rounded-full border font-medium ${meta.badgeClass}`}>
                          {meta.label}
                        </span>
                      </div>
                      <h3 className="font-semibold text-base text-slate-100 truncate mt-0.5">{b.name}</h3>
                      <div className="text-xs text-slate-400 truncate">
                        {b.style_name || 'House Recipe'} · {b.equipment_profile_name || 'Brewhouse'}
                      </div>
                    </div>
                  </div>
                  <Icon className="w-5 h-5 text-slate-500 shrink-0" />
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-800/80 text-xs text-slate-300">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono">
                    {b.brewed_at ? (
                      <span>Brewed: {b.brewed_at.slice(0, 10)}</span>
                    ) : (
                      b.scheduled_brew_date && <span>Brew: {b.scheduled_brew_date}</span>
                    )}
                    {og && <span>OG {og.toFixed(3)}</span>}
                    {abv != null && <span>{abv.toFixed(1)}% ABV</span>}
                    {b.fermenter_code_snapshot && b.status === 'fermenting' && (
                      <span className="text-purple-300 font-semibold">{b.fermenter_code_snapshot}</span>
                    )}
                    {b.keg_code_snapshot && b.status === 'serving' && (
                      <span className="text-sky-300 font-semibold">{b.keg_code_snapshot}</span>
                    )}
                    {(b.status === 'scheduled' || b.status === 'ready_to_prep') && b.total_ingredients > 0 && (
                      <span className="text-slate-400">
                        Pulled {b.pulled_count}/{b.total_ingredients}
                      </span>
                    )}
                  </div>
                  <span className="inline-flex items-center gap-1 text-amber-400 font-medium">
                    Open <ArrowRight className="w-3.5 h-3.5" />
                  </span>
                </div>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
