import { buildAssetUrl, cancelJob, getJob, startRender, uploadMedia } from '../api/colabClient.js';
import { clone } from '../data/presets.js';
import { state, validateProjectLocal } from '../state/store.js';
import { openColabDialog } from './colabModal.js';
import { closeDialogAnimated, openDialogModal } from './dialogs.js';
import { esc, svgClose } from './icons.js';
import { showToast } from './toast.js';

let pollTimer = null;

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

function phaseState(currentStage, targetStage, isDone) {
  const order = ['uploading', 'queued', 'narration', 'audio', 'thumbnail', 'frames', 'done'];
  if (isDone) return 'is-done';
  const curIdx = order.indexOf(currentStage);
  const tgtIdx = order.indexOf(targetStage);
  if (curIdx > tgtIdx) return 'is-done';
  if (curIdx === tgtIdx) return 'is-active';
  return '';
}

export function openRenderDialog() {
  const dialog = document.getElementById('render-dialog');
  if (!dialog) return;

  function render() {
    const r = state.render;
    const c = state.colab;
    const valRes = validateProjectLocal(state.project);
    const isBusy = r.status === 'uploading' || r.status === 'queued' || r.status === 'running';
    const isDone = r.status === 'done' && r.result && r.jobId;

    const videoUrl = isDone ? buildAssetUrl(c.url, c.token, r.jobId, 'video') : '';
    const srtUrl = isDone ? buildAssetUrl(c.url, c.token, r.jobId, 'srt') : '';
    const thumbUrl = isDone ? buildAssetUrl(c.url, c.token, r.jobId, 'thumbnail') : '';

    dialog.innerHTML = `
      <div class="modal-body">
        <div class="modal-head">
          <div class="modal-title-row">
            <h1 class="modal-title" id="render-dialog-title">Render Video</h1>
            <span class="status-dot-label">
              <span class="status-dot${c.connected ? ' is-live' : ''}"></span>
              ${esc(c.connected ? `${c.info?.gpu_short ? `${c.info.gpu_short} · ` : ''}${c.info?.encoder || 'Colab Siap'}` : 'Belum terhubung')}
            </span>
          </div>
          <button type="button" class="btn-icon" data-close-render aria-label="Tutup">${svgClose()}</button>
        </div>

        <hr class="hr" />

        ${
          !c.connected
            ? `
          <div class="colab-strip" style="justify-content:space-between">
            <span style="color:var(--ink-sec)">Hubungkan Google Colab terlebih dahulu untuk merender video MP4.</span>
            <button type="button" class="btn btn-primary btn-sm" id="btn-go-colab">Hubungkan Colab</button>
          </div>`
            : ''
        }

        <div class="render-grid">
          <div class="render-col">
            <div class="field">
              <span class="field-label">Kualitas</span>
              <div class="quality-grid">
                <label class="quality-card${r.quality === 'hd' ? ' is-selected' : ''}">
                  <input type="radio" name="quality" value="hd"${r.quality === 'hd' ? ' checked' : ''}${isBusy ? ' disabled' : ''} />
                  <span class="quality-card-top"><span class="quality-radio"></span>HD</span>
                  <span class="quality-spec">1080×1920 · 30fps</span>
                </label>
                <label class="quality-card${r.quality === 'draft' ? ' is-selected' : ''}">
                  <input type="radio" name="quality" value="draft"${r.quality === 'draft' ? ' checked' : ''}${isBusy ? ' disabled' : ''} />
                  <span class="quality-card-top"><span class="quality-radio"></span>Draft</span>
                  <span class="quality-spec">720×1280 · 20fps</span>
                </label>
              </div>
            </div>

            <div class="field">
              <label class="field-label" for="render-filename">Nama file</label>
              <input class="input input-mono" id="render-filename" value="${esc(r.filename)}" placeholder="hana_video"${isBusy ? ' disabled' : ''} />
            </div>

            ${
              valRes.warnings.length
                ? `<div class="field-hint" style="color:var(--warning-quiet)">${esc(valRes.warnings[0])}${valRes.warnings.length > 1 ? ` (+${valRes.warnings.length - 1} lainnya)` : ''}</div>`
                : ''
            }

            <hr class="hr" />

            <div class="progress-box">
              <div class="progress-head">
                <strong>${
                  isDone
                    ? `Selesai dalam ${r.result.elapsed} detik`
                    : r.status === 'error'
                      ? 'Render gagal'
                      : r.status === 'cancelled'
                        ? 'Dibatalkan'
                        : isBusy
                          ? `${Math.round(r.progress)}%`
                          : 'Siap dirender'
                }</strong>
                <span>${isDone ? `${r.result.size_mb} MB` : esc(r.message || (c.connected ? `${state.project.scenes.length} scene` : ''))}</span>
              </div>
              <div class="progress-track">
                <div class="progress-fill" style="width:${isDone ? 100 : r.progress}%"></div>
              </div>
              <div class="phase-inline">
                <span class="${phaseState(r.stage, 'narration', isDone)}">${isDone || r.progress > 26 ? '✓ ' : ''}Narasi</span>
                <span>·</span>
                <span class="${phaseState(r.stage, 'audio', isDone)}">${isDone || r.progress > 36 ? '✓ ' : ''}Audio</span>
                <span>·</span>
                <span class="${phaseState(r.stage, 'frames', isDone)}">${isDone ? '✓ ' : ''}GPU</span>
                <span>·</span>
                <span class="${isDone ? 'is-done' : ''}">${isDone ? '✓ ' : ''}Export</span>
              </div>
              ${r.error ? `<div class="colab-strip is-error">${esc(r.error)}</div>` : ''}
            </div>

            ${
              isBusy
                ? `<button type="button" class="btn btn-secondary btn-full" id="btn-cancel-render">Batalkan Render</button>`
                : `<button type="button" class="btn ${isDone ? 'btn-secondary' : 'btn-primary'} btn-full" id="btn-start-render"${!c.connected ? ' disabled' : ''}>
                    ${isDone ? 'Render ulang' : 'Mulai Render'}
                  </button>`
            }
          </div>

          <div class="vr" aria-hidden="true"></div>

          <div class="render-col">
            ${
              isDone
                ? `
              <div class="output-previews">
                <video class="output-video" controls playsinline preload="metadata" src="${videoUrl}"></video>
                <div class="output-thumb-wrap">
                  <img class="output-thumb" src="${thumbUrl}" alt="Cover thumbnail" />
                  <span>Cover PNG</span>
                </div>
              </div>
              <pre class="srt-snippet">${esc(r.result.srt_preview || 'Subtitle .SRT siap diunduh.')}</pre>
              <div class="dl-row">
                <a class="btn btn-primary" href="${videoUrl}" download="${esc(r.result.filename)}">Download MP4</a>
                <a class="btn btn-secondary" href="${srtUrl}" download="${esc(r.filename)}.srt">.SRT</a>
                <a class="btn btn-secondary" href="${thumbUrl}" download="${esc(r.filename)}_thumb.png">PNG</a>
              </div>
            `
                : `
              <div class="output-placeholder">
                Hasil video MP4 9:16, cover PNG, dan subtitle karaoke .SRT akan muncul di sini setelah render selesai.
              </div>
            `
            }
          </div>
        </div>
      </div>
    `;

    dialog.querySelector('[data-close-render]')?.addEventListener('click', () => closeDialogAnimated(dialog));
    dialog.querySelector('#btn-go-colab')?.addEventListener('click', () => {
      closeDialogAnimated(dialog);
      openColabDialog();
    });

    dialog.querySelectorAll('input[name="quality"]').forEach((inp) =>
      inp.addEventListener('change', () => {
        state.render.quality = inp.value;
        render();
      }),
    );

    dialog.querySelector('#render-filename')?.addEventListener('input', (e) => {
      state.render.filename = e.target.value;
    });

    dialog.querySelector('#btn-cancel-render')?.addEventListener('click', async () => {
      if (!state.render.jobId) return;
      try {
        await cancelJob(state.colab.url, state.colab.token, state.render.jobId);
        stopPolling();
        state.render.status = 'cancelled';
        state.render.stage = 'cancelled';
        state.render.message = 'Dibatalkan';
        render();
      } catch (err) {
        showToast(err.message, { isError: true });
      }
    });

    dialog.querySelector('#btn-start-render')?.addEventListener('click', async () => {
      if (!state.colab.connected) return;
      stopPolling();

      const projectPayload = clone(state.project);
      // Strip transient browser-only preview URLs
      projectPayload.scenes.forEach((sc) => {
        delete sc._preview_url;
      });

      state.render.status = 'uploading';
      state.render.stage = 'uploading';
      state.render.progress = 2;
      state.render.error = '';
      state.render.result = null;
      state.render.message = 'Menyiapkan proyek...';
      render();

      try {
        // Upload any pending local image or BGM files to Colab first
        for (const [key, item] of state.pendingMedia.entries()) {
          if (key === 'bgm') {
            state.render.message = `Mengunggah musik ${item.name}...`;
            render();
            const up = await uploadMedia(state.colab.url, state.colab.token, item.file, 'audio');
            projectPayload.bgm_style = up.path;
          } else if (key.startsWith('scene:')) {
            const sIdx = Number(key.split(':')[1]);
            if (projectPayload.scenes[sIdx]) {
              state.render.message = `Mengunggah gambar ${item.name}...`;
              render();
              const up = await uploadMedia(state.colab.url, state.colab.token, item.file, 'image');
              projectPayload.scenes[sIdx].image_path = up.path;
            }
          }
        }

        const safeName = String(state.render.filename || 'hana_video').replace(/\.mp4$/i, '').trim() || 'hana_video';
        state.render.filename = safeName;

        const started = await startRender(
          state.colab.url,
          state.colab.token,
          projectPayload,
          state.render.quality,
          safeName,
        );
        state.render.jobId = started.job_id;
        state.render.status = 'queued';
        state.render.stage = 'queued';
        state.render.progress = 4;
        state.render.message = 'Masuk antrean render GPU...';
        render();

        pollTimer = setInterval(async () => {
          try {
            const job = await getJob(state.colab.url, state.colab.token, state.render.jobId);
            state.render.status = job.status;
            state.render.stage = job.stage;
            state.render.progress = job.progress;
            state.render.message = job.message;
            state.render.error = job.error || '';
            state.render.result = job.result || null;
            if (job.status === 'done' || job.status === 'error' || job.status === 'cancelled') {
              stopPolling();
              if (job.status === 'done') showToast('Render selesai. File siap diunduh.');
            }
            render();
          } catch (err) {
            stopPolling();
            state.render.status = 'error';
            state.render.error = err.message;
            render();
          }
        }, 700);
      } catch (err) {
        state.render.status = 'error';
        state.render.error = err.message;
        render();
        showToast(err.message, { isError: true });
      }
    });
  }

  render();
  openDialogModal(dialog);
}
