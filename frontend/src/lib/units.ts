export type UnitSystem = 'imperial' | 'metric' | 'hybrid';

export interface UnitPrefs {
  unit_system: UnitSystem;
  hop_unit: 'oz' | 'g';
  color_unit: 'lovibond' | 'ebc';
  gravity_unit: 'sg' | 'plato';
}

export const DEFAULT_UNITS: UnitPrefs = {
  unit_system: 'imperial',
  hop_unit: 'oz',
  color_unit: 'lovibond',
  gravity_unit: 'sg',
};

export const G_PER_LB = 453.59237;
export const G_PER_OZ = 28.349523125;
export const ML_PER_GAL = 3785.411784;

export function gToLb(g: number): number {
  return g / G_PER_LB;
}
export function lbToG(lb: number): number {
  return lb * G_PER_LB;
}
export function gToOz(g: number): number {
  return g / G_PER_OZ;
}
export function ozToG(oz: number): number {
  return oz * G_PER_OZ;
}
export function mlToGal(ml: number): number {
  return ml / ML_PER_GAL;
}
export function galToMl(gal: number): number {
  return gal * ML_PER_GAL;
}
export function cToF(c: number): number {
  return (c * 9) / 5 + 32;
}
export function fToC(f: number): number {
  return ((f - 32) * 5) / 9;
}

export function formatMass(grams: number, category: string, prefs: UnitPrefs = DEFAULT_UNITS): string {
  if (category === 'hop') {
    if (prefs.unit_system === 'metric' || prefs.hop_unit === 'g') {
      return `${grams.toFixed(1)} g`;
    }
    return `${gToOz(grams).toFixed(2)} oz`;
  }
  if (prefs.unit_system === 'metric') {
    return grams >= 1000 ? `${(grams / 1000).toFixed(2)} kg` : `${grams.toFixed(0)} g`;
  }
  const totalOz = gToOz(grams);
  const roundedTenthsOz = Math.round(totalOz * 10) / 10;
  if (roundedTenthsOz >= 16) {
    const wholeLb = Math.floor(roundedTenthsOz / 16);
    const remOz = Math.round((roundedTenthsOz - wholeLb * 16) * 10) / 10;
    if (remOz < 0.05) return `${wholeLb} lb`;
    return `${wholeLb} lb ${remOz.toFixed(1)} oz`;
  }
  return `${totalOz.toFixed(2)} oz`;
}

export function formatQuantity(
  qty: number,
  unitKind: 'mass_g' | 'volume_ml' | 'count',
  category: string,
  prefs: UnitPrefs = DEFAULT_UNITS,
): string {
  if (unitKind === 'count') {
    const label = category === 'yeast' ? 'pkg' : 'unit';
    return `${Number(qty.toFixed(2))} ${label}${qty === 1 ? '' : 's'}`;
  }
  if (unitKind === 'volume_ml') {
    return formatVolume(qty, prefs);
  }
  return formatMass(qty, category, prefs);
}

export function formatVolume(ml: number, prefs: UnitPrefs = DEFAULT_UNITS): string {
  if (prefs.unit_system === 'metric') {
    return `${(ml / 1000).toFixed(2)} L`;
  }
  return `${mlToGal(ml).toFixed(2)} gal`;
}

export function formatTemp(c: number, prefs: UnitPrefs = DEFAULT_UNITS): string {
  if (prefs.unit_system === 'metric') {
    return `${c.toFixed(1)} °C`;
  }
  return `${cToF(c).toFixed(1)} °F`;
}

export function formatLovibond(lov: number | null | undefined, prefs: UnitPrefs = DEFAULT_UNITS): string {
  if (lov === null || lov === undefined) return '—';
  if (prefs.color_unit === 'ebc') {
    const srm = Math.max(0, 1.3546 * lov - 0.76);
    return `${(srm * 1.97).toFixed(1)} EBC`;
  }
  return `${lov.toFixed(1)} °L`;
}

const SRM_HEX_TABLE: Array<[number, string]> = [
  [1, '#FFE699'],
  [2, '#FFD878'],
  [3, '#FFCA5A'],
  [4, '#FFBF42'],
  [5, '#FBB123'],
  [6, '#F8A600'],
  [7, '#F39C00'],
  [8, '#EA8F00'],
  [9, '#E58500'],
  [10, '#DE7C00'],
  [12, '#CF6900'],
  [14, '#C35900'],
  [16, '#B54C00'],
  [18, '#A63E00'],
  [20, '#9B3200'],
  [24, '#821E00'],
  [28, '#6B1400'],
  [32, '#540B00'],
  [36, '#3D0708'],
  [40, '#260606'],
];

export function srmToHex(srm: number | null | undefined): string {
  if (srm === null || srm === undefined || srm <= 0) return '#633B22';
  for (const [limit, hex] of SRM_HEX_TABLE) {
    if (srm <= limit) return hex;
  }
  return '#160404';
}

export function stockTolerance(required: number, unitKind?: string | null): number {
  if (unitKind === 'count') return 1e-6;
  return Math.max(1e-6, Math.min(0.05, Math.abs(required) * 0.01));
}

export function hasSufficientStock(
  available: number,
  required: number,
  unitKind?: string | null,
): boolean {
  if (available <= 0) return false;
  return available + stockTolerance(required, unitKind) >= required;
}
