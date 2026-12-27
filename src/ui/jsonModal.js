import { clone } from '../data/presets.js';
import { replaceProject, state } from '../state/store.js';
import { closeDialogAnimated, openDialogModal } from './dialogs.js';
import { esc, svgClose } from './icons.js';
import { showToast } from './toast.js';

function cleanProjectExport() {
  const copy = clone(state.project);
  copy.scenes.forEach((sc) => {
    delete sc._preview_url;
  });
  return copy;
}

function toPythonLiteral(val, indent = 0) {
  const pad = ' '.repeat(indent);
  const inner = ' '.repeat(indent + 4);
  if (val === null || val === undefined) return 'None';
  if (typeof val === 'boolean') return val ? 'True' : 'False';
  if (typeof val === 'number') return Number.isFinite(val) ? String(val) : '0';
  if (typeof val === 'string') return JSON.stringify(val);
  if (Array.isArray(val)) {
    if (!val.length) return '[]';
    return `[\n${val.map((v) => `${inner}${toPythonLiteral(v, indent + 4)},`).join('\n')}\n${pad}]`;
  }
  const entries = Object.entries(val);
  if (!entries.length) return '{}';
  return `{\n${entries.map(([k, v]) => `${inner}${JSON.stringify(k)}: ${toPythonLiteral(v, indent + 4)},`).join('\n')}\n${pad}}`;
}

export function openJsonDialog() {
  const dialog = document.getElementById('json-dialog');
  if (!dialog) return;

  let tab = 'json';

  function render() {
    const clean = cleanProjectExport();
    const content =
      tab === 'json'
        ? JSON.stringify(clean, null, 2)
        : `# Tempel kode ini di Cell 6 notebook Google Colab\nPROJECT = ${toPythonLiteral(clean, 0)}\nvalidate_project(PROJECT, verbose=True)\n`;

    dialog.innerHTML = `
      <div class="modal-body">
        <div class="modal-head">
          <div>
            <h1 class="modal-title" id="json-dialog-title">Import / Export Proyek</h1>
            <p class="modal-subtitle">Simpan proyek sebagai JSON atau salin dictionary Python untuk Cell 6 Colab.</p>
          </div>
          <button type="button" class="btn-icon" data-close-json aria-label="Tutup">${svgClose()}</button>
        </div>

        <div class="st-tabs">
          <button type="button" class="st-tab${tab === 'json' ? ' is-active' : ''}" data-jtab="json">JSON Proyek</button>
          <button type="button" class="st-tab${tab === 'python' ? ' is-active' : ''}" data-jtab="python">Python (Cell 6)</button>
        </div>

        <textarea class="code-area" id="json-textarea" spellcheck="false">${esc(content)}</textarea>

        <div class="modal-footer">
          <div style="display:flex;gap:8px;align-items:center">
            ${
              tab === 'json'
                ? `<label class="btn btn-ghost" style="cursor:pointer;padding-left:0">
                    Buka file .json
                    <input type="file" id="json-file-input" accept=".json,application/json" class="visually-hidden" />
                  </label>`
                : ''
            }
          </div>
          <div class="modal-footer-right">
            ${tab === 'json' ? `<button type="button" class="btn btn-secondary" id="btn-json-import">Terapkan JSON</button>` : ''}
            <button type="button" class="btn btn-secondary" id="btn-json-download">${tab === 'json' ? 'Unduh .json' : 'Unduh .py'}</button>
            <button type="button" class="btn btn-primary" id="btn-json-copy">Salin</button>
          </div>
        </div>
      </div>
    `;

    dialog.querySelector('[data-close-json]')?.addEventListener('click', () => closeDialogAnimated(dialog));
    dialog.querySelectorAll('[data-jtab]').forEach((b) =>
      b.addEventListener('click', () => {
        tab = b.dataset.jtab;
        render();
      }),
    );

    dialog.querySelector('#btn-json-copy')?.addEventListener('click', async () => {
      const txt = dialog.querySelector('#json-textarea').value;
      try {
        await navigator.clipboard.writeText(txt);
        showToast('Disalin ke clipboard.');
      } catch {
        showToast('Gagal menyalin otomatis. Gunakan Ctrl+C.', { isError: true });
      }
    });

    dialog.querySelector('#btn-json-download')?.addEventListener('click', () => {
      const txt = dialog.querySelector('#json-textarea').value;
      const blob = new Blob([txt], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = tab === 'json' ? `${state.render.filename || 'hana_project'}.json` : 'hana_project_cell6.py';
      a.click();
      URL.revokeObjectURL(url);
    });

    dialog.querySelector('#btn-json-import')?.addEventListener('click', () => {
      try {
        const parsed = JSON.parse(dialog.querySelector('#json-textarea').value);
        if (!parsed || !Array.isArray(parsed.scenes) || !parsed.scenes.length) {
          throw new Error('JSON harus berisi array "scenes" yang tidak kosong.');
        }
        replaceProject(parsed, 'Proyek JSON');
        showToast('Proyek JSON berhasil dimuat.');
        closeDialogAnimated(dialog);
      } catch (err) {
        showToast(`JSON tidak valid: ${err.message}`, { isError: true });
      }
    });

    dialog.querySelector('#json-file-input')?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const txt = await file.text();
      dialog.querySelector('#json-textarea').value = txt;
    });
  }

  render();
  openDialogModal(dialog);
}
