import { buildClipAssetUrl } from '../api/colabClient.js';
import {
  FRAMING_OPTIONS,
  QUALITY_OPTIONS,
  SUBTITLE_POSITIONS,
  SUBTITLE_STYLES,
  formatTimecode,
} from '../data/config.js';
import {
  getSelectedClip,
  isClipDraftDirty,
  selectClip,
  setInspectorTab,
  state,
  toggleSafeZone,
} from '../state/store.js';
import { closeDialogAnimated, openDialogModal } from './dialogs.js';
import { esc, svgClose, svgDownload, svgPlus, svgRefresh, svgSparkle } from './icons.js';
import { showToast } from './toast.js';

function framingShort(key) {
  if (key === 'blur_fit') return 'Blur Fit';
  if (key === 'dual_split') return 'Dual Split';
  if (key === 'auto') return 'Auto';
  return 'Face-Track';
}

export function renderClipsWorkbench(container, { onRerenderClip, onCreateManualClip }) {
  const clips = state.job.clips;
  const clip = getSelectedClip();
  const draft = state.clipDraft;
  const tab = state.inspectorTab;
  const dirty = isClipDraftDirty();
  const isRendering = clip?.status === 'rendering';
  const maxDur = Math.max(10, Number(state.job.source?.duration || 3600));

  const previewUrl =
    clip && clip.status === 'done'
      ? buildClipAssetUrl(state.colab.url, state.colab.token, state.job.jobId, clip.clip_id, 'preview', clip.version)
      : '';
  const videoUrl =
    clip && clip.status === 'done'
      ? buildClipAssetUrl(state.colab.url, state.colab.token, state.job.jobId, clip.clip_id, 'video', clip.version)
      : '';
  const srtUrl =
    clip && clip.status === 'done'
      ? buildClipAssetUrl(state.colab.url, state.colab.token, state.job.jobId, clip.clip_id, 'srt', clip.version)
      : '';
  const thumbUrl =
    clip && clip.status === 'done'
      ? buildClipAssetUrl(state.colab.url, state.colab.token, state.job.jobId, clip.clip_id, 'thumbnail', clip.version)
      : '';

  const listHtml = clips
    .map((c) => {
      const active = clip && c.clip_id === clip.clip_id;
      const statusLabel =
        c.status === 'rendering' ? 'Merender...' : c.status === 'error' ? 'Gagal' : `${formatTimecode(c.duration)}`;
      const badgeKey = c.resolved_framing || c.framing;
      return `
        <button type="button" class="clip-row${active ? ' is-selected' : ''}" data-clip-id="${esc(c.clip_id)}" aria-current="${active ? 'true' : 'false'}">
          <div class="clip-row-top">
            <span class="clip-row-left">
              <span class="mono clip-rank">#${c.rank}</span>
              <span class="clip-score-pill">${svgSparkle(10)} ${c.viral_score}</span>
              <span class="clip-framing-tag">${esc(framingShort(badgeKey))}</span>
            </span>
            <span class="mono clip-dur${c.status === 'error' ? ' is-err' : ''}">${esc(statusLabel)}</span>
          </div>
          <div class="clip-row-title">${esc(c.title)}</div>
          <div class="clip-row-range mono">${formatTimecode(c.start)} – ${formatTimecode(c.end)}</div>
        </button>
      `;
    })
    .join('');

  const hookInspectorHtml =
    clip && draft
      ? `
      <div class="viral-reason-card">
        <div class="viral-reason-head">
          <span class="clip-score-pill">${svgSparkle(11)} Skor Viral ${clip.viral_score}</span>
          <span class="mono" style="font-size:10.5px;color:var(--ink-muted)">${esc(clip.analyzer === 'local_l4_scorer' ? 'L4 Scorer' : clip.analyzer === 'manual' ? 'Manual' : 'Gemini AI')}</span>
        </div>
        <p>${esc(clip.reason || 'Potongan otomatis berdasarkan kekuatan hook & energi audio.')}</p>
        ${clip.hashtags?.length ? `<div class="viral-tags mono">${esc(clip.hashtags.join(' '))}</div>` : ''}
      </div>

      <div class="field">
        <label class="field-label" for="clip-title-input">Judul Hook</label>
        <input class="input" id="clip-title-input" value="${esc(draft.title)}" maxlength="80" placeholder="Judul singkat yang memicu penasaran" />
      </div>

      <div class="field">
        <label class="field-label" for="clip-hook-input">Kalimat Pembuka</label>
        <textarea class="textarea" id="clip-hook-input" rows="2" maxlength="140">${esc(draft.hook_line)}</textarea>
      </div>

      <div class="st-two-col">
        <div class="field">
          <label class="field-label" for="clip-start-input">Mulai (detik)</label>
          <input class="input input-mono" id="clip-start-input" type="number" min="0" max="${maxDur}" step="0.5" value="${draft.start}" />
        </div>
        <div class="field">
          <label class="field-label" for="clip-end-input">Selesai (detik)</label>
          <input class="input input-mono" id="clip-end-input" type="number" min="3" max="${maxDur}" step="0.5" value="${draft.end}" />
        </div>
      </div>

      ${
        clip.srt_preview
          ? `
        <div class="field">
          <span class="field-label">Cuplikan Transkrip (.SRT)</span>
          <pre class="srt-snippet">${esc(clip.srt_preview)}</pre>
        </div>`
          : ''
      }
    `
      : '';

  const styleInspectorHtml =
    clip && draft
      ? `
      <div class="field">
        <span class="field-label">Framing 9:16</span>
        <div class="framing-cards">
          ${FRAMING_OPTIONS.map(
            (f) => `
            <button type="button" class="framing-card${draft.framing === f.key ? ' is-selected' : ''}" data-pick-framing="${f.key}">
              <strong>${esc(f.shortLabel)}</strong>
              <span>${esc(f.desc)}</span>
            </button>`,
          ).join('')}
        </div>
      </div>

      <hr class="hr" />

      <label class="switch-row">
        <span class="switch-copy">
          <span class="switch-title">Tampilkan subtitle karaoke</span>
          <span class="switch-desc">Bakar subtitle langsung ke video MP4</span>
        </span>
        <span class="switch">
          <input type="checkbox" id="clip-show-subs"${draft.show_subtitles ? ' checked' : ''} />
          <span class="switch-track"></span>
        </span>
      </label>

      <div class="field">
        <label class="field-label" for="clip-sub-style">Gaya Subtitle</label>
        <select class="select" id="clip-sub-style">
          ${SUBTITLE_STYLES.map((s) => `<option value="${s.key}"${draft.subtitle_style === s.key ? ' selected' : ''}>${esc(s.label)}</option>`).join('')}
        </select>
      </div>

      <div class="field">
        <label class="field-label" for="clip-sub-pos">Posisi Subtitle</label>
        <select class="select" id="clip-sub-pos">
          ${SUBTITLE_POSITIONS.map((p) => `<option value="${p.key}"${draft.subtitle_pos === p.key ? ' selected' : ''}>${esc(p.label)}</option>`).join('')}
        </select>
      </div>

      <label class="switch-row">
        <span class="switch-copy">
          <span class="switch-title">Tampilkan judul hook di atas</span>
          <span class="switch-desc">Muncul selama 3,5 detik pertama</span>
        </span>
        <span class="switch">
          <input type="checkbox" id="clip-show-hook"${draft.show_hook_title ? ' checked' : ''} />
          <span class="switch-track"></span>
        </span>
      </label>

      <div class="field">
        <label class="field-label" for="clip-quality">Kualitas Render</label>
        <select class="select" id="clip-quality">
          ${QUALITY_OPTIONS.map((q) => `<option value="${q.key}"${draft.quality === q.key ? ' selected' : ''}>${esc(q.label)}</option>`).join('')}
        </select>
      </div>
    `
      : '';

  container.innerHTML = `
    <div class="st-body clips-body">
      <aside class="st-sidebar" aria-label="Daftar klip hasil">
        <div class="st-sidebar-hdr">
          <div class="st-sidebar-title">Klip Viral <span>${clips.length}</span></div>
          <button type="button" class="btn-icon btn-icon-bordered" id="btn-manual-clip" title="Potong klip manual" aria-label="Tambah klip manual">
            ${svgPlus(11)}
          </button>
        </div>
        <div class="st-scene-list">${listHtml}</div>
      </aside>

      <main class="st-stage" aria-label="Preview klip 9:16">
        <div class="st-monitor-frame clip-monitor-frame">
          ${
            clip?.status === 'done'
              ? `<video id="clip-video-player" src="${previewUrl}" poster="${thumbUrl}" controls playsinline preload="auto"></video>`
              : clip?.status === 'rendering'
                ? `<div class="clip-monitor-state"><span class="status-dot is-live"></span><span>Merender klip ${esc(framingShort(clip.framing))}...</span></div>`
                : `<div class="clip-monitor-state is-error"><span>${esc(clip?.error || 'Klip belum tersedia.')}</span></div>`
          }
          ${
            state.showSafeZone
              ? `
            <div class="safezone-overlay" aria-hidden="true">
              <div class="sz-top">AREA UI ATAS</div>
              <div class="sz-right">TOMBOL</div>
              <div class="sz-bottom">AREA CAPTION TIKTOK / REELS / SHORTS</div>
            </div>`
              : ''
          }
        </div>

        <div class="st-transport clip-transport" role="group" aria-label="Aksi klip">
          <span class="st-timecode">${clip ? `${formatTimecode(clip.duration)} · ${clip.size_mb ? `${clip.size_mb} MB` : esc(clip.encoder || 'MP4')}` : '—'}</span>
          <span class="vr st-trans-vr" aria-hidden="true"></span>
          <button type="button" class="st-toggle-link${state.showSafeZone ? ' is-on' : ''}" id="btn-clip-safezone">Safe-Zone</button>
          ${
            clip?.status === 'done'
              ? `
            <span class="vr st-trans-vr" aria-hidden="true"></span>
            <a class="st-dl-link" href="${srtUrl}" download="${esc(clip.title || 'hana_clip')}.srt">.SRT</a>
            <a class="st-dl-link" href="${thumbUrl}" download="${esc(clip.title || 'hana_clip')}_thumb.png">PNG</a>
            <a class="btn btn-primary btn-sm" href="${videoUrl}" download="${esc(clip.title || 'hana_clip')}.mp4">${svgDownload(12)} MP4</a>`
              : ''
          }
        </div>
      </main>

      <aside class="st-inspector" aria-label="Panel edit klip">
        <div class="st-tabs" role="tablist">
          <button type="button" class="st-tab${tab === 'hook' ? ' is-active' : ''}" role="tab" aria-selected="${tab === 'hook'}" data-ctab="hook">Detail &amp; Hook</button>
          <button type="button" class="st-tab${tab === 'style' ? ' is-active' : ''}" role="tab" aria-selected="${tab === 'style'}" data-ctab="style">Framing &amp; Subtitle</button>
        </div>
        <div class="st-inspector-scroll">
          ${tab === 'hook' ? hookInspectorHtml : styleInspectorHtml}
        </div>
        <div class="st-inspector-footer">
          <button type="button" class="btn btn-primary btn-full" id="btn-rerender-clip"${!dirty || isRendering ? ' disabled' : ''}>
            ${svgRefresh(12)} ${isRendering ? 'Sedang Merender Ulang...' : dirty ? 'Render Ulang Klip Ini' : 'Tidak Ada Perubahan'}
          </button>
        </div>
      </aside>
    </div>
  `;

  const syncDirtyButton = () => {
    const btn = container.querySelector('#btn-rerender-clip');
    if (!btn || isRendering) return;
    const nowDirty = isClipDraftDirty();
    btn.disabled = !nowDirty;
    btn.innerHTML = `${svgRefresh(12)} ${nowDirty ? 'Render Ulang Klip Ini' : 'Tidak Ada Perubahan'}`;
  };

  container.querySelectorAll('[data-clip-id]').forEach((btn) => {
    btn.addEventListener('click', () => selectClip(btn.dataset.clipId));
  });

  container.querySelector('#btn-manual-clip')?.addEventListener('click', () => {
    openManualClipDialog({ onCreateManualClip });
  });

  container.querySelector('#btn-clip-safezone')?.addEventListener('click', toggleSafeZone);

  const playerEl = container.querySelector('#clip-video-player');
  if (playerEl && previewUrl && videoUrl) {
    playerEl.addEventListener('error', () => {
      if (playerEl.dataset.fallbackTried === '1') return;
      playerEl.dataset.fallbackTried = '1';
      playerEl.src = videoUrl;
      playerEl.load();
    });
  }

  container.querySelectorAll('[data-ctab]').forEach((btn) => {
    btn.addEventListener('click', () => setInspectorTab(btn.dataset.ctab));
  });

  if (draft) {
    container.querySelector('#clip-title-input')?.addEventListener('input', (e) => {
      draft.title = e.target.value;
      syncDirtyButton();
    });
    container.querySelector('#clip-hook-input')?.addEventListener('input', (e) => {
      draft.hook_line = e.target.value;
      syncDirtyButton();
    });
    container.querySelector('#clip-start-input')?.addEventListener('input', (e) => {
      draft.start = Number(e.target.value || 0);
      syncDirtyButton();
    });
    container.querySelector('#clip-end-input')?.addEventListener('input', (e) => {
      draft.end = Number(e.target.value || 0);
      syncDirtyButton();
    });

    container.querySelectorAll('[data-pick-framing]').forEach((btn) => {
      btn.addEventListener('click', () => {
        draft.framing = btn.dataset.pickFraming;
        renderClipsWorkbench(container, { onRerenderClip, onCreateManualClip });
      });
    });

    container.querySelector('#clip-show-subs')?.addEventListener('change', (e) => {
      draft.show_subtitles = e.target.checked;
      syncDirtyButton();
    });
    container.querySelector('#clip-sub-style')?.addEventListener('change', (e) => {
      draft.subtitle_style = e.target.value;
      syncDirtyButton();
    });
    container.querySelector('#clip-sub-pos')?.addEventListener('change', (e) => {
      draft.subtitle_pos = e.target.value;
      syncDirtyButton();
    });
    container.querySelector('#clip-show-hook')?.addEventListener('change', (e) => {
      draft.show_hook_title = e.target.checked;
      syncDirtyButton();
    });
    container.querySelector('#clip-quality')?.addEventListener('change', (e) => {
      draft.quality = e.target.value;
      syncDirtyButton();
    });

    container.querySelector('#btn-rerender-clip')?.addEventListener('click', () => {
      if (Number(draft.end) - Number(draft.start) < 3) {
        showToast('Durasi klip minimal 3 detik.', { isError: true });
        return;
      }
      onRerenderClip(clip.clip_id, {
        title: draft.title.trim(),
        hook_line: draft.hook_line.trim(),
        start: Number(draft.start),
        end: Number(draft.end),
        framing: draft.framing,
        subtitle_style: draft.subtitle_style,
        subtitle_pos: draft.subtitle_pos,
        show_subtitles: Boolean(draft.show_subtitles),
        show_hook_title: Boolean(draft.show_hook_title),
        quality: draft.quality,
      });
    });
  }
}

export function openManualClipDialog({ onCreateManualClip }) {
  const dialog = document.getElementById('manual-clip-dialog');
  if (!dialog) return;
  const maxDur = Math.max(10, Number(state.job.source?.duration || 3600));
  const defaultEnd = Math.min(maxDur, 35);

  dialog.innerHTML = `
    <form class="modal-body" id="manual-clip-form">
      <div class="modal-head">
        <div>
          <h1 class="modal-title" id="manual-clip-title">Tambah Klip Manual</h1>
          <p class="modal-subtitle">Potong rentang waktu tertentu langsung dari video sumber (${formatTimecode(maxDur)}).</p>
        </div>
        <button type="button" class="btn-icon" data-close-manual aria-label="Tutup">${svgClose()}</button>
      </div>

      <div class="field">
        <label class="field-label" for="mc-title">Judul Hook</label>
        <input class="input" id="mc-title" required placeholder="Misal: Bagian paling mengejutkan" value="Klip Pilihan Manual" />
      </div>

      <div class="st-two-col">
        <div class="field">
          <label class="field-label" for="mc-start">Mulai (detik)</label>
          <input class="input input-mono" id="mc-start" type="number" min="0" max="${maxDur}" step="0.5" value="0" />
        </div>
        <div class="field">
          <label class="field-label" for="mc-end">Selesai (detik)</label>
          <input class="input input-mono" id="mc-end" type="number" min="3" max="${maxDur}" step="0.5" value="${defaultEnd}" />
        </div>
      </div>

      <div class="st-two-col">
        <div class="field">
          <label class="field-label" for="mc-framing">Framing 9:16</label>
          <select class="select" id="mc-framing">
            ${FRAMING_OPTIONS.map((f) => `<option value="${f.key}">${esc(f.shortLabel)}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label class="field-label" for="mc-sub">Gaya Subtitle</label>
          <select class="select" id="mc-sub">
            ${SUBTITLE_STYLES.map((s) => `<option value="${s.key}">${esc(s.label)}</option>`).join('')}
          </select>
        </div>
      </div>

      <div class="modal-footer">
        <button type="button" class="btn btn-secondary" data-close-manual>Batal</button>
        <button type="submit" class="btn btn-primary">Potong &amp; Render</button>
      </div>
    </form>
  `;

  dialog.querySelectorAll('[data-close-manual]').forEach((b) =>
    b.addEventListener('click', () => closeDialogAnimated(dialog)),
  );

  dialog.querySelector('#manual-clip-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const st = Number(dialog.querySelector('#mc-start').value || 0);
    const en = Number(dialog.querySelector('#mc-end').value || 0);
    if (en - st < 3) {
      showToast('Durasi klip manual minimal 3 detik.', { isError: true });
      return;
    }
    onCreateManualClip({
      title: dialog.querySelector('#mc-title').value.trim(),
      start: st,
      end: en,
      framing: dialog.querySelector('#mc-framing').value,
      subtitle_style: dialog.querySelector('#mc-sub').value,
      show_subtitles: true,
      show_hook_title: Boolean(state.intake.showHookTitle),
      quality: state.intake.quality || 'hd',
    });
    closeDialogAnimated(dialog);
  });

  openDialogModal(dialog);
}
