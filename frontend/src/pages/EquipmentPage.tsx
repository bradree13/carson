import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ExternalLink, Plus, Trash2 } from 'lucide-react';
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

  const [newVesselCode, setNewVesselCode] = useState('');
  const [newVesselName, setNewVesselName] = useState('');
  const [newVesselType, setNewVesselType] = useState<'fermenter' | 'keg'>('fermenter');
  const [newLocName, setNewLocName] = useState('');
  const [newLocZone, setNewLocZone] = useState('');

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
        zone: newLocZone.trim(),
        notes: '',
      }),
    onSuccess: () => {
      setNewLocName('');
      setNewLocZone('');
      qc.invalidateQueries({ queryKey: ['locations'] });
    },
  });

  const deleteLocation = useMutation({
    mutationFn: api.deleteLocation,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['locations'] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Equipment, Vessels & Vendors</h1>
        <p className="text-sm text-slate-400">Brewhouse profiles, Fermenter & Keg IDs, Storage Locations, and Preferred Vendors</p>
      </div>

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

      {/* Vessels (Fermenters & Kegs) */}
      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
        <h2 className="font-semibold">Fermenters & Kegs</h2>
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
          <input
            value={newVesselName}
            onChange={(e) => setNewVesselName(e.target.value)}
            placeholder="Description"
            className="px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-sm"
          />
          <button
            onClick={() => addVessel.mutate()}
            disabled={!newVesselCode.trim()}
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

      {/* Storage Locations & Preferred Vendors */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
          <h2 className="font-semibold">Storage Locations (Prep Walk-Order)</h2>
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

        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
          <h2 className="font-semibold">Preferred Vendors (Ranked Priority)</h2>
          <div className="space-y-2">
            {vendors.map((v) => (
              <div key={v.id} className="bg-slate-950/60 border border-slate-800 rounded-xl p-3 flex items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-sm flex items-center gap-2">
                    <span className="w-5 h-5 rounded-full bg-amber-500/20 text-amber-300 text-xs flex items-center justify-center font-mono">
                      {v.priority_rank}
                    </span>
                    {v.name}
                    <span className="text-[10px] uppercase px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">{v.platform_type}</span>
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5">{v.website_url}</div>
                </div>
                {v.website_url && (
                  <a href={v.website_url} target="_blank" rel="noreferrer" className="text-amber-400 p-2">
                    <ExternalLink className="w-4 h-4" />
                  </a>
                )}
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
