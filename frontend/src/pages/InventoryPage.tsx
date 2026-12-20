import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CloudDownload,
  ExternalLink,
  History,
  Link2,
  MapPin,
  Minus,
  Pencil,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import {
  api,
  IngredientCategory,
  InventoryItem,
  ProductVariant,
  StorageLocation,
  UnitKind,
  Vendor,
} from '../api/client';
import {
  DEFAULT_UNITS,
  formatLovibond,
  formatQuantity,
  formatTemp,
  gToLb,
  gToOz,
  lbToG,
  ozToG,
  UnitPrefs,
} from '../lib/units';

const CATEGORIES: Array<{ id: string; label: string }> = [
  { id: 'all', label: 'All' },
  { id: 'fermentable', label: 'Fermentables' },
  { id: 'hop', label: 'Hops' },
  { id: 'yeast', label: 'Yeast' },
  { id: 'misc', label: 'Misc' },
  { id: 'by_location', label: 'By Location' },
];

export function InventoryPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState('all');
  const [q, setQ] = useState('');
  const [editing, setEditing] = useState<InventoryItem | 'new' | null>(null);
  const [ledgerItem, setLedgerItem] = useState<InventoryItem | null>(null);
  const [showBfImport, setShowBfImport] = useState(false);

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;
  const { data: locations = [] } = useQuery({ queryKey: ['locations'], queryFn: api.listLocations });
  const { data: vendors = [] } = useQuery({ queryKey: ['vendors'], queryFn: api.listVendors });

  const { data: items = [], isLoading } = useQuery({
    queryKey: ['inventory', tab === 'by_location' ? 'all' : tab, q],
    queryFn: () => api.listInventory({ category: tab === 'by_location' ? 'all' : tab, q }),
  });

  const adjustMut = useMutation({
    mutationFn: ({ id, delta }: { id: string; delta: number }) =>
      api.adjustInventory(id, { mode: 'delta', amount: delta, notes: 'Quick adjust' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => api.deleteInventory(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  function quickStep(item: InventoryItem): number {
    if (item.unit_kind === 'count') return 1;
    if (item.category === 'hop') return prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? 25 : ozToG(1);
    return prefs.unit_system === 'metric' ? 500 : lbToG(1);
  }

  // Group by location when in 'by_location' tab
  const groupedByLocation: Record<string, InventoryItem[]> = {};
  if (tab === 'by_location') {
    for (const item of items) {
      const loc = item.location_text?.trim() || 'Unassigned Location';
      if (!groupedByLocation[loc]) groupedByLocation[loc] = [];
      groupedByLocation[loc].push(item);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Inventory</h1>
          <p className="text-sm text-slate-400">
            Track Fermentables (°L), Hops, Yeast & Misc by storage location and supplier URL
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setShowBfImport(true)}
            className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium min-h-11"
          >
            <CloudDownload className="w-4 h-4 text-amber-400" />
            Import Brewfather
          </button>
          <button
            onClick={() => setEditing('new')}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm min-h-11"
          >
            <Plus className="w-4 h-4" />
            Add Ingredient
          </button>
        </div>
      </div>

      {/* Category Pills & Search */}
      <div className="flex flex-col md:flex-row gap-3">
        <div className="flex gap-1.5 overflow-x-auto pb-1">
          {CATEGORIES.map((c) => (
            <button
              key={c.id}
              onClick={() => setTab(c.id)}
              className={`px-3.5 py-2 rounded-xl text-xs font-semibold shrink-0 ${
                tab === c.id
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                  : 'bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200'
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Filter by ingredient, brand, location, or supplier…"
            className="w-full pl-10 pr-4 py-2 bg-slate-900 border border-slate-800 rounded-xl text-sm focus:outline-none focus:border-amber-500"
          />
        </div>
      </div>

      {isLoading ? (
        <div className="text-slate-400 py-12 text-center">Loading inventory…</div>
      ) : items.length === 0 ? (
        <div className="bg-slate-900 border border-dashed border-slate-700 rounded-2xl p-10 text-center space-y-3">
          <p className="text-slate-300 font-medium">No inventory items yet.</p>
          <p className="text-sm text-slate-400 max-w-md mx-auto">
            Click <strong>Add Ingredient</strong> and paste any MoreBeer, Williams Brewing, or Great Fermentations URL to auto-fill Lovibond °L, Hop stats, or Yeast specs automatically!
          </p>
          <button
            onClick={() => setEditing('new')}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 text-slate-950 font-semibold text-sm"
          >
            <Plus className="w-4 h-4" /> Add First Ingredient
          </button>
        </div>
      ) : tab === 'by_location' ? (
        <div className="space-y-4">
          {Object.entries(groupedByLocation).map(([loc, locItems]) => (
            <section key={loc} className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">
              <div className="px-4 py-3 bg-slate-950/60 border-b border-slate-800 flex items-center gap-2 font-semibold text-amber-300 text-sm">
                <MapPin className="w-4 h-4" /> {loc}
                <span className="text-xs text-slate-500 font-normal">({locItems.length} items)</span>
              </div>
              <div className="divide-y divide-slate-800/80">
                {locItems.map((item) => (
                  <InventoryRowCard
                    key={item.id}
                    item={item}
                    prefs={prefs}
                    onStep={(sign) => adjustMut.mutate({ id: item.id, delta: sign * quickStep(item) })}
                    onEdit={() => setEditing(item)}
                    onLedger={() => setLedgerItem(item)}
                    onDelete={() => deleteMut.mutate(item.id)}
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden divide-y divide-slate-800/80">
          {items.map((item) => (
            <InventoryRowCard
              key={item.id}
              item={item}
              prefs={prefs}
              onStep={(sign) => adjustMut.mutate({ id: item.id, delta: sign * quickStep(item) })}
              onEdit={() => setEditing(item)}
              onLedger={() => setLedgerItem(item)}
              onDelete={() => deleteMut.mutate(item.id)}
            />
          ))}
        </div>
      )}

      {editing && (
        <InventoryFormModal
          item={editing === 'new' ? null : editing}
          locations={locations}
          vendors={vendors}
          prefs={prefs}
          onClose={() => setEditing(null)}
        />
      )}

      {ledgerItem && <LedgerModal item={ledgerItem} prefs={prefs} onClose={() => setLedgerItem(null)} />}
      {showBfImport && <BrewfatherInventoryModal onClose={() => setShowBfImport(false)} />}
    </div>
  );
}

function InventoryRowCard({
  item,
  prefs,
  onStep,
  onEdit,
  onLedger,
  onDelete,
}: {
  item: InventoryItem;
  prefs: UnitPrefs;
  onStep: (sign: 1 | -1) => void;
  onEdit: () => void;
  onLedger: () => void;
  onDelete: () => void;
}) {
  return (
    <div className="p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3 hover:bg-slate-800/30 transition-colors">
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded bg-slate-800 text-slate-300">
            {item.category}
          </span>
          <span className="font-semibold text-slate-100">{item.name}</span>
          {item.manufacturer_brand && (
            <span className="text-xs text-slate-400">({item.manufacturer_brand})</span>
          )}
          {item.color_lovibond != null && (
            <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-300">
              {formatLovibond(item.color_lovibond, prefs)}
            </span>
          )}
          {item.alpha_acid_pct != null && (
            <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300">
              {item.alpha_acid_pct}% AA
            </span>
          )}
          {item.attenuation_pct != null && (
            <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-sky-500/15 text-sky-300">
              {item.attenuation_pct}% Att
            </span>
          )}
          {item.alcohol_tolerance_max_abv != null && (
            <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-purple-500/15 text-purple-300">
              Max {item.alcohol_tolerance_max_abv}% ABV
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
          <span className="inline-flex items-center gap-1">
            <MapPin className="w-3.5 h-3.5 text-slate-500" />
            {item.location_text || 'No location set'}
          </span>
          {item.supplier_url ? (
            <a
              href={item.supplier_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-amber-400 hover:underline"
            >
              <Link2 className="w-3.5 h-3.5" />
              {item.supplier_name || 'Supplier Link'}
              {item.supplier_sku ? ` (${item.supplier_sku})` : ''}
              <ExternalLink className="w-3 h-3" />
            </a>
          ) : (
            item.supplier_name && <span>Vendor: {item.supplier_name}</span>
          )}
          {item.similar_varieties?.length > 0 && (
            <span className="text-slate-500">Subs: {item.similar_varieties.join(', ')}</span>
          )}
          {item.ferm_temp_min_c != null && item.ferm_temp_max_c != null && (
            <span className="text-slate-500">
              Temp: {formatTemp(item.ferm_temp_min_c, prefs)}–{formatTemp(item.ferm_temp_max_c, prefs)}
            </span>
          )}
        </div>
      </div>

      {/* Quantity Controls & Actions */}
      <div className="flex items-center justify-between lg:justify-end gap-3 shrink-0">
        <div className="flex items-center gap-2 bg-slate-950 border border-slate-800 rounded-xl p-1">
          <button
            onClick={() => onStep(-1)}
            className="w-9 h-9 rounded-lg bg-slate-900 hover:bg-slate-800 flex items-center justify-center text-slate-300"
            title="Decrease stock"
          >
            <Minus className="w-4 h-4" />
          </button>
          <div className="min-w-24 text-center font-mono text-sm font-semibold px-1">
            {formatQuantity(item.quantity, item.unit_kind, item.category, prefs)}
          </div>
          <button
            onClick={() => onStep(1)}
            className="w-9 h-9 rounded-lg bg-slate-900 hover:bg-slate-800 flex items-center justify-center text-slate-300"
            title="Increase stock"
          >
            <Plus className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center gap-1">
          <button onClick={onLedger} className="p-2.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800" title="Stock history">
            <History className="w-4 h-4" />
          </button>
          <button onClick={onEdit} className="p-2.5 rounded-lg text-slate-400 hover:text-amber-300 hover:bg-slate-800" title="Edit">
            <Pencil className="w-4 h-4" />
          </button>
          <button onClick={onDelete} className="p-2.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-800" title="Delete">
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

function InventoryFormModal({
  item,
  locations,
  vendors,
  prefs,
  onClose,
}: {
  item: InventoryItem | null;
  locations: StorageLocation[];
  vendors: Vendor[];
  prefs: UnitPrefs;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [urlInput, setUrlInput] = useState(item?.supplier_url ?? '');
  const [fetchingUrl, setFetchingUrl] = useState(false);
  const [fetchMsg, setFetchMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [category, setCategory] = useState<IngredientCategory>(item?.category ?? 'fermentable');
  const [unitKind, setUnitKind] = useState<UnitKind>(item?.unit_kind ?? 'mass_g');
  const [name, setName] = useState(item?.name ?? '');
  const [brand, setBrand] = useState(item?.manufacturer_brand ?? '');
  const [locationText, setLocationText] = useState(item?.location_text ?? (locations[0]?.name || ''));
  const [supplierName, setSupplierName] = useState(item?.supplier_name ?? (vendors[0]?.name || 'MoreBeer'));
  const [supplierUrl, setSupplierUrl] = useState(item?.supplier_url ?? '');
  const [supplierSku, setSupplierSku] = useState(item?.supplier_sku ?? '');
  const [unitPrice, setUnitPrice] = useState(item?.unit_price_usd != null ? String(item.unit_price_usd) : '');
  const [datasheetUrl, setDatasheetUrl] = useState(item?.datasheet_url ?? '');
  const [flavorNotes, setFlavorNotes] = useState(item?.flavor_notes ?? '');
  const [packVariants, setPackVariants] = useState<ProductVariant[]>(item?.pack_variants ?? []);

  // Display quantity in friendly input unit
  const initialDisplayQty = (() => {
    if (!item) return '0';
    if (item.unit_kind === 'count') return String(item.quantity);
    if (item.category === 'hop') {
      return prefs.unit_system === 'metric' || prefs.hop_unit === 'g'
        ? String(item.quantity)
        : gToOz(item.quantity).toFixed(2);
    }
    return prefs.unit_system === 'metric' ? (item.quantity / 1000).toFixed(2) : gToLb(item.quantity).toFixed(2);
  })();
  const [displayQty, setDisplayQty] = useState(initialDisplayQty);

  // Category-specific
  const [colorLovibond, setColorLovibond] = useState(item?.color_lovibond != null ? String(item.color_lovibond) : '');
  const [milledState, setMilledState] = useState<'unmilled' | 'milled' | 'na'>(item?.milled_state ?? 'unmilled');
  const [potentialSg, setPotentialSg] = useState(item?.potential_sg != null ? String(item.potential_sg) : '1.037');

  const [alphaAcid, setAlphaAcid] = useState(item?.alpha_acid_pct != null ? String(item.alpha_acid_pct) : '');
  const [aaMin, setAaMin] = useState(item?.alpha_acid_min_pct != null ? String(item.alpha_acid_min_pct) : '');
  const [aaMax, setAaMax] = useState(item?.alpha_acid_max_pct != null ? String(item.alpha_acid_max_pct) : '');
  const [baMin, setBaMin] = useState(item?.beta_acid_min_pct != null ? String(item.beta_acid_min_pct) : '');
  const [baMax, setBaMax] = useState(item?.beta_acid_max_pct != null ? String(item.beta_acid_max_pct) : '');
  const [alphaBetaRatio, setAlphaBetaRatio] = useState(item?.alpha_beta_ratio ?? '');
  const [cohumulone, setCohumulone] = useState(item?.cohumulone_pct_range ?? '');
  const [totalOils, setTotalOils] = useState(item?.total_oils_ml_100g ?? '');
  const [similarHops, setSimilarHops] = useState((item?.similar_varieties ?? []).join(', '));
  const [hopForm, setHopForm] = useState(item?.hop_form ?? 'pellet');

  const [yeastForm, setYeastForm] = useState(item?.yeast_form ?? 'dry');
  const [yeastCode, setYeastCode] = useState(item?.yeast_code ?? '');
  const [attenuation, setAttenuation] = useState(item?.attenuation_pct != null ? String(item.attenuation_pct) : '');
  const [sedimentation, setSedimentation] = useState(item?.sedimentation ?? 'medium');
  const [abvMax, setAbvMax] = useState(item?.alcohol_tolerance_max_abv != null ? String(item.alcohol_tolerance_max_abv) : '');
  const [fermMinC, setFermMinC] = useState(item?.ferm_temp_min_c != null ? String(item.ferm_temp_min_c) : '');
  const [fermMaxC, setFermMaxC] = useState(item?.ferm_temp_max_c != null ? String(item.ferm_temp_max_c) : '');
  const [rehydrationNotes, setRehydrationNotes] = useState(item?.rehydration_notes ?? '');

  async function handleFetchUrl() {
    if (!urlInput.trim()) return;
    setFetchingUrl(true);
    setErrorMsg(null);
    setFetchMsg(null);
    try {
      const p = await api.fetchSupplierUrl(urlInput.trim());
      setName(p.name);
      setCategory(p.category);
      setUnitKind(p.unit_kind);
      setBrand(p.manufacturer_brand || '');
      setSupplierName(p.supplier_name);
      setSupplierUrl(p.canonical_url);
      setUrlInput(p.canonical_url);
      setSupplierSku(p.supplier_sku || '');
      if (p.unit_price_usd != null) setUnitPrice(String(p.unit_price_usd));
      setPackVariants(p.pack_variants || []);
      setDatasheetUrl(p.datasheet_url || '');
      setFlavorNotes(p.flavor_notes || '');

      if (p.color_lovibond != null) setColorLovibond(String(p.color_lovibond));
      if (p.potential_sg != null) setPotentialSg(String(p.potential_sg));
      if (p.alpha_acid_pct != null) setAlphaAcid(String(p.alpha_acid_pct));
      if (p.alpha_acid_min_pct != null) setAaMin(String(p.alpha_acid_min_pct));
      if (p.alpha_acid_max_pct != null) setAaMax(String(p.alpha_acid_max_pct));
      if (p.beta_acid_min_pct != null) setBaMin(String(p.beta_acid_min_pct));
      if (p.beta_acid_max_pct != null) setBaMax(String(p.beta_acid_max_pct));
      if (p.alpha_beta_ratio) setAlphaBetaRatio(p.alpha_beta_ratio);
      if (p.cohumulone_pct_range) setCohumulone(p.cohumulone_pct_range);
      if (p.total_oils_ml_100g) setTotalOils(p.total_oils_ml_100g);
      if (p.similar_varieties?.length) setSimilarHops(p.similar_varieties.join(', '));
      if (p.hop_form) setHopForm(p.hop_form);

      if (p.yeast_form) setYeastForm(p.yeast_form);
      if (p.yeast_code) setYeastCode(p.yeast_code);
      if (p.attenuation_pct != null) setAttenuation(String(p.attenuation_pct));
      if (p.sedimentation) setSedimentation(p.sedimentation);
      if (p.alcohol_tolerance_max_abv != null) setAbvMax(String(p.alcohol_tolerance_max_abv));
      if (p.ferm_temp_min_c != null) setFermMinC(String(p.ferm_temp_min_c));
      if (p.ferm_temp_max_c != null) setFermMaxC(String(p.ferm_temp_max_c));
      if (p.rehydration_notes) setRehydrationNotes(p.rehydration_notes);

      setFetchMsg(`Auto-filled specs from ${p.supplier_name} (${p.pack_variants.length} pack variants detected).`);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setFetchingUrl(false);
    }
  }

  function displayQtyToCanonical(): number {
    const val = parseFloat(displayQty) || 0;
    if (unitKind === 'count') return val;
    if (category === 'hop') {
      return prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? val : ozToG(val);
    }
    return prefs.unit_system === 'metric' ? val * 1000 : lbToG(val);
  }

  const qtyUnitLabel =
    unitKind === 'count'
      ? category === 'yeast'
        ? 'pkg'
        : 'units'
      : category === 'hop'
        ? prefs.unit_system === 'metric' || prefs.hop_unit === 'g'
          ? 'grams'
          : 'oz'
        : prefs.unit_system === 'metric'
          ? 'kg'
          : 'lb';

  const saveMut = useMutation({
    mutationFn: async () => {
      const payload = {
        name: name.trim(),
        category,
        quantity: displayQtyToCanonical(),
        unit_kind: unitKind,
        manufacturer_brand: brand,
        color_lovibond: colorLovibond ? parseFloat(colorLovibond) : null,
        location_text: locationText,
        supplier_name: supplierName,
        supplier_url: supplierUrl || urlInput,
        supplier_sku: supplierSku,
        unit_price_usd: unitPrice ? parseFloat(unitPrice) : null,
        pack_variants: packVariants,
        datasheet_url: datasheetUrl,
        flavor_notes: flavorNotes,
        milled_state: category === 'fermentable' ? milledState : 'na',
        potential_sg: potentialSg ? parseFloat(potentialSg) : null,
        maltster: category === 'fermentable' ? brand || null : null,
        alpha_acid_pct: alphaAcid ? parseFloat(alphaAcid) : null,
        alpha_acid_min_pct: aaMin ? parseFloat(aaMin) : null,
        alpha_acid_max_pct: aaMax ? parseFloat(aaMax) : null,
        beta_acid_min_pct: baMin ? parseFloat(baMin) : null,
        beta_acid_max_pct: baMax ? parseFloat(baMax) : null,
        alpha_beta_ratio: alphaBetaRatio,
        cohumulone_pct_range: cohumulone,
        total_oils_ml_100g: totalOils,
        similar_varieties: similarHops
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        hop_form: category === 'hop' ? hopForm : null,
        yeast_form: category === 'yeast' ? yeastForm : null,
        yeast_lab: category === 'yeast' ? brand || null : null,
        yeast_code: category === 'yeast' ? yeastCode || null : null,
        attenuation_pct: attenuation ? parseFloat(attenuation) : null,
        sedimentation: category === 'yeast' ? sedimentation : null,
        alcohol_tolerance_max_abv: abvMax ? parseFloat(abvMax) : null,
        ferm_temp_min_c: fermMinC ? parseFloat(fermMinC) : null,
        ferm_temp_max_c: fermMaxC ? parseFloat(fermMaxC) : null,
        rehydration_notes: rehydrationNotes,
      };
      if (item) {
        return api.updateInventory(item.id, payload);
      }
      return api.createInventory(payload);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onClose();
    },
    onError: (err: any) => setErrorMsg(err.message),
  });

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-slate-900 border border-slate-700 w-full sm:max-w-2xl max-h-[92vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <h2 className="font-bold text-lg">{item ? 'Edit Ingredient' : 'Add Ingredient to Inventory'}</h2>
          <button onClick={onClose} className="p-2 text-slate-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4 text-sm">
          {/* Paste Supplier URL Auto-Fill Bar */}
          <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-3.5 space-y-2">
            <div className="text-xs font-semibold text-amber-300 flex items-center gap-1.5">
              <Sparkles className="w-4 h-4" /> Paste MoreBeer / Williams Brewing / Great Fermentations URL to Auto-Fill
            </div>
            <div className="flex gap-2">
              <input
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="https://morebeer.com/products/..."
                className="flex-1 px-3 py-2 bg-slate-950 border border-slate-700 rounded-lg text-xs"
              />
              <button
                type="button"
                onClick={handleFetchUrl}
                disabled={fetchingUrl || !urlInput.trim()}
                className="px-3.5 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-semibold text-xs shrink-0"
              >
                {fetchingUrl ? 'Fetching…' : 'Fetch Specs'}
              </button>
            </div>
            {fetchMsg && <div className="text-xs text-emerald-300">{fetchMsg}</div>}
          </div>

          {errorMsg && <div className="p-3 rounded-xl bg-rose-500/15 text-rose-300 text-xs">{errorMsg}</div>}

          {/* Core Required Fields */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Category</label>
              <select
                value={category}
                onChange={(e) => {
                  const next = e.target.value as IngredientCategory;
                  setCategory(next);
                  setUnitKind(next === 'yeast' ? 'count' : 'mass_g');
                }}
                className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              >
                <option value="fermentable">Fermentable (Malt / Grain / Sugar)</option>
                <option value="hop">Hop</option>
                <option value="yeast">Yeast</option>
                <option value="misc">Miscellaneous</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Ingredient Name *</label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. 2-Row Malt - Briess Malting"
                className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Quantity on Hand ({qtyUnitLabel})</label>
              <input
                type="number"
                step="any"
                value={displayQty}
                onChange={(e) => setDisplayQty(e.target.value)}
                className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Storage Location *</label>
              <input
                list="carson-locations"
                value={locationText}
                onChange={(e) => setLocationText(e.target.value)}
                placeholder="e.g. Grain Bin #1, Hop Freezer"
                className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
              <datalist id="carson-locations">
                {locations.map((l) => <option key={l.id} value={l.name} />)}
              </datalist>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Preferred Vendor</label>
              <input
                list="carson-vendors"
                value={supplierName}
                onChange={(e) => setSupplierName(e.target.value)}
                className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
              <datalist id="carson-vendors">
                {vendors.map((v) => <option key={v.id} value={v.name} />)}
              </datalist>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Supplier URL</label>
              <input
                value={supplierUrl}
                onChange={(e) => setSupplierUrl(e.target.value)}
                placeholder="https://morebeer.com/products/..."
                className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Color in Lovibond (°L)</label>
              <input
                type="number"
                step="0.1"
                value={colorLovibond}
                onChange={(e) => setColorLovibond(e.target.value)}
                placeholder="e.g. 1.8"
                className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Brand / Maltster / Lab</label>
              <input
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
                placeholder="e.g. Briess, Artisan Hops, Fermentis"
                className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
            </div>
          </div>

          {/* Category-Specific Specs */}
          {category === 'fermentable' && (
            <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-800">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Milled State</label>
                <select
                  value={milledState}
                  onChange={(e) => setMilledState(e.target.value as any)}
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
                >
                  <option value="unmilled">Unmilled</option>
                  <option value="milled">Milled</option>
                  <option value="na">N/A (Sugar/Extract)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Potential SG (PPG)</label>
                <input
                  type="number"
                  step="0.001"
                  value={potentialSg}
                  onChange={(e) => setPotentialSg(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
                />
              </div>
            </div>
          )}

          {category === 'hop' && (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-2 border-t border-slate-800">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Lot Alpha Acid (%)</label>
                <input type="number" step="0.1" value={alphaAcid} onChange={(e) => setAlphaAcid(e.target.value)} className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Form</label>
                <select value={hopForm} onChange={(e) => setHopForm(e.target.value)} className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm">
                  <option value="pellet">Pellet</option>
                  <option value="whole">Whole Leaf</option>
                  <option value="cryo">Cryo</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Total Oils (mL/100g)</label>
                <input value={totalOils} onChange={(e) => setTotalOils(e.target.value)} placeholder="0.7 - 1.3" className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm" />
              </div>
              <div className="col-span-2 sm:col-span-3">
                <label className="block text-xs text-slate-400 mb-1">Similar Hop Varieties (comma-separated substitutes)</label>
                <input value={similarHops} onChange={(e) => setSimilarHops(e.target.value)} placeholder="Liberty, German Tradition, Ultra" className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm" />
              </div>
            </div>
          )}

          {category === 'yeast' && (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-2 border-t border-slate-800">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Strain Code</label>
                <input value={yeastCode} onChange={(e) => setYeastCode(e.target.value)} placeholder="US-05" className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Attenuation (%)</label>
                <input type="number" step="0.5" value={attenuation} onChange={(e) => setAttenuation(e.target.value)} placeholder="80" className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Max Alcohol (ABV%)</label>
                <input type="number" step="0.5" value={abvMax} onChange={(e) => setAbvMax(e.target.value)} placeholder="11" className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Sedimentation</label>
                <select value={sedimentation} onChange={(e) => setSedimentation(e.target.value)} className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm">
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="very_high">Very High</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Form</label>
                <select value={yeastForm} onChange={(e) => setYeastForm(e.target.value)} className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm">
                  <option value="dry">Dry</option>
                  <option value="liquid">Liquid</option>
                  <option value="slurry">Slurry</option>
                </select>
              </div>
            </div>
          )}

          {packVariants.length > 0 && (
            <div className="pt-2 border-t border-slate-800">
              <div className="text-xs text-slate-400 mb-1.5">Scraped Supplier Pack Sizes & Prices</div>
              <div className="flex flex-wrap gap-1.5">
                {packVariants.slice(0, 8).map((v, i) => (
                  <span key={i} className="text-[11px] bg-slate-950 border border-slate-800 px-2.5 py-1 rounded-lg font-mono">
                    {v.title} · {v.price_usd != null ? `$${v.price_usd.toFixed(2)}` : ''}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="px-5 py-3.5 border-t border-slate-800 flex justify-end gap-2">
          <button onClick={onClose} className="px-4 py-2.5 rounded-xl text-sm text-slate-300 hover:bg-slate-800">Cancel</button>
          <button
            onClick={() => saveMut.mutate()}
            disabled={!name.trim() || saveMut.isPending}
            className="px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-semibold text-sm"
          >
            {saveMut.isPending ? 'Saving…' : 'Save Ingredient'}
          </button>
        </div>
      </div>
    </div>
  );
}

function LedgerModal({ item, prefs, onClose }: { item: InventoryItem; prefs: UnitPrefs; onClose: () => void }) {
  const { data: txs = [] } = useQuery({
    queryKey: ['inventory-tx', item.id],
    queryFn: () => api.listTransactions(item.id),
  });
  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-slate-900 border border-slate-700 w-full sm:max-w-lg max-h-[85vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h2 className="font-bold">Stock Ledger</h2>
            <p className="text-xs text-slate-400">{item.name}</p>
          </div>
          <button onClick={onClose} className="p-2 text-slate-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>
        <div className="p-4 overflow-y-auto space-y-2">
          {txs.map((t) => (
            <div key={t.id} className="bg-slate-950 border border-slate-800 rounded-xl p-3 flex items-center justify-between text-xs">
              <div>
                <div className="font-semibold capitalize">{t.transaction_type.replace(/_/g, ' ')}</div>
                <div className="text-slate-400">{t.notes} · {new Date(t.created_at).toLocaleString()}</div>
              </div>
              <div className="text-right font-mono">
                <div className={t.delta_quantity >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                  {t.delta_quantity >= 0 ? '+' : ''}{formatQuantity(Math.abs(t.delta_quantity), item.unit_kind, item.category, prefs)}
                </div>
                <div className="text-slate-500">Bal: {formatQuantity(t.balance_after, item.unit_kind, item.category, prefs)}</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function BrewfatherInventoryModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [userId, setUserId] = useState('');
  const [apiKey, setApiKey] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function syncApi() {
    setBusy(true); setErr(null); setMsg(null);
    try {
      const res = await api.importInventoryBrewfatherApi({
        user_id: userId || undefined,
        api_key: apiKey || undefined,
      });
      setMsg(`Imported ${res.total} items (${res.created} new, ${res.updated} updated).`);
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-700 w-full max-w-md rounded-2xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-bold">Import Brewfather Inventory</h2>
          <button onClick={onClose} className="p-1 text-slate-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>
        {err && <div className="p-3 rounded-xl bg-rose-500/15 text-rose-300 text-xs">{err}</div>}
        {msg && <div className="p-3 rounded-xl bg-emerald-500/15 text-emerald-300 text-xs">{msg}</div>}
        <input value={userId} onChange={(e) => setUserId(e.target.value)} placeholder="Brewfather User ID (or use Settings)" className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm" />
        <input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="Brewfather API Key (or use Settings)" className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm" />
        <button onClick={syncApi} disabled={busy} className="w-full py-2.5 rounded-xl bg-amber-500 text-slate-950 font-semibold text-sm">
          {busy ? 'Syncing…' : 'Sync Inventory from Brewfather API'}
        </button>
      </div>
    </div>
  );
}
