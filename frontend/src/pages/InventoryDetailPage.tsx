import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  ExternalLink,
  Link2,
  Lock,
  MapPin,
  Minus,
  Plus,
  QrCode,
  RefreshCw,
  Save,
} from 'lucide-react';
import { api, IngredientCategory, InventoryItem } from '../api/client';
import { QrLabelModal } from '../components/QrLabelModal';
import {
  DEFAULT_UNITS,
  formatLovibond,
  formatQuantity,
  formatTemp,
  gToLb,
  gToOz,
  lbToG,
  ozToG,
} from '../lib/units';

export function InventoryDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: item, isLoading } = useQuery({
    queryKey: ['inventory-item', id],
    queryFn: () => api.getInventoryItem(id!),
    enabled: Boolean(id),
  });

  const { data: txs = [] } = useQuery({
    queryKey: ['inventory-tx', id],
    queryFn: () => api.listTransactions(id!),
    enabled: Boolean(id),
  });

  const [editName, setEditName] = useState('');
  const [editCategory, setEditCategory] = useState<IngredientCategory>('fermentable');
  const [displayQty, setDisplayQty] = useState('0');
  const [locationText, setLocationText] = useState('');
  const [notes, setNotes] = useState('');
  const [showQr, setShowQr] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!item) return;
    if (item.unit_kind === 'count') {
      setDisplayQty(String(item.quantity));
    } else if (item.category === 'hop') {
      setDisplayQty(
        prefs.unit_system === 'metric' || prefs.hop_unit === 'g'
          ? String(item.quantity)
          : gToOz(item.quantity).toFixed(2),
      );
    } else {
      setDisplayQty(
        prefs.unit_system === 'metric'
          ? (item.quantity / 1000).toFixed(2)
          : gToLb(item.quantity).toFixed(2),
      );
    }
    setEditName(item.name || '');
    setEditCategory(item.category);
    setLocationText(item.location_text || '');
    setNotes(item.notes || '');
  }, [item, prefs]);

  function unitKindForCategory(cat: IngredientCategory): InventoryItem['unit_kind'] {
    if (!item || cat === item.category) return item?.unit_kind ?? 'mass_g';
    if (cat === 'yeast') return 'count';
    if (cat === 'fermentable' || cat === 'hop') return 'mass_g';
    return item.unit_kind;
  }

  function canonicalFromDisplay(valStr: string, cat: IngredientCategory, uk: InventoryItem['unit_kind']): number {
    const val = parseFloat(valStr) || 0;
    if (uk === 'count') return val;
    if (cat === 'hop') {
      return prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? val : ozToG(val);
    }
    return prefs.unit_system === 'metric' ? val * 1000 : lbToG(val);
  }

  function displayFromCanonical(canonical: number, cat: IngredientCategory, uk: InventoryItem['unit_kind']): string {
    if (uk === 'count') return String(canonical);
    if (cat === 'hop') {
      return prefs.unit_system === 'metric' || prefs.hop_unit === 'g'
        ? String(Number(canonical.toFixed(2)))
        : gToOz(canonical).toFixed(2);
    }
    return prefs.unit_system === 'metric' ? (canonical / 1000).toFixed(2) : gToLb(canonical).toFixed(2);
  }

  function handleCategoryChange(nextCat: IngredientCategory) {
    const prevUk = unitKindForCategory(editCategory);
    const nextUk = unitKindForCategory(nextCat);
    if (prevUk === 'mass_g' && nextUk === 'mass_g') {
      const grams = canonicalFromDisplay(displayQty, editCategory, prevUk);
      setDisplayQty(displayFromCanonical(grams, nextCat, nextUk));
    }
    setEditCategory(nextCat);
  }

  const adjustMut = useMutation({
    mutationFn: (delta: number) =>
      api.adjustInventory(id!, { mode: 'delta', amount: delta, notes: 'Quick adjust on item page' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['inventory-item', id] });
      qc.invalidateQueries({ queryKey: ['inventory-tx', id] });
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const saveMut = useMutation({
    mutationFn: () => {
      const effectiveUk = unitKindForCategory(editCategory);
      const canonical = canonicalFromDisplay(displayQty, editCategory, effectiveUk);
      return api.patchInventoryUserFields(id!, {
        name: editName.trim(),
        category: editCategory,
        quantity: canonical,
        location_text: locationText,
        notes,
      });
    },
    onSuccess: () => {
      setStatusMsg('Saved ingredient details, quantity, and storage location.');
      setTimeout(() => setStatusMsg(null), 2500);
      qc.invalidateQueries({ queryKey: ['inventory-item', id] });
      qc.invalidateQueries({ queryKey: ['inventory-tx', id] });
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['recipe'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const refreshMut = useMutation({
    mutationFn: () => api.refreshInventoryFromVendor(id!),
    onSuccess: () => {
      setStatusMsg('Refreshed ingredient characteristics from vendor website.');
      setTimeout(() => setStatusMsg(null), 2500);
      qc.invalidateQueries({ queryKey: ['inventory-item', id] });
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
    },
  });

  if (isLoading || !item) {
    return <div className="text-malt-400 py-12 text-center">Loading ingredient…</div>;
  }

  const stepAmount =
    item.unit_kind === 'count'
      ? 1
      : item.category === 'hop'
        ? prefs.unit_system === 'metric' || prefs.hop_unit === 'g'
          ? 25
          : ozToG(1)
        : prefs.unit_system === 'metric'
          ? 500
          : lbToG(1);

  const effectiveUnitKind = unitKindForCategory(editCategory);

  const qtyUnitLabel =
    effectiveUnitKind === 'count'
      ? editCategory === 'yeast'
        ? 'pkg'
        : 'units'
      : editCategory === 'hop'
        ? prefs.unit_system === 'metric' || prefs.hop_unit === 'g'
          ? 'grams'
          : 'oz'
        : prefs.unit_system === 'metric'
          ? 'kg'
          : 'lb';

  return (
    <div className="space-y-5 max-w-3xl">
      <div className="flex items-center justify-between gap-3">
        <button
          onClick={() => navigate('/inventory')}
          className="inline-flex items-center gap-1.5 text-sm text-malt-400 hover:text-white"
        >
          <ArrowLeft className="w-4 h-4" /> Back to Inventory
        </button>
        <div className="flex items-center gap-2">
          <button
            onClick={() => refreshMut.mutate()}
            disabled={refreshMut.isPending}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-malt-800 hover:bg-malt-700 text-xs font-medium text-amber-300"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshMut.isPending ? 'animate-spin' : ''}`} />
            Refresh Specs
          </button>
          <button
            onClick={() => setShowQr(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-malt-950 font-semibold text-xs"
          >
            <QrCode className="w-4 h-4" /> Print 1.5" QR
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs">
          {statusMsg}
        </div>
      )}

      {/* Website-Authoritative Characteristics */}
      <section className="bg-malt-900 border border-malt-800 rounded-2xl p-5 space-y-3">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="text-xs text-malt-400 flex items-center gap-1.5 uppercase font-semibold">
              <Lock className="w-3.5 h-3.5 text-amber-400" /> {item.category} · {item.supplier_name}
            </div>
            <h1 className="text-xl font-bold mt-1">{item.name}</h1>
            {item.manufacturer_brand && (
              <div className="text-xs text-malt-400">
                Brand: {item.manufacturer_brand} {item.supplier_sku ? `· SKU ${item.supplier_sku}` : ''}
              </div>
            )}
          </div>
          {item.supplier_url && (
            <a
              href={item.supplier_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-amber-500/15 text-amber-300 hover:bg-amber-500/25 text-xs font-semibold shrink-0"
            >
              <Link2 className="w-3.5 h-3.5" /> Vendor Page <ExternalLink className="w-3 h-3" />
            </a>
          )}
        </div>

        <div className="flex flex-wrap gap-2 text-xs font-mono">
          {item.color_lovibond != null && (
            <span className="px-2.5 py-1 rounded-lg bg-amber-500/15 text-amber-300">
              Color: {formatLovibond(item.color_lovibond, prefs)}
            </span>
          )}
          {item.potential_sg != null && (
            <span className="px-2.5 py-1 rounded-lg bg-malt-800 text-malt-200">Potential: {item.potential_sg}</span>
          )}
          {item.alpha_acid_pct != null && (
            <span className="px-2.5 py-1 rounded-lg bg-emerald-500/15 text-emerald-300">
              AA: {item.alpha_acid_min_pct != null && item.alpha_acid_max_pct != null
                ? `${item.alpha_acid_min_pct}–${item.alpha_acid_max_pct}%`
                : `${item.alpha_acid_pct}%`}
            </span>
          )}
          {item.beta_acid_min_pct != null && (
            <span className="px-2.5 py-1 rounded-lg bg-malt-800 text-malt-200">
              Beta: {item.beta_acid_min_pct}–{item.beta_acid_max_pct}%
            </span>
          )}
          {item.total_oils_ml_100g && (
            <span className="px-2.5 py-1 rounded-lg bg-malt-800 text-malt-200">Oils: {item.total_oils_ml_100g} mL/100g</span>
          )}
          {item.attenuation_pct != null && (
            <span className="px-2.5 py-1 rounded-lg bg-sky-500/15 text-sky-300">
              Attenuation: {item.attenuation_min_pct ?? item.attenuation_pct}–{item.attenuation_max_pct ?? item.attenuation_pct}%
            </span>
          )}
          {item.alcohol_tolerance_max_abv != null && (
            <span className="px-2.5 py-1 rounded-lg bg-purple-500/15 text-purple-300">
              Alcohol Tol: {item.alcohol_tolerance_min_abv ?? ''}–{item.alcohol_tolerance_max_abv}% ABV
            </span>
          )}
          {item.ferm_temp_min_c != null && item.ferm_temp_max_c != null && (
            <span className="px-2.5 py-1 rounded-lg bg-malt-800 text-malt-200">
              Temp: {formatTemp(item.ferm_temp_min_c, prefs)}–{formatTemp(item.ferm_temp_max_c, prefs)}
            </span>
          )}
        </div>

        {item.similar_varieties.length > 0 && (
          <div className="text-xs text-malt-300">
            <strong>Similar Varieties:</strong> {item.similar_varieties.join(', ')}
          </div>
        )}
        {item.flavor_notes && <p className="text-xs text-malt-400 leading-relaxed">{item.flavor_notes}</p>}
      </section>

      {/* Quick Mobile Stock Adjust + Editable Quantity & Freeform Storage Location */}
      <section className="bg-malt-900 border border-malt-800 rounded-2xl p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold">Stock & Storage Location</h2>
            <div className="text-xs text-malt-400 inline-flex items-center gap-1 mt-0.5">
              <MapPin className="w-3.5 h-3.5" /> {item.location_text || 'No location set'}
            </div>
          </div>
          <div className="flex items-center gap-2 bg-malt-950 border border-malt-800 rounded-xl p-1 self-start">
            <button
              onClick={() => adjustMut.mutate(-stepAmount)}
              className="w-11 h-11 rounded-lg bg-malt-900 hover:bg-malt-800 flex items-center justify-center"
            >
              <Minus className="w-4 h-4" />
            </button>
            <div className="min-w-28 text-center font-mono text-base font-bold px-2">
              {formatQuantity(item.quantity, item.unit_kind, item.category, prefs)}
            </div>
            <button
              onClick={() => adjustMut.mutate(stepAmount)}
              className="w-11 h-11 rounded-lg bg-malt-900 hover:bg-malt-800 flex items-center justify-center"
            >
              <Plus className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="pt-3 border-t border-malt-800 grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <div>
            <label className="block text-xs text-malt-400 mb-1">Ingredient Name</label>
            <input
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
              placeholder="Ingredient name"
              className="w-full px-3 py-2.5 bg-malt-950 border border-malt-700 rounded-xl"
            />
          </div>
          <div>
            <label className="block text-xs text-malt-400 mb-1">Ingredient Type</label>
            <select
              value={editCategory}
              onChange={(e) => handleCategoryChange(e.target.value as IngredientCategory)}
              className="w-full px-3 py-2.5 bg-malt-950 border border-malt-700 rounded-xl"
            >
              <option value="fermentable">Fermentables</option>
              <option value="hop">Hops</option>
              <option value="yeast">Yeast</option>
              <option value="misc">Misc</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <div>
            <label className="block text-xs text-malt-400 mb-1">Exact Quantity ({qtyUnitLabel})</label>
            <input
              type="number"
              step="any"
              min="0"
              value={displayQty}
              onChange={(e) => setDisplayQty(e.target.value)}
              className="w-full px-3 py-2.5 bg-malt-950 border border-malt-700 rounded-xl font-mono"
            />
          </div>
          <div>
            <label className="block text-xs text-malt-400 mb-1">Storage Location (freeform string)</label>
            <input
              value={locationText}
              onChange={(e) => setLocationText(e.target.value)}
              placeholder="e.g. Grain Bin #1, Freezer Top Shelf"
              className="w-full px-3 py-2.5 bg-malt-950 border border-malt-700 rounded-xl"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs text-malt-400 mb-1">Notes</label>
          <textarea
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="w-full px-3 py-2 bg-malt-950 border border-malt-800 rounded-xl text-xs"
          />
        </div>

        <button
          onClick={() => saveMut.mutate()}
          disabled={saveMut.isPending || !editName.trim()}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-malt-950 font-semibold text-sm"
        >
          <Save className="w-4 h-4" /> {saveMut.isPending ? 'Saving…' : 'Save Stock & Location'}
        </button>
      </section>

      {/* Ledger */}
      <section className="bg-malt-900 border border-malt-800 rounded-2xl p-5 space-y-2.5">
        <h2 className="font-semibold text-sm">Stock History</h2>
        {txs.length === 0 ? (
          <div className="text-xs text-malt-500">No stock adjustments yet.</div>
        ) : (
          txs.slice(0, 15).map((t) => (
            <div key={t.id} className="bg-malt-950/70 border border-malt-800 rounded-xl p-3 flex items-center justify-between text-xs">
              <div>
                <div className="font-semibold capitalize">{t.transaction_type.replace(/_/g, ' ')}</div>
                <div className="text-malt-400">{t.notes} · {new Date(t.created_at).toLocaleString()}</div>
              </div>
              <div className="text-right font-mono">
                <div className={t.delta_quantity >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                  {t.delta_quantity >= 0 ? '+' : ''}
                  {formatQuantity(Math.abs(t.delta_quantity), item.unit_kind, item.category, prefs)}
                </div>
                <div className="text-malt-500">
                  Bal: {formatQuantity(t.balance_after, item.unit_kind, item.category, prefs)}
                </div>
              </div>
            </div>
          ))
        )}
      </section>

      {showQr && <QrLabelModal item={item} prefs={prefs} onClose={() => setShowQr(false)} />}
    </div>
  );
}
