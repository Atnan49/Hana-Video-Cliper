import { state } from '../state/store.js';
import { esc } from './icons.js';

const STAGE_ORDER = [
  { key: 'intake', label: 'Ambil Video' },
  { key: 'transcribe', label: 'Transkrip L4' },
  { key: 'analyze', label: 'Cari Momen Viral' },
  { key: 'render', label: 'Framing 9:16' },
  { key: 'done', label: 'Siap Unduh' },
];

function stageStatus(currentStage, targetKey) {
  const mapped = currentStage === 'upload' ? 'intake' : currentStage;
  const curIdx = STAGE_ORDER.findIndex((s) => s.key === mapped);
  const tgtIdx = STAGE_ORDER.findIndex((s) => s.key === targetKey);
  if (curIdx > tgtIdx) return 'is-done';
  if (curIdx === tgtIdx) return 'is-active';
  return '';
}

export function renderProcessingView(container, { onCancel, onBackToIntake, onRetry }) {
  const j = state.job;
  const isError = j.status === 'error';
  const isCancelled = j.status === 'cancelled';
  const srcLabel =
    j.source?.title ||
    (state.intake.sourceType === 'upload' ? state.intake.localFile?.name : state.intake.videoUrl) ||
    'Video Sumber';

  container.innerHTML = `
    <div class="processing-shell">
      <div class="processing-card">
        <div class="processing-eyebrow mono">
          <span class="status-dot${!isError && !isCancelled ? ' is-live' : ''}"></span>
          <span>${isError ? 'Gagal memproses' : isCancelled ? 'Dibatalkan' : `Memproses di Colab ${esc(state.colab.info?.gpu_short || 'L4')}`}</span>
        </div>

        <h1 class="processing-title">${esc(srcLabel)}</h1>

        <div class="progress-box">
          <div class="progress-head">
            <strong>${isError ? 'Terjadi kendala' : isCancelled ? 'Proses dihentikan' : `${Math.round(j.progress)}%`}</strong>
            <span>${esc(j.message || 'Menyiapkan...')}</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" style="width:${isError || isCancelled ? j.progress : Math.max(3, j.progress)}%"></div>
          </div>
        </div>

        <div class="phase-inline">
          ${STAGE_ORDER.map((s, idx) => {
            const cls = stageStatus(j.stage, s.key);
            return `${idx > 0 ? '<span>·</span>' : ''}<span class="${cls}">${cls === 'is-done' ? '✓ ' : ''}${esc(s.label)}</span>`;
          }).join('')}
        </div>

        ${j.error ? `<div class="colab-strip is-error">${esc(j.error)}</div>` : ''}

        <div class="processing-actions">
          ${
            isError || isCancelled
              ? `
            <button type="button" class="btn btn-secondary" id="btn-proc-back">Kembali</button>
            <button type="button" class="btn btn-primary" id="btn-proc-retry">Coba Lagi</button>`
              : `<button type="button" class="btn btn-secondary" id="btn-proc-cancel">Batalkan</button>`
          }
        </div>
      </div>
    </div>
  `;

  container.querySelector('#btn-proc-cancel')?.addEventListener('click', onCancel);
  container.querySelector('#btn-proc-back')?.addEventListener('click', onBackToIntake);
  container.querySelector('#btn-proc-retry')?.addEventListener('click', onRetry);
}
