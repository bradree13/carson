import { useEffect, useState } from 'react';
import { SrmSwatch } from './SrmSwatch';

export const ALLOWED_LOGO_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'] as const;
export const ALLOWED_LOGO_ACCEPT = ALLOWED_LOGO_TYPES.join(',');
export const MAX_LOGO_BYTES = 2 * 1024 * 1024;

export function validateLogoFile(file: File): string | null {
  if (file.size === 0) {
    return 'Selected file is empty.';
  }
  if (file.size > MAX_LOGO_BYTES) {
    return 'Logo image must be 2 MB or smaller.';
  }
  if (file.type && !ALLOWED_LOGO_TYPES.includes(file.type as (typeof ALLOWED_LOGO_TYPES)[number])) {
    return 'Unsupported format. Please choose a PNG, JPEG, WebP, or GIF image.';
  }
  return null;
}

interface RecipeLogoProps {
  logoUrl?: string | null;
  name: string;
  srm?: number | null;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

const SIZE_CLASSES: Record<'sm' | 'md' | 'lg', string> = {
  sm: 'w-8 h-8 rounded-lg',
  md: 'w-11 h-11 rounded-xl',
  lg: 'w-16 h-16 rounded-xl',
};

export function RecipeLogo({ logoUrl, name, srm, size = 'md', className = '' }: RecipeLogoProps) {
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [logoUrl]);

  if (!logoUrl || imgFailed) {
    return <SrmSwatch srm={srm} size={size} />;
  }

  return (
    <span
      className={`inline-flex items-center justify-center bg-slate-950/90 border border-slate-700/80 p-0.5 shrink-0 overflow-hidden ${SIZE_CLASSES[size]} ${className}`}
      title={`${name} logo`}
    >
      <img
        src={logoUrl}
        alt={`${name} logo`}
        loading="lazy"
        onError={() => setImgFailed(true)}
        className="w-full h-full object-contain rounded-[9px]"
      />
    </span>
  );
}
