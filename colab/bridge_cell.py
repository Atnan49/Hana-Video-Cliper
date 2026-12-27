# @title 9. Jalankan API Server Bridge untuk Website Hana Video Clipper
# Menghubungkan mesin animasi 9:16 Google Colab ke website Hana Video Clipper
# melalui Cloudflare Quick Tunnel (HTTPS gratis, tanpa akun atau token Cloudflare).

PORT = 8000  # @param {type:"integer"}
PAKAI_TOKEN = True  # @param {type:"boolean"}
TOKEN_KUSTOM = ""  # @param {type:"string"}
STUDIO_URL = "https://atnan49.github.io/Hana-Video-Cliper/"  # @param {type:"string"}

import asyncio
import hmac
import importlib.util
import inspect
import io
import math
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, Optional

REQUIRED_ENGINE_KEYS = (
    "THEMES",
    "SCENE_RENDERERS",
    "INDONESIAN_VOICES",
    "WIDTH",
    "HEIGHT",
    "validate_project",
    "find_font",
    "get_font",
    "_estimate_word_timings",
    "build_caption_chunks",
    "draw_dynamic_subtitle",
    "get_scene_sfx_times",
    "_build_scene_schedule",
    "generate_narration",
    "build_master_audio",
    "export_srt",
    "render_scene_frame",
    "_render_timeline_frame",
)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg"}
MAX_UPLOAD_BYTES = 30 * 1024 * 1024  # 30 MB


def _sanitize_stem(name: str, fallback: str = "hana_video") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(name or "").strip()).strip("_-")
    return (cleaned[:64] or fallback)


def _sanitize_filename(name: str, default_ext: str = "") -> str:
    base = os.path.basename(str(name or "file"))
    stem, ext = os.path.splitext(base)
    safe_stem = _sanitize_stem(stem, fallback="asset")
    safe_ext = re.sub(r"[^a-zA-Z0-9.]+", "", ext.lower()) or default_ext
    return f"{safe_stem}{safe_ext}"


def _detect_gpu_name(engine: Dict[str, Any]) -> str:
    explicit = str(engine.get("GPU_NAME") or "").strip()
    if explicit:
        return explicit
    if "_DETECTED_GPU_NAME" in engine:
        return str(engine.get("_DETECTED_GPU_NAME") or "")
    detected = ""
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode == 0 and res.stdout:
            for line in res.stdout.splitlines():
                line = line.strip()
                if line:
                    detected = line
                    break
    except Exception:
        detected = ""
    engine["_DETECTED_GPU_NAME"] = detected
    return detected


def _short_gpu_name(gpu_name: str, has_nvenc: bool) -> str:
    raw = str(gpu_name or "").strip()
    m = re.search(r"\b(H100|A100|L40S|L40|L4|T4|V100|P100|A10G|K80|RTX\s*\d{3,4}(?:\s*Ti)?)\b", raw, re.IGNORECASE)
    if m:
        return re.sub(r"\s+", "", m.group(1)).upper()
    if raw and len(raw) <= 10:
        return raw
    return "GPU" if has_nvenc else "CPU"


def _build_storyboard_png_bytes(engine: Dict[str, Any], project: Dict[str, Any], show_safe_zone: bool = False) -> bytes:
    from PIL import Image, ImageDraw

    validate_project = engine["validate_project"]
    validate_project(project, verbose=False)

    themes = engine["THEMES"]
    width = engine["WIDTH"]
    height = engine["HEIGHT"]
    theme_name = project.get("theme", "cyber_ai")
    series_tag = project.get("series_tag", "FAKTA & TEKNOLOGI")
    subtitle_style = project.get("subtitle_style", "karaoke_box")
    watermark = project.get("watermark", "")
    scenes = project["scenes"]

    render_scene_frame = engine["render_scene_frame"]
    estimate_words = engine["_estimate_word_timings"]
    build_chunks = engine["build_caption_chunks"]
    draw_sub = engine["draw_dynamic_subtitle"]
    get_font = engine["get_font"]

    thumbs = []
    tw, th = 360, 640
    for idx, sc in enumerate(scenes):
        fake_dur = 6.0
        narr = str(sc.get("narration", "")).strip()
        sample_words = estimate_words(" ".join(narr.split()[:5]) or "Contoh subtitle dinamis", 0.0, 2.2)
        chunks = build_chunks(sample_words)
        frame = render_scene_frame(
            sc,
            t_local=fake_dur * 0.72,
            scene_dur=fake_dur,
            global_t=idx * 2.0 + 1.5,
            theme_name=theme_name,
            series_tag=series_tag,
            caption_chunks=chunks,
            seed=100 + idx,
            scene_idx=idx,
            total_scenes=len(scenes),
            audio_level=0.62,
            subtitle_style=subtitle_style,
            watermark=watermark,
            show_safe_zone=show_safe_zone,
            include_subtitle=False,
        )
        ov_sub = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw_sub(ImageDraw.Draw(ov_sub, "RGBA"), 1.05, chunks, themes[theme_name], style=subtitle_style)
        img = (
            Image.alpha_composite(Image.fromarray(frame).convert("RGBA"), ov_sub)
            .convert("RGB")
            .resize((tw, th), Image.Resampling.LANCZOS)
        )
        d = ImageDraw.Draw(img, "RGBA")
        lbl = f"#{idx+1} {sc.get('type', 'hook').upper()}"
        fl = get_font(16, "extrabold")
        bb = d.textbbox((0, 0), lbl, font=fl)
        d.rounded_rectangle(
            [12, th - 42, 30 + bb[2] - bb[0], th - 12],
            radius=9,
            fill=(0, 0, 0, 195),
            outline=(255, 255, 255, 70),
            width=1,
        )
        d.text((21, th - 37), lbl, font=fl, fill=(255, 255, 255, 255))
        thumbs.append(img)

    cols = min(3, len(thumbs))
    rows = int(math.ceil(len(thumbs) / cols))
    pad = 18
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * th + (rows + 1) * pad), (9, 9, 11))
    for i, im in enumerate(thumbs):
        r, c = divmod(i, cols)
        sheet.paste(im, (pad + c * (tw + pad), pad + r * (th + pad)))

    buf = io.BytesIO()
    sheet.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _default_render_with_progress(
    engine: Dict[str, Any],
    project: Dict[str, Any],
    output_path: str,
    quality: str,
    on_progress: Callable[[str, float, str], None],
    cancel_event: threading.Event,
) -> Dict[str, Any]:
    """Merender MP4 + SRT + Thumbnail menggunakan fungsi Cell 2-5 dengan laporan progres."""
    from PIL import Image

    t0 = time.time()
    engine["validate_project"](project, verbose=False)

    out_dir = os.path.dirname(output_path) or "."
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(output_path)[0]
    srt_path = stem + ".srt"
    thumb_path = stem + "_thumb.png"
    master_wav = stem + "_master.wav"

    themes = engine["THEMES"]
    voices_map = engine["INDONESIAN_VOICES"]
    width = engine["WIDTH"]
    height = engine["HEIGHT"]

    theme_name = project.get("theme", "cyber_ai")
    theme = themes[theme_name]
    voice_key = project.get("voice", "pria")
    voice = voices_map.get(voice_key, voice_key)
    rate = project.get("voice_rate", "+8%")
    series_tag = project.get("series_tag", "FAKTA & TEKNOLOGI")
    subtitle_style = project.get("subtitle_style", "karaoke_box")
    watermark = project.get("watermark", "")
    bgm_style = project.get("bgm_style", theme.get("default_bgm", "cyber"))
    bgm_volume = float(project.get("bgm_volume", 0.22))
    enable_sfx = bool(project.get("enable_sfx", True))
    transition = project.get("transition", "crossfade")
    trans_dur = float(project.get("transition_duration", 0.35))
    pad_after = max(
        float(project.get("scene_padding", 0.50)),
        trans_dur + 0.14 if transition in ("crossfade", "slide_up") else 0.30,
    )

    is_draft = str(quality).lower() == "draft"
    fps = 20 if is_draft else 30

    scenes = project["scenes"]
    total_scenes = len(scenes)
    prepared = []

    for idx, sc in enumerate(scenes):
        if cancel_event.is_set():
            raise RuntimeError("CANCELLED")
        pct = 5.0 + (20.0 * idx / max(1, total_scenes))
        on_progress("narration", pct, f"Menyiapkan narasi scene {idx + 1}/{total_scenes}...")
        narr = str(sc.get("narration", "")).strip()
        if narr:
            info = engine["generate_narration"](narr, voice=voice, rate=rate, use_cache=True)
            dur = info["duration"] + pad_after
            chunks = engine["build_caption_chunks"](info["words"])
            samples = info["samples"]
            eng = info["engine"]
        else:
            dur = float(sc.get("duration", 4.0))
            chunks, samples, eng = [], None, "hening"
        prepared.append({
            "scene": sc,
            "duration": dur,
            "chunks": chunks,
            "samples": samples,
            "sfx_times": engine["get_scene_sfx_times"](sc, dur),
            "engine": eng,
            "offset": 0.0,
        })

    if cancel_event.is_set():
        raise RuntimeError("CANCELLED")

    total_dur, overlap = engine["_build_scene_schedule"](prepared, transition, trans_dur)
    on_progress("audio", 27.0, "Meracik audio studio (BGM, auto-ducking & SFX)...")
    _, audio_levels = engine["build_master_audio"](
        prepared,
        total_dur,
        fps,
        master_wav,
        bgm_style=bgm_style,
        bgm_volume=bgm_volume,
        enable_sfx=enable_sfx,
    )
    engine["export_srt"](prepared, srt_path)

    if cancel_event.is_set():
        if os.path.exists(master_wav):
            os.remove(master_wav)
        raise RuntimeError("CANCELLED")

    on_progress("thumbnail", 35.0, "Membuat cover thumbnail...")
    first = prepared[0]
    thumb_arr = engine["render_scene_frame"](
        first["scene"],
        first["duration"] * 0.65,
        first["duration"],
        1.2,
        theme_name,
        series_tag,
        [],
        seed=100,
        scene_idx=0,
        total_scenes=total_scenes,
        audio_level=0.55,
        subtitle_style=subtitle_style,
        watermark=watermark,
        include_subtitle=False,
    )
    Image.fromarray(thumb_arr).save(thumb_path, optimize=True)

    use_nvenc = bool(engine.get("HAS_NVENC", False))
    encoder_name = "h264_nvenc" if use_nvenc else "libx264"
    v_args = (
        ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22" if is_draft else "20"]
        if use_nvenc
        else ["-c:v", "libx264", "-preset", "veryfast" if is_draft else "fast", "-crf", "22" if is_draft else "20"]
    )
    vf_args = ["-vf", "scale=720:1280:flags=lanczos"] if is_draft else []

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "pipe:0",
        "-i", master_wav,
        *vf_args, *v_args,
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", output_path,
    ]

    total_frames = max(1, int(math.ceil(total_dur * fps)))
    cpu_cores = int(engine.get("CPU_CORES", os.cpu_count() or 2))
    workers = max(2, min(8, cpu_cores))
    batch_size = min(16, workers * 2)
    on_progress("frames", 38.0, f"Merender 0/{total_frames} frame ({encoder_name} · {workers} worker)...")

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    render_tl = engine["_render_timeline_frame"]

    def _worker(fi: int) -> bytes:
        return render_tl(
            fi, fps, prepared, total_dur, transition, trans_dur, overlap,
            theme_name, series_tag, subtitle_style, watermark, audio_levels,
        ).tobytes()

    done_frames = 0
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for start in range(0, total_frames, batch_size):
                if cancel_event.is_set():
                    raise RuntimeError("CANCELLED")
                idxs = range(start, min(total_frames, start + batch_size))
                for raw in pool.map(_worker, idxs):
                    if cancel_event.is_set():
                        raise RuntimeError("CANCELLED")
                    assert proc.stdin is not None
                    proc.stdin.write(raw)
                    done_frames += 1
                pct = 38.0 + (60.0 * done_frames / total_frames)
                on_progress("frames", pct, f"Merender {done_frames}/{total_frames} frame ({encoder_name} · {workers} worker)...")

        assert proc.stdin is not None and proc.stderr is not None
        proc.stdin.close()
        stderr_out = proc.stderr.read().decode(errors="ignore")
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg gagal ({encoder_name}): {stderr_out[:400]}")
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        raise
    finally:
        if os.path.exists(master_wav):
            os.remove(master_wav)

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    elapsed = time.time() - t0
    return {
        "video_path": output_path,
        "srt_path": srt_path,
        "thumbnail_path": thumb_path,
        "duration": total_dur,
        "size_mb": round(size_mb, 2),
        "encoder": encoder_name,
        "elapsed": round(elapsed, 1),
    }


def create_hana_api_app(
    engine: Dict[str, Any],
    api_token: str = "",
    output_dir: str = "/content/output",
):
    """Bangun aplikasi FastAPI untuk menjembatani website Hana Video Clipper ke Colab."""
    from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import FileResponse, JSONResponse, Response

    os.makedirs(output_dir, exist_ok=True)
    uploads_dir = os.path.join(output_dir, "_uploads")
    jobs_dir = os.path.join(output_dir, "_jobs")
    os.makedirs(uploads_dir, exist_ok=True)
    os.makedirs(jobs_dir, exist_ok=True)

    app = FastAPI(title="Hana Video Clipper Engine API", version="1.0.0")
    cors_kwargs: Dict[str, Any] = {
        "allow_origins": ["*"],
        "allow_credentials": False,
        "allow_methods": ["*"],
        "allow_headers": ["*"],
        "expose_headers": ["Content-Disposition"],
    }
    if "allow_private_network" in inspect.signature(CORSMiddleware.__init__).parameters:
        cors_kwargs["allow_private_network"] = True
    app.add_middleware(CORSMiddleware, **cors_kwargs)

    expected_token = str(api_token or "").strip()
    jobs: Dict[str, Dict[str, Any]] = {}
    jobs_lock = threading.Lock()
    render_lock = threading.Lock()

    def verify_auth(request: Request, token: Optional[str] = Query(default=None)) -> None:
        if not expected_token:
            return
        provided = (request.headers.get("X-Hana-Token") or token or "").strip()
        if not provided or not hmac.compare_digest(provided, expected_token):
            raise HTTPException(status_code=401, detail="Token keamanan tidak valid atau kosong.")

    def _public_job(job: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "stage": job["stage"],
            "progress": round(float(job["progress"]), 1),
            "message": job["message"],
            "error": job["error"],
            "result": job["result"],
        }

    @app.get("/api/health")
    def health(_: None = Depends(verify_auth)):
        has_nvenc = bool(engine.get("HAS_NVENC", False))
        gpu_name = _detect_gpu_name(engine)
        gpu_short = _short_gpu_name(gpu_name, has_nvenc)
        find_font = engine.get("find_font")
        font_ready = bool(find_font("extrabold")) if callable(find_font) else False
        return {
            "ok": True,
            "app": "Hana Video Clipper Engine",
            "version": "1.0.0",
            "gpu_nvenc": has_nvenc,
            "gpu_name": gpu_name or ("NVIDIA GPU" if has_nvenc else "CPU"),
            "gpu_short": gpu_short,
            "encoder": "h264_nvenc" if has_nvenc else "libx264",
            "cpu_cores": int(engine.get("CPU_CORES", os.cpu_count() or 2)),
            "themes": list(engine["THEMES"].keys()),
            "templates": list(engine["SCENE_RENDERERS"].keys()),
            "voices": dict(engine.get("INDONESIAN_VOICES", {})),
            "font_ready": font_ready,
            "auth_required": bool(expected_token),
        }

    @app.post("/api/validate")
    def validate_endpoint(payload: Dict[str, Any], _: None = Depends(verify_auth)):
        project = payload.get("project") if isinstance(payload, dict) else None
        if not isinstance(project, dict):
            raise HTTPException(status_code=400, detail="Payload harus memiliki objek 'project'.")
        try:
            warnings = engine["validate_project"](project, verbose=False)
            return {"valid": True, "warnings": list(warnings or [])}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/preview-storyboard")
    def preview_storyboard_endpoint(payload: Dict[str, Any], _: None = Depends(verify_auth)):
        project = payload.get("project") if isinstance(payload, dict) else None
        show_safe_zone = bool(payload.get("show_safe_zone", False)) if isinstance(payload, dict) else False
        if not isinstance(project, dict):
            raise HTTPException(status_code=400, detail="Payload harus memiliki objek 'project'.")
        try:
            custom_sb = engine.get("render_storyboard_bytes")
            if callable(custom_sb):
                png_bytes = custom_sb(project, show_safe_zone)
            else:
                png_bytes = _build_storyboard_png_bytes(engine, project, show_safe_zone)
            return Response(content=png_bytes, media_type="image/png")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Gagal merender storyboard: {exc}")

    @app.post("/api/upload-media")
    async def upload_media(
        file: UploadFile = File(...),
        kind: str = Form("image"),
        _: None = Depends(verify_auth),
    ):
        kind_norm = str(kind or "image").lower().strip()
        if kind_norm not in ("image", "audio"):
            raise HTTPException(status_code=400, detail="Parameter 'kind' harus 'image' atau 'audio'.")

        orig_name = file.filename or ("upload.png" if kind_norm == "image" else "upload.mp3")
        ext = os.path.splitext(orig_name)[1].lower()
        allowed = IMAGE_EXTS if kind_norm == "image" else AUDIO_EXTS
        if ext not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Format file '{ext}' tidak didukung untuk {kind_norm}. Gunakan: {', '.join(sorted(allowed))}",
            )

        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="File kosong.")
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Ukuran file maksimal 30 MB.")

        safe_name = f"{uuid.uuid4().hex[:8]}_{_sanitize_filename(orig_name, default_ext=ext)}"
        dest_path = os.path.join(uploads_dir, safe_name)
        with open(dest_path, "wb") as f:
            f.write(content)

        return {
            "ok": True,
            "path": dest_path,
            "filename": safe_name,
            "size_bytes": len(content),
            "kind": kind_norm,
        }

    @app.post("/api/render")
    def start_render(payload: Dict[str, Any], _: None = Depends(verify_auth)):
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Body JSON tidak valid.")
        project = payload.get("project")
        quality = str(payload.get("quality", "hd")).lower()
        if quality not in ("hd", "draft"):
            quality = "hd"
        stem = _sanitize_stem(payload.get("filename", "hana_video"), fallback="hana_video")

        if not isinstance(project, dict):
            raise HTTPException(status_code=400, detail="Field 'project' wajib diisi.")
        try:
            engine["validate_project"](project, verbose=False)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        job_id = uuid.uuid4().hex[:12]
        cancel_event = threading.Event()
        job_dir = os.path.join(jobs_dir, job_id)
        os.makedirs(job_dir, exist_ok=True)
        out_mp4 = os.path.join(job_dir, f"{stem}.mp4")

        with jobs_lock:
            jobs[job_id] = {
                "job_id": job_id,
                "status": "queued",
                "stage": "queued",
                "progress": 0.0,
                "message": "Menunggu antrean render GPU...",
                "error": None,
                "result": None,
                "files": {},
                "filename": stem,
                "cancel_event": cancel_event,
            }

        def _update(stage: str, pct: float, message: str) -> None:
            with jobs_lock:
                j = jobs.get(job_id)
                if j and j["status"] not in ("done", "error", "cancelled"):
                    j["status"] = "running"
                    j["stage"] = stage
                    j["progress"] = max(0.0, min(99.0, float(pct)))
                    j["message"] = message

        def _worker_thread() -> None:
            with render_lock:
                if cancel_event.is_set():
                    with jobs_lock:
                        j = jobs[job_id]
                        j["status"] = "cancelled"
                        j["stage"] = "cancelled"
                        j["message"] = "Render dibatalkan."
                    return
                try:
                    _update("narration", 3.0, "Memulai proses render...")
                    renderer_fn = engine.get("render_video_with_progress")
                    if callable(renderer_fn):
                        res = renderer_fn(project, out_mp4, quality, _update, cancel_event)
                    else:
                        res = _default_render_with_progress(engine, project, out_mp4, quality, _update, cancel_event)

                    srt_preview = ""
                    if os.path.exists(res["srt_path"]):
                        with open(res["srt_path"], "r", encoding="utf-8", errors="ignore") as f:
                            srt_preview = "\n".join(f.read().splitlines()[:18])

                    with jobs_lock:
                        j = jobs[job_id]
                        j["status"] = "done"
                        j["stage"] = "done"
                        j["progress"] = 100.0
                        j["message"] = f"Selesai dalam {res.get('elapsed', 0)} detik"
                        j["files"] = {
                            "video": res["video_path"],
                            "srt": res["srt_path"],
                            "thumbnail": res["thumbnail_path"],
                        }
                        j["result"] = {
                            "duration": round(float(res.get("duration", 0.0)), 2),
                            "size_mb": round(float(res.get("size_mb", 0.0)), 2),
                            "encoder": res.get("encoder", "libx264"),
                            "elapsed": round(float(res.get("elapsed", 0.0)), 1),
                            "filename": f"{stem}.mp4",
                            "srt_preview": srt_preview,
                        }
                except Exception as exc:
                    with jobs_lock:
                        j = jobs[job_id]
                        if str(exc) == "CANCELLED" or cancel_event.is_set():
                            j["status"] = "cancelled"
                            j["stage"] = "cancelled"
                            j["message"] = "Render dibatalkan oleh pengguna."
                        else:
                            j["status"] = "error"
                            j["stage"] = "error"
                            j["error"] = str(exc)
                            j["message"] = f"Gagal render: {exc}"

        t = threading.Thread(target=_worker_thread, daemon=True)
        t.start()
        return {"job_id": job_id, "status": "queued"}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str, _: None = Depends(verify_auth)):
        with jobs_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job render tidak ditemukan.")
            return _public_job(job)

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, _: None = Depends(verify_auth)):
        with jobs_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job render tidak ditemukan.")
            job["cancel_event"].set()
            if job["status"] == "queued":
                job["status"] = "cancelled"
                job["stage"] = "cancelled"
                job["message"] = "Render dibatalkan."
            return {"ok": True, "status": "cancelling"}

    def _serve_asset(job_id: str, asset_key: str, media_type: str, ext: str):
        with jobs_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job render tidak ditemukan.")
            path = job.get("files", {}).get(asset_key)
            fname = f"{job['filename']}{ext}"
        if not path or not os.path.exists(path):
            raise HTTPException(status_code=404, detail=f"File {asset_key} belum tersedia.")
        return FileResponse(path, media_type=media_type, filename=fname)

    @app.get("/api/jobs/{job_id}/video")
    def download_video(job_id: str, _: None = Depends(verify_auth)):
        return _serve_asset(job_id, "video", "video/mp4", ".mp4")

    @app.get("/api/jobs/{job_id}/srt")
    def download_srt(job_id: str, _: None = Depends(verify_auth)):
        return _serve_asset(job_id, "srt", "application/x-subrip; charset=utf-8", ".srt")

    @app.get("/api/jobs/{job_id}/thumbnail")
    def download_thumb(job_id: str, _: None = Depends(verify_auth)):
        return _serve_asset(job_id, "thumbnail", "image/png", "_thumb.png")

    @app.exception_handler(Exception)
    async def fallback_error_handler(_: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    return app


def _ensure_bridge_dependencies() -> None:
    missing = [pkg for pkg, mod in (("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("python-multipart", "multipart")) if importlib.util.find_spec(mod) is None]
    if missing:
        print(f"Menginstal dependensi API bridge: {', '.join(missing)}...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *missing])


def _ensure_cloudflared(bin_path: str = "/usr/local/bin/cloudflared") -> str:
    existing = shutil.which("cloudflared") or (bin_path if os.path.exists(bin_path) else None)
    if existing and os.access(existing, os.X_OK):
        return existing
    print("Mengunduh Cloudflare Tunnel (cloudflared)...")
    url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
    urllib.request.urlretrieve(url, bin_path)
    st = os.stat(bin_path)
    os.chmod(bin_path, st.st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return bin_path


def _stop_previous_bridge() -> None:
    prev_srv = globals().get("_HANA_UVICORN_SERVER")
    if prev_srv is not None:
        try:
            prev_srv.should_exit = True
        except Exception:
            pass
    prev_cf = globals().get("_HANA_CF_PROC")
    if prev_cf is not None:
        try:
            prev_cf.terminate()
            prev_cf.wait(timeout=3)
        except Exception:
            try:
                prev_cf.kill()
            except Exception:
                pass
    globals()["_HANA_UVICORN_SERVER"] = None
    globals()["_HANA_CF_PROC"] = None


def _run_colab_bridge() -> None:
    missing = [k for k in REQUIRED_ENGINE_KEYS if k not in globals()]
    if missing:
        print("Mesin belum siap. Jalankan Cell 1 sampai Cell 5 terlebih dahulu (atau klik Runtime > Run all).")
        print("Simbol yang belum tersedia:", ", ".join(missing))
        return

    _ensure_bridge_dependencies()
    cf_bin = _ensure_cloudflared()
    _stop_previous_bridge()
    time.sleep(0.4)

    import uvicorn
    from IPython.display import HTML, display

    token = ""
    if PAKAI_TOKEN:
        token = TOKEN_KUSTOM.strip() or f"HANA-{secrets.token_hex(2).upper()}"

    app = create_hana_api_app(globals(), api_token=token, output_dir="/content/output")
    config = uvicorn.Config(app, host="127.0.0.1", port=int(PORT), log_level="warning")
    server = uvicorn.Server(config)
    globals()["_HANA_UVICORN_SERVER"] = server

    srv_thread = threading.Thread(target=server.run, daemon=True)
    srv_thread.start()

    for _ in range(30):
        if server.started:
            break
        time.sleep(0.1)

    cf_proc = subprocess.Popen(
        [cf_bin, "tunnel", "--url", f"http://127.0.0.1:{int(PORT)}", "--no-autoupdate"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    globals()["_HANA_CF_PROC"] = cf_proc

    tunnel_url_box: Dict[str, str] = {}
    url_ready = threading.Event()
    pattern = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")

    def _watch_tunnel() -> None:
        assert cf_proc.stderr is not None
        for line in cf_proc.stderr:
            m = pattern.search(line)
            if m and "url" not in tunnel_url_box:
                tunnel_url_box["url"] = m.group(0)
                url_ready.set()

    threading.Thread(target=_watch_tunnel, daemon=True).start()

    if not url_ready.wait(timeout=25.0):
        _stop_previous_bridge()
        raise RuntimeError("Gagal memperoleh URL Cloudflare Tunnel dalam 25 detik. Coba jalankan ulang Cell 9.")

    tunnel_url = tunnel_url_box["url"]
    has_nvenc = bool(globals().get("HAS_NVENC", False))
    gpu_name = _detect_gpu_name(globals())
    cpu_cores = int(globals().get("CPU_CORES", os.cpu_count() or 2))
    if has_nvenc and gpu_name:
        encoder_label = f"{gpu_name} · h264_nvenc · {cpu_cores} CPU"
    elif has_nvenc:
        encoder_label = "NVIDIA NVENC (h264_nvenc)"
    else:
        encoder_label = f"CPU (libx264) · {cpu_cores} CPU"
    studio_base = STUDIO_URL.strip() or "https://atnan49.github.io/Hana-Video-Cliper/"
    magic_hash = f"#colab={urllib.parse.quote(tunnel_url, safe='')}"
    if token:
        magic_hash += f"&token={urllib.parse.quote(token, safe='')}"
    magic_url = f"{studio_base}{magic_hash}"

    token_html = (
        f"<div style='display:flex;justify-content:space-between;align-items:center;padding:10px 12px;background:#09090b;border:1px solid #222226;border-radius:8px;margin-top:8px;'>"
        f"<span style='color:#a1a1aa;font-size:12px;'>Token Sesi</span>"
        f"<code style='color:#fafafa;font-size:13px;font-weight:600;user-select:all;'>{token}</code></div>"
        if token
        else ""
    )

    display(HTML(f"""
    <div style="max-width:560px;background:#111113;border:1px solid #2c2c31;border-radius:12px;padding:22px 24px;font-family:system-ui,-apple-system,sans-serif;color:#f4f4f5;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
        <div style="font-size:15px;font-weight:600;letter-spacing:-0.02em;">Hana Video Clipper — API Bridge</div>
        <div style="display:flex;align-items:center;gap:6px;font-size:12px;color:#a1a1aa;">
          <span style="width:7px;height:7px;border-radius:999px;background:#22c55e;display:inline-block;"></span>
          <span>Live</span>
        </div>
      </div>
      <div style="font-size:12px;color:#a1a1aa;margin-bottom:14px;">Encoder aktif: <span style="color:#f4f4f5;font-family:monospace;">{encoder_label}</span></div>
      <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 12px;background:#09090b;border:1px solid #222226;border-radius:8px;">
        <span style="color:#a1a1aa;font-size:12px;">URL Tunnel</span>
        <code style="color:#fafafa;font-size:12px;user-select:all;">{tunnel_url}</code>
      </div>
      {token_html}
      <div style="margin-top:16px;">
        <a href="{magic_url}" target="_blank" rel="noopener noreferrer"
           style="display:inline-block;background:#fafafa;color:#09090b;text-decoration:none;font-size:13px;font-weight:600;padding:10px 18px;border-radius:8px;">
          Buka Hana Video Clipper Studio ↗
        </a>
      </div>
      <div style="margin-top:12px;font-size:11.5px;color:#63636b;">
        Biarkan cell ini tetap berjalan selama kamu memakai website. Klik tombol Stop untuk mematikan server.
      </div>
    </div>
    """))

    print(f"\nURL Tunnel : {tunnel_url}")
    if token:
        print(f"Token Sesi : {token}")
    print(f"Magic Link : {magic_url}")
    print("\nServer aktif. Tekan Stop untuk menghentikan.")

    try:
        while srv_thread.is_alive() and cf_proc.poll() is None:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\nMenghentikan API Bridge dan Cloudflare Tunnel...")
    finally:
        _stop_previous_bridge()
        print("Bridge dimatikan dengan aman.")


if __name__ == "__main__":
    _run_colab_bridge()
