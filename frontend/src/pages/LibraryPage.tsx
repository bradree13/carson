import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import {
  CheckCircle2,
  CloudDownload,
  ExternalLink,
  FileText,
  FileUp,
  Globe,
  Link2,
  Loader2,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import {
  api,
  ImportPreviewItem,
  IngredientCategory,
  IngredientMappingChoice,
  InventoryItem,
  LibraryRecipe,
  RecipeConversionPreview,
  RecipeYeast,
  VendorSearchHit,
} from '../api/client';
import { RecipeDetailContent } from '../components/RecipeDetailContent';
import { SrmSwatch } from '../components/SrmSwatch';
import { DEFAULT_UNITS, formatLovibond, formatVolume, UnitPrefs } from '../lib/units';

export function LibraryPage() {
  const qc = useQueryClient();
  const [q, setQ] = useState('');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [selected, setSelected] = useState<LibraryRecipe | null>(null);
  const [convertingRecipe, setConvertingRecipe] = useState<LibraryRecipe | null>(null);
  const [showImport, setShowImport] = useState(false);

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: items = [], isLoading } = useQuery({
    queryKey: ['library', q, sourceFilter],
    queryFn: () => api.listLibrary({ q, source_type: sourceFilter }),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => api.deleteLibraryRecipe(id),
    onSuccess: () => {
      setSelected(null);
      qc.invalidateQueries({ queryKey: ['library'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Recipe Library</h1>
          <p className="text-sm text-malt-400">
            Reference recipes (text ingredient descriptions) — Antigravity converts ingredients to your vendor Inventory when selected
          </p>
        </div>
        <button
          onClick={() => setShowImport(true)}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-malt-950 font-semibold text-sm min-h-11"
        >
          <Plus className="w-4 h-4" />
          Import Recipes
        </button>
      </div>

      {/* Search & Source Filter */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-malt-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by recipe name, author, style, or ingredient…"
            className="w-full pl-10 pr-4 py-2.5 bg-malt-900 border border-malt-800 rounded-xl text-sm focus:outline-none focus:border-amber-500"
          />
        </div>
        <div className="flex gap-1.5 overflow-x-auto pb-1">
          {['all', 'brewfather', 'aha', 'morebeer', 'beerxml', 'beerjson'].map((src) => (
            <button
              key={src}
              onClick={() => setSourceFilter(src)}
              className={`px-3.5 py-2 rounded-xl text-xs font-semibold uppercase tracking-wide shrink-0 ${
                sourceFilter === src
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                  : 'bg-malt-900 text-malt-400 border border-malt-800 hover:text-malt-200'
              }`}
            >
              {src}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <div className="text-malt-400 py-12 text-center">Loading recipe library…</div>
      ) : items.length === 0 ? (
        <div className="bg-malt-900 border border-dashed border-malt-700 rounded-2xl p-10 text-center space-y-3">
          <p className="text-malt-300 font-medium">Your Recipe Library is empty.</p>
          <p className="text-sm text-malt-400 max-w-md mx-auto">
            Sync your Brewfather recipes, paste an AHA or MoreBeer recipe kit PDF URL, or upload BeerXML / Brewfather JSON / MoreBeer PDF files.
          </p>
          <button
            onClick={() => setShowImport(true)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 text-malt-950 font-semibold text-sm"
          >
            <Plus className="w-4 h-4" /> Import Your First Recipe
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
          {items.map((item) => (
            <div
              key={item.id}
              onClick={() => setSelected(item)}
              className="bg-malt-900 border border-malt-800 hover:border-amber-500/40 rounded-2xl p-4 cursor-pointer transition-colors flex flex-col justify-between"
            >
              <div>
                <div className="flex items-start gap-3">
                  <SrmSwatch srm={item.color_srm} />
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold text-malt-100 truncate">{item.name}</div>
                    <div className="text-xs text-malt-400 truncate flex items-center gap-1.5">
                      {item.recipe_spec.bjcp_style?.code && (
                        <span className="text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 shrink-0">
                          {item.recipe_spec.bjcp_style.code}
                        </span>
                      )}
                      <span className="truncate">
                        {item.recipe_spec.bjcp_style?.name || item.style_name || 'Unstyled'}
                        {item.author ? ` · ${item.author}` : ''}
                      </span>
                    </div>
                  </div>
                  <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded-md bg-malt-800 text-malt-300 shrink-0">
                    {item.source_type}
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-4 gap-1.5 text-center bg-malt-950/70 rounded-xl p-2 font-mono text-xs">
                  <div><div className="text-[10px] text-malt-500">OG</div><div>{item.og?.toFixed(3) ?? '—'}</div></div>
                  <div><div className="text-[10px] text-malt-500">ABV</div><div>{item.abv_pct != null ? `${item.abv_pct.toFixed(1)}%` : '—'}</div></div>
                  <div><div className="text-[10px] text-malt-500">IBU</div><div>{item.ibu?.toFixed(0) ?? '—'}</div></div>
                  <div><div className="text-[10px] text-malt-500">SRM</div><div>{item.color_srm?.toFixed(0) ?? '—'}</div></div>
                </div>
              </div>

              <div className="mt-3 pt-3 border-t border-malt-800/80 flex items-center justify-between gap-2">
                {item.in_my_recipes ? (
                  <span className="inline-flex items-center gap-1 text-xs text-emerald-400 font-medium">
                    <CheckCircle2 className="w-3.5 h-3.5" /> In My Recipes
                  </span>
                ) : (
                  <span className="text-xs text-malt-500">{formatVolume(item.batch_size_ml, prefs)}</span>
                )}
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    setConvertingRecipe(item);
                  }}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 text-xs font-semibold"
                >
                  <Sparkles className="w-3.5 h-3.5" /> Select to Brew
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Detail Modal */}
      {selected && (() => {
        const bjcp = selected.recipe_spec.bjcp_style;
        return (
        <div className="fixed inset-0 z-50 bg-stout-veil/70 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="bg-malt-900 border border-malt-700 w-full sm:max-w-3xl max-h-[90vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
            <div className="px-5 py-4 border-b border-malt-800 flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <SrmSwatch srm={selected.color_srm} size="lg" />
                <div className="min-w-0">
                  <h2 className="font-bold text-lg truncate">{selected.name}</h2>
                  <p className="text-xs text-malt-400 truncate">
                    {bjcp?.code ? `${bjcp.code} · ` : ''}{bjcp?.name || selected.style_name || 'No style'} · {selected.author || 'Unknown'} · {formatVolume(selected.batch_size_ml, prefs)}
                  </p>
                </div>
              </div>
              <button onClick={() => setSelected(null)} className="p-2 text-malt-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-5 overflow-y-auto">
              <RecipeDetailContent
                recipe_spec={selected.recipe_spec}
                style_name={selected.style_name}
                style_category={selected.style_category}
                og={selected.og}
                fg={selected.fg}
                abv_pct={selected.abv_pct}
                ibu={selected.ibu}
                color_srm={selected.color_srm}
                source_url={selected.source_url}
                notes={selected.notes}
                prefs={prefs}
              />
            </div>

            <div className="px-5 py-3.5 border-t border-malt-800 flex items-center justify-between gap-3">
              <button
                onClick={() => deleteMut.mutate(selected.id)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-rose-400 hover:bg-rose-500/10 text-sm"
              >
                <Trash2 className="w-4 h-4" /> Remove
              </button>
              <button
                onClick={() => {
                  const rec = selected;
                  setSelected(null);
                  setConvertingRecipe(rec);
                }}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-malt-950 font-semibold text-sm"
              >
                <Sparkles className="w-4 h-4" /> Convert & Select to Brew →
              </button>
            </div>
          </div>
        </div>
        );
      })()}

      {convertingRecipe && (
        <AntigravityConvertModal
          recipe={convertingRecipe}
          prefs={prefs}
          onClose={() => setConvertingRecipe(null)}
        />
      )}

      {showImport && <ImportRecipeModal onClose={() => setShowImport(false)} />}
    </div>
  );
}

function buildBrowserSearchUrl(vendor: { website_url?: string; search_url_template?: string } | undefined, query: string): string | null {
  if (!vendor) return null;
  const encoded = encodeURIComponent(query.trim());
  const tmpl = (vendor.search_url_template || '').trim();
  if (tmpl && tmpl.includes('{query}')) {
    return tmpl.replace('{query}', encoded);
  }
  const base = (vendor.website_url || '').trim().replace(/\/+$/, '');
  return base ? `${base}/search?q=${encoded}` : null;
}

function AntigravityConvertModal({ recipe, prefs, onClose }: { recipe: LibraryRecipe; prefs: UnitPrefs; onClose: () => void }) {
  const qc = useQueryClient();
  const navigate = useNavigate();

  const { data: inventory = [] } = useQuery({
    queryKey: ['inventory', 'all', ''],
    queryFn: () => api.listInventory({ category: 'all' }),
  });
  const { data: vendors = [] } = useQuery({
    queryKey: ['vendors'],
    queryFn: api.listVendors,
  });
  const primaryVendor = vendors[0];

  const [preview, setPreview] = useState<RecipeConversionPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [selectedMap, setSelectedMap] = useState<Record<string, string | null>>({});
  const [addingKey, setAddingKey] = useState<string | null>(null);
  const [customUrlByKey, setCustomUrlByKey] = useState<Record<string, string>>({});
  const [searchingKey, setSearchingKey] = useState<string | null>(null);
  const [onDemandHitsByKey, setOnDemandHitsByKey] = useState<Record<string, VendorSearchHit[]>>({});
  const [searchedKeys, setSearchedKeys] = useState<Record<string, boolean>>({});
  const [manualFallbackUrlByKey, setManualFallbackUrlByKey] = useState<Record<string, string>>({});
  const [promoting, setPromoting] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setErrorMsg(null);
    api
      .convertLibraryRecipePreview(recipe.id, { skipVendorSearch: true })
      .then((res) => {
        if (!active) return;
        setPreview(res);
        const init: Record<string, string | null> = {};
        for (const it of res.items) {
          const k = `${it.category}:${it.index}`;
          init[k] = it.matched_inventory_id ?? it.recommended_inventory_id ?? null;
        }
        setSelectedMap(init);
      })
      .catch((e) => {
        if (active) setErrorMsg(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [recipe.id]);

  async function handleSearchVendorsForItem(key: string, recipeName: string, category: IngredientCategory) {
    setSearchingKey(key);
    setErrorMsg(null);
    try {
      const hits = await api.vendorSearch(recipeName, category);
      setOnDemandHitsByKey((prev) => ({ ...prev, [key]: hits }));
      setSearchedKeys((prev) => ({ ...prev, [key]: true }));
    } catch (e: any) {
      setErrorMsg(e.message);
    } finally {
      setSearchingKey(null);
    }
  }

  async function handleAddVendorLinkAndMap(key: string, url: string) {
    setAddingKey(key);
    setErrorMsg(null);
    setManualFallbackUrlByKey((prev) => {
      const next = { ...prev };
      delete next[key];
      return next;
    });
    try {
      // Link-only inventory creation: Qty 0, blank storage location!
      const created: InventoryItem = await api.createInventoryFromUrl({
        url,
        quantity: 0,
        location_text: '',
      });
      await qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      setSelectedMap((prev) => ({ ...prev, [key]: created.id }));
    } catch (e: any) {
      const msg = String(e?.message || 'Could not add vendor link');
      setErrorMsg(msg);
      if (!/not from an approved vendor/i.test(msg)) {
        setManualFallbackUrlByKey((prev) => ({ ...prev, [key]: url }));
      }
    } finally {
      setAddingKey(null);
    }
  }

  async function handleAddManualLinkAndMap(
    key: string,
    url: string,
    item: RecipeConversionPreview['items'][number],
  ) {
    setAddingKey(key);
    setErrorMsg(null);
    try {
      const unitKind = item.category === 'yeast' ? 'count' : 'mass_g';
      const created: InventoryItem = await api.createInventory({
        name: item.recipe_name,
        category: item.category,
        quantity: 0,
        unit_kind: unitKind,
        location_text: '',
        supplier_url: url,
        ...(item.category === 'fermentable'
          ? {
              color_lovibond: item.recipe_color_lovibond ?? null,
              potential_sg: 1.036,
              fermentable_type: 'base_malt',
              milled_state: 'unmilled',
            }
          : {}),
      });
      await qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      setSelectedMap((prev) => ({ ...prev, [key]: created.id }));
      setManualFallbackUrlByKey((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
    } catch (e: any) {
      setErrorMsg(e.message);
    } finally {
      setAddingKey(null);
    }
  }

  async function handlePromote() {
    if (!preview) return;
    setPromoting(true);
    setErrorMsg(null);
    try {
      const mappings: IngredientMappingChoice[] = preview.items.map((it) => ({
        category: it.category,
        index: it.index,
        inventory_item_id: selectedMap[`${it.category}:${it.index}`] ?? null,
      }));
      const created = await api.promoteLibraryRecipe(recipe.id, { mappings });
      qc.invalidateQueries({ queryKey: ['library'] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onClose();
      navigate(`/recipes/${created.id}`);
    } catch (e: any) {
      setErrorMsg(e.message);
    } finally {
      setPromoting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-stout-veil/80 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-malt-900 border border-malt-700 w-full sm:max-w-3xl max-h-[92vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
        <div className="px-5 py-4 border-b border-malt-800 flex items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Sparkles className="w-5 h-5 text-amber-400" />
              <h2 className="font-bold text-lg">Antigravity Ingredient Conversion</h2>
            </div>
            <p className="text-xs text-malt-400">
              Converting <strong>{recipe.name}</strong> into your vendor-backed Inventory
            </p>
          </div>
          <button onClick={onClose} className="p-2 text-malt-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4 text-sm">
          {errorMsg && (
            <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs">{errorMsg}</div>
          )}

          {loading ? (
            <div className="py-12 text-center space-y-3">
              <Loader2 className="w-8 h-8 text-amber-400 animate-spin mx-auto" />
              <div className="font-medium text-malt-200">
                Antigravity is matching ingredients against your Inventory…
              </div>
              <div className="text-xs text-malt-400">
                Inventory-first mode (no automatic vendor requests). You can search vendors on demand for any missing item.
              </div>
            </div>
          ) : preview ? (
            <>
              <div className="flex items-center justify-between bg-malt-950/70 border border-malt-800 rounded-xl px-3.5 py-2.5 text-xs">
                <span className="text-malt-300">{preview.engine_note}</span>
                <span className={`px-2 py-0.5 rounded-full font-semibold ${
                  preview.conversion_engine === 'antigravity'
                    ? 'bg-amber-500/20 text-amber-300'
                    : 'bg-malt-800 text-malt-300'
                }`}>
                  {preview.conversion_engine === 'antigravity' ? 'Antigravity AI' : 'Built-in Matcher'}
                </span>
              </div>

              <div className="space-y-3">
                {preview.items.map((it) => {
                  const key = `${it.category}:${it.index}`;
                  const catInv = inventory.filter((x) => x.category === it.category);
                  const chosenId = selectedMap[key] ?? '';
                  const chosenInv = catInv.find((x) => x.id === chosenId);
                  const chosenLovibond =
                    chosenInv?.color_lovibond ??
                    (chosenId && chosenId === it.matched_inventory_id
                      ? it.matched_inventory_color_lovibond
                      : chosenId && chosenId === it.recommended_inventory_id
                        ? it.recommended_inventory_color_lovibond
                        : null);
                  const isAdding = addingKey === key;

                  return (
                    <div key={key} className="bg-malt-950/80 border border-malt-800 rounded-xl p-3.5 space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded bg-malt-800 text-malt-300">
                            {it.category}
                          </span>
                          <span className="font-semibold text-malt-100">{it.recipe_name}</span>
                          {it.category === 'fermentable' && it.recipe_color_lovibond != null && (
                            <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">
                              {formatLovibond(it.recipe_color_lovibond, prefs)}
                            </span>
                          )}
                          <span className="text-xs font-mono text-malt-400">({it.amount_display})</span>
                        </div>
                        <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full ${
                          it.match_status === 'exact_inventory'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : it.match_status === 'close_inventory_match'
                              ? 'bg-amber-500/15 text-amber-300'
                              : 'bg-rose-500/15 text-rose-300'
                        }`}>
                          {it.match_status === 'exact_inventory'
                            ? 'In Inventory'
                            : it.match_status === 'close_inventory_match'
                              ? 'Close Match Available'
                              : 'Not in Inventory'}
                        </span>
                      </div>

                      {it.reasoning && <p className="text-xs text-malt-400">{it.reasoning}</p>}

                      {/* Inventory Selector */}
                      <div className="space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <label className="block text-[11px] text-malt-400">Map to Inventory Item</label>
                          {it.category === 'fermentable' && chosenLovibond != null && (
                            <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">
                              {formatLovibond(chosenLovibond, prefs)}
                            </span>
                          )}
                        </div>
                        <select
                          value={chosenId}
                          onChange={(e) => setSelectedMap((prev) => ({ ...prev, [key]: e.target.value || null }))}
                          className="w-full px-3 py-2 bg-malt-900 border border-malt-700 rounded-lg text-xs"
                        >
                          <option value="">— Keep recipe text (unlinked) —</option>
                          {catInv.map((inv) => (
                            <option key={inv.id} value={inv.id}>
                              {inv.name}
                              {inv.category === 'fermentable' && inv.color_lovibond != null
                                ? ` (${formatLovibond(inv.color_lovibond, prefs)})`
                                : ''}
                              {' '}[{inv.supplier_name}]
                              {inv.id === it.recommended_inventory_id ? ' ★ Recommended Close Match' : ''}
                              {inv.quantity === 0 ? ' (Qty 0 - Link only)' : ''}
                            </option>
                          ))}
                        </select>
                      </div>

                      {/* Vendor Recommendations (on-demand) when not an exact match */}
                      {it.match_status !== 'exact_inventory' && (() => {
                        const candidateHits = onDemandHitsByKey[key] ?? it.vendor_candidates;
                        const isSearchingThis = searchingKey === key;
                        const didSearch = Boolean(searchedKeys[key]);
                        const browserSearchUrl = buildBrowserSearchUrl(primaryVendor, it.recipe_name);
                        const manualFallbackUrl = manualFallbackUrlByKey[key];

                        return (
                          <div className="pt-2 border-t border-malt-800/80 space-y-2">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="text-[11px] font-semibold text-amber-300">
                                Or Add Vendor Product to Inventory (Link Only · Qty 0):
                              </div>
                              <div className="flex flex-wrap items-center gap-1.5">
                                <button
                                  type="button"
                                  disabled={isSearchingThis}
                                  onClick={() => handleSearchVendorsForItem(key, it.recipe_name, it.category)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-malt-800 hover:bg-malt-700 disabled:opacity-50 text-malt-200 text-[11px] font-semibold"
                                >
                                  {isSearchingThis ? (
                                    <Loader2 className="w-3 h-3 animate-spin" />
                                  ) : (
                                    <Search className="w-3 h-3" />
                                  )}
                                  {isSearchingThis ? 'Searching…' : didSearch ? 'Search Again' : 'Search Vendors'}
                                </button>
                                {browserSearchUrl && primaryVendor && (
                                  <a
                                    href={browserSearchUrl}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-malt-900 hover:bg-malt-800 border border-malt-700 text-amber-300 text-[11px] font-semibold"
                                  >
                                    Browse {primaryVendor.name} <ExternalLink className="w-3 h-3" />
                                  </a>
                                )}
                              </div>
                            </div>

                            {didSearch && candidateHits.length === 0 && (
                              <div className="text-[11px] text-malt-400">
                                No live vendor results returned (a vendor may be rate-limiting automated search). Browse in your browser and paste the product link below.
                              </div>
                            )}

                            {candidateHits.length > 0 && (
                              <div className="space-y-1.5">
                                {candidateHits.slice(0, 3).map((vc, idx) => (
                                  <div key={idx} className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-malt-900 border border-malt-800 rounded-lg px-3 py-2 text-xs">
                                    <div className="min-w-0 flex flex-wrap items-center gap-1.5">
                                      <span className="font-semibold text-amber-300">[{vc.vendor_name}]</span>
                                      <a href={vc.url} target="_blank" rel="noreferrer" className="text-malt-200 hover:underline inline-flex items-center gap-1">
                                        {vc.title} <ExternalLink className="w-3 h-3 shrink-0" />
                                      </a>
                                      {it.category === 'fermentable' && vc.color_lovibond != null && (
                                        <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">
                                          {formatLovibond(vc.color_lovibond, prefs)}
                                        </span>
                                      )}
                                      {vc.price_usd != null && <span className="font-mono text-malt-400">${vc.price_usd.toFixed(2)}</span>}
                                    </div>
                                    <button
                                      type="button"
                                      disabled={isAdding}
                                      onClick={() => handleAddVendorLinkAndMap(key, vc.url)}
                                      className="inline-flex items-center justify-center gap-1 px-2.5 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 font-semibold shrink-0"
                                    >
                                      {isAdding ? <Loader2 className="w-3 h-3 animate-spin" /> : <Link2 className="w-3 h-3" />}
                                      Add Link & Use
                                    </button>
                                  </div>
                                ))}
                              </div>
                            )}

                            {manualFallbackUrl && (
                              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-amber-500/10 border border-amber-500/30 rounded-lg px-3 py-2 text-xs">
                                <span className="text-amber-200">
                                  Auto-fetch was blocked for this link. Add it manually using the recipe&apos;s ingredient name{it.category === 'fermentable' && it.recipe_color_lovibond != null ? ` (${formatLovibond(it.recipe_color_lovibond, prefs)})` : ''}?
                                </span>
                                <button
                                  type="button"
                                  disabled={isAdding}
                                  onClick={() => handleAddManualLinkAndMap(key, manualFallbackUrl, it)}
                                  className="px-2.5 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-malt-950 font-semibold shrink-0"
                                >
                                  Save Manually & Use
                                </button>
                              </div>
                            )}

                            {/* Optional custom vendor URL paste */}
                            <div className="flex gap-1.5">
                              <input
                                value={customUrlByKey[key] ?? ''}
                                onChange={(e) => setCustomUrlByKey((p) => ({ ...p, [key]: e.target.value }))}
                                placeholder="Or paste an approved vendor product URL…"
                                className="flex-1 px-2.5 py-1.5 bg-malt-900 border border-malt-800 rounded-lg text-xs"
                              />
                              <button
                                type="button"
                                disabled={isAdding || !(customUrlByKey[key] ?? '').trim()}
                                onClick={() => handleAddVendorLinkAndMap(key, customUrlByKey[key].trim())}
                                className="px-3 py-1.5 rounded-lg bg-malt-800 hover:bg-malt-700 disabled:opacity-50 text-xs font-semibold"
                              >
                                Add Link
                              </button>
                            </div>
                          </div>
                        );
                      })()}
                    </div>
                  );
                })}
              </div>
            </>
          ) : null}
        </div>

        <div className="px-5 py-3.5 border-t border-malt-800 flex items-center justify-end gap-2">
          <button onClick={onClose} className="px-4 py-2.5 rounded-xl text-sm text-malt-300 hover:bg-malt-800">
            Cancel
          </button>
          <button
            onClick={handlePromote}
            disabled={loading || promoting || !preview}
            className="px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-malt-950 font-semibold text-sm"
          >
            {promoting ? 'Creating Recipe…' : 'Create My Recipe →'}
          </button>
        </div>
      </div>
    </div>
  );
}

function ImportRecipeModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<'brewfather' | 'aha' | 'morebeer' | 'file'>('brewfather');
  const [bfUser, setBfUser] = useState('');
  const [bfKey, setBfKey] = useState('');
  const [ahaUrl, setAhaUrl] = useState('');
  const [ahaText, setAhaText] = useState('');
  const [moreBeerUrl, setMoreBeerUrl] = useState('');
  const [preview, setPreview] = useState<ImportPreviewItem | null>(null);
  const [yeastChoices, setYeastChoices] = useState<RecipeYeast[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleBrewfatherSync() {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.importBrewfatherRecipesApi({
        user_id: bfUser || undefined,
        api_key: bfKey || undefined,
        commit: true,
      });
      setStatusMsg(`Imported ${res.imported_count} recipes from Brewfather into your Library!`);
      qc.invalidateQueries({ queryKey: ['library'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleAhaPreview() {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    setPreview(null);
    setYeastChoices([]);
    try {
      const res = await api.importAhaRecipe({
        url: ahaUrl.trim() || undefined,
        raw_text: ahaText.trim() || undefined,
      });
      setPreview(res);
      const primary = res.recipe.recipe_spec.yeasts ?? [];
      const alts = res.yeast_alternatives ?? [];
      setYeastChoices([...primary, ...alts]);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleMoreBeerPreview() {
    if (!moreBeerUrl.trim()) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    setPreview(null);
    setYeastChoices([]);
    try {
      const res = await api.importMoreBeerPdf({ url: moreBeerUrl.trim() });
      setPreview(res);
      const primary = res.recipe.recipe_spec.yeasts ?? [];
      const alts = res.yeast_alternatives ?? [];
      setYeastChoices([...primary, ...alts]);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  function handleSelectYeast(chosen: RecipeYeast) {
    if (!preview) return;
    const altsMap = preview.fermentation_alternatives ?? {};
    const label = `${chosen.lab} ${chosen.code} ${chosen.name}`.toLowerCase();
    const matchedKey =
      (label.includes('wlp810') || label.includes('2112') || label.includes('california lager') || label.includes('san francisco')) && altsMap.hybrid_lager
        ? 'hybrid_lager'
        : (label.includes('lager') || label.includes('s-23') || label.includes('34/70')) && (altsMap.lager || altsMap.hybrid_lager)
        ? (altsMap.lager ? 'lager' : 'hybrid_lager')
        : altsMap.ale
        ? 'ale'
        : null;

    const nextSpec = {
      ...preview.recipe.recipe_spec,
      yeasts: [chosen],
      ...(matchedKey
        ? {
            fermentation_steps: altsMap[matchedKey],
            fermentation_profile_name: matchedKey.replace(/_/g, ' ').replace(/\w/g, (c) => c.toUpperCase()),
          }
        : {}),
    };
    setPreview({
      ...preview,
      recipe: {
        ...preview.recipe,
        recipe_spec: nextSpec,
      },
    });
  }

  async function handleFileUpload(file: File) {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.importRecipeFile(file, true);
      setStatusMsg(`Imported ${res.imported_count} recipe(s) from ${file.name}!`);
      qc.invalidateQueries({ queryKey: ['library'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleCommitPreview() {
    if (!preview?.recipe) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      await api.commitLibraryRecipe(preview.recipe);
      qc.invalidateQueries({ queryKey: ['library'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setStatusMsg(`Saved "${preview.recipe.name}" to Library!`);
      setPreview(null);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-stout-veil/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-malt-900 border border-malt-700 w-full sm:max-w-xl max-h-[92vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
        <div className="px-5 py-4 border-b border-malt-800 flex items-center justify-between">
          <h2 className="font-bold text-lg">Import to Recipe Library</h2>
          <button onClick={onClose} className="p-2 text-malt-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-1 p-2 bg-malt-950/60 border-b border-malt-800">
          <button
            onClick={() => { setTab('brewfather'); setPreview(null); setErrorMsg(null); }}
            className={`py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 ${
              tab === 'brewfather' ? 'bg-amber-500 text-malt-950' : 'text-malt-400 hover:text-malt-200'
            }`}
          >
            <CloudDownload className="w-4 h-4" /> Brewfather
          </button>
          <button
            onClick={() => { setTab('aha'); setPreview(null); setErrorMsg(null); }}
            className={`py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 ${
              tab === 'aha' ? 'bg-amber-500 text-malt-950' : 'text-malt-400 hover:text-malt-200'
            }`}
          >
            <Globe className="w-4 h-4" /> AHA URL/Text
          </button>
          <button
            onClick={() => { setTab('morebeer'); setPreview(null); setErrorMsg(null); }}
            className={`py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 ${
              tab === 'morebeer' ? 'bg-amber-500 text-malt-950' : 'text-malt-400 hover:text-malt-200'
            }`}
          >
            <FileText className="w-4 h-4" /> MoreBeer PDF
          </button>
          <button
            onClick={() => { setTab('file'); setPreview(null); setErrorMsg(null); }}
            className={`py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 ${
              tab === 'file' ? 'bg-amber-500 text-malt-950' : 'text-malt-400 hover:text-malt-200'
            }`}
          >
            <FileUp className="w-4 h-4" /> File Upload
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4">
          {errorMsg && <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs">{errorMsg}</div>}
          {statusMsg && <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs">{statusMsg}</div>}

          {tab === 'brewfather' && (
            <div className="space-y-3">
              <p className="text-xs text-malt-400">
                Pull all recipes directly from Brewfather API v2. Leave fields blank to use credentials saved in <strong>Settings</strong>.
              </p>
              <input value={bfUser} onChange={(e) => setBfUser(e.target.value)} placeholder="Brewfather User ID (optional if saved in Settings)" className="w-full px-3.5 py-2.5 bg-malt-950 border border-malt-800 rounded-xl text-sm" />
              <input type="password" value={bfKey} onChange={(e) => setBfKey(e.target.value)} placeholder="Brewfather API Key (optional if saved in Settings)" className="w-full px-3.5 py-2.5 bg-malt-950 border border-malt-800 rounded-xl text-sm" />
              <button onClick={handleBrewfatherSync} disabled={busy} className="w-full py-3 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-malt-950 font-semibold text-sm">
                {busy ? 'Syncing from Brewfather…' : 'Sync All Brewfather Recipes'}
              </button>
            </div>
          )}

          {tab === 'aha' && (
            <div className="space-y-3">
              <p className="text-xs text-malt-400">
                Paste a public American Homebrewers Association recipe URL to deterministically import into your <strong>Recipe Library</strong> (unscaled, preserving AHA&apos;s published Yield &amp; Efficiency). For member-gated recipes, paste the copied recipe text or HTML below.
              </p>
              <input value={ahaUrl} onChange={(e) => setAhaUrl(e.target.value)} placeholder="https://homebrewersassociation.org/homebrew-recipe/..." className="w-full px-3.5 py-2.5 bg-malt-950 border border-malt-800 rounded-xl text-sm" />
              <textarea
                rows={preview?.paywall_detected ? 6 : 4}
                value={ahaText}
                onChange={(e) => setAhaText(e.target.value)}
                placeholder={preview?.paywall_detected ? 'Paste the copied AHA recipe text or saved page HTML here, then click Parse & Preview…' : 'Optional: Paste AHA recipe text or HTML (for member-only recipes)…'}
                className={`w-full px-3.5 py-2.5 bg-malt-950 border rounded-xl text-xs font-mono ${
                  preview?.paywall_detected ? 'border-amber-500/60' : 'border-malt-800'
                }`}
              />
              <button onClick={handleAhaPreview} disabled={busy || (!ahaUrl.trim() && !ahaText.trim())} className="w-full py-2.5 rounded-xl bg-malt-800 hover:bg-malt-700 disabled:opacity-50 font-semibold text-sm">
                {busy ? 'Parsing AHA Recipe…' : 'Parse & Preview Recipe'}
              </button>

              {preview && (
                <div className="bg-malt-950 border border-amber-500/40 rounded-xl p-4 space-y-3">
                  {preview.paywall_detected ? (
                    <div className="p-3 rounded-lg bg-amber-500/15 border border-amber-500/40 text-amber-200 text-xs space-y-1.5">
                      <div className="font-semibold">AHA Member-Only Recipe Detected</div>
                      <p>
                        {preview.warnings?.[0] ||
                          'This recipe is restricted to AHA members.'}
                      </p>
                      <p className="text-amber-200/90">
                        You can save your AHA username and password in{' '}
                        <Link to="/settings" onClick={onClose} className="underline font-semibold hover:text-white">
                          Settings
                        </Link>{' '}
                        to sign in automatically, or paste the copied recipe text/HTML above and click <strong>Parse &amp; Preview Recipe</strong>.
                      </p>
                    </div>
                  ) : (
                    <>
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex-1 min-w-0">
                          <input
                            value={preview.recipe.name}
                            onChange={(e) => setPreview({ ...preview, recipe: { ...preview.recipe, name: e.target.value } })}
                            className="font-bold text-sm bg-transparent border-b border-malt-700 focus:border-amber-400 outline-none w-full"
                          />
                          <div className="text-[11px] text-malt-400 mt-1">
                            {preview.recipe.author || 'AHA'}
                            {preview.recipe.style_name ? ` · ${preview.recipe.style_name}` : ''}
                            {` · ${(preview.recipe.batch_size_ml / 3785.411784).toFixed(2).replace(/\.00$/, '')} gal @ ${preview.recipe.efficiency_pct}% eff (unscaled)`}
                          </div>
                        </div>
                      </div>

                      {preview.duplicate_library_id && (
                        <div className="p-2 rounded-lg bg-sky-500/15 border border-sky-500/30 text-sky-200 text-xs">
                          This AHA recipe URL already exists in your Recipe Library — saving will update/keep a record in Library.
                        </div>
                      )}

                      {/* Published vs Calculated Specs */}
                      <div className="grid grid-cols-5 gap-1.5 text-center font-mono text-[11px] bg-malt-900/90 border border-malt-800 rounded-lg p-2">
                        {[
                          { label: 'OG', calc: preview.summary.og.toFixed(3), pub: preview.published_specs?.og?.toFixed(3), diff: preview.published_specs?.og != null && Math.abs(preview.summary.og - preview.published_specs.og) > 0.006 },
                          { label: 'FG', calc: preview.summary.fg.toFixed(3), pub: preview.published_specs?.fg?.toFixed(3), diff: false },
                          { label: 'ABV', calc: `${preview.summary.abv_pct.toFixed(1)}%`, pub: preview.published_specs?.abv_pct != null ? `${preview.published_specs.abv_pct.toFixed(1)}%` : undefined, diff: preview.published_specs?.abv_pct != null && Math.abs(preview.summary.abv_pct - preview.published_specs.abv_pct) > 0.6 },
                          { label: 'IBU', calc: preview.summary.ibu.toFixed(0), pub: preview.published_specs?.ibu?.toFixed(0), diff: preview.published_specs?.ibu != null && Math.abs(preview.summary.ibu - preview.published_specs.ibu) > 8 },
                          { label: 'SRM', calc: preview.summary.color_srm.toFixed(1), pub: preview.published_specs?.srm?.toFixed(1), diff: preview.published_specs?.srm != null && Math.abs(preview.summary.color_srm - preview.published_specs.srm) > 3 },
                        ].map((m) => (
                          <div key={m.label}>
                            <div className="text-[10px] text-malt-500">{m.label}</div>
                            <div className={m.diff ? 'text-amber-300 font-semibold' : 'text-malt-100'}>{m.calc}</div>
                            {m.pub && <div className="text-[9px] text-malt-500">AHA {m.pub}</div>}
                          </div>
                        ))}
                      </div>

                      {/* Parsed Spec Inventory Summary */}
                      <div className="flex flex-wrap gap-1.5 text-[11px] text-malt-300">
                        <span className="px-2 py-0.5 rounded bg-malt-900 border border-malt-800">{preview.recipe.recipe_spec.fermentables.length} Fermentables</span>
                        <span className="px-2 py-0.5 rounded bg-malt-900 border border-malt-800">{preview.recipe.recipe_spec.hops.length} Hops</span>
                        <span className="px-2 py-0.5 rounded bg-malt-900 border border-malt-800">{preview.recipe.recipe_spec.miscs.length} Miscs</span>
                        <span className="px-2 py-0.5 rounded bg-malt-900 border border-malt-800">{preview.recipe.recipe_spec.mash_steps.length} Mash Steps</span>
                        <span className="px-2 py-0.5 rounded bg-malt-900 border border-malt-800">{preview.recipe.recipe_spec.fermentation_steps.length} Ferm Steps</span>
                        {preview.recipe.recipe_spec.water_profile && (
                          <span className="px-2 py-0.5 rounded bg-sky-500/15 border border-sky-500/30 text-sky-200">
                            Water: Ca {preview.recipe.recipe_spec.water_profile.calcium_ppm ?? '—'} · SO₄ {preview.recipe.recipe_spec.water_profile.sulfate_ppm ?? '—'} · Cl {preview.recipe.recipe_spec.water_profile.chloride_ppm ?? '—'}
                          </span>
                        )}
                      </div>

                      {/* Yeast Alternative Selector when AHA lists multiple equivalent strains */}
                      {yeastChoices.length > 1 && (
                        <div className="space-y-1.5">
                          <div className="text-[11px] font-medium text-malt-300">
                            AHA lists multiple yeast options — pick one for this Library recipe:
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {yeastChoices.map((y, idx) => {
                              const active = preview.recipe.recipe_spec.yeasts[0]?.name === y.name;
                              return (
                                <button
                                  key={`${y.name}-${idx}`}
                                  type="button"
                                  onClick={() => handleSelectYeast(y)}
                                  className={`px-2.5 py-1 rounded-lg text-xs border transition-colors ${
                                    active
                                      ? 'bg-amber-500/20 border-amber-400 text-amber-200 font-medium'
                                      : 'bg-malt-900 border-malt-700 text-malt-300 hover:border-malt-500'
                                  }`}
                                >
                                  {y.name}
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      {preview.warnings?.length > 0 && (
                        <ul className="text-xs text-amber-300 list-disc pl-4 space-y-1">
                          {preview.warnings.map((w: string, i: number) => <li key={i}>{w}</li>)}
                        </ul>
                      )}

                      <button onClick={handleCommitPreview} disabled={busy} className="w-full py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-malt-950 font-semibold text-sm">
                        Save to Recipe Library
                      </button>
                    </>
                  )}
                </div>
              )}
            </div>
          )}

          {tab === 'morebeer' && (
            <div className="space-y-3">
              <p className="text-xs text-malt-400">
                Paste a link to a <strong>MoreBeer recipe kit PDF</strong> (or a MoreBeer All-Grain kit product page URL). Carson will deterministically read the PDF and extract the <strong>All-Grain kit</strong> fermentables, hops, mash/fermentation targets, and <strong>Dry Yeast</strong> into your Recipe Library.
              </p>
              <input
                value={moreBeerUrl}
                onChange={(e) => setMoreBeerUrl(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && moreBeerUrl.trim() && !busy) {
                    e.preventDefault();
                    handleMoreBeerPreview();
                  }
                }}
                placeholder="https://morebeer.com/cdn/shop/files/KIT...-Recipe.pdf"
                className="w-full px-3.5 py-2.5 bg-malt-950 border border-malt-800 rounded-xl text-sm"
              />
              <button
                onClick={handleMoreBeerPreview}
                disabled={busy || !moreBeerUrl.trim()}
                className="w-full py-2.5 rounded-xl bg-malt-800 hover:bg-malt-700 disabled:opacity-50 font-semibold text-sm flex items-center justify-center gap-2"
              >
                {busy && <Loader2 className="w-4 h-4 animate-spin" />}
                {busy ? 'Reading MoreBeer PDF…' : 'Fetch & Parse All-Grain Kit'}
              </button>

              {preview && (
                <div className="bg-malt-950 border border-amber-500/40 rounded-xl p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      <input
                        value={preview.recipe.name}
                        onChange={(e) => setPreview({ ...preview, recipe: { ...preview.recipe, name: e.target.value } })}
                        className="font-bold text-sm bg-transparent border-b border-malt-700 focus:border-amber-400 outline-none w-full"
                      />
                      <div className="text-[11px] text-malt-400 mt-1">
                        MoreBeer! All-Grain Kit · {(preview.recipe.batch_size_ml / 3785.411784).toFixed(2).replace(/\.00$/, '')} gal · {preview.recipe.boil_time_min} min boil · {preview.recipe.efficiency_pct}% eff
                      </div>
                    </div>
                  </div>

                  {preview.duplicate_library_id && (
                    <div className="p-2 rounded-lg bg-sky-500/15 border border-sky-500/30 text-sky-200 text-xs">
                      This MoreBeer PDF URL already exists in your Recipe Library — saving will update the existing Library entry.
                    </div>
                  )}

                  {/* Published vs Calculated Specs */}
                  <div className="grid grid-cols-5 gap-1.5 text-center font-mono text-[11px] bg-malt-900/90 border border-malt-800 rounded-lg p-2">
                    {[
                      { label: 'OG', calc: preview.summary.og.toFixed(3), pub: preview.published_specs?.og?.toFixed(3), diff: preview.published_specs?.og != null && Math.abs(preview.summary.og - preview.published_specs.og) > 0.006 },
                      { label: 'FG', calc: preview.summary.fg.toFixed(3), pub: preview.published_specs?.fg?.toFixed(3), diff: false },
                      { label: 'ABV', calc: `${preview.summary.abv_pct.toFixed(1)}%`, pub: preview.published_specs?.abv_pct != null ? `${preview.published_specs.abv_pct.toFixed(1)}%` : undefined, diff: preview.published_specs?.abv_pct != null && Math.abs(preview.summary.abv_pct - preview.published_specs.abv_pct) > 0.6 },
                      { label: 'IBU', calc: preview.summary.ibu.toFixed(0), pub: preview.published_specs?.ibu?.toFixed(0), diff: preview.published_specs?.ibu != null && Math.abs(preview.summary.ibu - preview.published_specs.ibu) > 8 },
                      { label: 'SRM', calc: preview.summary.color_srm.toFixed(1), pub: preview.published_specs?.srm?.toFixed(1), diff: preview.published_specs?.srm != null && Math.abs(preview.summary.color_srm - preview.published_specs.srm) > 3 },
                    ].map((m) => (
                      <div key={m.label}>
                        <div className="text-[10px] text-malt-500">{m.label}</div>
                        <div className={m.diff ? 'text-amber-300 font-semibold' : 'text-malt-100'}>{m.calc}</div>
                        {m.pub && <div className="text-[9px] text-malt-500">Kit {m.pub}</div>}
                      </div>
                    ))}
                  </div>

                  {/* Extracted Dry Yeast */}
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-medium text-malt-300">
                      {yeastChoices.length > 1
                        ? 'Extracted Dry Yeast options — pick one for this Library recipe:'
                        : 'Extracted Dry Yeast:'}
                    </div>
                    {yeastChoices.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {yeastChoices.map((y, idx) => {
                          const active = preview.recipe.recipe_spec.yeasts[0]?.name === y.name;
                          return (
                            <button
                              key={`${y.name}-${idx}`}
                              type="button"
                              onClick={() => handleSelectYeast(y)}
                              className={`px-2.5 py-1 rounded-lg text-xs border transition-colors ${
                                active
                                  ? 'bg-amber-500/20 border-amber-400 text-amber-200 font-medium'
                                  : 'bg-malt-900 border-malt-700 text-malt-300 hover:border-malt-500'
                              }`}
                            >
                              {y.name} (Dry)
                            </button>
                          );
                        })}
                      </div>
                    ) : (
                      <div className="text-xs text-amber-300">No dry yeast listed in PDF.</div>
                    )}
                  </div>

                  {/* Extracted All-Grain Bill & Hops Quick Verification */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                    <div className="bg-malt-900/70 border border-malt-800 rounded-lg p-2.5 space-y-1">
                      <div className="text-[10px] font-semibold uppercase tracking-wide text-amber-400">
                        All-Grain Fermentables ({preview.recipe.recipe_spec.fermentables.length})
                      </div>
                      <ul className="space-y-0.5 text-malt-200">
                        {preview.recipe.recipe_spec.fermentables.map((f, i) => {
                          const lb = f.amount_g / 453.59237;
                          const amt = lb >= 1 ? `${lb.toFixed(2).replace(/\.00$/, '')} lb` : `${(f.amount_g / 28.349523125).toFixed(1).replace(/\.0$/, '')} oz`;
                          return (
                            <li key={i} className="flex justify-between gap-2">
                              <span className="truncate">{f.name}</span>
                              <span className="font-mono text-malt-400 shrink-0">{amt}</span>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                    <div className="bg-malt-900/70 border border-malt-800 rounded-lg p-2.5 space-y-1">
                      <div className="text-[10px] font-semibold uppercase tracking-wide text-emerald-400">
                        Hops ({preview.recipe.recipe_spec.hops.length})
                      </div>
                      <ul className="space-y-0.5 text-malt-200">
                        {preview.recipe.recipe_spec.hops.map((h, i) => {
                          const oz = (h.amount_g / 28.349523125).toFixed(2).replace(/\.?0+$/, '');
                          const timing = h.use === 'dry_hop' ? `Dry Hop ${h.dry_hop_day ?? 5}d` : h.use === 'hopstand' ? `Whirlpool ${h.time_min ?? 20}m` : h.use === 'flameout' ? 'Flameout' : h.use === 'mash' ? 'Mash' : `${h.time_min ?? 60}m`;
                          return (
                            <li key={i} className="flex justify-between gap-2">
                              <span className="truncate">{h.name}</span>
                              <span className="font-mono text-malt-400 shrink-0">{oz} oz · {timing}</span>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  </div>

                  {/* Parsed Spec Summary Pills */}
                  <div className="flex flex-wrap gap-1.5 text-[11px] text-malt-300">
                    <span className="px-2 py-0.5 rounded bg-malt-900 border border-malt-800">{preview.recipe.recipe_spec.miscs.length} Miscs</span>
                    <span className="px-2 py-0.5 rounded bg-malt-900 border border-malt-800">{preview.recipe.recipe_spec.mash_steps.length} Mash Steps</span>
                    <span className="px-2 py-0.5 rounded bg-malt-900 border border-malt-800">{preview.recipe.recipe_spec.fermentation_steps.length} Ferm Steps</span>
                  </div>

                  {preview.warnings?.length > 0 && (
                    <ul className="text-xs text-amber-300 list-disc pl-4 space-y-1">
                      {preview.warnings.map((w: string, i: number) => <li key={i}>{w}</li>)}
                    </ul>
                  )}

                  <button onClick={handleCommitPreview} disabled={busy} className="w-full py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-malt-950 font-semibold text-sm">
                    Save to Recipe Library
                  </button>
                </div>
              )}
            </div>
          )}

          {tab === 'file' && (
            <div className="space-y-3">
              <p className="text-xs text-malt-400">
                Upload a Brewfather JSON export (<code>.json</code>), BeerXML (<code>.xml</code>), BeerJSON, saved AHA page (<code>.html</code>), or MoreBeer recipe kit sheet (<code>.pdf</code>).
              </p>
              <label className="block border-2 border-dashed border-malt-700 hover:border-amber-500/60 rounded-2xl p-8 text-center cursor-pointer transition-colors">
                <FileUp className="w-8 h-8 text-amber-400 mx-auto mb-2" />
                <div className="text-sm font-medium">Tap to choose recipe file</div>
                <div className="text-xs text-malt-500 mt-1">.json, .xml, .html, .pdf</div>
                <input
                  type="file"
                  accept=".json,.xml,.html,.htm,.pdf"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleFileUpload(f);
                  }}
                />
              </label>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
