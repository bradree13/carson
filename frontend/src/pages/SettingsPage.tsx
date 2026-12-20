import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Save } from 'lucide-react';
import { api, AppSettings } from '../api/client';

export function SettingsPage() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });

  const [unitSystem, setUnitSystem] = useState<'imperial' | 'metric' | 'hybrid'>('imperial');
  const [hopUnit, setHopUnit] = useState<'oz' | 'g'>('oz');
  const [colorUnit, setColorUnit] = useState<'lovibond' | 'ebc'>('lovibond');
  const [breweryName, setBreweryName] = useState('Big Trees Brewing');
  const [bfUserId, setBfUserId] = useState('');
  const [bfApiKey, setBfApiKey] = useState('');
  const [savedBanner, setSavedBanner] = useState(false);

  useEffect(() => {
    if (data) {
      setUnitSystem(data.units.unit_system);
      setHopUnit(data.units.hop_unit);
      setColorUnit(data.units.color_unit);
      setBreweryName(data.brewery.name || 'Big Trees Brewing');
      setBfUserId(data.brewfather.user_id || '');
    }
  }, [data]);

  const saveMut = useMutation({
    mutationFn: () => {
      const payload: AppSettings = {
        units: { unit_system: unitSystem, hop_unit: hopUnit, color_unit: colorUnit, gravity_unit: 'sg' },
        brewery: { name: breweryName, default_author: breweryName },
        brewfather: { user_id: bfUserId, ...(bfApiKey ? { api_key: bfApiKey } : {}) },
      };
      return api.updateSettings(payload);
    },
    onSuccess: () => {
      setBfApiKey('');
      setSavedBanner(true);
      setTimeout(() => setSavedBanner(false), 3000);
      qc.invalidateQueries({ queryKey: ['settings'] });
    },
  });

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="text-sm text-slate-400">Display units, Brewfather API sync credentials, and database backups</p>
      </div>

      {savedBanner && (
        <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-sm">
          Settings saved!
        </div>
      )}

      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
        <h2 className="font-semibold">Brewery & Display Units</h2>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Brewery Name</label>
          <input value={breweryName} onChange={(e) => setBreweryName(e.target.value)} className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm" />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Unit System</label>
            <select value={unitSystem} onChange={(e) => setUnitSystem(e.target.value as any)} className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm">
              <option value="imperial">US Imperial (lb, gal, °F)</option>
              <option value="metric">Metric (kg, L, °C)</option>
              <option value="hybrid">Hybrid</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Hop Weight Display</label>
            <select value={hopUnit} onChange={(e) => setHopUnit(e.target.value as any)} className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm">
              <option value="oz">Ounces (oz)</option>
              <option value="g">Grams (g)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Malt Color Display</label>
            <select value={colorUnit} onChange={(e) => setColorUnit(e.target.value as any)} className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm">
              <option value="lovibond">Lovibond (°L)</option>
              <option value="ebc">EBC</option>
            </select>
          </div>
        </div>
      </section>

      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
        <div>
          <h2 className="font-semibold">Brewfather API Credentials (Server-Side Only)</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Stored locally in SQLite and never exposed to the browser. Used for one-click recipe and inventory migration.
          </p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Brewfather User ID</label>
            <input value={bfUserId} onChange={(e) => setBfUserId(e.target.value)} className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm" />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">
              API Key {data?.brewfather?.has_api_key ? '(Saved — enter new to replace)' : ''}
            </label>
            <input type="password" value={bfApiKey} onChange={(e) => setBfApiKey(e.target.value)} placeholder="••••••••" className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm" />
          </div>
        </div>
        <button
          onClick={() => saveMut.mutate()}
          disabled={saveMut.isPending}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm"
        >
          <Save className="w-4 h-4" /> Save Settings
        </button>
      </section>

      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="font-semibold">Database Backup</h2>
          <p className="text-xs text-slate-400">Download a consistent snapshot of your SQLite database.</p>
        </div>
        <a
          href="/api/v1/backup/download"
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium shrink-0"
        >
          <Download className="w-4 h-4 text-amber-400" /> Download carson.db
        </a>
      </section>
    </div>
  );
}
