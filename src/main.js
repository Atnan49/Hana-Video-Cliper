import './styles/tokens.css';
import './styles/base.css';
import './styles/landing.css';
import './styles/studio.css';
import './styles/dialogs.css';

import {
  cancelJob,
  createManualClip,
  getJob,
  rerenderClip,
  startClipJob,
  uploadVideo,
} from './api/colabClient.js';
import { DURATION_PRESETS } from './data/config.js';
import {
  applyJobSnapshot,
  resetJobToIntake,
  setMobileTab,
  setStudioStage,
  setView,
  state,
  subscribe,
} from './state/store.js';
import { renderClipsWorkbench } from './ui/clipsWorkbench.js';
import { connectToColab, openColabDialog } from './ui/colabModal.js';
import { initDialogs, initFormValidationAria } from './ui/dialogs.js';
import { esc, svgLogo, svgPlus } from './ui/icons.js';
import { renderIntakeView } from './ui/intakeView.js';
import { mountLanding } from './ui/landing.js';
import { renderProcessingView } from './ui/processingView.js';
import { showToast } from './ui/toast.js';

initDialogs();
initFormValidationAria();

const landingEl = document.getElementById('view-landing');
const studioEl = document.getElementById('view-studio');

let pollTimer = null;

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

function buildStudioShell() {
  studioEl.dataset.mobileTab = state.mobileTab;
  studioEl.dataset.stage = state.studioStage;
  studioEl.innerHTML = `
    <header class="st-topbar">
      <div class="st-top-left">
        <button type="button" class="st-home-btn" id="btn-go-home" title="Kembali ke beranda">
          ${svgLogo(22)}
          <span>Hana</span>
        </button>
        <span class="st-slash" aria-hidden="true">/</span>
        <span class="st-project-name" id="st-project-name">Video Baru</span>
      </div>
      <div class="st-top-center" id="st-top-meta"></div>
      <div class="st-top-right">
        <button type="button" class="btn btn-secondary btn-sm st-new-video-btn" id="btn-new-video" hidden>
          ${svgPlus(10)} Video Baru
        </button>
        <button type="button" class="status-dot-label" id="btn-colab-status" title="Atur koneksi Google Colab L4 GPU">
          <span class="status-dot" id="st-colab-dot"></span>
          <span id="st-colab-label">Hubungkan</span>
        </button>
      </div>
    </header>
    <div class="st-workspace" id="st-workspace"></div>
    <nav class="st-mobile-nav" id="st-mobile-nav" aria-label="Navigasi panel klip" hidden>
      <button type="button" data-mtab="clips">Klip</button>
      <button type="button" data-mtab="preview">Preview</button>
      <button type="button" data-mtab="editor">Edit</button>
    </nav>
  `;
}

buildStudioShell();

const workspaceEl = studioEl.querySelector('#st-workspace');
const projectNameEl = studioEl.querySelector('#st-project-name');
const topMetaEl = studioEl.querySelector('#st-top-meta');
const newVideoBtn = studioEl.querySelector('#btn-new-video');
const colabDotEl = studioEl.querySelector('#st-colab-dot');
const colabLabelEl = studioEl.querySelector('#st-colab-label');
const colabBtnEl = studioEl.querySelector('#btn-colab-status');
const mobileNavEl = studioEl.querySelector('#st-mobile-nav');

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
    colabBtnEl.title = 'Hubungkan runtime Google Colab L4 GPU';
  }
}

function updateTopbarMeta() {
  const st = state.studioStage;
  studioEl.dataset.stage = st;
  newVideoBtn.hidden = st !== 'clips';
  mobileNavEl.hidden = st !== 'clips';

  if (st === 'intake') {
    projectNameEl.textContent = 'Video Baru';
    topMetaEl.textContent = 'Upload atau tempel link untuk mulai';
  } else if (st === 'processing') {
    projectNameEl.textContent = state.job.source?.title || 'Memproses Video';
    topMetaEl.textContent = `${Math.round(state.job.progress)}%`;
  } else {
    projectNameEl.textContent = state.job.source?.title || 'Hasil Klip';
    topMetaEl.textContent = `${state.job.clips.length} klip siap`;
  }

  // Keep intake colab pill synced without resetting user input
  const intakeColabBtn = workspaceEl.querySelector('#intake-colab-btn');
  if (intakeColabBtn) {
    const c = state.colab;
    intakeColabBtn.classList.toggle('is-live', c.connected);
    intakeColabBtn.innerHTML = `<span class="status-dot${c.connected ? ' is-live' : ''}"></span><span>${c.connected ? `Colab ${esc(c.info?.gpu_short || 'L4')} siap` : 'Hubungkan Colab'}</span>`;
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

function renderWorkspace() {
  updateTopbarMeta();
  updateMobileNav();
  if (state.studioStage === 'intake') {
    renderIntakeView(workspaceEl, {
      onSubmit: startClippingFlow,
      onOpenColab: () => openColabDialog(),
    });
  } else if (state.studioStage === 'processing') {
    renderProcessingView(workspaceEl, {
      onCancel: cancelActiveJob,
      onBackToIntake: () => {
        stopPolling();
        resetJobToIntake();
      },
      onRetry: startClippingFlow,
    });
  } else {
    renderClipsWorkbench(workspaceEl, {
      onRerenderClip: handleRerenderClip,
      onCreateManualClip: handleCreateManualClip,
    });
  }
}

function startJobPolling() {
  stopPolling();
  pollTimer = setInterval(async () => {
    if (!state.job.jobId || !state.colab.connected) {
      stopPolling();
      return;
    }
    try {
      const snap = await getJob(state.colab.url, state.colab.token, state.job.jobId);
      const prevStage = state.studioStage;
      const anyWasRendering = state.job.clips.some((c) => c.status === 'rendering');
      applyJobSnapshot(snap);

      if (prevStage === 'processing') {
        if (snap.status === 'done') {
          stopPolling();
          state.studioStage = 'clips';
          showToast(`${snap.clips.length} klip vertikal siap ditinjau!`);
          renderWorkspace();
          return;
        }
        if (snap.status === 'error' || snap.status === 'cancelled') {
          stopPolling();
        }
        renderWorkspace();
      } else if (prevStage === 'clips') {
        const stillRendering = snap.clips.some((c) => c.status === 'rendering');
        if (!stillRendering) {
          stopPolling();
          if (anyWasRendering) showToast('Klip selesai dirender ulang.');
          renderWorkspace();
        }
      }
    } catch (err) {
      stopPolling();
      if (state.studioStage === 'processing') {
        state.job.status = 'error';
        state.job.error = err.message;
        renderWorkspace();
      } else {
        showToast(err.message, { isError: true });
      }
    }
  }, 700);
}

async function startClippingFlow() {
  const inp = state.intake;
  const durPreset = DURATION_PRESETS.find((d) => d.key === inp.durationPreset) || DURATION_PRESETS[1];

  stopPolling();
  state.job = {
    jobId: null,
    status: 'uploading',
    stage: inp.sourceType === 'upload' ? 'upload' : 'intake',
    progress: 3,
    message: inp.sourceType === 'upload' ? 'Mengunggah video ke Colab L4...' : 'Mengirim link ke Colab L4...',
    error: '',
    language: inp.language,
    analyzer: '',
    source: {
      title: inp.sourceType === 'upload' ? inp.localFile?.name || 'Video Unggahan' : inp.videoUrl,
    },
    clips: [],
  };
  state.selectedClipId = null;
  state.clipDraft = null;
  setStudioStage('processing');

  try {
    let sourceId = '';
    if (inp.sourceType === 'upload') {
      const up = await uploadVideo(state.colab.url, state.colab.token, inp.localFile, (pct) => {
        state.job.progress = Math.round(pct * 0.22);
        state.job.message = `Mengunggah video (${Math.round(pct)}%)...`;
        renderWorkspace();
      });
      sourceId = up.source_id;
    }

    const started = await startClipJob(state.colab.url, state.colab.token, {
      source_type: inp.sourceType,
      video_url: inp.sourceType === 'url' ? inp.videoUrl.trim() : '',
      source_id: sourceId,
      clip_count: inp.clipCount,
      min_dur: durPreset.minDur,
      max_dur: durPreset.maxDur,
      framing: inp.framing,
      focus_prompt: (inp.focusPrompt || '').trim(),
      transcribe_mode: inp.transcribeMode || 'auto',
      subtitle_style: inp.subtitleStyle,
      show_subtitles: inp.showSubtitles,
      show_hook_title: inp.showHookTitle,
      language: inp.language,
      quality: inp.quality,
      gemini_api_key: inp.geminiApiKey.trim(),
    });

    state.job.jobId = started.job_id;
    state.job.status = 'queued';
    state.job.stage = 'intake';
    state.job.progress = inp.sourceType === 'upload' ? 24 : 5;
    state.job.message = 'Masuk antrean pemrosesan GPU L4...';
    renderWorkspace();
    startJobPolling();
  } catch (err) {
    state.job.status = 'error';
    state.job.error = err.message;
    state.job.message = 'Gagal memulai pemrosesan.';
    renderWorkspace();
    showToast(err.message, { isError: true });
  }
}

async function cancelActiveJob() {
  if (!state.job.jobId) {
    stopPolling();
    resetJobToIntake();
    return;
  }
  try {
    await cancelJob(state.colab.url, state.colab.token, state.job.jobId);
    stopPolling();
    state.job.status = 'cancelled';
    state.job.message = 'Dibatalkan oleh pengguna.';
    renderWorkspace();
  } catch (err) {
    showToast(err.message, { isError: true });
  }
}

async function handleRerenderClip(clipId, patch) {
  try {
    const res = await rerenderClip(state.colab.url, state.colab.token, state.job.jobId, clipId, patch);
    const idx = state.job.clips.findIndex((c) => c.clip_id === clipId);
    if (idx >= 0 && res.clip) {
      state.job.clips[idx] = res.clip;
    }
    showToast('Merender ulang klip di Colab L4...');
    renderWorkspace();
    startJobPolling();
  } catch (err) {
    showToast(err.message, { isError: true });
  }
}

async function handleCreateManualClip(payload) {
  try {
    const res = await createManualClip(state.colab.url, state.colab.token, state.job.jobId, payload);
    if (res.clip) {
      state.job.clips.push(res.clip);
      state.selectedClipId = res.clip.clip_id;
      state.clipDraft = null;
      applyJobSnapshot({ ...state.job, job_id: state.job.jobId });
    }
    showToast('Memotong & merender klip manual...');
    renderWorkspace();
    startJobPolling();
  } catch (err) {
    showToast(err.message, { isError: true });
  }
}

function openStudioView(opts = {}) {
  if (opts.sourceType) {
    state.intake.sourceType = opts.sourceType;
  }
  if (typeof opts.videoUrl === 'string' && opts.videoUrl.trim()) {
    state.intake.videoUrl = opts.videoUrl.trim();
    state.intake.sourceType = 'url';
  }
  setView('studio');
  if (window.location.hash !== '#studio') {
    window.location.hash = 'studio';
  }
  renderWorkspace();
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

updateColabStatus();
renderWorkspace();

subscribe((reason) => {
  if (reason === 'view') {
    const isStudio = state.view === 'studio';
    landingEl.hidden = isStudio;
    studioEl.hidden = !isStudio;
    if (isStudio) renderWorkspace();
    return;
  }
  if (reason === 'colab') {
    updateColabStatus();
    updateTopbarMeta();
    return;
  }
  if (reason === 'mobileTab') {
    updateMobileNav();
    return;
  }
  renderWorkspace();
});

studioEl.querySelector('#btn-go-home')?.addEventListener('click', openHomeView);
colabBtnEl.addEventListener('click', () => openColabDialog());
newVideoBtn.addEventListener('click', () => {
  stopPolling();
  resetJobToIntake();
});

studioEl.querySelectorAll('[data-mtab]').forEach((btn) => {
  btn.addEventListener('click', () => setMobileTab(btn.dataset.mtab));
});

// Initial route & Colab Magic Link auto-connect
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
