import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Beer, CheckCircle2, Flag, Save } from 'lucide-react';
import { api, getLocalDateIso, type BatchDetail } from '../../api/client';

interface Props {
  batch: BatchDetail;
  onNotify: (kind: 'ok' | 'err', msg: string) => void;
}

function calcAbv(og: number, fg: number): number {
  if (og <= fg || og <= 1.0) return 0;
  return Number((((76.08 * (og - fg)) / (1.775 - og)) * (fg / 0.794)).toFixed(2));
}

function calcPsiAt38F(volsCo2: number): number {
  const t = 38;
  const psi =
    -16.6999 -
    0.0101059 * t +
    0.00116512 * t * t +
    0.173354 * t * volsCo2 +
    4.24267 * volsCo2 -
    0.0684226 * volsCo2 * volsCo2;
  return Math.max(0, Math.round(psi * 10) / 10);
}

function daysSince(iso?: string | null): number {
  if (!iso) return 0;
  const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
  return Math.max(0, Math.floor((Date.now() - d.getTime()) / (24 * 60 * 60 * 1000)));
}

export function ServingKegTab({ batch, onNotify }: Props) {
  const qc = useQueryClient();
  const { data: vessels = [] } = useQuery({ queryKey: ['vessels'], queryFn: api.listVessels });
  const kegs = useMemo(() => vessels.filter((v) => v.vessel_type === 'keg'), [vessels]);

  const latestGrav = useMemo(() => {
    const withG = batch.readings.filter((r) => r.gravity_sg != null);
    return withG.length > 0 ? withG[withG.length - 1].gravity_sg! : null;
  }, [batch.readings]);

  // Package to Keg form
  const [selectedKegId, setSelectedKegId] = useState(
    batch.keg_vessel_id || kegs.find((v) => v.status === 'available')?.id || '',
  );
  const [keggedAt, setKeggedAt] = useState(batch.kegged_at?.slice(0, 10) || getLocalDateIso());
  const [fgInput, setFgInput] = useState(
    batch.actual_fg != null
      ? String(batch.actual_fg)
      : latestGrav != null
      ? String(latestGrav)
      : batch.target_fg != null
      ? String(batch.target_fg)
      : '',
  );
  const [carbVol, setCarbVol] = useState(
    String(batch.carbonation_vol_co2 ?? batch.brewing_spec.carbonation_vol_co2 ?? 2.4),
  );
  const [tapSlot, setTapSlot] = useState('');
  const [releaseFvStatus, setReleaseFvStatus] = useState<'cleaning' | 'available'>('cleaning');

  // Kick / Tasting notes state
  const [kickedAt, setKickedAt] = useState(getLocalDateIso());
  const [releaseKegStatus, setReleaseKegStatus] = useState<'cleaning' | 'available'>('cleaning');
  const [tastingNotes, setTastingNotes] = useState(batch.tasting_notes || '');

  const kegMutation = useMutation({
    mutationFn: () => {
      const fgNum = parseFloat(fgInput);
      const carbNum = parseFloat(carbVol);
      return api.kegBatch(batch.id, {
        keg_vessel_id: selectedKegId,
        kegged_at: keggedAt,
        actual_fg: Number.isFinite(fgNum) ? fgNum : null,
        carbonation_vol_co2: Number.isFinite(carbNum) ? carbNum : null,
        release_fermenter_status: releaseFvStatus,
        tap_slot: tapSlot.trim() || undefined,
      });
    },
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onNotify('ok', `Packaged into ${updated.keg_code_snapshot}! Fermenter released.`);
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to package to keg.'),
  });

  const kickMutation = useMutation({
    mutationFn: () =>
      api.kickBatch(batch.id, {
        kicked_at: kickedAt,
        release_keg_status: releaseKegStatus,
        tasting_notes: tastingNotes,
      }),
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['vessels'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      onNotify('ok', `Keg ${updated.keg_code_snapshot} marked kicked & released. Batch archived.`);
    },
    onError: (err: any) => onNotify('err', err?.message || 'Failed to mark keg kicked.'),
  });

  const saveNotesMutation = useMutation({
    mutationFn: () => api.patchBatch(batch.id, { tasting_notes: tastingNotes }),
    onSuccess: (updated) => {
      qc.setQueryData(['batch', batch.id], updated);
      onNotify('ok', 'Tasting notes saved.');
    },
  });

  const ogRef = batch.actual_og ?? batch.target_og ?? 1.05;
  const parsedFg = parseFloat(fgInput);
  const previewAbv = Number.isFinite(parsedFg) ? calcAbv(ogRef, parsedFg) : null;
  const parsedCarb = parseFloat(carbVol);
  const suggestedPsi = Number.isFinite(parsedCarb) ? calcPsiAt38F(parsedCarb) : null;

  return (
    <div className="space-y-5">
      {/* Stage 5a: Package to Keg Form */}
      {batch.status !== 'serving' && batch.status !== 'completed' && (
        <section className="bg-slate-900 border border-sky-500/40 rounded-2xl p-5 space-y-4">
          <div>
            <h2 className="font-semibold text-lg text-slate-100 flex items-center gap-2">
              <Beer className="w-5 h-5 text-sky-400" />
              Package to Keg
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Assign an available Keg ID, record Date Kegged & Final Gravity. Any occupied Fermenter will automatically
              be released.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs uppercase text-slate-400 mb-1">Keg ID *</label>
              <select
                value={selectedKegId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedKegId(id);
                  const k = kegs.find((x) => x.id === id);
                  if (k?.tap_slot) setTapSlot(k.tap_slot);
                }}
                className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
              >
                <option value="">Select keg…</option>
                {kegs.map((k) => (
                  <option key={k.id} value={k.id} disabled={k.status !== 'available'}>
                    {k.vessel_code} {k.tap_slot ? `(${k.tap_slot})` : ''} — {k.status}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs uppercase text-slate-400 mb-1">Date Kegged *</label>
              <input
                type="date"
                value={keggedAt}
                onChange={(e) => setKeggedAt(e.target.value)}
                className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs uppercase text-slate-400 mb-1">
                Final Gravity (SG){previewAbv != null ? ` · ${previewAbv}% ABV` : ''}
              </label>
              <input
                type="number"
                step="0.001"
                value={fgInput}
                onChange={(e) => setFgInput(e.target.value)}
                className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs uppercase text-slate-400 mb-1">
                Carbonation (vol CO₂){suggestedPsi != null ? ` · ~${suggestedPsi} PSI @ 38°F` : ''}
              </label>
              <input
                type="number"
                step="0.1"
                value={carbVol}
                onChange={(e) => setCarbVol(e.target.value)}
                className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs uppercase text-slate-400 mb-1">Tap / Kegerator Slot</label>
              <input
                type="text"
                value={tapSlot}
                onChange={(e) => setTapSlot(e.target.value)}
                placeholder="e.g. Tap 1"
                className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
              />
            </div>
            {batch.fermenter_code_snapshot && (
              <div>
                <label className="block text-xs uppercase text-slate-400 mb-1">
                  Release {batch.fermenter_code_snapshot} As
                </label>
                <select
                  value={releaseFvStatus}
                  onChange={(e) => setReleaseFvStatus(e.target.value as 'cleaning' | 'available')}
                  className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
                >
                  <option value="cleaning">Needs Cleaning</option>
                  <option value="available">Available Immediately</option>
                </select>
              </div>
            )}
          </div>

          <button
            type="button"
            disabled={!selectedKegId || kegMutation.isPending}
            onClick={() => kegMutation.mutate()}
            className="px-5 py-3 min-h-[48px] rounded-xl bg-sky-500 hover:bg-sky-400 disabled:opacity-40 text-slate-950 font-bold text-sm"
          >
            {kegMutation.isPending ? 'Packaging…' : 'Package to Keg & Move to Serving'}
          </button>
        </section>
      )}

      {/* Stage 5b: Active Serving / Tap Card */}
      {(batch.status === 'serving' || batch.status === 'completed') && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="bg-slate-900 border border-sky-500/40 rounded-2xl p-4">
              <div className="text-xs uppercase text-slate-400">Keg ID</div>
              <div className="text-2xl font-mono font-bold text-sky-300 mt-1">
                {batch.keg_code_snapshot || '—'}
              </div>
              <div className="text-xs text-slate-400 mt-0.5">Kegged {batch.kegged_at?.slice(0, 10) || '—'}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
              <div className="text-xs uppercase text-slate-400">Final ABV</div>
              <div className="text-2xl font-mono font-bold text-amber-300 mt-1">
                {batch.actual_abv_pct != null
                  ? `${batch.actual_abv_pct.toFixed(1)}%`
                  : batch.target_abv_pct != null
                  ? `${batch.target_abv_pct.toFixed(1)}%`
                  : '—'}
              </div>
              <div className="text-xs text-slate-400 font-mono">
                OG {(batch.actual_og ?? batch.target_og)?.toFixed(3) ?? '—'} → FG {batch.actual_fg?.toFixed(3) ?? '—'}
              </div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
              <div className="text-xs uppercase text-slate-400">Carbonation</div>
              <div className="text-2xl font-mono font-bold text-slate-100 mt-1">
                {batch.carbonation_vol_co2 != null ? `${batch.carbonation_vol_co2.toFixed(1)} vol` : '—'}
              </div>
              {batch.carbonation_vol_co2 != null && (
                <div className="text-xs text-slate-400 font-mono">
                  ~{calcPsiAt38F(batch.carbonation_vol_co2)} PSI @ 38°F
                </div>
              )}
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
              <div className="text-xs uppercase text-slate-400">
                {batch.status === 'completed' ? 'Kicked Date' : 'Days on Tap'}
              </div>
              <div className="text-2xl font-mono font-bold text-emerald-300 mt-1">
                {batch.status === 'completed'
                  ? batch.kicked_at?.slice(0, 10) || 'Done'
                  : `${daysSince(batch.kegged_at)} d`}
              </div>
            </div>
          </div>

          {/* Tasting Notes */}
          <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
            <h3 className="font-semibold text-slate-100">Tasting Notes</h3>
            <textarea
              rows={3}
              value={tastingNotes}
              onChange={(e) => setTastingNotes(e.target.value)}
              placeholder="Aroma, clarity, head retention, bitterness balance, tweaks for next brew..."
              className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
            />
            <button
              type="button"
              onClick={() => saveNotesMutation.mutate()}
              disabled={saveNotesMutation.isPending}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 min-h-[44px] rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium text-slate-100"
            >
              <Save className="w-4 h-4" />
              Save Tasting Notes
            </button>
          </section>

          {/* Mark Keg Kicked / Complete Batch */}
          {batch.status === 'serving' ? (
            <section className="bg-slate-900 border border-amber-500/35 rounded-2xl p-5 space-y-4">
              <div>
                <h3 className="font-semibold text-slate-100 flex items-center gap-2">
                  <Flag className="w-4 h-4 text-amber-400" />
                  Mark Keg Kicked / Complete Batch
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Records the kicked date, releases <strong>{batch.keg_code_snapshot}</strong>, and archives this batch
                  into brew history.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs uppercase text-slate-400 mb-1">Kicked Date</label>
                  <input
                    type="date"
                    value={kickedAt}
                    onChange={(e) => setKickedAt(e.target.value)}
                    className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs uppercase text-slate-400 mb-1">
                    Release {batch.keg_code_snapshot} As
                  </label>
                  <select
                    value={releaseKegStatus}
                    onChange={(e) => setReleaseKegStatus(e.target.value as 'cleaning' | 'available')}
                    className="w-full px-3 py-2.5 min-h-[46px] rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
                  >
                    <option value="cleaning">Needs Cleaning</option>
                    <option value="available">Available Immediately</option>
                  </select>
                </div>
              </div>
              <button
                type="button"
                disabled={kickMutation.isPending}
                onClick={() => {
                  if (window.confirm(`Mark ${batch.keg_code_snapshot} kicked and archive ${batch.name}?`)) {
                    kickMutation.mutate();
                  }
                }}
                className="px-5 py-3 min-h-[48px] rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-sm"
              >
                {kickMutation.isPending ? 'Archiving…' : 'Mark Keg Kicked & Complete Batch'}
              </button>
            </section>
          ) : (
            <div className="bg-emerald-950/35 border border-emerald-500/40 rounded-2xl p-4 flex items-center gap-3 text-emerald-200 text-sm">
              <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
              <span>
                Batch archived as <strong>Completed</strong>. Keg kicked on {batch.kicked_at?.slice(0, 10) || '—'}.
              </span>
            </div>
          )}
        </>
      )}
    </div>
  );
}
