import { checkHealth, normalizeColabUrl } from '../api/colabClient.js';
import { COLAB_NOTEBOOK_URL } from '../data/presets.js';
import { emit, persistColabConfig, state } from '../state/store.js';
import { closeDialogAnimated, openDialogModal } from './dialogs.js';
import { esc, svgClose, svgExternal } from './icons.js';
import { showToast } from './toast.js';

export async function connectToColab(url, token, { silent = false } = {}) {
  const norm = normalizeColabUrl(url);
  if (!norm) {
    state.colab.error = 'Masukkan URL Cloudflare Tunnel terlebih dahulu.';
    emit('colab');
    return false;
  }
  state.colab.url = norm;
  state.colab.token = String(token || '').trim();
  state.colab.checking = true;
  state.colab.error = '';
  emit('colab');

  try {
    const info = await checkHealth(norm, state.colab.token);
    state.colab.connected = true;
    state.colab.checking = false;
    state.colab.info = info;
    state.colab.error = '';
    persistColabConfig();
    emit('colab');
    if (!silent) showToast(`Terhubung ke Colab (${info.encoder}).`);
    return true;
  } catch (err) {
    state.colab.connected = false;
    state.colab.checking = false;
    state.colab.info = null;
    state.colab.error = err.message;
    persistColabConfig();
    emit('colab');
    if (!silent) showToast(err.message, { isError: true });
    return false;
  }
}

export function disconnectColab() {
  state.colab.connected = false;
  state.colab.info = null;
  state.colab.error = '';
  emit('colab');
  showToast('Koneksi Google Colab diputus.');
}

export function openColabDialog() {
  const dialog = document.getElementById('colab-dialog');
  if (!dialog) return;

  function render() {
    const c = state.colab;
    let stripHtml = '';
    if (c.checking) {
      stripHtml = `<div class="colab-strip"><span class="status-dot"></span><span>Memeriksa koneksi ke Google Colab...</span></div>`;
    } else if (c.connected && c.info) {
      stripHtml = `
        <div class="colab-strip">
          <span class="status-dot is-live"></span>
          <strong>Terhubung</strong>
          <span style="color:var(--ink-muted)">·</span>
          <span class="colab-strip-mono">${esc(c.info.gpu_name || (c.info.gpu_nvenc ? 'NVIDIA GPU' : 'CPU'))} · ${esc(c.info.encoder)} · ${esc(c.info.cpu_cores)} CPU</span>
        </div>
      `;
    } else if (c.error) {
      stripHtml = `<div class="colab-strip is-error">${esc(c.error)}</div>`;
    } else {
      stripHtml = `<div class="colab-strip"><span class="status-dot"></span><span style="color:var(--ink-sec)">Belum terhubung ke Google Colab</span></div>`;
    }

    dialog.innerHTML = `
      <form class="modal-body" id="colab-form" novalidate>
        <div class="modal-head">
          <div>
            <h1 class="modal-title" id="colab-dialog-title">Koneksi Google Colab</h1>
            <p class="modal-subtitle">Hubungkan mesin render GPU melalui Cloudflare Quick Tunnel.</p>
          </div>
          <button type="button" class="btn-icon" data-close-colab aria-label="Tutup">${svgClose()}</button>
        </div>

        ${stripHtml}

        <div class="field">
          <label class="field-label" for="colab-url-input">URL Tunnel</label>
          <input
            class="input input-mono"
            id="colab-url-input"
            type="url"
            required
            placeholder="https://xxxx.trycloudflare.com"
            value="${esc(c.url)}"
            data-error="colab-url-error"
            autofocus
          />
          <div id="colab-url-error" class="field-error">Masukkan URL HTTPS tunnel yang valid dari Cell 9 Colab.</div>
        </div>

        <div class="field">
          <div class="field-head">
            <label class="field-label" for="colab-token-input">Token Sesi</label>
            <span class="field-meta">Opsional</span>
          </div>
          <input
            class="input input-mono"
            id="colab-token-input"
            type="text"
            placeholder="HANA-XXXX"
            value="${esc(c.token)}"
          />
        </div>

        <hr class="hr" />

        <div class="steps-list">
          <div class="step-line"><span class="step-idx">01</span><span>Buka notebook Colab <strong>Clliper Video</strong> milikmu.</span></div>
          <div class="step-line"><span class="step-idx">02</span><span>Aktifkan runtime GPU (L4 / T4) lalu jalankan <strong>Run All</strong>.</span></div>
          <div class="step-line"><span class="step-idx">03</span><span>Salin URL dan Token dari <strong>Cell 9</strong> ke kolom di atas (atau klik Magic Link).</span></div>
        </div>

        <div class="modal-footer">
          <a href="${COLAB_NOTEBOOK_URL}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost" style="padding-left:0">
            Buka Colab ${svgExternal(9)}
          </a>
          <div class="modal-footer-right">
            ${c.connected ? `<button type="button" class="btn btn-secondary" id="btn-colab-disconnect">Putuskan</button>` : ''}
            <button type="submit" class="btn btn-primary"${c.checking ? ' disabled' : ''}>
              ${c.checking ? 'Menghubungkan...' : 'Hubungkan'}
            </button>
          </div>
        </div>
      </form>
    `;

    dialog.querySelector('[data-close-colab]')?.addEventListener('click', () => closeDialogAnimated(dialog));
    dialog.querySelector('#btn-colab-disconnect')?.addEventListener('click', () => {
      disconnectColab();
      render();
    });

    dialog.querySelector('#colab-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const urlVal = dialog.querySelector('#colab-url-input').value;
      const tokVal = dialog.querySelector('#colab-token-input').value;
      const ok = await connectToColab(urlVal, tokVal);
      render();
      if (ok) {
        setTimeout(() => closeDialogAnimated(dialog), 350);
      }
    });
  }

  render();
  openDialogModal(dialog);
}
