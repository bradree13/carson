import { useEffect, useState } from 'react';
import QRCode from 'qrcode';
import { Download, ExternalLink, Printer, QrCode, X } from 'lucide-react';
import { InventoryItem } from '../api/client';
import { DEFAULT_UNITS, formatLovibond, UnitPrefs } from '../lib/units';

interface QrLabelModalProps {
  item: InventoryItem;
  prefs?: UnitPrefs;
  onClose: () => void;
}

export function QrLabelModal({ item, prefs = DEFAULT_UNITS, onClose }: QrLabelModalProps) {
  const carsonUrl = `${window.location.origin}/inventory/${item.id}`;
  const vendorUrl = item.supplier_url || '';

  const [target, setTarget] = useState<'carson' | 'vendor'>(vendorUrl ? 'carson' : 'carson');
  const [includeCaption, setIncludeCaption] = useState(true);
  const [printerMode, setPrinterMode] = useState<'paper' | 'thermal'>('paper');
  const [svgMarkup, setSvgMarkup] = useState('');
  const [pngDataUrl, setPngDataUrl] = useState('');

  const activeUrl = target === 'vendor' && vendorUrl ? vendorUrl : carsonUrl;

  const specBadge = [
    item.color_lovibond != null ? formatLovibond(item.color_lovibond, prefs) : null,
    item.alpha_acid_pct != null ? `${item.alpha_acid_pct}% AA` : null,
    item.attenuation_pct != null ? `${item.attenuation_pct}% Att` : null,
  ]
    .filter(Boolean)
    .join(' · ');

  useEffect(() => {
    let active = true;
    // Generate crisp SVG (vector) and 450x450 PNG (exact 1.5in x 1.5in at 300 DPI)
    QRCode.toString(activeUrl, {
      type: 'svg',
      margin: 2,
      errorCorrectionLevel: 'M',
      color: { dark: '#000000', light: '#ffffff' },
    })
      .then((svg) => {
        if (active) setSvgMarkup(svg);
      })
      .catch(() => {});

    QRCode.toDataURL(activeUrl, {
      width: 450,
      margin: 2,
      errorCorrectionLevel: 'M',
      color: { dark: '#000000', light: '#ffffff' },
    })
      .then((url) => {
        if (active) setPngDataUrl(url);
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, [activeUrl]);

  function escapeHtml(s: string): string {
    return s
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function handlePrint() {
    if (!svgMarkup) return;

    // Clean SVG with explicit 100% sizing inside the exact 1.5in x 1.5in container
    const responsiveSvg = svgMarkup.replace(
      /<svg\b([^>]*)>/,
      '<svg$1 style="width:100%;height:100%;display:block;">',
    );

    const pageCss =
      printerMode === 'thermal'
        ? `@page { size: 1.5in 1.5in; margin: 0; }
           body { margin: 0; padding: 0; width: 1.5in; height: 1.5in; }`
        : `@page { margin: 0.5in; }
           body { margin: 0; padding: 0; }`;

    const borderCss = printerMode === 'paper' ? 'border: 1px dashed #64748b;' : 'border: none;';

    const html = `<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>QR Label - ${escapeHtml(item.name)}</title>
  <style>
    ${pageCss}
    * { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    body {
      background: #ffffff;
      color: #000000;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    .label {
      width: 1.5in;
      height: 1.5in;
      ${borderCss}
      padding: ${includeCaption ? '0.06in' : '0.04in'};
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      background: #ffffff;
    }
    .qr-box {
      width: ${includeCaption ? '1.08in' : '1.42in'};
      height: ${includeCaption ? '1.08in' : '1.42in'};
      flex-shrink: 0;
    }
    .caption {
      width: 100%;
      text-align: center;
      margin-top: 0.03in;
      line-height: 1.1;
    }
    .title {
      font-size: 7.5pt;
      font-weight: 700;
      color: #000000;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .meta {
      font-size: 6.5pt;
      color: #222222;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      margin-top: 0.01in;
    }
  </style>
</head>
<body>
  <div class="label">
    <div class="qr-box">${responsiveSvg}</div>
    ${
      includeCaption
        ? `<div class="caption">
             <div class="title">${escapeHtml(item.name)}</div>
             <div class="meta">${escapeHtml([specBadge, item.location_text].filter(Boolean).join(' · ') || item.supplier_name)}</div>
           </div>`
        : ''
    }
  </div>
</body>
</html>`;

    // Render into a hidden iframe to avoid popup blockers on laptop & mobile browsers
    const iframe = document.createElement('iframe');
    iframe.style.position = 'fixed';
    iframe.style.right = '0';
    iframe.style.bottom = '0';
    iframe.style.width = '0';
    iframe.style.height = '0';
    iframe.style.border = '0';
    document.body.appendChild(iframe);

    const doc = iframe.contentWindow?.document;
    if (!doc) {
      document.body.removeChild(iframe);
      return;
    }
    doc.open();
    doc.write(html);
    doc.close();

    setTimeout(() => {
      iframe.contentWindow?.focus();
      iframe.contentWindow?.print();
      setTimeout(() => {
        document.body.removeChild(iframe);
      }, 1500);
    }, 150);
  }

  function handleDownloadPng() {
    if (!pngDataUrl) return;
    const a = document.createElement('a');
    a.href = pngDataUrl;
    const slug = item.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    a.download = `${slug || 'ingredient'}-qr-1.5in.png`;
    a.click();
  }

  function handleDownloadSvg() {
    if (!svgMarkup) return;
    const sizedSvg = svgMarkup.replace(
      /<svg\b([^>]*)>/,
      '<svg$1 width="1.5in" height="1.5in">',
    );
    const blob = new Blob([sizedSvg], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    const slug = item.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    a.download = `${slug || 'ingredient'}-qr-1.5in.svg`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-slate-900 border border-slate-700 w-full sm:max-w-md rounded-t-2xl sm:rounded-2xl overflow-hidden flex flex-col max-h-[92vh]">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <QrCode className="w-5 h-5 text-amber-400" />
            <div>
              <h2 className="font-bold text-base">1.5" × 1.5" QR Label</h2>
              <p className="text-xs text-slate-400 truncate max-w-64">{item.name}</p>
            </div>
          </div>
          <button onClick={onClose} className="p-2 text-slate-400 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4 text-sm">
          {/* Target URL Toggle */}
          <div className="space-y-1.5">
            <div className="text-xs font-semibold text-slate-300">QR Code Destination Webpage</div>
            <div className="grid grid-cols-2 gap-1.5 bg-slate-950 p-1 rounded-xl border border-slate-800">
              <button
                type="button"
                onClick={() => setTarget('carson')}
                className={`py-2 px-2 rounded-lg text-xs font-semibold transition-colors ${
                  target === 'carson' ? 'bg-amber-500 text-slate-950' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Carson Ingredient Page
              </button>
              <button
                type="button"
                disabled={!vendorUrl}
                onClick={() => setTarget('vendor')}
                className={`py-2 px-2 rounded-lg text-xs font-semibold transition-colors disabled:opacity-40 ${
                  target === 'vendor' ? 'bg-amber-500 text-slate-950' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Vendor Page ({item.supplier_name || 'Link'})
              </button>
            </div>
            <a
              href={activeUrl}
              target="_blank"
              rel="noreferrer"
              className="text-[11px] text-amber-400 hover:underline break-all inline-flex items-center gap-1"
            >
              {activeUrl} <ExternalLink className="w-3 h-3 shrink-0" />
            </a>
          </div>

          {/* True-to-Scale 1.5" x 1.5" Label Preview */}
          <div className="flex flex-col items-center py-2">
            <div className="text-[11px] text-slate-400 mb-2 font-mono">
              Print Size: 1.50 in × 1.50 in
            </div>
            <div
              className="bg-white text-black rounded-md shadow-lg border border-dashed border-slate-400 flex flex-col items-center justify-center overflow-hidden"
              style={{ width: '1.5in', height: '1.5in', padding: includeCaption ? '0.06in' : '0.04in' }}
            >
              <div
                style={{
                  width: includeCaption ? '1.08in' : '1.42in',
                  height: includeCaption ? '1.08in' : '1.42in',
                }}
                dangerouslySetInnerHTML={{
                  __html: svgMarkup.replace(
                    /<svg\b([^>]*)>/,
                    '<svg$1 style="width:100%;height:100%;display:block;">',
                  ),
                }}
              />
              {includeCaption && (
                <div className="w-full text-center mt-0.5 leading-tight px-0.5">
                  <div className="text-[10px] font-bold text-black truncate">{item.name}</div>
                  <div className="text-[8.5px] text-slate-700 truncate">
                    {[specBadge, item.location_text].filter(Boolean).join(' · ') || item.supplier_name}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Print Options */}
          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 space-y-2.5 text-xs">
            <label className="flex items-center justify-between gap-2 cursor-pointer">
              <span className="text-slate-300">Include ingredient name & spec inside 1.5" × 1.5" label</span>
              <input
                type="checkbox"
                checked={includeCaption}
                onChange={(e) => setIncludeCaption(e.target.checked)}
                className="w-4 h-4 accent-amber-500"
              />
            </label>

            <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-800/80">
              <span className="text-slate-300">Printer format</span>
              <select
                value={printerMode}
                onChange={(e) => setPrinterMode(e.target.value as 'paper' | 'thermal')}
                className="px-2.5 py-1.5 bg-slate-900 border border-slate-700 rounded-lg text-xs"
              >
                <option value="paper">Standard Paper (1.5" × 1.5" cut box)</option>
                <option value="thermal">Thermal Label Printer (1.5" × 1.5" page)</option>
              </select>
            </div>
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={handleDownloadPng}
              className="inline-flex items-center gap-1 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium"
              title="Download 450x450px PNG (1.5 in @ 300 DPI)"
            >
              <Download className="w-3.5 h-3.5" /> PNG
            </button>
            <button
              type="button"
              onClick={handleDownloadSvg}
              className="inline-flex items-center gap-1 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium"
              title="Download 1.5in x 1.5in SVG"
            >
              <Download className="w-3.5 h-3.5" /> SVG
            </button>
          </div>
          <button
            type="button"
            onClick={handlePrint}
            disabled={!svgMarkup}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-semibold text-sm"
          >
            <Printer className="w-4 h-4" /> Print 1.5" × 1.5" QR
          </button>
        </div>
      </div>
    </div>
  );
}
