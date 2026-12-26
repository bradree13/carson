import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeftRight, Check, MapPin, RotateCcw, Search, Sparkles, X } from 'lucide-react';
import {
  api,
  type BatchIngredient,
  type IngredientCategory,
  type InventoryItem,
  type UnitKind,
} from '../../api/client';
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

interface Props {
  ingredient: BatchIngredient;
  prefs: UnitPrefs;
  isSubmitting: boolean;
  onConfirm: (inventoryItemId: string, actualPulledQuantity: number | null) => void;
  onRevert: () => void;
  onClose: () => void;
}

const CATEGORY_LABELS: Record<IngredientCategory, string> = {
  fermentable: 'Fermentables',
  hop: 'Hops',
  yeast: 'Yeast',
  misc: 'Misc',
};

function getInputUnit(
  unitKind: UnitKind,
  category: IngredientCategory,
  qtyCanonical: number,
  prefs: UnitPrefs,
): string {
  if (unitKind === 'count') return category === 'yeast' ? 'pkg' : 'units';
  if (unitKind === 'volume_ml') return 'mL';
  if (category === 'hop') {
    return prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? 'g' : 'oz';
  }
  if (prefs.unit_system === 'metric') return 'g';
  return qtyCanonical < 453.59 ? 'oz' : 'lb';
}

function canonicalToInput(val: number, unit: string): number {
  if (unit === 'oz') return gToOz(val);
  if (unit === 'lb') return gToLb(val);
  return val;
}

function inputToCanonical(val: number, unit: string): number {
  if (unit === 'oz') return ozToG(val);
  if (unit === 'lb') return lbToG(val);
  return val;
}

function isHopSimilarMatch(item: InventoryItem, recipeName: string): boolean {
  if (item.category !== 'hop' || !item.similar_varieties?.length) return false;
  const target = recipeName.toLowerCase();
  return item.similar_varieties.some((v) => {
    const clean = v.trim().toLowerCase();
    return clean.length >= 3 && (target.includes(clean) || clean.includes(target));
  });
}

export function SubstituteIngredientModal({
  ingredient,
  prefs,
  isSubmitting,
  onConfirm,
  onRevert,
  onClose,
}: Props) {
  const [search, setSearch] = useState('');
  const [inStockOnly, setInStockOnly] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(
    ingredient.allocation_status === 'substituted' ? (ingredient.inventory_item_id ?? null) : null,
  );
  const [qtyInput, setQtyInput] = useState('');

  const { data: items = [], isLoading } = useQuery({
    queryKey: ['inventory', ingredient.category, ''],
    queryFn: () => api.listInventory({ category: ingredient.category }),
  });

  const isCurrentlySubstituted =
    ingredient.allocation_status === 'substituted' && Boolean(ingredient.inventory_item_name);

  const selectedItem = useMemo(
    () => items.find((it) => it.id === selectedId) ?? null,
    [items, selectedId],
  );

  // Unit & prefilled quantity when the user picks a candidate
  const effectiveUnitKind: UnitKind = selectedItem?.unit_kind ?? ingredient.unit_kind;
  const baseQtyCanonical = ingredient.actual_pulled_quantity ?? ingredient.required_quantity;
  const inputUnit = useMemo(
    () => getInputUnit(effectiveUnitKind, ingredient.category, baseQtyCanonical, prefs),
    [effectiveUnitKind, ingredient.category, baseQtyCanonical, prefs],
  );

  useEffect(() => {
    if (!selectedItem) {
      setQtyInput('');
      return;
    }
    if (selectedItem.unit_kind !== ingredient.unit_kind) {
      const defVal = selectedItem.unit_kind === 'count' ? 1 : 0;
      setQtyInput(defVal > 0 ? String(defVal) : '');
      return;
    }
    const display = canonicalToInput(baseQtyCanonical, inputUnit);
    setQtyInput(String(Number(display.toFixed(2))));
  }, [selectedItem, ingredient.unit_kind, baseQtyCanonical, inputUnit]);

  // Smart AA%-adjusted weight offer for boil / first-wort hops when AA% differs
  const aaAdjustedCanonical = useMemo(() => {
    if (
      !selectedItem ||
      ingredient.category !== 'hop' ||
      ingredient.alpha_acid_pct == null ||
      ingredient.alpha_acid_pct <= 0 ||
      selectedItem.alpha_acid_pct == null ||
      selectedItem.alpha_acid_pct <= 0
    ) {
      return null;
    }
    const stage = (ingredient.stage || '').toLowerCase();
    const isBittering =
      stage === 'first_wort' ||
      (stage === 'boil' && (ingredient.addition_time_min ?? 0) >= 15);
    if (!isBittering) return null;
    if (Math.abs(ingredient.alpha_acid_pct - selectedItem.alpha_acid_pct) < 0.3) return null;
    return (baseQtyCanonical * ingredient.alpha_acid_pct) / selectedItem.alpha_acid_pct;
  }, [selectedItem, ingredient, baseQtyCanonical]);

  const candidates = useMemo(() => {
    const q = search.trim().toLowerCase();
    const req = ingredient.required_quantity;

    const filtered = items.filter((it) => {
      if (inStockOnly && it.quantity <= 0) return false;
      if (!q) return true;
      const haystack = [
        it.name,
        it.maltster,
        it.manufacturer_brand,
        it.location_text,
        it.yeast_lab,
        it.yeast_code,
        ...(it.similar_varieties || []),
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return haystack.includes(q);
    });

    const rankTier = (it: InventoryItem): number => {
      const hasEnough =
        it.unit_kind === ingredient.unit_kind
          ? hasSufficientStock(it.quantity, req, it.unit_kind)
          : it.quantity > 0;
      const hasSome = it.quantity > 0;
      const sim = isHopSimilarMatch(it, ingredient.recipe_ingredient_name);
      if (sim && hasEnough) return 0;
      if (hasEnough) return 1;
      if (sim && hasSome) return 2;
      if (hasSome) return 3;
      return 4;
    };

    const specDistance = (it: InventoryItem): number => {
      if (
        ingredient.category === 'fermentable' &&
        ingredient.color_lovibond != null &&
        it.color_lovibond != null
      ) {
        return Math.abs(it.color_lovibond - ingredient.color_lovibond);
      }
      if (
        ingredient.category === 'hop' &&
        ingredient.alpha_acid_pct != null &&
        it.alpha_acid_pct != null
      ) {
        return Math.abs(it.alpha_acid_pct - ingredient.alpha_acid_pct);
      }
      return 9999;
    };

    return [...filtered].sort((a, b) => {
      const ta = rankTier(a);
      const tb = rankTier(b);
      if (ta !== tb) return ta - tb;
      const da = specDistance(a);
      const db = specDistance(b);
      if (Math.abs(da - db) > 0.01) return da - db;
      return a.name.localeCompare(b.name);
    });
  }, [items, search, inStockOnly, ingredient]);

  const handleConfirm = () => {
    if (!selectedItem) return;
    const parsed = parseFloat(qtyInput);
    const unitChanged = selectedItem.unit_kind !== ingredient.unit_kind;
    let canonical: number | null = null;

    if (Number.isFinite(parsed) && parsed >= 0) {
      const rawCanonical = inputToCanonical(parsed, inputUnit);
      // Keep actual_pulled_quantity null if unit didn't change and user left recipe required quantity intact
      if (
        !unitChanged &&
        ingredient.actual_pulled_quantity == null &&
        Math.abs(rawCanonical - ingredient.required_quantity) < 0.05
      ) {
        canonical = null;
      } else {
        canonical = Number(rawCanonical.toFixed(4));
      }
    } else if (unitChanged) {
      return;
    }

    onConfirm(selectedItem.id, canonical);
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-stout-veil/80 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label={`Substitute ${ingredient.recipe_ingredient_name}`}
    >
      <div className="bg-malt-900 border border-malt-700 w-full sm:max-w-2xl max-h-[90vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col shadow-2xl">
        {/* Header */}
        <div className="px-4 sm:px-5 py-3.5 border-b border-malt-800 flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-base font-bold text-malt-100">
              <ArrowLeftRight className="w-4 h-4 text-amber-400 shrink-0" />
              Substitute from Inventory
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-malt-400">
              <span>
                Recipe calls for{' '}
                <strong className="text-malt-200">{ingredient.recipe_ingredient_name}</strong>
              </span>
              <span className="font-mono text-amber-300">
                {formatQuantity(
                  ingredient.required_quantity,
                  ingredient.unit_kind,
                  ingredient.category,
                  prefs,
                )}
              </span>
              {ingredient.category === 'fermentable' && ingredient.color_lovibond != null && (
                <span className="font-mono text-amber-300/90">
                  · {formatLovibond(ingredient.color_lovibond, prefs)}
                </span>
              )}
              {ingredient.category === 'hop' && ingredient.alpha_acid_pct != null && (
                <span className="font-mono text-emerald-300/90">
                  · {ingredient.alpha_acid_pct.toFixed(1)}% AA
                </span>
              )}
              {ingredient.stage && (
                <span className="capitalize">
                  · {ingredient.stage.replace('_', ' ')}
                  {ingredient.addition_time_min != null && ingredient.category === 'hop'
                    ? ` ${ingredient.addition_time_min}m`
                    : ''}
                </span>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close substitution picker"
            className="p-2 min-w-[40px] min-h-[40px] rounded-xl bg-malt-800/80 hover:bg-malt-800 text-malt-300 flex items-center justify-center shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Active Substitution Notice */}
        {isCurrentlySubstituted && (
          <div className="px-4 sm:px-5 py-2.5 bg-sky-950/40 border-b border-sky-500/30 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="text-sky-200">
              Currently substituted with{' '}
              <strong className="text-sky-100">{ingredient.inventory_item_name}</strong>
            </span>
            <button
              type="button"
              disabled={isSubmitting}
              onClick={onRevert}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-malt-900 hover:bg-malt-800 border border-malt-700 text-malt-200 font-medium disabled:opacity-50"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Revert to Original
            </button>
          </div>
        )}

        {/* Search & Filter Bar */}
        <div className="px-4 sm:px-5 py-3 border-b border-malt-800 bg-malt-950/40 flex flex-col sm:flex-row gap-2">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-malt-500 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={`Search ${CATEGORY_LABELS[ingredient.category].toLowerCase()} in inventory…`}
              className="w-full pl-9 pr-3 py-2.5 min-h-[42px] rounded-xl bg-malt-950 border border-malt-700 focus:border-amber-500/70 focus:outline-none text-sm text-malt-100 placeholder:text-malt-500"
            />
          </div>
          <button
            type="button"
            onClick={() => setInStockOnly((v) => !v)}
            className={`px-3.5 py-2 min-h-[42px] rounded-xl border text-xs font-semibold shrink-0 transition-colors ${
              inStockOnly
                ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-200'
                : 'bg-malt-950 border-malt-700 text-malt-300 hover:border-malt-600'
            }`}
          >
            {inStockOnly ? 'In Stock Only ✓' : 'In Stock Only'}
          </button>
        </div>

        {/* Candidate List */}
        <div className="flex-1 overflow-y-auto p-3 sm:p-4 space-y-2">
          {isLoading ? (
            <div className="py-10 text-center text-sm text-malt-400">Loading inventory…</div>
          ) : candidates.length === 0 ? (
            <div className="py-10 text-center text-sm text-malt-400 space-y-1">
              <div>No matching {CATEGORY_LABELS[ingredient.category].toLowerCase()} found in inventory.</div>
              {inStockOnly && (
                <button
                  type="button"
                  onClick={() => setInStockOnly(false)}
                  className="text-amber-400 hover:underline text-xs"
                >
                  Show out-of-stock items too
                </button>
              )}
            </div>
          ) : (
            candidates.map((it) => {
              const isSelected = selectedId === it.id;
              const isCurrent = ingredient.inventory_item_id === it.id;
              const hasEnough =
                it.unit_kind === ingredient.unit_kind
                  ? hasSufficientStock(it.quantity, ingredient.required_quantity, it.unit_kind)
                  : it.quantity > 0;
              const isZero = it.quantity <= 0;
              const similarMatch = isHopSimilarMatch(it, ingredient.recipe_ingredient_name);

              return (
                <button
                  key={it.id}
                  type="button"
                  onClick={() => setSelectedId(it.id)}
                  className={`w-full text-left p-3.5 rounded-xl border transition-colors flex items-start gap-3 ${
                    isSelected
                      ? 'bg-amber-500/15 border-amber-400/70'
                      : isZero
                        ? 'bg-malt-950/40 border-malt-800/70 opacity-65 hover:opacity-100 hover:border-malt-700'
                        : 'bg-malt-950/70 border-malt-800 hover:border-malt-600'
                  }`}
                >
                  <div
                    className={`w-6 h-6 rounded-lg border-2 flex items-center justify-center shrink-0 mt-0.5 ${
                      isSelected
                        ? 'bg-amber-500 border-amber-400 text-malt-950'
                        : 'bg-malt-900 border-malt-700 text-transparent'
                    }`}
                  >
                    <Check className="w-4 h-4 stroke-[3]" />
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-semibold text-sm text-malt-100">{it.name}</span>
                      {similarMatch && (
                        <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/35">
                          <Sparkles className="w-2.5 h-2.5" />
                          Close Match
                        </span>
                      )}
                      {isCurrent && (
                        <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-sky-500/20 text-sky-300 border border-sky-500/35">
                          Current
                        </span>
                      )}
                      {it.category === 'fermentable' && it.color_lovibond != null && (
                        <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30">
                          {formatLovibond(it.color_lovibond, prefs)}
                        </span>
                      )}
                      {it.category === 'hop' && it.alpha_acid_pct != null && (
                        <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                          {it.alpha_acid_pct.toFixed(1)}% AA
                        </span>
                      )}
                      {it.category === 'yeast' && it.yeast_code && (
                        <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300 border border-purple-500/30">
                          {it.yeast_code}
                        </span>
                      )}
                    </div>

                    <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs">
                      <span
                        className={`font-mono font-semibold ${
                          hasEnough
                            ? 'text-emerald-300'
                            : isZero
                              ? 'text-red-400'
                              : 'text-amber-300'
                        }`}
                      >
                        On hand: {formatQuantity(it.quantity, it.unit_kind, it.category, prefs)}
                      </span>
                      {it.reserved_quantity > 0 && (
                        <span className="text-malt-400 font-mono">
                          (avail {formatQuantity(it.available_quantity, it.unit_kind, it.category, prefs)})
                        </span>
                      )}
                      <span className="inline-flex items-center gap-1 text-malt-400">
                        <MapPin className="w-3 h-3" />
                        {it.location_text?.trim() || 'Unassigned Location'}
                      </span>
                    </div>

                    {/* Secondary brewing specs */}
                    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-malt-400">
                      {it.category === 'fermentable' && (
                        <>
                          {it.maltster && <span>{it.maltster}</span>}
                          {it.fermentable_type && <span className="capitalize">· {it.fermentable_type}</span>}
                          {it.milled_state && it.milled_state !== 'na' && (
                            <span className="capitalize">· {it.milled_state}</span>
                          )}
                        </>
                      )}
                      {it.category === 'hop' && (
                        <>
                          {it.hop_form && <span className="capitalize">{it.hop_form}</span>}
                          {it.crop_year && <span>· {it.crop_year}</span>}
                          {it.similar_varieties?.length > 0 && (
                            <span className="truncate">· Similar: {it.similar_varieties.slice(0, 4).join(', ')}</span>
                          )}
                        </>
                      )}
                      {it.category === 'yeast' && (
                        <>
                          {it.yeast_lab && <span>{it.yeast_lab}</span>}
                          {it.yeast_form && <span className="capitalize">· {it.yeast_form}</span>}
                          {it.attenuation_pct != null && <span>· {it.attenuation_pct}% att.</span>}
                        </>
                      )}
                      {it.category === 'misc' && (
                        <>
                          {it.misc_type && <span className="capitalize">{it.misc_type}</span>}
                          {it.misc_use && <span className="capitalize">· {it.misc_use}</span>}
                        </>
                      )}
                    </div>
                  </div>
                </button>
              );
            })
          )}
        </div>

        {/* Sticky Footer: Quantity & Confirm */}
        <div className="px-4 sm:px-5 py-3.5 border-t border-malt-800 bg-malt-950/90 space-y-2.5">
          {selectedItem ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="text-malt-300 truncate">
                  Pulling <strong className="text-amber-300">{selectedItem.name}</strong>
                  {selectedItem.unit_kind !== ingredient.unit_kind && (
                    <span className="ml-1.5 text-amber-400">
                      (unit changed — enter amount in {inputUnit})
                    </span>
                  )}
                </div>
                {aaAdjustedCanonical !== null && (
                  <button
                    type="button"
                    onClick={() => {
                      const adj = canonicalToInput(aaAdjustedCanonical, inputUnit);
                      setQtyInput(String(Number(adj.toFixed(2))));
                    }}
                    className="px-2.5 py-1 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-300 font-mono text-[11px] font-semibold"
                  >
                    Match IBU: {formatQuantity(aaAdjustedCanonical, 'mass_g', 'hop', prefs)}
                  </button>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="flex items-center gap-1.5">
                  <label className="text-xs text-malt-400">Pull qty:</label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    value={qtyInput}
                    onChange={(e) => setQtyInput(e.target.value)}
                    className="w-24 px-2.5 py-2 min-h-[44px] rounded-xl bg-malt-900 border border-malt-700 focus:border-amber-500/70 focus:outline-none text-sm font-mono text-malt-100"
                  />
                  <span className="text-xs text-malt-400 font-mono">{inputUnit}</span>
                </div>
                <div className="flex-1" />
                <button
                  type="button"
                  onClick={onClose}
                  className="px-3.5 py-2.5 min-h-[44px] rounded-xl bg-malt-800 hover:bg-malt-700 text-malt-300 text-xs font-medium"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={
                    isSubmitting ||
                    (selectedItem.unit_kind !== ingredient.unit_kind &&
                      (!Number.isFinite(parseFloat(qtyInput)) || parseFloat(qtyInput) < 0))
                  }
                  onClick={handleConfirm}
                  className="px-4 py-2.5 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-malt-950 text-sm font-bold inline-flex items-center gap-1.5"
                >
                  <ArrowLeftRight className="w-4 h-4" />
                  {isSubmitting ? 'Saving…' : 'Use Substitute'}
                </button>
              </div>
            </>
          ) : (
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs text-malt-400">
                Select an inventory item above to substitute for this ingredient.
              </span>
              <button
                type="button"
                onClick={onClose}
                className="px-3.5 py-2 min-h-[40px] rounded-xl bg-malt-800 hover:bg-malt-700 text-malt-300 text-xs font-medium"
              >
                Cancel
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
