import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  CalendarClock,
  CheckCircle2,
  FileText,
  Pencil,
  Save,
  Scale,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import { RecipeDetailContent } from '../components/RecipeDetailContent';
import { SrmSwatch } from '../components/SrmSwatch';
import { DEFAULT_UNITS, formatVolume, galToMl, mlToGal } from '../lib/units';

export function RecipeDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: recipe, isLoading, error } = useQuery({
    queryKey: ['recipe', id],
    queryFn: () => api.getRecipe(id!),
    enabled: Boolean(id),
  });

  const [scaleInput, setScaleInput] = useState('');
  const [showStockQty, setShowStockQty] = useState(false);
  const [notesDraft, setNotesDraft] = useState('');
  const [notesSaved, setNotesSaved] = useState(false);

  useEffect(() => {
    if (recipe) {
      setNotesDraft(recipe.notes || '');
    }
  }, [recipe?.id, recipe?.notes]);

  const saveNotesMut = useMutation({
    mutationFn: () => {
      if (!recipe) throw new Error('Recipe not loaded');
      return api.updateRecipe(recipe.id, {
        source_library_id: recipe.source_library_id ?? null,
        equipment_profile_id: recipe.equipment_profile_id ?? null,
        name: recipe.name,
        author: recipe.author,
        style_name: recipe.style_name,
        recipe_type: recipe.recipe_type,
        status: recipe.status,
        batch_size_ml: recipe.batch_size_ml,
        boil_time_min: recipe.boil_time_min,
        efficiency_pct: recipe.efficiency_pct,
        recipe_spec: recipe.recipe_spec,
        tags: recipe.tags ?? [],
        rating: recipe.rating ?? null,
        notes: notesDraft,
      });
    },
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ['recipe', updated.id] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      setNotesSaved(true);
      setTimeout(() => setNotesSaved(false), 2500);
    },
  });

  const scaleMut = useMutation({
    mutationFn: (targetVal: number) =>
      api.scaleRecipe(id!, {
        target_batch_size_ml: prefs.unit_system === 'metric' ? targetVal * 1000 : galToMl(targetVal),
      }),
    onSuccess: (scaled) => {
      qc.invalidateQueries({ queryKey: ['recipe', scaled.id] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      setScaleInput('');
    },
  });

  const deleteMut = useMutation({
    mutationFn: () => api.deleteRecipe(id!),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      navigate('/recipes');
    },
  });

  if (isLoading) {
    return <div className="text-slate-400 py-12 text-center">Loading recipe…</div>;
  }

  if (error || !recipe) {
    return (
      <div className="space-y-4">
        <button
          onClick={() => navigate('/recipes')}
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white"
        >
          <ArrowLeft className="w-4 h-4" /> Back to My Recipes
        </button>
        <div className="bg-slate-900 border border-rose-500/30 rounded-2xl p-6 text-rose-300 text-sm">
          Recipe not found.
        </div>
      </div>
    );
  }

  const bjcp = recipe.recipe_spec.bjcp_style;
  const sr = recipe.stock_readiness;
  const defaultScalePlaceholder =
    prefs.unit_system === 'metric'
      ? (recipe.batch_size_ml / 1000).toFixed(1)
      : mlToGal(recipe.batch_size_ml).toFixed(1);

  return (
    <div className="space-y-4 max-w-3xl mx-auto">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          onClick={() => navigate('/recipes')}
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white"
        >
          <ArrowLeft className="w-4 h-4" /> Back to My Recipes
        </button>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-800 rounded-xl px-2 py-1">
            <Scale className="w-3.5 h-3.5 text-slate-400" />
            <input
              type="number"
              step="0.5"
              min="0.5"
              value={scaleInput}
              onChange={(e) => setScaleInput(e.target.value)}
              placeholder={defaultScalePlaceholder}
              className="w-14 bg-transparent text-xs font-mono text-slate-100 outline-none"
              aria-label="Scale batch volume"
            />
            <span className="text-[11px] text-slate-500">{prefs.unit_system === 'metric' ? 'L' : 'gal'}</span>
            <button
              type="button"
              disabled={scaleMut.isPending || !(parseFloat(scaleInput) > 0)}
              onClick={() => {
                const v = parseFloat(scaleInput);
                if (v > 0) scaleMut.mutate(v);
              }}
              className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-xs font-semibold text-slate-200"
            >
              {scaleMut.isPending ? '…' : 'Scale'}
            </button>
          </div>
          <Link
            to={`/batches/schedule?addRecipe=${recipe.id}`}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-amber-300 font-semibold text-sm"
          >
            <CalendarClock className="w-4 h-4" /> Schedule Batch
          </Link>
          <Link
            to={`/recipes/${recipe.id}/edit`}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm"
          >
            <Pencil className="w-4 h-4" /> Edit Recipe
          </Link>
        </div>
      </div>

      {/* Recipe Detail Card — matches Recipe Library Detail format & style */}
      <div className="bg-slate-900 border border-slate-700 rounded-2xl overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <SrmSwatch srm={recipe.color_srm} size="lg" />
            <div className="min-w-0">
              <h1 className="font-bold text-lg truncate">{recipe.name}</h1>
              <p className="text-xs text-slate-400 truncate">
                {bjcp?.code ? `${bjcp.code} · ` : ''}
                {bjcp?.name || recipe.style_name || 'No style'} · {recipe.author || 'Big Trees Brewing'} ·{' '}
                {formatVolume(recipe.batch_size_ml, prefs)}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {sr && sr.total_count > 0 && (
              <button
                type="button"
                onClick={() => setShowStockQty((v) => !v)}
                aria-pressed={showStockQty}
                title={showStockQty ? 'Click to hide stock quantities' : 'Click to show stock quantities'}
                className={`inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1 rounded-full transition-colors cursor-pointer ${
                  sr.status === 'in_stock'
                    ? `bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 ${showStockQty ? 'ring-1 ring-emerald-400/60' : ''}`
                    : `bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 ${showStockQty ? 'ring-1 ring-amber-400/60' : ''}`
                }`}
              >
                {sr.status === 'in_stock' ? (
                  <CheckCircle2 className="w-3.5 h-3.5" />
                ) : (
                  <AlertCircle className="w-3.5 h-3.5" />
                )}
                {sr.matched_count}/{sr.total_count} in stock
              </button>
            )}
            <span className="text-[11px] uppercase font-bold px-2.5 py-1 rounded-full bg-slate-800 text-slate-300">
              {recipe.status.replace('_', ' ')}
            </span>
          </div>
        </div>

        <div className="p-5 space-y-5">
          <RecipeDetailContent
            recipe_spec={recipe.recipe_spec}
            style_name={recipe.style_name}
            og={recipe.og}
            fg={recipe.fg}
            abv_pct={recipe.abv_pct}
            ibu={recipe.ibu}
            color_srm={recipe.color_srm}
            prefs={prefs}
            ingredientLinks={recipe.ingredient_links}
            showInventoryMeta
            showStockQty={showStockQty}
          />

          {/* Notes Section */}
          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-xs uppercase font-semibold text-slate-400 inline-flex items-center gap-1.5">
                <FileText className="w-3.5 h-3.5 text-amber-400" /> Notes
              </h3>
              <div className="flex items-center gap-2">
                {notesSaved && (
                  <span className="text-xs text-emerald-400 font-medium">Saved!</span>
                )}
                {notesDraft !== (recipe.notes || '') && (
                  <button
                    type="button"
                    disabled={saveNotesMut.isPending}
                    onClick={() => saveNotesMut.mutate()}
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-semibold text-xs"
                  >
                    <Save className="w-3.5 h-3.5" /> {saveNotesMut.isPending ? 'Saving…' : 'Save Notes'}
                  </button>
                )}
              </div>
            </div>
            <textarea
              rows={4}
              value={notesDraft}
              onChange={(e) => setNotesDraft(e.target.value)}
              placeholder="Add brew day notes, tasting observations, water adjustments, or tweaks for next batch…"
              className="w-full px-3 py-2.5 bg-slate-900 border border-slate-800 focus:border-amber-500/60 outline-none rounded-xl text-sm text-slate-200 placeholder:text-slate-500"
            />
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-slate-800 flex items-center justify-between gap-3">
          <button
            onClick={() => deleteMut.mutate()}
            disabled={deleteMut.isPending}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-rose-400 hover:bg-rose-500/10 text-sm"
          >
            <Trash2 className="w-4 h-4" /> Delete
          </button>
          <Link
            to={`/recipes/${recipe.id}/edit`}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm"
          >
            <Pencil className="w-4 h-4" /> Edit Recipe
          </Link>
        </div>
      </div>
    </div>
  );
}
