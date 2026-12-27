import { COLAB_NOTEBOOK_URL, GITHUB_REPO_URL, LANDING_DEMO_CLIPS } from '../data/config.js';
import { esc, svgExternal, svgLink, svgLogo, svgSparkle, svgUpload } from './icons.js';

export function mountLanding(root, { onOpenStudio, onOpenColab }) {
  let activeIdx = 0;

  const features = [
    {
      num: '01',
      title: 'Download Cepat & Cache',
      desc: 'Prioritas baca caption & audio ringan dulu, lalu unduh hanya potongan klip terpilih (hemat kuota & waktu, dukung cookies.txt).',
    },
    {
      num: '02',
      title: 'Skor Viral Multi-Sinyal',
      desc: 'Gabungan grafik Most Replayed YouTube, energi audio FFT 2–4 kHz, penjaga batas kalimat, Focus Prompt, serta opsional Gemini API.',
    },
    {
      num: '03',
      title: 'YuNet Track & Dual Split',
      desc: 'Model YuNet ONNX melacak wajah pembicara utama atau otomatis membagi layar atas–bawah 9:16 untuk podcast dua orang.',
    },
    {
      num: '04',
      title: 'Subtitle Karaoke & NVENC',
      desc: 'Tiga gaya caption tajam (Karaoke Box, Pop Bold, Minimal) dengan judul hook zona aman dan encoding h264_nvenc cepat.',
    },
  ];

  const rowsHtml = LANDING_DEMO_CLIPS.map(
    (c, i) => `
      <button type="button" class="lp-sc-row${i === 0 ? ' is-active' : ''}" data-demo-clip="${i}">
        <div class="lp-sc-row-in">
          <div class="lp-sc-row-top">
            <span><strong class="mono">#${c.rank}</strong> &nbsp;Skor ${c.score}</span>
            <span class="mono">${esc(c.duration)}</span>
          </div>
          <div class="lp-sc-row-title">${esc(c.title)}</div>
        </div>
      </button>
    `,
  ).join('');

  root.innerHTML = `
    <header class="lp-nav">
      <div class="lp-nav-inner">
        <a href="#top" class="lp-brand">${svgLogo(22)}<span>Hana</span></a>
        <nav class="lp-links" aria-label="Navigasi utama">
          <a href="#fitur">Fitur</a>
          <a href="#cara-kerja">Cara Kerja</a>
          <a href="#colab">Colab L4</a>
        </nav>
        <div class="lp-nav-actions">
          <a href="${GITHUB_REPO_URL}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost">GitHub ${svgExternal(9)}</a>
          <button type="button" class="btn btn-primary" data-action="open-studio">Buka Studio</button>
        </div>
      </div>
    </header>

    <main id="top">
      <section class="lp-hero">
        <div class="lp-hero-copy">
          <div class="lp-eyebrow">AI Video Clipper &nbsp;·&nbsp; Google Colab L4 GPU</div>
          <h1 class="lp-h1">Ubah video panjang<br />jadi klip pendek siap viral.</h1>
          <p class="lp-lead">
            Unggah file atau tempel link YouTube. AI memotong momen paling menarik, melacak wajah ke rasio 9:16, dan menempelkan subtitle karaoke otomatis.
          </p>

          <form class="lp-quick-form" id="lp-quick-form">
            <span class="lp-quick-icon" aria-hidden="true">${svgLink(14)}</span>
            <input
              type="url"
              class="lp-quick-input"
              id="lp-quick-url"
              placeholder="Tempel link YouTube, TikTok, atau URL video MP4..."
              aria-label="Link video sumber"
            />
            <button type="submit" class="btn btn-primary">Mulai Klip</button>
          </form>

          <div class="lp-cta-row">
            <button type="button" class="btn btn-secondary" data-action="open-upload">${svgUpload(14)} Unggah File Video</button>
            <button type="button" class="btn btn-ghost" data-action="open-colab">Hubungkan Colab ${svgExternal(10)}</button>
          </div>
          <div class="lp-spec-strip">Caption/Audio First &nbsp;·&nbsp; Heatmap + FFT 2–4 kHz &nbsp;·&nbsp; YuNet Dual Split &nbsp;·&nbsp; 1080p / 4K MP4</div>
        </div>

        <div class="lp-showcase" aria-label="Ilustrasi hasil klip pendek">
          <div class="lp-sc-topbar">
            <div class="lp-sc-brand">
              ${svgLogo(18)}
              <strong>Hana</strong>
              <span style="color:var(--ink-muted)">/</span>
              <span>Contoh Output Klip</span>
            </div>
            <div class="lp-sc-meta">3 klip ditemukan &nbsp;·&nbsp; contoh preview</div>
            <div class="lp-sc-right">
              <span class="status-dot-label"><span class="status-dot is-live"></span>Colab L4</span>
              <button type="button" class="btn btn-primary btn-sm" data-action="open-studio">Buka Studio</button>
            </div>
          </div>
          <div class="lp-sc-body">
            <div class="lp-sc-scenes">
              <div class="lp-sc-scenes-hdr">Klip Viral <span>3</span></div>
              ${rowsHtml}
            </div>
            <div class="lp-sc-stage">
              <div class="lp-clip-mock" id="lp-demo-mock"></div>
              <div class="lp-sc-hint">Ilustrasi hasil — klik klip di kiri untuk melihat contoh framing &amp; alasan skor</div>
            </div>
            <div class="lp-sc-inspector" id="lp-demo-inspector"></div>
          </div>
        </div>
      </section>

      <section class="lp-section" id="fitur">
        <div class="lp-container lp-split">
          <div>
            <div class="lp-kicker">Fitur Utama</div>
            <h2 class="lp-h2">Semua proses berat berjalan di GPU L4 milikmu.</h2>
            <p class="lp-desc">
              Tanpa langganan SaaS dan tanpa batas durasi harian. Video dipotong, dilacak wajahnya, dan dirender langsung di Google Colab pribadimu.
            </p>
          </div>
          <div class="lp-tpl-grid lp-tpl-grid-2x2">
            ${features
              .map(
                (f) => `
                <div class="lp-tpl-cell">
                  <div class="lp-tpl-num">${f.num}</div>
                  <div>
                    <div class="lp-tpl-name">${esc(f.title)}</div>
                    <div class="lp-tpl-desc">${esc(f.desc)}</div>
                  </div>
                </div>
              `,
              )
              .join('')}
          </div>
        </div>
      </section>

      <section class="lp-section" id="cara-kerja">
        <div class="lp-container">
          <div class="lp-kicker">Alur Kerja</div>
          <h2 class="lp-h2">Tiga langkah dari video panjang ke Shorts siap unggah.</h2>
          <div class="lp-steps">
            <div class="lp-step">
              <span class="lp-tpl-num">01</span>
              <h3>Upload atau tempel link</h3>
              <p>Buka Studio lalu masukkan file MP4/MOV/MKV atau link video YouTube. Atur jumlah klip, durasi, dan gaya caption.</p>
            </div>
            <div class="lp-step">
              <span class="lp-tpl-num">02</span>
              <h3>AI memotong cepat di Colab L4</h3>
              <p>Caption &amp; audio ringan dianalisis dulu dengan heatmap + FFT 2–4 kHz, lalu hanya klip terbaik yang diunduh &amp; ditata 9:16.</p>
            </div>
            <div class="lp-step">
              <span class="lp-tpl-num">03</span>
              <h3>Review &amp; download MP4</h3>
              <p>Tinjau klip berdasarkan skor viral, ganti ke Dual Split / Face-Track / Blur Fit jika perlu, lalu unduh MP4 1080p dan .SRT.</p>
            </div>
          </div>
          <div class="lp-arch" id="colab">
            <strong>Upload / Link</strong>
            <span class="lp-arch-arrow">→</span>
            <span>Caption + Audio First</span>
            <span class="lp-arch-arrow">→</span>
            <span style="display:inline-flex;align-items:center;gap:8px;color:var(--ink)"><span class="status-dot is-live"></span>Colab L4 · YuNet &amp; NVENC</span>
            <span class="lp-arch-arrow">→</span>
            <strong>Klip 9:16 · .SRT</strong>
          </div>
        </div>
      </section>

      <section class="lp-section">
        <div class="lp-closing">
          <h2>Mulai potong video pertamamu.</h2>
          <p>Gratis di sisi web, langsung terhubung ke Google Colab L4 pribadimu dengan satu Magic Link.</p>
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
        <div class="lp-footer-mid">Atnan49/Hana-Video-Cliper &nbsp;·&nbsp; AI Video Clipper on Colab L4</div>
        <div class="lp-footer-links">
          <button type="button" data-action="open-studio">Studio</button>
          <a href="${COLAB_NOTEBOOK_URL}" target="_blank" rel="noopener noreferrer">Colab</a>
          <a href="${GITHUB_REPO_URL}" target="_blank" rel="noopener noreferrer">GitHub</a>
        </div>
      </div>
    </footer>
  `;

  const mockEl = root.querySelector('#lp-demo-mock');
  const inspEl = root.querySelector('#lp-demo-inspector');

  function renderDemo() {
    const c = LANDING_DEMO_CLIPS[activeIdx];
    const isBlur = c.framing === 'blur_fit';
    const isSplit = c.framing === 'dual_split';
    const captionHtml = c.captionWords
      .map((w, i) => (i === c.activeWordIdx ? `<span class="lp-mock-word is-on">${esc(w)}</span>` : `<span class="lp-mock-word">${esc(w)}</span>`))
      .join(' ');

    const bodyHtml = isBlur
      ? `<div class="lp-mock-wide-box"><span>16:9 utuh + latar blur</span></div>`
      : isSplit
        ? `<div class="lp-mock-split" aria-hidden="true">
            <div class="lp-mock-pane"><div class="lp-mock-pane-head"></div><div class="lp-mock-pane-body"></div></div>
            <div class="lp-mock-pane"><div class="lp-mock-pane-head"></div><div class="lp-mock-pane-body"></div></div>
          </div>`
        : `<div class="lp-mock-person" aria-hidden="true">
            <div class="lp-mock-head"></div>
            <div class="lp-mock-shoulders"></div>
            <span class="lp-mock-track-box"></span>
          </div>`;

    mockEl.innerHTML = `
      <div class="lp-mock-screen ${isBlur ? 'is-blur' : isSplit ? 'is-split' : 'is-track'}">
        <div class="lp-mock-hook">${esc(c.title)}</div>
        ${bodyHtml}
        <div class="lp-mock-caption">${captionHtml}</div>
      </div>
    `;

    inspEl.innerHTML = `
      <div class="lp-sc-tab">
        <span class="is-on">Detail Klip</span>
        <span>Framing</span>
      </div>
      <div class="lp-mock-score-row">
        <span class="clip-score-pill">${svgSparkle(11)} Skor ${c.score}</span>
        <span class="mono" style="font-size:11px;color:var(--ink-muted)">${esc(c.range)}</span>
      </div>
      <div class="field">
        <span class="field-label">Judul Hook</span>
        <div class="lp-sc-readonly">${esc(c.title)}</div>
      </div>
      <div class="field">
        <span class="field-label">Alasan Dipilih AI</span>
        <div class="lp-sc-readonly">${esc(c.reason)}</div>
      </div>
      <div class="field">
        <span class="field-label">Framing &amp; Tag</span>
        <div class="lp-sc-readonly mono" style="font-size:11px">${esc(c.framingLabel)} · ${esc(c.hashtags.join(' '))}</div>
      </div>
    `;
  }

  renderDemo();

  root.querySelector('#lp-quick-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const url = root.querySelector('#lp-quick-url').value.trim();
    onOpenStudio({ sourceType: 'url', videoUrl: url });
  });

  root.addEventListener('click', (e) => {
    const row = e.target.closest('[data-demo-clip]');
    if (row) {
      activeIdx = Number(row.dataset.demoClip);
      root.querySelectorAll('[data-demo-clip]').forEach((b, i) => b.classList.toggle('is-active', i === activeIdx));
      renderDemo();
      return;
    }
    const act = e.target.closest('[data-action]')?.dataset.action;
    if (act === 'open-studio') onOpenStudio();
    if (act === 'open-upload') onOpenStudio({ sourceType: 'upload' });
    if (act === 'open-colab') onOpenColab();
  });
}
