import { HEIGHT, THEMES, WIDTH, rgbCss } from '../data/presets.js';

const FONT_FAMILY = "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif";
const SAFE_CONTENT_BOTTOM = 1360;

// Caches
const bgCache = new Map();
const imageCache = new Map();

let fontsReady = false;
const fontReadyListeners = new Set();

if (typeof document !== 'undefined' && document.fonts?.ready) {
  document.fonts.ready.then(() => {
    fontsReady = true;
    fontReadyListeners.forEach((cb) => cb());
  });
}

export function onFontsReady(cb) {
  if (fontsReady) cb();
  fontReadyListeners.add(cb);
  return () => fontReadyListeners.delete(cb);
}

// Easing & math helpers (exact port of Colab Cell 2)
export const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
export const easeOutCubic = (x) => {
  const t = clamp01(x);
  return 1 - (1 - t) ** 3;
};
export const easeOutBack = (x) => {
  const t = clamp01(x);
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2;
};
const lerp = (a, b, t) => a + (b - a) * t;
const lerpRgb = (c1, c2, t) => [
  Math.round(lerp(c1[0], c2[0], t)),
  Math.round(lerp(c1[1], c2[1], t)),
  Math.round(lerp(c1[2], c2[2], t)),
];

function fontStr(size, weight = 700) {
  return `${weight} ${Math.max(12, Math.round(size))}px ${FONT_FAMILY}`;
}

function roundRectPath(ctx, x, y, w, h, r) {
  const rr = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

function fitFontSize(ctx, text, maxW, startSize, minSize = 22, weight = 800) {
  let s = startSize;
  while (s > minSize) {
    ctx.font = fontStr(s, weight);
    if (ctx.measureText(String(text || '')).width <= maxW) return s;
    s -= 2;
  }
  return minSize;
}

function wrapTextPx(ctx, text, maxW, maxLines = null) {
  const words = String(text || '').trim().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const lines = [];
  let current = [];
  for (const w of words) {
    const test = [...current, w].join(' ');
    if (ctx.measureText(test).width <= maxW || !current.length) {
      current.push(w);
    } else {
      lines.push(current.join(' '));
      current = [w];
    }
  }
  if (current.length) lines.push(current.join(' '));
  if (maxLines && lines.length > maxLines) {
    const trimmed = lines.slice(0, maxLines);
    let last = trimmed[maxLines - 1];
    while (last && ctx.measureText(`${last}…`).width > maxW) {
      const sp = last.lastIndexOf(' ');
      last = sp > 0 ? last.slice(0, sp) : last.slice(0, -1);
    }
    trimmed[maxLines - 1] = last ? `${last.replace(/[\s,.;:-]+$/, '')}…` : '…';
    return trimmed;
  }
  return lines;
}

function estimateWordTimings(text, startT, duration) {
  const words = String(text || '').trim().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const weights = words.map(
    (w) => Math.max(2, w.length) + (/[.!?]$/.test(w) ? 2.4 : /[,;:]$/.test(w) ? 1.2 : 0),
  );
  const total = weights.reduce((a, b) => a + b, 0);
  const out = [];
  let cur = startT;
  words.forEach((w, i) => {
    const seg = duration * (weights[i] / total);
    out.push({ word: w, start: cur, end: cur + seg });
    cur += seg;
  });
  return out;
}

export function buildCaptionChunks(wordTimings, maxWords = 5, maxChars = 26) {
  if (!wordTimings.length) return [];
  const groups = [];
  let cur = [];
  let chars = 0;
  for (const w of wordTimings) {
    const len = w.word.length + (cur.length ? 1 : 0);
    if (cur.length && (cur.length >= maxWords || chars + len > maxChars)) {
      groups.push(cur);
      cur = [];
      chars = 0;
    }
    cur.push(w);
    chars += len;
    if (/[.!?]$/.test(w.word) && cur.length >= 2) {
      groups.push(cur);
      cur = [];
      chars = 0;
    }
  }
  if (cur.length) groups.push(cur);

  return groups.map((grp, i) => {
    const st = Math.max(0, grp[0].start - 0.06);
    let en = grp[grp.length - 1].end + 0.16;
    if (i + 1 < groups.length) {
      en = Math.min(en, Math.max(0, groups[i + 1][0].start - 0.06) - 0.01);
    }
    return {
      words: grp,
      start: grp[0].start,
      end: grp[grp.length - 1].end,
      display_start: st,
      display_end: Math.max(grp[grp.length - 1].end, en),
    };
  });
}

function getBaseBackground(themeName) {
  if (bgCache.has(themeName)) return bgCache.get(themeName);
  const theme = THEMES[themeName] || THEMES.cyber_ai;
  const off = document.createElement('canvas');
  off.width = WIDTH;
  off.height = HEIGHT;
  const ctx = off.getContext('2d');

  const g = ctx.createLinearGradient(0, 0, 0, HEIGHT);
  g.addColorStop(0, rgbCss(theme.bg_top));
  g.addColorStop(1, rgbCss(theme.bg_bottom));
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  // Subtle vignette
  const vig = ctx.createRadialGradient(WIDTH * 0.5, HEIGHT * 0.45, 160, WIDTH * 0.5, HEIGHT * 0.45, HEIGHT * 0.62);
  vig.addColorStop(0, 'rgba(0,0,0,0)');
  vig.addColorStop(1, 'rgba(0,0,0,0.32)');
  ctx.fillStyle = vig;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  // Subtle 90px dot grid matching Colab Cell 2
  const step = 90;
  ctx.strokeStyle = 'rgba(255,255,255,0.028)';
  ctx.lineWidth = 1;
  for (let gx = 0; gx < WIDTH; gx += step) {
    ctx.beginPath();
    ctx.moveTo(gx, 0);
    ctx.lineTo(gx, HEIGHT);
    ctx.stroke();
  }
  for (let gy = 0; gy < HEIGHT; gy += step) {
    ctx.beginPath();
    ctx.moveTo(0, gy);
    ctx.lineTo(WIDTH, gy);
    ctx.stroke();
  }
  ctx.fillStyle = 'rgba(255,255,255,0.07)';
  for (let gx = 0; gx < WIDTH; gx += step) {
    for (let gy = 0; gy < HEIGHT; gy += step) {
      ctx.beginPath();
      ctx.arc(gx, gy, 2, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  bgCache.set(themeName, off);
  return off;
}

function getCachedImage(src, onLoad) {
  if (!src) return null;
  const entry = imageCache.get(src);
  if (entry) return entry.loaded ? entry.img : null;

  const img = new Image();
  if (!src.startsWith('blob:') && !src.startsWith('data:')) {
    img.crossOrigin = 'anonymous';
  }
  const rec = { img, loaded: false, failed: false };
  imageCache.set(src, rec);
  img.onload = () => {
    rec.loaded = true;
    if (onLoad) onLoad();
  };
  img.onerror = () => {
    rec.failed = true;
  };
  img.src = src;
  return null;
}

function drawAmbientOrbs(ctx, t, seed, theme) {
  const configs = [
    [theme.accent, 420, 0.24, 160 + Math.sin(t * 0.25 + seed) * 110, 260 + Math.cos(t * 0.21 + seed) * 90],
    [theme.accent2, 460, 0.22, WIDTH - 200 + Math.cos(t * 0.22 + seed * 1.3) * 100, HEIGHT - 520 + Math.sin(t * 0.19 + seed) * 110],
    [theme.accent, 300, 0.13, WIDTH * 0.55 + Math.sin(t * 0.3 + seed * 2.1) * 140, HEIGHT * 0.48 + Math.cos(t * 0.26 + seed) * 120],
  ];
  for (const [col, rad, maxA, cx, cy] of configs) {
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, rad);
    g.addColorStop(0, rgbCss(col, maxA));
    g.addColorStop(0.5, rgbCss(col, maxA * 0.28));
    g.addColorStop(1, rgbCss(col, 0));
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, Math.PI * 2);
    ctx.fill();
  }
}

function drawParticles(ctx, t, seed, theme) {
  for (let i = 0; i < 16; i += 1) {
    const bx = ((Math.sin(seed * 12.9898 + i * 78.233) * 43758.5453) % 1 + 1) % 1;
    const by = ((Math.sin(seed * 93.9898 + i * 41.123) * 28471.321) % 1 + 1) % 1;
    const px = 55 + bx * (WIDTH - 110) + Math.sin(t * 0.65 + i * 1.1) * 24;
    const speed = 18 + (i % 5) * 7;
    const py = ((120 + by * (HEIGHT - 360) - t * speed) % (HEIGHT - 180) + (HEIGHT - 180)) % (HEIGHT - 180) + 90;
    const r = 3 + (i % 4) * 1.8;
    const a = 0.12 + 0.15 * (0.5 + 0.5 * Math.sin(t * 1.9 + i));
    ctx.fillStyle = rgbCss(i % 2 === 0 ? theme.accent : theme.accent2, a);
    ctx.beginPath();
    ctx.arc(px, py, r, 0, Math.PI * 2);
    ctx.fill();
  }
}

function drawGlassCard(ctx, x, y, w, h, r, fillRgba, borderRgba, accentBar = null, shadow = true) {
  const alphaScale = clamp01(fillRgba[3] / 214);
  if (shadow && alphaScale > 0.05) {
    ctx.save();
    ctx.shadowColor = `rgba(0,0,0,${0.42 * alphaScale})`;
    ctx.shadowBlur = 32;
    ctx.shadowOffsetY = 12;
    roundRectPath(ctx, x, y, w, h, r);
    ctx.fillStyle = rgbCss(fillRgba, fillRgba[3] / 255);
    ctx.fill();
    ctx.restore();
  } else {
    roundRectPath(ctx, x, y, w, h, r);
    ctx.fillStyle = rgbCss(fillRgba, fillRgba[3] / 255);
    ctx.fill();
  }
  roundRectPath(ctx, x, y, w, h, r);
  ctx.lineWidth = 2;
  ctx.strokeStyle = rgbCss(borderRgba, borderRgba[3] / 255);
  ctx.stroke();

  if (alphaScale > 0.05 && w > r * 2) {
    ctx.beginPath();
    ctx.moveTo(x + r, y + 2);
    ctx.lineTo(x + w - r, y + 2);
    ctx.strokeStyle = `rgba(255,255,255,${0.13 * alphaScale})`;
    ctx.lineWidth = 2;
    ctx.stroke();
  }
  if (accentBar) {
    const [side, col, a] = accentBar;
    ctx.fillStyle = rgbCss(col, a);
    if (side === 'left') {
      const pad = Math.max(24, r / 2);
      if (h > pad * 2) {
        roundRectPath(ctx, x + 10, y + pad, 10, h - pad * 2, 5);
        ctx.fill();
      }
    } else if (side === 'top') {
      const pad = Math.max(48, r);
      if (w > pad * 2) {
        roundRectPath(ctx, x + pad, y + 8, w - pad * 2, 8, 4);
        ctx.fill();
      }
    }
  }
}

function drawPill(ctx, cx, topY, text, size, bgColor, bgAlpha, brdColor, brdAlpha, txtColor, txtAlpha = 1, padX = 34, padY = 14) {
  ctx.font = fontStr(size, 700);
  const up = String(text || '').toUpperCase();
  const tw = ctx.measureText(up).width;
  const h = size + padY * 2;
  const w = tw + padX * 2;
  roundRectPath(ctx, cx - w / 2, topY, w, h, h / 2);
  ctx.fillStyle = rgbCss(bgColor, bgAlpha);
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = rgbCss(brdColor, brdAlpha);
  ctx.stroke();

  ctx.fillStyle = rgbCss(txtColor, txtAlpha);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(up, cx, topY + h / 2 + 1);
  return topY + h;
}

function drawCenteredLines(ctx, text, topY, size, weight, color, alpha, maxW, lineGap = 18, maxLines = null, shadow = false) {
  ctx.font = fontStr(size, weight);
  const lines = wrapTextPx(ctx, text, maxW, maxLines);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  let y = topY;
  const lh = size * 1.12;
  for (const ln of lines) {
    if (shadow) {
      ctx.fillStyle = `rgba(0,0,0,${0.48 * alpha})`;
      ctx.fillText(ln, WIDTH / 2, y + 4);
    }
    ctx.fillStyle = rgbCss(color, alpha);
    ctx.fillText(ln, WIDTH / 2, y);
    y += lh + lineGap;
  }
  return y;
}

function drawHeaderBlock(ctx, scene, theme, pIn, yTop = 188, titleSize = 56, defaultTitle = '') {
  let y = yTop;
  if (scene.badge) {
    y = drawPill(ctx, WIDTH / 2, y + (1 - pIn) * 18, scene.badge, 26, theme.accent, 0.16, theme.accent, 0.78, theme.accent, pIn, 30, 12);
    y += 28;
  }
  const title = scene.title || defaultTitle;
  if (title) {
    y = drawCenteredLines(ctx, title, y + (1 - pIn) * 24, titleSize, 800, theme.text_primary, pIn, WIDTH - 140, 14, 2, true);
  }
  return y;
}

function drawRing(ctx, cx, cy, r, thickness, pct, accent, accent2) {
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.lineWidth = thickness;
  ctx.strokeStyle = 'rgba(255,255,255,0.12)';
  ctx.stroke();

  const p = clamp01(pct);
  if (p <= 0.004) return;
  const sweep = Math.PI * 2 * p;
  const segs = Math.max(10, Math.round(p * 64));
  ctx.lineCap = 'round';
  for (let i = 0; i < segs; i += 1) {
    const a0 = -Math.PI / 2 + sweep * (i / segs);
    const a1 = -Math.PI / 2 + sweep * ((i + 1) / segs) + 0.01;
    ctx.beginPath();
    ctx.arc(cx, cy, r, a0, a1);
    ctx.strokeStyle = rgbCss(lerpRgb(accent, accent2, i / Math.max(1, segs - 1)), 1);
    ctx.lineWidth = thickness;
    ctx.stroke();
  }
  const endA = -Math.PI / 2 + sweep;
  const ex = cx + r * Math.cos(endA);
  const ey = cy + r * Math.sin(endA);
  ctx.fillStyle = rgbCss(accent2, 0.34);
  ctx.beginPath();
  ctx.arc(ex, ey, thickness * 0.95, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = 'rgba(255,255,255,0.92)';
  ctx.beginPath();
  ctx.arc(ex, ey, thickness * 0.24, 0, Math.PI * 2);
  ctx.fill();
}

// 8 Scene Renderers
function renderHook(ctx, scene, t, _dur, theme) {
  const pIn = easeOutCubic(t / 0.62);
  const pBar = easeOutCubic((t - 0.22) / 0.55);
  const pSub = easeOutCubic((t - 0.32) / 0.62);

  [195, 300, 410].forEach((baseR, idx) => {
    const r = baseR + Math.sin(t * 2.1 + idx * 1.1) * 14;
    ctx.beginPath();
    ctx.arc(WIDTH / 2, 650, r, 0, Math.PI * 2);
    ctx.lineWidth = 3;
    ctx.strokeStyle = rgbCss(idx % 2 === 0 ? theme.accent : theme.accent2, Math.max(0.05, 0.23 - idx * 0.06));
    ctx.stroke();
  });

  const yb = drawPill(ctx, WIDTH / 2, 330 + (1 - pIn) * 28, scene.badge || 'WAJIB TAHU', 28, theme.accent, 0.16, theme.accent, 0.82, theme.accent, pIn);
  const yAfter = drawCenteredLines(ctx, scene.title || '', yb + 52 + (1 - pIn) * 42, 78, 800, theme.text_primary, pIn, WIDTH - 140, 16, 4, true);

  const halfW = 205 * pBar;
  const barY = yAfter + 24;
  if (halfW > 4) {
    roundRectPath(ctx, WIDTH / 2 - halfW, barY, halfW * 2, 10, 5);
    ctx.fillStyle = rgbCss(theme.accent, 0.96 * pBar);
    ctx.fill();
  }

  if (scene.subtitle) {
    ctx.font = fontStr(38, 500);
    const lines = wrapTextPx(ctx, scene.subtitle, WIDTH - 270, 3);
    const subH = lines.length * (38 * 1.18 + 10);
    const cardH = Math.max(168, subH + 78);
    const cardY = Math.min(SAFE_CONTENT_BOTTOM - cardH, barY + 62 + (1 - pSub) * 34);
    drawGlassCard(
      ctx, 90, cardY, WIDTH - 180, cardH, 32,
      [...theme.card_bg.slice(0, 3), theme.card_bg[3] * pSub],
      [...theme.card_border.slice(0, 3), theme.card_border[3] * pSub],
      ['top', theme.accent2, 0.86 * pSub],
    );
    drawCenteredLines(ctx, scene.subtitle, cardY + (cardH - subH) / 2 + 6, 38, 500, theme.text_secondary, pSub, WIDTH - 270, 12, 3, false);
  }
}

function renderStat(ctx, scene, t, dur, theme) {
  const pIn = easeOutCubic(t / 0.58);
  const pCount = easeOutCubic(clamp01((t - 0.14) / Math.min(1.7, Math.max(0.8, dur * 0.45))));
  const pCard = easeOutCubic((t - 0.36) / 0.58);

  drawPill(ctx, WIDTH / 2, 200, scene.badge || 'DATA & FAKTA', 27, theme.accent2, 0.19, theme.accent2, 0.82, theme.accent2, pIn);

  const cx = WIDTH / 2;
  const cy = 600;
  const r = 222;
  drawRing(ctx, cx, cy, r, 28, clamp01(Number(scene.ring_progress ?? 0.78)) * pCount, theme.accent, theme.accent2);

  const val = Number(scene.value ?? 80) * pCount;
  const formatted = Number.isInteger(Number(scene.value)) ? Math.round(val).toString() : val.toFixed(1);
  const numStr = `${scene.prefix || ''}${formatted}${scene.suffix || ''}`;
  const numSize = fitFontSize(ctx, numStr, r * 1.48, 118, 52, 800);
  ctx.font = fontStr(numSize, 800);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  const hasUnit = Boolean(scene.unit_label);
  ctx.fillStyle = `rgba(0,0,0,${0.45 * pIn})`;
  ctx.fillText(numStr, cx, cy - (hasUnit ? 18 : 0) + 4);
  ctx.fillStyle = rgbCss(theme.text_primary, pIn);
  ctx.fillText(numStr, cx, cy - (hasUnit ? 18 : 0));

  if (hasUnit) {
    drawCenteredLines(ctx, scene.unit_label, cy + 54, 31, 600, theme.accent, pIn, 340, 6, 2);
  }

  ctx.font = fontStr(46, 800);
  const tLines = wrapTextPx(ctx, scene.title || '', WIDTH - 230, 2);
  ctx.font = fontStr(33, 400);
  const dLines = wrapTextPx(ctx, scene.description || '', WIDTH - 240, 4);
  const th = tLines.length * 58;
  const dh = dLines.length * 44;
  const cardH = Math.min(400, Math.max(220, th + dh + (dLines.length ? 116 : 86)));
  const cardY = Math.min(SAFE_CONTENT_BOTTOM - cardH, 930 + (1 - pCard) * 38);
  drawGlassCard(
    ctx, 82, cardY, WIDTH - 164, cardH, 34,
    [...theme.card_bg.slice(0, 3), theme.card_bg[3] * pCard],
    [...theme.card_border.slice(0, 3), theme.card_border[3] * pCard],
    ['top', theme.accent, 0.9 * pCard],
  );
  const yt = drawCenteredLines(ctx, scene.title || '', cardY + 48, 46, 800, theme.text_primary, pCard, WIDTH - 230, 10, 2);
  if (dLines.length) {
    drawCenteredLines(ctx, scene.description || '', yt + 12, 33, 400, theme.text_secondary, pCard, WIDTH - 240, 10, 4);
  }
}

function renderBullets(ctx, scene, t, dur, theme) {
  const pHead = easeOutCubic(t / 0.52);
  const yHeadEnd = drawHeaderBlock(ctx, scene, theme, pHead, 188, 56, 'Poin Penting');
  const items = scene.items || [];
  if (!items.length) return;

  const topY = Math.max(410, yHeadEnd + 48);
  const availH = SAFE_CONTENT_BOTTOM - topY;
  const gap = 26;
  const cardH = Math.min(226, Math.max(145, Math.floor((availH - gap * (items.length - 1)) / items.length)));
  const interval = Math.max(0.38, (dur * 0.58) / items.length);

  items.forEach((item, idx) => {
    const itemT = t - (0.22 + idx * interval);
    const pi = easeOutCubic(itemT / 0.48);
    if (pi <= 0.01) return;
    const isRecent = itemT >= 0 && itemT <= interval * 1.05;
    const sx = (1 - pi) * -58;
    const cy0 = topY + idx * (cardH + gap);
    const cx0 = 78 + sx;
    const w = WIDTH - 156;
    const brd = isRecent ? theme.accent : theme.card_border.slice(0, 3);
    const brdA = (isRecent ? 225 : theme.card_border[3]) * pi;
    drawGlassCard(
      ctx, cx0, cy0, w, cardH, 30,
      [...theme.card_bg.slice(0, 3), theme.card_bg[3] * pi],
      [...brd, brdA],
      isRecent ? ['left', theme.accent, 0.92 * pi] : null,
    );

    const bx = cx0 + 86;
    const by = cy0 + cardH / 2;
    const br = 40;
    ctx.fillStyle = rgbCss(theme.accent, 0.2 * pi);
    ctx.beginPath();
    ctx.arc(bx, by, br + 6, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = rgbCss(theme.accent, 0.96 * pi);
    ctx.beginPath();
    ctx.arc(bx, by, br, 0, Math.PI * 2);
    ctx.fill();
    const tag = String(item.tag ?? idx + 1);
    ctx.font = fontStr(fitFontSize(ctx, tag, br * 1.45, 36, 22, 800), 800);
    ctx.fillStyle = rgbCss([10, 14, 26], pi);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(tag, bx, by + 1);

    const tx = cx0 + 154;
    const maxTw = cx0 + w - tx - 38;
    const tSize = fitFontSize(ctx, item.title || '', maxTw, 38, 26, 800);
    ctx.font = fontStr(29, 400);
    const dLines = item.desc ? wrapTextPx(ctx, item.desc, maxTw, 2) : [];
    const blockH = tSize * 1.15 + (dLines.length ? 12 + dLines.length * 38 : 0);
    let ty = cy0 + (cardH - blockH) / 2;

    ctx.font = fontStr(tSize, 800);
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillStyle = rgbCss(theme.text_primary, pi);
    ctx.fillText(item.title || '', tx, ty);
    ty += tSize * 1.15 + 10;

    ctx.font = fontStr(29, 400);
    ctx.fillStyle = rgbCss(theme.text_secondary, 0.93 * pi);
    for (const ln of dLines) {
      ctx.fillText(ln, tx, ty);
      ty += 38;
    }
  });
}

function renderTimeline(ctx, scene, t, dur, theme) {
  const pHead = easeOutCubic(t / 0.52);
  const yHeadEnd = drawHeaderBlock(ctx, scene, theme, pHead, 188, 56, 'Timeline');
  const items = scene.items || [];
  if (!items.length) return;

  const topY = Math.max(410, yHeadEnd + 48);
  const availH = SAFE_CONTENT_BOTTOM - topY;
  const gap = 28;
  const cardH = Math.min(226, Math.max(150, Math.floor((availH - gap * (items.length - 1)) / items.length)));
  const lineX = 152;
  const firstCy = topY + cardH / 2;
  const lastCy = topY + (items.length - 1) * (cardH + gap) + cardH / 2;
  const spineP = clamp01((t - 0.14) / Math.max(0.8, dur * 0.62));

  ctx.lineWidth = 6;
  ctx.strokeStyle = 'rgba(255,255,255,0.16)';
  ctx.beginPath();
  ctx.moveTo(lineX, firstCy);
  ctx.lineTo(lineX, lastCy);
  ctx.stroke();

  ctx.strokeStyle = rgbCss(theme.accent, 1);
  ctx.beginPath();
  ctx.moveTo(lineX, firstCy);
  ctx.lineTo(lineX, lerp(firstCy, lastCy, spineP));
  ctx.stroke();

  const interval = Math.max(0.36, (dur * 0.58) / items.length);
  items.forEach((item, idx) => {
    const itemT = t - (0.2 + idx * interval);
    const pi = easeOutCubic(itemT / 0.48);
    if (pi <= 0.01) return;
    const cy0 = topY + idx * (cardH + gap);
    const iy = cy0 + cardH / 2;
    const rDot = Math.max(0, 20 * easeOutBack(itemT / 0.42));
    if (rDot > 0) {
      ctx.fillStyle = rgbCss(theme.accent, 0.24 * pi);
      ctx.beginPath();
      ctx.arc(lineX, iy, rDot + 10, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = rgbCss(theme.accent, pi);
      ctx.beginPath();
      ctx.arc(lineX, iy, rDot, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = `rgba(255,255,255,${0.92 * pi})`;
      ctx.beginPath();
      ctx.arc(lineX, iy, Math.max(3, rDot / 3), 0, Math.PI * 2);
      ctx.fill();
    }

    const sx = (1 - pi) * 46;
    const cx0 = 216 + sx;
    const w = WIDTH - 294;
    drawGlassCard(
      ctx, cx0, cy0, w, cardH, 28,
      [...theme.card_bg.slice(0, 3), theme.card_bg[3] * pi],
      [...theme.card_border.slice(0, 3), theme.card_border[3] * pi],
    );

    const maxTw = w - 68;
    ctx.font = fontStr(28, 400);
    const dLines = item.desc ? wrapTextPx(ctx, item.desc, maxTw, 2) : [];
    const lSize = fitFontSize(ctx, item.label || '', maxTw, 38, 26, 800);
    const blockH = 38 + lSize * 1.15 + (dLines.length ? 10 + dLines.length * 36 : 0);
    let ty = cy0 + (cardH - blockH) / 2;

    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.font = fontStr(31, 800);
    ctx.fillStyle = rgbCss(theme.accent, pi);
    ctx.fillText(String(item.year || ''), cx0 + 34, ty);
    ty += 40;

    ctx.font = fontStr(lSize, 800);
    ctx.fillStyle = rgbCss(theme.text_primary, pi);
    ctx.fillText(item.label || '', cx0 + 34, ty);
    ty += lSize * 1.15 + 10;

    ctx.font = fontStr(28, 400);
    ctx.fillStyle = rgbCss(theme.text_secondary, 0.93 * pi);
    for (const ln of dLines) {
      ctx.fillText(ln, cx0 + 34, ty);
      ty += 36;
    }
  });
}

function renderCompare(ctx, scene, t, _dur, theme) {
  const pHead = easeOutCubic(t / 0.52);
  const yHeadEnd = drawHeaderBlock(ctx, scene, theme, pHead, 188, 54, 'Perbandingan');
  const left = scene.left || scene.before || {};
  const right = scene.right || scene.after || {};

  const pL = easeOutCubic((t - 0.18) / 0.52);
  const pVs = easeOutBack((t - 0.42) / 0.45);
  const pR = easeOutCubic((t - 0.58) / 0.52);

  const topY = Math.max(410, yHeadEnd + 48);
  const gap = 68;
  const cardH = Math.min(370, Math.max(250, Math.floor((SAFE_CONTENT_BOTTOM - topY - gap) / 2)));

  [
    { data: left, p: pL, acc: theme.accent2, defTag: 'SEBELUM', dir: -1 },
    { data: right, p: pR, acc: theme.accent, defTag: 'SEKARANG', dir: 1 },
  ].forEach(({ data, p, acc, defTag, dir }, idx) => {
    if (p <= 0.01) return;
    const sx = (1 - p) * 64 * dir;
    const cy0 = topY + idx * (cardH + gap);
    const cx0 = 80 + sx;
    const w = WIDTH - 160;
    drawGlassCard(
      ctx, cx0, cy0, w, cardH, 34,
      [...theme.card_bg.slice(0, 3), theme.card_bg[3] * p],
      [...acc, 190 * p],
      ['left', acc, 0.96 * p],
    );
    const tx = cx0 + 50;
    const maxTw = w - 96;
    const tag = String(data.tag || defTag).toUpperCase();
    ctx.font = fontStr(26, 800);
    const tagW = ctx.measureText(tag).width + 34;
    const tagH = 44;

    ctx.font = fontStr(44, 800);
    const tLines = wrapTextPx(ctx, data.title || '', maxTw, 2);
    ctx.font = fontStr(32, 400);
    const dLines = wrapTextPx(ctx, data.desc || '', maxTw, 3);
    const blockH = tagH + 22 + tLines.length * 52 + (dLines.length ? 12 + dLines.length * 42 : 0);
    let ty = cy0 + (cardH - blockH) / 2;

    roundRectPath(ctx, tx, ty, tagW, tagH, 20);
    ctx.fillStyle = rgbCss(acc, 0.19 * p);
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = rgbCss(acc, 0.72 * p);
    ctx.stroke();

    ctx.font = fontStr(26, 800);
    ctx.fillStyle = rgbCss(acc, p);
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(tag, tx + 17, ty + tagH / 2 + 1);
    ty += tagH + 24;

    ctx.textBaseline = 'top';
    ctx.font = fontStr(44, 800);
    ctx.fillStyle = rgbCss(theme.text_primary, p);
    for (const ln of tLines) {
      ctx.fillText(ln, tx, ty);
      ty += 52;
    }
    ty += 10;
    ctx.font = fontStr(32, 400);
    ctx.fillStyle = rgbCss(theme.text_secondary, 0.93 * p);
    for (const ln of dLines) {
      ctx.fillText(ln, tx, ty);
      ty += 42;
    }
  });

  if (pVs > 0.01) {
    const vcx = WIDTH / 2;
    const vcy = topY + cardH + gap / 2;
    const vr = 48 * pVs * (1 + 0.04 * Math.sin(t * 4));
    ctx.fillStyle = rgbCss(theme.accent, 0.24 * clamp01(pVs));
    ctx.beginPath();
    ctx.arc(vcx, vcy, vr + 10, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = rgbCss(theme.bg_top, 1);
    ctx.beginPath();
    ctx.arc(vcx, vcy, vr, 0, Math.PI * 2);
    ctx.fill();
    ctx.lineWidth = 4;
    ctx.strokeStyle = rgbCss(theme.accent, 1);
    ctx.stroke();
    ctx.font = fontStr(Math.max(16, 34 * Math.min(1.1, pVs)), 800);
    ctx.fillStyle = rgbCss(theme.text_primary, clamp01(pVs));
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('VS', vcx, vcy + 1);
  }
}

function renderQuote(ctx, scene, t, _dur, theme) {
  const pIn = easeOutCubic(t / 0.65);
  const pAuth = easeOutCubic((t - 0.45) / 0.55);

  drawPill(ctx, WIDTH / 2, 240, scene.badge || 'KUTIPAN', 28, theme.accent, 0.16, theme.accent, 0.78, theme.accent, pIn);

  ctx.font = fontStr(260, 800);
  ctx.fillStyle = rgbCss(theme.accent, 0.28 * pIn);
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';
  ctx.fillText('“', 88, 300);

  const qText = scene.quote || scene.title || '';
  ctx.font = fontStr(52, 600);
  const qLines = wrapTextPx(ctx, qText, WIDTH - 250, 7);
  const qh = qLines.length * 70;
  const cardH = Math.min(720, Math.max(360, qh + 220));
  const cardY = Math.min(SAFE_CONTENT_BOTTOM - cardH, Math.max(430, 820 - cardH / 2) + (1 - pIn) * 38);

  drawGlassCard(
    ctx, 84, cardY, WIDTH - 168, cardH, 36,
    [...theme.card_bg.slice(0, 3), theme.card_bg[3] * pIn],
    [...theme.card_border.slice(0, 3), theme.card_border[3] * pIn],
    ['left', theme.accent, 0.94 * pIn],
  );
  const yAfter = drawCenteredLines(ctx, qText, cardY + 72, 52, 600, theme.text_primary, pIn, WIDTH - 260, 14, 7);

  if (scene.author || scene.role) {
    const sepY = yAfter + 22;
    ctx.beginPath();
    ctx.moveTo(WIDTH / 2 - 70, sepY);
    ctx.lineTo(WIDTH / 2 + 70, sepY);
    ctx.strokeStyle = rgbCss(theme.accent, 0.86 * pAuth);
    ctx.lineWidth = 4;
    ctx.stroke();
    if (scene.author) {
      drawCenteredLines(ctx, `— ${scene.author}`, sepY + 22, 36, 800, theme.accent, pAuth, WIDTH - 240, 8, 1);
    }
    if (scene.role) {
      drawCenteredLines(ctx, scene.role, sepY + 74, 28, 400, theme.text_secondary, 0.9 * pAuth, WIDTH - 240, 8, 1);
    }
  }
}

function renderMedia(ctx, scene, t, dur, theme, onAsyncLoad) {
  const pHead = easeOutCubic(t / 0.52);
  const yHeadEnd = drawHeaderBlock(ctx, scene, theme, pHead, 188, 52, 'Sorotan Visual');
  const fx0 = 84;
  const fy0 = Math.max(380, yHeadEnd + 42);
  const fw = WIDTH - 168;
  let fh = 650;
  if (fy0 + fh > SAFE_CONTENT_BOTTOM - 170) fh = Math.max(360, SAFE_CONTENT_BOTTOM - 170 - fy0);

  const pImg = easeOutCubic((t - 0.12) / 0.55);
  const src = scene._preview_url || scene.image_url || '';
  const img = src ? getCachedImage(src, onAsyncLoad) : null;

  if (img) {
    ctx.save();
    roundRectPath(ctx, fx0, fy0, fw, fh, 34);
    ctx.clip();
    ctx.globalAlpha = pImg;
    const prog = clamp01(t / Math.max(0.5, dur));
    const zoom = lerp(1.0, 1.12, prog);
    const ratio = fw / fh;
    let cw;
    let ch;
    if (img.width / img.height > ratio) {
      ch = img.height / zoom;
      cw = ch * ratio;
    } else {
      cw = img.width / zoom;
      ch = cw / ratio;
    }
    const sx = (img.width - cw) * lerp(0.38, 0.62, prog);
    const sy = (img.height - ch) * lerp(0.42, 0.58, prog);
    ctx.drawImage(img, sx, sy, cw, ch, fx0, fy0, fw, fh);
    ctx.restore();

    roundRectPath(ctx, fx0, fy0, fw, fh, 34);
    ctx.lineWidth = 3;
    ctx.strokeStyle = rgbCss(theme.accent, 0.75 * pImg);
    ctx.stroke();
  } else {
    drawGlassCard(
      ctx, fx0, fy0, fw, fh, 34,
      [...theme.card_bg.slice(0, 3), theme.card_bg[3] * pImg],
      [...theme.card_border.slice(0, 3), theme.card_border[3] * pImg],
    );
    const cx = fx0 + fw / 2;
    const cy = fy0 + fh / 2 - 20;
    ctx.fillStyle = rgbCss(theme.accent, 0.16);
    ctx.beginPath();
    ctx.arc(cx, cy, 72, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = rgbCss(theme.accent, 0.75);
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.fillStyle = rgbCss(theme.accent, 0.86);
    ctx.beginPath();
    ctx.moveTo(cx - 34, cy + 22);
    ctx.lineTo(cx - 6, cy - 16);
    ctx.lineTo(cx + 12, cy + 8);
    ctx.lineTo(cx + 28, cy - 6);
    ctx.lineTo(cx + 38, cy + 22);
    ctx.closePath();
    ctx.fill();
    drawCenteredLines(
      ctx,
      scene.placeholder_text || 'Unggah gambar atau tempel URL di editor',
      cy + 100, 30, 500, theme.text_secondary, 0.92 * pImg, fw - 120, 10, 2,
    );
  }

  if (scene.caption) {
    ctx.font = fontStr(33, 500);
    const cLines = wrapTextPx(ctx, scene.caption, WIDTH - 230, 3);
    const ch = cLines.length * 44 + 62;
    const cy0 = Math.min(SAFE_CONTENT_BOTTOM - ch, fy0 + fh + 34);
    drawGlassCard(
      ctx, 84, cy0, WIDTH - 168, ch, 28,
      [...theme.card_bg.slice(0, 3), theme.card_bg[3] * pImg],
      [...theme.card_border.slice(0, 3), theme.card_border[3] * pImg],
    );
    drawCenteredLines(ctx, scene.caption, cy0 + 32, 33, 500, theme.text_primary, pImg, WIDTH - 230, 10, 3);
  }
}

function renderCta(ctx, scene, t, _dur, theme) {
  const pIn = easeOutCubic(t / 0.58);
  const pulse = 1 + 0.032 * Math.sin(t * 4.2);

  [210, 320].forEach((baseR, idx) => {
    const r = baseR + Math.sin(t * 2.4 + idx) * 14;
    ctx.beginPath();
    ctx.arc(WIDTH / 2, 680, r, 0, Math.PI * 2);
    ctx.lineWidth = 3;
    ctx.strokeStyle = rgbCss(idx === 0 ? theme.accent : theme.accent2, Math.max(0.06, 0.19 - idx * 0.05));
    ctx.stroke();
  });

  const yb = drawPill(ctx, WIDTH / 2, 310 + (1 - pIn) * 24, scene.badge || 'PENUTUP', 28, theme.accent2, 0.19, theme.accent2, 0.82, theme.accent2, pIn);
  let yAfter = drawCenteredLines(ctx, scene.title || 'Terima Kasih!', yb + 52 + (1 - pIn) * 36, 72, 800, theme.text_primary, pIn, WIDTH - 140, 16, 3, true);
  if (scene.subtitle) {
    yAfter = drawCenteredLines(ctx, scene.subtitle, yAfter + 22, 38, 500, theme.text_secondary, pIn, WIDTH - 180, 12, 3);
  }

  const ctaText = String(scene.button_text || 'FOLLOW UNTUK INFO BERIKUTNYA').toUpperCase();
  const btnSize = fitFontSize(ctx, ctaText, WIDTH - 250, 34, 24, 800);
  ctx.font = fontStr(btnSize, 800);
  const bw = Math.min(WIDTH - 140, (ctx.measureText(ctaText).width + 104) * pulse);
  const bh = 100 * pulse;
  const btnCy = Math.min(1210, Math.max(yAfter + 108, 1080));
  const bx0 = WIDTH / 2 - bw / 2;
  const by0 = btnCy - bh / 2;

  roundRectPath(ctx, bx0 - 10, by0 - 8, bw + 20, bh + 16, bh / 2 + 8);
  ctx.fillStyle = rgbCss(theme.accent, 0.24 * pIn);
  ctx.fill();
  roundRectPath(ctx, bx0, by0, bw, bh, bh / 2);
  ctx.fillStyle = rgbCss(theme.accent, 0.98 * pIn);
  ctx.fill();

  ctx.fillStyle = rgbCss([10, 14, 28], pIn);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(ctaText, WIDTH / 2, btnCy + 1);

  if (scene.handle) {
    drawCenteredLines(ctx, scene.handle, by0 + bh + 34, 30, 600, theme.text_secondary, 0.86 * pIn, WIDTH - 200, 8, 1);
  }
}

const RENDERERS = {
  hook: renderHook,
  stat: renderStat,
  bullets: renderBullets,
  timeline: renderTimeline,
  compare: renderCompare,
  quote: renderQuote,
  media: renderMedia,
  cta: renderCta,
};

function drawChrome(ctx, sceneIdx, prog, totalScenes, seriesTag, theme, tGlobal, watermark) {
  const barY = 60;
  const barH = 9;
  const x0 = 72;
  const gap = 12;
  const n = Math.max(1, totalScenes);
  const segW = (WIDTH - 144 - gap * (n - 1)) / n;

  for (let i = 0; i < n; i += 1) {
    const sx = x0 + i * (segW + gap);
    roundRectPath(ctx, sx, barY, segW, barH, 5);
    ctx.fillStyle = 'rgba(255,255,255,0.16)';
    ctx.fill();
    if (i < sceneIdx) {
      roundRectPath(ctx, sx, barY, segW, barH, 5);
      ctx.fillStyle = rgbCss(theme.accent, 0.96);
      ctx.fill();
    } else if (i === sceneIdx) {
      const fx = segW * clamp01(prog);
      if (fx > 4) {
        roundRectPath(ctx, sx, barY, fx, barH, 5);
        ctx.fillStyle = rgbCss(theme.accent, 1);
        ctx.fill();
      }
    }
  }

  if (seriesTag) {
    ctx.font = fontStr(26, 700);
    ctx.fillStyle = rgbCss(theme.text_secondary, 0.85);
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillText(String(seriesTag).toUpperCase(), 74, 92);
  }

  // 7-bar audio equalizer
  const eqX = WIDTH - 72 - 7 * 12 + 4;
  const eqCy = 107;
  const lv = 0.52 + 0.25 * Math.sin(tGlobal * 3.1);
  for (let bi = 0; bi < 7; bi += 1) {
    const wave = 0.55 + 0.45 * Math.abs(Math.sin(tGlobal * 7.5 + bi * 1.15));
    const bh = 6 + 26 * lv * wave;
    roundRectPath(ctx, eqX + bi * 12, eqCy - bh / 2, 6, bh, 3);
    ctx.fillStyle = rgbCss(bi % 2 === 0 ? theme.accent : theme.accent2, 0.82);
    ctx.fill();
  }

  if (watermark) {
    ctx.font = fontStr(24, 600);
    ctx.fillStyle = rgbCss(theme.text_secondary, 0.5);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    ctx.fillText(watermark, WIDTH / 2, 1598);
  }
}

function drawSubtitle(ctx, tLocal, chunks, theme, style = 'karaoke_box') {
  if (!chunks.length) return;
  const active = chunks.find((c) => tLocal >= c.display_start && tLocal <= c.display_end) || chunks[0];
  const fSize = style === 'pop_outline' ? 48 : 44;
  ctx.font = fontStr(fSize, 800);
  const spaceW = ctx.measureText(' ').width;
  const gapW = style === 'karaoke_box' ? spaceW + 10 : spaceW;
  const maxW = WIDTH - 150;

  const lines = [];
  let cur = [];
  let curW = 0;
  for (const wo of active.words) {
    const ww = ctx.measureText(wo.word).width;
    if (cur.length && curW + gapW + ww > maxW) {
      lines.push(cur);
      cur = [wo];
      curW = ww;
    } else {
      curW += (cur.length ? gapW : 0) + ww;
      cur.push(wo);
    }
  }
  if (cur.length) lines.push(cur);

  const pIn = easeOutCubic((tLocal - active.display_start) / 0.14);
  const lineH = style === 'pop_outline' ? 68 : 64;
  const yCenter = 1492 + (1 - pIn) * 14;
  const totalH = lines.length * lineH;

  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';

  if (style === 'karaoke_box') {
    let maxLw = 0;
    for (const ln of lines) {
      const lw = ln.reduce((s, w) => s + ctx.measureText(w.word).width, 0) + gapW * Math.max(0, ln.length - 1);
      maxLw = Math.max(maxLw, lw);
    }
    const bx0 = Math.max(56, (WIDTH - maxLw) / 2 - 42);
    const bx1 = Math.min(WIDTH - 56, (WIDTH + maxLw) / 2 + 42);
    const boxH = totalH + 44;
    const by0 = yCenter - boxH / 2;
    drawGlassCard(
      ctx, bx0, by0, bx1 - bx0, boxH, 30,
      [...theme.sub_bg.slice(0, 3), theme.sub_bg[3] * pIn],
      [...theme.accent, 125 * pIn],
    );

    let y = by0 + 22 + lineH / 2;
    for (const ln of lines) {
      const lw = ln.reduce((s, w) => s + ctx.measureText(w.word).width, 0) + gapW * Math.max(0, ln.length - 1);
      let x = (WIDTH - lw) / 2;
      for (const wo of ln) {
        const ww = ctx.measureText(wo.word).width;
        const on = tLocal >= wo.start - 0.04 && tLocal <= wo.end + 0.07;
        if (on) {
          roundRectPath(ctx, x - 7, y - lineH / 2 + 6, ww + 14, lineH - 12, 14);
          ctx.fillStyle = rgbCss(theme.sub_highlight, 0.24 * pIn);
          ctx.fill();
          ctx.fillStyle = rgbCss(theme.sub_highlight, pIn);
          ctx.fillText(wo.word, x, y - 2);
        } else {
          ctx.fillStyle = rgbCss(theme.text_primary, 0.96 * pIn);
          ctx.fillText(wo.word, x, y);
        }
        x += ww + gapW;
      }
      y += lineH;
    }
  } else {
    let y = yCenter - totalH / 2 + lineH / 2;
    for (const ln of lines) {
      const lw = ln.reduce((s, w) => s + ctx.measureText(w.word).width, 0) + spaceW * Math.max(0, ln.length - 1);
      let x = (WIDTH - lw) / 2;
      for (const wo of ln) {
        const ww = ctx.measureText(wo.word).width;
        const on = tLocal >= wo.start - 0.04 && tLocal <= wo.end + 0.07;
        const dy = on ? -5 : 0;
        ctx.lineJoin = 'round';
        ctx.lineWidth = 12;
        ctx.strokeStyle = `rgba(10,12,20,${0.92 * pIn})`;
        ctx.strokeText(wo.word, x, y + dy);
        ctx.fillStyle = rgbCss(on ? theme.sub_highlight : theme.text_primary, pIn);
        ctx.fillText(wo.word, x, y + dy);
        x += ww + spaceW;
      }
      y += lineH;
    }
  }
}

function drawSafeZone(ctx) {
  // Exact TikTok/Reels/Shorts safe-zone coordinates from Colab Cell 2
  ctx.fillStyle = 'rgba(239,68,68,0.16)';
  ctx.fillRect(0, 0, WIDTH, 145);
  ctx.strokeStyle = 'rgba(239,68,68,0.55)';
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, WIDTH - 2, 143);

  ctx.fillStyle = 'rgba(245,158,11,0.18)';
  ctx.fillRect(WIDTH - 160, 820, 160, 840);
  ctx.strokeStyle = 'rgba(245,158,11,0.6)';
  ctx.strokeRect(WIDTH - 159, 821, 158, 838);

  ctx.fillStyle = 'rgba(239,68,68,0.18)';
  ctx.fillRect(0, 1640, WIDTH, HEIGHT - 1640);
  ctx.strokeStyle = 'rgba(239,68,68,0.6)';
  ctx.strokeRect(1, 1641, WIDTH - 2, HEIGHT - 1642);

  ctx.font = fontStr(24, 700);
  ctx.fillStyle = 'rgba(254,202,202,0.92)';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';
  ctx.fillText('UI ATAS (HINDARI TEKS)', 24, 18);

  ctx.fillStyle = 'rgba(254,243,199,0.94)';
  ctx.textAlign = 'center';
  ctx.fillText('TOMBOL', WIDTH - 80, 854);
  ctx.fillText('KANAN', WIDTH - 80, 886);

  ctx.fillStyle = 'rgba(254,202,202,0.92)';
  ctx.fillText('AREA CAPTION & AUDIO TIKTOK / REELS / SHORTS', WIDTH / 2, 1666);
}

export function renderFrameToCanvas(canvas, project, sceneIdx, opts = {}) {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const scenes = project?.scenes || [];
  const scene = scenes[sceneIdx] || scenes[0];
  if (!scene) return;

  const themeName = THEMES[project.theme] ? project.theme : 'cyber_ai';
  const theme = THEMES[themeName];
  const dur = Number(opts.sceneDur || 5.8);
  const tLocal = Number(opts.tLocal ?? dur * 0.65);
  const globalT = Number(opts.globalT ?? sceneIdx * 2 + tLocal);
  const showSafeZone = Boolean(opts.showSafeZone);
  const showSubtitle = opts.showSubtitle !== false;

  ctx.save();
  ctx.clearRect(0, 0, WIDTH, HEIGHT);
  ctx.drawImage(getBaseBackground(themeName), 0, 0);
  drawAmbientOrbs(ctx, globalT, 100 + sceneIdx, theme);
  drawParticles(ctx, globalT, 100 + sceneIdx, theme);

  const renderer = RENDERERS[scene.type] || renderHook;
  renderer(ctx, scene, tLocal, dur, theme, opts.onAsyncLoad);

  drawChrome(
    ctx,
    sceneIdx,
    tLocal / Math.max(0.01, dur),
    scenes.length,
    project.series_tag || '',
    theme,
    globalT,
    project.watermark || '',
  );

  if (showSubtitle) {
    const narr = String(scene.narration || '').trim();
    if (narr) {
      const words = estimateWordTimings(narr, 0.08, Math.max(1.2, dur - 0.6));
      const chunks = buildCaptionChunks(words);
      drawSubtitle(ctx, tLocal, chunks, theme, project.subtitle_style || 'karaoke_box');
    }
  }

  if (showSafeZone) {
    drawSafeZone(ctx);
  }
  ctx.restore();
}

export function renderSceneThumbnailDataUrl(project, sceneIdx, thumbW = 270, thumbH = 480, showSafeZone = false) {
  const full = document.createElement('canvas');
  full.width = WIDTH;
  full.height = HEIGHT;
  renderFrameToCanvas(full, project, sceneIdx, {
    tLocal: 3.8,
    sceneDur: 6.0,
    globalT: sceneIdx * 2 + 1.5,
    showSafeZone,
    showSubtitle: true,
  });
  const sm = document.createElement('canvas');
  sm.width = thumbW;
  sm.height = thumbH;
  const sctx = sm.getContext('2d');
  sctx.drawImage(full, 0, 0, thumbW, thumbH);
  return sm.toDataURL('image/png');
}
