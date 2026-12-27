import { PRESETS, PRESET_LABELS, SCENE_TYPES, THEMES, clone, createDefaultScene } from '../data/presets.js';

const STORAGE_PROJECT_KEY = 'hana_clipper_project_v1';
const STORAGE_COLAB_KEY = 'hana_clipper_colab_v1';
const MAX_HISTORY = 30;

function safeReadJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function safeWriteJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota errors
  }
}

export function countWords(text) {
  const s = String(text || '').trim();
  return s ? s.split(/\s+/).length : 0;
}

export function estimateSceneDuration(scene, project) {
  const words = countWords(scene?.narration);
  if (words === 0) {
    return Math.max(2.0, Number(scene?.duration || 4.0));
  }
  const rateStr = String(project?.voice_rate || '+8%');
  const ratePct = Number.parseFloat(rateStr) || 0;
  const speedMul = Math.max(0.75, Math.min(1.4, 1 + ratePct / 100));
  const wps = 2.6 * speedMul;
  const padding = Number(project?.scene_padding ?? 0.5);
  return Math.max(2.2, Number((words / wps + padding).toFixed(1)));
}

export function estimateTotalDuration(project) {
  const scenes = project?.scenes || [];
  if (!scenes.length) return 0;
  const trans = project?.transition || 'crossfade';
  const overlap = trans === 'crossfade' || trans === 'slide_up' ? Number(project?.transition_duration ?? 0.35) : 0;
  let total = 0;
  scenes.forEach((sc, i) => {
    const d = estimateSceneDuration(sc, project);
    total += i < scenes.length - 1 ? Math.max(0.4, d - overlap) : d;
  });
  return Number(total.toFixed(1));
}

export function validateProjectLocal(project) {
  const warningsByIndex = {};
  const warnings = [];
  if (!project || !Array.isArray(project.scenes) || !project.scenes.length) {
    return { valid: false, warnings: ['Daftar scene tidak boleh kosong.'], warningsByIndex };
  }
  const validTypes = new Set(SCENE_TYPES.map((t) => t.type));
  project.scenes.forEach((sc, i) => {
    const list = [];
    if (!validTypes.has(sc.type)) {
      list.push(`Tipe '${sc.type}' tidak dikenal.`);
    }
    const wc = countWords(sc.narration);
    if (wc > 45) {
      list.push(`Narasi cukup panjang (${wc} kata, saran ≤45).`);
    }
    if ((sc.type === 'bullets' || sc.type === 'timeline') && (sc.items?.length || 0) > 5) {
      list.push('Lebih dari 5 item dapat membuat teks kecil di layar HP.');
    }
    if (list.length) {
      warningsByIndex[i] = list;
      list.forEach((msg) => warnings.push(`Scene ${i + 1}: ${msg}`));
    }
  });
  return { valid: true, warnings, warningsByIndex };
}

const savedProject = safeReadJson(STORAGE_PROJECT_KEY, null);
const savedColab = safeReadJson(STORAGE_COLAB_KEY, {});

const initialProject =
  savedProject?.project && Array.isArray(savedProject.project.scenes) && savedProject.project.scenes.length
    ? savedProject.project
    : clone(PRESETS.ai_terkini);

if (!THEMES[initialProject.theme]) {
  initialProject.theme = 'cyber_ai';
}

export const state = {
  view: 'landing', // 'landing' | 'studio'
  mobileTab: 'preview', // 'scene' | 'preview' | 'editor'
  inspectorTab: 'scene', // 'scene' | 'style'
  presetKey: savedProject?.presetKey || 'ai_terkini',
  projectName: savedProject?.projectName || PRESET_LABELS.ai_terkini,
  project: initialProject,
  selectedSceneIndex: 0,
  playback: {
    playing: false,
    tLocal: 2.4,
    showSafeZone: false,
    showSubtitle: true,
  },
  colab: {
    url: savedColab?.url || '',
    token: savedColab?.token || '',
    connected: false,
    checking: false,
    info: null,
    error: '',
  },
  render: {
    quality: 'hd',
    filename: 'demo_ai_terkini',
    status: 'idle', // 'idle' | 'uploading' | 'queued' | 'running' | 'done' | 'error' | 'cancelled'
    stage: 'idle',
    progress: 0,
    message: '',
    error: '',
    jobId: null,
    result: null,
  },
  // Local uploaded File objects awaiting upload to Colab before render
  pendingMedia: new Map(), // key: 'scene:<idx>' | 'bgm' -> { file, previewUrl, name }
  history: {
    past: [],
    future: [],
  },
};

const listeners = new Set();

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function emit(reason = 'all') {
  listeners.forEach((fn) => fn(reason, state));
}

function persistProject() {
  safeWriteJson(STORAGE_PROJECT_KEY, {
    presetKey: state.presetKey,
    projectName: state.projectName,
    project: state.project,
  });
}

export function persistColabConfig() {
  safeWriteJson(STORAGE_COLAB_KEY, {
    url: state.colab.url,
    token: state.colab.token,
  });
}

function pushHistory() {
  state.history.past.push(clone(state.project));
  if (state.history.past.length > MAX_HISTORY) {
    state.history.past.shift();
  }
  state.history.future = [];
}

export function undo() {
  if (!state.history.past.length) return false;
  state.history.future.push(clone(state.project));
  state.project = state.history.past.pop();
  state.selectedSceneIndex = Math.min(state.selectedSceneIndex, state.project.scenes.length - 1);
  persistProject();
  emit('project');
  return true;
}

export function redo() {
  if (!state.history.future.length) return false;
  state.history.past.push(clone(state.project));
  state.project = state.history.future.pop();
  state.selectedSceneIndex = Math.min(state.selectedSceneIndex, state.project.scenes.length - 1);
  persistProject();
  emit('project');
  return true;
}

export function setView(view) {
  state.view = view;
  emit('view');
}

export function setMobileTab(tab) {
  state.mobileTab = tab;
  emit('mobileTab');
}

export function setInspectorTab(tab) {
  state.inspectorTab = tab;
  emit('inspectorTab');
}

export function selectScene(idx) {
  const max = state.project.scenes.length - 1;
  state.selectedSceneIndex = Math.max(0, Math.min(max, idx));
  state.playback.tLocal = Math.min(2.2, estimateSceneDuration(state.project.scenes[state.selectedSceneIndex], state.project) * 0.65);
  emit('selection');
}

export function loadPreset(key) {
  const preset = PRESETS[key];
  if (!preset) return;
  pushHistory();
  state.presetKey = key;
  state.projectName = PRESET_LABELS[key] || key;
  state.project = clone(preset);
  state.selectedSceneIndex = 0;
  state.playback.tLocal = 2.0;
  state.render.filename = key === 'kosong' ? 'hana_video' : `demo_${key}`;
  persistProject();
  emit('project');
}

export function replaceProject(newProject, label = 'Proyek Impor') {
  pushHistory();
  state.presetKey = 'custom';
  state.projectName = label;
  state.project = clone(newProject);
  state.selectedSceneIndex = 0;
  state.playback.tLocal = 1.6;
  persistProject();
  emit('project');
}

export function mutateProject(mutator, { recordHistory = true, reason = 'project-live' } = {}) {
  if (recordHistory) pushHistory();
  mutator(state.project);
  persistProject();
  emit(reason);
}

export function addScene(type) {
  pushHistory();
  const next = createDefaultScene(type);
  const insertAt = state.selectedSceneIndex + 1;
  state.project.scenes.splice(insertAt, 0, next);
  state.selectedSceneIndex = insertAt;
  state.playback.tLocal = 1.8;
  persistProject();
  emit('project');
}

export function duplicateScene(idx = state.selectedSceneIndex) {
  const src = state.project.scenes[idx];
  if (!src) return;
  pushHistory();
  state.project.scenes.splice(idx + 1, 0, clone(src));
  state.selectedSceneIndex = idx + 1;
  persistProject();
  emit('project');
}

export function deleteScene(idx = state.selectedSceneIndex) {
  if (state.project.scenes.length <= 1) return false;
  pushHistory();
  state.project.scenes.splice(idx, 1);
  state.selectedSceneIndex = Math.max(0, Math.min(idx, state.project.scenes.length - 1));
  persistProject();
  emit('project');
  return true;
}

export function moveScene(fromIdx, toIdx) {
  const len = state.project.scenes.length;
  if (fromIdx === toIdx || fromIdx < 0 || toIdx < 0 || fromIdx >= len || toIdx >= len) return;
  pushHistory();
  const [item] = state.project.scenes.splice(fromIdx, 1);
  state.project.scenes.splice(toIdx, 0, item);
  if (state.selectedSceneIndex === fromIdx) {
    state.selectedSceneIndex = toIdx;
  } else if (fromIdx < state.selectedSceneIndex && toIdx >= state.selectedSceneIndex) {
    state.selectedSceneIndex -= 1;
  } else if (fromIdx > state.selectedSceneIndex && toIdx <= state.selectedSceneIndex) {
    state.selectedSceneIndex += 1;
  }
  persistProject();
  emit('project');
}

export function changeSceneType(idx, newType) {
  const old = state.project.scenes[idx];
  if (!old || old.type === newType) return;
  pushHistory();
  const fresh = createDefaultScene(newType);
  if (old.narration) fresh.narration = old.narration;
  if (old.badge) fresh.badge = old.badge;
  if (old.title && 'title' in fresh) fresh.title = old.title;
  state.project.scenes[idx] = fresh;
  persistProject();
  emit('project');
}

export function getActiveScene() {
  return state.project.scenes[state.selectedSceneIndex] || state.project.scenes[0];
}
