import { useMemo, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  MapPin,
  PackageMinus,
  RotateCcw,
} from 'lucide-react';
import { api, type BatchDetail, type BatchIngredient, type IngredientCategory } from '../../api/client';

const INGREDIENT_TYPE_META: Record<IngredientCategory, { label: string; className: string }> = {
  fermentable: {
    label: 'Fermentable',
    className: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  },
  hop: {
    label: 'Hop',
    className: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
  },
  yeast: {
    label: 'Yeast',
    className: 'bg-purple-500/15 text-purple-300 border-purple-500/35',
  },
  misc: {
    label: 'Misc',
    className: 'bg-sky-500/15 text-sky-300 border-sky-500/35',
  },
};
import {
  formatLovibond,
  formatQuantity,
  gToLb,
  gToOz,
  lbToG,
  ozToG,
  type UnitPrefs,
} from '../../lib/units';

interface Props {
  batch: BatchDetail;
  prefs: UnitPrefs;
  onGoToBrewDay: () => void;
  onNotify: (kind: 'ok' | 'err', msg: string) => void;
}

export function PrepPullSheetTab({ batch, prefs, onGoToBrewDay, onNotify }: Props) {
  const qc = useQueryClient();
  const [editingIngId, setEditingIngId] = useState<string | null>(null);
  const [overrideInput, setOverrideInput] = useState('');

  const isDeducted = Boolean(batch.inventory_deducted_at);

  const pullMutation = useMutation({
    mutationFn: ({
      ingId,
      pulled,
      actual_pulled_quantity,
    }: {
      ingId: string;
      pulled: boolean;
      actual_pulled_quantity?: number | null;
    }) => api.pullBatchIngredient(batch.id, ingId, { pulled, actual_pulled_quantity }),
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['batches'] });
      setEditingIngId(null);
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to update ingredient pull state.'),
  });

  const commitMutation = useMutation({
    mutationFn: () => api.commitPrep(batch.id),
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onNotify(
        'ok',
        updated.warnings.length > 0
          ? `Inventory deducted with ${updated.warnings.length} note(s).`
          : 'Pulled ingredients atomically deducted from Inventory! Batch is Prepped.',
      );
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to commit prep deduction.'),
  });

  const undoMutation = useMutation({
    mutationFn: () => api.undoPrep(batch.id),
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onNotify('ok', 'Prep inventory deduction reversed cleanly. Pull sheet re-opened.');
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to undo prep.'),
  });

  // Group ingredients by storage location preserving backend location sort order
  const groups = useMemo(() => {
    const map = new Map<string, BatchIngredient[]>();
    for (const ing of batch.ingredients) {
      const loc = ing.location_snapshot?.trim() || 'Unassigned Location';
      if (!map.has(loc)) map.set(loc, []);
      map.get(loc)!.push(ing);
    }
    return Array.from(map.entries());
  }, [batch.ingredients]);

  const totalCount = batch.ingredients.length;
  const pulledCount = batch.ingredients.filter((i) => i.pulled).length;
  const pct = totalCount > 0 ? Math.round((pulledCount / totalCount) * 100) : 0;

  const getOverrideUnit = (ing: BatchIngredient): string => {
    if (ing.unit_kind === 'count') return ing.category === 'yeast' ? 'pkg' : 'units';
    if (ing.unit_kind === 'volume_ml') return 'mL';
    if (prefs.unit_system === 'metric') return 'g';
    return ing.category === 'hop' || ing.required_quantity < 453.59 ? 'oz' : 'lb';
  };

  const openOverride = (ing: BatchIngredient) => {
    const qty = ing.actual_pulled_quantity ?? ing.required_quantity;
    const unit = getOverrideUnit(ing);
    let display = qty;
    if (unit === 'oz') display = gToOz(qty);
    else if (unit === 'lb') display = gToLb(qty);
    setOverrideInput(String(Number(display.toFixed(2))));
    setEditingIngId(ing.id);
  };

  const saveOverride = (ing: BatchIngredient) => {
    const val = parseFloat(overrideInput);
    if (!Number.isFinite(val) || val < 0) return;
    const unit = getOverrideUnit(ing);
    let canonical = val;
    if (unit === 'oz') canonical = ozToG(val);
    else if (unit === 'lb') canonical = lbToG(val);
    pullMutation.mutate({ ingId: ing.id, pulled: true, actual_pulled_quantity: canonical });
  };

  return (
    <div className="space-y-4">
      {/* Top Progress + Wake Lock Strip */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-sm font-semibold text-slate-100">
              Prep / Pull Sheet — {pulledCount} / {totalCount} pulled ({pct}%)
            </div>
            <p className="text-xs text-slate-400">
              Grouped by storage location. Tap any row to check off as you weigh, or edit the pulled weight.
            </p>
          </div>

        </div>

        <div className="w-full h-2.5 rounded-full bg-slate-950 overflow-hidden border border-slate-800">
          <div
            className={`h-full transition-all duration-300 ${
              isDeducted ? 'bg-emerald-500' : 'bg-amber-500'
            }`}
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>

      {/* Already Deducted Banner */}
      {isDeducted && (
        <div className="bg-emerald-950/45 border border-emerald-500/45 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5 text-emerald-200">
            <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
            <div className="text-sm">
              <div className="font-semibold">Ingredients Deducted from Inventory</div>
              <div className="text-xs text-emerald-300/80">
                Committed {new Date(batch.inventory_deducted_at!).toLocaleString()}. Double-deduction is locked.
              </div>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => {
                if (window.confirm('Reverse all inventory deductions for this batch and re-open Prep?')) {
                  undoMutation.mutate();
                }
              }}
              disabled={undoMutation.isPending}
              className="inline-flex items-center gap-1.5 px-3.5 py-2.5 min-h-[44px] rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-200 text-xs font-medium"
            >
              <RotateCcw className="w-4 h-4" />
              {undoMutation.isPending ? 'Reversing…' : 'Undo / Re-open Prep'}
            </button>
            <button
              type="button"
              onClick={onGoToBrewDay}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
            >
              Start Brew Day <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Warnings after deduction */}
      {batch.warnings && batch.warnings.length > 0 && (
        <div className="bg-amber-950/40 border border-amber-500/40 rounded-xl p-3.5 text-xs text-amber-200 space-y-1">
          <div className="font-semibold flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4 text-amber-400" />
            Prep Deduction Notes
          </div>
          {batch.warnings.map((w, i) => (
            <div key={i}>• {w}</div>
          ))}
        </div>
      )}

      {/* Location-Grouped Pull Sheet */}
      {groups.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center text-slate-400 text-sm">
          No ingredients in this batch snapshot.
        </div>
      ) : (
        <div className="space-y-4">
          {groups.map(([location, items]) => (
            <section key={location} className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">
              <div className="px-4 py-2.5 bg-slate-950/70 border-b border-slate-800 flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-300">
                  <MapPin className="w-3.5 h-3.5" />
                  {location}
                </div>
                <span className="text-xs text-slate-400">
                  {items.filter((i) => i.pulled).length}/{items.length} pulled
                </span>
              </div>

              <div className="divide-y divide-slate-800/80">
                {items.map((ing) => {
                  const displayQty = ing.actual_pulled_quantity ?? ing.required_quantity;
                  const isOverridden =
                    ing.actual_pulled_quantity !== null &&
                    ing.actual_pulled_quantity !== undefined &&
                    Math.abs(ing.actual_pulled_quantity - ing.required_quantity) > 0.05;
                  const isEditing = editingIngId === ing.id;

                  return (
                    <div
                      key={ing.id}
                      className={`p-3.5 flex flex-col sm:flex-row sm:items-center gap-3 transition-colors ${
                        ing.pulled ? 'bg-emerald-950/20' : ''
                      }`}
                    >
                      <div className="flex items-start gap-3 flex-1 min-w-0">
                        <button
                          type="button"
                          disabled={isDeducted || pullMutation.isPending}
                          onClick={() =>
                            pullMutation.mutate({
                              ingId: ing.id,
                              pulled: !ing.pulled,
                              actual_pulled_quantity: ing.actual_pulled_quantity ?? ing.required_quantity,
                            })
                          }
                          aria-label={`Mark ${ing.recipe_ingredient_name} as ${ing.pulled ? 'not pulled' : 'pulled'}`}
                          className={`w-12 h-12 rounded-xl border-2 flex items-center justify-center shrink-0 transition-colors disabled:opacity-50 ${
                            ing.pulled
                              ? 'bg-emerald-500 border-emerald-400 text-slate-950'
                              : 'bg-slate-950 border-slate-700 hover:border-amber-500/60 text-transparent'
                          }`}
                        >
                          <Check className="w-6 h-6 stroke-[3]" />
                        </button>

                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span
                              className={`font-semibold text-base ${
                                ing.pulled ? 'line-through text-slate-400' : 'text-slate-100'
                              }`}
                            >
                              {ing.recipe_ingredient_name}
                            </span>
                            <span
                              className={`text-[11px] font-semibold px-2 py-0.5 rounded-md border ${
                                INGREDIENT_TYPE_META[ing.category]?.className ??
                                'bg-slate-800 text-slate-300 border-slate-700'
                              }`}
                            >
                              {INGREDIENT_TYPE_META[ing.category]?.label ?? ing.category}
                            </span>
                            {ing.category === 'fermentable' && ing.color_lovibond != null && (
                              <span className="text-[11px] font-mono px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-300 border border-amber-500/30">
                                {formatLovibond(ing.color_lovibond, prefs)}
                              </span>
                            )}
                            {ing.category === 'hop' && ing.alpha_acid_pct != null && (
                              <span className="text-[11px] font-mono px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                                {ing.alpha_acid_pct.toFixed(1)}% AA
                              </span>
                            )}
                            {ing.stage && (
                              <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 capitalize">
                                {ing.stage.replace('_', ' ')}
                                {ing.addition_time_min != null && ing.category === 'hop'
                                  ? ` · ${ing.addition_time_min}m`
                                  : ''}
                              </span>
                            )}
                          </div>

                          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                            <span className="font-mono font-bold text-amber-200">
                              {formatQuantity(displayQty, ing.unit_kind, ing.category, prefs)}
                            </span>
                            {isOverridden && (
                              <span className="text-xs text-slate-400">
                                (req {formatQuantity(ing.required_quantity, ing.unit_kind, ing.category, prefs)})
                              </span>
                            )}
                            {ing.inventory_on_hand != null ? (
                              <span
                                className={`text-xs ${
                                  ing.inventory_on_hand < ing.required_quantity ? 'text-red-400' : 'text-slate-400'
                                }`}
                              >
                                Stock: {formatQuantity(ing.inventory_on_hand, ing.unit_kind, ing.category, prefs)}
                              </span>
                            ) : (
                              <span className="text-xs text-amber-400">Unlinked SKU</span>
                            )}
                          </div>
                        </div>
                      </div>

                      {/* Actual Pulled Override */}
                      {!isDeducted && (
                        <div className="pl-15 sm:pl-0 shrink-0">
                          {isEditing ? (
                            <div className="flex items-center gap-1.5">
                              <input
                                type="number"
                                step="any"
                                min="0"
                                value={overrideInput}
                                onChange={(e) => setOverrideInput(e.target.value)}
                                className="w-24 px-2.5 py-2 rounded-xl bg-slate-950 border border-amber-500/60 text-sm font-mono text-slate-100"
                              />
                              <span className="text-xs text-slate-400">{getOverrideUnit(ing)}</span>
                              <button
                                type="button"
                                onClick={() => saveOverride(ing)}
                                className="px-3 py-2 min-h-[40px] rounded-xl bg-amber-500 text-slate-950 text-xs font-semibold"
                              >
                                Save
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingIngId(null)}
                                className="px-2.5 py-2 min-h-[40px] rounded-xl bg-slate-800 text-slate-300 text-xs"
                              >
                                Cancel
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => openOverride(ing)}
                              className="px-3 py-2 min-h-[40px] rounded-xl bg-slate-950 hover:bg-slate-800 border border-slate-800 text-xs text-slate-300"
                            >
                              Adjust Weight
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}

      {/* Primary Atomic Deduction CTA */}
      {!isDeducted && totalCount > 0 && (
        <div className="sticky bottom-18 md:bottom-4 z-20">
          <button
            type="button"
            disabled={pulledCount === 0 || commitMutation.isPending}
            onClick={() => commitMutation.mutate()}
            className="w-full py-4 px-5 rounded-2xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 font-bold text-base shadow-xl flex items-center justify-center gap-2.5"
          >
            <PackageMinus className="w-5 h-5" />
            {commitMutation.isPending
              ? 'Deducting from Inventory…'
              : `Deduct Pulled Ingredients from Inventory (${pulledCount} / ${totalCount})`}
          </button>
        </div>
      )}
    </div>
  );
}
