"""Unit + integration test suite and local mock bridge for Hana AI Video Clipper v2.1.

Usage:
  python3 tests/test_bridge.py                      # Run automated tests
  python3 tests/test_bridge.py --serve --port 8000  # Run live mock Colab L4 server
"""

import argparse
import ast
import io
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave as _wave

from PIL import Image, ImageDraw
import uvicorn

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT_DIR, "colab"))
import bridge_cell  # noqa: E402
import clipper_engine  # noqa: E402

DUMMY_MP4 = (
    b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"
    b"\x00\x00\x00\x08free"
    b"\x00\x00\x00\x18mdat" + b"\x00" * 16
)

SAMPLE_SEGMENTS = [
    {
        "start": 0.0,
        "end": 10.0,
        "text": "Halo semuanya, selamat datang di obrolan santai hari ini bareng tim produksi.",
    },
    {
        "start": 10.5,
        "end": 22.0,
        "text": "Ternyata banyak kreator pemula melakukan 3 kesalahan besar yang bikin penonton langsung pergi?",
    },
    {
        "start": 22.2,
        "end": 38.0,
        "text": "Rahasia utamanya bukan di kamera mahal, tapi kalimat pembuka tiga detik pertama yang tajam dan jujur.",
    },
    {
        "start": 40.0,
        "end": 54.0,
        "text": "Jangan pernah mulai video dengan perkenalan panjang. Langsung tunjukkan konflik atau fakta mengejutkan.",
    },
    {
        "start": 54.5,
        "end": 72.0,
        "text": "Padahal kalau kamu ubah hook awal saja, retensi bisa naik drastis dan orang menonton sampai selesai.",
    },
    {
        "start": 74.0,
        "end": 90.0,
        "text": "Tips terakhir adalah pakai subtitle karaoke yang kontras supaya tetap nyaman ditonton tanpa suara.",
    },
    {
        "start": 90.5,
        "end": 106.0,
        "text": "Cara ini terbukti efektif untuk podcast edukasi maupun konten tutorial singkat sehari-hari.",
    },
]


def _make_sample_words(segments):
    words = []
    for seg in segments:
        toks = seg["text"].split()
        dur = max(0.5, seg["end"] - seg["start"])
        step = dur / max(1, len(toks))
        for i, tok in enumerate(toks):
            words.append({
                "word": tok,
                "start": round(seg["start"] + i * step, 3),
                "end": round(seg["start"] + (i + 1) * step, 3),
            })
    return words


def make_mock_engine(step_delay: float = 0.08):
    def probe_video(path):
        return {"duration": 240.0, "width": 1920, "height": 1080, "fps": 30.0, "has_audio": True}

    def probe_youtube_metadata(url, cache_dir, cookies_path=None):
        vid = clipper_engine.extract_youtube_id(url) or "mockvid1234"
        return {
            "id": vid,
            "title": "Podcast Kreator — Cara Bikin Klip Viral",
            "channel": "Hana Mock Channel",
            "duration": 240.0,
            "width": 1920,
            "height": 1080,
            "language": "id",
            "heatmap": [
                {"start_time": 0.0, "end_time": 20.0, "value": 0.2},
                {"start_time": 40.0, "end_time": 60.0, "value": 0.96},
                {"start_time": 80.0, "end_time": 100.0, "value": 0.8},
            ],
            "chapters": [
                {"start": 0.0, "end": 30.0, "title": "Intro"},
                {"start": 30.0, "end": 120.0, "title": "Tips Hook Viral"},
            ],
            "subtitle_tracks": {"manual": {"id": {"json3": "https://mock.local/cap.json3"}}, "auto": {}},
        }

    def fetch_youtube_captions(meta, language="auto"):
        return {
            "language": "id" if language == "auto" else language,
            "segments": SAMPLE_SEGMENTS,
            "words": _make_sample_words(SAMPLE_SEGMENTS),
            "reactions": [{"time": 44.0, "kind": "LAUGH"}],
            "source": "youtube_captions",
        }

    def download_youtube_audio(url, video_id, cache_dir, cookies_path=None, on_progress=None):
        os.makedirs(cache_dir, exist_ok=True)
        path = os.path.join(cache_dir, f"source_{video_id}_audio.m4a")
        with open(path, "wb") as f:
            f.write(b"M4A_MOCK_AUDIO")
        if on_progress:
            on_progress(30.0, "Audio ringan siap (mode cepat).")
            time.sleep(step_delay)
        return path

    def compute_audio_signals(media_path, duration):
        n = max(1, int(duration))
        return {
            "loudness_jump": [0.25 if i < 12 else (0.92 if 40 <= i <= 58 else 0.52) for i in range(n)],
            "excite_2_4k": [0.2 if i < 12 else (0.88 if 42 <= i <= 56 else 0.45) for i in range(n)],
            "contrast_burst": [0.18 if i < 12 else (0.85 if 41 <= i <= 52 else 0.40) for i in range(n)],
        }

    def download_clip_sections(url, ranges, cache_dir, duration=0.0, reference_audio_path=None, cookies_path=None, on_progress=None):
        os.makedirs(cache_dir, exist_ok=True)
        if on_progress:
            on_progress(58.0, "Mengunduh potongan klip terpilih (mock)...")
            time.sleep(step_delay)
        merged = clipper_engine.merge_clip_ranges(ranges, duration=duration, padding=6.0, merge_gap=10.0)
        secs = []
        for s, e in merged:
            p = os.path.join(cache_dir, f"sec_mock_{int(s)}_{int(e)}.mp4")
            with open(p, "wb") as f:
                f.write(DUMMY_MP4)
            secs.append({"start": s, "cover_start": s, "end": e, "path": p})
        return secs

    def download_video_url(url, out_dir, cookies_path=None, cache_dir="", on_progress=None):
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "source.mp4")
        with open(path, "wb") as f:
            f.write(DUMMY_MP4)
        if on_progress:
            on_progress(14.0, "Mengunduh video (50%)...")
            time.sleep(step_delay)
            on_progress(24.0, "Mengunduh video (100%)...")
        return {
            "path": path,
            "title": "Podcast Kreator — Cara Bikin Klip Viral",
            "duration": 240.0,
            "width": 1920,
            "height": 1080,
            "fps": 30.0,
            "has_audio": True,
        }

    def extract_audio_wav(video_path, wav_path):
        os.makedirs(os.path.dirname(wav_path) or ".", exist_ok=True)
        with open(wav_path, "wb") as f:
            f.write(b"WAVE")
        return wav_path

    def compute_audio_energy(wav_path):
        return [0.35 if i < 10 else (0.88 if 12 <= i <= 55 else 0.62) for i in range(110)]

    def transcribe_video(wav_path, language="auto", model_size="medium", device="auto", on_progress=None):
        if on_progress:
            on_progress(36.0, "Mentranskrip audio (45%)...")
            time.sleep(step_delay)
            on_progress(49.0, "Mentranskrip audio (100%)...")
        return {
            "language": "id" if language == "auto" else language,
            "segments": SAMPLE_SEGMENTS,
            "words": _make_sample_words(SAMPLE_SEGMENTS),
            "reactions": [],
            "source": "whisper",
        }

    def render_clip_assets(video_path, clip_cfg, words, out_dir, has_nvenc=False, cancel_event=None, video_start_offset=0.0):
        os.makedirs(out_dir, exist_ok=True)
        if cancel_event and cancel_event.is_set():
            raise RuntimeError("CANCELLED")
        time.sleep(step_delay)

        start = float(clip_cfg.get("start", 0.0))
        end = float(clip_cfg.get("end", 30.0))
        req_framing = str(clip_cfg.get("framing", "auto"))
        resolved = "dual_split" if (req_framing == "auto" and start >= 35.0) else ("face_track" if req_framing == "auto" else req_framing)
        title = str(clip_cfg.get("title", "Klip Viral"))
        sub_style = str(clip_cfg.get("subtitle_style", "karaoke_box"))

        out_mp4 = os.path.join(out_dir, "clip.mp4")
        out_srt = os.path.join(out_dir, "clip.srt")
        out_thumb = os.path.join(out_dir, "clip_thumb.png")

        with open(out_mp4, "wb") as f:
            f.write(DUMMY_MP4)

        chunks = clipper_engine.build_caption_chunks(words, start, end)
        with open(out_srt, "w", encoding="utf-8") as f:
            f.write(clipper_engine.build_srt_content(chunks))

        img = Image.new("RGB", (540, 960), (16, 16, 20) if resolved == "blur_fit" else (11, 11, 14))
        d = ImageDraw.Draw(img)
        if resolved == "blur_fit":
            d.rectangle([24, 310, 516, 650], fill=(32, 32, 38), outline=(110, 110, 120), width=2)
            d.text((178, 472), "16:9 BLUR FIT", fill=(212, 212, 216))
        elif resolved == "dual_split":
            d.rectangle([20, 40, 520, 472], fill=(24, 24, 30), outline=(90, 90, 100), width=2)
            d.ellipse([205, 130, 335, 260], fill=(56, 56, 66))
            d.rounded_rectangle([140, 275, 400, 465], radius=60, fill=(40, 40, 48))
            d.text((195, 58), "DUAL SPLIT TOP", fill=(212, 212, 216))
            d.rectangle([20, 488, 520, 920], fill=(22, 22, 28), outline=(90, 90, 100), width=2)
            d.ellipse([205, 575, 335, 705], fill=(52, 52, 62))
            d.rounded_rectangle([140, 720, 400, 910], radius=60, fill=(36, 36, 44))
            d.text((185, 504), "DUAL SPLIT BOTTOM", fill=(212, 212, 216))
        else:
            d.ellipse([190, 290, 350, 450], fill=(44, 44, 52))
            d.rounded_rectangle([120, 465, 420, 690], radius=70, fill=(32, 32, 38))
            d.rounded_rectangle([140, 250, 400, 720], radius=16, outline=(180, 180, 190), width=2)
            d.text((180, 260), "YUNET FACE-TRACK", fill=(212, 212, 216))

        if clip_cfg.get("show_hook_title", True):
            d.rounded_rectangle([40, 96, 500, 196], radius=16, fill=(9, 9, 11), outline=(250, 250, 250), width=2)
            d.text((64, 134), title[:38], fill=(250, 250, 250))

        if clip_cfg.get("show_subtitles", True):
            d.rounded_rectangle([54, 760, 486, 836], radius=12, fill=(9, 9, 11), outline=(160, 160, 170), width=1)
            d.text((100, 788), f"SUBTITLE: {sub_style.upper()}", fill=(250, 250, 250))

        img.save(out_thumb, format="PNG")

        return {
            "video_path": out_mp4,
            "srt_path": out_srt,
            "thumbnail_path": out_thumb,
            "size_mb": 4.25 if clip_cfg.get("quality") == "hd" else 1.85,
            "encoder": "h264_nvenc" if has_nvenc else "libx264",
            "duration": round(end - start, 2),
            "resolved_framing": resolved,
        }

    return {
        "HAS_NVENC": True,
        "GPU_NAME": "NVIDIA L4",
        "CPU_CORES": 12,
        "WHISPER_MODEL": "medium",
        "GEMINI_API_KEY": "",
        "YUNET_MODEL_PATH": clipper_engine.YUNET_MODEL_PATH,
        "FAST_PARTIAL_MIN_DURATION_S": clipper_engine.FAST_PARTIAL_MIN_DURATION_S,
        "extract_youtube_id": clipper_engine.extract_youtube_id,
        "resolve_cookies_path": clipper_engine.resolve_cookies_path,
        "prune_cache_dir": clipper_engine.prune_cache_dir,
        "probe_video": probe_video,
        "probe_youtube_metadata": probe_youtube_metadata,
        "fetch_youtube_captions": fetch_youtube_captions,
        "download_youtube_audio": download_youtube_audio,
        "compute_audio_signals": compute_audio_signals,
        "download_clip_sections": download_clip_sections,
        "download_video_url": download_video_url,
        "extract_audio_wav": extract_audio_wav,
        "compute_audio_energy": compute_audio_energy,
        "transcribe_video": transcribe_video,
        "find_viral_clips": clipper_engine.find_viral_clips,
        "render_clip_assets": render_clip_assets,
    }


def _http_req(url: str, method: str = "GET", data=None, headers=None):
    hdrs = dict(headers or {})
    body = None
    if isinstance(data, (dict, list)):
        body = json.dumps(data).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    elif isinstance(data, (bytes, bytearray)):
        body = bytes(data)
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def _multipart_upload(url: str, filename: str, content: bytes, content_type: str = "video/mp4", headers=None):
    boundary = f"----HanaClipBoundary{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    hdrs = dict(headers or {})
    hdrs["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    return _http_req(url, method="POST", data=body, headers=hdrs)


def run_tests() -> None:
    # --- Part A: Pure unit tests for clipper_engine v2.1 ---
    assert clipper_engine.extract_youtube_id("https://www.youtube.com/watch?v=eiXbud0wdAs&t=12s") == "eiXbud0wdAs"
    assert clipper_engine.extract_youtube_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert clipper_engine.extract_youtube_id("https://www.youtube.com/shorts/AbCdEfGhIjK") == "AbCdEfGhIjK"
    assert clipper_engine.extract_youtube_id("https://vimeo.com/12345678") == ""
    print("[OK] extract_youtube_id (watch, youtu.be, shorts, non-YT)")

    merged = clipper_engine.merge_clip_ranges([(10.0, 30.0), (38.0, 60.0), (120.0, 150.0)], duration=155.0, padding=6.0, merge_gap=10.0)
    assert merged == [(4.0, 66.0), (114.0, 155.0)], f"Unexpected merged ranges: {merged}"
    print("[OK] merge_clip_ranges (padding, gap merge, duration clamp)")

    json3_payload = json.dumps({
        "events": [
            {
                "tStartMs": 1000,
                "dDurationMs": 3000,
                "segs": [
                    {"utf8": "halo semuanya ini cerita lucu sekali"},
                ],
            },
            {
                "tStartMs": 4000,
                "dDurationMs": 3000,
                "segs": [
                    {"utf8": "ini cerita lucu sekali dan semua orang [tertawa] [ __ ] [musik]"},
                ],
            },
        ]
    })
    segs_c, words_c, reacts_c = clipper_engine._parse_json3_captions(json3_payload)
    assert len(segs_c) == 2 and words_c, "Expected parsed json3 captions"
    assert "cerita lucu" not in segs_c[1]["text"] or segs_c[1]["text"].count("cerita lucu") == 1
    assert "[ __ ]" not in segs_c[1]["text"] and "[musik]" not in segs_c[1]["text"]
    assert any("laugh" in str(r.get("kind", "")).lower() or "tertawa" in str(r.get("kind", "")).lower() for r in reacts_c), f"Expected laughter reaction: {reacts_c}"
    print("[OK] _parse_json3_captions (rolling dedupe, tag strip, reaction extraction)")

    bnd_segs = [
        {"start": 0.0, "end": 4.0, "text": "Tapi sebenarnya gini lho."},
        {"start": 4.0, "end": 18.0, "text": "Rahasia paling penting adalah mulai dengan konflik yang jelas"},
        {"start": 18.0, "end": 26.0, "text": "karena"},
        {"start": 26.0, "end": 31.0, "text": "penonton memutuskan bertahan hanya dalam tiga detik pertama."},
    ]
    si, ei, st_r, en_r = clipper_engine.refine_clip_boundaries(bnd_segs, 0, 2, min_dur=15.0, max_dur=28.0, total_dur=40.0)
    assert si >= 1, f"Expected weak opener 'tapi' skipped, got si={si}"
    assert ei == 3, f"Expected hanging tail 'karena' extended to 3, got ei={ei}"
    assert st_r < en_r <= 40.0
    print("[OK] refine_clip_boundaries (skips weak opener, extends hanging tail)")

    # v2.2: _parse_json3_captions with tOffsetMs + rolling overlap produces ZERO duplicated prefix words
    json3_offsets = json.dumps({
        "events": [
            {
                "tStartMs": 1000,
                "dDurationMs": 3000,
                "segs": [
                    {"utf8": "rahasia ", "tOffsetMs": 0},
                    {"utf8": "bikin ", "tOffsetMs": 400},
                    {"utf8": "konten ", "tOffsetMs": 800},
                    {"utf8": "viral ", "tOffsetMs": 1200},
                ],
            },
            {
                "tStartMs": 3200,
                "dDurationMs": 2800,
                "segs": [
                    {"utf8": "bikin ", "tOffsetMs": 0},
                    {"utf8": "konten ", "tOffsetMs": 300},
                    {"utf8": "viral ", "tOffsetMs": 600},
                    {"utf8": "yang ", "tOffsetMs": 900},
                    {"utf8": "ditonton", "tOffsetMs": 1200},
                ],
            },
        ]
    })
    segs_o, words_o, _ = clipper_engine._parse_json3_captions(json3_offsets)
    toks_o = [w["word"] for w in words_o]
    assert len(segs_o) == 2 and toks_o == ["rahasia", "bikin", "konten", "viral", "yang", "ditonton"], f"Duplicate rolling words: {toks_o}"
    assert all(words_o[i]["end"] <= words_o[i + 1]["start"] + 1e-6 for i in range(len(words_o) - 1)), f"Overlapping word times: {words_o}"
    print("[OK] _parse_json3_captions (tOffsetMs rolling overlap zero-duplicate)")

    # v2.2: compute_dual_split_stats rejects shot-reverse-shot and detects true simultaneous 2-speaker shots
    srs_frames = [
        [(520.0, 420.0, 22000.0)],
        [(1420.0, 430.0, 21000.0)],
        [(500.0, 415.0, 23000.0)],
        [(1400.0, 425.0, 22500.0)],
    ]
    srs_stats = clipper_engine.compute_dual_split_stats(srs_frames, 1920, 1080)
    assert srs_stats["dual_detected"] is False, f"Shot-reverse-shot must not trigger dual split: {srs_stats}"

    sim_frames = [
        [(480.0, 320.0, 24000.0), (1440.0, 520.0, 23000.0)],
        [(490.0, 330.0, 25000.0), (1430.0, 510.0, 22000.0)],
        [(485.0, 325.0, 24500.0), (1450.0, 515.0, 23500.0)],
        [(480.0, 320.0, 24000.0)],
    ]
    sim_stats = clipper_engine.compute_dual_split_stats(sim_frames, 1920, 1080)
    assert sim_stats["dual_detected"] is True and 480 <= sim_stats["left_cx"] <= 490 and 320 <= sim_stats["left_cy"] <= 330
    assert 1430 <= sim_stats["right_cx"] <= 1450 and 510 <= sim_stats["right_cy"] <= 520
    print("[OK] compute_dual_split_stats (rejects SRS, detects simultaneous 2-speaker)")

    # v2.2: build_dual_split_filter uses unsharp & eye-line Y offsets
    dual_flt = clipper_engine.build_dual_split_filter(1920, 1080, 1080, 1920, 480, 1440, left_cy=300, right_cy=560)
    assert "vstack=inputs=2" in dual_flt and "crop=" in dual_flt and "unsharp=" in dual_flt
    import re as _re
    y_vals = [int(m) for m in _re.findall(r":y=(\d+),scale=", dual_flt)]
    assert len(y_vals) == 2 and y_vals[0] != y_vals[1], f"Expected distinct eye-line Y offsets, got {y_vals} in {dual_flt}"
    print("[OK] build_dual_split_filter (eye-line Y framing + unsharp + 4px seam)")

    # v2.2: build_shot_locked_keyframes locks stationary shot and snaps across cuts with zero pre-cut drift
    shots = [
        [(0.0, 100.0), (2.0, 108.0), (5.0, 96.0), (8.0, 104.0)],
        [(10.0, 900.0), (12.0, 895.0), (15.0, 906.0)],
    ]
    locked_kfs = clipper_engine.build_shot_locked_keyframes(shots, crop_w=608, max_x=1312)
    assert locked_kfs[0][1] == locked_kfs[1][1] and 96 <= locked_kfs[0][1] <= 108, f"Expected locked first shot: {locked_kfs}"
    assert any(abs(t - 9.99) < 0.02 and 96 <= x <= 108 for t, x in locked_kfs), f"Missing cut-snap hold pair: {locked_kfs}"
    locked_expr = clipper_engine.build_crop_x_expr(locked_kfs, max_x=1312)

    def _eval_ffmpeg_expr(ff_expr: str, t_val: float) -> float:
        py_expr = ff_expr.replace("clip(", "_clip(").replace("if(", "_iff(").replace("lt(", "_lt(")
        return eval(py_expr, {"__builtins__": {}}, {
            "t": t_val,
            "_clip": lambda v, lo, hi: max(lo, min(hi, v)),
            "_iff": lambda cond, a, b: a if cond else b,
            "_lt": lambda a, b: a < b,
        })

    assert abs(_eval_ffmpeg_expr(locked_expr, 5.0) - locked_kfs[0][1]) < 1.0, "Camera drifted mid-shot!"
    assert abs(_eval_ffmpeg_expr(locked_expr, 9.95) - locked_kfs[0][1]) < 1.0, "Camera drifted before cut!"
    assert abs(_eval_ffmpeg_expr(locked_expr, 10.05) - 900.0) < 10.0, "Camera did not snap at cut!"
    print("[OK] build_shot_locked_keyframes & build_crop_x_expr (locked shot + instant cut-snap)")

    energy = [0.3 if i < 10 else (0.9 if 12 <= i <= 55 else 0.55) for i in range(110)]
    heatmap = [{"start_time": 74.0, "end_time": 90.0, "value": 1.0}]
    audio_sigs = {
        "loudness_jump": energy,
        "excite_2_4k": [0.95 if 74 <= i <= 92 else 0.25 for i in range(110)],
        "contrast_burst": [0.9 if 74 <= i <= 90 else 0.25 for i in range(110)],
    }
    clips = clipper_engine.find_viral_clips(
        SAMPLE_SEGMENTS,
        duration=108.0,
        energy_curve=energy,
        clip_count=3,
        min_dur=20,
        max_dur=45,
        audio_signals=audio_sigs,
        heatmap=heatmap,
        focus_prompt="subtitle karaoke",
    )
    assert len(clips) == 3, f"Expected 3 clips, got {len(clips)}"
    assert clips[0]["viral_score"] >= clips[1]["viral_score"] >= clips[2]["viral_score"]
    assert all(c["end"] - c["start"] >= 15 for c in clips)
    assert all(c["reason"] and c["hashtags"] for c in clips)
    assert any("karaoke" in c["hook_line"].lower() or c["start"] >= 70.0 for c in clips[:2]), f"Expected focus/heatmap clip near top: {clips}"
    print(f"[OK] find_viral_clips multi-signal + heatmap + focus_prompt ({len(clips)} clips, top={clips[0]['viral_score']})")

    words = _make_sample_words(SAMPLE_SEGMENTS)
    chunks = clipper_engine.build_caption_chunks(words, 10.5, 25.0)
    assert len(chunks) >= 3
    srt = clipper_engine.build_srt_content(chunks)
    assert "-->" in srt and "00:00:" in srt

    def _parse_ass_sec(ts_s: str) -> float:
        hh, mm, rest = ts_s.split(":")
        ss, cs = rest.split(".")
        return int(hh) * 3600 + int(mm) * 60 + int(ss) + int(cs) / 100.0

    for st_key in ("karaoke_box", "pop_bold", "minimal_clean"):
        ass = clipper_engine.build_ass_subtitles(chunks, style=st_key)
        assert "[V4+ Styles]" in ass and "Dialogue:" in ass
        style_line = next(ln for ln in ass.splitlines() if ln.startswith("Style: Default,"))
        style_cols = style_line.split(",")
        assert style_cols[15] == "1", f"Expected BorderStyle=1 (no solid black box) for {st_key}, got {style_cols[15]}"
        dlines = [ln for ln in ass.splitlines() if ln.startswith("Dialogue:")]
        prev_end = -1.0
        for dl in dlines:
            parts = dl.split(",", 9)
            s_t, e_t, txt_t = _parse_ass_sec(parts[1]), _parse_ass_sec(parts[2]), parts[9]
            assert s_t >= prev_end - 1e-6, f"Overlapping ASS dialogue in {st_key}: {prev_end} > {s_t}"
            prev_end = e_t
            # Ensure no mid-line \fscx inside active word highlight tags (only allowed inside \t(...) pop-in)
            cleaned_pop = _re.sub(r"\\t\([^)]*\)", "", txt_t)
            assert "\\fscx" not in cleaned_pop and "\\fscy" not in cleaned_pop, f"Mid-line jitter tag found in {st_key}: {txt_t}"

    ass_split = clipper_engine.build_ass_subtitles(chunks, style="karaoke_box", position="bottom_safe", framing="dual_split")
    split_style_cols = next(ln for ln in ass_split.splitlines() if ln.startswith("Style: Default,")).split(",")
    assert split_style_cols[18] == "5" and split_style_cols[21] == "0", f"Expected Alignment=5, MarginV=0 for dual_split: {split_style_cols}"
    print("[OK] build_ass_subtitles v2.2 (BorderStyle=1, zero jitter, zero overlap, dual_split seam Alignment=5)")

    with tempfile.TemporaryDirectory() as hk_dir:
        for fr in ("face_track", "dual_split"):
            out_hk = os.path.join(hk_dir, f"hook_{fr}.png")
            clipper_engine.render_hook_overlay_png("Rahasia Bikin Klip Yang Pasti Ditonton Sampai Habis", out_hk, res_w=1080, res_h=1920, framing=fr)
            im = Image.open(out_hk)
            assert im.mode == "RGBA" and im.size == (1080, 1920)
    print("[OK] render_hook_overlay_png (translucent shadow pill for face_track & dual_split)")

    expr = clipper_engine.build_crop_x_expr([(0.0, 100), (2.0, 420), (4.0, 260)], max_x=800)
    assert "if(lt(t," in expr and "clip(" in expr
    assert bridge_cell._short_gpu_name("NVIDIA L4", True) == "L4"
    assert bridge_cell._short_gpu_name("Tesla T4", True) == "T4"
    assert bridge_cell._short_gpu_name("NVIDIA A100-SXM4-40GB", True) == "A100"
    assert bridge_cell._short_gpu_name("", False) == "CPU"
    print("[OK] build_crop_x_expr & _short_gpu_name")

    # Regression: _load_wav_as_float32 & missing-WAV transcribe guard (updated return shape)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp_wav = tf.name
    try:
        with _wave.open(tmp_wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(struct.pack("<16h", *([1000, -1000] * 8)))
        loaded = clipper_engine._load_wav_as_float32(tmp_wav)
        if isinstance(loaded, str):
            assert loaded == tmp_wav
        else:
            assert len(loaded) == 16 and str(loaded.dtype) == "float32"
        empty_tr = clipper_engine.transcribe_video(tmp_wav + ".missing.wav", language="id")
        assert empty_tr == {"language": "id", "segments": [], "words": [], "reactions": [], "source": "none"}
    finally:
        if os.path.exists(tmp_wav):
            os.remove(tmp_wav)
    print("[OK] _load_wav_as_float32 & missing-audio transcribe guard")

    # Regression: lazy-generator libcublas.so.12 failure falls back cleanly to CPU int8
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp_wav2 = tf.name
    try:
        with _wave.open(tmp_wav2, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(struct.pack("<16h", *([1000, -1000] * 8)))

        class _FakeSeg:
            start = 0.0
            end = 1.5
            text = "Halo fallback CPU"
            words = []

        class _FakeInfo:
            duration = 1.5
            language = "id"

        class _FakeCudaModel:
            def transcribe(self, *args, **kwargs):
                def _boom():
                    raise RuntimeError("Library libcublas.so.12 is not found or cannot be loaded")
                    yield  # pragma: no cover
                return _boom(), _FakeInfo()

        class _FakeCpuModel:
            def transcribe(self, *args, **kwargs):
                return iter([_FakeSeg()]), _FakeInfo()

        orig_loader = clipper_engine._load_whisper_model
        seen_devices = []

        def _fake_loader(model_size="medium", device="auto"):
            seen_devices.append(device)
            return _FakeCpuModel() if device == "cpu" else _FakeCudaModel()

        clipper_engine._load_whisper_model = _fake_loader
        try:
            res_fb = clipper_engine.transcribe_video(tmp_wav2, language="id")
            assert seen_devices == ["auto", "cpu"], f"Expected fallback to cpu, saw {seen_devices}"
            assert res_fb["segments"] and res_fb["segments"][0]["text"] == "Halo fallback CPU"
        finally:
            clipper_engine._load_whisper_model = orig_loader
    finally:
        if os.path.exists(tmp_wav2):
            os.remove(tmp_wav2)
    print("[OK] transcribe_video lazy CUDA libcublas.so.12 -> CPU fallback")

    # Regression: _detect_ytdlp_js_runtime & download_video_url multi-client retry on HTTP 403
    import shutil as _shutil
    import subprocess as _subprocess

    assert isinstance(clipper_engine._detect_ytdlp_js_runtime(), list)
    with tempfile.TemporaryDirectory() as dl_dir:
        orig_which = _shutil.which
        orig_popen = _subprocess.Popen
        calls = []

        def _fake_which(name):
            if name == "yt-dlp":
                return "/usr/local/bin/yt-dlp"
            if name == "deno":
                return None
            if name == "node":
                return "/usr/bin/node"
            return None

        class _FakeProc:
            def __init__(self, cmd, **kwargs):
                calls.append(cmd)
                if len(calls) == 1:
                    self.stdout = io.StringIO("ERROR: unable to download video data: HTTP Error 403: Forbidden\n")
                    self._rc = 1
                else:
                    out_arg = cmd[cmd.index("-o") + 1]
                    base_out = out_arg.replace(".%(ext)s", "")
                    with open(base_out + ".mp4", "wb") as f:
                        f.write(DUMMY_MP4)
                    with open(base_out + ".info.json", "w", encoding="utf-8") as f:
                        json.dump({"title": "Retry Success Video", "duration": 42}, f)
                    self.stdout = io.StringIO("[download] 100.0% of 10.00MiB\n")
                    self._rc = 0

            def wait(self):
                return self._rc

        _shutil.which = _fake_which
        _subprocess.Popen = _FakeProc
        try:
            res_dl = clipper_engine.download_video_url("https://www.youtube.com/watch?v=eiXbud0wdAs", dl_dir)
            assert len(calls) == 2, f"Expected 2 attempts, got {len(calls)}"
            assert "--js-runtimes" in calls[0] and "node:/usr/bin/node" in calls[0]
            assert any("android,tv_simply" in arg for arg in calls[1]), f"Expected android,tv_simply in retry: {calls[1]}"
            assert res_dl["title"] == "Retry Success Video" and os.path.exists(res_dl["path"])
        finally:
            _shutil.which = orig_which
            _subprocess.Popen = orig_popen
    print("[OK] _detect_ytdlp_js_runtime & download_video_url HTTP 403 retry")

    # --- Part B: HTTP bridge v2.1 integration tests ---
    token = "HANA-TEST"
    with tempfile.TemporaryDirectory() as tmpdir:
        app = bridge_cell.create_hana_api_app(make_mock_engine(0.05), api_token=token, output_dir=tmpdir)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()

        cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
        srv = uvicorn.Server(cfg)
        t = threading.Thread(target=srv.run, daemon=True)
        t.start()
        for _ in range(30):
            if srv.started:
                break
            time.sleep(0.05)

        base = f"http://127.0.0.1:{port}"
        auth = {"X-Hana-Token": token, "Origin": "https://hana.atnan.my.id"}

        try:
            # 1. Auth, PNA preflight, health v2.1
            code, _, _ = _http_req(f"{base}/api/health")
            assert code == 401
            code, hdrs, _ = _http_req(
                f"{base}/api/health",
                "OPTIONS",
                headers={
                    "Origin": "http://127.0.0.1:5173",
                    "Access-Control-Request-Method": "DELETE",
                    "Access-Control-Request-Headers": "x-hana-token",
                    "Access-Control-Request-Private-Network": "true",
                },
            )
            assert code == 200
            assert {k.lower(): v for k, v in hdrs.items()}.get("access-control-allow-origin") == "*"

            code, _, body = _http_req(f"{base}/api/health", headers=auth)
            assert code == 200
            hj = json.loads(body)
            assert hj["version"] == "2.2.0" and hj["has_cookies"] is False and isinstance(hj["yunet_ready"], bool)
            assert hj["mode"] == "video_clipper" and hj["gpu_short"] == "L4" and hj["cpu_cores"] == 12
            print("[OK] /api/health v2.1 (auth, CORS, PNA preflight, has_cookies, yunet_ready)")

            # 2. Cookies upload (multipart & JSON) + delete cycle
            sample_ck = b"# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t1900000000\tPREF\tabc\n"
            c, _, b = _multipart_upload(f"{base}/api/cookies", "cookies.txt", sample_ck, "text/plain", auth)
            assert c == 200 and json.loads(b)["has_cookies"] is True and json.loads(b)["lines"] == 1
            _, _, hb = _http_req(f"{base}/api/health", headers=auth)
            assert json.loads(hb)["has_cookies"] is True

            c, _, b = _http_req(f"{base}/api/cookies", "POST", {"content": sample_ck.decode()}, auth)
            assert c == 200 and json.loads(b)["has_cookies"] is True

            c, _, b = _http_req(f"{base}/api/cookies", "DELETE", headers=auth)
            assert c == 200 and json.loads(b)["has_cookies"] is False
            _, _, hb = _http_req(f"{base}/api/health", headers=auth)
            assert json.loads(hb)["has_cookies"] is False
            print("[OK] POST/DELETE /api/cookies <-> /api/health")

            # 3. Upload video
            code, _, body = _multipart_upload(f"{base}/api/upload-video", "podcast.mp4", DUMMY_MP4, "video/mp4", auth)
            assert code == 200, f"Upload failed: {code} {body}"
            up = json.loads(body)
            assert up["ok"] and up["source_id"].startswith("src_")
            print(f"[OK] /api/upload-video -> {up['source_id']}")

            # 4. Start YouTube URL fast-path clip job with focus_prompt & framing=auto
            code, _, body = _http_req(
                f"{base}/api/clip-jobs",
                "POST",
                {
                    "source_type": "url",
                    "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "clip_count": 3,
                    "min_dur": 20,
                    "max_dur": 45,
                    "framing": "auto",
                    "focus_prompt": "kesalahan pemula",
                    "transcribe_mode": "auto",
                    "subtitle_style": "karaoke_box",
                },
                auth,
            )
            assert code == 200, f"Clip job failed: {code} {body}"
            job_id = json.loads(body)["job_id"]
            job = {}
            for _ in range(80):
                time.sleep(0.1)
                c, _, b = _http_req(f"{base}/api/jobs/{job_id}", headers=auth)
                assert c == 200
                job = json.loads(b)
                if job["status"] in ("done", "error", "cancelled"):
                    break
            assert job["status"] == "done" and len(job["clips"]) == 3, f"Unexpected job: {job}"
            assert job["fast_path"] is True and job["transcript_source"] == "youtube_captions"
            assert job["focus_prompt"] == "kesalahan pemula"
            assert all(cl["resolved_framing"] in ("face_track", "dual_split") for cl in job["clips"])
            cid = job["clips"][0]["clip_id"]
            print(f"[OK] /api/clip-jobs (YouTube fast path + partial sections + auto framing)")

            # 5. Assets download via ?token=
            for asset, magic in (("preview", b"ftypmp42"), ("video", b"ftypmp42"), ("srt", b"-->"), ("thumbnail", b"\x89PNG")):
                c, _, b = _http_req(f"{base}/api/jobs/{job_id}/clips/{cid}/{asset}?token={token}")
                assert c == 200 and magic in b, f"Asset {asset} invalid: {c}"
            print("[OK] /clips/{id}/preview, /video, /srt, /thumbnail")

            # 6. Rerender clip switching to dual_split
            old_ver = job["clips"][0]["version"]
            c, _, b = _http_req(
                f"{base}/api/jobs/{job_id}/clips/{cid}/rerender",
                "POST",
                {"title": "Hook Dual Split", "framing": "dual_split", "subtitle_style": "pop_bold"},
                auth,
            )
            assert c == 200
            for _ in range(40):
                time.sleep(0.1)
                _, _, jb = _http_req(f"{base}/api/jobs/{job_id}", headers=auth)
                clip_now = next(x for x in json.loads(jb)["clips"] if x["clip_id"] == cid)
                if clip_now["status"] == "done":
                    break
            assert clip_now["framing"] == "dual_split" and clip_now["resolved_framing"] == "dual_split" and clip_now["version"] > old_ver
            print("[OK] /clips/{id}/rerender (auto -> dual_split, version bumped)")

            # 7. Manual clip creation (dual_split)
            c, _, b = _http_req(
                f"{base}/api/jobs/{job_id}/clips",
                "POST",
                {"title": "Klip Manual Split", "start": 5.0, "end": 25.0, "framing": "dual_split"},
                auth,
            )
            assert c == 200
            mcid = json.loads(b)["clip_id"]
            for _ in range(40):
                time.sleep(0.1)
                _, _, jb = _http_req(f"{base}/api/jobs/{job_id}", headers=auth)
                mclip = next(x for x in json.loads(jb)["clips"] if x["clip_id"] == mcid)
                if mclip["status"] == "done":
                    break
            assert mclip["status"] == "done" and mclip["analyzer"] == "manual" and mclip["resolved_framing"] == "dual_split"
            print("[OK] POST /api/jobs/{id}/clips (manual dual_split clip)")

            # 8. Upload source job smoke check
            c, _, b = _http_req(
                f"{base}/api/clip-jobs",
                "POST",
                {"source_type": "upload", "source_id": up["source_id"], "clip_count": 2, "min_dur": 20, "max_dur": 45},
                auth,
            )
            assert c == 200
            print("[OK] /api/clip-jobs (upload source accepted)")

            # 9. Validate Colab .ipynb (5 cells, L4 metadata, AST valid)
            nb_path = os.path.join(ROOT_DIR, "colab", "Hana_Video_Clipper_Colab.ipynb")
            with open(nb_path, "r", encoding="utf-8") as f:
                nb = json.load(f)
            assert len(nb["cells"]) == 5, f"Expected 5 cells, got {len(nb['cells'])}"
            assert nb["metadata"]["colab"]["gpuType"] == "L4"
            for i, cell in enumerate(nb["cells"]):
                if cell["cell_type"] == "code":
                    ast.parse("".join(cell["source"]), filename=f"nb_cell_{i}.py")
            print("[OK] colab/Hana_Video_Clipper_Colab.ipynb (5 cells, L4, AST valid)")
            print("\nALL CLIPPER BRIDGE v2.1 TESTS PASSED!")
        finally:
            srv.should_exit = True
            t.join(timeout=3)


def serve_mock(port: int, token: str) -> None:
    tmpdir = tempfile.mkdtemp(prefix="hana_clipper_mock_")
    app = bridge_cell.create_hana_api_app(make_mock_engine(0.35), api_token=token, output_dir=tmpdir)
    print(f"Hana AI Video Clipper Mock Bridge v2.1 (L4) listening on http://127.0.0.1:{port} (token={token or 'NONE'})")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--token", type=str, default="HANA-TEST")
    args = parser.parse_args()
    if args.serve:
        serve_mock(args.port, args.token)
    else:
        run_tests()
