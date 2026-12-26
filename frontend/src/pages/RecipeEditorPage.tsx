import { ChangeEvent, useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, ImagePlus, Plus, Save, Trash2, X } from 'lucide-react';
import { api, RecipeCalculationResult, RecipeSpec } from '../api/client';
import { ALLOWED_LOGO_ACCEPT, RecipeLogo, validateLogoFile } from '../components/RecipeLogo';
import { SrmSwatch } from '../components/SrmSwatch';
import {
  cToF,
  DEFAULT_UNITS,
  formatTemp,
  formatVolume,
  fToC,
  galToMl,
  gToLb,
  gToOz,
  lbToG,
  mlToGal,
  ozToG,
} from '../lib/units';

const EMPTY_SPEC: RecipeSpec = {
  fermentables: [{ name: '2-Row Pale Malt', amount_g: lbToG(10), color_lovibond: 1.8, potential_sg: 1.037, type: 'grain' }],
  hops: [{ name: 'Cascade', amount_g: ozToG(1.5), alpha_acid_pct: 5.5, form: 'pellet', use: 'boil', time_min: 60 }],
  yeasts: [{ name: 'SafAle US-05', lab: 'Fermentis', code: 'US-05', amount_count: 1, form: 'dry', attenuation_pct: 80 }],
  miscs: [],
  mash_steps: [{ name: 'Saccharification', step_type: 'temperature', target_temp_c: 66.7, duration_min: 60 }],
  fermentation_steps: [{ name: 'Primary', target_temp_c: 20.0, duration_days: 14 }],
  boil_time_min: 60,
  carbonation_vol_co2: 2.4,
};

export function RecipeEditorPage() {
  const { id } = useParams();
  const isNew = !id || id === 'new';
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;
  const { data: equipmentList = [] } = useQuery({ queryKey: ['equipment'], queryFn: api.listEquipment });

  const { data: existing } = useQuery({
    queryKey: ['recipe', id],
    queryFn: () => api.getRecipe(id!),
    enabled: !isNew,
  });

  const [name, setName] = useState('New Big Trees Beer');
  const [styleName, setStyleName] = useState('');
  const [author, setAuthor] = useState('Big Trees Brewing');
  const [status, setStatus] = useState<'active' | 'house_regular' | 'seasonal' | 'archived'>('active');
  const [equipmentId, setEquipmentId] = useState<string>('');
  const [batchSizeMl, setBatchSizeMl] = useState<number>(18927.06);
  const [efficiencyPct, setEfficiencyPct] = useState<number>(77.0);
  const [boilTimeMin, setBoilTimeMin] = useState<number>(60);
  const [writeUp, setWriteUp] = useState('');
  const [notes, setNotes] = useState('');
  const [spec, setSpec] = useState<RecipeSpec>(EMPTY_SPEC);
  const [calc, setCalc] = useState<RecipeCalculationResult | null>(null);
  const [pendingLogoFile, setPendingLogoFile] = useState<File | null>(null);
  const [pendingLogoPreviewUrl, setPendingLogoPreviewUrl] = useState<string | null>(null);
  const [logoError, setLogoError] = useState<string | null>(null);
  const logoInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (existing) {
      setName(existing.name);
      setStyleName(existing.style_name);
      setAuthor(existing.author);
      setStatus(existing.status);
      setEquipmentId(existing.equipment_profile_id || '');
      setBatchSizeMl(existing.batch_size_ml);
      setEfficiencyPct(existing.efficiency_pct);
      setBoilTimeMin(existing.boil_time_min);
      setWriteUp(existing.write_up || '');
      setNotes(existing.notes);
      setSpec(existing.recipe_spec);
    } else if (isNew && equipmentList.length > 0 && !equipmentId) {
      const def = equipmentList.find((e) => e.is_default) || equipmentList[0];
      setEquipmentId(def.id);
      setBatchSizeMl(def.batch_size_ml);
      setEfficiencyPct(def.brewhouse_efficiency_pct);
    }
  }, [existing, isNew, equipmentList]);

  useEffect(() => {
    if (!pendingLogoFile) {
      setPendingLogoPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(pendingLogoFile);
    setPendingLogoPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [pendingLogoFile]);

  // Real-time brewing calculation
  useEffect(() => {
    const timer = setTimeout(() => {
      api
        .calculateRecipe({
          recipe_spec: { ...spec, boil_time_min: boilTimeMin },
          batch_size_ml: batchSizeMl,
          efficiency_pct: efficiencyPct,
          equipment_profile_id: equipmentId || null,
        })
        .then(setCalc)
        .catch(() => {});
    }, 180);
    return () => clearTimeout(timer);
  }, [spec, batchSizeMl, efficiencyPct, boilTimeMin, equipmentId]);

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
    if (isNew) {
      setPendingLogoFile(file);
    } else {
      uploadLogoMut.mutate(file);
    }
  };

  const saveMut = useMutation({
    mutationFn: async () => {
      const payload = {
        name: name.trim(),
        author,
        style_name: styleName,
        status,
        equipment_profile_id: equipmentId || null,
        batch_size_ml: batchSizeMl,
        boil_time_min: boilTimeMin,
        efficiency_pct: efficiencyPct,
        recipe_spec: { ...spec, boil_time_min: boilTimeMin },
        write_up: writeUp,
        notes,
        tags: existing?.tags ?? [],
        rating: existing?.rating ?? null,
      };
      if (isNew) {
        const created = await api.createRecipe(payload);
        if (pendingLogoFile) {
          try {
            const withLogo = await api.uploadRecipeLogo(created.id, pendingLogoFile);
            return { recipe: withLogo, logoWarning: null as string | null };
          } catch (err) {
            const msg = err instanceof Error ? err.message : 'Logo upload failed.';
            return {
              recipe: created,
              logoWarning: `Recipe was saved, but logo upload failed (${msg}). You can upload it below.`,
            };
          }
        }
        return { recipe: created, logoWarning: null as string | null };
      }
      const updated = await api.updateRecipe(id!, payload);
      return { recipe: updated, logoWarning: null as string | null };
    },
    onSuccess: ({ recipe: saved, logoWarning }) => {
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: ['recipe', saved.id] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      navigate(`/recipes/${saved.id}`, {
        replace: isNew,
        state: logoWarning ? { logoWarning } : undefined,
      });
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

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          onClick={() => navigate(isNew ? '/recipes' : `/recipes/${id}`)}
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white"
        >
          <ArrowLeft className="w-4 h-4" /> {isNew ? 'Back to My Recipes' : 'Back to Recipe Detail'}
        </button>
        <div className="flex items-center gap-2">
          {!isNew && (
            <button
              onClick={() => deleteMut.mutate()}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-rose-400 hover:bg-rose-500/10 text-sm"
            >
              <Trash2 className="w-4 h-4" /> Delete
            </button>
          )}
          <button
            onClick={() => saveMut.mutate()}
            disabled={saveMut.isPending || !name.trim()}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm"
          >
            <Save className="w-4 h-4" /> {saveMut.isPending ? 'Saving…' : 'Save Recipe'}
          </button>
        </div>
      </div>

      {/* Live Calculated Specs Bar */}
      <div className="bg-slate-900 border border-amber-500/30 rounded-2xl p-4 space-y-3">
        <div className="flex items-center gap-3">
          <SrmSwatch srm={calc?.color_srm} size="lg" />
          <div className="grid grid-cols-3 sm:grid-cols-6 gap-3 flex-1 font-mono text-sm">
            <div><div className="text-[10px] text-slate-400 font-sans">OG</div><div className="font-bold">{calc ? calc.og.toFixed(3) : '—'}</div></div>
            <div><div className="text-[10px] text-slate-400 font-sans">FG</div><div className="font-bold">{calc ? calc.fg.toFixed(3) : '—'}</div></div>
            <div><div className="text-[10px] text-slate-400 font-sans">ABV</div><div className="font-bold text-amber-300">{calc ? `${calc.abv_pct.toFixed(2)}%` : '—'}</div></div>
            <div><div className="text-[10px] text-slate-400 font-sans">IBU</div><div className="font-bold text-emerald-300">{calc ? calc.ibu.toFixed(1) : '—'}</div></div>
            <div><div className="text-[10px] text-slate-400 font-sans">SRM</div><div className="font-bold">{calc ? calc.color_srm.toFixed(1) : '—'}</div></div>
            <div><div className="text-[10px] text-slate-400 font-sans">BU:GU</div><div className="font-bold">{calc ? calc.bu_gu_ratio.toFixed(2) : '—'}</div></div>
          </div>
        </div>
        {calc?.strike_water_ml != null && (
          <div className="pt-2.5 border-t border-slate-800 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-300 font-mono">
            <span>Strike: <strong>{formatVolume(calc.strike_water_ml, prefs)}</strong> @ <strong>{calc.strike_water_temp_c != null ? formatTemp(calc.strike_water_temp_c, prefs) : '—'}</strong></span>
            <span>Sparge: <strong>{formatVolume(calc.sparge_water_ml ?? 0, prefs)}</strong></span>
            <span>Pre-Boil: <strong>{formatVolume(calc.pre_boil_volume_ml ?? 0, prefs)}</strong> ({calc.pre_boil_gravity.toFixed(3)})</span>
          </div>
        )}
      </div>

      {/* Metadata */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Recipe Name</label>
            <input value={name} onChange={(e) => setName(e.target.value)} className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl" />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">BJCP Style</label>
            <input value={styleName} onChange={(e) => setStyleName(e.target.value)} className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl" />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Equipment Profile</label>
            <select
              value={equipmentId}
              onChange={(e) => {
                setEquipmentId(e.target.value);
                const eq = equipmentList.find((x) => x.id === e.target.value);
                if (eq) {
                  setEfficiencyPct(eq.brewhouse_efficiency_pct);
                }
              }}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl"
            >
              {equipmentList.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Status</label>
            <select value={status} onChange={(e) => setStatus(e.target.value as any)} className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl">
              <option value="active">Active</option>
              <option value="house_regular">House Regular</option>
              <option value="seasonal">Seasonal</option>
              <option value="archived">Archived</option>
            </select>
          </div>
          <div className="grid grid-cols-3 gap-2 sm:col-span-2">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Batch ({prefs.unit_system === 'metric' ? 'L' : 'gal'})</label>
              <input
                type="number"
                step="0.25"
                value={prefs.unit_system === 'metric' ? (batchSizeMl / 1000).toFixed(2) : mlToGal(batchSizeMl).toFixed(2)}
                onChange={(e) => {
                  const v = parseFloat(e.target.value) || 5;
                  setBatchSizeMl(prefs.unit_system === 'metric' ? v * 1000 : galToMl(v));
                }}
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Efficiency (%)</label>
              <input type="number" step="1" value={efficiencyPct} onChange={(e) => setEfficiencyPct(parseFloat(e.target.value) || 75)} className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono" />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Boil (min)</label>
              <input type="number" step="5" value={boilTimeMin} onChange={(e) => setBoilTimeMin(parseInt(e.target.value) || 60)} className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono" />
            </div>
          </div>

          {/* Recipe Logo */}
          <div className="sm:col-span-2 pt-2 border-t border-slate-800/80 space-y-2">
            <label className="block text-xs text-slate-400">Recipe Logo</label>
            <div className="flex flex-wrap items-center gap-3">
              <RecipeLogo
                logoUrl={isNew ? pendingLogoPreviewUrl : existing?.logo_url}
                name={name || 'Recipe'}
                srm={calc?.color_srm ?? existing?.color_srm}
                size="lg"
              />
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    ref={logoInputRef}
                    type="file"
                    accept={ALLOWED_LOGO_ACCEPT}
                    onChange={handleLogoFileChange}
                    className="hidden"
                  />
                  <button
                    type="button"
                    disabled={uploadLogoMut.isPending || deleteLogoMut.isPending}
                    onClick={() => logoInputRef.current?.click()}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-xs font-medium text-slate-200 border border-slate-700"
                  >
                    <ImagePlus className="w-3.5 h-3.5 text-amber-400" />
                    {uploadLogoMut.isPending
                      ? 'Uploading…'
                      : (isNew ? pendingLogoFile : existing?.logo_url)
                      ? 'Change Logo'
                      : 'Upload Logo'}
                  </button>
                  {(isNew ? Boolean(pendingLogoFile) : Boolean(existing?.logo_url)) && (
                    <button
                      type="button"
                      disabled={uploadLogoMut.isPending || deleteLogoMut.isPending}
                      onClick={() => {
                        setLogoError(null);
                        if (isNew) {
                          setPendingLogoFile(null);
                        } else {
                          deleteLogoMut.mutate();
                        }
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs text-rose-400 hover:bg-rose-500/10 disabled:opacity-50"
                    >
                      <X className="w-3.5 h-3.5" />
                      {deleteLogoMut.isPending ? 'Removing…' : 'Remove'}
                    </button>
                  )}
                </div>
                <p className="text-[11px] text-slate-500">
                  PNG, JPEG, WebP, or GIF up to 2 MB. Shown on My Recipes cards and Dashboard kegs.
                </p>
              </div>
            </div>
            {logoError && (
              <p className="text-xs text-rose-400">{logoError}</p>
            )}
          </div>

          {/* Short Write-Up */}
          <div className="sm:col-span-2 pt-2 border-t border-slate-800/80 space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <label className="block text-xs text-slate-400">Short Write-Up</label>
              <span className="text-[11px] font-mono text-slate-500">{writeUp.length} / 1000</span>
            </div>
            <textarea
              rows={3}
              maxLength={1000}
              value={writeUp}
              onChange={(e) => setWriteUp(e.target.value)}
              placeholder="Concise description of this beer — aroma, flavor profile, or inspiration…"
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
            />
            <p className="text-[11px] text-slate-500">
              Displayed on the My Recipe Details page — distinct from technical brewing notes below.
            </p>
          </div>
      </div>

      {/* Fermentables */}
      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Fermentables (Lovibond °L)</h2>
          <button
            onClick={() =>
              setSpec({
                ...spec,
                fermentables: [...spec.fermentables, { name: '', amount_g: lbToG(1), color_lovibond: 2.0, potential_sg: 1.036, type: 'grain' }],
              })
            }
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold"
          >
            <Plus className="w-3.5 h-3.5" /> Add Malt
          </button>
        </div>
        <div className="space-y-2">
          {spec.fermentables.length > 0 && (
            <div className="grid grid-cols-12 gap-2 px-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              <span className="col-span-5">Grain / Malt</span>
              <span className="col-span-3">Amount ({prefs.unit_system === 'metric' ? 'kg' : 'lb'})</span>
              <span className="col-span-3">Color (°L)</span>
              <span className="col-span-1" />
            </div>
          )}
          {spec.fermentables.map((f, idx) => (
            <div key={idx} className="grid grid-cols-12 gap-2 items-center">
              <input
                value={f.name}
                onChange={(e) => {
                  const arr = [...spec.fermentables];
                  arr[idx] = { ...f, name: e.target.value };
                  setSpec({ ...spec, fermentables: arr });
                }}
                placeholder="Malt name"
                className="col-span-5 px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
              <input
                type="number"
                step="0.1"
                value={prefs.unit_system === 'metric' ? (f.amount_g / 1000).toFixed(2) : gToLb(f.amount_g).toFixed(2)}
                onChange={(e) => {
                  const v = parseFloat(e.target.value) || 0;
                  const arr = [...spec.fermentables];
                  arr[idx] = { ...f, amount_g: prefs.unit_system === 'metric' ? v * 1000 : lbToG(v) };
                  setSpec({ ...spec, fermentables: arr });
                }}
                title={prefs.unit_system === 'metric' ? 'kg' : 'lb'}
                className="col-span-3 px-2.5 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
              />
              <input
                type="number"
                step="0.5"
                value={f.color_lovibond}
                onChange={(e) => {
                  const arr = [...spec.fermentables];
                  arr[idx] = { ...f, color_lovibond: parseFloat(e.target.value) || 0 };
                  setSpec({ ...spec, fermentables: arr });
                }}
                title="Lovibond °L"
                className="col-span-3 px-2.5 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
              />
              <button
                onClick={() => setSpec({ ...spec, fermentables: spec.fermentables.filter((_, i) => i !== idx) })}
                className="col-span-1 p-2 text-slate-500 hover:text-rose-400"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* Hops */}
      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Hop Schedule</h2>
          <button
            onClick={() =>
              setSpec({
                ...spec,
                hops: [...spec.hops, { name: '', amount_g: ozToG(1), alpha_acid_pct: 6.0, form: 'pellet', use: 'boil', time_min: 15 }],
              })
            }
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold"
          >
            <Plus className="w-3.5 h-3.5" /> Add Hop
          </button>
        </div>
        <div className="space-y-2">
          {spec.hops.length > 0 && (
            <div className="grid grid-cols-12 gap-2 px-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              <span className="col-span-4">Hop Variety</span>
              <span className="col-span-2">Amount ({prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? 'g' : 'oz'})</span>
              <span className="col-span-2">AA %</span>
              <span className="col-span-2">Use</span>
              <span className="col-span-1">Min</span>
              <span className="col-span-1" />
            </div>
          )}
          {spec.hops.map((h, idx) => (
            <div key={idx} className="grid grid-cols-12 gap-2 items-center">
              <input
                value={h.name}
                onChange={(e) => {
                  const arr = [...spec.hops];
                  arr[idx] = { ...h, name: e.target.value };
                  setSpec({ ...spec, hops: arr });
                }}
                placeholder="Hop variety"
                className="col-span-4 px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
              <input
                type="number"
                step="0.1"
                value={prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? h.amount_g.toFixed(1) : gToOz(h.amount_g).toFixed(2)}
                onChange={(e) => {
                  const v = parseFloat(e.target.value) || 0;
                  const arr = [...spec.hops];
                  arr[idx] = { ...h, amount_g: prefs.unit_system === 'metric' || prefs.hop_unit === 'g' ? v : ozToG(v) };
                  setSpec({ ...spec, hops: arr });
                }}
                title={prefs.hop_unit === 'g' ? 'g' : 'oz'}
                className="col-span-2 px-2 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
              />
              <input
                type="number"
                step="0.1"
                value={h.alpha_acid_pct}
                onChange={(e) => {
                  const arr = [...spec.hops];
                  arr[idx] = { ...h, alpha_acid_pct: parseFloat(e.target.value) || 0 };
                  setSpec({ ...spec, hops: arr });
                }}
                title="AA%"
                className="col-span-2 px-2 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
              />
              <select
                value={h.use}
                onChange={(e) => {
                  const arr = [...spec.hops];
                  arr[idx] = { ...h, use: e.target.value };
                  setSpec({ ...spec, hops: arr });
                }}
                className="col-span-2 px-2 py-2 bg-slate-950 border border-slate-800 rounded-xl text-xs"
              >
                <option value="first_wort">FWH</option>
                <option value="boil">Boil</option>
                <option value="flameout">Flameout</option>
                <option value="hopstand">Hopstand</option>
                <option value="dry_hop">Dry Hop</option>
              </select>
              <input
                type="number"
                value={h.time_min ?? 0}
                onChange={(e) => {
                  const arr = [...spec.hops];
                  arr[idx] = { ...h, time_min: parseFloat(e.target.value) || 0 };
                  setSpec({ ...spec, hops: arr });
                }}
                title="Minutes"
                className="col-span-1 px-1.5 py-2 bg-slate-950 border border-slate-800 rounded-xl text-xs font-mono"
              />
              <button
                onClick={() => setSpec({ ...spec, hops: spec.hops.filter((_, i) => i !== idx) })}
                className="col-span-1 p-2 text-slate-500 hover:text-rose-400"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* Yeast & Mash/Fermentation */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">Yeast</h2>
            <button
              onClick={() =>
                setSpec({ ...spec, yeasts: [...spec.yeasts, { name: '', amount_count: 1, form: 'dry', attenuation_pct: 75 }] })
              }
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 text-xs font-semibold"
            >
              <Plus className="w-3.5 h-3.5" /> Add Yeast
            </button>
          </div>
          {spec.yeasts.length > 0 && (
            <div className="grid grid-cols-12 gap-2 px-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              <span className="col-span-6">Yeast Strain</span>
              <span className="col-span-2">Pkg</span>
              <span className="col-span-3">Attenuation (%)</span>
              <span className="col-span-1" />
            </div>
          )}
          {spec.yeasts.map((y, idx) => (
            <div key={idx} className="grid grid-cols-12 gap-2 items-center">
              <input
                value={y.name}
                onChange={(e) => {
                  const arr = [...spec.yeasts];
                  arr[idx] = { ...y, name: e.target.value };
                  setSpec({ ...spec, yeasts: arr });
                }}
                placeholder="Yeast name"
                className="col-span-6 px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
              />
              <input
                type="number"
                step="0.5"
                value={y.amount_count}
                onChange={(e) => {
                  const arr = [...spec.yeasts];
                  arr[idx] = { ...y, amount_count: parseFloat(e.target.value) || 1 };
                  setSpec({ ...spec, yeasts: arr });
                }}
                title="Packages"
                className="col-span-2 px-2 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
              />
              <input
                type="number"
                value={y.attenuation_pct}
                onChange={(e) => {
                  const arr = [...spec.yeasts];
                  arr[idx] = { ...y, attenuation_pct: parseFloat(e.target.value) || 75 };
                  setSpec({ ...spec, yeasts: arr });
                }}
                title="Attenuation %"
                className="col-span-3 px-2 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
              />
              <button onClick={() => setSpec({ ...spec, yeasts: spec.yeasts.filter((_, i) => i !== idx) })} className="col-span-1 text-slate-500 hover:text-rose-400">
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </section>

        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
          <h2 className="font-semibold">Mash & Fermentation Targets</h2>
          {spec.mash_steps.length > 0 && (
            <div className="grid grid-cols-3 gap-2 px-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              <span>Step Name</span>
              <span>Temp ({prefs.unit_system === 'metric' ? '°C' : '°F'})</span>
              <span>Time (min)</span>
            </div>
          )}
          {spec.mash_steps.map((m, idx) => (
            <div key={idx} className="grid grid-cols-3 gap-2 text-sm">
              <input
                value={m.name}
                onChange={(e) => {
                  const arr = [...spec.mash_steps];
                  arr[idx] = { ...m, name: e.target.value };
                  setSpec({ ...spec, mash_steps: arr });
                }}
                className="px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl"
              />
              <input
                type="number"
                step="0.5"
                value={prefs.unit_system === 'metric' ? m.target_temp_c.toFixed(1) : cToF(m.target_temp_c).toFixed(1)}
                onChange={(e) => {
                  const v = parseFloat(e.target.value) || 152;
                  const arr = [...spec.mash_steps];
                  arr[idx] = { ...m, target_temp_c: prefs.unit_system === 'metric' ? v : fToC(v) };
                  setSpec({ ...spec, mash_steps: arr });
                }}
                className="px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono"
              />
              <input
                type="number"
                value={m.duration_min}
                onChange={(e) => {
                  const arr = [...spec.mash_steps];
                  arr[idx] = { ...m, duration_min: parseInt(e.target.value) || 60 };
                  setSpec({ ...spec, mash_steps: arr });
                }}
                className="px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono"
              />
            </div>
          ))}
          <textarea
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Brewing notes…"
            className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
          />
        </section>
      </div>
    </div>
  );
}
