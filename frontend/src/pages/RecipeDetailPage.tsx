import { ChangeEvent, useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  FileText,
  ImagePlus,
  Pencil,
  Save,
  Scale,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { RecipeDetailContent } from '../components/RecipeDetailContent';
import { ALLOWED_LOGO_ACCEPT, RecipeLogo, validateLogoFile } from '../components/RecipeLogo';
import { DEFAULT_UNITS, formatVolume, galToMl, mlToGal } from '../lib/units';

const WRITE_UP_MAX_LENGTH = 1000;

export function RecipeDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const logoInputRef = useRef<HTMLInputElement | null>(null);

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

  const [editingWriteUp, setEditingWriteUp] = useState(false);
  const [writeUpDraft, setWriteUpDraft] = useState('');
  const [writeUpSaved, setWriteUpSaved] = useState(false);

  const initialLogoWarning =
    (location.state as { logoWarning?: string } | null)?.logoWarning ?? null;
  const [logoError, setLogoError] = useState<string | null>(initialLogoWarning);

  useEffect(() => {
    if (recipe) {
      setNotesDraft(recipe.notes || '');
    }
  }, [recipe?.id, recipe?.notes]);

  useEffect(() => {
    if (recipe && !editingWriteUp) {
      setWriteUpDraft(recipe.write_up || '');
    }
  }, [recipe?.id, recipe?.write_up, editingWriteUp]);

  const saveWriteUpMut = useMutation({
    mutationFn: () => {
      if (!recipe) throw new Error('Recipe not loaded');
      return api.patchRecipeMetadata(recipe.id, { write_up: writeUpDraft });
    },
    onSuccess: (updated) => {
      qc.setQueryData(['recipe', updated.id], updated);
      qc.invalidateQueries({ queryKey: ['recipe', updated.id] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      setEditingWriteUp(false);
      setWriteUpSaved(true);
      setTimeout(() => setWriteUpSaved(false), 2500);
    },
  });

  const saveNotesMut = useMutation({
    mutationFn: () => {
      if (!recipe) throw new Error('Recipe not loaded');
      return api.patchRecipeMetadata(recipe.id, { notes: notesDraft });
    },
    onSuccess: (updated) => {
      qc.setQueryData(['recipe', updated.id], updated);
      qc.invalidateQueries({ queryKey: ['recipe', updated.id] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      setNotesSaved(true);
      setTimeout(() => setNotesSaved(false), 2500);
    },
  });

  const uploadLogoMut = useMutation({
    mutationFn: (file: File) => api.uploadRecipeLogo(id!, file),
    onSuccess: (updated) => {
      setLogoError(null);
      qc.setQueryData(['recipe', updated.id], updated);
      qc.invalidateQueries({ queryKey: ['recipe', updated.id] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
    onError: (err: Error) => {
      setLogoError(err.message || 'Failed to upload logo.');
    },
  });

  const deleteLogoMut = useMutation({
    mutationFn: () => api.deleteRecipeLogo(id!),
    onSuccess: (updated) => {
      setLogoError(null);
      qc.setQueryData(['recipe', updated.id], updated);
      qc.invalidateQueries({ queryKey: ['recipe', updated.id] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
    onError: (err: Error) => {
      setLogoError(err.message || 'Failed to remove logo.');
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

  const handleLogoFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    const validationErr = validateLogoFile(file);
    if (validationErr) {
      setLogoError(validationErr);
      return;
    }
    setLogoError(null);
    uploadLogoMut.mutate(file);
  };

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
  const logoBusy = uploadLogoMut.isPending || deleteLogoMut.isPending;
  const hasWriteUp = Boolean((recipe.write_up || '').trim());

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

      {/* Recipe Detail Card */}
      <div className="bg-slate-900 border border-slate-700 rounded-2xl overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3.5 min-w-0">
              <RecipeLogo logoUrl={recipe.logo_url} name={recipe.name} srm={recipe.color_srm} size="lg" />
              <div className="min-w-0 space-y-1">
                <h1 className="font-bold text-lg truncate">{recipe.name}</h1>
                <p className="text-xs text-slate-400 truncate">
                  {bjcp?.code ? `${bjcp.code} · ` : ''}
                  {bjcp?.name || recipe.style_name || 'No style'} · {recipe.author || 'Big Trees Brewing'} ·{' '}
                  {formatVolume(recipe.batch_size_ml, prefs)}
                </p>
                <div className="flex flex-wrap items-center gap-2 pt-0.5">
                  <input
                    ref={logoInputRef}
                    type="file"
                    accept={ALLOWED_LOGO_ACCEPT}
                    onChange={handleLogoFileChange}
                    className="hidden"
                  />
                  <button
                    type="button"
                    disabled={logoBusy}
                    onClick={() => logoInputRef.current?.click()}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-xs font-medium text-slate-200 border border-slate-700"
                  >
                    <ImagePlus className="w-3.5 h-3.5 text-amber-400" />
                    {uploadLogoMut.isPending
                      ? 'Uploading…'
                      : recipe.logo_url
                      ? 'Change Logo'
                      : 'Upload Logo'}
                  </button>
                  {recipe.logo_url && (
                    <button
                      type="button"
                      disabled={logoBusy}
                      onClick={() => deleteLogoMut.mutate()}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-xs text-rose-400 hover:bg-rose-500/10 disabled:opacity-50"
                    >
                      <X className="w-3.5 h-3.5" />
                      {deleteLogoMut.isPending ? 'Removing…' : 'Remove'}
                    </button>
                  )}
                </div>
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

          {logoError && (
            <div className="text-xs text-rose-300 bg-rose-950/40 border border-rose-500/30 rounded-lg px-3 py-2 flex items-center justify-between gap-2">
              <span>{logoError}</span>
              <button
                type="button"
                onClick={() => setLogoError(null)}
                className="text-rose-400 hover:text-rose-200"
                aria-label="Dismiss logo error"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>

        <div className="p-5 space-y-5">
          {/* Short Write-Up Section (visible only on My Recipe Details) */}
          {editingWriteUp ? (
            <div className="bg-slate-950/70 border border-amber-500/30 rounded-xl p-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs uppercase font-semibold text-amber-300 inline-flex items-center gap-1.5">
                  <BookOpen className="w-3.5 h-3.5" /> Short Write-Up
                </h3>
                <span className="text-[11px] font-mono text-slate-400">
                  {writeUpDraft.length} / {WRITE_UP_MAX_LENGTH}
                </span>
              </div>
              <textarea
                rows={3}
                maxLength={WRITE_UP_MAX_LENGTH}
                value={writeUpDraft}
                onChange={(e) => setWriteUpDraft(e.target.value)}
                placeholder="Write a concise description of this beer — aroma, flavor profile, inspiration, or tasting blurb…"
                className="w-full px-3 py-2.5 bg-slate-900 border border-slate-800 focus:border-amber-500/60 outline-none rounded-xl text-sm text-slate-200 placeholder:text-slate-500"
              />
              {saveWriteUpMut.isError && (
                <p className="text-xs text-rose-400">
                  {(saveWriteUpMut.error as Error)?.message || 'Failed to save write-up.'}
                </p>
              )}
              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  disabled={saveWriteUpMut.isPending}
                  onClick={() => {
                    setWriteUpDraft(recipe.write_up || '');
                    setEditingWriteUp(false);
                  }}
                  className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={saveWriteUpMut.isPending}
                  onClick={() => saveWriteUpMut.mutate()}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-semibold text-xs"
                >
                  <Save className="w-3.5 h-3.5" /> {saveWriteUpMut.isPending ? 'Saving…' : 'Save Write-Up'}
                </button>
              </div>
            </div>
          ) : hasWriteUp ? (
            <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs uppercase font-semibold text-slate-400 inline-flex items-center gap-1.5">
                  <BookOpen className="w-3.5 h-3.5 text-amber-400" /> Short Write-Up
                </h3>
                <div className="flex items-center gap-2">
                  {writeUpSaved && (
                    <span className="text-xs text-emerald-400 font-medium">Saved!</span>
                  )}
                  <button
                    type="button"
                    onClick={() => {
                      setWriteUpDraft(recipe.write_up || '');
                      setEditingWriteUp(true);
                    }}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800/80 hover:bg-slate-800 text-xs font-medium text-slate-300"
                  >
                    <Pencil className="w-3 h-3" /> Edit
                  </button>
                </div>
              </div>
              <p className="text-sm text-slate-200 leading-relaxed whitespace-pre-line">
                {recipe.write_up}
              </p>
            </div>
          ) : (
            <div className="flex items-center justify-between gap-3 bg-slate-950/40 border border-dashed border-slate-800 rounded-xl px-4 py-2.5">
              <span className="text-xs text-slate-400 inline-flex items-center gap-1.5">
                <BookOpen className="w-3.5 h-3.5 text-slate-500" />
                No short write-up yet for this recipe.
              </span>
              <button
                type="button"
                onClick={() => {
                  setWriteUpDraft('');
                  setEditingWriteUp(true);
                }}
                className="text-xs font-semibold text-amber-400 hover:text-amber-300 shrink-0"
              >
                + Add a short write-up
              </button>
            </div>
          )}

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

          {/* Brewing Notes Section */}
          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-xs uppercase font-semibold text-slate-400 inline-flex items-center gap-1.5">
                <FileText className="w-3.5 h-3.5 text-amber-400" /> Brewing Notes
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
