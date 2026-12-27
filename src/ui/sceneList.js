import { SCENE_TYPES } from '../data/presets.js';
import {
  deleteScene,
  duplicateScene,
  estimateSceneDuration,
  moveScene,
  selectScene,
  state,
  validateProjectLocal,
} from '../state/store.js';
import { esc, svgCopy, svgDown, svgPlus, svgTrash, svgUp } from './icons.js';
import { showToast } from './toast.js';

export function renderSceneList(container, { onOpenTemplatePicker }) {
  const { scenes } = state.project;
  const { warningsByIndex } = validateProjectLocal(state.project);

  container.innerHTML = `
    <div class="st-sidebar-hdr">
      <div class="st-sidebar-title">Scene <span>${scenes.length}</span></div>
      <button type="button" class="btn-icon btn-icon-bordered" id="btn-add-scene" title="Tambah scene baru" aria-label="Tambah scene baru">
        ${svgPlus(11)}
      </button>
    </div>
    <div class="st-scene-list" id="st-scene-list" role="list">
      ${scenes
        .map((sc, idx) => {
          const active = idx === state.selectedSceneIndex;
          const label = SCENE_TYPES.find((t) => t.type === sc.type)?.label || sc.type;
          const title = sc.title || sc.quote || sc.badge || 'Scene tanpa judul';
          const dur = estimateSceneDuration(sc, state.project);
          const warn = warningsByIndex[idx];
          return `
            <div
              class="scene-row${active ? ' is-selected' : ''}"
              draggable="true"
              data-idx="${idx}"
              role="listitem"
            >
              <button type="button" class="scene-row-main" data-select="${idx}" aria-current="${active ? 'true' : 'false'}">
                <div class="scene-row-meta">
                  <span class="scene-row-leftmeta">
                    <span class="scene-num">${String(idx + 1).padStart(2, '0')}</span>
                    <span class="scene-type">${esc(label)}</span>
                    ${warn ? `<span class="scene-warn-dot" title="${esc(warn.join(' '))}" aria-label="Ada peringatan"></span>` : ''}
                  </span>
                  <span class="scene-dur">${dur}d</span>
                </div>
                <div class="scene-title">${esc(title)}</div>
              </button>
              <div class="scene-row-actions">
                ${idx > 0 ? `<button type="button" data-move-up="${idx}" title="Geser ke atas" aria-label="Geser ke atas">${svgUp()}</button>` : ''}
                ${idx < scenes.length - 1 ? `<button type="button" data-move-down="${idx}" title="Geser ke bawah" aria-label="Geser ke bawah">${svgDown()}</button>` : ''}
                <button type="button" data-dup="${idx}" title="Duplikat" aria-label="Duplikat scene">${svgCopy()}</button>
                ${scenes.length > 1 ? `<button type="button" data-del="${idx}" title="Hapus" aria-label="Hapus scene">${svgTrash()}</button>` : ''}
              </div>
            </div>
          `;
        })
        .join('')}
    </div>
  `;

  container.querySelector('#btn-add-scene')?.addEventListener('click', onOpenTemplatePicker);

  const listEl = container.querySelector('#st-scene-list');
  let dragFromIdx = null;

  listEl.addEventListener('click', (e) => {
    const up = e.target.closest('[data-move-up]');
    if (up) {
      const i = Number(up.dataset.moveUp);
      moveScene(i, i - 1);
      return;
    }
    const down = e.target.closest('[data-move-down]');
    if (down) {
      const i = Number(down.dataset.moveDown);
      moveScene(i, i + 1);
      return;
    }
    const dup = e.target.closest('[data-dup]');
    if (dup) {
      duplicateScene(Number(dup.dataset.dup));
      showToast('Scene diduplikat.');
      return;
    }
    const del = e.target.closest('[data-del]');
    if (del) {
      deleteScene(Number(del.dataset.del));
      showToast('Scene dihapus.');
      return;
    }
    const sel = e.target.closest('[data-select]');
    if (sel) {
      selectScene(Number(sel.dataset.select));
    }
  });

  listEl.addEventListener('dragstart', (e) => {
    const row = e.target.closest('.scene-row');
    if (!row) return;
    dragFromIdx = Number(row.dataset.idx);
    row.classList.add('is-dragging');
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', String(dragFromIdx));
  });

  listEl.addEventListener('dragover', (e) => {
    e.preventDefault();
    const row = e.target.closest('.scene-row');
    if (!row || dragFromIdx === null) return;
    listEl.querySelectorAll('.is-drop-before, .is-drop-after').forEach((el) => {
      el.classList.remove('is-drop-before', 'is-drop-after');
    });
    const rect = row.getBoundingClientRect();
    const after = e.clientY > rect.top + rect.height / 2;
    row.classList.add(after ? 'is-drop-after' : 'is-drop-before');
  });

  listEl.addEventListener('drop', (e) => {
    e.preventDefault();
    const row = e.target.closest('.scene-row');
    if (!row || dragFromIdx === null) return;
    const targetIdx = Number(row.dataset.idx);
    const rect = row.getBoundingClientRect();
    const after = e.clientY > rect.top + rect.height / 2;
    let toIdx = after ? targetIdx + 1 : targetIdx;
    if (dragFromIdx < toIdx) toIdx -= 1;
    moveScene(dragFromIdx, toIdx);
    dragFromIdx = null;
  });

  listEl.addEventListener('dragend', () => {
    dragFromIdx = null;
    listEl.querySelectorAll('.is-dragging, .is-drop-before, .is-drop-after').forEach((el) => {
      el.classList.remove('is-dragging', 'is-drop-before', 'is-drop-after');
    });
  });
}
