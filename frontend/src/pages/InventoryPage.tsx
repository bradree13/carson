import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  ExternalLink,
  History,
  Link2,
  Lock,
  MapPin,
  Minus,
  Pencil,
  Plus,
  QrCode,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import {
  api,
  IngredientCategory,
  InventoryItem,
  SupplierProductPreview,
  UnitKind,
  VendorSearchHit,
} from '../api/client';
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
  const [showAdd, setShowAdd] = useState(false);
  const [editingItem, setEditingItem] = useState<InventoryItem | null>(null);
  const [ledgerItem, setLedgerItem] = useState<InventoryItem | null>(null);
  const [qrItem, setQrItem] = useState<InventoryItem | null>(null);

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const { data: vendors = [] } = useQuery({ queryKey: ['vendors'], queryFn: api.listVendors });
  const vendorNames = vendors.map((v) => v.name).join(' · ') || 'No approved vendors configured';
  const prefs = settings?.units ?? DEFAULT_UNITS;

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
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => api.deleteInventory(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  function quickStep(item: InventoryItem): number {
    if (item.unit_kind === 'count') return 1;
    if (item.category === 'hop') return prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? 25 : ozToG(1);
    return prefs.unit_system === 'metric' ? 500 : lbToG(1);
  }

  const groupedByLocation: Record<string, InventoryItem[]> = {};
  if (tab === 'by_location') {
    for (const item of items) {
      const loc = item.location_text?.trim() || 'No Location Assigned';
      if (!groupedByLocation[loc]) groupedByLocation[loc] = [];
      groupedByLocation[loc].push(item);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Inventory</h1>
          <p className="text-sm text-malt-400">
            Approved vendors: <strong>{vendorNames}</strong> · <Link to="/equipment" className="text-amber-400 hover:underline">Manage Vendors</Link>
          </p>
        </div>
        <button
          onClick={() => setShowAdd(true)}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-malt-950 font-semibold text-sm min-h-11"
        >
          <Plus className="w-4 h-4" />
          Add by Vendor Link
        </button>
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
                  : 'bg-malt-900 text-malt-400 border border-malt-800 hover:text-malt-200'
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-malt-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Filter by ingredient, brand, location, or vendor…"
            className="w-full pl-10 pr-4 py-2 bg-malt-900 border border-malt-800 rounded-xl text-sm focus:outline-none focus:border-amber-500"
          />
        </div>
      </div>

      {isLoading ? (
        <div className="text-malt-400 py-12 text-center">Loading inventory…</div>
      ) : items.length === 0 ? (
        <div className="bg-malt-900 border border-dashed border-malt-700 rounded-2xl p-10 text-center space-y-3">
          <p className="text-malt-300 font-medium">No inventory items yet.</p>
          <p className="text-sm text-malt-400 max-w-md mx-auto">
            Add any malt, hop, yeast, or misc by pasting a link from your approved vendors (<strong>{vendorNames}</strong>) or searching directly. Quantity and storage location are optional.
          </p>
          <button
            onClick={() => setShowAdd(true)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 text-malt-950 font-semibold text-sm"
          >
            <Plus className="w-4 h-4" /> Add First Vendor Ingredient
          </button>
        </div>
      ) : tab === 'by_location' ? (
        <div className="space-y-4">
          {Object.entries(groupedByLocation).map(([loc, locItems]) => (
            <section key={loc} className="bg-malt-900 border border-malt-800 rounded-2xl overflow-hidden">
              <div className="px-4 py-3 bg-malt-950/60 border-b border-malt-800 flex items-center gap-2 font-semibold text-amber-300 text-sm">
                <MapPin className="w-4 h-4" /> {loc}
                <span className="text-xs text-malt-500 font-normal">({locItems.length} items)</span>
              </div>
              <div className="divide-y divide-malt-800/80">
                {locItems.map((item) => (
                  <InventoryRowCard
                    key={item.id}
                    item={item}
                    prefs={prefs}
                    onStep={(sign) => adjustMut.mutate({ id: item.id, delta: sign * quickStep(item) })}
                    onEdit={() => setEditingItem(item)}
                    onQr={() => setQrItem(item)}
                    onLedger={() => setLedgerItem(item)}
                    onDelete={() => deleteMut.mutate(item.id)}
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="bg-malt-900 border border-malt-800 rounded-2xl overflow-hidden divide-y divide-malt-800/80">
          {items.map((item) => (
            <InventoryRowCard
              key={item.id}
              item={item}
              prefs={prefs}
              onStep={(sign) => adjustMut.mutate({ id: item.id, delta: sign * quickStep(item) })}
              onEdit={() => setEditingItem(item)}
              onQr={() => setQrItem(item)}
              onLedger={() => setLedgerItem(item)}
              onDelete={() => deleteMut.mutate(item.id)}
            />
          ))}
        </div>
      )}

      {showAdd && <AddByVendorUrlModal prefs={prefs} onClose={() => setShowAdd(false)} />}
      {editingItem && <EditUserFieldsModal item={editingItem} prefs={prefs} onClose={() => setEditingItem(null)} />}
      {qrItem && <QrLabelModal item={qrItem} prefs={prefs} onClose={() => setQrItem(null)} />}
      {ledgerItem && <LedgerModal item={ledgerItem} prefs={prefs} onClose={() => setLedgerItem(null)} />}
    </div>
  );
}

function InventoryRowCard({
  item,
  prefs,
  onStep,
  onQr,
  onEdit,
  onLedger,
  onDelete,
}: {
  item: InventoryItem;
  prefs: UnitPrefs;
  onStep: (sign: 1 | -1) => void;
  onQr: () => void;
  onEdit: () => void;
  onLedger: () => void;
  onDelete: () => void;
}) {
  return (
    <div className="p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3 hover:bg-malt-800/30 transition-colors">
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded bg-malt-800 text-malt-300">
            {item.category}
          </span>
          <Link to={`/inventory/${item.id}`} className="font-semibold text-malt-100 hover:text-amber-300 transition-colors">{item.name}</Link>
          {item.manufacturer_brand && (
            <span className="text-xs text-malt-400">({item.manufacturer_brand})</span>
          )}
          {item.color_lovibond != null && (
            <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-300">
              {formatLovibond(item.color_lovibond, prefs)}
            </span>
          )}
          {item.alpha_acid_pct != null && (
            <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300">
              {item.alpha_acid_min_pct != null && item.alpha_acid_max_pct != null
                ? `${item.alpha_acid_min_pct}–${item.alpha_acid_max_pct}% AA`
                : `${item.alpha_acid_pct}% AA`}
            </span>
          )}
          {item.attenuation_pct != null && (
            <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-sky-500/15 text-sky-300">
              {item.attenuation_min_pct != null && item.attenuation_max_pct != null
                ? `${item.attenuation_min_pct}–${item.attenuation_max_pct}% Att`
                : `${item.attenuation_pct}% Att`}
            </span>
          )}
          {item.alcohol_tolerance_max_abv != null && (
            <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-purple-500/15 text-purple-300">
              Max {item.alcohol_tolerance_max_abv}% ABV
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-malt-400">
          <span className="inline-flex items-center gap-1">
            <MapPin className="w-3.5 h-3.5 text-malt-500" />
            {item.location_text || <span className="italic text-malt-500">No location set</span>}
          </span>
          {item.supplier_url && (
            <a
              href={item.supplier_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-amber-400 hover:underline"
            >
              <Link2 className="w-3.5 h-3.5" />
              {item.supplier_name}
              {item.supplier_sku ? ` (${item.supplier_sku})` : ''}
              <ExternalLink className="w-3 h-3" />
            </a>
          )}
          {item.similar_varieties?.length > 0 && (
            <span className="text-malt-500">Subs: {item.similar_varieties.join(', ')}</span>
          )}
          {item.ferm_temp_min_c != null && item.ferm_temp_max_c != null && (
            <span className="text-malt-500">
              Temp: {formatTemp(item.ferm_temp_min_c, prefs)}–{formatTemp(item.ferm_temp_max_c, prefs)}
            </span>
          )}
        </div>
      </div>

      {/* Quantity Controls & Actions */}
      <div className="flex items-center justify-between lg:justify-end gap-3 shrink-0">
        <div className="flex items-center gap-2 bg-malt-950 border border-malt-800 rounded-xl p-1">
          <button
            onClick={() => onStep(-1)}
            className="w-9 h-9 rounded-lg bg-malt-900 hover:bg-malt-800 flex items-center justify-center text-malt-300"
            title="Decrease stock"
          >
            <Minus className="w-4 h-4" />
          </button>
          <div className="min-w-24 text-center font-mono text-sm font-semibold px-1">
            {item.quantity === 0 ? (
              <span className="text-malt-500">0 (Link only)</span>
            ) : (
              formatQuantity(item.quantity, item.unit_kind, item.category, prefs)
            )}
          </div>
          <button
            onClick={() => onStep(1)}
            className="w-9 h-9 rounded-lg bg-malt-900 hover:bg-malt-800 flex items-center justify-center text-malt-300"
            title="Increase stock"
          >
            <Plus className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center gap-1">
          <button onClick={onQr} className="p-2.5 rounded-lg text-malt-400 hover:text-amber-300 hover:bg-malt-800" title='Generate & print 1.5" × 1.5" QR code'>
            <QrCode className="w-4 h-4" />
          </button>
          <button onClick={onLedger} className="p-2.5 rounded-lg text-malt-400 hover:text-malt-100 hover:bg-malt-800" title="Stock history">
            <History className="w-4 h-4" />
          </button>
          <button onClick={onEdit} className="p-2.5 rounded-lg text-malt-400 hover:text-amber-300 hover:bg-malt-800" title="Edit quantity & location">
            <Pencil className="w-4 h-4" />
          </button>
          <button onClick={onDelete} className="p-2.5 rounded-lg text-malt-400 hover:text-rose-400 hover:bg-malt-800" title="Delete">
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

function guessNameFromUrl(rawUrl: string): string {
  try {
    const normalized = /^https?:\/\//i.test(rawUrl.trim()) ? rawUrl.trim() : `https://${rawUrl.trim()}`;
    const u = new URL(normalized);
    const segments = u.pathname.split('/').filter(Boolean);
    const slug = (segments[segments.length - 1] || '')
      .replace(/\.(html?|php|aspx?)$/i, '')
      .replace(/-\d{4,}$/, '');
    if (!slug) return '';
    return slug
      .split(/[-_]+/)
      .filter(Boolean)
      .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
      .join(' ');
  } catch {
    return '';
  }
}

function guessCategoryFromText(text: string): IngredientCategory {
  const low = text.toLowerCase();
  if (/(yeast|safale|saflager|safbrew|lallemand|white[- ]?labs|wyeast|omega|wlp\d|us-?05|s-?04|s-?33|wb-?06)/.test(low)) {
    return 'yeast';
  }
  if (/(hops?|pellet|cryo|lupomax)/.test(low)) {
    return 'hop';
  }
  if (/(malt|grain|barley|wheat|oats|rye|extract|dme|lme|candi|sugar|lactose|crystal|caramel|munich|pilsner|vienna|chocolate|roasted|peated|smoked)/.test(low)) {
    return 'fermentable';
  }
  return 'misc';
}

function AddByVendorUrlModal({ prefs, onClose }: { prefs: UnitPrefs; onClose: () => void }) {
  const qc = useQueryClient();
  const { data: approvedVendors = [] } = useQuery({ queryKey: ['vendors'], queryFn: api.listVendors });
  const vendorListLabel = approvedVendors.map((v) => v.name).join(' · ') || 'None configured';
  const [urlInput, setUrlInput] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchHits, setSearchHits] = useState<VendorSearchHit[]>([]);
  const [searching, setSearching] = useState(false);

  const [preview, setPreview] = useState<SupplierProductPreview | null>(null);
  const [manualMode, setManualMode] = useState(false);
  const [fetching, setFetching] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [displayQty, setDisplayQty] = useState('0');
  const [locationText, setLocationText] = useState('');

  // Manual entry fields
  const [manualName, setManualName] = useState('');
  const [manualCategory, setManualCategory] = useState<IngredientCategory>('fermentable');
  const [manualMiscUnitKind, setManualMiscUnitKind] = useState<UnitKind>('mass_g');
  const [manualBrand, setManualBrand] = useState('');
  const [manualColorLov, setManualColorLov] = useState('');
  const [manualPotentialSg, setManualPotentialSg] = useState('1.036');
  const [manualFermentableType, setManualFermentableType] = useState('base_malt');
  const [manualAlphaAcid, setManualAlphaAcid] = useState('');
  const [manualHopForm, setManualHopForm] = useState('pellet');
  const [manualAttenuation, setManualAttenuation] = useState('');
  const [manualYeastForm, setManualYeastForm] = useState('dry');
  const [manualYeastCode, setManualYeastCode] = useState('');
  const [manualNotes, setManualNotes] = useState('');

  function openManualEntry(sourceUrl?: string) {
    const u = (sourceUrl ?? urlInput).trim();
    setPreview(null);
    setManualMode(true);
    if (u) {
      const guessedName = guessNameFromUrl(u);
      if (!manualName.trim() && guessedName) {
        setManualName(guessedName);
      }
      setManualCategory(guessCategoryFromText(`${u} ${guessedName}`));
    }
  }

  async function handleVendorSearch() {
    if (searchQuery.trim().length < 2) return;
    setSearching(true);
    setErrorMsg(null);
    try {
      const hits = await api.vendorSearch(searchQuery.trim());
      setSearchHits(hits);
    } catch (e: any) {
      setErrorMsg(e.message);
    } finally {
      setSearching(false);
    }
  }

  async function handleFetchPreview(targetUrl?: string) {
    const u = (targetUrl ?? urlInput).trim();
    if (!u) return;
    setUrlInput(u);
    setFetching(true);
    setErrorMsg(null);
    setManualMode(false);
    try {
      const p = await api.fetchSupplierUrl(u);
      setPreview(p);
    } catch (e: any) {
      const msg = String(e?.message || 'Could not fetch vendor page');
      setPreview(null);
      setErrorMsg(msg);
      if (!/not from an approved vendor/i.test(msg)) {
        openManualEntry(u);
      }
    } finally {
      setFetching(false);
    }
  }

  const activeCategory: IngredientCategory = preview ? preview.category : manualCategory;
  const activeUnitKind: UnitKind = preview
    ? preview.unit_kind
    : manualCategory === 'yeast'
      ? 'count'
      : manualCategory === 'fermentable' || manualCategory === 'hop'
        ? 'mass_g'
        : manualMiscUnitKind;

  function toCanonicalQty(cat: IngredientCategory, uk: UnitKind): number {
    const v = parseFloat(displayQty) || 0;
    if (v <= 0) return 0;
    if (uk === 'count' || uk === 'volume_ml') return v;
    if (cat === 'hop') {
      return prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? v : ozToG(v);
    }
    return prefs.unit_system === 'metric' ? v * 1000 : lbToG(v);
  }

  function parseOptionalNumber(raw: string): number | null {
    const trimmed = raw.trim();
    if (!trimmed) return null;
    const num = Number(trimmed);
    return Number.isFinite(num) ? num : null;
  }

  async function handleSave(linkOnly = false) {
    const targetUrl = preview?.canonical_url || urlInput.trim();
    if (!targetUrl) return;
    setSaving(true);
    setErrorMsg(null);
    try {
      if (preview && !linkOnly) {
        // Reuse already-fetched preview instead of scraping the vendor page a second time
        await api.createInventory({
          name: preview.name,
          category: preview.category,
          quantity: toCanonicalQty(preview.category, preview.unit_kind),
          unit_kind: preview.unit_kind,
          manufacturer_brand: preview.manufacturer_brand,
          color_lovibond: preview.color_lovibond,
          location_text: locationText.trim(),
          vendor_id: preview.vendor_id,
          supplier_name: preview.supplier_name,
          supplier_url: preview.canonical_url,
          supplier_sku: preview.supplier_sku,
          unit_price_usd: preview.unit_price_usd,
          pack_variants: preview.pack_variants,
          datasheet_url: preview.datasheet_url,
          flavor_notes: preview.flavor_notes,
          fermentable_type: preview.fermentable_type,
          milled_state: preview.milled_state,
          potential_sg: preview.potential_sg,
          maltster: preview.maltster,
          alpha_acid_pct: preview.alpha_acid_pct,
          alpha_acid_min_pct: preview.alpha_acid_min_pct,
          alpha_acid_max_pct: preview.alpha_acid_max_pct,
          beta_acid_min_pct: preview.beta_acid_min_pct,
          beta_acid_max_pct: preview.beta_acid_max_pct,
          alpha_beta_ratio: preview.alpha_beta_ratio,
          cohumulone_pct_range: preview.cohumulone_pct_range,
          total_oils_ml_100g: preview.total_oils_ml_100g,
          similar_varieties: preview.similar_varieties,
          hop_form: preview.hop_form,
          yeast_form: preview.yeast_form,
          yeast_lab: preview.yeast_lab,
          yeast_code: preview.yeast_code,
          pack_weight_g: preview.pack_weight_g,
          attenuation_pct: preview.attenuation_pct,
          attenuation_min_pct: preview.attenuation_min_pct,
          attenuation_max_pct: preview.attenuation_max_pct,
          sedimentation: preview.sedimentation,
          alcohol_tolerance_min_abv: preview.alcohol_tolerance_min_abv,
          alcohol_tolerance_max_abv: preview.alcohol_tolerance_max_abv,
          ferm_temp_min_c: preview.ferm_temp_min_c,
          ferm_temp_max_c: preview.ferm_temp_max_c,
          rehydration_notes: preview.rehydration_notes,
        });
      } else {
        await api.createInventoryFromUrl({
          url: targetUrl,
          quantity: linkOnly ? 0 : toCanonicalQty(activeCategory, activeUnitKind),
          location_text: linkOnly ? '' : locationText.trim(),
        });
      }
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onClose();
    } catch (e: any) {
      const msg = String(e?.message || 'Failed to add ingredient');
      setErrorMsg(msg);
      if (linkOnly && !/not from an approved vendor/i.test(msg)) {
        openManualEntry(targetUrl);
      }
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveManual() {
    const targetUrl = urlInput.trim();
    const cleanedName = manualName.trim();
    if (!targetUrl) {
      setErrorMsg('Please paste a product URL from an approved vendor.');
      return;
    }
    if (!cleanedName) {
      setErrorMsg('Please enter an ingredient name.');
      return;
    }
    setSaving(true);
    setErrorMsg(null);
    try {
      const uk = activeUnitKind;
      const brand = manualBrand.trim();
      const payload: Record<string, any> = {
        name: cleanedName,
        category: manualCategory,
        quantity: toCanonicalQty(manualCategory, uk),
        unit_kind: uk,
        manufacturer_brand: brand,
        location_text: locationText.trim(),
        supplier_url: targetUrl,
        notes: manualNotes.trim(),
      };

      if (manualCategory === 'fermentable') {
        payload.color_lovibond = parseOptionalNumber(manualColorLov);
        payload.potential_sg = parseOptionalNumber(manualPotentialSg);
        payload.fermentable_type = manualFermentableType || 'base_malt';
        payload.maltster = brand || null;
        payload.milled_state = 'unmilled';
      } else if (manualCategory === 'hop') {
        payload.alpha_acid_pct = parseOptionalNumber(manualAlphaAcid);
        payload.hop_form = manualHopForm || 'pellet';
      } else if (manualCategory === 'yeast') {
        payload.attenuation_pct = parseOptionalNumber(manualAttenuation);
        payload.yeast_form = manualYeastForm || 'dry';
        payload.yeast_lab = brand || null;
        payload.yeast_code = manualYeastCode.trim() || null;
      }

      await api.createInventory(payload);
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onClose();
    } catch (e: any) {
      setErrorMsg(e.message);
    } finally {
      setSaving(false);
    }
  }

  const qtyUnitLabel =
    activeUnitKind === 'count'
      ? activeCategory === 'yeast'
        ? 'pkg'
        : 'units'
      : activeUnitKind === 'volume_ml'
        ? 'mL'
        : activeCategory === 'hop'
          ? prefs.unit_system === 'metric' || prefs.hop_unit === 'g'
            ? 'grams'
            : 'oz'
          : prefs.unit_system === 'metric'
            ? 'kg'
            : 'lb';

  return (
    <div className="fixed inset-0 z-50 bg-stout-veil/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-malt-900 border border-malt-700 w-full sm:max-w-2xl max-h-[92vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
        <div className="px-5 py-4 border-b border-malt-800 flex items-center justify-between">
          <div>
            <h2 className="font-bold text-lg">Add Ingredient from Vendor Website</h2>
            <p className="text-xs text-malt-400">Approved vendors only ({vendorListLabel})</p>
          </div>
          <button onClick={onClose} className="p-2 text-malt-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4 text-sm">
          {errorMsg && <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs">{errorMsg}</div>}

          {/* Paste Vendor URL */}
          <div className="space-y-2">
            <label className="block text-xs font-semibold text-amber-300">
              1. Paste Product Link (auto-preview or enter details manually)
            </label>
            <div className="flex flex-wrap sm:flex-nowrap gap-2">
              <input
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="Paste a product URL from any approved vendor…"
                className="flex-1 min-w-0 px-3 py-2.5 bg-malt-950 border border-malt-800 rounded-xl text-xs"
              />
              <button
                type="button"
                onClick={() => handleFetchPreview()}
                disabled={fetching || !urlInput.trim()}
                className="px-3.5 py-2.5 rounded-xl bg-malt-800 hover:bg-malt-700 disabled:opacity-50 font-semibold text-xs shrink-0"
              >
                {fetching ? 'Loading…' : 'Preview'}
              </button>
              <button
                type="button"
                onClick={() => {
                  setErrorMsg(null);
                  openManualEntry();
                }}
                disabled={!urlInput.trim()}
                className={`px-3.5 py-2.5 rounded-xl disabled:opacity-50 font-semibold text-xs shrink-0 border ${
                  manualMode
                    ? 'bg-amber-500/20 text-amber-300 border-amber-500/50'
                    : 'bg-malt-950 hover:bg-malt-800 text-malt-200 border-malt-700'
                }`}
              >
                Manual Entry
              </button>
            </div>
          </div>

          {/* Or Search Approved Vendors Live */}
          {!manualMode && (
            <div className="bg-malt-950/60 border border-malt-800 rounded-xl p-3.5 space-y-2.5">
              <div className="text-xs font-semibold text-malt-300 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-amber-400" /> Or Search Approved Vendors (in priority order)
              </div>
              <div className="flex gap-2">
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleVendorSearch()}
                  placeholder="e.g. Briess 2-row, Hallertau Mittelfruh, SafAle US-05…"
                  className="flex-1 px-3 py-2 bg-malt-900 border border-malt-800 rounded-lg text-xs"
                />
                <button
                  type="button"
                  onClick={handleVendorSearch}
                  disabled={searching || searchQuery.trim().length < 2}
                  className="px-3.5 py-2 rounded-lg bg-malt-800 hover:bg-malt-700 text-xs font-semibold"
                >
                  {searching ? 'Searching…' : 'Search'}
                </button>
              </div>
              {searchHits.length > 0 && (
                <div className="space-y-1.5 max-h-44 overflow-y-auto">
                  {searchHits.map((h, i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => handleFetchPreview(h.url)}
                      className="w-full text-left px-3 py-2 rounded-lg bg-malt-900 hover:bg-malt-800 border border-malt-800 flex items-center justify-between gap-2 text-xs"
                    >
                      <div className="min-w-0">
                        <span className="font-semibold text-amber-300 mr-2">[{h.vendor_name}]</span>
                        <span className="text-malt-100">{h.title}</span>
                      </div>
                      {h.price_usd != null && <span className="font-mono text-malt-400 shrink-0">${h.price_usd.toFixed(2)}</span>}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Manual Entry Fallback Form */}
          {manualMode && !preview && (
            <div className="bg-malt-950 border border-amber-500/40 rounded-xl p-4 space-y-3.5">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-semibold text-amber-300">Manual Ingredient Details</div>
                  <p className="text-[11px] text-malt-400">
                    Saved with your approved vendor link — useful whenever a storefront blocks automated fetching.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setManualMode(false)}
                  className="text-xs text-malt-400 hover:text-malt-200 underline shrink-0"
                >
                  Back to Search
                </button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="sm:col-span-2">
                  <label className="block text-xs text-malt-300 mb-1">Ingredient Name *</label>
                  <input
                    value={manualName}
                    onChange={(e) => setManualName(e.target.value)}
                    placeholder="e.g. Peated Malt - Simpsons Malt"
                    className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs text-malt-300 mb-1">Category *</label>
                  <select
                    value={manualCategory}
                    onChange={(e) => setManualCategory(e.target.value as IngredientCategory)}
                    className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                  >
                    <option value="fermentable">Fermentable</option>
                    <option value="hop">Hop</option>
                    <option value="yeast">Yeast</option>
                    <option value="misc">Misc</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs text-malt-300 mb-1">
                    {manualCategory === 'fermentable'
                      ? 'Maltster / Brand'
                      : manualCategory === 'yeast'
                        ? 'Yeast Lab / Brand'
                        : 'Brand'}{' '}
                    <span className="text-malt-500">(optional)</span>
                  </label>
                  <input
                    value={manualBrand}
                    onChange={(e) => setManualBrand(e.target.value)}
                    placeholder={
                      manualCategory === 'fermentable'
                        ? 'e.g. Simpsons Malt, Briess'
                        : manualCategory === 'yeast'
                          ? 'e.g. Fermentis, White Labs'
                          : 'e.g. Artisan Hops'
                    }
                    className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                  />
                </div>

                {manualCategory === 'fermentable' && (
                  <>
                    <div>
                      <label className="block text-xs text-malt-300 mb-1">
                        Color (°L) <span className="text-malt-500">(optional)</span>
                      </label>
                      <input
                        type="number"
                        step="any"
                        min="0"
                        value={manualColorLov}
                        onChange={(e) => setManualColorLov(e.target.value)}
                        placeholder="e.g. 1.5"
                        className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl font-mono text-sm"
                      />
                    </div>
                    <div>
                      <label className="block text-xs text-malt-300 mb-1">
                        Potential SG <span className="text-malt-500">(optional)</span>
                      </label>
                      <input
                        type="number"
                        step="0.001"
                        min="1"
                        max="1.1"
                        value={manualPotentialSg}
                        onChange={(e) => setManualPotentialSg(e.target.value)}
                        placeholder="1.036"
                        className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl font-mono text-sm"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block text-xs text-malt-300 mb-1">Fermentable Type</label>
                      <select
                        value={manualFermentableType}
                        onChange={(e) => setManualFermentableType(e.target.value)}
                        className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                      >
                        <option value="base_malt">Base Malt</option>
                        <option value="crystal_caramel">Crystal / Caramel</option>
                        <option value="roasted">Roasted</option>
                        <option value="adjunct">Adjunct</option>
                        <option value="sugar">Sugar</option>
                        <option value="dry_extract">Dry Extract (DME)</option>
                        <option value="liquid_extract">Liquid Extract (LME)</option>
                      </select>
                    </div>
                  </>
                )}

                {manualCategory === 'hop' && (
                  <>
                    <div>
                      <label className="block text-xs text-malt-300 mb-1">
                        Alpha Acid (%) <span className="text-malt-500">(optional)</span>
                      </label>
                      <input
                        type="number"
                        step="any"
                        min="0"
                        value={manualAlphaAcid}
                        onChange={(e) => setManualAlphaAcid(e.target.value)}
                        placeholder="e.g. 5.5"
                        className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl font-mono text-sm"
                      />
                    </div>
                    <div>
                      <label className="block text-xs text-malt-300 mb-1">Hop Form</label>
                      <select
                        value={manualHopForm}
                        onChange={(e) => setManualHopForm(e.target.value)}
                        className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                      >
                        <option value="pellet">Pellet</option>
                        <option value="whole">Whole Leaf</option>
                        <option value="cryo">Cryo</option>
                      </select>
                    </div>
                  </>
                )}

                {manualCategory === 'yeast' && (
                  <>
                    <div>
                      <label className="block text-xs text-malt-300 mb-1">
                        Attenuation (%) <span className="text-malt-500">(optional)</span>
                      </label>
                      <input
                        type="number"
                        step="any"
                        min="0"
                        max="100"
                        value={manualAttenuation}
                        onChange={(e) => setManualAttenuation(e.target.value)}
                        placeholder="e.g. 78"
                        className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl font-mono text-sm"
                      />
                    </div>
                    <div>
                      <label className="block text-xs text-malt-300 mb-1">Yeast Form</label>
                      <select
                        value={manualYeastForm}
                        onChange={(e) => setManualYeastForm(e.target.value)}
                        className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                      >
                        <option value="dry">Dry</option>
                        <option value="liquid">Liquid</option>
                      </select>
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block text-xs text-malt-300 mb-1">
                        Strain Code <span className="text-malt-500">(optional)</span>
                      </label>
                      <input
                        value={manualYeastCode}
                        onChange={(e) => setManualYeastCode(e.target.value)}
                        placeholder="e.g. US-05, WLP001"
                        className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                      />
                    </div>
                  </>
                )}

                {manualCategory === 'misc' && (
                  <div className="sm:col-span-2">
                    <label className="block text-xs text-malt-300 mb-1">Unit Type</label>
                    <select
                      value={manualMiscUnitKind}
                      onChange={(e) => setManualMiscUnitKind(e.target.value as UnitKind)}
                      className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                    >
                      <option value="mass_g">Weight ({prefs.unit_system === 'metric' ? 'kg / g' : 'lb / oz'})</option>
                      <option value="volume_ml">Volume (mL)</option>
                      <option value="count">Count (units)</option>
                    </select>
                  </div>
                )}

                <div>
                  <label className="block text-xs text-malt-300 mb-1">
                    Quantity on Hand ({qtyUnitLabel}) <span className="text-malt-500">(optional)</span>
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    value={displayQty}
                    onChange={(e) => setDisplayQty(e.target.value)}
                    className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl font-mono text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs text-malt-300 mb-1">
                    Storage Location <span className="text-malt-500">(optional)</span>
                  </label>
                  <input
                    value={locationText}
                    onChange={(e) => setLocationText(e.target.value)}
                    placeholder="e.g. Grain Bin #1, Freezer Top Shelf"
                    className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                  />
                </div>

                <div className="sm:col-span-2">
                  <label className="block text-xs text-malt-300 mb-1">
                    Notes <span className="text-malt-500">(optional)</span>
                  </label>
                  <input
                    value={manualNotes}
                    onChange={(e) => setManualNotes(e.target.value)}
                    placeholder="Optional flavor notes or specs"
                    className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                  />
                </div>
              </div>
            </div>
          )}

          {/* Read-Only Website Characteristics Preview */}
          {preview && (
            <div className="bg-malt-950 border border-amber-500/40 rounded-xl p-4 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[11px] text-amber-300 font-semibold flex items-center gap-1">
                    <Lock className="w-3 h-3" /> Authoritative Website Characteristics ({preview.supplier_name})
                  </div>
                  <div className="font-bold text-base mt-0.5">{preview.name}</div>
                  <div className="text-xs text-malt-400 capitalize">
                    {preview.category} {preview.manufacturer_brand ? `· ${preview.manufacturer_brand}` : ''}{' '}
                    {preview.supplier_sku ? `· SKU ${preview.supplier_sku}` : ''}
                  </div>
                </div>
                {preview.unit_price_usd != null && (
                  <span className="font-mono text-sm text-emerald-300">${preview.unit_price_usd.toFixed(2)}</span>
                )}
              </div>

              <div className="flex flex-wrap gap-2 text-xs font-mono">
                {preview.color_lovibond != null && (
                  <span className="px-2 py-1 rounded bg-amber-500/15 text-amber-300">Color: {formatLovibond(preview.color_lovibond, prefs)}</span>
                )}
                {preview.potential_sg != null && (
                  <span className="px-2 py-1 rounded bg-malt-800 text-malt-200">Potential: {preview.potential_sg}</span>
                )}
                {preview.alpha_acid_min_pct != null && (
                  <span className="px-2 py-1 rounded bg-emerald-500/15 text-emerald-300">
                    AA: {preview.alpha_acid_min_pct}–{preview.alpha_acid_max_pct}%
                  </span>
                )}
                {preview.beta_acid_min_pct != null && (
                  <span className="px-2 py-1 rounded bg-malt-800 text-malt-200">
                    Beta: {preview.beta_acid_min_pct}–{preview.beta_acid_max_pct}%
                  </span>
                )}
                {preview.attenuation_min_pct != null && (
                  <span className="px-2 py-1 rounded bg-sky-500/15 text-sky-300">
                    Attenuation: {preview.attenuation_min_pct}–{preview.attenuation_max_pct}%
                  </span>
                )}
                {preview.alcohol_tolerance_max_abv != null && (
                  <span className="px-2 py-1 rounded bg-purple-500/15 text-purple-300">
                    ABV Tol: {preview.alcohol_tolerance_min_abv ?? ''}–{preview.alcohol_tolerance_max_abv}%
                  </span>
                )}
                {preview.sedimentation && (
                  <span className="px-2 py-1 rounded bg-malt-800 text-malt-200 capitalize">Sed: {preview.sedimentation}</span>
                )}
              </div>

              {preview.similar_varieties.length > 0 && (
                <div className="text-xs text-malt-400">
                  <strong>Similar Varieties:</strong> {preview.similar_varieties.join(', ')}
                </div>
              )}

              {/* User-Editable Fields (Optional) */}
              <div className="pt-3 border-t border-malt-800 grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-malt-300 mb-1">
                    Quantity on Hand ({qtyUnitLabel}) <span className="text-malt-500">(optional)</span>
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    value={displayQty}
                    onChange={(e) => setDisplayQty(e.target.value)}
                    className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl font-mono text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs text-malt-300 mb-1">
                    Storage Location <span className="text-malt-500">(freeform text, optional)</span>
                  </label>
                  <input
                    value={locationText}
                    onChange={(e) => setLocationText(e.target.value)}
                    placeholder="e.g. Grain Bin #1, Freezer Top Shelf"
                    className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-xl text-sm"
                  />
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="px-5 py-3.5 border-t border-malt-800 flex flex-wrap items-center justify-end gap-2">
          <button onClick={onClose} className="px-4 py-2.5 rounded-xl text-sm text-malt-300 hover:bg-malt-800">Cancel</button>
          {urlInput.trim() && !preview && !manualMode && (
            <button
              onClick={() => handleSave(true)}
              disabled={saving}
              className="px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-malt-950 font-semibold text-sm"
            >
              {saving ? 'Adding…' : 'Add Link Only (Qty 0)'}
            </button>
          )}
          {manualMode && !preview && (
            <button
              onClick={handleSaveManual}
              disabled={saving || !urlInput.trim() || !manualName.trim()}
              className="px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-malt-950 font-semibold text-sm"
            >
              {saving ? 'Saving…' : 'Save Manual Entry'}
            </button>
          )}
          {preview && (
            <button
              onClick={() => handleSave(false)}
              disabled={saving}
              className="px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-malt-950 font-semibold text-sm"
            >
              {saving ? 'Saving…' : 'Save to Inventory'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

function EditUserFieldsModal({
  item,
  prefs,
  onClose,
}: {
  item: InventoryItem;
  prefs: UnitPrefs;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const initialDisplayQty = (() => {
    if (item.unit_kind === 'count') return String(item.quantity);
    if (item.category === 'hop') {
      return prefs.unit_system === 'metric' || prefs.hop_unit === 'g'
        ? String(item.quantity)
        : gToOz(item.quantity).toFixed(2);
    }
    return prefs.unit_system === 'metric' ? (item.quantity / 1000).toFixed(2) : gToLb(item.quantity).toFixed(2);
  })();

  const [editName, setEditName] = useState(item.name);
  const [editCategory, setEditCategory] = useState<IngredientCategory>(item.category);
  const [displayQty, setDisplayQty] = useState(initialDisplayQty);
  const [locationText, setLocationText] = useState(item.location_text || '');
  const [notes, setNotes] = useState(item.notes || '');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [refreshMsg, setRefreshMsg] = useState<string | null>(null);

  function unitKindForCategory(cat: IngredientCategory): InventoryItem['unit_kind'] {
    if (cat === item.category) return item.unit_kind;
    if (cat === 'yeast') return 'count';
    if (cat === 'fermentable' || cat === 'hop') return 'mass_g';
    return item.unit_kind;
  }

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
    const prevUk = effectiveUnitKind;
    const nextUk = unitKindForCategory(nextCat);
    if (prevUk === 'mass_g' && nextUk === 'mass_g') {
      const grams = canonicalFromDisplay(displayQty, editCategory, prevUk);
      setDisplayQty(displayFromCanonical(grams, nextCat, nextUk));
    }
    setEditCategory(nextCat);
  }

  function toCanonicalQty(): number {
    return canonicalFromDisplay(displayQty, editCategory, effectiveUnitKind);
  }

  const saveMut = useMutation({
    mutationFn: () =>
      api.patchInventoryUserFields(item.id, {
        name: editName.trim(),
        category: editCategory,
        quantity: toCanonicalQty(),
        location_text: locationText,
        notes,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['inventory-item', item.id] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['recipe'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onClose();
    },
    onError: (e: any) => setErrorMsg(e.message),
  });

  const refreshMut = useMutation({
    mutationFn: () => api.refreshInventoryFromVendor(item.id),
    onSuccess: (refreshed) => {
      setEditName(refreshed.name);
      setEditCategory(refreshed.category);
      setRefreshMsg('Refreshed ingredient name & characteristics from vendor website.');
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['inventory-item', item.id] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
    },
    onError: (e: any) => setErrorMsg(e.message),
  });

  return (
    <div className="fixed inset-0 z-50 bg-stout-veil/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-malt-900 border border-malt-700 w-full sm:max-w-lg rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
        <div className="px-5 py-4 border-b border-malt-800 flex items-center justify-between">
          <div>
            <h2 className="font-bold text-lg">Edit Stock & Storage Location</h2>
            <p className="text-xs text-malt-400">Website specs &amp; link are locked to {item.supplier_name}</p>
          </div>
          <button onClick={onClose} className="p-2 text-malt-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>

        <div className="p-5 space-y-4 text-sm">
          {errorMsg && <div className="p-3 rounded-xl bg-rose-500/15 text-rose-300 text-xs">{errorMsg}</div>}
          {refreshMsg && <div className="p-3 rounded-xl bg-emerald-500/15 text-emerald-300 text-xs">{refreshMsg}</div>}

          {/* Website Specs Card (Lovibond & Vendor Link locked; Ingredient Name & Type editable) */}
          <div className="bg-malt-950 border border-malt-800 rounded-xl p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <div className="text-[11px] text-malt-400 flex items-center gap-1">
                <Lock className="w-3 h-3" /> Website Specs &amp; Link (Locked)
              </div>
              <button
                type="button"
                onClick={() => refreshMut.mutate()}
                disabled={refreshMut.isPending}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-malt-800 hover:bg-malt-700 text-xs text-amber-300 shrink-0"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${refreshMut.isPending ? 'animate-spin' : ''}`} />
                Refresh
              </button>
            </div>
            <div className="flex flex-wrap gap-2 text-xs font-mono text-malt-300">
              {item.color_lovibond != null && <span>{formatLovibond(item.color_lovibond, prefs)}</span>}
              {item.alpha_acid_pct != null && <span>{item.alpha_acid_pct}% AA</span>}
              {item.attenuation_pct != null && <span>{item.attenuation_pct}% Att</span>}
              {item.supplier_url && (
                <a href={item.supplier_url} target="_blank" rel="noreferrer" className="text-amber-400 hover:underline inline-flex items-center gap-1">
                  {item.supplier_name} <ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
          </div>

          {/* Editable Ingredient Name */}
          <div>
            <label className="block text-xs text-malt-300 mb-1">Ingredient Name</label>
            <input
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
              placeholder="Ingredient name"
              className="w-full px-3 py-2.5 bg-malt-950 border border-malt-700 rounded-xl text-sm"
            />
          </div>

          {/* Editable Ingredient Type */}
          <div>
            <label className="block text-xs text-malt-300 mb-1">Ingredient Type</label>
            <select
              value={editCategory}
              onChange={(e) => handleCategoryChange(e.target.value as IngredientCategory)}
              className="w-full px-3 py-2.5 bg-malt-950 border border-malt-700 rounded-xl text-sm"
            >
              <option value="fermentable">Fermentables</option>
              <option value="hop">Hops</option>
              <option value="yeast">Yeast</option>
              <option value="misc">Misc</option>
            </select>
          </div>

          {/* Editable User Fields */}
          <div>
            <label className="block text-xs text-malt-300 mb-1">Quantity on Hand ({qtyUnitLabel})</label>
            <input
              type="number"
              step="any"
              min="0"
              value={displayQty}
              onChange={(e) => setDisplayQty(e.target.value)}
              className="w-full px-3 py-2.5 bg-malt-950 border border-malt-700 rounded-xl font-mono text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-malt-300 mb-1">Storage Location (freeform string)</label>
            <input
              value={locationText}
              onChange={(e) => setLocationText(e.target.value)}
              placeholder="e.g. Garage Grain Bin #2, Chest Freezer Drawer A"
              className="w-full px-3 py-2.5 bg-malt-950 border border-malt-700 rounded-xl text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-malt-300 mb-1">Notes</label>
            <textarea
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full px-3 py-2 bg-malt-950 border border-malt-800 rounded-xl text-xs"
            />
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-malt-800 flex justify-end gap-2">
          <button onClick={onClose} className="px-4 py-2.5 rounded-xl text-sm text-malt-300 hover:bg-malt-800">Cancel</button>
          <button
            onClick={() => saveMut.mutate()}
            disabled={saveMut.isPending || !editName.trim()}
            className="px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-malt-950 font-semibold text-sm"
          >
            {saveMut.isPending ? 'Saving…' : 'Save Changes'}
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
    <div className="fixed inset-0 z-50 bg-stout-veil/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-malt-900 border border-malt-700 w-full sm:max-w-lg max-h-[85vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
        <div className="px-5 py-4 border-b border-malt-800 flex items-center justify-between">
          <div>
            <h2 className="font-bold">Stock Ledger</h2>
            <p className="text-xs text-malt-400">{item.name}</p>
          </div>
          <button onClick={onClose} className="p-2 text-malt-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>
        <div className="p-4 overflow-y-auto space-y-2">
          {txs.length === 0 ? (
            <div className="text-xs text-malt-400 py-6 text-center">No stock movements recorded yet (Link-only item with Qty 0).</div>
          ) : (
            txs.map((t) => (
              <div key={t.id} className="bg-malt-950 border border-malt-800 rounded-xl p-3 flex items-center justify-between text-xs">
                <div>
                  <div className="font-semibold capitalize">{t.transaction_type.replace(/_/g, ' ')}</div>
                  <div className="text-malt-400">{t.notes} · {new Date(t.created_at).toLocaleString()}</div>
                </div>
                <div className="text-right font-mono">
                  <div className={t.delta_quantity >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                    {t.delta_quantity >= 0 ? '+' : ''}{formatQuantity(Math.abs(t.delta_quantity), item.unit_kind, item.category, prefs)}
                  </div>
                  <div className="text-malt-500">Bal: {formatQuantity(t.balance_after, item.unit_kind, item.category, prefs)}</div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
