import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowRight,
  Calendar,
  Plus,
  Radio,
  Thermometer,
  Trash2,
} from 'lucide-react';
import { api, getLocalDateIso, type BatchDetail, type FermentationReading } from '../../api/client';
import { cToF, fToC, formatMass, formatTemp, type UnitPrefs } from '../../lib/units';

interface Props {
  batch: BatchDetail;
  prefs: UnitPrefs;
  onGoToKeg: () => void;
  onNotify: (kind: 'ok' | 'err', msg: string) => void;
}

function daysBetween(startIso?: string | null): number {
  if (!startIso) return 0;
  const start = new Date(`${startIso.slice(0, 10)}T00:00:00`);
  const now = new Date();
  return Math.max(0, Math.floor((now.getTime() - start.getTime()) / (24 * 60 * 60 * 1000)));
}

function addDaysIso(startIso: string, days: number): string {
  const d = new Date(`${startIso.slice(0, 10)}T00:00:00`);
  d.setDate(d.getDate() + Math.round(days));
  return getLocalDateIso(d);
}

function GravityChart({ readings, prefs }: { readings: FermentationReading[]; prefs: UnitPrefs }) {
  const withGrav = readings.filter((r) => r.gravity_sg != null);
  if (withGrav.length < 2) {
    return (
      <div className="text-xs text-slate-500 py-6 text-center bg-slate-950/50 rounded-xl border border-slate-800">
        Log at least 2 gravity readings to render the fermentation curve.
      </div>
    );
  }

  const width = 560;
  const height = 180;
  const padX = 46;
  const padY = 20;

  const gravs = withGrav.map((r) => r.gravity_sg as number);
  const minG = Math.min(...gravs) - 0.004;
  const maxG = Math.max(...gravs) + 0.004;
  const rangeG = Math.max(0.01, maxG - minG);

  const pts = withGrav.map((r, i) => {
    const x = padX + (i / (withGrav.length - 1)) * (width - padX * 2);
    const y = padY + (1 - ((r.gravity_sg as number) - minG) / rangeG) * (height - padY * 2);
    return { x, y, r };
  });

  const pathD = pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');

  return (
    <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 overflow-x-auto">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-44 min-w-[320px]">
        {[0, 0.5, 1].map((frac) => {
          const y = padY + frac * (height - padY * 2);
          const gLabel = (maxG - frac * rangeG).toFixed(3);
          return (
            <g key={frac}>
              <line x1={padX} y1={y} x2={width - padX} y2={y} stroke="#1e293b" strokeDasharray="3 3" />
              <text x={4} y={y + 4} fill="#94a3b8" fontSize="10" fontFamily="monospace">
                {gLabel}
              </text>
            </g>
          );
        })}
        <path d={pathD} fill="none" stroke="#c084fc" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        {pts.map((p, i) => (
          <g key={i}>
            <circle cx={p.x} cy={p.y} r="4.5" fill="#a855f7" stroke="#0f172a" strokeWidth="1.5">
              <title>
                {p.r.recorded_at.slice(0, 10)}: {p.r.gravity_sg?.toFixed(3)} SG
                {p.r.temperature_c != null ? ` · ${formatTemp(p.r.temperature_c, prefs)}` : ''}
              </title>
            </circle>
          </g>
        ))}
      </svg>
    </div>
  );
}

export function FermentationTab({ batch, prefs, onGoToKeg, onNotify }: Props) {
  const qc = useQueryClient();
  const { data: vessels = [] } = useQuery({ queryKey: ['vessels'], queryFn: api.listVessels });
  const fermenters = useMemo(() => vessels.filter((v) => v.vessel_type === 'fermenter'), [vessels]);

  const defaultTempC = batch.target_ferm_temp_c ?? batch.brew_day_plan.pitch_temp_c ?? 19.44;

  // Start fermentation form state
  const [editingFerm, setEditingFerm] = useState(false);
  const [selectedFvId, setSelectedFvId] = useState(
    batch.fermenter_vessel_id || fermenters.find((v) => v.status === 'available')?.id || '',
  );
  const [startDate, setStartDate] = useState(
    batch.fermentation_started_at ? batch.fermentation_started_at.slice(0, 10) : getLocalDateIso(),
  );
  const [targetTempInput, setTargetTempInput] = useState(() =>
    prefs.unit_system === 'metric' ? defaultTempC.toFixed(1) : cToF(defaultTempC).toFixed(1),
  );
  const [ogInput, setOgInput] = useState(
    batch.actual_og != null ? String(batch.actual_og) : batch.target_og != null ? String(batch.target_og) : '',
  );

  // New reading form state
  const [readGrav, setReadGrav] = useState('');
  const [readTemp, setReadTemp] = useState('');
  const [readNotes, setReadNotes] = useState('');

  const startFermMutation = useMutation({
    mutationFn: () => {
      const tVal = parseFloat(targetTempInput);
      const tempC = Number.isFinite(tVal) ? (prefs.unit_system === 'metric' ? tVal : fToC(tVal)) : null;
      const ogVal = parseFloat(ogInput);
      return api.startFermentation(batch.id, {
        fermenter_vessel_id: selectedFvId,
        fermentation_started_at: startDate,
        target_ferm_temp_c: tempC,
        actual_og: Number.isFinite(ogVal) ? ogVal : null,
      });
    },
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setEditingFerm(false);
      onNotify('ok', `Fermentation active in ${updated.fermenter_code_snapshot}.`);
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to start fermentation.'),
  });

  const addReadingMutation = useMutation({
    mutationFn: () => {
      const rawG = parseFloat(readGrav);
      let sg: number | null = null;
      if (Number.isFinite(rawG)) {
        // Auto-convert °Plato if user enters Plato > 1.5
        sg = rawG > 1.5 ? Number((1 + rawG / (258.6 - (rawG / 258.2) * 227.1)).toFixed(4)) : rawG;
      }
      const rawT = parseFloat(readTemp);
      const tempC = Number.isFinite(rawT) ? (prefs.unit_system === 'metric' ? rawT : fToC(rawT)) : null;
      return api.addFermentationReading(batch.id, {
        gravity_sg: sg,
        temperature_c: tempC,
        source: 'manual',
        notes: readNotes,
      });
    },
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setReadGrav('');
      setReadTemp('');
      setReadNotes('');
      onNotify('ok', 'Fermentation reading logged.');
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to log reading.'),
  });

  const deleteReadingMutation = useMutation({
    mutationFn: (readingId: string) => api.deleteFermentationReading(batch.id, readingId),
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
    },
  });

  const hasStarted = Boolean(batch.fermentation_started_at || ['fermenting', 'serving', 'completed'].includes(batch.status));
  const elapsedDays = daysBetween(batch.fermentation_started_at);
  const fermSteps = batch.brew_day_plan.fermentation_schedule;
  const totalFermDays = Math.max(
    1,
    Math.round(fermSteps.reduce((acc, s) => acc + (s.duration_days || 0), 0)),
  );

  // Determine current active fermentation step
  let currentStep = fermSteps[0];
  let cum = 0;
  for (const s of fermSteps) {
    cum += s.duration_days || 0;
    if (elapsedDays <= cum) {
      currentStep = s;
      break;
    }
    currentStep = s;
  }

  const latestReading = batch.readings.length > 0 ? batch.readings[batch.readings.length - 1] : null;
  const tempUnit = prefs.unit_system === 'metric' ? '°C' : '°F';

  return (
    <div className="space-y-5">
      {/* Start / Edit Fermentation Panel */}
      {(!hasStarted || editingFerm) && (
        <section className="bg-slate-900 border border-purple-500/40 rounded-2xl p-5 space-y-4">
          <div>
            <h2 className="font-semibold text-lg text-slate-100 flex items-center gap-2">
              <Thermometer className="w-5 h-5 text-purple-400" />
              Start Fermentation
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Assign an available Fermenter vessel and record the fermentation start date.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs uppercase text-slate-400 mb-1">Fermenter ID *</label>
              <select
                value={selectedFvId}
                onChange={(e) => setSelectedFvId(e.target.value)}
                className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
              >
                <option value="">Select fermenter…</option>
                {fermenters.map((fv) => (
                  <option key={fv.id} value={fv.id} disabled={fv.status !== 'available' && fv.id !== batch.fermenter_vessel_id}>
                    {fv.vessel_code} ({fv.name || 'Fermenter'}) — {fv.status}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs uppercase text-slate-400 mb-1">Start Date *</label>
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs uppercase text-slate-400 mb-1">Target Temp ({tempUnit})</label>
              <input
                type="number"
                step="0.5"
                value={targetTempInput}
                onChange={(e) => setTargetTempInput(e.target.value)}
                className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs uppercase text-slate-400 mb-1">Actual OG (SG)</label>
              <input
                type="number"
                step="0.001"
                value={ogInput}
                onChange={(e) => setOgInput(e.target.value)}
                className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-slate-100"
              />
            </div>
          </div>

          <button
            type="button"
            disabled={!selectedFvId || startFermMutation.isPending}
            onClick={() => startFermMutation.mutate()}
            className="px-5 py-3 min-h-[48px] rounded-xl bg-purple-500 hover:bg-purple-400 disabled:opacity-40 text-slate-950 font-bold text-sm"
          >
            {startFermMutation.isPending ? 'Saving…' : editingFerm ? 'Update Fermenter & Start Date' : 'Assign Fermenter & Start Fermentation'}
          </button>
        </section>
      )}

      {/* Active / Historical Fermentation Overview */}
      {hasStarted && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="bg-slate-900 border border-purple-500/35 rounded-2xl p-4">
            <div className="flex items-center justify-between">
              <div className="text-xs uppercase text-slate-400">Fermenter</div>
              {batch.status === 'fermenting' && (
                <button
                  type="button"
                  onClick={() => setEditingFerm((v) => !v)}
                  className="text-[11px] text-amber-400 hover:underline"
                >
                  {editingFerm ? 'Cancel' : 'Edit'}
                </button>
              )}
            </div>
            <div className="text-2xl font-mono font-bold text-purple-300 mt-1">
              {batch.fermenter_code_snapshot || '—'}
            </div>
            <div className="text-xs text-slate-400 mt-0.5">Started {batch.fermentation_started_at?.slice(0, 10)}</div>
          </div>
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs uppercase text-slate-400">Days Elapsed</div>
            <div className="text-2xl font-mono font-bold text-slate-100 mt-1">
              Day {elapsedDays} <span className="text-sm font-normal text-slate-400">/ {totalFermDays}</span>
            </div>
            {currentStep && <div className="text-xs text-purple-300 mt-0.5">{currentStep.name}</div>}
          </div>
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs uppercase text-slate-400">Current Target Temp</div>
            <div className="text-2xl font-mono font-bold text-amber-300 mt-1">
              {currentStep
                ? formatTemp(currentStep.target_temp_c, prefs)
                : batch.target_ferm_temp_c != null
                ? formatTemp(batch.target_ferm_temp_c, prefs)
                : '—'}
            </div>
          </div>
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs uppercase text-slate-400">Latest Gravity / ABV</div>
            <div className="text-2xl font-mono font-bold text-emerald-300 mt-1">
              {latestReading?.gravity_sg != null ? latestReading.gravity_sg.toFixed(3) : '—'}
            </div>
            <div className="text-xs text-slate-400 font-mono">
              {latestReading?.abv_pct != null ? `${latestReading.abv_pct.toFixed(1)}% ABV` : 'No readings yet'}
              {latestReading?.apparent_attenuation_pct != null
                ? ` · ${latestReading.apparent_attenuation_pct.toFixed(0)}% AA`
                : ''}
            </div>
          </div>
        </div>
      )}

      {/* Temperature Schedule & Dry Hop Dates */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <section className="lg:col-span-5 bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h3 className="font-semibold text-slate-100 flex items-center gap-2">
            <Calendar className="w-4 h-4 text-purple-400" />
            Fermentation Schedule & Dry Hops
          </h3>

          <div className="space-y-2">
            {fermSteps.map((fs, i) => {
              const stepStartDay = fermSteps.slice(0, i).reduce((acc, x) => acc + (x.duration_days || 0), 0);
              const dateHint = batch.fermentation_started_at
                ? addDaysIso(batch.fermentation_started_at, stepStartDay)
                : null;
              return (
                <div
                  key={i}
                  className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 flex items-center justify-between gap-2"
                >
                  <div>
                    <div className="font-medium text-sm text-slate-100">{fs.name}</div>
                    <div className="text-xs text-slate-400">
                      {fs.duration_days} days{dateHint ? ` · starts ${dateHint}` : ''}
                    </div>
                  </div>
                  <div className="font-mono font-bold text-amber-300 text-sm">
                    {formatTemp(fs.target_temp_c, prefs)}
                  </div>
                </div>
              );
            })}
          </div>

          {batch.brew_day_plan.dry_hop_additions.length > 0 && (
            <div className="pt-2 border-t border-slate-800 space-y-2">
              <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">Dry Hop Additions</div>
              {batch.brew_day_plan.dry_hop_additions.map((dh, idx) => {
                const targetDate =
                  batch.fermentation_started_at && dh.day_offset != null
                    ? addDaysIso(batch.fermentation_started_at, dh.day_offset)
                    : null;
                return (
                  <div
                    key={idx}
                    className="bg-emerald-950/25 border border-emerald-500/30 rounded-xl p-3 flex items-center justify-between text-xs"
                  >
                    <div>
                      <div className="font-semibold text-emerald-200">{dh.name}</div>
                      <div className="text-slate-400">
                        {dh.day_offset != null ? `Day ${dh.day_offset}` : 'During fermentation'}
                        {targetDate ? ` (${targetDate})` : ''}
                      </div>
                    </div>
                    <div className="font-mono font-bold text-emerald-300">
                      {formatMass(dh.amount_g, 'hop', prefs)}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {batch.status === 'fermenting' && (
            <button
              type="button"
              onClick={onGoToKeg}
              className="w-full py-3 min-h-[48px] rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-bold text-sm inline-flex items-center justify-center gap-2"
            >
              Package to Keg <ArrowRight className="w-4 h-4" />
            </button>
          )}
        </section>

        {/* Gravity & Temp Log + Chart */}
        <section className="lg:col-span-7 bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-slate-100">Gravity & Temperature Log</h3>
            <span className="text-xs text-slate-400">{batch.readings.length} readings</span>
          </div>

          <GravityChart readings={batch.readings} prefs={prefs} />

          {/* Add Manual Reading Form */}
          <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-3.5 space-y-3">
            <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">Log Reading</div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <input
                type="number"
                step="0.001"
                placeholder="Gravity (SG or °P)"
                value={readGrav}
                onChange={(e) => setReadGrav(e.target.value)}
                className="px-3 py-2.5 min-h-[44px] rounded-xl bg-slate-900 border border-slate-700 text-sm font-mono text-slate-100"
              />
              <input
                type="number"
                step="0.1"
                placeholder={`Temp (${tempUnit})`}
                value={readTemp}
                onChange={(e) => setReadTemp(e.target.value)}
                className="px-3 py-2.5 min-h-[44px] rounded-xl bg-slate-900 border border-slate-700 text-sm font-mono text-slate-100"
              />
              <input
                type="text"
                placeholder="Notes (optional)"
                value={readNotes}
                onChange={(e) => setReadNotes(e.target.value)}
                className="px-3 py-2.5 min-h-[44px] rounded-xl bg-slate-900 border border-slate-700 text-sm text-slate-100"
              />
            </div>
            <button
              type="button"
              disabled={(!readGrav && !readTemp) || addReadingMutation.isPending}
              onClick={() => addReadingMutation.mutate()}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 text-sm font-semibold"
            >
              <Plus className="w-4 h-4" />
              {addReadingMutation.isPending ? 'Logging…' : 'Add Reading'}
            </button>
          </div>

          {/* Readings Table */}
          {batch.readings.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-800">
                    <th className="py-2 pr-2">Date</th>
                    <th className="py-2 px-2">Gravity</th>
                    <th className="py-2 px-2">Temp</th>
                    <th className="py-2 px-2">ABV / AA%</th>
                    <th className="py-2 px-2">Source</th>
                    <th className="py-2 pl-2 text-right" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {[...batch.readings].reverse().map((r) => (
                    <tr key={r.id}>
                      <td className="py-2 pr-2 font-mono text-slate-300">{r.recorded_at.slice(0, 10)}</td>
                      <td className="py-2 px-2 font-mono font-semibold text-purple-300">
                        {r.gravity_sg != null ? r.gravity_sg.toFixed(3) : '—'}
                      </td>
                      <td className="py-2 px-2 font-mono text-slate-300">
                        {r.temperature_c != null ? formatTemp(r.temperature_c, prefs) : '—'}
                      </td>
                      <td className="py-2 px-2 font-mono text-emerald-300">
                        {r.abv_pct != null ? `${r.abv_pct.toFixed(1)}%` : '—'}
                        {r.apparent_attenuation_pct != null ? ` (${r.apparent_attenuation_pct.toFixed(0)}%)` : ''}
                      </td>
                      <td className="py-2 px-2 text-slate-400 capitalize">{r.source.replace('_', ' ')}</td>
                      <td className="py-2 pl-2 text-right">
                        <button
                          type="button"
                          onClick={() => deleteReadingMutation.mutate(r.id)}
                          className="p-1 text-slate-500 hover:text-red-400"
                          title="Delete reading"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Telemetry Webhook Ready Hint */}
          <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-3 text-[11px] text-slate-400 flex items-start gap-2">
            <Radio className="w-4 h-4 text-sky-400 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold text-slate-300">Telemetry Webhook Ready:</span> Stream Tilt / RAPT Pill /
              iSpindel / Home Assistant readings via{' '}
              <code className="text-amber-300">POST /api/v1/batches/{batch.id}/readings</code> with{' '}
              <code className="text-slate-300">{`{"gravity_sg": 1.014, "temperature_c": 19.5, "source": "tilt"}`}</code>.
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
