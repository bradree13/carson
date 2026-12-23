import { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Calendar,
  CalendarClock,
  Check,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  GripVertical,
  History,
  Plus,
  RotateCcw,
  Save,
  ShoppingCart,
  Trash2,
  X,
} from 'lucide-react';
import {
  api,
  getLocalDateIso,
  type BrewScheduleDraftEntry,
  type BrewScheduleResponse,
  type IngredientCategory,
  type ScheduledBatchEntry,
} from '../api/client';
import { BATCH_STATUS_META, BatchesSubNav, formatBatchCode } from '../components/BatchesSubNav';
import { SrmSwatch } from '../components/SrmSwatch';
import { DEFAULT_UNITS, formatQuantity } from '../lib/units';

interface LocalDraftEntry {
  key: string; // stable client key for drag-and-drop
  id?: string | null;
  client_temp_id?: string | null;
  batch_number?: number | null;
  recipe_id: string;
  recipe_name: string;
  style_name: string;
  equipment_profile_id?: string | null;
  scheduled_brew_date: string;
  status: ScheduledBatchEntry['status'];
  target_og?: number | null;
  target_abv_pct?: number | null;
  target_ibu?: number | null;
  target_color_srm?: number | null;
}

function defaultNextBrewDate(): string {
  const d = new Date();
  // Default to upcoming Saturday (or today if already Saturday)
  const diff = (6 - d.getDay() + 7) % 7;
  d.setDate(d.getDate() + diff);
  return getLocalDateIso(d);
}

function toLocalDraftEntries(entries: ScheduledBatchEntry[]): LocalDraftEntry[] {
  return entries.map((e, idx) => ({
    key: e.id || e.client_temp_id || `saved-${idx}`,
    id: e.id ?? null,
    client_temp_id: e.client_temp_id ?? null,
    batch_number: e.batch_number ?? null,
    recipe_id: e.recipe_id || '',
    recipe_name: e.recipe_name,
    style_name: e.style_name || '',
    equipment_profile_id: e.equipment_profile_id ?? null,
    scheduled_brew_date: e.scheduled_brew_date || getLocalDateIso(),
    status: e.status,
    target_og: e.target_og,
    target_abv_pct: e.target_abv_pct,
    target_ibu: e.target_ibu,
    target_color_srm: e.target_color_srm,
  }));
}

function toDraftPayload(entries: LocalDraftEntry[]): BrewScheduleDraftEntry[] {
  return entries.map((e, idx) => ({
    id: e.id ?? null,
    client_temp_id: e.id ? null : e.key,
    recipe_id: e.recipe_id,
    scheduled_brew_date: e.scheduled_brew_date,
    schedule_order: idx,
    equipment_profile_id: e.equipment_profile_id ?? null,
  }));
}

const CAT_LABELS: Record<IngredientCategory, string> = {
  fermentable: 'Fermentables',
  hop: 'Hops',
  yeast: 'Yeast',
  misc: 'Misc',
};

export function BrewSchedulePage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const todayLocal = useMemo(() => getLocalDateIso(), []);

  const [activeView, setActiveView] = useState<'current' | 'past'>('current');
  const [selectedRecipeId, setSelectedRecipeId] = useState('');
  const [selectedDate, setSelectedDate] = useState(defaultNextBrewDate);
  const [draftEntries, setDraftEntries] = useState<LocalDraftEntry[]>([]);
  const [isDirty, setIsDirty] = useState(false);
  const [previewData, setPreviewData] = useState<BrewScheduleResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [expandedKeys, setExpandedKeys] = useState<Record<string, boolean>>({});
  const [catFilter, setCatFilter] = useState<'all' | IngredientCategory | 'shortages'>('all');
  const [dragIdx, setDragIdx] = useState<number | null>(null);
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; msg: string } | null>(null);
  const [pastDateEdits, setPastDateEdits] = useState<Record<string, string>>({});
  const [showSavePrompt, setShowSavePrompt] = useState(false);

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: recipes = [] } = useQuery({
    queryKey: ['recipes'],
    queryFn: () => api.listRecipes(),
  });
  const sortedRecipes = useMemo(
    () => [...recipes].sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' })),
    [recipes],
  );

  const { data: scheduleData, isLoading } = useQuery({
    queryKey: ['schedule', todayLocal],
    queryFn: () => api.getSchedule(todayLocal),
  });
  const { data: orders } = useQuery({
    queryKey: ['orders'],
    queryFn: () => api.listOrders(false),
  });

  // Pre-select recipe if navigated with ?addRecipe=<id>
  useEffect(() => {
    const addRecipeId = searchParams.get('addRecipe');
    if (addRecipeId && sortedRecipes.some((r) => r.id === addRecipeId)) {
      setSelectedRecipeId(addRecipeId);
      setSearchParams({}, { replace: true });
    } else if (!selectedRecipeId && sortedRecipes.length > 0) {
      setSelectedRecipeId(sortedRecipes[0].id);
    }
  }, [searchParams, setSearchParams, sortedRecipes, selectedRecipeId]);

  // Hydrate draft from saved schedule when not dirty
  useEffect(() => {
    if (scheduleData && !isDirty) {
      setDraftEntries(toLocalDraftEntries(scheduleData.current_schedule));
      setPreviewData(scheduleData);
    }
  }, [scheduleData, isDirty]);

  // Warn browser tab close when unsaved edits exist
  useEffect(() => {
    if (!isDirty) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [isDirty]);

  // Debounced live preview calculation on draft changes
  const previewReqId = useRef(0);
  useEffect(() => {
    if (!isDirty) return;
    const reqId = ++previewReqId.current;
    setPreviewLoading(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.previewSchedule({
          local_date: todayLocal,
          entries: toDraftPayload(draftEntries),
        });
        if (reqId === previewReqId.current) {
          setPreviewData(res);
        }
      } catch (err: any) {
        if (reqId === previewReqId.current) {
          setToast({ kind: 'err', msg: err?.message || 'Failed to calculate schedule preview.' });
        }
      } finally {
        if (reqId === previewReqId.current) {
          setPreviewLoading(false);
        }
      }
    }, 150);
    return () => window.clearTimeout(timer);
  }, [draftEntries, isDirty, todayLocal]);

  const saveMutation = useMutation({
    mutationFn: () =>
      api.saveSchedule({
        local_date: todayLocal,
        entries: toDraftPayload(draftEntries),
      }),
    onSuccess: (fresh) => {
      setIsDirty(false);
      setDraftEntries(toLocalDraftEntries(fresh.current_schedule));
      setPreviewData(fresh);
      qc.setQueryData(['schedule', todayLocal], fresh);
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      qc.invalidateQueries({ queryKey: ['inventory'] });
      setToast({ kind: 'ok', msg: 'Brew Schedule saved.' });
    },
    onError: (err: any) => {
      setToast({ kind: 'err', msg: err?.message || 'Failed to save schedule.' });
    },
  });

  const generateOrdersMutation = useMutation({
    mutationFn: async (saveFirst: boolean) => {
      if (saveFirst) {
        const fresh = await api.saveSchedule({
          local_date: todayLocal,
          entries: toDraftPayload(draftEntries),
        });
        setIsDirty(false);
        setDraftEntries(toLocalDraftEntries(fresh.current_schedule));
        setPreviewData(fresh);
        qc.setQueryData(['schedule', todayLocal], fresh);
      }
      return api.generateScheduleOrders(todayLocal);
    },
    onSuccess: (ord) => {
      qc.setQueryData(['orders'], ord);
      qc.invalidateQueries({ queryKey: ['orders'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      setShowSavePrompt(false);
      navigate('/batches/orders');
    },
    onError: (err: any) => {
      setToast({ kind: 'err', msg: err?.message || 'Failed to generate supplier order list.' });
    },
  });

  const reschedulePastMutation = useMutation({
    mutationFn: ({ batchId, newDate }: { batchId: string; newDate: string }) =>
      api.reschedulePastBrew(batchId, { scheduled_brew_date: newDate, local_date: todayLocal }),
    onSuccess: (fresh) => {
      qc.setQueryData(['schedule', todayLocal], fresh);
      qc.invalidateQueries({ queryKey: ['batches'] });
      if (!isDirty) {
        setDraftEntries(toLocalDraftEntries(fresh.current_schedule));
        setPreviewData(fresh);
      }
      setToast({ kind: 'ok', msg: 'Brew date updated. Entries dated today or later moved to Current Schedule.' });
    },
    onError: (err: any) => {
      setToast({ kind: 'err', msg: err?.message || 'Failed to update brew date.' });
    },
  });

  const deletePastMutation = useMutation({
    mutationFn: (batchId: string) => api.deletePastBrew(batchId, todayLocal),
    onSuccess: (fresh) => {
      qc.setQueryData(['schedule', todayLocal], fresh);
      qc.invalidateQueries({ queryKey: ['batches'] });
      if (!isDirty) {
        setPreviewData(fresh);
      }
      setToast({ kind: 'ok', msg: 'Past brew deleted.' });
    },
    onError: (err: any) => {
      setToast({ kind: 'err', msg: err?.message || 'Failed to delete past brew.' });
    },
  });

  const handleAddRecipe = () => {
    const rec = sortedRecipes.find((r) => r.id === selectedRecipeId);
    if (!rec) return;
    const tempKey = `tmp-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    const nextEntry: LocalDraftEntry = {
      key: tempKey,
      id: null,
      client_temp_id: tempKey,
      batch_number: null,
      recipe_id: rec.id,
      recipe_name: rec.name,
      style_name: rec.style_name || '',
      equipment_profile_id: rec.equipment_profile_id ?? null,
      scheduled_brew_date: selectedDate || todayLocal,
      status: 'scheduled',
      target_og: rec.og,
      target_abv_pct: rec.abv_pct,
      target_ibu: rec.ibu,
      target_color_srm: rec.color_srm,
    };
    setDraftEntries((prev) => [...prev, nextEntry]);
    setIsDirty(true);
    setToast(null);
  };

  const handleRemove = (idx: number) => {
    setDraftEntries((prev) => prev.filter((_, i) => i !== idx));
    setIsDirty(true);
  };

  const handleDateChange = (idx: number, newDate: string) => {
    setDraftEntries((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, scheduled_brew_date: newDate } : item)),
    );
    setIsDirty(true);
  };

  const handleMove = (idx: number, delta: -1 | 1) => {
    const target = idx + delta;
    if (target < 0 || target >= draftEntries.length) return;
    setDraftEntries((prev) => {
      const next = [...prev];
      const [moved] = next.splice(idx, 1);
      next.splice(target, 0, moved);
      return next;
    });
    setIsDirty(true);
  };

  const handleDrop = (targetIdx: number) => {
    if (dragIdx === null || dragIdx === targetIdx) {
      setDragIdx(null);
      return;
    }
    setDraftEntries((prev) => {
      const next = [...prev];
      const [moved] = next.splice(dragIdx, 1);
      next.splice(targetIdx, 0, moved);
      return next;
    });
    setDragIdx(null);
    setIsDirty(true);
  };

  const handleCancelDraft = () => {
    if (!scheduleData) return;
    setDraftEntries(toLocalDraftEntries(scheduleData.current_schedule));
    setPreviewData(scheduleData);
    setIsDirty(false);
    setShowSavePrompt(false);
    setToast({ kind: 'ok', msg: 'Draft changes discarded.' });
  };

  const handleGenerateOrderClick = () => {
    if (isDirty) {
      setShowSavePrompt(true);
      return;
    }
    generateOrdersMutation.mutate(false);
  };

  const activeData = previewData ?? scheduleData;
  const impacts = activeData?.ingredient_impacts ?? [];
  const shortageCount = activeData?.shortage_count ?? 0;
  const pastBrews = scheduleData?.past_brews ?? [];

  const filteredImpacts = impacts.filter((imp) => {
    if (catFilter === 'all') return true;
    if (catFilter === 'shortages') return imp.has_shortage;
    return imp.category === catFilter;
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Brew Schedule</h1>
          <p className="text-sm text-slate-400">
            Plan multiple batches, check live inventory shortages in red, and generate supplier order lists.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveView('current')}
            className={`px-3.5 py-2 min-h-[44px] rounded-xl text-sm font-medium border transition-colors ${
              activeView === 'current'
                ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-100'
            }`}
          >
            Current Schedule ({draftEntries.length})
          </button>
          <button
            type="button"
            onClick={() => setActiveView('past')}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 min-h-[44px] rounded-xl text-sm font-medium border transition-colors ${
              activeView === 'past'
                ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-100'
            }`}
          >
            <History className="w-4 h-4" />
            Past Brews ({pastBrews.length})
          </button>
        </div>
      </div>

      <BatchesSubNav
        shortageCount={shortageCount}
        pendingOrdersCount={orders ? orders.needed_count + orders.ordered_count : 0}
      />

      {toast && (
        <div
          className={`rounded-xl px-4 py-3 text-sm flex items-center justify-between border ${
            toast.kind === 'ok'
              ? 'bg-emerald-950/50 border-emerald-500/40 text-emerald-200'
              : 'bg-red-950/50 border-red-500/40 text-red-200'
          }`}
        >
          <span>{toast.msg}</span>
          <button type="button" onClick={() => setToast(null)} className="p-1 hover:opacity-80">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Unsaved Draft Banner */}
      {isDirty && (
        <div className="sticky top-14 md:top-2 z-20 bg-amber-950/95 backdrop-blur border border-amber-500/50 rounded-2xl p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-lg">
          <div className="flex items-center gap-2.5 text-amber-200 text-sm font-medium">
            <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" />
            <span>
              You have unsaved Brew Schedule changes. Ingredient totals below reflect your live draft.
            </span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleCancelDraft}
              disabled={saveMutation.isPending}
              className="inline-flex items-center gap-1.5 px-4 py-2 min-h-[44px] rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-200 text-sm font-medium"
            >
              <RotateCcw className="w-4 h-4" />
              Cancel
            </button>
            <button
              type="button"
              onClick={() => saveMutation.mutate()}
              disabled={saveMutation.isPending}
              className="inline-flex items-center gap-1.5 px-4 py-2 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
            >
              <Save className="w-4 h-4" />
              {saveMutation.isPending ? 'Saving…' : 'Save Schedule'}
            </button>
          </div>
        </div>
      )}

      {/* Save-before-Order prompt */}
      {showSavePrompt && (
        <div className="bg-slate-900 border border-amber-500/50 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="text-sm text-slate-200">
            <strong>Save your schedule first?</strong> Order lists are generated from your saved Current Brew Schedule so
            supplier quantities stay in sync.
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setShowSavePrompt(false)}
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm"
            >
              Not Now
            </button>
            <button
              type="button"
              onClick={() => generateOrdersMutation.mutate(true)}
              disabled={generateOrdersMutation.isPending}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
            >
              <ShoppingCart className="w-4 h-4" />
              {generateOrdersMutation.isPending ? 'Generating…' : 'Save & Generate Order List'}
            </button>
          </div>
        </div>
      )}

      {activeView === 'current' ? (
        <div className="space-y-5">
          {/* Add Recipe to Schedule Bar */}
          <section className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
            <div className="flex flex-col md:flex-row md:items-end gap-3">
              <div className="flex-1 min-w-0">
                <label className="block text-xs uppercase tracking-wider text-slate-400 font-medium mb-1.5">
                  Add Recipe from My Recipes (A–Z)
                </label>
                <select
                  value={selectedRecipeId}
                  onChange={(e) => setSelectedRecipeId(e.target.value)}
                  className="w-full px-3.5 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100 focus:outline-none focus:border-amber-500/60"
                >
                  {sortedRecipes.length === 0 && <option value="">No recipes in My Recipes yet</option>}
                  {sortedRecipes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} {r.style_name ? `— ${r.style_name}` : ''} ({r.abv_pct.toFixed(1)}% ABV)
                    </option>
                  ))}
                </select>
              </div>
              <div className="w-full md:w-48">
                <label className="block text-xs uppercase tracking-wider text-slate-400 font-medium mb-1.5">
                  Target Brew Date
                </label>
                <input
                  type="date"
                  value={selectedDate}
                  onChange={(e) => setSelectedDate(e.target.value)}
                  className="w-full px-3.5 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100 focus:outline-none focus:border-amber-500/60"
                />
              </div>
              <button
                type="button"
                onClick={handleAddRecipe}
                disabled={!selectedRecipeId}
                className="inline-flex items-center justify-center gap-2 px-5 py-2.5 min-h-[46px] rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 text-sm font-semibold shrink-0"
              >
                <Plus className="w-4 h-4" />
                Add to Schedule
              </button>
            </div>
            <p className="text-[11px] text-slate-500 mt-2">
              Internal planning dates inside Carson only (no external calendar sync). Beers dated before {todayLocal}{' '}
              automatically move to <strong>Past Brews</strong>.
            </p>
          </section>

          {/* 2-Panel Workspace: Ordered Brew Queue (Left) + Aggregated Ingredients & Red-Shortage Impact (Right) */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
            {/* LEFT PANEL: Ordered Brew Queue */}
            <section className="xl:col-span-5 bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-slate-100 flex items-center gap-2">
                  <CalendarClock className="w-4 h-4 text-amber-400" />
                  Planned Brew Queue ({draftEntries.length})
                </h2>
                <span className="text-xs text-slate-400">Drag or use ↑ ↓ to reorder</span>
              </div>

              {isLoading ? (
                <div className="text-sm text-slate-400 py-8 text-center">Loading schedule…</div>
              ) : draftEntries.length === 0 ? (
                <div className="bg-slate-950/60 border border-dashed border-slate-800 rounded-xl p-6 text-center text-sm text-slate-400">
                  No beers queued yet. Pick a recipe above and click <strong>Add to Schedule</strong>.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {draftEntries.map((entry, idx) => {
                    const willMovePast = entry.scheduled_brew_date < todayLocal;
                    const meta = BATCH_STATUS_META[entry.status] ?? BATCH_STATUS_META.scheduled;
                    return (
                      <div
                        key={entry.key}
                        draggable
                        onDragStart={() => setDragIdx(idx)}
                        onDragOver={(e) => e.preventDefault()}
                        onDrop={() => handleDrop(idx)}
                        onDragEnd={() => setDragIdx(null)}
                        className={`rounded-xl p-3 border transition-colors ${
                          dragIdx === idx
                            ? 'bg-amber-950/30 border-amber-500/60'
                            : willMovePast
                            ? 'bg-slate-950/80 border-amber-500/40'
                            : 'bg-slate-950/70 border-slate-800 hover:border-slate-700'
                        }`}
                      >
                        <div className="flex items-start gap-2.5">
                          <div
                            className="pt-1 text-slate-500 cursor-grab active:cursor-grabbing shrink-0"
                            title="Drag to reorder"
                          >
                            <GripVertical className="w-4 h-4" />
                          </div>
                          <SrmSwatch srm={entry.target_color_srm} />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="text-xs font-mono font-bold text-amber-400">#{idx + 1}</span>
                              {entry.batch_number ? (
                                <Link
                                  to={`/batches/${entry.id}?tab=prep`}
                                  className="text-xs font-mono text-sky-400 hover:underline"
                                >
                                  {formatBatchCode(entry.batch_number)}
                                </Link>
                              ) : (
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 font-semibold">
                                  UNSAVED
                                </span>
                              )}
                              <span className={`text-[10px] px-1.5 py-0.5 rounded-full border ${meta.badgeClass}`}>
                                {meta.label}
                              </span>
                            </div>
                            <div className="font-semibold text-sm text-slate-100 truncate mt-0.5">
                              {entry.recipe_name}
                            </div>
                            {entry.style_name && (
                              <div className="text-xs text-slate-400 truncate">{entry.style_name}</div>
                            )}

                            <div className="mt-2.5 flex flex-wrap items-center gap-2">
                              <div className="flex items-center gap-1.5">
                                <Calendar className="w-3.5 h-3.5 text-slate-400" />
                                <input
                                  type="date"
                                  value={entry.scheduled_brew_date}
                                  onChange={(e) => handleDateChange(idx, e.target.value)}
                                  aria-label={`Brew date for ${entry.recipe_name}`}
                                  className="px-2 py-1 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-100 focus:outline-none focus:border-amber-500/50"
                                />
                              </div>

                              <div className="ml-auto flex items-center gap-1">
                                <button
                                  type="button"
                                  onClick={() => handleMove(idx, -1)}
                                  disabled={idx === 0}
                                  aria-label="Move up"
                                  title="Move up"
                                  className="w-9 h-9 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-30 border border-slate-800 flex items-center justify-center text-slate-300"
                                >
                                  <ArrowUp className="w-4 h-4" />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleMove(idx, 1)}
                                  disabled={idx === draftEntries.length - 1}
                                  aria-label="Move down"
                                  title="Move down"
                                  className="w-9 h-9 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-30 border border-slate-800 flex items-center justify-center text-slate-300"
                                >
                                  <ArrowDown className="w-4 h-4" />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleRemove(idx)}
                                  aria-label={`Remove ${entry.recipe_name}`}
                                  title="Remove from schedule"
                                  className="w-9 h-9 rounded-lg bg-slate-900 hover:bg-red-950/60 border border-slate-800 hover:border-red-500/40 flex items-center justify-center text-slate-400 hover:text-red-300"
                                >
                                  <Trash2 className="w-4 h-4" />
                                </button>
                              </div>
                            </div>

                            {willMovePast && (
                              <div className="mt-2 text-[11px] text-amber-300">
                                Date is before {todayLocal} — excluded from totals & moves to Past Brews on save.
                              </div>
                            )}

                            {entry.id && !isDirty && (
                              <div className="mt-2 pt-2 border-t border-slate-800/80 flex items-center justify-between text-xs">
                                <Link
                                  to={`/batches/${entry.id}?tab=prep`}
                                  className="text-amber-400 hover:underline inline-flex items-center gap-1 font-medium"
                                >
                                  Open Prep / Pull Sheet <ArrowRight className="w-3.5 h-3.5" />
                                </Link>
                                <Link
                                  to={`/batches/${entry.id}?tab=brew`}
                                  className="text-slate-400 hover:text-slate-200"
                                >
                                  Brew Day →
                                </Link>
                              </div>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Bottom Save / Cancel quick controls */}
              {draftEntries.length > 0 && isDirty && (
                <div className="pt-2 border-t border-slate-800 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={handleCancelDraft}
                    className="px-3.5 py-2 min-h-[44px] rounded-xl bg-slate-800 hover:bg-slate-700 text-sm"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => saveMutation.mutate()}
                    disabled={saveMutation.isPending}
                    className="inline-flex items-center gap-1.5 px-4 py-2 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
                  >
                    <Save className="w-4 h-4" />
                    {saveMutation.isPending ? 'Saving…' : 'Save Schedule'}
                  </button>
                </div>
              )}
            </section>

            {/* RIGHT PANEL: Aggregated Ingredients & Live Inventory Impact */}
            <section className="xl:col-span-7 bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <h2 className="font-semibold text-slate-100 flex items-center gap-2">
                    Aggregated Ingredients & Inventory Impact
                    {previewLoading && <span className="text-xs text-amber-400 font-normal">Updating…</span>}
                  </h2>
                  <p className="text-xs text-slate-400">
                    Combined totals across all beers in Current Brew Schedule. Click any ingredient for supplier page or
                    expand for per-batch breakdown.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleGenerateOrderClick}
                  disabled={shortageCount === 0 || generateOrdersMutation.isPending}
                  className="inline-flex items-center justify-center gap-2 px-4 py-2.5 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 text-sm font-semibold shrink-0"
                >
                  <ShoppingCart className="w-4 h-4" />
                  {generateOrdersMutation.isPending ? 'Generating…' : 'Generate Order List'}
                </button>
              </div>

              {/* Shortage Summary Banner */}
              {impacts.length > 0 && (
                <div
                  className={`rounded-xl px-3.5 py-2.5 text-sm border flex items-center justify-between gap-2 ${
                    shortageCount > 0
                      ? 'bg-red-950/45 border-red-500/50 text-red-200'
                      : 'bg-emerald-950/40 border-emerald-500/40 text-emerald-200'
                  }`}
                >
                  <div className="flex items-center gap-2 font-medium">
                    {shortageCount > 0 ? (
                      <>
                        <AlertTriangle className="w-4 h-4 text-red-400 shrink-0" />
                        <span>
                          {shortageCount} ingredient shortage{shortageCount === 1 ? '' : 's'} highlighted in RED across{' '}
                          {activeData?.current_schedule.length ?? 0} scheduled batch
                          {(activeData?.current_schedule.length ?? 0) === 1 ? '' : 'es'}.
                        </span>
                      </>
                    ) : (
                      <>
                        <Check className="w-4 h-4 text-emerald-400 shrink-0" />
                        <span>All ingredients in Current Brew Schedule are fully in stock!</span>
                      </>
                    )}
                  </div>
                </div>
              )}

              {/* Category Filter Pills */}
              {impacts.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => setCatFilter('all')}
                    className={`px-2.5 py-1 rounded-lg text-xs font-medium border ${
                      catFilter === 'all'
                        ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                        : 'bg-slate-950 text-slate-400 border-slate-800'
                    }`}
                  >
                    All ({impacts.length})
                  </button>
                  {shortageCount > 0 && (
                    <button
                      type="button"
                      onClick={() => setCatFilter('shortages')}
                      className={`px-2.5 py-1 rounded-lg text-xs font-semibold border ${
                        catFilter === 'shortages'
                          ? 'bg-red-500/25 text-red-200 border-red-500/60'
                          : 'bg-red-950/30 text-red-300 border-red-500/30'
                      }`}
                    >
                      Shortages ({shortageCount})
                    </button>
                  )}
                  {(['fermentable', 'hop', 'yeast', 'misc'] as IngredientCategory[]).map((c) => {
                    const cnt = impacts.filter((i) => i.category === c).length;
                    if (cnt === 0) return null;
                    return (
                      <button
                        key={c}
                        type="button"
                        onClick={() => setCatFilter(c)}
                        className={`px-2.5 py-1 rounded-lg text-xs font-medium border ${
                          catFilter === c
                            ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                            : 'bg-slate-950 text-slate-400 border-slate-800'
                        }`}
                      >
                        {CAT_LABELS[c]} ({cnt})
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Aggregated Ingredient Impact Table */}
              {filteredImpacts.length === 0 ? (
                <div className="text-sm text-slate-400 py-8 text-center bg-slate-950/50 rounded-xl border border-slate-800">
                  {impacts.length === 0
                    ? 'Add recipes to the Brew Schedule to see aggregated ingredient totals and inventory impact.'
                    : 'No ingredients match this filter.'}
                </div>
              ) : (
                <div className="space-y-2">
                  {filteredImpacts.map((imp) => {
                    const isOpen = !!expandedKeys[imp.key];
                    const linkUrl = imp.supplier_url || imp.fallback_search_url;
                    const remSign = imp.net_remaining < 0 ? '−' : '+';
                    const remAbs = formatQuantity(Math.abs(imp.net_remaining), imp.unit_kind, imp.category, prefs);

                    return (
                      <div
                        key={imp.key}
                        className={`rounded-xl border transition-colors overflow-hidden ${
                          imp.has_shortage
                            ? 'bg-red-950/35 border-red-500/50'
                            : 'bg-slate-950/60 border-slate-800'
                        }`}
                      >
                        <div className="p-3 flex flex-col sm:flex-row sm:items-center gap-2.5">
                          <div className="flex items-start gap-2 min-w-0 flex-1">
                            <button
                              type="button"
                              onClick={() =>
                                setExpandedKeys((prev) => ({ ...prev, [imp.key]: !prev[imp.key] }))
                              }
                              className="p-1 mt-0.5 rounded hover:bg-slate-800/80 text-slate-400 shrink-0"
                              aria-label="Toggle per-batch breakdown"
                            >
                              {isOpen ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                            </button>
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-2 flex-wrap">
                                <a
                                  href={linkUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className={`font-semibold text-sm hover:underline inline-flex items-center gap-1 ${
                                    imp.has_shortage ? 'text-red-200' : 'text-slate-100'
                                  }`}
                                >
                                  {imp.ingredient_name}
                                  <ExternalLink className="w-3 h-3 opacity-70 shrink-0" />
                                </a>
                                {imp.has_shortage && (
                                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-red-500/30 border border-red-500/60 text-red-200 font-bold uppercase tracking-wide">
                                    Short {formatQuantity(imp.shortage_quantity, imp.unit_kind, imp.category, prefs)}
                                  </span>
                                )}
                                {!imp.inventory_item_id && (
                                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-red-900/60 text-red-200 border border-red-500/40">
                                    Not in Inventory
                                  </span>
                                )}
                              </div>
                              <div className="text-xs text-slate-400 flex flex-wrap gap-x-2.5 gap-y-0.5 mt-0.5">
                                <span className="capitalize">{imp.category}</span>
                                <span>· {imp.supplier_name}</span>
                                {imp.location_text && <span>· {imp.location_text}</span>}
                                {imp.contributions.length > 1 && (
                                  <span>· Used in {imp.contributions.length} batches</span>
                                )}
                              </div>
                            </div>
                          </div>

                          {/* Quantities Grid */}
                          <div className="grid grid-cols-3 gap-3 text-right font-mono text-xs shrink-0 pl-7 sm:pl-0">
                            <div>
                              <div className="text-[10px] uppercase text-slate-500">Need</div>
                              <div className="font-semibold text-slate-100">
                                {formatQuantity(imp.total_required, imp.unit_kind, imp.category, prefs)}
                              </div>
                            </div>
                            <div>
                              <div className="text-[10px] uppercase text-slate-500">On Hand</div>
                              <div className="text-slate-300">
                                {formatQuantity(imp.on_hand_quantity, imp.unit_kind, imp.category, prefs)}
                              </div>
                            </div>
                            <div>
                              <div className="text-[10px] uppercase text-slate-500">Net Left</div>
                              <div
                                className={`font-bold ${
                                  imp.has_shortage ? 'text-red-400' : 'text-emerald-400'
                                }`}
                              >
                                {remSign}
                                {remAbs}
                              </div>
                            </div>
                          </div>
                        </div>

                        {/* Expandable Order-Aware Per-Batch Breakdown */}
                        {isOpen && (
                          <div className="px-3 pb-3 pt-2 border-t border-slate-800/80 bg-slate-950/60 space-y-1.5">
                            <div className="text-[11px] uppercase tracking-wider text-slate-500 font-medium">
                              Sequential Batch Demand (in Brew Queue Order)
                            </div>
                            {imp.contributions.map((c, ci) => {
                              const balSign = c.running_balance_after < 0 ? '−' : '+';
                              const balAbs = formatQuantity(
                                Math.abs(c.running_balance_after),
                                imp.unit_kind,
                                imp.category,
                                prefs,
                              );
                              return (
                                <div
                                  key={`${c.entry_key}-${ci}`}
                                  className={`flex items-center justify-between gap-2 text-xs px-2.5 py-1.5 rounded-lg ${
                                    c.causes_shortage ? 'bg-red-950/40 text-red-200' : 'bg-slate-900/80 text-slate-300'
                                  }`}
                                >
                                  <div className="truncate">
                                    <span className="font-mono text-amber-400 mr-1.5">#{c.schedule_order + 1}</span>
                                    <span className="font-medium">{c.recipe_name}</span>
                                    <span className="text-slate-500 ml-2">({c.scheduled_brew_date})</span>
                                  </div>
                                  <div className="flex items-center gap-3 font-mono shrink-0">
                                    <span>
                                      −{formatQuantity(c.required_quantity, imp.unit_kind, imp.category, prefs)}
                                    </span>
                                    <span
                                      className={`font-semibold ${
                                        c.causes_shortage ? 'text-red-400' : 'text-emerald-400'
                                      }`}
                                    >
                                      bal {balSign}
                                      {balAbs}
                                    </span>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          </div>
        </div>
      ) : (
        /* PAST BREWS VIEW (scheduled_brew_date < today) */
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
          <div>
            <h2 className="font-semibold text-slate-100 flex items-center gap-2">
              <History className="w-4 h-4 text-amber-400" />
              Past Brews (Dated Before {todayLocal})
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Scheduled beers whose brew date has passed are automatically moved here and excluded from Current Brew
              Schedule totals and order lists. Change a brew date to {todayLocal} or later to move it back into the
              Current Brew Schedule, or delete it permanently.
            </p>
          </div>

          {pastBrews.length === 0 ? (
            <div className="text-sm text-slate-400 py-10 text-center bg-slate-950/50 rounded-xl border border-slate-800">
              No past unbrewed scheduled beers.
            </div>
          ) : (
            <div className="space-y-2.5">
              {pastBrews.map((pb) => {
                const editVal = pastDateEdits[pb.id!] ?? pb.scheduled_brew_date;
                const willReturn = editVal >= todayLocal;
                return (
                  <div
                    key={pb.id}
                    className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  >
                    <div className="flex items-start gap-3 min-w-0">
                      <SrmSwatch srm={pb.target_color_srm} />
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-amber-400">
                            {formatBatchCode(pb.batch_number)}
                          </span>
                          <span className="text-xs text-slate-500">Original date: {pb.scheduled_brew_date}</span>
                        </div>
                        <div className="font-semibold text-sm text-slate-100 truncate">{pb.recipe_name}</div>
                        {pb.style_name && <div className="text-xs text-slate-400">{pb.style_name}</div>}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        type="date"
                        value={editVal}
                        onChange={(e) =>
                          setPastDateEdits((prev) => ({ ...prev, [pb.id!]: e.target.value }))
                        }
                        className="px-3 py-2 min-h-[42px] rounded-xl bg-slate-900 border border-slate-700 text-sm text-slate-100"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          reschedulePastMutation.mutate({ batchId: pb.id!, newDate: editVal })
                        }
                        disabled={reschedulePastMutation.isPending || editVal === pb.scheduled_brew_date}
                        className={`px-3.5 py-2 min-h-[42px] rounded-xl text-sm font-semibold disabled:opacity-40 ${
                          willReturn
                            ? 'bg-emerald-500 hover:bg-emerald-400 text-slate-950'
                            : 'bg-slate-800 hover:bg-slate-700 text-slate-200'
                        }`}
                      >
                        {willReturn ? 'Move to Current Schedule' : 'Update Date'}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          if (window.confirm(`Permanently delete ${pb.recipe_name} (${formatBatchCode(pb.batch_number)})?`)) {
                            deletePastMutation.mutate(pb.id!);
                          }
                        }}
                        disabled={deletePastMutation.isPending}
                        className="inline-flex items-center gap-1.5 px-3 py-2 min-h-[42px] rounded-xl bg-red-950/50 hover:bg-red-900/60 border border-red-500/40 text-red-200 text-sm"
                      >
                        <Trash2 className="w-4 h-4" />
                        Delete
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
