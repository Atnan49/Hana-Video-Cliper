# Hana AI Video Clipper

Studio web statis untuk mengubah **video panjang** (upload file MP4/MOV/MKV atau tempel link YouTube/TikTok) menjadi **klip pendek vertikal 9:16 (1080×1920)** siap upload, ditenagai **Google Colab L4 GPU** milikmu sendiri melalui Cloudflare Quick Tunnel.

- **Website Live**: [hana.atnan.my.id](https://hana.atnan.my.id/)
- **Notebook Colab**: [Clliper Video](https://colab.research.google.com/drive/1sScRaLWRkIhq4qBEq2Uc901YCl3ivaHn) (4 cell siap pakai untuk L4 GPU, v2.1)
- **Hosting Frontend**: Siap di-deploy sebagai situs statis di GitHub Pages / Vercel

## Pembaruan Utama (v2.1)

- **Download Cepat + Cache LRU + Cookies YouTube**:
  - Untuk link YouTube, engine mengambil metadata, *Most Replayed* heatmap, chapter, caption bawaan (`json3`/`vtt` dengan timestamp kata asli), dan audio ringan (≤70 kbps) lebih dulu.
  - Video berdurasi ≥3 menit hanya mengunduh **potongan momen terpilih** (*partial sections*) + sinkronisasi audio FFT, lengkap dengan cache LRU 4 GB / 24 jam.
  - Unggah **`cookies.txt`** langsung dari modal **Koneksi Google Colab** di website jika YouTube membatasi akses (403 / age-gate).
- **Skor Viral Multi-Sinyal + Focus Prompt**:
  - Menggabungkan *Most Replayed* heatmap YouTube, 3 sinyal audio FFT 8 kHz (lonjakan volume, pita `2–4 kHz` suara/tawa, kontras letupan), reaksi penonton inline, dan *linguistic boundary guards* agar awal/akhir klip tidak menggantung.
  - Tambahkan **Fokus Momen (Opsional)** sebelum memproses agar AI memprioritaskan topik tertentu (bekerja di Gemini Flash dengan prompt segmen bernomor maupun Local L4 Scorer).
- **YuNet ONNX Face Tracking & Dual Split Podcast 9:16**:
  - Menggunakan model **YuNet ONNX** (`face_detection_yunet_2023mar.onnx`, fallback Haar cascade) dengan 4 mode framing: **`Auto Pintar`**, **`Face-Track`**, **`Dual Split`** (dua pembicara atas–bawah), dan **`Blur Fit`**.
  - Encoding `h264_nvenc` dilengkapi guardrail VBR (`-maxrate 8M -bufsize 16M`) dan fallback `libx264`.

## Fitur Studio Lainnya

- **Upload Video atau Tempel Link**: Halaman input bersih untuk menempel link video publik (`yt-dlp`) atau mengunggah file lokal hingga **1 GB**.
- **Transkrip per Kata (Whisper L4 / Caption Cepat)**: Pilih mode `Cepat` (caption YouTube dulu, fallback Whisper) atau `Akurat Penuh` (selalu `faster-whisper` GPU L4).
- **Subtitle Karaoke & Judul Hook**: 3 gaya caption (`Karaoke Box`, `Pop Bold`, `Minimal`), judul hook zona aman 3,5 detik awal, dan overlay **Safe-Zone** TikTok/Reels/Shorts.
- **Edit, Render Ulang & Klip Manual**: Ubah judul hook, potong ulang waktu, ganti framing (termasuk ke `Dual Split`), atau tambahkan potongan manual baru.
- **Export Lengkap**: Unduh MP4 1080p, subtitle `.SRT`, dan thumbnail `.PNG`.

## Arsitektur

```text
Browser Studio (Upload / Link + Fokus Momen + cookies.txt)
        │
        ▼  HTTPS (Cloudflare Quick Tunnel + X-Hana-Token)
Google Colab L4 GPU (FastAPI Bridge v2.1 — Cell 4)
        │  Metadata/Caption/Audio Cache → Heatmap + 2–4 kHz FFT + Gemini/Local
        ▼  Partial Sections → YuNet Face-Track / Dual Split → FFmpeg NVENC
Output: Klip 9:16 Terurut Skor Viral + .SRT + Cover PNG
```

## Cara Menghubungkan Google Colab L4 (3 Langkah)

1. Buka notebook [Clliper Video](https://colab.research.google.com/drive/1sScRaLWRkIhq4qBEq2Uc901YCl3ivaHn) dan pilih runtime **L4 GPU** (*Runtime → Change runtime type → L4 GPU*).
2. Jalankan semua cell (**Runtime → Run all**) sampai **Cell 4** (`Jalankan API Server Bridge`).
3. Klik **Buka Hana Video Clipper Studio ↗** (*Magic Link*) atau salin **URL Tunnel** (`https://xxxx.trycloudflare.com`) dan **Token Sesi** (`HANA-XXXX`) dari Cell 4 ke modal **Koneksi Google Colab** di website.

> Pastikan URL yang ditempel berakhiran `.trycloudflare.com` (bukan link notebook `colab.research.google.com`).

## Endpoint API Bridge (v2.1)

- `GET /api/health` — Status koneksi, GPU, encoder, `has_cookies`, dan `yunet_ready`.
- `POST /api/cookies` — Unggah `cookies.txt` (multipart atau JSON `{ content }`, maks. 2 MB).
- `DELETE /api/cookies` — Hapus `cookies.txt` dari runtime Colab.
- `POST /api/upload-video` — Streaming upload video (1 MB chunk, maks. 1 GB).
- `POST /api/clip-jobs` — Mulai pipeline cepat (mendukung `focus_prompt`, `transcribe_mode`, `framing: auto|face_track|dual_split|blur_fit`).
- `GET /api/jobs/{job_id}` — Polling progres & daftar klip hasil (`resolved_framing`, `transcript_source`, `fast_path`).
- `POST /api/jobs/{job_id}/cancel` — Batalkan job aktif.
- `POST /api/jobs/{job_id}/clips/{clip_id}/rerender` — Edit & render ulang satu klip.
- `POST /api/jobs/{job_id}/clips` — Tambah potongan manual baru.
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
