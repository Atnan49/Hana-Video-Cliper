export const COLAB_NOTEBOOK_URL =
  'https://colab.research.google.com/drive/1sScRaLWRkIhq4qBEq2Uc901YCl3ivaHn';
export const GITHUB_REPO_URL = 'https://github.com/Atnan49/Hana-Video-Cliper';

export const FRAMING_OPTIONS = [
  { key: 'auto', label: 'Auto Pintar (1–2 Wajah)', shortLabel: 'Auto', desc: 'Otomatis pilih Face-Track atau Dual Split sesuai jumlah pembicara.' },
  { key: 'face_track', label: 'Face-Track 9:16', shortLabel: 'Face-Track', desc: 'Potong penuh 9:16 mengikuti pembicara utama (YuNet ONNX).' },
  { key: 'dual_split', label: 'Dual Split Podcast 9:16', shortLabel: 'Dual Split', desc: 'Dua pembicara atas–bawah dalam satu frame vertikal.' },
  { key: 'blur_fit', label: 'Background Blur 9:16', shortLabel: 'Blur Fit', desc: 'Video utuh di tengah dengan latar blur halus.' },
];

export const TRANSCRIBE_MODES = [
  { key: 'auto', label: 'Cepat (Subtitle YouTube dulu, fallback Whisper)' },
  { key: 'whisper', label: 'Akurat Penuh (Selalu Whisper GPU L4)' },
];

export const SUBTITLE_STYLES = [
  { key: 'karaoke_box', label: 'Opus Pro (Kuning Emas)', sample: 'ini rahasia paling penting' },
  { key: 'pop_bold', label: 'Viral Bold (Hormozi)', sample: 'JANGAN LEWATKAN INI' },
  { key: 'minimal_clean', label: 'Minimal Elegan', sample: 'mulai dari langkah kecil' },
];

export const SUBTITLE_POSITIONS = [
  { key: 'bottom_safe', label: 'Bawah (Zona Aman)' },
  { key: 'mid_lower', label: 'Agak Tengah' },
];

export const DURATION_PRESETS = [
  { key: 'short', label: '15–30 detik', minDur: 15, maxDur: 30 },
  { key: 'optimal', label: '30–60 detik', minDur: 25, maxDur: 60 },
  { key: 'story', label: '60–90 detik', minDur: 55, maxDur: 90 },
];

export const CLIP_COUNTS = [3, 4, 5, 6, 8];

export const LANGUAGE_OPTIONS = [
  { key: 'auto', label: 'Deteksi Otomatis' },
  { key: 'id', label: 'Bahasa Indonesia' },
  { key: 'en', label: 'Bahasa Inggris' },
];

export const QUALITY_OPTIONS = [
  { key: 'uhd', label: '4K 2160×3840 (Ultra Tajam)' },
  { key: 'hd', label: 'HD 1080×1920 (Rekomendasi)' },
  { key: 'draft', label: 'Cepat 720×1280' },
];

// Illustrative preview clips shown ONLY on the Landing Page hero showcase
export const LANDING_DEMO_CLIPS = [
  {
    rank: 1,
    score: 96,
    title: 'Kesalahan Terbesar Saat Mulai Podcast',
    duration: '00:42',
    range: '04:12 – 04:54',
    framing: 'face_track',
    framingLabel: 'YuNet Face-Track',
    captionWords: ['Ternyata', 'banyak', 'orang'],
    activeWordIdx: 1,
    hookBadge: 'HOOK 01',
    reason: 'Puncak replay YouTube & lonjakan energi suara 2–4 kHz di 3 detik pertama memicu rasa penasaran.',
    hashtags: ['#podcast', '#kontenkreator', '#shorts'],
  },
  {
    rank: 2,
    score: 91,
    title: 'Rumus 3 Detik Pertama Biar Ditonton',
    duration: '00:36',
    range: '11:05 – 11:41',
    framing: 'blur_fit',
    framingLabel: 'Background Blur',
    captionWords: ['Jangan', 'mulai', 'dengan'],
    activeWordIdx: 0,
    hookBadge: 'HOOK 02',
    reason: 'Intonasi pembicara naik tajam dengan struktur poin konkret dan penutup kalimat utuh.',
    hashtags: ['#editing', '#fyp', '#tips'],
  },
  {
    rank: 3,
    score: 88,
    title: 'Kenapa Retensi Turun di Detik ke-8',
    duration: '00:48',
    range: '18:22 – 19:10',
    framing: 'dual_split',
    framingLabel: 'Dual Split Podcast',
    captionWords: ['Penonton', 'langsung', 'pergi'],
    activeWordIdx: 2,
    hookBadge: 'HOOK 03',
    reason: 'Debat dua pembicara dengan reaksi tawa terdeteksi — otomatis ditata atas–bawah 9:16.',
    hashtags: ['#retensi', '#reels', '#kreator'],
  },
];

export function formatTimecode(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  }
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

export function formatBytes(bytes) {
  const n = Number(bytes) || 0;
  if (n >= 1024 * 1024 * 1024) return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  if (n >= 1024) return `${Math.round(n / 1024)} KB`;
  return `${n} B`;
}
