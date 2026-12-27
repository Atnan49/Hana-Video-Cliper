export const svgLogo = (size = 22) => `
  <span class="brand-mark" style="width:${size}px;height:${size}px" aria-hidden="true">
    <svg width="${Math.round(size * 0.62)}" height="${Math.round(size * 0.62)}" viewBox="0 0 16 16" fill="none">
      <rect x="2" y="2.2" width="6.2" height="11.6" rx="1.4" fill="#09090B"/>
      <rect x="10.4" y="2.2" width="3.6" height="11.6" rx="1.4" fill="#09090B"/>
    </svg>
  </span>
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

export const svgExternal = (size = 10) => `
  <svg width="${size}" height="${size}" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M1.5 8.5l7-7M3.5 1.5h5v5"/>
  </svg>
`;

export const svgUpload = (size = 18) => `
  <svg width="${size}" height="${size}" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M10 13V4M6.5 7.5L10 4l3.5 3.5M4 14v1.5A1.5 1.5 0 0 0 5.5 17h9a1.5 1.5 0 0 0 1.5-1.5V14"/>
  </svg>
`;

export const svgLink = (size = 14) => `
  <svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M6.8 9.2a3.2 3.2 0 0 0 4.5 0l2-2a3.2 3.2 0 0 0-4.5-4.5L7.6 3.9"/>
    <path d="M9.2 6.8a3.2 3.2 0 0 0-4.5 0l-2 2a3.2 3.2 0 1 0 4.5 4.5l1.2-1.2"/>
  </svg>
`;

export const svgScissors = (size = 14) => `
  <svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <circle cx="4" cy="4.5" r="2"/>
    <circle cx="4" cy="11.5" r="2"/>
    <path d="M5.6 5.8L13.5 11.5M5.6 10.2L13.5 4.5"/>
  </svg>
`;

export const svgDownload = (size = 13) => `
  <svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M8 2.5v8M4.8 7.5L8 10.7l3.2-3.2M3 13h10"/>
  </svg>
`;

export const svgRefresh = (size = 13) => `
  <svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M13 8a5 5 0 1 1-1.5-3.6L13 5.8M13 2.5v3.3H9.7"/>
  </svg>
`;

export const svgSparkle = (size = 13) => `
  <svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M8 1.8l1.6 4.6L14.2 8l-4.6 1.6L8 14.2l-1.6-4.6L1.8 8l4.6-1.6L8 1.8Z"/>
  </svg>
`;

export const svgFilm = (size = 14) => `
  <svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <rect x="2" y="2.5" width="12" height="11" rx="2"/>
    <path d="M6.5 6l4 2-4 2V6Z"/>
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
