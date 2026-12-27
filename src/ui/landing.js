import {
  COLAB_NOTEBOOK_URL,
  GITHUB_REPO_URL,
  HEIGHT,
  PRESETS,
  SCENE_TYPES,
  THEMES,
  WIDTH,
  rgbCss,
} from '../data/presets.js';
import { onFontsReady, renderFrameToCanvas } from '../engine/canvasRenderer.js';
import { estimateSceneDuration, estimateTotalDuration, mutateProject } from '../state/store.js';
import { esc, svgExternal, svgLogo } from './icons.js';

export function mountLanding(root, { onOpenStudio, onOpenColab }) {
  const demoProject = PRESETS.ai_terkini;
  let activeDemoIdx = 0;

  const tplHtml = SCENE_TYPES.map(
    (t, i) => `
      <div class="lp-tpl-cell">
        <div class="lp-tpl-num">${String(i + 1).padStart(2, '0')}</div>
        <div>
          <div class="lp-tpl-name">${esc(t.label)}</div>
          <div class="lp-tpl-desc">${esc(t.desc)}</div>
        </div>
      </div>
    `,
  ).join('');

  const themeCardsHtml = Object.entries(THEMES)
    .map(
      ([key, th]) => `
        <button type="button" class="lp-theme-card" data-pick-theme="${key}" title="Buka studio dengan tema ${esc(th.label)}">
          <div class="lp-theme-poster" style="background:linear-gradient(180deg, ${rgbCss(th.bg_top)}, ${rgbCss(th.bg_bottom)})">
            <span class="lp-theme-bar" style="background:${rgbCss(th.accent)}"></span>
            <div class="lp-theme-sample">
              <span>${esc(th.sample)}</span>
              <span style="width:28px;height:2px;border-radius:2px;background:${rgbCss(th.accent)}"></span>
            </div>
            <span class="lp-theme-sub">subtitle karaoke</span>
          </div>
          <span class="lp-theme-name">${esc(key)}</span>
          <span class="lp-theme-bgm">BGM: ${esc(th.default_bgm)}</span>
        </button>
      `,
    )
    .join('');

  const demoRowsHtml = demoProject.scenes
    .map(
      (sc, i) => `
        <button type="button" class="lp-sc-row${i === 0 ? ' is-active' : ''}" data-demo-scene="${i}">
          <div class="lp-sc-row-in">
            <div class="lp-sc-row-top">
              <span><strong class="mono">${String(i + 1).padStart(2, '0')}</strong> ${esc(SCENE_TYPES.find((t) => t.type === sc.type)?.label || sc.type)}</span>
              <span class="mono">${estimateSceneDuration(sc, demoProject)}d</span>
            </div>
            <div class="lp-sc-row-title">${esc(sc.title || sc.quote || sc.badge || 'Scene')}</div>
          </div>
        </button>
      `,
    )
    .join('');

  root.innerHTML = `
    <header class="lp-nav">
      <div class="lp-nav-inner">
        <a href="#top" class="lp-brand">${svgLogo(22)}<span>Hana</span></a>
        <nav class="lp-links" aria-label="Navigasi utama">
          <a href="#fitur">Fitur</a>
          <a href="#template">Template</a>
          <a href="#cara-kerja">Cara Kerja</a>
          <a href="#colab">Colab</a>
        </nav>
        <div class="lp-nav-actions">
          <a href="${GITHUB_REPO_URL}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost">GitHub ${svgExternal(9)}</a>
          <button type="button" class="btn btn-primary" data-action="open-studio">Buka Studio</button>
        </div>
      </div>
    </header>

    <main id="top">
      <section class="lp-hero" id="fitur">
        <div class="lp-hero-copy">
          <div class="lp-eyebrow">Studio Animasi 9:16 &nbsp;·&nbsp; Google Colab GPU</div>
          <h1 class="lp-h1">Buat video vertikal<br />dengan tenang dan presisi.</h1>
          <p class="lp-lead">
            Rakit scene motion graphics 9:16 langsung di browser, lalu render 1080p dengan narasi AI dan GPU Google Colab milikmu sendiri.
          </p>
          <div class="lp-cta-row">
            <button type="button" class="btn btn-primary btn-lg" data-action="open-studio">Buka Studio</button>
            <button type="button" class="btn btn-secondary btn-lg" data-action="open-colab">Hubungkan Colab ${svgExternal(10)}</button>
          </div>
          <div class="lp-spec-strip">1080×1920 30fps &nbsp;·&nbsp; 8 Template Modular &nbsp;·&nbsp; Narasi edge-tts &nbsp;·&nbsp; Google Colab L4 / T4 GPU</div>
        </div>

        <div class="lp-showcase" aria-label="Preview interaktif studio">
          <div class="lp-sc-topbar">
            <div class="lp-sc-brand">
              ${svgLogo(18)}
              <strong>Hana</strong>
              <span style="color:var(--ink-muted)">/</span>
              <span>AI Sekarang</span>
            </div>
            <div class="lp-sc-meta">${demoProject.scenes.length} scene &nbsp;·&nbsp; ${estimateTotalDuration(demoProject)}d</div>
            <div class="lp-sc-right">
              <span class="status-dot-label"><span class="status-dot is-live"></span>Colab L4</span>
              <button type="button" class="btn btn-primary btn-sm" data-action="open-studio">Render</button>
            </div>
          </div>
          <div class="lp-sc-body">
            <div class="lp-sc-scenes">
              <div class="lp-sc-scenes-hdr">Scene <span>${demoProject.scenes.length}</span></div>
              ${demoRowsHtml}
            </div>
            <div class="lp-sc-stage">
              <div class="lp-sc-canvas-wrap">
                <canvas id="lp-demo-canvas" width="${WIDTH}" height="${HEIGHT}"></canvas>
              </div>
              <div class="lp-sc-hint">Klik daftar scene di kiri untuk mencoba preview 9:16</div>
            </div>
            <div class="lp-sc-inspector" id="lp-demo-inspector"></div>
          </div>
        </div>
      </section>

      <section class="lp-section" id="template">
        <div class="lp-container lp-split">
          <div>
            <div class="lp-kicker">Template</div>
            <h2 class="lp-h2">Delapan struktur scene siap pakai.</h2>
            <p class="lp-desc">
              Setiap layout dihitung berbasis piksel untuk rasio 9:16 TikTok, Reels, dan Shorts agar teks selalu proporsional dan aman dari tombol UI.
            </p>
          </div>
          <div class="lp-tpl-grid">${tplHtml}</div>
        </div>
      </section>

      <section class="lp-section" id="cara-kerja">
        <div class="lp-container">
          <div class="lp-kicker">Alur Kerja</div>
          <h2 class="lp-h2">Edit instan di browser. Render cepat di Colab.</h2>
          <div class="lp-steps">
            <div class="lp-step">
              <span class="lp-tpl-num">01</span>
              <h3>Susun &amp; preview instan</h3>
              <p>Edit teks, urutkan scene, ganti tema, dan cek safe-zone 9:16 langsung di browser tanpa menunggu server.</p>
            </div>
            <div class="lp-step">
              <span class="lp-tpl-num">02</span>
              <h3>Hubungkan Colab GPU</h3>
              <p>Jalankan satu sel bridge di notebook Colab milikmu untuk membuka Cloudflare Tunnel HTTPS gratis tanpa akun.</p>
            </div>
            <div class="lp-step">
              <span class="lp-tpl-num">03</span>
              <h3>Export MP4, SRT &amp; Cover</h3>
              <p>Render 1080×1920 30fps dengan h264_nvenc, narasi edge-tts, BGM auto-ducking, dan subtitle karaoke sinkron.</p>
            </div>
          </div>
          <div class="lp-arch" id="colab">
            <strong>Browser Studio</strong>
            <span class="lp-arch-arrow">→</span>
            <span>Cloudflare Tunnel (HTTPS)</span>
            <span class="lp-arch-arrow">→</span>
            <span style="display:inline-flex;align-items:center;gap:8px;color:var(--ink)"><span class="status-dot is-live"></span>Colab L4 · h264_nvenc</span>
            <span class="lp-arch-arrow">→</span>
            <strong>MP4 · .SRT · PNG</strong>
          </div>
        </div>
      </section>

      <section class="lp-section">
        <div class="lp-container lp-split">
          <div>
            <div class="lp-kicker">Tema &amp; Audio</div>
            <h2 class="lp-h2">Lima palet video, satu audio studio.</h2>
            <p class="lp-desc">
              Dilengkapi musik latar prosedural bebas hak cipta dengan auto-ducking saat narator bicara, efek whoosh &amp; pop, atau unggah MP3/WAV kustom.
            </p>
            <div class="lp-spec-strip" style="margin-top:16px">edge-tts &nbsp;·&nbsp; ArdiNeural / GadisNeural &nbsp;·&nbsp; Auto-ducking</div>
          </div>
          <div class="lp-gallery">${themeCardsHtml}</div>
        </div>
      </section>

      <section class="lp-section">
        <div class="lp-closing">
          <h2>Mulai buat video pertamamu.</h2>
          <p>Tanpa akun, tanpa langganan. Proyek tersimpan di browser dan dirender langsung di Colab pribadimu.</p>
          <div class="lp-cta-row">
            <button type="button" class="btn btn-primary btn-lg" data-action="open-studio">Buka Studio</button>
            <a href="${COLAB_NOTEBOOK_URL}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-lg">Buka Notebook Colab ${svgExternal(10)}</a>
          </div>
        </div>
      </section>
    </main>

    <footer class="lp-footer">
      <div class="lp-footer-inner">
        <div class="lp-brand">${svgLogo(18)}<span style="font-size:12.5px;font-weight:600;color:var(--ink-sec)">Hana Video Clipper</span></div>
        <div class="lp-footer-mid">Atnan49/Hana-Video-Cliper &nbsp;·&nbsp; Google Colab GPU Engine</div>
        <div class="lp-footer-links">
          <button type="button" data-action="open-studio">Studio</button>
          <a href="${COLAB_NOTEBOOK_URL}" target="_blank" rel="noopener noreferrer">Colab</a>
          <a href="${GITHUB_REPO_URL}" target="_blank" rel="noopener noreferrer">GitHub</a>
        </div>
      </div>
    </footer>
  `;

  const demoCanvas = root.querySelector('#lp-demo-canvas');
  const demoInspector = root.querySelector('#lp-demo-inspector');

  function drawDemo() {
    const sc = demoProject.scenes[activeDemoIdx];
    const dur = estimateSceneDuration(sc, demoProject);
    renderFrameToCanvas(demoCanvas, demoProject, activeDemoIdx, {
      tLocal: Math.min(3.0, dur * 0.65),
      sceneDur: dur,
      showSafeZone: false,
      showSubtitle: true,
    });
    const label = SCENE_TYPES.find((t) => t.type === sc.type)?.label || sc.type;
    demoInspector.innerHTML = `
      <div class="lp-sc-tab">
        <span class="is-on">Scene</span>
        <span>Gaya &amp; Audio</span>
      </div>
      <div class="field">
        <span class="field-label">Template</span>
        <div class="lp-sc-readonly">${esc(label)}</div>
      </div>
      <div class="field">
        <span class="field-label">Badge</span>
        <div class="lp-sc-readonly">${esc(sc.badge || '—')}</div>
      </div>
      <div class="field">
        <span class="field-label">Judul</span>
        <div class="lp-sc-readonly">${esc(sc.title || sc.quote || '—')}</div>
      </div>
      <div class="field">
        <div class="field-head">
          <span class="field-label">Narasi</span>
          <span class="field-meta">${esc(estimateSceneDuration(sc, demoProject))}d</span>
        </div>
        <div class="lp-sc-readonly">${esc(sc.narration || '—')}</div>
      </div>
    `;
  }

  drawDemo();
  onFontsReady(drawDemo);

  root.addEventListener('click', (e) => {
    const row = e.target.closest('[data-demo-scene]');
    if (row) {
      activeDemoIdx = Number(row.dataset.demoScene);
      root.querySelectorAll('[data-demo-scene]').forEach((b, i) => {
        b.classList.toggle('is-active', i === activeDemoIdx);
      });
      drawDemo();
      return;
    }

    const themeBtn = e.target.closest('[data-pick-theme]');
    if (themeBtn) {
      const thKey = themeBtn.dataset.pickTheme;
      mutateProject((p) => {
        p.theme = thKey;
      }, { recordHistory: false, reason: 'project' });
      onOpenStudio();
      return;
    }

    const act = e.target.closest('[data-action]')?.dataset.action;
    if (act === 'open-studio') onOpenStudio();
    if (act === 'open-colab') onOpenColab();
  });
}
