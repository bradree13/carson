import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import {
  CheckCircle2,
  CloudDownload,
  ExternalLink,
  FileUp,
  Globe,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { api, LibraryRecipe } from '../api/client';
import { SrmSwatch } from '../components/SrmSwatch';
import { DEFAULT_UNITS, formatLovibond, formatMass, formatTemp, formatVolume } from '../lib/units';

export function LibraryPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [selected, setSelected] = useState<LibraryRecipe | null>(null);
  const [showImport, setShowImport] = useState(false);

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: items = [], isLoading } = useQuery({
    queryKey: ['library', q, sourceFilter],
    queryFn: () => api.listLibrary({ q, source_type: sourceFilter }),
  });

  const promoteMut = useMutation({
    mutationFn: (id: string) => api.promoteLibraryRecipe(id),
    onSuccess: (recipe) => {
      qc.invalidateQueries({ queryKey: ['library'] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      navigate(`/recipes/${recipe.id}`);
    },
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
          <p className="text-sm text-slate-400">
            Imported reference recipes from Brewfather, AHA, BeerXML & BeerJSON
          </p>
        </div>
        <button
          onClick={() => setShowImport(true)}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm min-h-11"
        >
          <Plus className="w-4 h-4" />
          Import Recipes
        </button>
      </div>

      {/* Search & Source Filter */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by recipe name, author, style, or ingredient…"
            className="w-full pl-10 pr-4 py-2.5 bg-slate-900 border border-slate-800 rounded-xl text-sm focus:outline-none focus:border-amber-500"
          />
        </div>
        <div className="flex gap-1.5 overflow-x-auto pb-1">
          {['all', 'brewfather', 'aha', 'beerxml', 'beerjson'].map((src) => (
            <button
              key={src}
              onClick={() => setSourceFilter(src)}
              className={`px-3.5 py-2 rounded-xl text-xs font-semibold uppercase tracking-wide shrink-0 ${
                sourceFilter === src
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                  : 'bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200'
              }`}
            >
              {src}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <div className="text-slate-400 py-12 text-center">Loading recipe library…</div>
      ) : items.length === 0 ? (
        <div className="bg-slate-900 border border-dashed border-slate-700 rounded-2xl p-10 text-center space-y-3">
          <p className="text-slate-300 font-medium">Your Recipe Library is empty.</p>
          <p className="text-sm text-slate-400 max-w-md mx-auto">
            Sync your 31 Brewfather recipes, paste an American Homebrewers Association (AHA) URL, or upload BeerXML / Brewfather JSON files.
          </p>
          <button
            onClick={() => setShowImport(true)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 text-slate-950 font-semibold text-sm"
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
              className="bg-slate-900 border border-slate-800 hover:border-amber-500/40 rounded-2xl p-4 cursor-pointer transition-colors flex flex-col justify-between"
            >
              <div>
                <div className="flex items-start gap-3">
                  <SrmSwatch srm={item.color_srm} />
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold text-slate-100 truncate">{item.name}</div>
                    <div className="text-xs text-slate-400 truncate">
                      {item.style_name || 'Unstyled'} {item.author ? `· ${item.author}` : ''}
                    </div>
                  </div>
                  <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded-md bg-slate-800 text-slate-300 shrink-0">
                    {item.source_type}
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-4 gap-1.5 text-center bg-slate-950/70 rounded-xl p-2 font-mono text-xs">
                  <div>
                    <div className="text-[10px] text-slate-500">OG</div>
                    <div>{item.og?.toFixed(3) ?? '—'}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-500">ABV</div>
                    <div>{item.abv_pct != null ? `${item.abv_pct.toFixed(1)}%` : '—'}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-500">IBU</div>
                    <div>{item.ibu?.toFixed(0) ?? '—'}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-500">SRM</div>
                    <div>{item.color_srm?.toFixed(0) ?? '—'}</div>
                  </div>
                </div>
              </div>

              <div className="mt-3 pt-3 border-t border-slate-800/80 flex items-center justify-between gap-2">
                {item.in_my_recipes ? (
                  <span className="inline-flex items-center gap-1 text-xs text-emerald-400 font-medium">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Selected to Brew
                  </span>
                ) : (
                  <span className="text-xs text-slate-500">{formatVolume(item.batch_size_ml, prefs)}</span>
                )}
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    promoteMut.mutate(item.id);
                  }}
                  disabled={promoteMut.isPending}
                  className="px-3 py-1.5 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 text-xs font-semibold"
                >
                  Select to Brew
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Detail Modal */}
      {selected && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="bg-slate-900 border border-slate-700 w-full sm:max-w-2xl max-h-[90vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
            <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <SrmSwatch srm={selected.color_srm} size="lg" />
                <div className="min-w-0">
                  <h2 className="font-bold text-lg truncate">{selected.name}</h2>
                  <p className="text-xs text-slate-400 truncate">
                    {selected.style_name || 'No style'} · {selected.author || 'Unknown'} · {formatVolume(selected.batch_size_ml, prefs)}
                  </p>
                </div>
              </div>
              <button onClick={() => setSelected(null)} className="p-2 text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-5 overflow-y-auto space-y-4 text-sm">
              {selected.source_url && (
                <a
                  href={selected.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs text-amber-400 hover:underline"
                >
                  Source Recipe Link <ExternalLink className="w-3.5 h-3.5" />
                </a>
              )}

              <div>
                <h3 className="text-xs uppercase font-semibold text-slate-400 mb-2">Fermentables</h3>
                <div className="space-y-1.5">
                  {selected.recipe_spec.fermentables.map((f, idx) => (
                    <div key={idx} className="flex justify-between bg-slate-950/60 px-3 py-2 rounded-lg">
                      <span>{f.name} <span className="text-xs text-slate-400">({formatLovibond(f.color_lovibond, prefs)})</span></span>
                      <span className="font-mono text-amber-300">{formatMass(f.amount_g, 'fermentable', prefs)}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="text-xs uppercase font-semibold text-slate-400 mb-2">Hops</h3>
                <div className="space-y-1.5">
                  {selected.recipe_spec.hops.map((h, idx) => (
                    <div key={idx} className="flex justify-between bg-slate-950/60 px-3 py-2 rounded-lg">
                      <span>
                        {h.name}{' '}
                        <span className="text-xs text-slate-400">
                          ({h.alpha_acid_pct}% AA · {h.use} {h.time_min != null ? `${h.time_min}m` : ''})
                        </span>
                      </span>
                      <span className="font-mono text-emerald-300">{formatMass(h.amount_g, 'hop', prefs)}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="text-xs uppercase font-semibold text-slate-400 mb-2">Yeast & Process</h3>
                <div className="space-y-1.5">
                  {selected.recipe_spec.yeasts.map((y, idx) => (
                    <div key={idx} className="flex justify-between bg-slate-950/60 px-3 py-2 rounded-lg">
                      <span>{y.name} <span className="text-xs text-slate-400">({y.attenuation_pct}% att.)</span></span>
                      <span className="font-mono">{y.amount_count} pkg</span>
                    </div>
                  ))}
                  {selected.recipe_spec.mash_steps.map((m, idx) => (
                    <div key={`m-${idx}`} className="flex justify-between bg-slate-950/40 px-3 py-1.5 rounded-lg text-xs text-slate-300">
                      <span>Mash: {m.name}</span>
                      <span className="font-mono">{formatTemp(m.target_temp_c, prefs)} for {m.duration_min} min</span>
                    </div>
                  ))}
                </div>
              </div>

              {selected.notes && (
                <div>
                  <h3 className="text-xs uppercase font-semibold text-slate-400 mb-1">Notes</h3>
                  <p className="text-xs text-slate-300 whitespace-pre-wrap bg-slate-950/60 p-3 rounded-lg">{selected.notes}</p>
                </div>
              )}
            </div>

            <div className="px-5 py-3.5 border-t border-slate-800 flex items-center justify-between gap-3">
              <button
                onClick={() => deleteMut.mutate(selected.id)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-rose-400 hover:bg-rose-500/10 text-sm"
              >
                <Trash2 className="w-4 h-4" /> Remove
              </button>
              <button
                onClick={() => promoteMut.mutate(selected.id)}
                className="px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm"
              >
                Select to Brew →
              </button>
            </div>
          </div>
        </div>
      )}

      {showImport && <ImportRecipeModal onClose={() => setShowImport(false)} />}
    </div>
  );
}

function ImportRecipeModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<'brewfather' | 'aha' | 'file'>('brewfather');
  const [bfUser, setBfUser] = useState('');
  const [bfKey, setBfKey] = useState('');
  const [ahaUrl, setAhaUrl] = useState('');
  const [ahaText, setAhaText] = useState('');
  const [preview, setPreview] = useState<any | null>(null);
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
    setPreview(null);
    try {
      const res = await api.importAhaRecipe({
        url: ahaUrl.trim() || undefined,
        raw_text: ahaText.trim() || undefined,
      });
      setPreview(res);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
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
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-slate-900 border border-slate-700 w-full sm:max-w-xl max-h-[92vh] rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <h2 className="font-bold text-lg">Import to Recipe Library</h2>
          <button onClick={onClose} className="p-2 text-slate-400 hover:text-white"><X className="w-5 h-5" /></button>
        </div>

        <div className="grid grid-cols-3 gap-1 p-2 bg-slate-950/60 border-b border-slate-800">
          <button
            onClick={() => { setTab('brewfather'); setPreview(null); setErrorMsg(null); }}
            className={`py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 ${
              tab === 'brewfather' ? 'bg-amber-500 text-slate-950' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <CloudDownload className="w-4 h-4" /> Brewfather
          </button>
          <button
            onClick={() => { setTab('aha'); setPreview(null); setErrorMsg(null); }}
            className={`py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 ${
              tab === 'aha' ? 'bg-amber-500 text-slate-950' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Globe className="w-4 h-4" /> AHA URL/Text
          </button>
          <button
            onClick={() => { setTab('file'); setPreview(null); setErrorMsg(null); }}
            className={`py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 ${
              tab === 'file' ? 'bg-amber-500 text-slate-950' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <FileUp className="w-4 h-4" /> JSON / BeerXML
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4">
          {errorMsg && (
            <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs">{errorMsg}</div>
          )}
          {statusMsg && (
            <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs">{statusMsg}</div>
          )}

          {tab === 'brewfather' && (
            <div className="space-y-3">
              <p className="text-xs text-slate-400">
                Pull all recipes directly from Brewfather API v2. Leave fields blank to use credentials saved in <strong>Settings</strong>.
              </p>
              <input
                value={bfUser}
                onChange={(e) => setBfUser(e.target.value)}
                placeholder="Brewfather User ID (optional if saved in Settings)"
                className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
              <input
                type="password"
                value={bfKey}
                onChange={(e) => setBfKey(e.target.value)}
                placeholder="Brewfather API Key (optional if saved in Settings)"
                className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
              <button
                onClick={handleBrewfatherSync}
                disabled={busy}
                className="w-full py-3 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-semibold text-sm"
              >
                {busy ? 'Syncing from Brewfather…' : 'Sync All Brewfather Recipes'}
              </button>
            </div>
          )}

          {tab === 'aha' && (
            <div className="space-y-3">
              <p className="text-xs text-slate-400">
                Paste an American Homebrewers Association recipe URL, OR paste copied recipe text if the page requires AHA member login.
              </p>
              <input
                value={ahaUrl}
                onChange={(e) => setAhaUrl(e.target.value)}
                placeholder="https://homebrewersassociation.org/homebrew-recipe/..."
                className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
              <textarea
                rows={5}
                value={ahaText}
                onChange={(e) => setAhaText(e.target.value)}
                placeholder="Optional: Paste AHA recipe text (title, batch size, ingredients, mash/fermentation notes)…"
                className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs font-mono"
              />
              <button
                onClick={handleAhaPreview}
                disabled={busy || (!ahaUrl.trim() && !ahaText.trim())}
                className="w-full py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-50 font-semibold text-sm"
              >
                {busy ? 'Parsing AHA Recipe…' : 'Parse & Preview Recipe'}
              </button>

              {preview && (
                <div className="bg-slate-950 border border-amber-500/40 rounded-xl p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <input
                      value={preview.recipe.name}
                      onChange={(e) => setPreview({ ...preview, recipe: { ...preview.recipe, name: e.target.value } })}
                      className="font-bold text-sm bg-transparent border-b border-slate-700 focus:border-amber-400 outline-none flex-1 mr-2"
                    />
                    <span className="text-xs font-mono text-amber-300">
                      OG {preview.summary.og.toFixed(3)} · {preview.summary.abv_pct.toFixed(1)}% · {preview.summary.ibu.toFixed(0)} IBU
                    </span>
                  </div>
                  <div className="text-xs text-slate-400">
                    Detected {preview.recipe.recipe_spec.fermentables.length} fermentables, {preview.recipe.recipe_spec.hops.length} hops, {preview.recipe.recipe_spec.yeasts.length} yeast(s).
                  </div>
                  {preview.warnings?.length > 0 && (
                    <ul className="text-xs text-amber-300 list-disc pl-4 space-y-1">
                      {preview.warnings.map((w: string, i: number) => <li key={i}>{w}</li>)}
                    </ul>
                  )}
                  <button
                    onClick={handleCommitPreview}
                    disabled={busy}
                    className="w-full py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm"
                  >
                    Save to Recipe Library
                  </button>
                </div>
              )}
            </div>
          )}

          {tab === 'file' && (
            <div className="space-y-3">
              <p className="text-xs text-slate-400">
                Upload a Brewfather JSON export (<code>.json</code>), BeerXML (<code>.xml</code>), BeerJSON, or saved AHA page (<code>.html</code>).
              </p>
              <label className="block border-2 border-dashed border-slate-700 hover:border-amber-500/60 rounded-2xl p-8 text-center cursor-pointer transition-colors">
                <FileUp className="w-8 h-8 text-amber-400 mx-auto mb-2" />
                <div className="text-sm font-medium">Tap to choose recipe file</div>
                <div className="text-xs text-slate-500 mt-1">.json, .xml, .html</div>
                <input
                  type="file"
                  accept=".json,.xml,.html,.htm"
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
