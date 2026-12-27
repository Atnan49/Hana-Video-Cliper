# Hana Video Clipper

Studio web statis untuk merakit video animasi vertikal **9:16 (1080×1920)** langsung di browser dengan preview instan, lalu merendernya menggunakan **Google Colab GPU (L4 / T4)** milikmu sendiri melalui Cloudflare Quick Tunnel.

- **Notebook Colab**: [Clliper Video](https://colab.research.google.com/drive/1sScRaLWRkIhq4qBEq2Uc901YCl3ivaHn) (sudah dilengkapi **Cell 9 — API Bridge**)
- **Hosting Frontend**: Siap di-deploy sebagai situs statis di GitHub Pages atau Vercel (tanpa backend berbayar)

## Fitur Utama

- **Editor Visual 8 Template Scene**: `Hook`, `Stat`, `Bullets`, `Timeline`, `Compare`, `Quote`, `Media`, dan `CTA`.
- **Manajemen Scene Lengkap**: Tambah, duplikat, hapus, geser/drag-and-drop urutan scene, Undo/Redo (`Ctrl+Z` / `Ctrl+Shift+Z`), serta preset siap pakai (`AI Sekarang`, `Sejarah Majapahit`, `Fakta Otak`, `Proyek Kosong`).
- **Preview 9:16 Instan di Browser**: Kanvas 1080×1920 langsung di browser lengkap dengan overlay **Safe-Zone** TikTok/Reels/Shorts, toggle subtitle karaoke, tombol play/pause (`Space`), dan dialog **Storyboard** semua scene.
- **Tema, Narasi AI & Audio**: 5 palet tema (`cyber_ai`, `history_gold`, `emerald_facts`, `crimson_drama`, `midnight_violet`), pilihan suara `edge-tts` (`ArdiNeural`, `GadisNeural`, `AndrewNeural`, `AvaNeural`), BGM prosedural auto-ducking (`cyber`, `cinematic`, `chill`, atau upload MP3/WAV kustom), dan efek suara transisi.
- **Import / Export**: Ekspor atau impor JSON proyek, maupun salin dictionary Python siap tempel untuk Cell 6 notebook Colab.
- **Koneksi Aman Colab**: Autentikasi menggunakan token sesi (`X-Hana-Token`) dan dukungan **Magic Link** agar URL & token terisi otomatis.

## Arsitektur

```text
Browser Studio (GitHub Pages / Vercel)
        │
        ▼  HTTPS (Cloudflare Quick Tunnel + X-Hana-Token)
Google Colab L4 / T4 GPU (FastAPI Bridge — Cell 9)
        │
        ▼  Pillow + edge-tts + FFmpeg (h264_nvenc)
Output: Video MP4 (1080×1920) · Subtitle .SRT · Cover PNG
```

## Cara Menghubungkan Google Colab (3 Langkah)

1. Buka notebook [Clliper Video](https://colab.research.google.com/drive/1sScRaLWRkIhq4qBEq2Uc901YCl3ivaHn), pastikan runtime menggunakan **L4 GPU / T4 GPU** (*Runtime → Change runtime type → L4 GPU / T4 GPU*).
2. Jalankan semua sel (**Run All**) hingga **Cell 9 (API Bridge)**. Cell 9 akan membuka Cloudflare Quick Tunnel gratis (tanpa akun/token Cloudflare) serta menampilkan **URL Tunnel**, **Token Sesi**, dan **Magic Link**.
3. Klik **Hubungkan** di pojok kanan atas Studio, tempel URL & Token dari Cell 9 (atau buka Magic Link langsung). Setelah titik indikator menyala hijau (`Colab L4`), klik **Render** untuk menghasilkan MP4, `.SRT`, dan cover PNG.

> Salinan mandiri kode Cell 9 tersedia di [colab/bridge_cell.py](colab/bridge_cell.py) dan salinan notebook lengkap di [colab/Hana_Video_Clipper_Colab.ipynb](colab/Hana_Video_Clipper_Colab.ipynb).

## Menjalankan Secara Lokal

Prasyarat: **Node.js 20+** dan (opsional untuk tes bridge) **Python 3.10+**.

```bash
npm install
npm run dev
```

Untuk build produksi statis ke folder `dist/`:

```bash
npm run build
npm run preview
```

## Pengujian API Bridge (Tanpa GPU)

Uji seluruh endpoint bridge (`health`, `validate`, `preview-storyboard`, `upload-media`, `render`, polling status, download MP4/SRT/PNG, serta validasi AST notebook):

```bash
python3 tests/test_bridge.py
```

Untuk mencoba alur koneksi dan render end-to-end dengan mock bridge lokal:

```bash
python3 tests/test_bridge.py --serve --port 8000 --token HANA-TEST
```

Lalu hubungkan Studio ke `http://127.0.0.1:8000` dengan token `HANA-TEST`.

## Deploy ke GitHub Pages

Workflow otomatis sudah tersedia di `.github/workflows/deploy-pages.yml`:

1. Push repositori ini ke branch `main` di GitHub (`Atnan49/Hana-Video-Cliper`).
2. Di GitHub, buka **Settings → Pages → Source**, pilih **GitHub Actions**.
3. Setiap push ke `main` akan membangun `dist/` dengan Vite dan mempublikasikannya ke GitHub Pages.

Untuk **Vercel**, cukup impor repositori GitHub ini — Vite (`npm run build`, output `dist`) akan terdeteksi otomatis.
