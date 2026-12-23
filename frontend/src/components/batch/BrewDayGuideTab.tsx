import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowRight,
  Calendar,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Droplets,
  Flame,
  Save,
  Thermometer,
} from 'lucide-react';
import { api, getLocalDateIso, type BatchDetail } from '../../api/client';
import {
  cToF,
  fToC,
  formatMass,
  formatQuantity,
  formatTemp,
  formatVolume,
  galToMl,
  mlToGal,
  type UnitPrefs,
} from '../../lib/units';

interface Props {
  batch: BatchDetail;
  prefs: UnitPrefs;
  onGoToFerm: () => void;
  onNotify: (kind: 'ok' | 'err', msg: string) => void;
}

export function BrewDayGuideTab({ batch, prefs, onGoToFerm, onNotify }: Props) {
  const qc = useQueryClient();
  const plan = batch.brew_day_plan;

  const { data: vessels = [] } = useQuery({ queryKey: ['vessels'], queryFn: api.listVessels });
  const fermenters = useMemo(() => vessels.filter((v) => v.vessel_type === 'fermenter'), [vessels]);

  // Lightweight tap-to-checkoff step boxes persisted in localStorage (external kitchen timer handles timing)
  const checkKey = `carson_brewday_checks_${batch.id}`;
  const [checkedSteps, setCheckedSteps] = useState<Record<string, boolean>>(() => {
    try {
      const raw = localStorage.getItem(checkKey);
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem(checkKey, JSON.stringify(checkedSteps));
    } catch {
      // ignore
    }
  }, [checkKey, checkedSteps]);

  // Primary Brew Day Log form state (Brew Date, Actual OG, Fermenter)
  const [brewDate, setBrewDate] = useState(
    batch.brewed_at ? batch.brewed_at.slice(0, 10) : getLocalDateIso(),
  );
  const [actualOg, setActualOg] = useState(batch.actual_og != null ? String(batch.actual_og) : '');
  const [fermenterId, setFermenterId] = useState(batch.fermenter_vessel_id || '');
  const [showOptional, setShowOptional] = useState(
    Boolean(
      batch.actual_preboil_sg ||
        batch.actual_preboil_vol_ml ||
        batch.actual_fermenter_vol_ml ||
        batch.actual_mash_temp_c ||
        batch.actual_mash_ph ||
        batch.brew_day_notes,
    ),
  );

  // Optional secondary brew-day actuals
  const [preboilSg, setPreboilSg] = useState(batch.actual_preboil_sg != null ? String(batch.actual_preboil_sg) : '');
  const [preboilVol, setPreboilVol] = useState(() => {
    if (batch.actual_preboil_vol_ml == null) return '';
    return prefs.unit_system === 'metric'
      ? (batch.actual_preboil_vol_ml / 1000).toFixed(2)
      : mlToGal(batch.actual_preboil_vol_ml).toFixed(2);
  });
  const [fermVol, setFermVol] = useState(() => {
    if (batch.actual_fermenter_vol_ml == null) return '';
    return prefs.unit_system === 'metric'
      ? (batch.actual_fermenter_vol_ml / 1000).toFixed(2)
      : mlToGal(batch.actual_fermenter_vol_ml).toFixed(2);
  });
  const [mashTemp, setMashTemp] = useState(() => {
    if (batch.actual_mash_temp_c == null) return '';
    return prefs.unit_system === 'metric'
      ? batch.actual_mash_temp_c.toFixed(1)
      : cToF(batch.actual_mash_temp_c).toFixed(1);
  });
  const [mashPh, setMashPh] = useState(batch.actual_mash_ph != null ? String(batch.actual_mash_ph) : '');
  const [notes, setNotes] = useState(batch.brew_day_notes || '');

  const buildActualsPayload = () => {
    const parseOpt = (v: string) => {
      const n = parseFloat(v);
      return Number.isFinite(n) ? n : null;
    };
    const pbVolRaw = parseOpt(preboilVol);
    const fvRaw = parseOpt(fermVol);
    const mtRaw = parseOpt(mashTemp);

    return {
      brewed_at: brewDate || getLocalDateIso(),
      actual_og: parseOpt(actualOg),
      actual_preboil_sg: parseOpt(preboilSg),
      actual_preboil_vol_ml:
        pbVolRaw == null ? null : prefs.unit_system === 'metric' ? pbVolRaw * 1000 : galToMl(pbVolRaw),
      actual_fermenter_vol_ml:
        fvRaw == null ? null : prefs.unit_system === 'metric' ? fvRaw * 1000 : galToMl(fvRaw),
      actual_mash_temp_c: mtRaw == null ? null : prefs.unit_system === 'metric' ? mtRaw : fToC(mtRaw),
      actual_mash_ph: parseOpt(mashPh),
      brew_day_notes: notes,
    };
  };

  const completeBrewDayMutation = useMutation({
    mutationFn: () =>
      api.completeBrewDay(batch.id, {
        ...buildActualsPayload(),
        fermenter_vessel_id: fermenterId || null,
      }),
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      if (updated.fermenter_code_snapshot) {
        onNotify(
          'ok',
          `Brew day logged (${updated.brewed_at?.slice(0, 10)}) & assigned to ${updated.fermenter_code_snapshot}!`,
        );
      } else {
        onNotify('ok', 'Brew day log saved.');
      }
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to save brew day log.'),
  });

  const saveDraftMutation = useMutation({
    mutationFn: () => {
      const base = buildActualsPayload();
      const payload: Record<string, any> = { ...base };
      if (['scheduled', 'ready_to_prep', 'prepped'].includes(batch.status)) {
        payload.status = 'brewing';
      }
      return api.patchBatch(batch.id, payload);
    },
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onNotify('ok', 'Brew day draft saved.');
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to save brew day draft.'),
  });

  const volUnit = prefs.unit_system === 'metric' ? 'L' : 'gal';
  const tempUnit = prefs.unit_system === 'metric' ? '°C' : '°F';
  const toggleCheck = (key: string) => setCheckedSteps((prev) => ({ ...prev, [key]: !prev[key] }));

  return (
    <div className="space-y-5">
      {/* Header Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-900 border border-slate-800 rounded-2xl px-4 py-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-amber-300">
          <Flame className="w-4 h-4" />
          Brew Day Instructions & Brew Log
        </div>
        <span className="text-xs text-slate-400">
          Tap instruction steps to track visual progress alongside your kitchen timer
        </span>
      </div>

      {/* Two-Column Desktop Layout: Water & Mash (Left) + Ordered Boil/Hop Schedule & Pitch Handoff (Right) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* LEFT: Calculated Water & Mash Plan */}
        <section className="lg:col-span-6 bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-slate-100 flex items-center gap-2">
              <Droplets className="w-4 h-4 text-sky-400" />
              Water & Mash Instructions
            </h2>
            <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
              {plan.no_sparge ? 'Full Volume / No-Sparge' : 'Mash + Sparge'}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
              <div className="text-[11px] uppercase text-slate-400">Strike Water</div>
              <div className="text-xl font-bold font-mono text-sky-300 mt-0.5">
                {formatVolume(plan.strike_water_ml, prefs)}
              </div>
              <div className="text-xs text-amber-300 font-mono">
                Heat to {formatTemp(plan.strike_water_temp_c, prefs)}
              </div>
            </div>
            <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
              <div className="text-[11px] uppercase text-slate-400">Sparge Water</div>
              <div className="text-xl font-bold font-mono text-sky-300 mt-0.5">
                {plan.sparge_water_ml > 0 ? formatVolume(plan.sparge_water_ml, prefs) : '0 (No Sparge)'}
              </div>
              {plan.sparge_water_ml > 0 && (
                <div className="text-xs text-amber-300 font-mono">
                  @ {formatTemp(plan.sparge_water_temp_c, prefs)}
                </div>
              )}
            </div>
            <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
              <div className="text-[11px] uppercase text-slate-400">Pre-Boil Target</div>
              <div className="text-lg font-bold font-mono text-slate-100 mt-0.5">
                {formatVolume(plan.pre_boil_volume_ml, prefs)}
              </div>
              <div className="text-xs text-slate-400 font-mono">SG {plan.pre_boil_gravity_sg.toFixed(3)}</div>
            </div>
            <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
              <div className="text-[11px] uppercase text-slate-400">Into Fermenter</div>
              <div className="text-lg font-bold font-mono text-slate-100 mt-0.5">
                {formatVolume(plan.fermenter_volume_ml, prefs)}
              </div>
              <div className="text-xs text-slate-400 font-mono">
                Total Water: {formatVolume(plan.total_water_ml, prefs)} · Grain:{' '}
                {formatMass(plan.total_grain_mass_g, 'fermentable', prefs)}
              </div>
            </div>
          </div>

          {/* Mash Steps Checklist */}
          <div className="space-y-2">
            <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">Mash Steps</div>
            {plan.mash_steps.map((ms, idx) => {
              const key = `mash-${idx}`;
              const done = Boolean(checkedSteps[key]);
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => toggleCheck(key)}
                  className={`w-full text-left px-3.5 py-3 min-h-[52px] rounded-xl border flex items-center gap-3 transition-colors ${
                    done
                      ? 'bg-emerald-950/25 border-emerald-500/30 opacity-70'
                      : 'bg-slate-950/70 border-slate-800 hover:border-amber-500/40'
                  }`}
                >
                  <div
                    className={`w-7 h-7 rounded-lg border flex items-center justify-center shrink-0 ${
                      done
                        ? 'bg-emerald-500 border-emerald-400 text-slate-950'
                        : 'bg-slate-900 border-slate-700 text-transparent'
                    }`}
                  >
                    <Check className="w-4 h-4 stroke-[3]" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className={`font-medium text-sm ${done ? 'line-through text-slate-400' : 'text-slate-100'}`}>
                      {ms.name}
                      {ms.is_mash_out && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 ml-2">
                          MASH OUT
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-400 font-mono">
                      Hold {formatTemp(ms.target_temp_c, prefs)} for {ms.duration_min} min
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* RIGHT: Ordered Boil, Hop & Misc Instructions + Chill/Pitch Handoff */}
        <div className="lg:col-span-6 space-y-5">
          <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-slate-100">Boil, Hop & Misc Schedule ({plan.boil_time_min} min)</h2>
              <span className="text-xs text-slate-400 font-mono">Target OG {batch.target_og?.toFixed(3) ?? '—'}</span>
            </div>

            {plan.boil_timeline.length === 0 ? (
              <div className="text-sm text-slate-400 py-4 text-center">No kettle additions in recipe.</div>
            ) : (
              <div className="space-y-2">
                {plan.boil_timeline.map((step, idx) => {
                  const key = `boil-${idx}`;
                  const done = Boolean(checkedSteps[key]);
                  const stageLabel =
                    step.stage === 'first_wort'
                      ? 'FWH'
                      : step.stage === 'flameout' || step.stage === 'aroma'
                      ? '0m FO'
                      : step.stage === 'hopstand' || step.stage === 'whirlpool'
                      ? `HS ${step.offset_from_end_min || 15}m`
                      : `${step.offset_from_end_min}m`;
                  return (
                    <button
                      key={key}
                      type="button"
                      onClick={() => toggleCheck(key)}
                      className={`w-full text-left p-3 min-h-[52px] rounded-xl border flex items-center gap-3 transition-colors ${
                        done
                          ? 'bg-emerald-950/25 border-emerald-500/30 opacity-70'
                          : 'bg-slate-950/70 border-slate-800 hover:border-amber-500/40'
                      }`}
                    >
                      <div
                        className={`w-7 h-7 rounded-lg border flex items-center justify-center shrink-0 ${
                          done
                            ? 'bg-emerald-500 border-emerald-400 text-slate-950'
                            : 'bg-slate-900 border-slate-700 text-transparent'
                        }`}
                      >
                        <Check className="w-4 h-4 stroke-[3]" />
                      </div>
                      <span className="font-mono text-xs font-bold px-2 py-1 rounded-lg bg-amber-500/15 text-amber-300 border border-amber-500/30 w-18 text-center shrink-0">
                        {stageLabel}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className={`font-medium text-sm ${done ? 'line-through text-slate-400' : 'text-slate-100'}`}>
                          {step.ingredient_name}
                        </div>
                        <div className="text-xs text-slate-400 flex flex-wrap gap-2">
                          <span className="font-mono text-slate-200">
                            {formatQuantity(step.amount, step.unit_kind, step.category, prefs)}
                          </span>
                          {step.alpha_acid_pct != null && <span>{step.alpha_acid_pct.toFixed(1)}% AA</span>}
                          {step.temp_c != null && <span>@ {formatTemp(step.temp_c, prefs)}</span>}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </section>

          {/* Chill, Pitch & Fermentation Target Handoff */}
          <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
            <h2 className="font-semibold text-slate-100">Chill, Pitch & Fermentation Targets</h2>
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
                <div className="text-[11px] uppercase text-slate-400">Target Pitch Temp</div>
                <div className="text-lg font-bold font-mono text-purple-300 mt-0.5">
                  {formatTemp(plan.pitch_temp_c, prefs)}
                </div>
              </div>
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
                <div className="text-[11px] uppercase text-slate-400">Yeast to Pitch</div>
                <div className="text-sm font-semibold text-slate-100 mt-0.5">
                  {plan.yeast_pitch.length > 0
                    ? plan.yeast_pitch.map((y) => `${y.name} (${y.amount_count} pkg)`).join(', ')
                    : 'Not specified'}
                </div>
              </div>
            </div>

            {plan.fermentation_schedule.length > 0 && (
              <div className="text-xs text-slate-300 space-y-1">
                <div className="text-[11px] uppercase text-slate-500">Target Fermentation Schedule</div>
                <div className="flex flex-wrap gap-2">
                  {plan.fermentation_schedule.map((fs, i) => (
                    <span
                      key={i}
                      className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                    >
                      {fs.name}: {formatTemp(fs.target_temp_c, prefs)} · {fs.duration_days}d
                    </span>
                  ))}
                </div>
              </div>
            )}
          </section>
        </div>
      </div>

      {/* PRIMARY BREW DAY LOG CARD (v1.6: Brew Date, Actual OG, Fermenter Assignment) */}
      <section className="bg-slate-900 border border-amber-500/45 rounded-2xl p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="font-bold text-lg text-slate-100 flex items-center gap-2">
              <Thermometer className="w-5 h-5 text-amber-400" />
              Log Brew Day
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Record the actual Brew Date, Actual OG, and Fermenter assignment. Saving with a Fermenter atomically
              marks it In Use and starts Fermentation tracking.
            </p>
          </div>
          {batch.status === 'fermenting' && batch.fermenter_code_snapshot && (
            <button
              type="button"
              onClick={onGoToFerm}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 min-h-[42px] rounded-xl bg-purple-500/20 hover:bg-purple-500/30 border border-purple-500/40 text-purple-200 text-xs font-semibold shrink-0"
            >
              <CheckCircle2 className="w-4 h-4" />
              In {batch.fermenter_code_snapshot} · Open Fermentation <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {/* 3 Primary Inputs: Brew Date, Actual OG, Fermenter */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs uppercase tracking-wider text-slate-300 font-semibold mb-1.5 flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5 text-amber-400" />
              Brew Date
            </label>
            <input
              type="date"
              value={brewDate}
              onChange={(e) => setBrewDate(e.target.value)}
              className="w-full px-3.5 py-3 min-h-[48px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100 focus:outline-none focus:border-amber-500"
            />
            {batch.scheduled_brew_date && batch.scheduled_brew_date !== brewDate && (
              <div className="text-[11px] text-slate-500 mt-1">Planned: {batch.scheduled_brew_date}</div>
            )}
          </div>

          <div>
            <label className="block text-xs uppercase tracking-wider text-slate-300 font-semibold mb-1.5">
              Actual OG (SG){' '}
              <span className="font-mono font-normal text-amber-400">
                Target {batch.target_og?.toFixed(3) ?? '—'}
              </span>
            </label>
            <input
              type="number"
              inputMode="decimal"
              step="0.001"
              min="0.990"
              max="1.200"
              placeholder={batch.target_og?.toFixed(3) ?? '1.055'}
              value={actualOg}
              onChange={(e) => setActualOg(e.target.value)}
              className="w-full px-3.5 py-3 min-h-[48px] rounded-xl bg-slate-950 border border-slate-700 text-base font-mono text-slate-100 focus:outline-none focus:border-amber-500"
            />
          </div>

          <div>
            <label className="block text-xs uppercase tracking-wider text-slate-300 font-semibold mb-1.5">
              Fermenter Assignment
            </label>
            <select
              value={fermenterId}
              onChange={(e) => setFermenterId(e.target.value)}
              className="w-full px-3.5 py-3 min-h-[48px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100 focus:outline-none focus:border-amber-500"
            >
              <option value="">Select fermenter…</option>
              {fermenters.map((fv) => {
                const isOwn = fv.id === batch.fermenter_vessel_id;
                const selectable = fv.status === 'available' || isOwn;
                return (
                  <option key={fv.id} value={fv.id} disabled={!selectable}>
                    {fv.vessel_code} {fv.name ? `(${fv.name})` : ''} —{' '}
                    {isOwn ? 'Assigned to this batch' : fv.status === 'available' ? 'Available' : `In Use (${fv.status})`}
                  </option>
                );
              })}
            </select>
          </div>
        </div>

        {/* Collapsible Optional Secondary Actuals & Notes */}
        <div className="border-t border-slate-800 pt-3">
          <button
            type="button"
            onClick={() => setShowOptional((v) => !v)}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 hover:text-slate-200 py-1"
          >
            {showOptional ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
            Optional Additional Actuals & Brew Day Notes (Pre-Boil SG, Volume, Mash Temp/pH)
          </button>

          {showOptional && (
            <div className="mt-3 space-y-3">
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Pre-Boil SG</label>
                  <input
                    type="number"
                    inputMode="decimal"
                    step="0.001"
                    placeholder={plan.pre_boil_gravity_sg.toFixed(3)}
                    value={preboilSg}
                    onChange={(e) => setPreboilSg(e.target.value)}
                    className="w-full px-3 py-2.5 min-h-[44px] rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Pre-Boil Vol ({volUnit})</label>
                  <input
                    type="number"
                    inputMode="decimal"
                    step="0.1"
                    value={preboilVol}
                    onChange={(e) => setPreboilVol(e.target.value)}
                    className="w-full px-3 py-2.5 min-h-[44px] rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Ferm Vol ({volUnit})</label>
                  <input
                    type="number"
                    inputMode="decimal"
                    step="0.1"
                    value={fermVol}
                    onChange={(e) => setFermVol(e.target.value)}
                    className="w-full px-3 py-2.5 min-h-[44px] rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Mash Temp ({tempUnit})</label>
                  <input
                    type="number"
                    inputMode="decimal"
                    step="0.1"
                    value={mashTemp}
                    onChange={(e) => setMashTemp(e.target.value)}
                    className="w-full px-3 py-2.5 min-h-[44px] rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Mash pH</label>
                  <input
                    type="number"
                    inputMode="decimal"
                    step="0.01"
                    placeholder="5.35"
                    value={mashPh}
                    onChange={(e) => setMashPh(e.target.value)}
                    className="w-full px-3 py-2.5 min-h-[44px] rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-slate-100"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Brew Day Notes</label>
                <textarea
                  rows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Water additions, clarity, efficiency notes, mash observations..."
                  className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
                />
              </div>
            </div>
          )}
        </div>

        {/* Action Buttons */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-end gap-2.5 pt-2">
          <button
            type="button"
            onClick={() => saveDraftMutation.mutate()}
            disabled={saveDraftMutation.isPending || completeBrewDayMutation.isPending}
            className="inline-flex items-center justify-center gap-2 px-4 py-3 min-h-[48px] rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-sm font-medium"
          >
            <Save className="w-4 h-4" />
            {saveDraftMutation.isPending ? 'Saving Draft…' : 'Save Draft Only'}
          </button>
          <button
            type="button"
            onClick={() => completeBrewDayMutation.mutate()}
            disabled={!fermenterId || completeBrewDayMutation.isPending}
            className="inline-flex items-center justify-center gap-2 px-5 py-3 min-h-[48px] rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 font-bold text-sm"
          >
            <CheckCircle2 className="w-5 h-5" />
            {completeBrewDayMutation.isPending
              ? 'Saving…'
              : batch.status === 'fermenting'
              ? 'Update Brew Log & Fermenter'
              : 'Save Brew Log & Start Fermentation'}
          </button>
        </div>
      </section>
    </div>
  );
}
