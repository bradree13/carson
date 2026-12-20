import { srmToHex } from '../lib/units';

export function SrmSwatch({ srm, size = 'md' }: { srm?: number | null; size?: 'sm' | 'md' | 'lg' }) {
  const hex = srmToHex(srm);
  const dims = size === 'sm' ? 'w-4 h-4' : size === 'lg' ? 'w-9 h-9' : 'w-6 h-6';
  return (
    <span
      className={`inline-block rounded-full border border-white/20 shadow-inner shrink-0 ${dims}`}
      style={{ backgroundColor: hex }}
      title={srm != null ? `${srm.toFixed(1)} SRM` : 'Color N/A'}
    />
  );
}
