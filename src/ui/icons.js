export const svgLogo = (size = 22) => `
  <span class="brand-mark" style="width:${size}px;height:${size}px" aria-hidden="true">
    <svg width="${Math.round(size * 0.62)}" height="${Math.round(size * 0.62)}" viewBox="0 0 16 16" fill="none">
      <rect x="2" y="2.2" width="6.2" height="11.6" rx="1.4" fill="#09090B"/>
      <rect x="10.4" y="2.2" width="3.6" height="11.6" rx="1.4" fill="#09090B"/>
    </svg>
  </span>
`;

export const svgPlay = (size = 10) => `
  <svg width="${size}" height="${size}" viewBox="0 0 10 12" fill="currentColor" aria-hidden="true">
    <path d="M1 1.2L9.2 6L1 10.8V1.2Z"/>
  </svg>
`;

export const svgPause = (size = 10) => `
  <svg width="${size}" height="${size}" viewBox="0 0 10 12" fill="currentColor" aria-hidden="true">
    <rect x="1.5" y="1" width="2.6" height="10" rx="0.8"/>
    <rect x="5.9" y="1" width="2.6" height="10" rx="0.8"/>
  </svg>
`;

export const svgPlus = (size = 12) => `
  <svg width="${size}" height="${size}" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true">
    <path d="M6 1.5v9M1.5 6h9"/>
  </svg>
`;

export const svgClose = (size = 14) => `
  <svg width="${size}" height="${size}" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" aria-hidden="true">
    <path d="M2 2l10 10M12 2L2 12"/>
  </svg>
`;

export const svgUndo = () => `
  <svg width="14" height="12" viewBox="0 0 14 12" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M4.5 1.5L1 5l3.5 3.5M1 5h8c2.2 0 4 1.5 4 3.5"/>
  </svg>
`;

export const svgRedo = () => `
  <svg width="14" height="12" viewBox="0 0 14 12" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M9.5 1.5L13 5l-3.5 3.5M13 5H5C2.8 5 1 6.5 1 8.5"/>
  </svg>
`;

export const svgExternal = (size = 10) => `
  <svg width="${size}" height="${size}" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M1.5 8.5l7-7M3.5 1.5h5v5"/>
  </svg>
`;

export const svgUp = () => `
  <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M2 6.5L5 3.5l3 3"/>
  </svg>
`;

export const svgDown = () => `
  <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M2 3.5l3 3 3-3"/>
  </svg>
`;

export const svgCopy = () => `
  <svg width="11" height="11" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round" aria-hidden="true">
    <rect x="4" y="4" width="6.5" height="6.5" rx="1.2"/>
    <path d="M8 4V2.5A1 1 0 0 0 7 1.5H2.5a1 1 0 0 0-1 1V7a1 1 0 0 0 1 1H4"/>
  </svg>
`;

export const svgTrash = () => `
  <svg width="11" height="11" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M2 3h8M4.5 3V2h3v1M3.2 3l.5 7.2h4.6L8.8 3"/>
  </svg>
`;

export function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}
