import { fetchColabStoryboard } from '../api/colabClient.js';
import { HEIGHT, SCENE_TYPES, WIDTH } from '../data/presets.js';
import { onFontsReady, renderFrameToCanvas, renderSceneThumbnailDataUrl } from '../engine/canvasRenderer.js';
import { estimateSceneDuration, getActiveScene, selectScene, state } from '../state/store.js';
import { closeDialogAnimated, openDialogModal } from './dialogs.js';
import { esc, svgClose, svgPause, svgPlay } from './icons.js';
import { showToast } from './toast.js';

let rafId = null;
let lastFrameTs = 0;

function formatSec(sec) {
  return `${Math.max(0, sec).toFixed(1).padStart(4, '0')}`;
}

export function mountPreviewStage(container) {
  container.innerHTML = `
    <div class="st-monitor-frame">
      <canvas id="studio-preview-canvas" width="${WIDTH}" height="${HEIGHT}"></canvas>
    </div>
    <div class="st-transport" role="group" aria-label="Kontrol preview">
      <button type="button" class="st-play-btn" id="btn-play-toggle" aria-label="Putar preview">
        ${svgPlay(9)}
      </button>
      <div class="st-scrub-wrap">
        <input type="range" class="range-input" id="scrub-timeline" min="0" max="100" step="0.5" value="40" aria-label="Posisi waktu preview" />
      </div>
      <span class="st-timecode" id="st-timecode">02.4 / 05.8</span>
      <span class="vr st-trans-vr" aria-hidden="true"></span>
      <button type="button" class="st-toggle-link" id="btn-toggle-safezone">Safe-Zone</button>
      <button type="button" class="st-toggle-link st-toggle-caption is-on" id="btn-toggle-subtitle">Caption</button>
      <button type="button" class="st-toggle-link st-toggle-storyboard" id="btn-open-storyboard">Storyboard</button>
    </div>
  `;

  const canvas = container.querySelector('#studio-preview-canvas');
  const playBtn = container.querySelector('#btn-play-toggle');
  const scrub = container.querySelector('#scrub-timeline');
  const timecode = container.querySelector('#st-timecode');
  const safeBtn = container.querySelector('#btn-toggle-safezone');
  const subBtn = container.querySelector('#btn-toggle-subtitle');
  const sbBtn = container.querySelector('#btn-open-storyboard');

  function getActiveDuration() {
    return estimateSceneDuration(getActiveScene(), state.project);
  }

  function updateControls() {
    const dur = getActiveDuration();
    const clamped = Math.max(0, Math.min(dur, state.playback.tLocal));
    state.playback.tLocal = clamped;
    const pct = dur > 0 ? (clamped / dur) * 100 : 0;
    scrub.value = String(pct);
    scrub.style.setProperty('--range-pct', `${pct}%`);
    timecode.textContent = `${formatSec(clamped)} / ${formatSec(dur)}`;
    playBtn.innerHTML = state.playback.playing ? svgPause(9) : svgPlay(9);
    playBtn.setAttribute('aria-label', state.playback.playing ? 'Jeda preview' : 'Putar preview');
    safeBtn.classList.toggle('is-on', state.playback.showSafeZone);
    subBtn.classList.toggle('is-on', state.playback.showSubtitle);
  }

  function draw() {
    const dur = getActiveDuration();
    // Inject local blob preview URL for media scene without polluting exported JSON
    const scene = state.project.scenes[state.selectedSceneIndex];
    const pending = state.pendingMedia.get(`scene:${state.selectedSceneIndex}`);
    if (scene && scene.type === 'media') {
      scene._preview_url = pending?.previewUrl || scene.image_url || '';
    }
    renderFrameToCanvas(canvas, state.project, state.selectedSceneIndex, {
      tLocal: state.playback.tLocal,
      sceneDur: dur,
      showSafeZone: state.playback.showSafeZone,
      showSubtitle: state.playback.showSubtitle,
      onAsyncLoad: () => draw(),
    });
    updateControls();
  }

  function tick(ts) {
    if (!state.playback.playing) {
      rafId = null;
      return;
    }
    if (!lastFrameTs) lastFrameTs = ts;
    const dt = (ts - lastFrameTs) / 1000;
    lastFrameTs = ts;
    const dur = getActiveDuration();
    state.playback.tLocal += dt;
    if (state.playback.tLocal >= dur) {
      if (state.selectedSceneIndex < state.project.scenes.length - 1) {
        state.selectedSceneIndex += 1;
        state.playback.tLocal = 0;
      } else {
        state.playback.tLocal = 0;
        state.playback.playing = false;
      }
    }
    draw();
    if (state.playback.playing) {
      rafId = requestAnimationFrame(tick);
    }
  }

  function togglePlay() {
    state.playback.playing = !state.playback.playing;
    if (state.playback.playing) {
      if (state.playback.tLocal >= getActiveDuration() - 0.1) state.playback.tLocal = 0;
      lastFrameTs = 0;
      rafId = requestAnimationFrame(tick);
    } else if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    updateControls();
  }

  playBtn.addEventListener('click', togglePlay);
  scrub.addEventListener('input', () => {
    const dur = getActiveDuration();
    state.playback.tLocal = (Number(scrub.value) / 100) * dur;
    draw();
  });
  safeBtn.addEventListener('click', () => {
    state.playback.showSafeZone = !state.playback.showSafeZone;
    draw();
  });
  subBtn.addEventListener('click', () => {
    state.playback.showSubtitle = !state.playback.showSubtitle;
    draw();
  });
  sbBtn.addEventListener('click', () => openStoryboardDialog());

  onFontsReady(draw);

  return { redraw: draw, togglePlay };
}

export function openStoryboardDialog() {
  const dialog = document.getElementById('storyboard-dialog');
  if (!dialog) return;

  let remoteBlobUrl = null;
  let showRemote = false;

  function renderLocal() {
    const cards = state.project.scenes
      .map((sc, i) => {
        const url = renderSceneThumbnailDataUrl(state.project, i, 270, 480, state.playback.showSafeZone);
        const lbl = SCENE_TYPES.find((t) => t.type === sc.type)?.label || sc.type;
        return `
          <button type="button" class="sb-card" data-sb-jump="${i}">
            <img src="${url}" alt="Preview scene ${i + 1}" />
            <div class="sb-caption">
              <span><strong class="mono">${String(i + 1).padStart(2, '0')}</strong> ${esc(lbl)}</span>
              <span class="mono">${estimateSceneDuration(sc, state.project)}d</span>
            </div>
          </button>
        `;
      })
      .join('');

    dialog.innerHTML = `
      <div class="modal-body">
        <div class="modal-head">
          <div>
            <h1 class="modal-title" id="storyboard-dialog-title">Storyboard Semua Scene</h1>
            <p class="modal-subtitle">
              ${showRemote ? 'Hasil render asli langsung dari engine Pillow di Google Colab.' : 'Preview instan di browser. Klik kartu untuk melompat ke scene tersebut.'}
            </p>
          </div>
          <button type="button" class="btn-icon" data-close-sb aria-label="Tutup">${svgClose()}</button>
        </div>
        ${
          showRemote && remoteBlobUrl
            ? `<img src="${remoteBlobUrl}" class="sb-remote-img" alt="Storyboard dari Google Colab" />`
            : `<div class="storyboard-grid">${cards}</div>`
        }
        <div class="modal-footer">
          <button type="button" class="btn btn-ghost" id="btn-sb-safezone">
            Safe-Zone: ${state.playback.showSafeZone ? 'Aktif' : 'Nonaktif'}
          </button>
          <div class="modal-footer-right">
            ${
              state.colab.connected
                ? `<button type="button" class="btn btn-secondary" id="btn-sb-colab">
                    ${showRemote ? 'Kembali ke Preview Browser' : 'Render Storyboard di Colab'}
                  </button>`
                : ''
            }
            <button type="button" class="btn btn-primary" data-close-sb>Selesai</button>
          </div>
        </div>
      </div>
    `;

    dialog.querySelectorAll('[data-close-sb]').forEach((b) =>
      b.addEventListener('click', () => {
        if (remoteBlobUrl) URL.revokeObjectURL(remoteBlobUrl);
        closeDialogAnimated(dialog);
      }),
    );

    dialog.querySelectorAll('[data-sb-jump]').forEach((b) =>
      b.addEventListener('click', () => {
        selectScene(Number(b.dataset.sbJump));
        closeDialogAnimated(dialog);
      }),
    );

    dialog.querySelector('#btn-sb-safezone')?.addEventListener('click', () => {
      state.playback.showSafeZone = !state.playback.showSafeZone;
      showRemote = false;
      renderLocal();
    });

    dialog.querySelector('#btn-sb-colab')?.addEventListener('click', async (e) => {
      if (showRemote) {
        showRemote = false;
        renderLocal();
        return;
      }
      const btn = e.currentTarget;
      btn.disabled = true;
      btn.textContent = 'Merender di Colab...';
      try {
        if (remoteBlobUrl) URL.revokeObjectURL(remoteBlobUrl);
        remoteBlobUrl = await fetchColabStoryboard(
          state.colab.url,
          state.colab.token,
          state.project,
          state.playback.showSafeZone,
        );
        showRemote = true;
        renderLocal();
      } catch (err) {
        btn.disabled = false;
        btn.textContent = 'Render Storyboard di Colab';
        showToast(err.message, { isError: true });
      }
    });
  }

  renderLocal();
  openDialogModal(dialog);
}
