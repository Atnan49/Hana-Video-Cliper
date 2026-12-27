export const COLAB_NOTEBOOK_URL =
  'https://colab.research.google.com/drive/1sScRaLWRkIhq4qBEq2Uc901YCl3ivaHn';
export const GITHUB_REPO_URL = 'https://github.com/Atnan49/Hana-Video-Cliper';

export const WIDTH = 1080;
export const HEIGHT = 1920;

export const THEMES = {
  cyber_ai: {
    label: 'Cyber',
    sample: 'AI Bukan Lagi Chatbot',
    bg_top: [7, 11, 26],
    bg_bottom: [16, 26, 58],
    accent: [56, 189, 248],
    accent2: [168, 85, 247],
    card_bg: [18, 28, 56, 212],
    card_border: [56, 189, 248, 125],
    text_primary: [248, 250, 252],
    text_secondary: [186, 206, 236],
    sub_bg: [7, 11, 24, 220],
    sub_highlight: [56, 189, 248],
    default_bgm: 'cyber',
  },
  history_gold: {
    label: 'Gold',
    sample: 'Jejak Majapahit',
    bg_top: [22, 16, 12],
    bg_bottom: [46, 31, 20],
    accent: [245, 190, 75],
    accent2: [217, 119, 6],
    card_bg: [40, 28, 18, 214],
    card_border: [245, 190, 75, 130],
    text_primary: [254, 249, 235],
    text_secondary: [224, 204, 172],
    sub_bg: [18, 12, 9, 222],
    sub_highlight: [245, 190, 75],
    default_bgm: 'cinematic',
  },
  emerald_facts: {
    label: 'Emerald',
    sample: 'Fakta Otak 20%',
    bg_top: [6, 20, 18],
    bg_bottom: [12, 44, 40],
    accent: [52, 211, 153],
    accent2: [45, 212, 191],
    card_bg: [12, 36, 33, 214],
    card_border: [52, 211, 153, 125],
    text_primary: [240, 253, 250],
    text_secondary: [169, 220, 212],
    sub_bg: [5, 16, 14, 222],
    sub_highlight: [52, 211, 153],
    default_bgm: 'chill',
  },
  crimson_drama: {
    label: 'Crimson',
    sample: 'Momen Penentu',
    bg_top: [22, 8, 14],
    bg_bottom: [48, 16, 26],
    accent: [251, 113, 133],
    accent2: [249, 115, 22],
    card_bg: [42, 16, 24, 214],
    card_border: [251, 113, 133, 128],
    text_primary: [255, 241, 242],
    text_secondary: [236, 196, 202],
    sub_bg: [18, 7, 11, 224],
    sub_highlight: [251, 113, 133],
    default_bgm: 'cinematic',
  },
  midnight_violet: {
    label: 'Violet',
    sample: 'Edisi Malam',
    bg_top: [13, 9, 28],
    bg_bottom: [30, 18, 60],
    accent: [192, 132, 252],
    accent2: [244, 114, 182],
    card_bg: [28, 18, 54, 214],
    card_border: [192, 132, 252, 130],
    text_primary: [250, 245, 255],
    text_secondary: [214, 196, 238],
    sub_bg: [10, 7, 22, 222],
    sub_highlight: [244, 114, 182],
    default_bgm: 'cyber',
  },
};

export const VOICES = [
  { key: 'pria', label: 'ArdiNeural · id-ID (Pria)', voiceId: 'id-ID-ArdiNeural' },
  { key: 'wanita', label: 'GadisNeural · id-ID (Wanita)', voiceId: 'id-ID-GadisNeural' },
  { key: 'en_pria', label: 'AndrewNeural · en-US (Pria)', voiceId: 'en-US-AndrewNeural' },
  { key: 'en_wanita', label: 'AvaNeural · en-US (Wanita)', voiceId: 'en-US-AvaNeural' },
];

export const BGM_OPTIONS = [
  { key: 'cyber', label: 'Cyber (Prosedural)' },
  { key: 'cinematic', label: 'Cinematic (Prosedural)' },
  { key: 'chill', label: 'Chill (Prosedural)' },
  { key: 'none', label: 'Tanpa musik' },
];

export const SUBTITLE_STYLES = [
  { key: 'karaoke_box', label: 'Karaoke' },
  { key: 'pop_outline', label: 'Outline' },
];

export const TRANSITIONS = [
  { key: 'crossfade', label: 'Crossfade' },
  { key: 'slide_up', label: 'Slide Up' },
  { key: 'fade', label: 'Fade' },
];

export const SCENE_TYPES = [
  { type: 'hook', label: 'Hook', desc: 'Pembuka dengan tipografi besar & badge.' },
  { type: 'stat', label: 'Stat', desc: 'Angka utama dengan ring progres halus.' },
  { type: 'bullets', label: 'Bullets', desc: 'Daftar poin bernomor yang muncul bertahap.' },
  { type: 'timeline', label: 'Timeline', desc: 'Alur tahun atau tahapan kronologis.' },
  { type: 'compare', label: 'Compare', desc: 'Kartu perbandingan sebelum vs sesudah.' },
  { type: 'quote', label: 'Quote', desc: 'Kutipan elegan lengkap dengan atribusi.' },
  { type: 'media', label: 'Media', desc: 'Foto lokal atau URL dengan gerak Ken Burns.' },
  { type: 'cta', label: 'CTA', desc: 'Penutup dengan tombol ajakan dan handle.' },
];

export function createDefaultScene(type = 'hook') {
  switch (type) {
    case 'stat':
      return {
        type: 'stat',
        badge: 'DATA & FAKTA',
        value: 80,
        prefix: '',
        suffix: '%',
        format: '{:.0f}',
        ring_progress: 0.8,
        unit_label: 'persentase utama',
        title: 'Judul Statistik Utama',
        description: 'Ringkasan singkat yang menjelaskan konteks angka tersebut.',
        narration: 'Delapan puluh persen pengguna merasakan perubahan signifikan setelah mencoba pendekatan ini.',
      };
    case 'bullets':
      return {
        type: 'bullets',
        badge: 'POIN PENTING',
        title: '3 Hal yang Perlu Diketahui',
        items: [
          { tag: '1', title: 'Poin Pertama', desc: 'Penjelasan singkat poin pertama.' },
          { tag: '2', title: 'Poin Kedua', desc: 'Penjelasan singkat poin kedua.' },
          { tag: '3', title: 'Poin Ketiga', desc: 'Penjelasan singkat poin ketiga.' },
        ],
        narration: 'Pertama, pahami dasarnya. Kedua, terapkan secara konsisten. Ketiga, evaluasi hasilnya.',
      };
    case 'timeline':
      return {
        type: 'timeline',
        badge: 'LINIMASA',
        title: 'Tahapan Perkembangan',
        items: [
          { year: '2022', label: 'Fase Awal', desc: 'Titik awal munculnya perubahan besar.' },
          { year: '2024', label: 'Adopsi Luas', desc: 'Mulai digunakan oleh banyak orang setiap hari.' },
          { year: 'KINI', label: 'Era Baru', desc: 'Workflow menjadi jauh lebih cepat dan terarah.' },
        ],
        narration: 'Perjalanan dimulai dari fase awal, berkembang pesat, hingga kini memasuki era baru.',
      };
    case 'compare':
      return {
        type: 'compare',
        badge: 'PERBANDINGAN',
        title: 'Dulu vs Sekarang',
        left: { tag: 'DULU', title: 'Proses Manual', desc: 'Membutuhkan waktu lama dan langkah berulang.' },
        right: { tag: 'SEKARANG', title: 'Serba Otomatis', desc: 'Cepat, presisi, dan mudah dikendalikan.' },
        narration: 'Perbedaannya jelas. Dulu serba manual, sekarang prosesnya jauh lebih cepat dan terukur.',
      };
    case 'quote':
      return {
        type: 'quote',
        badge: 'KUTIPAN',
        quote: 'Kesederhanaan adalah bentuk tertinggi dari ketelitian.',
        author: 'Nama Tokoh',
        role: 'Peran atau Konteks',
        narration: 'Seperti ungkapan terkenal, kesederhanaan adalah bentuk tertinggi dari ketelitian.',
      };
    case 'media':
      return {
        type: 'media',
        badge: 'SOROTAN VISUAL',
        title: 'Sorotan Visual Utama',
        image_url: '',
        image_path: '',
        caption: 'Tambahkan keterangan singkat di bawah gambar.',
        placeholder_text: 'Unggah gambar atau tempel URL gambar di editor.',
        narration: 'Perhatikan visual ini untuk memahami gambaran utamanya secara lebih cepat.',
      };
    case 'cta':
      return {
        type: 'cta',
        badge: 'PENUTUP',
        title: 'Simpan Biar Nggak Lupa',
        subtitle: 'Bagikan ke teman yang membutuhkan dan ikuti seri berikutnya.',
        button_text: 'FOLLOW UNTUK INFO BERIKUTNYA',
        handle: '@namakonten',
        narration: 'Simpan video ini jika bermanfaat, dan follow untuk episode berikutnya.',
      };
    case 'hook':
    default:
      return {
        type: 'hook',
        badge: 'EDISI SPESIAL',
        title: 'Judul Pembuka yang Menarik',
        subtitle: 'Kalimat pendukung singkat agar penonton terus menyimak sampai selesai.',
        narration: 'Tahukah kamu? Ada cara yang jauh lebih tenang dan cepat untuk menyelesaikan ini.',
      };
  }
}

export const PRESET_LABELS = {
  ai_terkini: 'AI Sekarang',
  sejarah_majapahit: 'Sejarah Majapahit',
  fakta_otak: 'Fakta Otak',
  kosong: 'Proyek Kosong',
};

export const PRESETS = {
  ai_terkini: {
    theme: 'cyber_ai',
    voice: 'pria',
    voice_rate: '+8%',
    series_tag: 'FAKTA & AI HARI INI',
    bgm_style: 'cyber',
    bgm_volume: 0.22,
    subtitle_style: 'karaoke_box',
    transition: 'crossfade',
    transition_duration: 0.35,
    scene_padding: 0.5,
    enable_sfx: true,
    watermark: '@namakonten',
    scenes: [
      {
        type: 'hook',
        badge: 'EDISI SPESIAL',
        title: 'AI Sekarang Bukan Lagi Sekadar Chatbot',
        subtitle: 'Dari menjawab pertanyaan menjadi rekan kerja yang benar-benar mengeksekusi tugas.',
        narration:
          'Tahukah kamu? Kecerdasan buatan hari ini sudah jauh melampaui sekadar chatbot biasa, dan mulai mengubah cara kita bekerja setiap hari.',
      },
      {
        type: 'stat',
        badge: 'CONTOH DATA ILUSTRASI',
        value: 78,
        suffix: '%',
        ring_progress: 0.78,
        unit_label: 'pekerja kreatif',
        title: 'Produktivitas Naik Drastis',
        description:
          'Riset internal dan studi adopsi menunjukkan makin banyak tim memakai AI untuk draf, riset, dan otomasi rutin.',
        narration:
          'Sekitar tujuh puluh delapan persen pekerja kreatif kini memanfaatkan AI untuk mempercepat riset, merancang ide, dan menyelesaikan tugas berulang.',
      },
      {
        type: 'bullets',
        badge: 'DAMPAK NYATA',
        title: '3 Area Paling Berubah',
        items: [
          { tag: '1', title: 'Kerja & Belajar', desc: 'Merangkum dokumen panjang, menulis kode, dan memahami materi rumit lebih cepat.' },
          { tag: '2', title: 'Konten Visual & Audio', desc: 'Membuat desain, animasi motion graphics, musik latar, hingga sulih suara otomatis.' },
          { tag: '3', title: 'Riset & Kesehatan', desc: 'Mempercepat analisis data medis dan pencarian kandidat obat baru secara presisi.' },
        ],
        narration:
          'Pertama, kerja dan belajar jauh lebih efisien. Kedua, kreasi visual dan audio seperti video ini jadi sangat mudah. Ketiga, riset kesehatan melaju lebih cepat.',
      },
      {
        type: 'compare',
        badge: 'PERBANDINGAN',
        title: 'Evolusi Cara Pakai AI',
        left: { tag: 'DULU', title: 'Sekadar Tanya-Jawab', desc: 'Hanya membalas teks satu per satu, pengguna tetap mengerjakan semuanya manual.' },
        right: { tag: 'SEKARANG', title: 'AI Agent Mandiri', desc: 'Mampu merencanakan langkah, memakai alat, memeriksa hasil, dan merampungkan proyek.' },
        narration:
          'Bedanya sangat jelas. Dulu kita hanya tanya jawab lewat teks. Sekarang AI agent bisa merencanakan langkah, menjalankan alat, dan mengeksekusi tugas sampai selesai.',
      },
      {
        type: 'timeline',
        badge: 'LINIMASA',
        title: 'Lompatan Besar AI',
        items: [
          { year: '2022', label: 'Era Chatbot Generatif', desc: 'AI mulai bisa diajak berdiskusi secara alami.' },
          { year: '2024', label: 'Era Multimodal', desc: 'Memahami teks, gambar, suara, dan video sekaligus.' },
          { year: 'SEKARANG', label: 'Era AI Agent', desc: 'Merencanakan dan mengeksekusi alur kerja nyata.' },
        ],
        narration:
          'Dalam waktu singkat, AI melompat dari chatbot teks, menjadi multimodal yang paham gambar dan suara, hingga kini era AI agent yang produktif.',
      },
      {
        type: 'cta',
        badge: 'SIAP BERKARYA',
        title: 'Kuncinya Bukan Takut, Tapi Menguasai',
        subtitle: 'Simpan video ini dan mulai bangun konten berkualitas dengan ritme lebih cepat.',
        button_text: 'FOLLOW UNTUK FAKTA BERIKUTNYA',
        handle: 'Ganti skrip di editor untuk topik barumu',
        narration:
          'Kuncinya bukan takut pada teknologi, tapi belajar memanfaatkannya dengan bijak. Follow untuk fakta teknologi berikutnya!',
      },
    ],
  },
  sejarah_majapahit: {
    theme: 'history_gold',
    voice: 'pria',
    voice_rate: '+4%',
    series_tag: 'JEJAK SEJARAH NUSANTARA',
    bgm_style: 'cinematic',
    bgm_volume: 0.25,
    subtitle_style: 'karaoke_box',
    transition: 'crossfade',
    transition_duration: 0.35,
    scene_padding: 0.5,
    enable_sfx: true,
    watermark: '@jejaksejarah',
    scenes: [
      {
        type: 'hook',
        badge: 'SEJARAH NUSANTARA',
        title: 'Bagaimana Majapahit Menyatukan Nusantara?',
        subtitle: 'Dari sebuah desa kecil di hutan Tarik menjadi imperium maritim terbesar Asia Tenggara.',
        narration:
          'Bagaimana mungkin sebuah desa kecil di tengah hutan bisa tumbuh menjadi kerajaan maritim terbesar di Asia Tenggara?',
      },
      {
        type: 'stat',
        badge: 'PUNCAK KEJAYAAN',
        value: 98,
        suffix: '+',
        ring_progress: 0.88,
        unit_label: 'daerah bawahan',
        title: 'Pengaruh Lintas Lautan',
        description:
          'Menurut catatan Negarakertagama, pengaruh Majapahit membentang dari Sumatra hingga Maluku dan pesisir Semenanjung Malaya.',
        narration:
          'Pada puncak kejayaannya, tercatat lebih dari sembilan puluh delapan wilayah Nusantara berada dalam jaringan pengaruh dan perdagangan Majapahit.',
      },
      {
        type: 'quote',
        badge: 'SUMPAH PALAPA',
        quote: 'Ia tidak akan berhenti berjuang sebelum seluruh Nusantara dipersatukan dalam satu naungan.',
        author: 'Mahapatih Gajah Mada',
        role: 'Arsitek Persatuan Majapahit, 1336 M',
        narration:
          'Semua berawal dari tekad baja Mahapatih Gajah Mada melalui Sumpah Palapa untuk mempersatukan kepulauan Nusantara.',
      },
      {
        type: 'timeline',
        badge: 'KRONOLOGI',
        title: 'Jejak Singkat Majapahit',
        items: [
          { year: '1293', label: 'Berdiri oleh Raden Wijaya', desc: 'Membangun ibu kota baru di Trowulan setelah mengusir pasukan Mongol.' },
          { year: '1350', label: 'Era Hayam Wuruk', desc: 'Perdagangan rempah dan sastra berkembang pesat di seluruh kepulauan.' },
          { year: '1478', label: 'Akhir Masa Kejayaan', desc: 'Konflik internal dan naiknya kesultanan pesisir mengubah peta kekuasaan.' },
        ],
        narration:
          'Berdiri tahun seribu dua ratus sembilan puluh tiga, mencapai masa emas di era Hayam Wuruk, hingga akhirnya meredup dua abad kemudian.',
      },
      {
        type: 'cta',
        badge: 'EPISODE BERIKUTNYA',
        title: 'Kisah Sejarah Apa Lagi yang Ingin Dibahas?',
        subtitle: 'Tulis di komentar dan ikuti seri Jejak Sejarah Nusantara.',
        button_text: 'LIKE & FOLLOW SEKARANG',
        handle: '@jejaksejarah',
        narration:
          'Tulis di kolom komentar sejarah mana lagi yang paling kamu penasaran, dan follow untuk episode berikutnya!',
      },
    ],
  },
  fakta_otak: {
    theme: 'emerald_facts',
    voice: 'wanita',
    voice_rate: '+6%',
    series_tag: 'FAKTA SAINS MENARIK',
    bgm_style: 'chill',
    bgm_volume: 0.22,
    subtitle_style: 'karaoke_box',
    transition: 'crossfade',
    transition_duration: 0.35,
    scene_padding: 0.5,
    enable_sfx: true,
    watermark: '@faktasains',
    scenes: [
      {
        type: 'hook',
        badge: 'MITOS VS FAKTA',
        title: 'Benarkah Kita Hanya Pakai 10% Otak?',
        subtitle: 'Kabar populer yang sering muncul di film, tapi ternyata keliru secara ilmiah.',
        narration:
          'Kamu pasti pernah dengar klaim bahwa manusia hanya menggunakan sepuluh persen otaknya. Tapi benarkah begitu?',
      },
      {
        type: 'compare',
        badge: 'CEK FAKTA',
        title: 'Mitos Populer vs Sains',
        left: { tag: 'MITOS', title: 'Hanya 10% yang Aktif', desc: 'Sisa sembilan puluh persen otak dianggap tidur menunggu kekuatan super.' },
        right: { tag: 'FAKTA', title: 'Hampir 100% Terpakai', desc: 'Pemindaian MRI membuktikan seluruh area otak aktif sesuai fungsinya tiap hari.' },
        narration:
          'Faktanya, pemindaian otak membuktikan kita memakai hampir seluruh bagian otak setiap hari, bahkan saat sedang beristirahat.',
      },
      {
        type: 'stat',
        badge: 'ENERGI TUBUH',
        value: 20,
        suffix: '%',
        ring_progress: 0.6,
        unit_label: 'konsumsi energi',
        title: 'Organ Paling Boros Energi',
        description:
          'Meski beratnya hanya sekitar dua persen dari tubuh, otak menyerap seperlima energi harianmu.',
        narration:
          'Buktinya, walaupun beratnya hanya dua persen dari tubuh kita, otak menyedot sekitar dua puluh persen total energi harian.',
      },
      {
        type: 'bullets',
        badge: 'TIPS CEPAT',
        title: 'Cara Jaga Performa Otak',
        items: [
          { tag: '1', title: 'Tidur Berkualitas', desc: 'Saat tidur, otak merapikan memori dan membersihkan sisa metabolisme.' },
          { tag: '2', title: 'Gerak & Hidrasi', desc: 'Olahraga ringan meningkatkan aliran oksigen langsung ke jaringan otak.' },
          { tag: '3', title: 'Belajar Hal Baru', desc: 'Kebiasaan baru memperkuat koneksi antar neuron secara alami.' },
        ],
        narration:
          'Untuk menjaga otak tetap tajam: cukupi tidur, rutin bergerak, dan terus latih dengan mempelajari keterampilan baru.',
      },
      {
        type: 'cta',
        badge: 'TAHU LEBIH BANYAK',
        title: 'Simpan Biar Nggak Lupa!',
        subtitle: 'Bagikan fakta ini ke teman yang masih percaya mitos sepuluh persen.',
        button_text: 'SHARE & FOLLOW SEKARANG',
        handle: '@faktasains',
        narration:
          'Bagikan fakta ini ke temanmu yang masih percaya mitos itu, dan follow untuk sains seru lainnya!',
      },
    ],
  },
  kosong: {
    theme: 'cyber_ai',
    voice: 'pria',
    voice_rate: '+8%',
    series_tag: 'SERI KONTEN',
    bgm_style: 'cyber',
    bgm_volume: 0.22,
    subtitle_style: 'karaoke_box',
    transition: 'crossfade',
    transition_duration: 0.35,
    scene_padding: 0.5,
    enable_sfx: true,
    watermark: '',
    scenes: [createDefaultScene('hook')],
  },
};

export function rgbCss(rgb, alpha = 1) {
  return `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${alpha})`;
}

export function clone(obj) {
  return JSON.parse(JSON.stringify(obj));
}
