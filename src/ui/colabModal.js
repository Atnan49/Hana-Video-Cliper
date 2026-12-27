import {
  checkHealth,
  deleteCookies,
  isColabNotebookUrl,
  normalizeColabUrl,
  uploadCookiesFile,
} from '../api/colabClient.js';
import { COLAB_NOTEBOOK_URL } from '../data/config.js';
import { emit, persistColabConfig, state } from '../state/store.js';
import { closeDialogAnimated, openDialogModal } from './dialogs.js';
import { esc, svgClose, svgExternal } from './icons.js';
import { showToast } from './toast.js';

export async function connectToColab(url, token, { silent = false } = {}) {
  const raw = String(url || '').trim();
  if (isColabNotebookUrl(raw)) {
    state.colab.error =
      'Itu link notebook Google Colab, bukan URL Tunnel. Buka notebook tersebut, jalankan Cell 1–4, lalu salin URL https://xxxx.trycloudflare.com dari Cell 4.';
    emit('colab');
    return false;
  }

  const norm = normalizeColabUrl(raw);
  if (!norm) {
    state.colab.error = 'Masukkan URL Cloudflare Tunnel dari Cell 4 Colab terlebih dahulu.';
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
    const gpuTag = info.gpu_short || (info.gpu_nvenc ? 'GPU' : 'CPU');
    if (!silent) showToast(`Terhubung ke Colab ${gpuTag} (${info.encoder}).`);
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
  let cookiesBusy = false;

  function render() {
    const c = state.colab;
    const hasCookies = Boolean(c.info?.has_cookies);
    const yunetLabel = c.info?.yunet_ready ? ' · YuNet AI' : '';
    let stripHtml = '';
    if (c.checking) {
      stripHtml = `<div class="colab-strip"><span class="status-dot"></span><span>Memeriksa koneksi ke Google Colab...</span></div>`;
    } else if (c.connected && c.info) {
      stripHtml = `
        <div class="colab-strip">
          <span class="status-dot is-live"></span>
          <strong>Terhubung</strong>
          <span style="color:var(--ink-muted)">·</span>
          <span class="colab-strip-mono">${esc(c.info.gpu_name || (c.info.gpu_nvenc ? 'NVIDIA GPU' : 'CPU'))} · ${esc(c.info.encoder)} · ${esc(c.info.cpu_cores)} CPU${esc(yunetLabel)}</span>
        </div>
      `;
    } else if (c.error) {
      stripHtml = `<div class="colab-strip is-error">${esc(c.error)}</div>`;
    } else {
      stripHtml = `<div class="colab-strip"><span class="status-dot"></span><span style="color:var(--ink-sec)">Belum terhubung ke Google Colab</span></div>`;
    }

    const cookiesHtml = c.connected
      ? `
        <div class="colab-cookies-row" id="colab-cookies-row">
          <div class="colab-cookies-copy">
            <strong>Cookies YouTube (Opsional)</strong>
            <span id="colab-cookies-status">${hasCookies ? 'Terpasang · dipakai untuk menghindari 403/batas login' : 'Belum dipasang · unggah hanya jika video diblokir YouTube'}</span>
          </div>
          <div class="colab-cookies-actions">
            <input type="file" id="colab-cookies-input" accept=".txt,text/plain" class="visually-hidden" />
            ${
              hasCookies
                ? `<button type="button" class="btn btn-ghost btn-sm" id="btn-cookies-delete"${cookiesBusy ? ' disabled' : ''}>Hapus</button>`
                : ''
            }
            <button type="button" class="btn btn-secondary btn-sm" id="btn-cookies-upload"${cookiesBusy ? ' disabled' : ''}>
              ${cookiesBusy ? 'Memproses...' : hasCookies ? 'Ganti .txt' : 'Unggah cookies.txt'}
            </button>
          </div>
        </div>
      `
      : '';

    dialog.innerHTML = `
      <form class="modal-body" id="colab-form" novalidate>
        <div class="modal-head">
          <div>
            <h1 class="modal-title" id="colab-dialog-title">Koneksi Google Colab</h1>
            <p class="modal-subtitle">Hubungkan mesin AI Video Clipper (L4 GPU) melalui Cloudflare Quick Tunnel.</p>
          </div>
          <button type="button" class="btn-icon" data-close-colab aria-label="Tutup">${svgClose()}</button>
        </div>

        ${stripHtml}
        ${cookiesHtml}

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
          <div id="colab-url-error" class="field-error">Salin URL HTTPS berakhiran .trycloudflare.com dari Cell 4 Colab.</div>
          <div id="colab-notebook-warn" class="colab-strip is-error" hidden>
            Ini link notebook Colab, bukan URL Tunnel. Jalankan Cell 4 di Colab lalu salin URL <code>trycloudflare.com</code> yang muncul.
          </div>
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
          <div class="step-line"><span class="step-idx">02</span><span>Pilih runtime <strong>L4 GPU</strong> (atau T4) lalu jalankan <strong>Run All</strong>.</span></div>
          <div class="step-line"><span class="step-idx">03</span><span>Salin URL <strong>trycloudflare.com</strong> dan Token dari <strong>Cell 4</strong> (atau klik Magic Link).</span></div>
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

    const urlInput = dialog.querySelector('#colab-url-input');
    const nbWarn = dialog.querySelector('#colab-notebook-warn');
    const checkNotebookHint = () => {
      if (!nbWarn || !urlInput) return;
      nbWarn.hidden = !isColabNotebookUrl(urlInput.value);
    };
    checkNotebookHint();
    urlInput?.addEventListener('input', checkNotebookHint);

    dialog.querySelector('[data-close-colab]')?.addEventListener('click', () => closeDialogAnimated(dialog));
    dialog.querySelector('#btn-colab-disconnect')?.addEventListener('click', () => {
      disconnectColab();
      render();
    });

    const ckInput = dialog.querySelector('#colab-cookies-input');
    dialog.querySelector('#btn-cookies-upload')?.addEventListener('click', () => ckInput?.click());
    ckInput?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      cookiesBusy = true;
      render();
      try {
        const res = await uploadCookiesFile(state.colab.url, state.colab.token, file);
        if (state.colab.info) state.colab.info.has_cookies = Boolean(res?.has_cookies ?? true);
        emit('colab');
        showToast(`Cookies YouTube terpasang (${res?.lines || 0} baris).`);
      } catch (err) {
        showToast(err.message, { isError: true });
      } finally {
        cookiesBusy = false;
        render();
      }
    });

    dialog.querySelector('#btn-cookies-delete')?.addEventListener('click', async () => {
      cookiesBusy = true;
      render();
      try {
        await deleteCookies(state.colab.url, state.colab.token);
        if (state.colab.info) state.colab.info.has_cookies = false;
        emit('colab');
        showToast('Cookies YouTube dihapus dari Colab.');
      } catch (err) {
        showToast(err.message, { isError: true });
      } finally {
        cookiesBusy = false;
        render();
      }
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
