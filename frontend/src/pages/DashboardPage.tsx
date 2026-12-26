import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CalendarClock,
  ExternalLink,
  FlaskConical,
  Package,
  Plus,
} from 'lucide-react';
import { api } from '../api/client';
import { BATCH_STATUS_META, formatBatchCode } from '../components/BatchesSubNav';
import { RecipeLogo } from '../components/RecipeLogo';
import { SrmSwatch } from '../components/SrmSwatch';
import { DEFAULT_UNITS, formatQuantity, formatTemp, formatVolume } from '../lib/units';

export function DashboardPage() {
  const { data: dash, isLoading } = useQuery({ queryKey: ['dashboard'], queryFn: api.getDashboard });
  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  if (isLoading || !dash) {
    return <div className="text-slate-400 py-12 text-center">Loading brewhouse command center…</div>;
  }

  const counts = dash.counts;
  const fermenters = dash.fermenters ?? [];
  const kegs = dash.kegs ?? [];
  const upcomingBatches = dash.upcoming_batches ?? [];
  const lowStock = dash.low_stock ?? [];
  const recentRecipes = dash.recent_recipes ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            {settings?.brewery?.name || 'Big Trees Brewing'}
          </h1>
          <p className="text-sm text-slate-400">Brewhouse Command Center</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/batches/schedule"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
          >
            <CalendarClock className="w-4 h-4" />
            Brew Schedule
          </Link>
          <Link
            to="/library"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium"
          >
            <BookOpen className="w-4 h-4 text-amber-400" />
            Import Recipe
          </Link>
          <Link
            to="/inventory"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium"
          >
            <Plus className="w-4 h-4 text-amber-400" />
            Add Inventory
          </Link>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <Link to="/batches" className="bg-slate-900 border border-slate-800 hover:border-amber-500/40 rounded-2xl p-4 transition-colors">
          <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">Active Batches</div>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-3xl font-bold">{counts.active_batches ?? 0}</span>
            <CalendarClock className="w-5 h-5 text-amber-400/80" />
          </div>
          {(counts.pending_order_items ?? 0) > 0 && (
            <div className="text-xs text-amber-400 mt-1">{counts.pending_order_items} order items pending</div>
          )}
        </Link>
        <Link to="/recipes" className="bg-slate-900 border border-slate-800 hover:border-amber-500/40 rounded-2xl p-4 transition-colors">
          <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">My Recipes</div>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-3xl font-bold">{counts.my_recipes}</span>
            <FlaskConical className="w-5 h-5 text-amber-400/80" />
          </div>
        </Link>
        <Link to="/inventory" className="bg-slate-900 border border-slate-800 hover:border-amber-500/40 rounded-2xl p-4 transition-colors">
          <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">Inventory SKUs</div>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-3xl font-bold">{counts.inventory_total}</span>
            <Package className="w-5 h-5 text-amber-400/80" />
          </div>
        </Link>
        <Link to="/equipment" className="bg-slate-900 border border-slate-800 hover:border-amber-500/40 rounded-2xl p-4 transition-colors">
          <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">Vessels Ready</div>
          <div className="mt-2 text-2xl font-bold">
            {fermenters.filter((v: any) => v.status === 'available').length}/{fermenters.length}{' '}
            <span className="text-xs text-slate-400 font-normal">FV</span> ·{' '}
            {kegs.filter((v: any) => v.status === 'available').length}/{kegs.length}{' '}
            <span className="text-xs text-slate-400 font-normal">Kegs</span>
          </div>
        </Link>
      </div>

      {/* Active Cellar & Taplist Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold text-slate-100">Fermenters</h2>
            <Link to="/equipment" className="text-xs text-amber-400 hover:underline">Manage</Link>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {fermenters.map((v: any) => {
              const ab = v.active_batch;
              const content = (
                <div className="bg-slate-950/70 border border-slate-800 hover:border-purple-500/40 rounded-xl p-3 transition-colors h-full">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-amber-300">{v.vessel_code}</span>
                    <span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${
                      v.status === 'available'
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : v.status === 'in_use'
                        ? 'bg-purple-500/20 text-purple-300'
                        : 'bg-amber-500/15 text-amber-300'
                    }`}>
                      {v.status === 'in_use' ? 'fermenting' : v.status}
                    </span>
                  </div>
                  {ab ? (
                    <div className="mt-2 space-y-1">
                      <div className="text-sm font-semibold text-slate-100 truncate">{ab.name}</div>
                      <div className="text-xs text-slate-400 flex flex-wrap gap-x-2">
                        <span>Day {ab.days_fermenting ?? 0}</span>
                        {ab.target_ferm_temp_c != null && (
                          <span className="font-mono text-amber-300">{formatTemp(ab.target_ferm_temp_c, prefs)}</span>
                        )}
                        {ab.latest_gravity_sg != null && (
                          <span className="font-mono text-purple-300">SG {ab.latest_gravity_sg.toFixed(3)}</span>
                        )}
                      </div>
                    </div>
                  ) : (
                    <div className="text-xs text-slate-400 mt-1 truncate">
                      {v.name ? v.name : <span className="text-slate-500 italic">Empty</span>}
                    </div>
                  )}
                </div>
              );
              return ab ? (
                <Link key={v.id} to={`/batches/${ab.id}?tab=ferm`} className="block">
                  {content}
                </Link>
              ) : (
                <div key={v.id}>{content}</div>
              );
            })}
          </div>
        </section>

        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold text-slate-100">Kegs</h2>
            <Link to="/equipment" className="text-xs text-amber-400 hover:underline">Manage</Link>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {kegs.map((v: any) => {
              const ab = v.active_batch;
              const abv = ab?.actual_abv_pct ?? ab?.target_abv_pct;
              const content = (
                <div className="bg-slate-950/70 border border-slate-800 hover:border-sky-500/40 rounded-xl p-3 transition-colors h-full">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono font-bold text-sky-300">{v.vessel_code}</span>
                      {v.tap_slot && <span className="text-[10px] text-slate-400">({v.tap_slot})</span>}
                    </div>
                    <span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${
                      v.status === 'available'
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : v.status === 'in_use'
                        ? 'bg-sky-500/20 text-sky-300'
                        : 'bg-amber-500/15 text-amber-300'
                    }`}>
                      {v.status === 'in_use' ? 'on tap' : v.status}
                    </span>
                  </div>
                  {ab ? (
                    <div className="mt-2 flex items-start gap-2">
                      <RecipeLogo logoUrl={ab.logo_url} name={ab.name} srm={ab.target_color_srm} size="md" />
                      <div className="min-w-0 flex-1">
                        <div className="text-sm font-semibold text-slate-100 truncate">{ab.name}</div>
                        <div className="text-xs text-slate-400 flex flex-wrap gap-x-2">
                          {abv != null && <span className="font-mono text-amber-300">{abv.toFixed(1)}% ABV</span>}
                          <span>{ab.days_on_tap ?? 0}d on tap</span>
                        </div>
                        {ab.kegged_at && (
                          <div className="text-[11px] text-slate-500">Kegged {ab.kegged_at.slice(0, 10)}</div>
                        )}
                      </div>
                    </div>
                  ) : (
                    <div className="text-xs text-slate-400 mt-1 truncate">
                      {v.name ? v.name : <span className="text-slate-500 italic">Empty</span>}
                    </div>
                  )}
                </div>
              );
              return ab ? (
                <Link key={v.id} to={`/batches/${ab.id}?tab=keg`} className="block">
                  {content}
                </Link>
              ) : (
                <div key={v.id}>{content}</div>
              );
            })}
          </div>
        </section>
      </div>

      {/* Upcoming / Active Brew Queue */}
      {upcomingBatches.length > 0 && (
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold text-slate-100">Upcoming & Active Brews</h2>
            <Link to="/batches/schedule" className="text-xs text-amber-400 inline-flex items-center gap-1 hover:underline">
              Brew Schedule <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {upcomingBatches.map((b: any) => {
              const meta = BATCH_STATUS_META[b.status as keyof typeof BATCH_STATUS_META] ?? BATCH_STATUS_META.scheduled;
              return (
                <Link
                  key={b.id}
                  to={`/batches/${b.id}?tab=${meta.defaultTab}`}
                  className="bg-slate-950/70 border border-slate-800 hover:border-amber-500/40 rounded-xl p-3.5 transition-colors flex items-start gap-3"
                >
                  <SrmSwatch srm={b.target_color_srm} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono text-xs font-bold text-amber-400">
                        {formatBatchCode(b.batch_number)}
                      </span>
                      <span className={`text-[10px] px-1.5 py-0.5 rounded-full border ${meta.badgeClass}`}>
                        {meta.label}
                      </span>
                    </div>
                    <div className="font-semibold text-sm text-slate-100 truncate mt-0.5">{b.name}</div>
                    <div className="text-xs text-slate-400 mt-1 font-mono">
                      {b.scheduled_brew_date || 'Unscheduled'}
                    </div>
                  </div>
                </Link>
              );
            })}
          </div>
        </section>
      )}

      {/* Low Stock Alerts */}
      {lowStock.length > 0 && (
        <section className="bg-amber-950/30 border border-amber-500/30 rounded-2xl p-5">
          <div className="flex items-center gap-2 text-amber-300 font-semibold mb-3">
            <AlertTriangle className="w-5 h-5" />
            Low Stock Alerts ({lowStock.length})
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {lowStock.map((item: any) => (
              <div key={item.id} className="bg-slate-900/80 border border-slate-800 rounded-xl p-3 flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="font-medium text-sm truncate">{item.name}</div>
                  <div className="text-xs text-slate-400">
                    {formatQuantity(item.quantity, item.unit_kind, item.category, prefs)} remaining · {item.location_text || 'No location'}
                  </div>
                </div>
                {item.supplier_url && (
                  <a
                    href={item.supplier_url}
                    target="_blank"
                    rel="noreferrer"
                    className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-amber-500/15 text-amber-300 text-xs font-medium hover:bg-amber-500/25"
                  >
                    Reorder <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Recent Selected Recipes */}
      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-semibold text-slate-100">Selected Recipes to Brew</h2>
          <Link to="/recipes" className="text-xs text-amber-400 inline-flex items-center gap-1 hover:underline">
            View all <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
        {recentRecipes.length === 0 ? (
          <div className="text-sm text-slate-400 py-6 text-center">
            No recipes selected yet. Import from Brewfather or AHA in the{' '}
            <Link to="/library" className="text-amber-400 underline">Library</Link>, then click <strong>Select to Brew</strong>.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {recentRecipes.map((r: any) => (
              <Link
                key={r.id}
                to={`/recipes/${r.id}`}
                className="bg-slate-950/70 border border-slate-800 hover:border-amber-500/40 rounded-xl p-4 transition-colors block"
              >
                <div className="flex items-start gap-3">
                  <RecipeLogo logoUrl={r.logo_url} name={r.name} srm={r.color_srm} size="md" />
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold text-sm truncate">{r.name}</div>
                    <div className="text-xs text-slate-400 truncate">{r.style_name || 'Custom Style'}</div>
                    <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-300 font-mono">
                      <span>{r.abv_pct.toFixed(1)}% ABV</span>
                      <span>{r.ibu.toFixed(0)} IBU</span>
                      <span>OG {r.og.toFixed(3)}</span>
                      <span>{formatVolume(r.batch_size_ml, prefs)}</span>
                    </div>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
