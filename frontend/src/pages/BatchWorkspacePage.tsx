import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  Beer,
  BookOpen,
  Calendar,
  ClipboardCheck,
  Flame,
  Thermometer,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { BATCH_STATUS_META, formatBatchCode } from '../components/BatchesSubNav';
import { BrewDayGuideTab } from '../components/batch/BrewDayGuideTab';
import { FermentationTab } from '../components/batch/FermentationTab';
import { PrepPullSheetTab } from '../components/batch/PrepPullSheetTab';
import { ServingKegTab } from '../components/batch/ServingKegTab';
import { RecipeDetailContent } from '../components/RecipeDetailContent';
import { SrmSwatch } from '../components/SrmSwatch';
import { DEFAULT_UNITS } from '../lib/units';

type StageTab = 'recipe' | 'prep' | 'brew' | 'ferm' | 'keg';

const STAGE_TABS: Array<{ id: StageTab; step: string; label: string; shortLabel: string; icon: any }> = [
  { id: 'recipe', step: '1', label: 'Recipe', shortLabel: 'Recipe', icon: BookOpen },
  { id: 'prep', step: '2', label: 'Prep / Pull', shortLabel: 'Prep', icon: ClipboardCheck },
  { id: 'brew', step: '3', label: 'Brew Day', shortLabel: 'Brew', icon: Flame },
  { id: 'ferm', step: '4', label: 'Fermentation', shortLabel: 'Ferm', icon: Thermometer },
  { id: 'keg', step: '5', label: 'Serving / Keg', shortLabel: 'Keg', icon: Beer },
];

export function BatchWorkspacePage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; msg: string } | null>(null);
  const [editDate, setEditDate] = useState<string | null>(null);

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: batch, isLoading, error } = useQuery({
    queryKey: ['batch', id],
    queryFn: () => api.getBatch(id!),
    enabled: Boolean(id),
  });

  const rawTab = (searchParams.get('tab') || '').toLowerCase() as StageTab;
  const activeTab: StageTab = STAGE_TABS.some((t) => t.id === rawTab)
    ? rawTab
    : ((batch ? BATCH_STATUS_META[batch.status]?.defaultTab : 'prep') as StageTab);

  const setTab = (t: StageTab) => {
    setSearchParams({ tab: t }, { replace: true });
  };

  const notify = (kind: 'ok' | 'err', msg: string) => setToast({ kind, msg });

  const dateMutation = useMutation({
    mutationFn: (scheduled_brew_date: string) => api.patchBatch(id!, { scheduled_brew_date }),
    onSuccess: (updated) => {
      qc.setQueryData(['batch', id], updated);
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      setEditDate(null);
      notify('ok', 'Scheduled brew date updated.');
    },
    onError: (err: any) => notify('err', err?.message || 'Failed to update date.'),
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteBatch(id!),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      navigate('/batches');
    },
    onError: (err: any) => notify('err', err?.message || 'Failed to delete batch.'),
  });

  if (isLoading) {
    return <div className="py-12 text-center text-slate-400">Loading batch workspace…</div>;
  }
  if (error || !batch) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center space-y-3">
        <div className="text-red-300 font-semibold">Batch not found</div>
        <Link to="/batches" className="text-amber-400 hover:underline text-sm">
          ← Back to Batches
        </Link>
      </div>
    );
  }

  const meta = BATCH_STATUS_META[batch.status] ?? BATCH_STATUS_META.scheduled;

  return (
    <div className="space-y-5">
      {/* Top Batch Workspace Header */}
      <div className="space-y-3">
        <div className="flex items-center justify-between gap-2 text-xs text-slate-400">
          <Link to="/batches" className="inline-flex items-center gap-1.5 hover:text-amber-400">
            <ArrowLeft className="w-4 h-4" />
            All Batches
          </Link>
          <Link to="/batches/schedule" className="hover:text-amber-400">
            Edit Brew Schedule →
          </Link>
        </div>

        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-start gap-3 min-w-0">
            <SrmSwatch srm={batch.target_color_srm} />
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-mono text-sm font-bold text-amber-400">
                  {formatBatchCode(batch.batch_number)}
                </span>
                <span className={`text-xs px-2.5 py-0.5 rounded-full border font-semibold ${meta.badgeClass}`}>
                  {meta.label}
                </span>
                {batch.fermenter_code_snapshot && batch.status === 'fermenting' && (
                  <span className="text-xs font-mono px-2 py-0.5 rounded-full bg-purple-500/20 text-purple-300 border border-purple-500/40">
                    {batch.fermenter_code_snapshot}
                  </span>
                )}
                {batch.keg_code_snapshot && batch.status === 'serving' && (
                  <span className="text-xs font-mono px-2 py-0.5 rounded-full bg-sky-500/20 text-sky-300 border border-sky-500/40">
                    {batch.keg_code_snapshot}
                  </span>
                )}
              </div>
              <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-100 truncate mt-0.5">
                {batch.name}
              </h1>
              <div className="text-xs text-slate-400 flex flex-wrap items-center gap-x-3 gap-y-1 mt-0.5">
                {batch.style_name && <span>{batch.style_name}</span>}
                <span>· {batch.equipment_profile_name}</span>
                {batch.scheduled_brew_date && <span>· Scheduled {batch.scheduled_brew_date}</span>}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => {
                if (window.confirm(`Permanently delete batch ${formatBatchCode(batch.batch_number)} (${batch.name})?`)) {
                  deleteMutation.mutate();
                }
              }}
              className="inline-flex items-center gap-1.5 px-3 py-2 min-h-[40px] rounded-xl bg-slate-900 hover:bg-red-950/60 border border-slate-800 hover:border-red-500/40 text-xs text-slate-400 hover:text-red-300"
            >
              <Trash2 className="w-4 h-4" />
              Delete Batch
            </button>
          </div>
        </div>

        {/* 5-Stage Stepper Bar (48px Touch Targets) */}
        <div className="grid grid-cols-5 gap-1.5 sm:gap-2 bg-slate-900/90 border border-slate-800 p-1.5 rounded-2xl sticky top-14 md:top-2 z-20 backdrop-blur">
          {STAGE_TABS.map((t) => {
            const Icon = t.icon;
            const isActive = activeTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`min-h-[48px] px-2 py-2 rounded-xl text-xs sm:text-sm font-semibold flex flex-col sm:flex-row items-center justify-center gap-1 sm:gap-2 transition-colors ${
                  isActive
                    ? 'bg-amber-500 text-slate-950 shadow'
                    : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/80'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="sm:hidden text-[11px] leading-none">{t.shortLabel}</span>
                <span className="hidden sm:inline">
                  ({t.step}) {t.label}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {toast && (
        <div
          className={`rounded-xl px-4 py-3 text-sm flex items-center justify-between border ${
            toast.kind === 'ok'
              ? 'bg-emerald-950/50 border-emerald-500/40 text-emerald-200'
              : 'bg-red-950/50 border-red-500/40 text-red-200'
          }`}
        >
          <span>{toast.msg}</span>
          <button type="button" onClick={() => setToast(null)} className="p-1">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* TAB 1: Frozen Brewing Recipe Snapshot */}
      {activeTab === 'recipe' && (
        <div className="space-y-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="text-sm text-slate-300">
              <div className="font-semibold text-slate-100">Frozen Batch Recipe Snapshot</div>
              <div className="text-xs text-slate-400">
                Snapshotted at schedule time so later edits to the master recipe never alter this historical batch.
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1.5">
                <Calendar className="w-4 h-4 text-slate-400" />
                <input
                  type="date"
                  value={editDate ?? batch.scheduled_brew_date ?? ''}
                  onChange={(e) => setEditDate(e.target.value)}
                  className="px-2.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-xs text-slate-100"
                />
                {editDate !== null && editDate !== (batch.scheduled_brew_date ?? '') && (
                  <button
                    type="button"
                    onClick={() => dateMutation.mutate(editDate)}
                    disabled={dateMutation.isPending}
                    className="px-3 py-2 rounded-xl bg-amber-500 text-slate-950 text-xs font-semibold"
                  >
                    Save Date
                  </button>
                )}
              </div>
              {batch.recipe_id && (
                <Link
                  to={`/recipes/${batch.recipe_id}`}
                  className="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium text-amber-300"
                >
                  View Master Recipe
                </Link>
              )}
            </div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
            <RecipeDetailContent
              recipe_spec={batch.brewing_spec}
              style_name={batch.style_name}
              og={batch.actual_og ?? batch.target_og}
              fg={batch.actual_fg ?? batch.target_fg}
              abv_pct={batch.actual_abv_pct ?? batch.target_abv_pct}
              ibu={batch.target_ibu}
              color_srm={batch.target_color_srm}
              notes={batch.brew_day_notes}
              prefs={prefs}
            />
          </div>
        </div>
      )}

      {/* TAB 2: Stage 2 — Prep / Pull Sheet */}
      {activeTab === 'prep' && (
        <PrepPullSheetTab
          batch={batch}
          prefs={prefs}
          onGoToBrewDay={() => setTab('brew')}
          onNotify={notify}
        />
      )}

      {/* TAB 3: Stage 3 — Brew Day Guide */}
      {activeTab === 'brew' && (
        <BrewDayGuideTab
          batch={batch}
          prefs={prefs}
          onGoToFerm={() => setTab('ferm')}
          onNotify={notify}
        />
      )}

      {/* TAB 4: Stage 4 — Fermentation Tracker */}
      {activeTab === 'ferm' && (
        <FermentationTab
          batch={batch}
          prefs={prefs}
          onGoToKeg={() => setTab('keg')}
          onNotify={notify}
        />
      )}

      {/* TAB 5: Stage 5 — Serving / Kegging */}
      {activeTab === 'keg' && <ServingKegTab batch={batch} onNotify={notify} />}
    </div>
  );
}
