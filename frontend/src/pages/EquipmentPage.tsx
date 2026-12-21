import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowDown, ArrowUp, ExternalLink, Plus, Trash2 } from 'lucide-react';
import { api } from '../api/client';
import { DEFAULT_UNITS, formatVolume, galToMl } from '../lib/units';

export function EquipmentPage() {
  const qc = useQueryClient();
  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: profiles = [] } = useQuery({ queryKey: ['equipment'], queryFn: api.listEquipment });
  const { data: vessels = [] } = useQuery({ queryKey: ['vessels'], queryFn: api.listVessels });
  const { data: locations = [] } = useQuery({ queryKey: ['locations'], queryFn: api.listLocations });
  const { data: vendors = [] } = useQuery({ queryKey: ['vendors'], queryFn: api.listVendors });

  // Vessel form state
  const [newVesselCode, setNewVesselCode] = useState('');
  const [newVesselName, setNewVesselName] = useState('');
  const [newVesselType, setNewVesselType] = useState<'fermenter' | 'keg'>('fermenter');

  // Location form state
  const [newLocName, setNewLocName] = useState('');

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
        name: newVesselName.trim() || newVesselCode.trim(),
        vessel_type: newVesselType,
        capacity_ml: galToMl(newVesselType === 'keg' ? 5 : 7),
        status: 'available',
        notes: '',
      }),
    onSuccess: () => {
      setNewVesselCode('');
      setNewVesselName('');
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const deleteVessel = useMutation({
    mutationFn: api.deleteVessel,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const addLocation = useMutation({
    mutationFn: () =>
      api.createLocation({
        name: newLocName.trim(),
        sort_order: (locations.length + 1) * 10,
        zone: '',
        notes: '',
      }),
    onSuccess: () => {
      setNewLocName('');
      qc.invalidateQueries({ queryKey: ['locations'] });
    },
  });

  const deleteLocation = useMutation({
    mutationFn: api.deleteLocation,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['locations'] }),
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
          Manage your brewhouse profiles, Fermenters & Kegs, storage locations, and prioritized Approved Vendors for Inventory & Recipe conversion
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

      {/* Equipment Profiles */}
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

      {/* Vessels (Fermenters & Kegs) & Storage Locations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h2 className="font-semibold">Fermenters & Kegs</h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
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
              placeholder="ID (FV-3, KEG-05)"
              className="px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm font-mono"
            />
            <button
              onClick={() => addVessel.mutate()}
              disabled={!newVesselCode.trim()}
              className="inline-flex items-center justify-center gap-1 px-3 py-2 rounded-xl bg-amber-500 text-slate-950 font-semibold text-sm disabled:opacity-50"
            >
              <Plus className="w-4 h-4" /> Add
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            {vessels.map((v) => (
              <div key={v.id} className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-mono font-bold text-sm text-amber-300">{v.vessel_code}</div>
                  <div className="text-xs text-slate-300 truncate">{v.name}</div>
                  <div className="text-[11px] text-slate-500 capitalize">{v.vessel_type} · {v.status}</div>
                </div>
                <button onClick={() => deleteVessel.mutate(v.id)} className="text-slate-600 hover:text-rose-400 p-1">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </section>

        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
          <h2 className="font-semibold">Storage Location Presets (Optional Walk-Order)</h2>
          <div className="flex gap-2">
            <input
              value={newLocName}
              onChange={(e) => setNewLocName(e.target.value)}
              placeholder="Location name (e.g. Grain Bin #3)"
              className="flex-1 px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
            />
            <button
              onClick={() => addLocation.mutate()}
              disabled={!newLocName.trim()}
              className="px-3.5 py-2 rounded-xl bg-amber-500 text-slate-950 font-semibold text-sm disabled:opacity-50"
            >
              Add
            </button>
          </div>
          <div className="space-y-1.5">
            {locations.map((l) => (
              <div key={l.id} className="bg-slate-950/60 border border-slate-800 rounded-xl px-3 py-2 flex items-center justify-between text-sm">
                <span>{l.name}</span>
                <button onClick={() => deleteLocation.mutate(l.id)} className="text-slate-500 hover:text-rose-400 p-1">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
