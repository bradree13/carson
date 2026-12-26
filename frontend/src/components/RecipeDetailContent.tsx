import {
  Droplets,
  ExternalLink,
  Flame,
  MapPin,
  Thermometer,
} from 'lucide-react';
import { IngredientInventoryMeta, RecipeSpec } from '../api/client';
import { formatLovibond, formatMass, formatTemp, hasSufficientStock, UnitPrefs } from '../lib/units';

export interface RecipeDetailContentProps {
  recipe_spec: RecipeSpec;
  style_name?: string;
  style_category?: string;
  og?: number | null;
  fg?: number | null;
  abv_pct?: number | null;
  ibu?: number | null;
  color_srm?: number | null;
  source_url?: string;
  notes?: string;
  prefs: UnitPrefs;
  ingredientLinks?: Record<string, IngredientInventoryMeta>;
  showInventoryMeta?: boolean;
  showStockQty?: boolean;
}

function formatMiscAmount(m: RecipeSpec['miscs'][number]): string {
  const num = Number(m.amount.toFixed(2));
  if (m.unit) {
    if (m.unit.toLowerCase() === 'items') {
      return `${num} ${num === 1 ? 'item' : 'items'}`;
    }
    return `${num} ${m.unit}`;
  }
  if (m.unit_kind === 'mass_g') return `${num} g`;
  if (m.unit_kind === 'volume_ml') return `${num} ml`;
  return `${num} ${num === 1 ? 'unit' : 'units'}`;
}

function formatMiscMeta(m: RecipeSpec['miscs'][number]): string {
  const parts: string[] = [];
  if (m.type && m.type !== 'other') parts.push(m.type);
  if (m.use) parts.push(m.use);
  if (m.time_min != null && m.time_min > 0) {
    parts.push(m.time_is_days ? `${m.time_min} ${m.time_min === 1 ? 'day' : 'days'}` : `${m.time_min} min`);
  }
  return parts.join(' · ');
}

function inRange(
  val: number | null | undefined,
  min: number | null | undefined,
  max: number | null | undefined,
): boolean | null {
  if (val == null || min == null || max == null) return null;
  return val >= min && val <= max;
}

function IngredientName({
  name,
  meta,
  showInventoryMeta,
}: {
  name: string;
  meta?: IngredientInventoryMeta;
  showInventoryMeta?: boolean;
}) {
  if (showInventoryMeta && meta?.supplier_url) {
    return (
      <a
        href={meta.supplier_url}
        target="_blank"
        rel="noreferrer"
        title={meta.supplier_name ? `Open on ${meta.supplier_name}` : 'Open vendor product page'}
        className="text-malt-100 hover:text-amber-300 underline decoration-malt-600 hover:decoration-amber-400 underline-offset-2 inline-flex items-center gap-1 font-medium transition-colors"
      >
        <span>{name}</span>
        <ExternalLink className="w-3 h-3 shrink-0 text-amber-400/80" />
      </a>
    );
  }
  return <span className="text-malt-100">{name}</span>;
}

function IngredientLocationBadge({
  meta,
  showInventoryMeta,
}: {
  meta?: IngredientInventoryMeta;
  showInventoryMeta?: boolean;
}) {
  if (!showInventoryMeta) return null;
  const loc = meta?.location_text?.trim();
  if (loc) {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-mono px-1.5 py-0.5 rounded bg-malt-800/90 border border-malt-700/80 text-malt-200">
        <MapPin className="w-3 h-3 text-amber-400 shrink-0" />
        {loc}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded bg-malt-900 border border-malt-800 text-malt-500">
      <MapPin className="w-3 h-3 shrink-0" />
      No location
    </span>
  );
}

function formatStockQty(
  category: 'fermentable' | 'hop' | 'yeast' | 'misc',
  meta: IngredientInventoryMeta | undefined,
  prefs: UnitPrefs,
): string {
  if (!meta) return '0';
  if (category === 'fermentable') return formatMass(meta.quantity, 'fermentable', prefs);
  if (category === 'hop') return formatMass(meta.quantity, 'hop', prefs);
  if (category === 'yeast') return `${Number(meta.quantity.toFixed(2))} pkg`;
  const num = Number(meta.quantity.toFixed(2));
  if (meta.unit_kind === 'mass_g') return `${num} g`;
  if (meta.unit_kind === 'volume_ml') return `${num} ml`;
  return `${num}`;
}

function StockQtyBadge({
  showStockQty,
  category,
  requiredAmount,
  meta,
  prefs,
}: {
  showStockQty?: boolean;
  category: 'fermentable' | 'hop' | 'yeast' | 'misc';
  requiredAmount: number;
  meta?: IngredientInventoryMeta;
  prefs: UnitPrefs;
}) {
  if (!showStockQty) return null;
  const unitKind = meta?.unit_kind ?? (category === 'yeast' ? 'count' : 'mass_g');
  const hasEnough = meta != null && hasSufficientStock(meta.quantity, requiredAmount, unitKind);
  const label = formatStockQty(category, meta, prefs);
  return (
    <span className={hasEnough ? 'text-emerald-400 font-mono' : 'text-rose-400 font-mono'}>
      ({label})
    </span>
  );
}


export function RecipeDetailContent({
  recipe_spec,
  style_name,
  style_category,
  og,
  fg,
  abv_pct,
  ibu,
  color_srm,
  source_url,
  notes,
  prefs,
  ingredientLinks,
  showInventoryMeta = false,
  showStockQty = false,
}: RecipeDetailContentProps) {
  // Aggregate total required amount per linked inventory item (e.g. multiple hop additions of same variety)
  const totalReqByInvId: Record<string, number> = {};
  if (showStockQty && ingredientLinks) {
    const addReq = (key: string, amt: number) => {
      const invId = ingredientLinks[key]?.inventory_item_id;
      if (invId) totalReqByInvId[invId] = (totalReqByInvId[invId] ?? 0) + amt;
    };
    recipe_spec.fermentables.forEach((f, i) => addReq(`fermentable:${i}`, f.amount_g));
    recipe_spec.hops.forEach((h, i) => addReq(`hop:${i}`, h.amount_g));
    recipe_spec.yeasts.forEach((y, i) => addReq(`yeast:${i}`, y.amount_count));
    (recipe_spec.miscs ?? []).forEach((m, i) => addReq(`misc:${i}`, m.amount));
  }
  const effectiveRequired = (key: string, rowAmt: number): number => {
    const invId = ingredientLinks?.[key]?.inventory_item_id;
    return invId && totalReqByInvId[invId] != null ? Math.max(rowAmt, totalReqByInvId[invId]) : rowAmt;
  };
  const bjcp = recipe_spec.bjcp_style;
  const water = recipe_spec.water_profile;
  const miscs = recipe_spec.miscs ?? [];
  const mashSteps = recipe_spec.mash_steps ?? [];
  const fermSteps = recipe_spec.fermentation_steps ?? [];
  const hasWaterIons =
    water &&
    [
      water.calcium_ppm,
      water.magnesium_ppm,
      water.sodium_ppm,
      water.chloride_ppm,
      water.sulfate_ppm,
      water.bicarbonate_ppm,
    ].some((v) => v != null);

  return (
    <div className="space-y-5 text-sm">
      {source_url && (
        <a
          href={source_url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1.5 text-xs text-amber-400 hover:underline"
        >
          Source Recipe Link <ExternalLink className="w-3.5 h-3.5" />
        </a>
      )}

      {/* Style & Target Specs */}
      <div className="bg-malt-950/70 border border-malt-800 rounded-xl p-3.5 space-y-2.5">
        {bjcp || style_name ? (
          <>
            <div className="flex flex-wrap items-baseline gap-2">
              {bjcp?.code && (
                <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-amber-500/20 text-amber-300">
                  {bjcp.code}
                </span>
              )}
              <span className="font-semibold text-malt-100">{bjcp?.name || style_name}</span>
              {(bjcp?.category || style_category) && (
                <span className="text-xs text-malt-400">({bjcp?.category || style_category})</span>
              )}
            </div>

            {(bjcp?.og_min != null ||
              bjcp?.ibu_min != null ||
              bjcp?.abv_min != null ||
              bjcp?.color_srm_min != null ||
              og != null) && (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-1 text-center font-mono text-xs">
                {(
                  [
                    { label: 'OG', val: og, fmt: (v: number) => v.toFixed(3), min: bjcp?.og_min, max: bjcp?.og_max },
                    { label: 'FG', val: fg, fmt: (v: number) => v.toFixed(3), min: bjcp?.fg_min, max: bjcp?.fg_max },
                    { label: 'ABV', val: abv_pct, fmt: (v: number) => `${v.toFixed(1)}%`, min: bjcp?.abv_min, max: bjcp?.abv_max },
                    { label: 'IBU', val: ibu, fmt: (v: number) => v.toFixed(0), min: bjcp?.ibu_min, max: bjcp?.ibu_max },
                    { label: 'SRM', val: color_srm, fmt: (v: number) => v.toFixed(0), min: bjcp?.color_srm_min, max: bjcp?.color_srm_max },
                  ] as const
                ).map((m) => {
                  const ok = inRange(m.val, m.min, m.max);
                  return (
                    <div key={m.label} className="bg-malt-900/90 border border-malt-800/80 rounded-lg px-2 py-1.5">
                      <div className="text-[10px] text-malt-500">{m.label}</div>
                      <div
                        className={
                          ok === true
                            ? 'text-emerald-300 font-semibold'
                            : ok === false
                              ? 'text-amber-300 font-semibold'
                              : 'text-malt-200 font-semibold'
                        }
                      >
                        {m.val != null ? m.fmt(m.val) : '—'}
                      </div>
                      {m.min != null && m.max != null && (
                        <div className="text-[10px] text-malt-500">
                          {m.fmt(m.min)}–{m.fmt(m.max)}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </>
        ) : (
          <p className="text-xs text-malt-500">No BJCP style specified for this recipe.</p>
        )}
      </div>

      {/* Fermentables */}
      <div>
        <h3 className="text-xs uppercase font-semibold text-malt-400 mb-2">Fermentables</h3>
        <div className="space-y-1.5">
          {recipe_spec.fermentables.map((f, idx) => {
            const meta = ingredientLinks?.[`fermentable:${idx}`];
            return (
              <div key={idx} className="flex flex-wrap items-center justify-between gap-2 bg-malt-950/60 px-3 py-2 rounded-lg">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
                  <IngredientName name={f.name} meta={meta} showInventoryMeta={showInventoryMeta} />
                  <span className="text-xs text-malt-400">({formatLovibond(f.color_lovibond, prefs)})</span>
                  <IngredientLocationBadge meta={meta} showInventoryMeta={showInventoryMeta} />
                </div>
                <span className="font-mono shrink-0 inline-flex items-center gap-1.5">
                  <span className="text-amber-300">{formatMass(f.amount_g, 'fermentable', prefs)}</span>
                  <StockQtyBadge
                    showStockQty={showStockQty}
                    category="fermentable"
                    requiredAmount={effectiveRequired(`fermentable:${idx}`, f.amount_g)}
                    meta={meta}
                    prefs={prefs}
                  />
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Hops */}
      <div>
        <h3 className="text-xs uppercase font-semibold text-malt-400 mb-2">Hops</h3>
        <div className="space-y-1.5">
          {recipe_spec.hops.map((h, idx) => {
            const meta = ingredientLinks?.[`hop:${idx}`];
            return (
              <div key={idx} className="flex flex-wrap items-center justify-between gap-2 bg-malt-950/60 px-3 py-2 rounded-lg">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
                  <IngredientName name={h.name} meta={meta} showInventoryMeta={showInventoryMeta} />
                  <span className="text-xs text-malt-400">
                    ({h.alpha_acid_pct}% AA · {h.use}
                    {h.time_min != null ? ` ${h.time_min}m` : h.dry_hop_day != null ? ` day ${h.dry_hop_day}` : ''})
                  </span>
                  <IngredientLocationBadge meta={meta} showInventoryMeta={showInventoryMeta} />
                </div>
                <span className="font-mono shrink-0 inline-flex items-center gap-1.5">
                  <span className="text-emerald-300">{formatMass(h.amount_g, 'hop', prefs)}</span>
                  <StockQtyBadge
                    showStockQty={showStockQty}
                    category="hop"
                    requiredAmount={effectiveRequired(`hop:${idx}`, h.amount_g)}
                    meta={meta}
                    prefs={prefs}
                  />
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Yeast */}
      <div>
        <h3 className="text-xs uppercase font-semibold text-malt-400 mb-2">Yeast</h3>
        <div className="space-y-1.5">
          {recipe_spec.yeasts.map((y, idx) => {
            const meta = ingredientLinks?.[`yeast:${idx}`];
            return (
              <div key={idx} className="flex flex-wrap items-center justify-between gap-2 bg-malt-950/60 px-3 py-2 rounded-lg">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
                  <IngredientName name={y.name} meta={meta} showInventoryMeta={showInventoryMeta} />
                  <span className="text-xs text-malt-400">({y.attenuation_pct}% att.)</span>
                  <IngredientLocationBadge meta={meta} showInventoryMeta={showInventoryMeta} />
                </div>
                <span className="font-mono shrink-0 inline-flex items-center gap-1.5">
                  <span>{y.amount_count} pkg</span>
                  <StockQtyBadge
                    showStockQty={showStockQty}
                    category="yeast"
                    requiredAmount={effectiveRequired(`yeast:${idx}`, y.amount_count)}
                    meta={meta}
                    prefs={prefs}
                  />
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Misc Ingredients */}
      <div>
        <h3 className="text-xs uppercase font-semibold text-malt-400 mb-2">Misc Ingredients</h3>
        {miscs.length > 0 ? (
          <div className="space-y-1.5">
            {miscs.map((m, idx) => {
              const meta = ingredientLinks?.[`misc:${idx}`];
              const metaText = formatMiscMeta(m);
              return (
                <div key={idx} className="flex flex-wrap items-center justify-between gap-2 bg-malt-950/60 px-3 py-2 rounded-lg">
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
                    <IngredientName name={m.name} meta={meta} showInventoryMeta={showInventoryMeta} />
                    {metaText && <span className="text-xs text-malt-400">({metaText})</span>}
                    <IngredientLocationBadge meta={meta} showInventoryMeta={showInventoryMeta} />
                  </div>
                  <span className="font-mono shrink-0 inline-flex items-center gap-1.5">
                    <span className="text-sky-300">{formatMiscAmount(m)}</span>
                    <StockQtyBadge
                      showStockQty={showStockQty}
                      category="misc"
                      requiredAmount={effectiveRequired(`misc:${idx}`, m.amount)}
                      meta={meta}
                      prefs={prefs}
                    />
                  </span>
                </div>
              );
            })}
          </div>
        ) : (
          <p className="text-xs text-malt-500 bg-malt-950/40 px-3 py-2 rounded-lg">No misc ingredients.</p>
        )}
      </div>

      {/* Mash Profile */}
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
          <h3 className="text-xs uppercase font-semibold text-malt-400 inline-flex items-center gap-1.5">
            <Flame className="w-3.5 h-3.5 text-orange-400" /> Mash Profile
          </h3>
          {recipe_spec.mash_profile_name && (
            <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-malt-800 text-malt-300">
              {recipe_spec.mash_profile_name}
            </span>
          )}
        </div>
        {mashSteps.length > 0 ? (
          <div className="space-y-1.5">
            {mashSteps.map((m, idx) => (
              <div key={`m-${idx}`} className="flex justify-between gap-2 bg-malt-950/60 px-3 py-2 rounded-lg">
                <span>
                  {m.name || `Step ${idx + 1}`}
                  {m.step_type && <span className="text-xs text-malt-400"> ({m.step_type})</span>}
                </span>
                <span className="font-mono text-orange-300 shrink-0">
                  {formatTemp(m.target_temp_c, prefs)} · {m.duration_min} min
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-malt-500 bg-malt-950/40 px-3 py-2 rounded-lg">No mash steps specified.</p>
        )}
      </div>

      {/* Fermentation Profile */}
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
          <h3 className="text-xs uppercase font-semibold text-malt-400 inline-flex items-center gap-1.5">
            <Thermometer className="w-3.5 h-3.5 text-violet-400" /> Fermentation Profile
          </h3>
          {recipe_spec.fermentation_profile_name && (
            <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-malt-800 text-malt-300">
              {recipe_spec.fermentation_profile_name}
            </span>
          )}
        </div>
        {fermSteps.length > 0 ? (
          <div className="space-y-1.5">
            {fermSteps.map((f, idx) => (
              <div key={`f-${idx}`} className="flex justify-between gap-2 bg-malt-950/60 px-3 py-2 rounded-lg">
                <span>{f.name || `Step ${idx + 1}`}</span>
                <span className="font-mono text-violet-300 shrink-0">
                  {formatTemp(f.target_temp_c, prefs)} · {f.duration_days} {f.duration_days === 1 ? 'day' : 'days'}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-malt-500 bg-malt-950/40 px-3 py-2 rounded-lg">No fermentation steps specified.</p>
        )}
      </div>

      {/* Water Profile */}
      <div className="bg-malt-950/70 border border-malt-800 rounded-xl p-3.5 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs uppercase font-semibold text-malt-400 inline-flex items-center gap-1.5">
            <Droplets className="w-3.5 h-3.5 text-cyan-400" /> Water Profile
          </h3>
          {water?.name && (
            <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-300">
              {water.name}
            </span>
          )}
        </div>

        {water && (hasWaterIons || water.mash_ph != null || water.ph != null || water.name) ? (
          <>
            {water.source_name && water.source_name !== water.name && (
              <p className="text-xs text-malt-400">Source water: {water.source_name}</p>
            )}
            {hasWaterIons && (
              <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 text-center font-mono text-xs">
                {(
                  [
                    { label: 'Ca²⁺', val: water.calcium_ppm },
                    { label: 'Mg²⁺', val: water.magnesium_ppm },
                    { label: 'Na⁺', val: water.sodium_ppm },
                    { label: 'Cl⁻', val: water.chloride_ppm },
                    { label: 'SO₄²⁻', val: water.sulfate_ppm },
                    { label: 'HCO₃⁻', val: water.bicarbonate_ppm },
                  ] as const
                ).map((ion) => (
                  <div key={ion.label} className="bg-malt-900/90 border border-malt-800/80 rounded-lg px-2 py-1.5">
                    <div className="text-[10px] text-malt-500">{ion.label}</div>
                    <div className="text-cyan-200 font-semibold">{ion.val != null ? ion.val.toFixed(0) : '—'}</div>
                    <div className="text-[9px] text-malt-500">ppm</div>
                  </div>
                ))}
              </div>
            )}
            {(water.mash_ph != null || water.ph != null || water.so4_cl_ratio != null) && (
              <div className="flex flex-wrap gap-2 pt-0.5 text-xs font-mono">
                {water.mash_ph != null && (
                  <span className="px-2 py-1 rounded bg-malt-900 border border-malt-800 text-malt-300">
                    Mash pH: <strong className="text-cyan-300">{water.mash_ph.toFixed(2)}</strong>
                  </span>
                )}
                {water.ph != null && (
                  <span className="px-2 py-1 rounded bg-malt-900 border border-malt-800 text-malt-300">
                    Water pH: <strong className="text-cyan-300">{water.ph.toFixed(2)}</strong>
                  </span>
                )}
                {water.so4_cl_ratio != null && (
                  <span className="px-2 py-1 rounded bg-malt-900 border border-malt-800 text-malt-300">
                    SO₄:Cl: <strong className="text-cyan-300">{water.so4_cl_ratio.toFixed(2)}:1</strong>
                  </span>
                )}
              </div>
            )}
          </>
        ) : (
          <p className="text-xs text-malt-500">No water profile specified for this recipe.</p>
        )}
      </div>

      {/* Notes (when present) */}
      {notes && notes.trim() && (
        <div className="bg-malt-950/60 border border-malt-800 rounded-xl p-3.5 space-y-1">
          <h3 className="text-xs uppercase font-semibold text-malt-400">Notes</h3>
          <p className="text-xs text-malt-300 whitespace-pre-wrap">{notes}</p>
        </div>
      )}
    </div>
  );
}
