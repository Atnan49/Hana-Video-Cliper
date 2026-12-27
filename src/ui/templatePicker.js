import { SCENE_TYPES } from '../data/presets.js';
import { addScene } from '../state/store.js';
import { closeDialogAnimated, openDialogModal } from './dialogs.js';
import { esc, svgClose } from './icons.js';
import { showToast } from './toast.js';

export function openTemplatePickerDialog() {
  const dialog = document.getElementById('template-picker-dialog');
  if (!dialog) return;

  dialog.innerHTML = `
    <div class="modal-body">
      <div class="modal-head">
        <div>
          <h1 class="modal-title" id="template-picker-title">Tambah Scene</h1>
          <p class="modal-subtitle">Pilih salah satu dari 8 template modular.</p>
        </div>
        <button type="button" class="btn-icon" data-close-tpl aria-label="Tutup">${svgClose()}</button>
      </div>
      <div class="tpl-picker-grid">
        ${SCENE_TYPES.map(
          (t) => `
            <button type="button" class="tpl-picker-item" data-add-type="${t.type}">
              <strong>${esc(t.label)}</strong>
              <span>${esc(t.desc)}</span>
            </button>
          `,
        ).join('')}
      </div>
    </div>
  `;

  dialog.querySelector('[data-close-tpl]')?.addEventListener('click', () => closeDialogAnimated(dialog));
  dialog.querySelectorAll('[data-add-type]').forEach((b) =>
    b.addEventListener('click', () => {
      addScene(b.dataset.addType);
      closeDialogAnimated(dialog);
      showToast(`Scene ${b.dataset.addType.toUpperCase()} ditambahkan.`);
    }),
  );

  openDialogModal(dialog);
}
