import { useMemo, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowLeftRight,
  ArrowRight,
  Check,
  CheckCircle2,
  MapPin,
  PackageMinus,
  RotateCcw,
} from 'lucide-react';
import { api, type BatchDetail, type BatchIngredient, type IngredientCategory } from '../../api/client';
import {
  formatLovibond,
  formatQuantity,
  gToLb,
  gToOz,
  hasSufficientStock,
  lbToG,
  ozToG,
  type UnitPrefs,
} from '../../lib/units';
import { SubstituteIngredientModal } from './SubstituteIngredientModal';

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
  const [subTarget, setSubTarget] = useState<BatchIngredient | null>(null);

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

  const substituteMutation = useMutation({
    mutationFn: ({
      ingId,
      inventory_item_id,
      actual_pulled_quantity,
    }: {
      ingId: string;
      inventory_item_id: string | null;
      actual_pulled_quantity?: number | null;
      recipeName: string;
    }) => api.substituteBatchIngredient(batch.id, ingId, { inventory_item_id, actual_pulled_quantity }),
    onSuccess: (updated, vars) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setSubTarget(null);
      setEditingIngId(null);
      if (vars.inventory_item_id === null) {
        onNotify('ok', `Reverted "${vars.recipeName}" back to original recipe ingredient.`);
      } else {
        const refreshed = updated.ingredients.find((i) => i.id === vars.ingId);
        const subName = refreshed?.inventory_item_name || 'selected item';
        onNotify('ok', `Substituted "${vars.recipeName}" with "${subName}".`);
      }
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to substitute ingredient.'),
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
    if (ing.category === 'hop') {
      return prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? 'g' : 'oz';
    }
    if (prefs.unit_system === 'metric') return 'g';
    return ing.required_quantity < 453.59 ? 'oz' : 'lb';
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
      {/* Top Progress Strip */}
      <div className="bg-malt-900 border border-malt-800 rounded-2xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-sm font-semibold text-malt-100">
              Prep / Pull Sheet — {pulledCount} / {totalCount} pulled ({pct}%)
            </div>
            <p className="text-xs text-malt-400">
              Grouped by storage location. Check off as you weigh, adjust pulled weight, or substitute from inventory if missing an item.
            </p>
          </div>
        </div>

        <div className="w-full h-2.5 rounded-full bg-malt-950 overflow-hidden border border-malt-800">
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
              className="inline-flex items-center gap-1.5 px-3.5 py-2.5 min-h-[44px] rounded-xl bg-malt-900 hover:bg-malt-800 border border-malt-700 text-malt-200 text-xs font-medium"
            >
              <RotateCcw className="w-4 h-4" />
              {undoMutation.isPending ? 'Reversing…' : 'Undo / Re-open Prep'}
            </button>
            <button
              type="button"
              onClick={onGoToBrewDay}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 text-malt-950 text-sm font-semibold"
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
        <div className="bg-malt-900 border border-malt-800 rounded-2xl p-8 text-center text-malt-400 text-sm">
          No ingredients in this batch snapshot.
        </div>
      ) : (
        <div className="space-y-4">
          {groups.map(([location, items]) => (
            <section key={location} className="bg-malt-900 border border-malt-800 rounded-2xl overflow-hidden">
              <div className="px-4 py-2.5 bg-malt-950/70 border-b border-malt-800 flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-300">
                  <MapPin className="w-3.5 h-3.5" />
                  {location}
                </div>
                <span className="text-xs text-malt-400">
                  {items.filter((i) => i.pulled).length}/{items.length} pulled
                </span>
              </div>

              <div className="divide-y divide-malt-800/80">
                {items.map((ing) => {
                  const displayQty = ing.actual_pulled_quantity ?? ing.required_quantity;
                  const isOverridden =
                    ing.actual_pulled_quantity !== null &&
                    ing.actual_pulled_quantity !== undefined &&
                    Math.abs(ing.actual_pulled_quantity - ing.required_quantity) > 0.05;
                  const isEditing = editingIngId === ing.id;
                  const isSubstituted =
                    ing.allocation_status === 'substituted' && Boolean(ing.inventory_item_name);
                  const displayName = isSubstituted
                    ? ing.inventory_item_name!
                    : ing.recipe_ingredient_name;
                  const isUnlinked = !ing.inventory_item_id;
                  const isShort =
                    ing.inventory_on_hand != null &&
                    !hasSufficientStock(ing.inventory_on_hand, displayQty, ing.unit_kind);
                  const needsSubAttention = isUnlinked || isShort;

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
                          aria-label={`Mark ${displayName} as ${ing.pulled ? 'not pulled' : 'pulled'}`}
                          className={`w-12 h-12 rounded-xl border-2 flex items-center justify-center shrink-0 transition-colors disabled:opacity-50 ${
                            ing.pulled
                              ? 'bg-emerald-500 border-emerald-400 text-malt-950'
                              : 'bg-malt-950 border-malt-700 hover:border-amber-500/60 text-transparent'
                          }`}
                        >
                          <Check className="w-6 h-6 stroke-[3]" />
                        </button>

                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span
                              className={`font-semibold text-base ${
                                ing.pulled ? 'line-through text-malt-400' : 'text-malt-100'
                              }`}
                            >
                              {displayName}
                            </span>
                            {isSubstituted && (
                              <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-md bg-sky-500/20 text-sky-300 border border-sky-500/40">
                                <ArrowLeftRight className="w-3 h-3" />
                                Substituted
                              </span>
                            )}
                            <span
                              className={`text-[11px] font-semibold px-2 py-0.5 rounded-md border ${
                                INGREDIENT_TYPE_META[ing.category]?.className ??
                                'bg-malt-800 text-malt-300 border-malt-700'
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
                              <span className="text-[11px] px-1.5 py-0.5 rounded bg-malt-800 text-malt-400 capitalize">
                                {ing.stage.replace('_', ' ')}
                                {ing.addition_time_min != null && ing.category === 'hop'
                                  ? ` · ${ing.addition_time_min}m`
                                  : ''}
                              </span>
                            )}
                          </div>

                          {isSubstituted && (
                            <div className="mt-0.5 text-xs text-sky-300/80">
                              Replaces: <span className="text-malt-300">{ing.recipe_ingredient_name}</span>
                            </div>
                          )}

                          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                            <span className="font-mono font-bold text-amber-200">
                              {formatQuantity(displayQty, ing.unit_kind, ing.category, prefs)}
                            </span>
                            {isOverridden && (
                              <span className="text-xs text-malt-400">
                                (req {formatQuantity(ing.required_quantity, ing.unit_kind, ing.category, prefs)})
                              </span>
                            )}
                            {ing.inventory_on_hand != null ? (
                              <span className={`text-xs ${isShort ? 'text-red-400 font-medium' : 'text-malt-400'}`}>
                                Stock: {formatQuantity(ing.inventory_on_hand, ing.unit_kind, ing.category, prefs)}
                                {isShort ? ' (short)' : ''}
                              </span>
                            ) : (
                              <span className="text-xs text-amber-400 font-medium">Unlinked SKU · Missing</span>
                            )}
                          </div>
                        </div>
                      </div>

                      {/* Row Actions: Substitute / Revert / Adjust Weight */}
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
                                className="w-24 px-2.5 py-2 rounded-xl bg-malt-950 border border-amber-500/60 text-sm font-mono text-malt-100"
                              />
                              <span className="text-xs text-malt-400">{getOverrideUnit(ing)}</span>
                              <button
                                type="button"
                                onClick={() => saveOverride(ing)}
                                className="px-3 py-2 min-h-[40px] rounded-xl bg-amber-500 text-malt-950 text-xs font-semibold"
                              >
                                Save
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingIngId(null)}
                                className="px-2.5 py-2 min-h-[40px] rounded-xl bg-malt-800 text-malt-300 text-xs"
                              >
                                Cancel
                              </button>
                            </div>
                          ) : (
                            <div className="flex flex-wrap items-center gap-1.5">
                              <button
                                type="button"
                                disabled={substituteMutation.isPending}
                                onClick={() => setSubTarget(ing)}
                                className={`inline-flex items-center gap-1.5 px-3 py-2 min-h-[40px] rounded-xl border text-xs font-medium transition-colors disabled:opacity-50 ${
                                  needsSubAttention
                                    ? 'bg-amber-500/15 hover:bg-amber-500/25 border-amber-500/50 text-amber-200'
                                    : isSubstituted
                                      ? 'bg-sky-500/15 hover:bg-sky-500/25 border-sky-500/40 text-sky-200'
                                      : 'bg-malt-950 hover:bg-malt-800 border-malt-800 text-malt-300'
                                }`}
                              >
                                <ArrowLeftRight className="w-3.5 h-3.5" />
                                {isSubstituted ? 'Change Sub' : 'Substitute'}
                              </button>
                              {isSubstituted && (
                                <button
                                  type="button"
                                  disabled={substituteMutation.isPending}
                                  onClick={() =>
                                    substituteMutation.mutate({
                                      ingId: ing.id,
                                      inventory_item_id: null,
                                      recipeName: ing.recipe_ingredient_name,
                                    })
                                  }
                                  title="Revert to original recipe ingredient"
                                  className="inline-flex items-center gap-1 px-2.5 py-2 min-h-[40px] rounded-xl bg-malt-950 hover:bg-malt-800 border border-malt-800 text-xs text-malt-300 disabled:opacity-50"
                                >
                                  <RotateCcw className="w-3.5 h-3.5" />
                                  Revert
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={() => openOverride(ing)}
                                className="px-3 py-2 min-h-[40px] rounded-xl bg-malt-950 hover:bg-malt-800 border border-malt-800 text-xs text-malt-300"
                              >
                                Adjust Weight
                              </button>
                            </div>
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
            className="w-full py-4 px-5 rounded-2xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-malt-950 font-bold text-base shadow-xl flex items-center justify-center gap-2.5"
          >
            <PackageMinus className="w-5 h-5" />
            {commitMutation.isPending
              ? 'Deducting from Inventory…'
              : `Deduct Pulled Ingredients from Inventory (${pulledCount} / ${totalCount})`}
          </button>
        </div>
      )}

      {/* Inventory Substitution Picker Modal */}
      {subTarget && !isDeducted && (
        <SubstituteIngredientModal
          ingredient={subTarget}
          prefs={prefs}
          isSubmitting={substituteMutation.isPending}
          onConfirm={(inventory_item_id, actual_pulled_quantity) =>
            substituteMutation.mutate({
              ingId: subTarget.id,
              inventory_item_id,
              actual_pulled_quantity,
              recipeName: subTarget.recipe_ingredient_name,
            })
          }
          onRevert={() =>
            substituteMutation.mutate({
              ingId: subTarget.id,
              inventory_item_id: null,
              recipeName: subTarget.recipe_ingredient_name,
            })
          }
          onClose={() => setSubTarget(null)}
        />
      )}
    </div>
  );
}
