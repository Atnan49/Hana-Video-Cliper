const STORAGE_COLAB_KEY = 'hana_clipper_colab_v2';

function readStorage(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeStorage(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota issues
  }
}

const savedColab = readStorage(STORAGE_COLAB_KEY, {});

export const state = {
  view: 'landing', // 'landing' | 'studio'
  studioStage: 'intake', // 'intake' | 'processing' | 'clips' — ALWAYS opens empty on intake!
  mobileTab: 'preview', // 'clips' | 'preview' | 'editor'
  inspectorTab: 'hook', // 'hook' | 'style'
  showSafeZone: false,
  intake: {
    sourceType: 'url', // 'url' | 'upload'
    videoUrl: '',
    localFile: null,
    localMeta: null, // { duration, width, height }
    clipCount: 4,
    durationPreset: 'optimal',
    framing: 'auto',
    focusPrompt: '',
    transcribeMode: 'auto',
    subtitleStyle: 'karaoke_box',
    showSubtitles: true,
    showHookTitle: false,
    language: 'auto',
    quality: 'hd',
    geminiApiKey: '',
    showAdvanced: false,
  },
  colab: {
    url: savedColab?.url || '',
    token: savedColab?.token || '',
    connected: false,
    checking: false,
    info: null,
    error: '',
  },
  job: {
    jobId: null,
    status: 'idle', // 'idle' | 'uploading' | 'queued' | 'running' | 'done' | 'error' | 'cancelled'
    stage: 'idle', // 'upload' | 'intake' | 'transcribe' | 'analyze' | 'render' | 'done' | 'error'
    progress: 0,
    message: '',
    error: '',
    language: 'auto',
    analyzer: '',
    source: null,
    clips: [],
  },
  selectedClipId: null,
  clipDraft: null,
};

const listeners = new Set();

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function emit(reason = 'all') {
  listeners.forEach((fn) => fn(reason, state));
}

export function persistColabConfig() {
  writeStorage(STORAGE_COLAB_KEY, {
    url: state.colab.url,
    token: state.colab.token,
  });
}

export function setView(view) {
  state.view = view;
  emit('view');
}

export function setStudioStage(stage) {
  state.studioStage = stage;
  emit('stage');
}

export function setMobileTab(tab) {
  state.mobileTab = tab;
  emit('mobileTab');
}

export function setInspectorTab(tab) {
  state.inspectorTab = tab;
  emit('inspectorTab');
}

export function toggleSafeZone() {
  state.showSafeZone = !state.showSafeZone;
  emit('safezone');
}

export function getSelectedClip() {
  if (!state.job.clips.length) return null;
  return state.job.clips.find((c) => c.clip_id === state.selectedClipId) || state.job.clips[0];
}

export function makeClipDraft(clip) {
  if (!clip) return null;
  return {
    clip_id: clip.clip_id,
    title: clip.title || '',
    hook_line: clip.hook_line || '',
    start: Number(clip.start ?? 0),
    end: Number(clip.end ?? 30),
    framing: clip.framing || 'auto',
    subtitle_style: clip.subtitle_style || 'karaoke_box',
    subtitle_pos: clip.subtitle_pos || 'bottom_safe',
    show_subtitles: clip.show_subtitles !== false,
    show_hook_title: clip.show_hook_title !== false,
    quality: clip.quality || 'hd',
  };
}

export function selectClip(clipId) {
  const clip = state.job.clips.find((c) => c.clip_id === clipId);
  if (!clip) return;
  state.selectedClipId = clip.clip_id;
  state.clipDraft = makeClipDraft(clip);
  emit('selection');
}

export function isClipDraftDirty() {
  const clip = getSelectedClip();
  const d = state.clipDraft;
  if (!clip || !d || d.clip_id !== clip.clip_id) return false;
  return (
    d.title.trim() !== String(clip.title || '').trim() ||
    d.hook_line.trim() !== String(clip.hook_line || '').trim() ||
    Math.abs(Number(d.start) - Number(clip.start)) > 0.05 ||
    Math.abs(Number(d.end) - Number(clip.end)) > 0.05 ||
    d.framing !== clip.framing ||
    d.subtitle_style !== clip.subtitle_style ||
    d.subtitle_pos !== clip.subtitle_pos ||
    Boolean(d.show_subtitles) !== Boolean(clip.show_subtitles) ||
    Boolean(d.show_hook_title) !== Boolean(clip.show_hook_title) ||
    d.quality !== clip.quality
  );
}

export function resetJobToIntake() {
  state.job = {
    jobId: null,
    status: 'idle',
    stage: 'idle',
    progress: 0,
    message: '',
    error: '',
    language: 'auto',
    analyzer: '',
    source: null,
    clips: [],
  };
  state.selectedClipId = null;
  state.clipDraft = null;
  state.studioStage = 'intake';
  emit('stage');
}

export function applyJobSnapshot(snapshot) {
  state.job.jobId = snapshot.job_id || state.job.jobId;
  state.job.status = snapshot.status;
  state.job.stage = snapshot.stage;
  state.job.progress = Number(snapshot.progress ?? 0);
  state.job.message = snapshot.message || '';
  state.job.error = snapshot.error || '';
  state.job.language = snapshot.language || state.job.language;
  state.job.analyzer = snapshot.analyzer || state.job.analyzer;
  if (snapshot.source) state.job.source = snapshot.source;

  const incomingClips = Array.isArray(snapshot.clips) ? snapshot.clips : [];
  state.job.clips = incomingClips;

  if (incomingClips.length) {
    const stillExists = incomingClips.some((c) => c.clip_id === state.selectedClipId);
    if (!stillExists) {
      state.selectedClipId = incomingClips[0].clip_id;
      state.clipDraft = makeClipDraft(incomingClips[0]);
    } else if (!state.clipDraft || state.clipDraft.clip_id !== state.selectedClipId) {
      state.clipDraft = makeClipDraft(getSelectedClip());
    }
  }
}
