import './styles/tokens.css';
import './styles/base.css';
import './styles/landing.css';
import './styles/studio.css';
import './styles/dialogs.css';

import { PRESET_LABELS } from './data/presets.js';
import {
  estimateSceneDuration,
  estimateTotalDuration,
  loadPreset,
  redo,
  setMobileTab,
  setView,
  state,
  subscribe,
  undo,
} from './state/store.js';
import { connectToColab, openColabDialog } from './ui/colabModal.js';
import { initDialogs, initFormValidationAria } from './ui/dialogs.js';
import { esc, svgLogo, svgRedo, svgUndo } from './ui/icons.js';
import { renderInspector } from './ui/inspector.js';
import { openJsonDialog } from './ui/jsonModal.js';
import { mountLanding } from './ui/landing.js';
import { mountPreviewStage } from './ui/previewStage.js';
import { openRenderDialog } from './ui/renderModal.js';
import { renderSceneList } from './ui/sceneList.js';
import { openTemplatePickerDialog } from './ui/templatePicker.js';
import { showToast } from './ui/toast.js';

initDialogs();
initFormValidationAria();

const landingEl = document.getElementById('view-landing');
const studioEl = document.getElementById('view-studio');

function buildStudioShell() {
  studioEl.dataset.mobileTab = state.mobileTab;
  studioEl.innerHTML = `
    <header class="st-topbar">
      <div class="st-top-left">
        <button type="button" class="st-home-btn" id="btn-go-home" title="Kembali ke beranda">
          ${svgLogo(22)}
          <span>Hana</span>
        </button>
        <span class="st-slash" aria-hidden="true">/</span>
        <span class="st-project-name" id="st-project-name">${esc(state.projectName)}</span>
        <select class="select st-preset-select" id="st-preset-select" aria-label="Pilih preset proyek">
          <option value="ai_terkini">AI Sekarang</option>
          <option value="sejarah_majapahit">Sejarah Majapahit</option>
          <option value="fakta_otak">Fakta Otak</option>
          <option value="kosong">Proyek Kosong</option>
          <option value="custom" hidden>Proyek Kustom</option>
        </select>
      </div>
      <div class="st-top-center" id="st-top-meta"></div>
      <div class="st-top-right">
        <div class="st-history" role="group" aria-label="Riwayat perubahan">
          <button type="button" class="btn-icon" id="btn-undo" title="Urungkan (Ctrl+Z)" aria-label="Urungkan">
            ${svgUndo()}
          </button>
          <button type="button" class="btn-icon" id="btn-redo" title="Ulangi (Ctrl+Shift+Z)" aria-label="Ulangi">
            ${svgRedo()}
          </button>
        </div>
        <span class="vr st-top-vr" aria-hidden="true"></span>
        <button type="button" class="status-dot-label" id="btn-colab-status" title="Atur koneksi Google Colab GPU">
          <span class="status-dot" id="st-colab-dot"></span>
          <span id="st-colab-label">Hubungkan</span>
        </button>
        <span class="vr st-top-vr" aria-hidden="true"></span>
        <button type="button" class="btn btn-ghost st-top-json" id="btn-open-json">JSON</button>
        <button type="button" class="btn btn-primary" id="btn-open-render">Render</button>
      </div>
    </header>
    <div class="st-body">
      <aside class="st-sidebar" id="st-sidebar" aria-label="Daftar scene"></aside>
      <main class="st-stage" id="st-stage" aria-label="Preview video 9:16"></main>
      <aside class="st-inspector" id="st-inspector" aria-label="Panel editor scene dan gaya"></aside>
    </div>
    <nav class="st-mobile-nav" aria-label="Navigasi panel studio">
      <button type="button" data-mtab="scene">Scene</button>
      <button type="button" data-mtab="preview">Preview</button>
      <button type="button" data-mtab="editor">Editor</button>
    </nav>
  `;
}

buildStudioShell();

const sidebarEl = studioEl.querySelector('#st-sidebar');
const stageEl = studioEl.querySelector('#st-stage');
const inspectorEl = studioEl.querySelector('#st-inspector');
const projectNameEl = studioEl.querySelector('#st-project-name');
const presetSelectEl = studioEl.querySelector('#st-preset-select');
const topMetaEl = studioEl.querySelector('#st-top-meta');
const undoBtn = studioEl.querySelector('#btn-undo');
const redoBtn = studioEl.querySelector('#btn-redo');
const colabDotEl = studioEl.querySelector('#st-colab-dot');
const colabLabelEl = studioEl.querySelector('#st-colab-label');
const colabBtnEl = studioEl.querySelector('#btn-colab-status');

function updateTopMeta() {
  const count = state.project.scenes.length;
  const total = estimateTotalDuration(state.project);
  topMetaEl.textContent = `${count} scene · ${total}d`;
  projectNameEl.textContent = state.projectName;
  const knownPreset = ['ai_terkini', 'sejarah_majapahit', 'fakta_otak', 'kosong'].includes(state.presetKey);
  presetSelectEl.value = knownPreset ? state.presetKey : 'custom';
  undoBtn.disabled = state.history.past.length === 0;
  redoBtn.disabled = state.history.future.length === 0;
}

function updateColabStatus() {
  const c = state.colab;
  colabDotEl.classList.toggle('is-live', c.connected);
  if (c.checking) {
    colabLabelEl.textContent = 'Memeriksa...';
    colabBtnEl.title = 'Memeriksa koneksi Google Colab';
  } else if (c.connected) {
    const gpuTag = c.info?.gpu_short || (c.info?.gpu_nvenc ? 'GPU' : 'CPU');
    const gpuFull = c.info?.gpu_name || (c.info?.gpu_nvenc ? 'NVIDIA GPU' : 'CPU');
    colabLabelEl.textContent = `Colab ${gpuTag}`;
    colabBtnEl.title = `Terhubung: ${gpuFull} · ${c.info?.encoder || 'engine aktif'} (${c.info?.cpu_cores || '?'} CPU)`;
  } else {
    colabLabelEl.textContent = 'Hubungkan';
    colabBtnEl.title = 'Hubungkan runtime Google Colab GPU';
  }
}

function updateMobileNav() {
  studioEl.dataset.mobileTab = state.mobileTab;
  studioEl.querySelectorAll('[data-mtab]').forEach((btn) => {
    const active = btn.dataset.mtab === state.mobileTab;
    btn.classList.toggle('is-active', active);
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
  });
}

function updateActiveSceneRowInline() {
  const idx = state.selectedSceneIndex;
  const sc = state.project.scenes[idx];
  const row = sidebarEl.querySelector(`.scene-row[data-idx="${idx}"]`);
  if (!row || !sc) return;
  const titleEl = row.querySelector('.scene-title');
  const durEl = row.querySelector('.scene-dur');
  if (titleEl) titleEl.textContent = sc.title || sc.quote || sc.badge || 'Scene tanpa judul';
  if (durEl) durEl.textContent = `${estimateSceneDuration(sc, state.project)}d`;
}

function openStudioView() {
  setView('studio');
  if (window.location.hash !== '#studio') {
    window.location.hash = 'studio';
  }
}

function openHomeView() {
  setView('landing');
  if (window.location.hash === '#studio') {
    history.replaceState(null, '', `${window.location.pathname}${window.location.search}`);
  }
  window.scrollTo({ top: 0, behavior: 'auto' });
}

mountLanding(landingEl, {
  onOpenStudio: openStudioView,
  onOpenColab: () => openColabDialog(),
});

const preview = mountPreviewStage(stageEl);

function renderFullStudio() {
  updateTopMeta();
  updateColabStatus();
  updateMobileNav();
  renderSceneList(sidebarEl, { onOpenTemplatePicker: () => openTemplatePickerDialog() });
  renderInspector(inspectorEl);
  preview.redraw();
}

renderFullStudio();

subscribe((reason) => {
  if (reason === 'view') {
    const isStudio = state.view === 'studio';
    landingEl.hidden = isStudio;
    studioEl.hidden = !isStudio;
    if (isStudio) {
      preview.redraw();
    }
    return;
  }

  if (reason === 'mobileTab') {
    updateMobileNav();
    if (state.mobileTab === 'preview') {
      preview.redraw();
    }
    return;
  }

  if (reason === 'canvas-live' || reason === 'project-live') {
    // Update canvas, topbar meta, and active row in-place so typing keeps focus
    preview.redraw();
    updateTopMeta();
    updateActiveSceneRowInline();
    return;
  }

  if (reason === 'project' || reason === 'selection') {
    updateTopMeta();
    renderSceneList(sidebarEl, { onOpenTemplatePicker: () => openTemplatePickerDialog() });
    renderInspector(inspectorEl);
    preview.redraw();
    return;
  }

  if (reason === 'inspectorTab') {
    renderInspector(inspectorEl);
    return;
  }

  if (reason === 'colab') {
    updateColabStatus();
    return;
  }

  renderFullStudio();
});

// Topbar interactions
studioEl.querySelector('#btn-go-home')?.addEventListener('click', openHomeView);

presetSelectEl.addEventListener('change', (e) => {
  const key = e.target.value;
  if (key === 'custom') return;
  loadPreset(key);
  showToast(`Preset "${PRESET_LABELS[key] || key}" dimuat.`);
});

undoBtn.addEventListener('click', () => {
  if (undo()) showToast('Perubahan diurungkan.');
});

redoBtn.addEventListener('click', () => {
  if (redo()) showToast('Perubahan diterapkan ulang.');
});

colabBtnEl.addEventListener('click', () => openColabDialog());
studioEl.querySelector('#btn-open-json')?.addEventListener('click', () => openJsonDialog());
studioEl.querySelector('#btn-open-render')?.addEventListener('click', () => openRenderDialog());

studioEl.querySelectorAll('[data-mtab]').forEach((btn) => {
  btn.addEventListener('click', () => setMobileTab(btn.dataset.mtab));
});

// Keyboard shortcuts (ignored inside inputs or while modal dialog is open)
document.addEventListener('keydown', (e) => {
  if (state.view !== 'studio') return;
  if (document.querySelector('dialog[open]')) return;

  const target = e.target;
  const isTyping =
    target instanceof HTMLInputElement ||
    target instanceof HTMLTextAreaElement ||
    target instanceof HTMLSelectElement ||
    target?.isContentEditable;

  const mod = e.ctrlKey || e.metaKey;
  if (mod && e.key.toLowerCase() === 'z' && !isTyping) {
    e.preventDefault();
    if (e.shiftKey) {
      if (redo()) showToast('Perubahan diterapkan ulang.');
    } else if (undo()) {
      showToast('Perubahan diurungkan.');
    }
    return;
  }

  if (mod && e.key.toLowerCase() === 'y' && !isTyping) {
    e.preventDefault();
    if (redo()) showToast('Perubahan diterapkan ulang.');
    return;
  }

  if (e.code === 'Space' && !isTyping) {
    e.preventDefault();
    preview.togglePlay();
  }
});

// Initial route / Colab Magic Link auto-connect
const rawHash = window.location.hash.replace(/^#/, '');
const hashParams = new URLSearchParams(rawHash);
const colabParam = hashParams.get('colab');
const tokenParam = hashParams.get('token') || '';

if (colabParam) {
  history.replaceState(null, '', `${window.location.pathname}${window.location.search}#studio`);
  setView('studio');
  connectToColab(colabParam, tokenParam);
} else if (rawHash === 'studio') {
  setView('studio');
} else {
  setView('landing');
}
