import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowDown, ArrowUp, ExternalLink, Pencil, Plus, Trash2, X } from 'lucide-react';
import { api, Vessel } from '../api/client';
import { DEFAULT_UNITS, formatVolume, galToMl } from '../lib/units';

export function EquipmentPage() {
  const qc = useQueryClient();
  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: profiles = [] } = useQuery({ queryKey: ['equipment'], queryFn: api.listEquipment });
  const { data: vessels = [] } = useQuery({ queryKey: ['vessels'], queryFn: api.listVessels });
  const { data: vendors = [] } = useQuery({ queryKey: ['vendors'], queryFn: api.listVendors });
  const { data: recipes = [] } = useQuery({ queryKey: ['recipes'], queryFn: () => api.listRecipes() });

  const recipeNames = Array.from(new Set(recipes.map((r) => r.name))).sort((a, b) =>
    a.localeCompare(b, undefined, { sensitivity: 'base' }),
  );

  // Vessel form state
  const [newVesselCode, setNewVesselCode] = useState('');
  const [newVesselName, setNewVesselName] = useState('');
  const [newVesselType, setNewVesselType] = useState<'fermenter' | 'keg'>('fermenter');
  const [vesselErr, setVesselErr] = useState<string | null>(null);
  const [editingVessel, setEditingVessel] = useState<Vessel | null>(null);

  // Approved Vendor form state
  const [vendorName, setVendorName] = useState('');
  const [vendorUrl, setVendorUrl] = useState('');
  const [vendorPlatform, setVendorPlatform] = useState<'shopify' | 'odoo' | 'custom'>('shopify');
  const [vendorSearchTmpl, setVendorSearchTmpl] = useState('');
  const [vendorErr, setVendorErr] = useState<string | null>(null);

  const addVessel = useMutation({
    mutationFn: () =>
      api.createVessel({
        vessel_code: newVesselCode.trim(),
        name: newVesselName.trim(),
        vessel_type: newVesselType,
        capacity_ml: galToMl(newVesselType === 'keg' ? 5 : 7),
        status: 'available',
        notes: '',
      }),
    onSuccess: () => {
      setNewVesselCode('');
      setNewVesselName('');
      setVesselErr(null);
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
    onError: (e: any) => setVesselErr(e.message),
  });

  const deleteVessel = useMutation({
    mutationFn: api.deleteVessel,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const addVendor = useMutation({
    mutationFn: () =>
      api.createVendor({
        name: vendorName.trim(),
        priority_rank: vendors.length + 1,
        website_url: vendorUrl.trim(),
        search_url_template: vendorSearchTmpl.trim(),
        platform_type: vendorPlatform,
        notes: '',
      }),
    onSuccess: () => {
      setVendorName('');
      setVendorUrl('');
      setVendorSearchTmpl('');
      setVendorErr(null);
      qc.invalidateQueries({ queryKey: ['vendors'] });
    },
    onError: (e: any) => setVendorErr(e.message),
  });

  const reorderVendors = useMutation({
    mutationFn: (ids: string[]) => api.reorderVendors(ids),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['vendors'] }),
  });

  const deleteVendor = useMutation({
    mutationFn: api.deleteVendor,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['vendors'] }),
  });

  function moveVendor(index: number, direction: -1 | 1) {
    const target = index + direction;
    if (target < 0 || target >= vendors.length) return;
    const next = [...vendors];
    const [moved] = next.splice(index, 1);
    next.splice(target, 0, moved);
    reorderVendors.mutate(next.map((v) => v.id));
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Equipment, Vessels & Approved Vendors</h1>
        <p className="text-sm text-slate-400">
          Manage your brewhouse equipment, Fermenters & Kegs, and prioritized Approved Vendors for Inventory & Recipe conversion
        </p>
      </div>

      {/* Approved Vendors (Priority-Ranked) */}
      <section className="bg-slate-900 border border-amber-500/30 rounded-2xl p-5 space-y-4">
        <div>
          <h2 className="font-semibold text-base">Approved Vendors (Priority Order)</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Only products from vendors in this list can be added to Inventory. Antigravity searches and prioritizes vendors from #1 down when converting Library recipes.
          </p>
        </div>

        {vendorErr && (
          <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs">{vendorErr}</div>
        )}

        {/* Add Vendor Form */}
        <div className="grid grid-cols-1 sm:grid-cols-12 gap-2">
          <input
            value={vendorName}
            onChange={(e) => setVendorName(e.target.value)}
            placeholder="Vendor name (e.g. Yakima Valley Hops)"
            className="sm:col-span-3 px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
          />
          <input
            value={vendorUrl}
            onChange={(e) => setVendorUrl(e.target.value)}
            placeholder="Website URL (e.g. https://yakimavalleyhops.com)"
            className="sm:col-span-4 px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
          />
          <select
            value={vendorPlatform}
            onChange={(e) => setVendorPlatform(e.target.value as any)}
            className="sm:col-span-2 px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
            title="Storefront platform for live search & auto-fill"
          >
            <option value="shopify">Shopify</option>
            <option value="odoo">Odoo</option>
            <option value="custom">Custom</option>
          </select>
          <button
            onClick={() => addVendor.mutate()}
            disabled={!vendorName.trim() || !vendorUrl.trim() || addVendor.isPending}
            className="sm:col-span-3 inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm disabled:opacity-50"
          >
            <Plus className="w-4 h-4" /> Add Approved Vendor
          </button>
        </div>

        <input
          value={vendorSearchTmpl}
          onChange={(e) => setVendorSearchTmpl(e.target.value)}
          placeholder="Optional custom search URL template (e.g. https://example.com/search?q={query}) — auto-filled for Shopify & Odoo"
          className="w-full px-3 py-2 bg-slate-950/70 border border-slate-800 rounded-xl text-xs"
        />

        {/* Ranked Vendor List */}
        <div className="space-y-2">
          {vendors.length === 0 ? (
            <div className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-xl p-3">
              No approved vendors configured. Add at least one vendor above to add Inventory items.
            </div>
          ) : (
            vendors.map((v, idx) => (
              <div key={v.id} className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 flex items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <span className="w-7 h-7 rounded-full bg-amber-500/20 border border-amber-500/40 text-amber-300 text-xs flex items-center justify-center font-mono font-bold shrink-0">
                    #{v.priority_rank}
                  </span>
                  <div className="min-w-0">
                    <div className="font-semibold text-sm flex items-center gap-2 flex-wrap">
                      <span>{v.name}</span>
                      <span className="text-[10px] uppercase px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">
                        {v.platform_type}
                      </span>
                    </div>
                    <div className="text-xs text-slate-400 truncate">{v.website_url}</div>
                  </div>
                </div>

                <div className="flex items-center gap-1 shrink-0">
                  <button
                    onClick={() => moveVendor(idx, -1)}
                    disabled={idx === 0 || reorderVendors.isPending}
                    className="p-2 rounded-lg text-slate-400 hover:text-amber-300 hover:bg-slate-800 disabled:opacity-30"
                    title="Increase priority (move up)"
                  >
                    <ArrowUp className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => moveVendor(idx, 1)}
                    disabled={idx === vendors.length - 1 || reorderVendors.isPending}
                    className="p-2 rounded-lg text-slate-400 hover:text-amber-300 hover:bg-slate-800 disabled:opacity-30"
                    title="Decrease priority (move down)"
                  >
                    <ArrowDown className="w-4 h-4" />
                  </button>
                  {v.website_url && (
                    <a
                      href={v.website_url}
                      target="_blank"
                      rel="noreferrer"
                      className="p-2 rounded-lg text-slate-400 hover:text-amber-400 hover:bg-slate-800"
                      title="Open vendor website"
                    >
                      <ExternalLink className="w-4 h-4" />
                    </a>
                  )}
                  <button
                    onClick={() => deleteVendor.mutate(v.id)}
                    className="p-2 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-slate-800"
                    title="Remove approved vendor"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </section>

      {/* Brewhouse Equipment Profile */}
      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
        <h2 className="font-semibold">Brewhouse Equipment Profiles</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {profiles.map((p) => (
            <div key={p.id} className="bg-slate-950/70 border border-slate-800 rounded-xl p-4">
              <div className="flex items-center justify-between">
                <div className="font-semibold text-sm">{p.name}</div>
                {p.is_default && (
                  <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded bg-amber-500/20 text-amber-300">Default</span>
                )}
              </div>
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400 font-mono">
                <span>Batch: {formatVolume(p.batch_size_ml, prefs)}</span>
                <span>BH Eff: {p.brewhouse_efficiency_pct}%</span>
                <span>Mash Eff: {p.mash_efficiency_pct}%</span>
                <span>Boil: {p.boil_time_min}m</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Fermenters & Kegs */}
      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
        <h2 className="font-semibold">Fermenters & Kegs</h2>
        {vesselErr && <div className="text-xs text-rose-300 bg-rose-500/10 rounded-lg p-2.5">{vesselErr}</div>}
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
          <select
            value={newVesselType}
            onChange={(e) => setNewVesselType(e.target.value as any)}
            className="px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
          >
            <option value="fermenter">Fermenter</option>
            <option value="keg">Keg</option>
          </select>
          <input
            value={newVesselCode}
            onChange={(e) => setNewVesselCode(e.target.value)}
            placeholder="ID (e.g. FV-3, KEG-05)"
            className="px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
          />
          <select
            value={newVesselName}
            onChange={(e) => setNewVesselName(e.target.value)}
            aria-label="Vessel description (recipe)"
            className="px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
          >
            <option value="">Empty (no recipe)</option>
            {recipeNames.map((rn) => (
              <option key={rn} value={rn}>{rn}</option>
            ))}
          </select>
          <button
            onClick={() => addVessel.mutate()}
            disabled={!newVesselCode.trim() || addVessel.isPending}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 text-slate-950 font-semibold text-sm disabled:opacity-50"
          >
            <Plus className="w-4 h-4" /> Add Vessel
          </button>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2.5">
          {vessels.map((v) => (
            <div key={v.id} className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="font-mono font-bold text-sm text-amber-300">{v.vessel_code}</div>
                <div className="text-xs text-slate-300 truncate">
                  {v.name ? v.name : <span className="text-slate-500 italic">Empty</span>}
                </div>
                <div className="text-[11px] text-slate-500 capitalize">{v.vessel_type} · {v.status}</div>
              </div>
              <div className="flex items-center gap-0.5 shrink-0">
                <button
                  onClick={() => setEditingVessel(v)}
                  className="text-slate-500 hover:text-amber-400 p-1 rounded-lg hover:bg-slate-800"
                  title="Edit vessel"
                  aria-label={`Edit ${v.vessel_code}`}
                >
                  <Pencil className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => deleteVessel.mutate(v.id)}
                  className="text-slate-600 hover:text-rose-400 p-1 rounded-lg hover:bg-slate-800"
                  title="Delete vessel"
                  aria-label={`Delete ${v.vessel_code}`}
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {editingVessel && (
        <EditVesselModal
          vessel={editingVessel}
          recipeNames={recipeNames}
          onClose={() => setEditingVessel(null)}
        />
      )}
    </div>
  );
}

function EditVesselModal({
  vessel,
  recipeNames,
  onClose,
}: {
  vessel: Vessel;
  recipeNames: string[];
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [editCode, setEditCode] = useState(vessel.vessel_code);
  const [editName, setEditName] = useState(vessel.name || '');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const hasUnlistedCurrentName = Boolean(vessel.name && !recipeNames.includes(vessel.name));

  const saveMut = useMutation({
    mutationFn: () =>
      api.updateVessel(vessel.id, {
        vessel_code: editCode.trim(),
        name: editName.trim(),
        vessel_type: vessel.vessel_type,
        capacity_ml: vessel.capacity_ml,
        status: vessel.status,
        tap_slot: vessel.tap_slot ?? null,
        notes: vessel.notes ?? '',
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onClose();
    },
    onError: (e: any) => setErrorMsg(e.message),
  });

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-slate-900 border border-slate-700 w-full sm:max-w-md rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h2 className="font-bold text-lg">Edit Vessel</h2>
            <p className="text-xs text-slate-400 capitalize">{vessel.vessel_type} · {vessel.status}</p>
          </div>
          <button onClick={onClose} className="p-2 text-slate-400 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-4 text-sm">
          {errorMsg && <div className="p-3 rounded-xl bg-rose-500/15 text-rose-300 text-xs">{errorMsg}</div>}

          <div>
            <label className="block text-xs text-slate-300 mb-1">ID</label>
            <input
              value={editCode}
              onChange={(e) => setEditCode(e.target.value)}
              placeholder="e.g. FV-1, KEG-01"
              className="w-full px-3 py-2.5 bg-slate-950 border border-slate-700 rounded-xl font-mono text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-300 mb-1">Description (My Recipe)</label>
            <select
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
              className="w-full px-3 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-sm"
            >
              <option value="">Empty (no recipe)</option>
              {hasUnlistedCurrentName && (
                <option value={vessel.name}>{vessel.name} (current)</option>
              )}
              {recipeNames.map((rn) => (
                <option key={rn} value={rn}>{rn}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-slate-800 flex justify-end gap-2">
          <button onClick={onClose} className="px-4 py-2.5 rounded-xl text-sm text-slate-300 hover:bg-slate-800">
            Cancel
          </button>
          <button
            onClick={() => saveMut.mutate()}
            disabled={saveMut.isPending || !editCode.trim()}
            className="px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-semibold text-sm"
          >
            {saveMut.isPending ? 'Saving…' : 'Save Changes'}
          </button>
        </div>
      </div>
    </div>
  );
}
