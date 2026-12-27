# Hana AI Video Clipper

Studio web statis untuk mengubah **video panjang** (upload file MP4/MOV/MKV atau tempel link YouTube/TikTok) menjadi **klip pendek vertikal 9:16 (1080×1920)** siap upload, ditenagai **Google Colab L4 GPU** milikmu sendiri melalui Cloudflare Quick Tunnel.

- **Website Live**: [hana.atnan.my.id](https://hana.atnan.my.id/)
- **Notebook Colab**: [Clliper Video](https://colab.research.google.com/drive/1sScRaLWRkIhq4qBEq2Uc901YCl3ivaHn) (4 cell siap pakai untuk L4 GPU)
- **Hosting Frontend**: Siap di-deploy sebagai situs statis di GitHub Pages / Vercel

## Fitur Utama

- **Upload Video atau Tempel Link**: Saat membuka Studio, kamu langsung disambut halaman input bersih (tanpa video demo yang nyangkut) untuk menempel link video publik (`yt-dlp`) atau mengunggah file lokal hingga **1 GB** dengan indikator progres upload.
- **Transkrip & Timestamp per Kata (L4 GPU)**: Menggunakan `faster-whisper` (`float16` CUDA) di Google Colab L4.
- **Pemilihan Momen Viral Otomatis**: Mendukung **Gemini API Key** (opsional) dengan fallback otomatis ke **Local L4 Smart Scorer** (analisis kata hook, energi audio RMS, tempo bicara, dan kalimat penutup tanpa API key).
- **Framing 9:16 Fleksibel (Bisa Diganti Per Klip)**:
  - **Auto Face-Track 9:16**: OpenCV melacak wajah pembicara utama dengan *cut-snap* otomatis.
  - **Background Blur 9:16**: Video landscape utuh di tengah dengan latar blur halus.
- **Subtitle Karaoke & Judul Hook**: 3 gaya caption (`Karaoke Box`, `Pop Bold`, `Minimal`), judul hook di zona aman atas selama 3,5 detik awal, serta overlay **Safe-Zone** TikTok/Reels/Shorts.
- **Edit & Render Ulang / Klip Manual**: Ubah judul hook, potong ulang waktu `start`/`end`, ganti framing/gaya subtitle, atau tambahkan potongan manual baru dari video yang sudah tertranskrip.
- **Export Lengkap**: Unduh video MP4 1080p (`h264_nvenc`), subtitle `.SRT`, dan cover thumbnail `.PNG`.

## Arsitektur

```text
Browser Studio (Upload / Link Video)
        │
        ▼  HTTPS (Cloudflare Quick Tunnel + X-Hana-Token)
Google Colab L4 GPU (FastAPI Bridge — Cell 4)
        │  yt-dlp → faster-whisper → Gemini / Local Scorer
        ▼  OpenCV Face-Track / Blur Fit → FFmpeg h264_nvenc
Output: Daftar Klip 9:16 Terurut Skor Viral + .SRT + Cover PNG
```

## Cara Menghubungkan Google Colab L4 (3 Langkah)

1. Buka notebook [Clliper Video](https://colab.research.google.com/drive/1sScRaLWRkIhq4qBEq2Uc901YCl3ivaHn) dan pilih runtime **L4 GPU** (*Runtime → Change runtime type → L4 GPU*).
2. Jalankan semua cell (**Runtime → Run all**) sampai **Cell 4** (`Jalankan API Server Bridge`).
3. Klik tombol **Buka Hana Video Clipper Studio ↗** (*Magic Link*) atau salin **URL Tunnel** (`https://xxxx.trycloudflare.com`) dan **Token Sesi** (`HANA-XXXX`) dari Cell 4 ke modal **Koneksi Google Colab** di website.

> Pastikan URL yang ditempel berakhiran `.trycloudflare.com` (bukan link notebook `colab.research.google.com`).

## Endpoint API Bridge

- `GET /api/health` — Status koneksi, GPU (`L4` / `T4` / `CPU`), encoder (`h264_nvenc`), dan model Whisper.
- `POST /api/upload-video` — Streaming upload video (1 MB chunk, maks. 1 GB).
- `POST /api/clip-jobs` — Memulai pipeline download/load → transkrip → deteksi momen viral → render klip 9:16.
- `GET /api/jobs/{job_id}` — Polling progres & daftar klip hasil.
- `POST /api/jobs/{job_id}/cancel` — Membatalkan job aktif.
- `POST /api/jobs/{job_id}/clips/{clip_id}/rerender` — Edit & render ulang satu klip.
- `POST /api/jobs/{job_id}/clips` — Tambah potongan manual dari video sumber yang sudah siap.
- `GET /api/jobs/{job_id}/clips/{clip_id}/{video|srt|thumbnail}` — Unduh aset klip.

## Pengembangan Lokal & Pengujian

```bash
npm install
npm run dev      # Dev server lokal
npm run build    # Build produksi ke dist/
```

Uji unit engine + integrasi HTTP bridge tanpa GPU:

```bash
python3 tests/test_bridge.py
```

Jalankan mock server lokal untuk menguji UI end-to-end:

```bash
python3 tests/test_bridge.py --serve --port 8000 --token HANA-TEST
```
