import {
  CLIP_COUNTS,
  DURATION_PRESETS,
  FRAMING_OPTIONS,
  LANGUAGE_OPTIONS,
  QUALITY_OPTIONS,
  SUBTITLE_STYLES,
  TRANSCRIBE_MODES,
  formatBytes,
  formatTimecode,
} from '../data/config.js';
import { state } from '../state/store.js';
import { esc, svgLink, svgScissors, svgUpload } from './icons.js';
import { showToast } from './toast.js';

function probeLocalVideo(file) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const v = document.createElement('video');
    v.preload = 'metadata';
    const done = (meta) => {
      URL.revokeObjectURL(url);
      resolve(meta);
    };
    v.onloadedmetadata = () => {
      done({
        duration: Number.isFinite(v.duration) ? v.duration : 0,
        width: v.videoWidth || 0,
        height: v.videoHeight || 0,
      });
    };
    v.onerror = () => done(null);
    v.src = url;
  });
}

export function renderIntakeView(container, { onSubmit, onOpenColab }) {
  const inp = state.intake;
  const c = state.colab;
  const isUrl = inp.sourceType === 'url';

  container.innerHTML = `
    <div class="intake-shell">
      <div class="intake-card">
        <div class="intake-head">
          <div>
            <h1 class="intake-title">Buat Klip Pendek Baru</h1>
            <p class="intake-subtitle">Unggah video panjang atau tempel link YouTube. AI akan memotong momen paling menarik ke format 9:16.</p>
          </div>
          <button type="button" class="colab-pill-btn${c.connected ? ' is-live' : ''}" id="intake-colab-btn">
            <span class="status-dot${c.connected ? ' is-live' : ''}"></span>
            <span>${c.connected ? `Colab ${esc(c.info?.gpu_short || 'L4')} siap` : 'Hubungkan Colab'}</span>
          </button>
        </div>

        <div class="segmented" role="tablist" aria-label="Sumber video">
          <button type="button" role="tab" aria-selected="${isUrl}" class="${isUrl ? 'is-active' : ''}" data-src-type="url">
            ${svgLink(13)} Tempel Link Video
          </button>
          <button type="button" role="tab" aria-selected="${!isUrl}" class="${!isUrl ? 'is-active' : ''}" data-src-type="upload">
            ${svgUpload(14)} Unggah File Video
          </button>
        </div>

        ${
          isUrl
            ? `
          <div class="field">
            <label class="field-label" for="intake-url">URL Video Sumber</label>
            <input
              type="url"
              class="input input-mono intake-url-input"
              id="intake-url"
              placeholder="https://www.youtube.com/watch?v=..."
              value="${esc(inp.videoUrl)}"
              data-error="intake-url-err"
            />
            <div id="intake-url-err" class="field-error">Masukkan link video yang valid (diawali https://).</div>
            <span class="field-hint">Mendukung link publik YouTube, Shorts, TikTok, Instagram, atau direct file MP4.</span>
          </div>`
            : `
          <div class="field">
            <label class="dropzone${inp.localFile ? ' has-file' : ''}" id="intake-dropzone" for="intake-file-input">
              <input type="file" id="intake-file-input" accept=".mp4,.mov,.mkv,.webm,.m4v,video/*" class="visually-hidden" />
              <span class="dropzone-icon">${svgUpload(22)}</span>
              ${
                inp.localFile
                  ? `
                <strong class="dropzone-title">${esc(inp.localFile.name)}</strong>
                <span class="dropzone-meta mono">
                  ${formatBytes(inp.localFile.size)}${inp.localMeta?.duration ? ` · ${formatTimecode(inp.localMeta.duration)}` : ''}${inp.localMeta?.width ? ` · ${inp.localMeta.width}×${inp.localMeta.height}` : ''}
                </span>
                <span class="dropzone-cta">Klik atau seret file lain untuk mengganti</span>`
                  : `
                <strong class="dropzone-title">Seret video ke sini atau klik untuk memilih</strong>
                <span class="dropzone-meta">Format MP4, MOV, MKV, WebM · Maksimal 1 GB</span>`
              }
            </label>
          </div>`
        }

        <hr class="hr" />

        <div class="intake-grid">
          <div class="field">
            <label class="field-label" for="intake-count">Jumlah Klip</label>
            <select class="select" id="intake-count">
              ${CLIP_COUNTS.map((n) => `<option value="${n}"${inp.clipCount === n ? ' selected' : ''}>${n} klip terbaik</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="intake-dur">Target Durasi</label>
            <select class="select" id="intake-dur">
              ${DURATION_PRESETS.map((d) => `<option value="${d.key}"${inp.durationPreset === d.key ? ' selected' : ''}>${esc(d.label)}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="intake-framing">Framing 9:16</label>
            <select class="select" id="intake-framing">
              ${FRAMING_OPTIONS.map((f) => `<option value="${f.key}"${inp.framing === f.key ? ' selected' : ''}>${esc(f.label)}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="intake-substyle">Gaya Subtitle</label>
            <select class="select" id="intake-substyle">
              ${SUBTITLE_STYLES.map((s) => `<option value="${s.key}"${inp.subtitleStyle === s.key ? ' selected' : ''}>${esc(s.label)}</option>`).join('')}
            </select>
          </div>
        </div>

        <div class="field">
          <div class="field-head">
            <label class="field-label" for="intake-focus">Fokus Momen (Opsional)</label>
            <span class="field-meta">Opsional</span>
          </div>
          <input
            type="text"
            class="input"
            id="intake-focus"
            maxlength="240"
            placeholder="Misal: cerita lucu, tips investasi, atau debat paling seru..."
            value="${esc(inp.focusPrompt)}"
          />
          <span class="field-hint">AI akan memprioritaskan potongan yang relevan dengan topik atau momen yang kamu tulis.</span>
        </div>

        <div class="intake-toggles">
          <label class="switch-row">
            <span class="switch-copy">
              <span class="switch-title">Subtitle karaoke otomatis</span>
              <span class="switch-desc">Gaya Opus Pro tebal + outline tajam tanpa kotak hitam</span>
            </span>
            <span class="switch">
              <input type="checkbox" id="intake-show-subs"${inp.showSubtitles ? ' checked' : ''} />
              <span class="switch-track"></span>
            </span>
          </label>
          <label class="switch-row">
            <span class="switch-copy">
              <span class="switch-title">Judul hook di 3,5 detik awal</span>
              <span class="switch-desc">Banner judul opsional dengan fade halus di bagian atas</span>
            </span>
            <span class="switch">
              <input type="checkbox" id="intake-show-hook"${inp.showHookTitle ? ' checked' : ''} />
              <span class="switch-track"></span>
            </span>
          </label>
        </div>

        <details class="intake-advanced"${inp.showAdvanced ? ' open' : ''}>
          <summary>Opsi lanjutan (Mode Transkrip, Bahasa, Kualitas &amp; Gemini API)</summary>
          <div class="intake-adv-body">
            <div class="field">
              <label class="field-label" for="intake-transcribe-mode">Mode Transkrip (YouTube)</label>
              <select class="select" id="intake-transcribe-mode">
                ${TRANSCRIBE_MODES.map((m) => `<option value="${m.key}"${inp.transcribeMode === m.key ? ' selected' : ''}>${esc(m.label)}</option>`).join('')}
              </select>
            </div>
            <div class="st-two-col">
              <div class="field">
                <label class="field-label" for="intake-lang">Bahasa Video</label>
                <select class="select" id="intake-lang">
                  ${LANGUAGE_OPTIONS.map((l) => `<option value="${l.key}"${inp.language === l.key ? ' selected' : ''}>${esc(l.label)}</option>`).join('')}
                </select>
              </div>
              <div class="field">
                <label class="field-label" for="intake-quality">Kualitas Export</label>
                <select class="select" id="intake-quality">
                  ${QUALITY_OPTIONS.map((q) => `<option value="${q.key}"${inp.quality === q.key ? ' selected' : ''}>${esc(q.label)}</option>`).join('')}
                </select>
              </div>
            </div>
            <div class="field">
              <div class="field-head">
                <label class="field-label" for="intake-gemini">Gemini API Key</label>
                <span class="field-meta">Opsional</span>
              </div>
              <input
                type="password"
                class="input input-mono"
                id="intake-gemini"
                placeholder="Kosongkan untuk pakai Local L4 Smart Scorer"
                value="${esc(inp.geminiApiKey)}"
                autocomplete="off"
              />
              <span class="field-hint">Jika diisi, pemilihan momen viral memakai Gemini Flash (segmen bernomor + heatmap). Jika kosong, otomatis jalan lokal di GPU L4.</span>
            </div>
          </div>
        </details>

        <div class="intake-footer">
          <button type="button" class="btn btn-primary btn-lg btn-full" id="btn-start-clipping">
            ${svgScissors(14)} Proses &amp; Buat Klip Viral
          </button>
        </div>
      </div>
    </div>
  `;

  container.querySelector('#intake-colab-btn')?.addEventListener('click', onOpenColab);

  container.querySelectorAll('[data-src-type]').forEach((btn) => {
    btn.addEventListener('click', () => {
      inp.sourceType = btn.dataset.srcType;
      renderIntakeView(container, { onSubmit, onOpenColab });
    });
  });

  container.querySelector('#intake-url')?.addEventListener('input', (e) => {
    inp.videoUrl = e.target.value;
  });

  const handleFile = async (file) => {
    if (!file) return;
    inp.localFile = file;
    inp.localMeta = await probeLocalVideo(file);
    renderIntakeView(container, { onSubmit, onOpenColab });
  };

  container.querySelector('#intake-file-input')?.addEventListener('change', (e) => {
    handleFile(e.target.files?.[0]);
  });

  const dropzone = container.querySelector('#intake-dropzone');
  if (dropzone) {
    dropzone.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropzone.classList.add('is-dragover');
    });
    dropzone.addEventListener('dragleave', () => {
      dropzone.classList.remove('is-dragover');
    });
    dropzone.addEventListener('drop', (e) => {
      e.preventDefault();
      dropzone.classList.remove('is-dragover');
      handleFile(e.dataTransfer?.files?.[0]);
    });
  }

  container.querySelector('#intake-count')?.addEventListener('change', (e) => {
    inp.clipCount = Number(e.target.value);
  });
  container.querySelector('#intake-dur')?.addEventListener('change', (e) => {
    inp.durationPreset = e.target.value;
  });
  container.querySelector('#intake-framing')?.addEventListener('change', (e) => {
    inp.framing = e.target.value;
  });
  container.querySelector('#intake-focus')?.addEventListener('input', (e) => {
    inp.focusPrompt = e.target.value;
  });
  container.querySelector('#intake-substyle')?.addEventListener('change', (e) => {
    inp.subtitleStyle = e.target.value;
  });
  container.querySelector('#intake-show-subs')?.addEventListener('change', (e) => {
    inp.showSubtitles = e.target.checked;
  });
  container.querySelector('#intake-show-hook')?.addEventListener('change', (e) => {
    inp.showHookTitle = e.target.checked;
  });
  container.querySelector('#intake-transcribe-mode')?.addEventListener('change', (e) => {
    inp.transcribeMode = e.target.value;
  });
  container.querySelector('#intake-lang')?.addEventListener('change', (e) => {
    inp.language = e.target.value;
  });
  container.querySelector('#intake-quality')?.addEventListener('change', (e) => {
    inp.quality = e.target.value;
  });
  container.querySelector('#intake-gemini')?.addEventListener('input', (e) => {
    inp.geminiApiKey = e.target.value;
  });
  container.querySelector('.intake-advanced')?.addEventListener('toggle', (e) => {
    inp.showAdvanced = e.currentTarget.open;
  });

  container.querySelector('#btn-start-clipping')?.addEventListener('click', () => {
    if (isUrl) {
      const urlVal = inp.videoUrl.trim();
      if (!urlVal || !/^https?:\/\//i.test(urlVal)) {
        showToast('Masukkan link video yang valid terlebih dahulu (https://...).', { isError: true });
        container.querySelector('#intake-url')?.focus();
        return;
      }
    } else if (!inp.localFile) {
      showToast('Pilih file video dari perangkatmu terlebih dahulu.', { isError: true });
      return;
    }

    if (!state.colab.connected) {
      showToast('Hubungkan Google Colab L4 terlebih dahulu untuk mulai memproses video.');
      onOpenColab();
      return;
    }
    onSubmit();
  });
}
