import {
  BGM_OPTIONS,
  SCENE_TYPES,
  SUBTITLE_STYLES,
  THEMES,
  TRANSITIONS,
  VOICES,
  rgbCss,
} from '../data/presets.js';
import {
  changeSceneType,
  countWords,
  deleteScene,
  duplicateScene,
  estimateSceneDuration,
  getActiveScene,
  mutateProject,
  setInspectorTab,
  state,
} from '../state/store.js';
import { esc, svgDown, svgPlus, svgTrash, svgUp } from './icons.js';
import { showToast } from './toast.js';

function renderSceneForm(scene, idx) {
  const typeOptions = SCENE_TYPES.map(
    (t) => `<option value="${t.type}"${t.type === scene.type ? ' selected' : ''}>${esc(t.label)} — ${esc(t.desc.replace(/\.$/, ''))}</option>`,
  ).join('');

  let specific = '';

  if (scene.type === 'hook') {
    specific = `
      <div class="field">
        <label class="field-label" for="sc-badge">Badge</label>
        <input class="input" id="sc-badge" data-field="badge" value="${esc(scene.badge || '')}" placeholder="EDISI SPESIAL" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-title">Judul</label>
        <textarea class="textarea" id="sc-title" data-field="title" rows="2">${esc(scene.title || '')}</textarea>
      </div>
      <div class="field">
        <label class="field-label" for="sc-subtitle">Subjudul</label>
        <textarea class="textarea" id="sc-subtitle" data-field="subtitle" rows="3">${esc(scene.subtitle || '')}</textarea>
      </div>
    `;
  } else if (scene.type === 'stat') {
    const ringPct = Math.round(Number(scene.ring_progress ?? 0.78) * 100);
    specific = `
      <div class="field">
        <label class="field-label" for="sc-badge">Badge</label>
        <input class="input" id="sc-badge" data-field="badge" value="${esc(scene.badge || '')}" />
      </div>
      <div class="st-two-col">
        <div class="field">
          <label class="field-label" for="sc-val">Nilai Angka</label>
          <input class="input input-mono" id="sc-val" type="number" step="any" data-field="value" data-num="true" value="${esc(scene.value ?? 80)}" />
        </div>
        <div class="field">
          <label class="field-label" for="sc-suffix">Suffix / Satuan</label>
          <input class="input input-mono" id="sc-suffix" data-field="suffix" value="${esc(scene.suffix || '')}" placeholder="%" />
        </div>
      </div>
      <div class="range-row">
        <div class="field-head">
          <label class="field-label" for="sc-ring">Progres Ring</label>
          <span class="field-meta" id="sc-ring-val">${ringPct}%</span>
        </div>
        <input class="range-input" id="sc-ring" type="range" min="0" max="100" value="${ringPct}" style="--range-pct:${ringPct}%" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-unit">Label Unit</label>
        <input class="input" id="sc-unit" data-field="unit_label" value="${esc(scene.unit_label || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-title">Judul Kartu</label>
        <input class="input" id="sc-title" data-field="title" value="${esc(scene.title || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-desc">Deskripsi</label>
        <textarea class="textarea" id="sc-desc" data-field="description" rows="2">${esc(scene.description || '')}</textarea>
      </div>
    `;
  } else if (scene.type === 'bullets' || scene.type === 'timeline') {
    const isTl = scene.type === 'timeline';
    const items = scene.items || [];
    const cards = items
      .map(
        (it, i) => `
          <div class="item-editor-card">
            <div class="item-editor-head">
              <span>${String(i + 1).padStart(2, '0')} ${isTl ? 'Tahap' : 'Poin'}</span>
              <span class="item-editor-btns">
                ${i > 0 ? `<button type="button" class="btn-icon" style="width:22px;height:22px" data-item-up="${i}" aria-label="Naikkan item">${svgUp()}</button>` : ''}
                ${i < items.length - 1 ? `<button type="button" class="btn-icon" style="width:22px;height:22px" data-item-down="${i}" aria-label="Turunkan item">${svgDown()}</button>` : ''}
                ${items.length > 1 ? `<button type="button" class="btn-icon" style="width:22px;height:22px" data-item-del="${i}" aria-label="Hapus item">${svgTrash()}</button>` : ''}
              </span>
            </div>
            <div class="st-two-col">
              <input class="input input-mono" style="height:32px" placeholder="${isTl ? 'Tahun' : 'Tag'}" data-item-idx="${i}" data-item-key="${isTl ? 'year' : 'tag'}" value="${esc(isTl ? it.year || '' : it.tag || '')}" />
              <input class="input" style="height:32px" placeholder="${isTl ? 'Label' : 'Judul'}" data-item-idx="${i}" data-item-key="${isTl ? 'label' : 'title'}" value="${esc(isTl ? it.label || '' : it.title || '')}" />
            </div>
            <input class="input" style="height:32px" placeholder="Deskripsi singkat" data-item-idx="${i}" data-item-key="desc" value="${esc(it.desc || '')}" />
          </div>
        `,
      )
      .join('');

    specific = `
      <div class="field">
        <label class="field-label" for="sc-badge">Badge</label>
        <input class="input" id="sc-badge" data-field="badge" value="${esc(scene.badge || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-title">Judul</label>
        <input class="input" id="sc-title" data-field="title" value="${esc(scene.title || '')}" />
      </div>
      <div class="field">
        <div class="field-head">
          <span class="field-label">${isTl ? 'Tahap Linimasa' : 'Daftar Poin'}</span>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-add-item">${svgPlus(10)} Tambah</button>
        </div>
        <div class="items-editor">${cards}</div>
      </div>
    `;
  } else if (scene.type === 'compare') {
    const left = scene.left || { tag: 'DULU', title: '', desc: '' };
    const right = scene.right || { tag: 'SEKARANG', title: '', desc: '' };
    specific = `
      <div class="field">
        <label class="field-label" for="sc-badge">Badge</label>
        <input class="input" id="sc-badge" data-field="badge" value="${esc(scene.badge || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-title">Judul</label>
        <input class="input" id="sc-title" data-field="title" value="${esc(scene.title || '')}" />
      </div>
      <div class="item-editor-card">
        <div class="item-editor-head"><span>Kartu Atas (Sebelum)</span></div>
        <input class="input" style="height:32px" placeholder="Tag (mis. DULU)" data-side="left" data-side-key="tag" value="${esc(left.tag || '')}" />
        <input class="input" style="height:32px" placeholder="Judul" data-side="left" data-side-key="title" value="${esc(left.title || '')}" />
        <textarea class="textarea" style="min-height:54px" placeholder="Deskripsi" data-side="left" data-side-key="desc">${esc(left.desc || '')}</textarea>
      </div>
      <div class="item-editor-card">
        <div class="item-editor-head"><span>Kartu Bawah (Sesudah)</span></div>
        <input class="input" style="height:32px" placeholder="Tag (mis. SEKARANG)" data-side="right" data-side-key="tag" value="${esc(right.tag || '')}" />
        <input class="input" style="height:32px" placeholder="Judul" data-side="right" data-side-key="title" value="${esc(right.title || '')}" />
        <textarea class="textarea" style="min-height:54px" placeholder="Deskripsi" data-side="right" data-side-key="desc">${esc(right.desc || '')}</textarea>
      </div>
    `;
  } else if (scene.type === 'quote') {
    specific = `
      <div class="field">
        <label class="field-label" for="sc-badge">Badge</label>
        <input class="input" id="sc-badge" data-field="badge" value="${esc(scene.badge || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-quote">Isi Kutipan</label>
        <textarea class="textarea" id="sc-quote" data-field="quote" rows="4">${esc(scene.quote || '')}</textarea>
      </div>
      <div class="field">
        <label class="field-label" for="sc-author">Nama Tokoh</label>
        <input class="input" id="sc-author" data-field="author" value="${esc(scene.author || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-role">Peran / Tahun</label>
        <input class="input" id="sc-role" data-field="role" value="${esc(scene.role || '')}" />
      </div>
    `;
  } else if (scene.type === 'media') {
    const pending = state.pendingMedia.get(`scene:${idx}`);
    specific = `
      <div class="field">
        <label class="field-label" for="sc-badge">Badge</label>
        <input class="input" id="sc-badge" data-field="badge" value="${esc(scene.badge || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-title">Judul</label>
        <input class="input" id="sc-title" data-field="title" value="${esc(scene.title || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-img-url">URL Gambar</label>
        <input class="input input-mono" id="sc-img-url" data-field="image_url" placeholder="https://..." value="${esc(scene.image_url || '')}" />
      </div>
      <div class="field">
        <span class="field-label">Atau Unggah dari Perangkat</span>
        <div class="file-upload-row">
          <span class="file-upload-name">${esc(pending ? pending.name : scene.image_path ? scene.image_path.split('/').pop() : 'Belum ada file dipilih')}</span>
          <label class="btn btn-secondary btn-sm" style="cursor:pointer">
            Pilih Gambar
            <input type="file" id="sc-img-file" accept=".jpg,.jpeg,.png,.webp" class="visually-hidden" />
          </label>
        </div>
        <span class="field-hint">Otomatis diunggah ke Google Colab saat render dimulai.</span>
      </div>
      <div class="field">
        <label class="field-label" for="sc-caption">Keterangan Bawah</label>
        <textarea class="textarea" id="sc-caption" data-field="caption" rows="2">${esc(scene.caption || '')}</textarea>
      </div>
    `;
  } else if (scene.type === 'cta') {
    specific = `
      <div class="field">
        <label class="field-label" for="sc-badge">Badge</label>
        <input class="input" id="sc-badge" data-field="badge" value="${esc(scene.badge || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-title">Judul Ajakan</label>
        <textarea class="textarea" id="sc-title" data-field="title" rows="2">${esc(scene.title || '')}</textarea>
      </div>
      <div class="field">
        <label class="field-label" for="sc-subtitle">Subjudul</label>
        <textarea class="textarea" id="sc-subtitle" data-field="subtitle" rows="2">${esc(scene.subtitle || '')}</textarea>
      </div>
      <div class="field">
        <label class="field-label" for="sc-btn">Teks Tombol</label>
        <input class="input" id="sc-btn" data-field="button_text" value="${esc(scene.button_text || '')}" />
      </div>
      <div class="field">
        <label class="field-label" for="sc-handle">Handle / Catatan</label>
        <input class="input" id="sc-handle" data-field="handle" value="${esc(scene.handle || '')}" />
      </div>
    `;
  }

  const wc = countWords(scene.narration);
  const est = estimateSceneDuration(scene, state.project);

  return `
    <div class="field">
      <label class="field-label" for="sc-type">Template</label>
      <select class="select" id="sc-type">${typeOptions}</select>
    </div>
    ${specific}
    <div class="field">
      <div class="field-head">
        <label class="field-label" for="sc-narration">Narasi</label>
        <span class="field-meta${wc > 45 ? ' is-warn' : ''}" id="sc-narr-meta">${wc} kata · ${est}d</span>
      </div>
      <textarea class="textarea" id="sc-narration" data-field="narration" rows="4" placeholder="Teks yang dibacakan narator AI (edge-tts)...">${esc(scene.narration || '')}</textarea>
    </div>
  `;
}

function renderStyleForm() {
  const p = state.project;
  const themeChips = Object.entries(THEMES)
    .map(
      ([key, th]) => `
        <button type="button" class="theme-chip${p.theme === key ? ' is-active' : ''}" data-theme="${key}">
          <span class="theme-chip-box" style="background:linear-gradient(180deg, ${rgbCss(th.bg_top)}, ${rgbCss(th.bg_bottom)})">
            <span class="theme-chip-dot" style="background:${rgbCss(th.accent)}"></span>
          </span>
          <span class="theme-chip-label">${esc(th.label)}</span>
        </button>
      `,
    )
    .join('');

  const voiceOptions = VOICES.map(
    (v) => `<option value="${v.key}"${p.voice === v.key ? ' selected' : ''}>${esc(v.label)}</option>`,
  ).join('');

  const rateVal = Math.max(-10, Math.min(25, Number.parseInt(p.voice_rate || '8', 10) || 0));
  const ratePct = ((rateVal + 10) / 35) * 100;

  const bgmOptions = BGM_OPTIONS.map(
    (b) => `<option value="${b.key}"${p.bgm_style === b.key ? ' selected' : ''}>${esc(b.label)}</option>`,
  ).join('');
  const pendingBgm = state.pendingMedia.get('bgm');
  const bgmVolPct = Math.round(Number(p.bgm_volume ?? 0.22) * 100);

  const subSeg = SUBTITLE_STYLES.map(
    (s) => `<button type="button" class="${(p.subtitle_style || 'karaoke_box') === s.key ? 'is-active' : ''}" data-sub-style="${s.key}">${esc(s.label)}</button>`,
  ).join('');

  const transOptions = TRANSITIONS.map(
    (t) => `<option value="${t.key}"${(p.transition || 'crossfade') === t.key ? ' selected' : ''}>${esc(t.label)} · ${p.transition_duration ?? 0.35}d</option>`,
  ).join('');

  return `
    <div class="field">
      <span class="field-label">Tema video</span>
      <div class="theme-swatch-row">${themeChips}</div>
    </div>
    <hr class="hr" />
    <div class="field">
      <label class="field-label" for="st-voice">Suara narator</label>
      <select class="select" id="st-voice">${voiceOptions}</select>
    </div>
    <div class="range-row">
      <div class="field-head">
        <label class="field-label" for="st-rate">Kecepatan bicara</label>
        <span class="field-meta" id="st-rate-val">${rateVal >= 0 ? `+${rateVal}` : rateVal}%</span>
      </div>
      <input class="range-input" id="st-rate" type="range" min="-10" max="25" step="1" value="${rateVal}" style="--range-pct:${ratePct}%" />
    </div>
    <div class="st-bgm-row">
      <div class="field">
        <label class="field-label" for="st-bgm">Musik latar</label>
        <select class="select" id="st-bgm">${bgmOptions}</select>
      </div>
      <label class="btn btn-secondary" style="height:38px;cursor:pointer" title="Unggah MP3/WAV kustom">
        Upload
        <input type="file" id="st-bgm-file" accept=".mp3,.wav,.m4a,.ogg" class="visually-hidden" />
      </label>
    </div>
    ${pendingBgm ? `<div class="field-hint mono">BGM kustom siap diunggah: ${esc(pendingBgm.name)}</div>` : ''}
    <div class="range-row">
      <div class="field-head">
        <label class="field-label" for="st-bgm-vol">Volume BGM (auto-ducking)</label>
        <span class="field-meta" id="st-bgm-vol-val">${bgmVolPct}%</span>
      </div>
      <input class="range-input" id="st-bgm-vol" type="range" min="0" max="60" step="1" value="${bgmVolPct}" style="--range-pct:${(bgmVolPct / 60) * 100}%" />
    </div>
    <label class="switch-row">
      <span class="switch-copy">
        <span class="switch-title">Efek suara</span>
        <span class="switch-desc">Whoosh transisi dan pop elemen</span>
      </span>
      <span class="switch">
        <input type="checkbox" id="st-sfx"${p.enable_sfx !== false ? ' checked' : ''} />
        <span class="switch-track"></span>
      </span>
    </label>
    <hr class="hr" />
    <div class="field">
      <span class="field-label">Gaya subtitle</span>
      <div class="segmented">${subSeg}</div>
    </div>
    <div class="field">
      <label class="field-label" for="st-trans">Transisi scene</label>
      <select class="select" id="st-trans">${transOptions}</select>
    </div>
    <div class="st-two-col">
      <div class="field">
        <label class="field-label" for="st-series">Series tag</label>
        <input class="input" id="st-series" value="${esc(p.series_tag || '')}" placeholder="FAKTA & AI" />
      </div>
      <div class="field">
        <label class="field-label" for="st-watermark">Watermark</label>
        <input class="input" id="st-watermark" value="${esc(p.watermark || '')}" placeholder="@namakonten" />
      </div>
    </div>
  `;
}

export function renderInspector(container) {
  const scene = getActiveScene();
  const idx = state.selectedSceneIndex;
  const tab = state.inspectorTab;

  container.innerHTML = `
    <div class="st-tabs" role="tablist" aria-label="Panel editor">
      <button type="button" class="st-tab${tab === 'scene' ? ' is-active' : ''}" role="tab" aria-selected="${tab === 'scene'}" data-itab="scene">Scene</button>
      <button type="button" class="st-tab${tab === 'style' ? ' is-active' : ''}" role="tab" aria-selected="${tab === 'style'}" data-itab="style">Gaya &amp; Audio</button>
    </div>
    <div class="st-inspector-scroll">
      ${tab === 'scene' ? renderSceneForm(scene, idx) : renderStyleForm()}
    </div>
    ${
      tab === 'scene'
        ? `
      <div class="st-inspector-footer">
        <button type="button" class="btn btn-secondary" id="btn-dup-active">Duplikat</button>
        <button type="button" class="btn btn-danger-text" id="btn-del-active"${state.project.scenes.length <= 1 ? ' disabled' : ''}>Hapus</button>
      </div>`
        : ''
    }
  `;

  container.querySelectorAll('[data-itab]').forEach((b) =>
    b.addEventListener('click', () => setInspectorTab(b.dataset.itab)),
  );

  if (tab === 'scene') {
    container.querySelector('#sc-type')?.addEventListener('change', (e) => changeSceneType(idx, e.target.value));

    container.querySelectorAll('[data-field]').forEach((el) => {
      el.addEventListener('input', () => {
        const key = el.dataset.field;
        const val = el.dataset.num ? Number(el.value || 0) : el.value;
        mutateProject(
          (p) => {
            p.scenes[idx][key] = val;
          },
          { recordHistory: false, reason: 'canvas-live' },
        );
        if (key === 'narration') {
          const meta = container.querySelector('#sc-narr-meta');
          if (meta) {
            const wc = countWords(val);
            const est = estimateSceneDuration(state.project.scenes[idx], state.project);
            meta.textContent = `${wc} kata · ${est}d`;
            meta.classList.toggle('is-warn', wc > 45);
          }
        }
      });
    });

    container.querySelector('#sc-ring')?.addEventListener('input', (e) => {
      const pct = Number(e.target.value);
      e.target.style.setProperty('--range-pct', `${pct}%`);
      const lbl = container.querySelector('#sc-ring-val');
      if (lbl) lbl.textContent = `${pct}%`;
      mutateProject((p) => {
        p.scenes[idx].ring_progress = pct / 100;
      }, { recordHistory: false, reason: 'canvas-live' });
    });

    // bullets / timeline items
    container.querySelectorAll('[data-item-idx]').forEach((el) => {
      el.addEventListener('input', () => {
        const i = Number(el.dataset.itemIdx);
        const k = el.dataset.itemKey;
        mutateProject((p) => {
          if (p.scenes[idx].items?.[i]) p.scenes[idx].items[i][k] = el.value;
        }, { recordHistory: false, reason: 'canvas-live' });
      });
    });

    container.querySelector('#btn-add-item')?.addEventListener('click', () => {
      mutateProject((p) => {
        const arr = p.scenes[idx].items || (p.scenes[idx].items = []);
        if (p.scenes[idx].type === 'timeline') {
          arr.push({ year: '2026', label: 'Tahap Baru', desc: 'Keterangan singkat.' });
        } else {
          arr.push({ tag: String(arr.length + 1), title: 'Poin Baru', desc: 'Keterangan singkat.' });
        }
      }, { reason: 'project' });
    });

    container.querySelectorAll('[data-item-up]').forEach((b) =>
      b.addEventListener('click', () => {
        const i = Number(b.dataset.itemUp);
        mutateProject((p) => {
          const arr = p.scenes[idx].items;
          if (arr && i > 0) [arr[i - 1], arr[i]] = [arr[i], arr[i - 1]];
        }, { reason: 'project' });
      }),
    );

    container.querySelectorAll('[data-item-down]').forEach((b) =>
      b.addEventListener('click', () => {
        const i = Number(b.dataset.itemDown);
        mutateProject((p) => {
          const arr = p.scenes[idx].items;
          if (arr && i < arr.length - 1) [arr[i], arr[i + 1]] = [arr[i + 1], arr[i]];
        }, { reason: 'project' });
      }),
    );

    container.querySelectorAll('[data-item-del]').forEach((b) =>
      b.addEventListener('click', () => {
        const i = Number(b.dataset.itemDel);
        mutateProject((p) => {
          p.scenes[idx].items.splice(i, 1);
        }, { reason: 'project' });
      }),
    );

    // compare cards
    container.querySelectorAll('[data-side]').forEach((el) => {
      el.addEventListener('input', () => {
        const side = el.dataset.side;
        const key = el.dataset.sideKey;
        mutateProject((p) => {
          p.scenes[idx][side] = p.scenes[idx][side] || {};
          p.scenes[idx][side][key] = el.value;
        }, { recordHistory: false, reason: 'canvas-live' });
      });
    });

    // media file upload
    container.querySelector('#sc-img-file')?.addEventListener('change', (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const old = state.pendingMedia.get(`scene:${idx}`);
      if (old?.previewUrl) URL.revokeObjectURL(old.previewUrl);
      const previewUrl = URL.createObjectURL(file);
      state.pendingMedia.set(`scene:${idx}`, { file, previewUrl, name: file.name });
      showToast(`Gambar "${file.name}" siap untuk render.`);
      renderInspector(container);
      // Trigger canvas redraw
      mutateProject(() => {}, { recordHistory: false, reason: 'canvas-live' });
    });

    container.querySelector('#btn-dup-active')?.addEventListener('click', () => {
      duplicateScene(idx);
      showToast('Scene diduplikat.');
    });

    container.querySelector('#btn-del-active')?.addEventListener('click', () => {
      if (deleteScene(idx)) showToast('Scene dihapus.');
    });
  } else {
    container.querySelectorAll('[data-theme]').forEach((b) =>
      b.addEventListener('click', () => {
        mutateProject((p) => {
          p.theme = b.dataset.theme;
        }, { reason: 'project' });
      }),
    );

    container.querySelector('#st-voice')?.addEventListener('change', (e) => {
      mutateProject((p) => {
        p.voice = e.target.value;
      }, { reason: 'canvas-live' });
    });

    container.querySelector('#st-rate')?.addEventListener('input', (e) => {
      const v = Number(e.target.value);
      const pct = ((v + 10) / 35) * 100;
      e.target.style.setProperty('--range-pct', `${pct}%`);
      const str = v >= 0 ? `+${v}%` : `${v}%`;
      const lbl = container.querySelector('#st-rate-val');
      if (lbl) lbl.textContent = str;
      mutateProject((p) => {
        p.voice_rate = str;
      }, { recordHistory: false, reason: 'canvas-live' });
    });

    container.querySelector('#st-bgm')?.addEventListener('change', (e) => {
      state.pendingMedia.delete('bgm');
      mutateProject((p) => {
        p.bgm_style = e.target.value;
      }, { reason: 'project' });
    });

    container.querySelector('#st-bgm-file')?.addEventListener('change', (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      state.pendingMedia.set('bgm', { file, name: file.name });
      showToast(`Musik "${file.name}" siap diunggah saat render.`);
      renderInspector(container);
    });

    container.querySelector('#st-bgm-vol')?.addEventListener('input', (e) => {
      const v = Number(e.target.value);
      e.target.style.setProperty('--range-pct', `${(v / 60) * 100}%`);
      const lbl = container.querySelector('#st-bgm-vol-val');
      if (lbl) lbl.textContent = `${v}%`;
      mutateProject((p) => {
        p.bgm_volume = v / 100;
      }, { recordHistory: false, reason: 'canvas-live' });
    });

    container.querySelector('#st-sfx')?.addEventListener('change', (e) => {
      mutateProject((p) => {
        p.enable_sfx = e.target.checked;
      }, { recordHistory: false, reason: 'canvas-live' });
    });

    container.querySelectorAll('[data-sub-style]').forEach((b) =>
      b.addEventListener('click', () => {
        mutateProject((p) => {
          p.subtitle_style = b.dataset.subStyle;
        }, { reason: 'project' });
      }),
    );

    container.querySelector('#st-trans')?.addEventListener('change', (e) => {
      mutateProject((p) => {
        p.transition = e.target.value;
      }, { reason: 'canvas-live' });
    });

    container.querySelector('#st-series')?.addEventListener('input', (e) => {
      mutateProject((p) => {
        p.series_tag = e.target.value;
      }, { recordHistory: false, reason: 'canvas-live' });
    });

    container.querySelector('#st-watermark')?.addEventListener('input', (e) => {
      mutateProject((p) => {
        p.watermark = e.target.value;
      }, { recordHistory: false, reason: 'canvas-live' });
    });
  }
}
