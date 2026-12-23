import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Droplets, RotateCcw, Save } from 'lucide-react';
import { api, AppSettings, WaterEquationsSettings } from '../api/client';
import { cToF, fToC, G_PER_LB, galToMl, ML_PER_GAL, mlToGal } from '../lib/units';

const ML_PER_QT = ML_PER_GAL / 4;

const DEFAULT_WATER_EQUATIONS: WaterEquationsSettings = {
  trub_chiller_loss_ml: 2839.06, // 0.75 gal
  boil_off_rate_ml_hr: 4542.49, // 1.20 gal/hr
  mash_tun_deadspace_ml: 3500.0, // 0.92 gal
  grain_absorption_ml_g: 1.0, // ~0.12 gal/lb
  water_to_grist_ml_g: 2.8, // ~1.34 qt/lb
  grain_temp_c: 20.0, // 68.0 °F
  strike_temp_constant: 0.2,
  sparge_temp_c: 76.67, // 170.0 °F
  no_sparge: false,
};

function mlPerGToGalPerLb(v: number): number {
  return (v * G_PER_LB) / ML_PER_GAL;
}
function galPerLbToMlPerG(v: number): number {
  return (v * ML_PER_GAL) / G_PER_LB;
}
function mlPerGToQtPerLb(v: number): number {
  return (v * G_PER_LB) / ML_PER_QT;
}
function qtPerLbToMlPerG(v: number): number {
  return (v * ML_PER_QT) / G_PER_LB;
}

export function SettingsPage() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });

  const [unitSystem, setUnitSystem] = useState<'imperial' | 'metric' | 'hybrid'>('imperial');
  const [hopUnit, setHopUnit] = useState<'oz' | 'g'>('oz');
  const [colorUnit, setColorUnit] = useState<'lovibond' | 'ebc'>('lovibond');
  const [breweryName, setBreweryName] = useState('Big Trees Brewing');
  const [bfUserId, setBfUserId] = useState('');
  const [bfApiKey, setBfApiKey] = useState('');
  const [ahaUsername, setAhaUsername] = useState('');
  const [ahaPassword, setAhaPassword] = useState('');
  const [waterEq, setWaterEq] = useState<WaterEquationsSettings>(DEFAULT_WATER_EQUATIONS);
  const [savedBanner, setSavedBanner] = useState(false);

  useEffect(() => {
    if (data) {
      setUnitSystem(data.units.unit_system);
      setHopUnit(data.units.hop_unit);
      setColorUnit(data.units.color_unit);
      setBreweryName(data.brewery.name || 'Big Trees Brewing');
      setBfUserId(data.brewfather.user_id || '');
      setAhaUsername(data.aha?.username || '');
      if (data.water_equations) {
        setWaterEq({ ...DEFAULT_WATER_EQUATIONS, ...data.water_equations });
      }
    }
  }, [data]);

  const isMetric = unitSystem === 'metric';

  const saveMut = useMutation({
    mutationFn: () => {
      const payload: AppSettings = {
        units: { unit_system: unitSystem, hop_unit: hopUnit, color_unit: colorUnit, gravity_unit: 'sg' },
        brewery: { name: breweryName, default_author: breweryName },
        brewfather: { user_id: bfUserId, ...(bfApiKey ? { api_key: bfApiKey } : {}) },
        aha: { username: ahaUsername, ...(ahaPassword ? { password: ahaPassword } : {}) },
        water_equations: waterEq,
      };
      return api.updateSettings(payload);
    },
    onSuccess: () => {
      setBfApiKey('');
      setAhaPassword('');
      setSavedBanner(true);
      setTimeout(() => setSavedBanner(false), 3000);
      qc.invalidateQueries({ queryKey: ['settings'] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
    },
  });

  const trubDisplay = isMetric ? (waterEq.trub_chiller_loss_ml / 1000).toFixed(2) : mlToGal(waterEq.trub_chiller_loss_ml).toFixed(2);
  const boilOffDisplay = isMetric ? (waterEq.boil_off_rate_ml_hr / 1000).toFixed(2) : mlToGal(waterEq.boil_off_rate_ml_hr).toFixed(2);
  const deadspaceDisplay = isMetric ? (waterEq.mash_tun_deadspace_ml / 1000).toFixed(2) : mlToGal(waterEq.mash_tun_deadspace_ml).toFixed(2);
  const absorptionDisplay = isMetric ? waterEq.grain_absorption_ml_g.toFixed(2) : mlPerGToGalPerLb(waterEq.grain_absorption_ml_g).toFixed(3);
  const ratioDisplay = isMetric ? waterEq.water_to_grist_ml_g.toFixed(2) : mlPerGToQtPerLb(waterEq.water_to_grist_ml_g).toFixed(2);
  const grainTempDisplay = isMetric ? waterEq.grain_temp_c.toFixed(1) : cToF(waterEq.grain_temp_c).toFixed(1);
  const spargeTempDisplay = isMetric ? waterEq.sparge_temp_c.toFixed(1) : cToF(waterEq.sparge_temp_c).toFixed(1);

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="text-sm text-slate-400">
          Display units, water calculation equations, Brewfather API sync credentials, and database backups
        </p>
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

      {/* Water Calculation Equations & Parameters */}
      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-semibold flex items-center gap-2">
              <Droplets className="w-4 h-4 text-cyan-400" /> Water Calculation Equations
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Adjust the brewing water constants used to calculate Strike Water, Sparge Water, Pre-Boil Volume, and Strike Temperature.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setWaterEq(DEFAULT_WATER_EQUATIONS)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-300"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Reset Defaults
          </button>
        </div>

        {/* Equation Reference Sheet */}
        <div className="bg-slate-950/80 border border-slate-800 rounded-xl p-3.5 space-y-1.5 font-mono text-xs text-slate-300">
          <div className="flex flex-wrap justify-between gap-2">
            <span className="text-slate-400">1. Post-Boil</span>
            <span>
              Batch Size + <span className="text-cyan-300">{trubDisplay} {isMetric ? 'L' : 'gal'}</span>
            </span>
          </div>
          <div className="flex flex-wrap justify-between gap-2">
            <span className="text-slate-400">2. Pre-Boil</span>
            <span>
              Post-Boil + (<span className="text-cyan-300">{boilOffDisplay} {isMetric ? 'L/hr' : 'gal/hr'}</span> × Boil Time / 60)
            </span>
          </div>
          <div className="flex flex-wrap justify-between gap-2">
            <span className="text-slate-400">3. Grain Absorption</span>
            <span>
              Mashed Grain × <span className="text-cyan-300">{absorptionDisplay} {isMetric ? 'L/kg' : 'gal/lb'}</span>
            </span>
          </div>
          <div className="flex flex-wrap justify-between gap-2">
            <span className="text-slate-400">4. Total Water</span>
            <span>Pre-Boil + Grain Absorption</span>
          </div>
          <div className="flex flex-wrap justify-between gap-2">
            <span className="text-slate-400">5. Strike Water</span>
            <span>
              {waterEq.no_sparge ? (
                <span className="text-amber-300">Total Water (No-Sparge Full Volume)</span>
              ) : (
                <>
                  min(Total Water, Mashed Grain × <span className="text-cyan-300">{ratioDisplay} {isMetric ? 'L/kg' : 'qt/lb'}</span> +{' '}
                  <span className="text-cyan-300">{deadspaceDisplay} {isMetric ? 'L' : 'gal'}</span>)
                </>
              )}
            </span>
          </div>
          <div className="flex flex-wrap justify-between gap-2">
            <span className="text-slate-400">6. Sparge Water</span>
            <span>{waterEq.no_sparge ? '0' : 'max(0, Total Water − Strike Water)'}</span>
          </div>
          <div className="flex flex-wrap justify-between gap-2">
            <span className="text-slate-400">7. Strike Temp</span>
            <span>
              (<span className="text-cyan-300">{waterEq.strike_temp_constant.toFixed(2)}</span> / R<sub>qt/lb</sub>) × (T<sub>mash</sub> −{' '}
              <span className="text-cyan-300">{grainTempDisplay}{isMetric ? '°C' : '°F'}</span>) + T<sub>mash</sub>
            </span>
          </div>
        </div>

        {/* Editable Parameters */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-sm">
          <div>
            <label className="block text-xs text-slate-400 mb-1">
              Trub / Chiller Loss ({isMetric ? 'L' : 'gal'})
            </label>
            <input
              type="number"
              step="0.05"
              min="0"
              value={trubDisplay}
              onChange={(e) => {
                const v = Math.max(0, parseFloat(e.target.value) || 0);
                setWaterEq((w) => ({ ...w, trub_chiller_loss_ml: isMetric ? v * 1000 : galToMl(v) }));
              }}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1">
              Boil-Off Rate ({isMetric ? 'L/hr' : 'gal/hr'})
            </label>
            <input
              type="number"
              step="0.05"
              min="0"
              value={boilOffDisplay}
              onChange={(e) => {
                const v = Math.max(0, parseFloat(e.target.value) || 0);
                setWaterEq((w) => ({ ...w, boil_off_rate_ml_hr: isMetric ? v * 1000 : galToMl(v) }));
              }}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1">
              Grain Absorption ({isMetric ? 'L/kg' : 'gal/lb'})
            </label>
            <input
              type="number"
              step={isMetric ? '0.05' : '0.005'}
              min="0"
              value={absorptionDisplay}
              onChange={(e) => {
                const v = Math.max(0, parseFloat(e.target.value) || 0);
                setWaterEq((w) => ({ ...w, grain_absorption_ml_g: isMetric ? v : galPerLbToMlPerG(v) }));
              }}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1">
              Water-to-Grist ({isMetric ? 'L/kg' : 'qt/lb'})
            </label>
            <input
              type="number"
              step="0.05"
              min="0.5"
              value={ratioDisplay}
              onChange={(e) => {
                const v = Math.max(0.5, parseFloat(e.target.value) || 0.5);
                setWaterEq((w) => ({ ...w, water_to_grist_ml_g: isMetric ? v : qtPerLbToMlPerG(v) }));
              }}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1">
              Mash Tun Deadspace ({isMetric ? 'L' : 'gal'})
            </label>
            <input
              type="number"
              step="0.05"
              min="0"
              value={deadspaceDisplay}
              onChange={(e) => {
                const v = Math.max(0, parseFloat(e.target.value) || 0);
                setWaterEq((w) => ({ ...w, mash_tun_deadspace_ml: isMetric ? v * 1000 : galToMl(v) }));
              }}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1">
              Room Grain Temp ({isMetric ? '°C' : '°F'})
            </label>
            <input
              type="number"
              step="0.5"
              value={grainTempDisplay}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v)) {
                  setWaterEq((w) => ({ ...w, grain_temp_c: isMetric ? v : fToC(v) }));
                }
              }}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1">
              Default Sparge Temp ({isMetric ? '°C' : '°F'})
            </label>
            <input
              type="number"
              step="0.5"
              value={spargeTempDisplay}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v)) {
                  setWaterEq((w) => ({ ...w, sparge_temp_c: isMetric ? v : fToC(v) }));
                }
              }}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono text-sm"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1">
              Palmer Strike Constant
            </label>
            <input
              type="number"
              step="0.01"
              min="0"
              value={waterEq.strike_temp_constant}
              onChange={(e) => {
                const v = Math.max(0, parseFloat(e.target.value) || 0);
                setWaterEq((w) => ({ ...w, strike_temp_constant: v }));
              }}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl font-mono text-sm"
            />
          </div>
        </div>

        <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={waterEq.no_sparge}
            onChange={(e) => setWaterEq((w) => ({ ...w, no_sparge: e.target.checked }))}
            className="rounded border-slate-700 bg-slate-950 accent-amber-500"
          />
          No-Sparge Mode (use full Total Water as Strike Water, Sparge = 0)
        </label>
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

      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
        <div>
          <h2 className="font-semibold">AHA Member Credentials (Server-Side Only)</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Stored locally in SQLite and never exposed to the browser. Used automatically only when importing a member-only American Homebrewers Association recipe URL into your Recipe Library.
          </p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">AHA Username / Email</label>
            <input
              value={ahaUsername}
              onChange={(e) => setAhaUsername(e.target.value)}
              autoComplete="off"
              placeholder="member@example.com"
              className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">
              AHA Password {data?.aha?.has_password ? '(Saved — enter new to replace)' : ''}
            </label>
            <input
              type="password"
              value={ahaPassword}
              onChange={(e) => setAhaPassword(e.target.value)}
              autoComplete="new-password"
              placeholder="••••••••"
              className="w-full px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm"
            />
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
