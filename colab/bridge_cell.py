# @title 4. Jalankan API Server Bridge untuk Hana Video Clipper
# Menghubungkan mesin AI Video Clipper (Google Colab L4 GPU) ke website Hana Video Clipper
# melalui Cloudflare Quick Tunnel (HTTPS gratis, tanpa akun atau token Cloudflare).

PORT = 8000  # @param {type:"integer"}
PAKAI_TOKEN = True  # @param {type:"boolean"}
TOKEN_KUSTOM = ""  # @param {type:"string"}
GEMINI_API_KEY = ""  # @param {type:"string"}
WHISPER_MODEL = "medium"  # @param ["small", "medium", "large-v3-turbo"]
STUDIO_URL = "https://hana.atnan.my.id/"  # @param {type:"string"}

import hmac
import inspect
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid
from typing import Any, Dict, List, Optional, Tuple

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
MAX_VIDEO_BYTES = 1024 * 1024 * 1024  # 1 GB
MAX_COOKIES_BYTES = 2 * 1024 * 1024  # 2 MB
UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MB
VALID_FRAMINGS = ("auto", "face_track", "dual_split", "blur_fit")
VALID_SUB_STYLES = ("karaoke_box", "pop_bold", "minimal_clean")
VALID_SUB_POS = ("bottom_safe", "mid_lower")
VALID_QUALITIES = ("uhd", "hd", "draft")
VALID_TRANSCRIBE_MODES = ("auto", "whisper")
DEFAULT_YUNET_PATH = "/usr/local/share/hana/face_detection_yunet_2023mar.onnx"


def _sanitize_stem(name: str, fallback: str = "hana_clip") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(name or "").strip()).strip("_-")
    return cleaned[:64] or fallback


def _sanitize_filename(name: str, default_ext: str = ".mp4") -> str:
    base = os.path.basename(str(name or "video"))
    stem, ext = os.path.splitext(base)
    safe_stem = _sanitize_stem(stem, fallback="video")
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


def _framing_label(key: str) -> str:
    labels = {
        "auto": "9:16 Auto Pintar",
        "face_track": "9:16 Face-Track",
        "dual_split": "9:16 Dual Split",
        "blur_fit": "9:16 Blur Fit",
    }
    return labels.get(str(key or "").lower(), "9:16 Auto")


def _public_clip(clip: Dict[str, Any]) -> Dict[str, Any]:
    framing = str(clip.get("framing") or "auto")
    resolved = str(clip.get("resolved_framing") or framing)
    return {
        "clip_id": clip["clip_id"],
        "rank": clip["rank"],
        "title": clip["title"],
        "hook_line": clip["hook_line"],
        "reason": clip["reason"],
        "viral_score": clip["viral_score"],
        "start": round(float(clip["start"]), 2),
        "end": round(float(clip["end"]), 2),
        "duration": round(max(0.0, float(clip["end"]) - float(clip["start"])), 2),
        "framing": framing,
        "resolved_framing": resolved,
        "subtitle_style": clip["subtitle_style"],
        "subtitle_pos": clip["subtitle_pos"],
        "show_subtitles": bool(clip["show_subtitles"]),
        "show_hook_title": bool(clip["show_hook_title"]),
        "quality": clip["quality"],
        "hashtags": list(clip.get("hashtags") or []),
        "analyzer": clip.get("analyzer", "local_l4_scorer"),
        "status": clip["status"],
        "error": clip.get("error"),
        "size_mb": clip.get("size_mb", 0.0),
        "encoder": clip.get("encoder", ""),
        "srt_preview": clip.get("srt_preview", ""),
        "version": int(clip.get("version", 1)),
    }


def _public_job(job: Dict[str, Any]) -> Dict[str, Any]:
    clips_pub = [_public_clip(c) for c in job.get("clips", [])]
    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "stage": job["stage"],
        "progress": round(float(job["progress"]), 1),
        "message": job["message"],
        "error": job.get("error"),
        "language": job.get("language", "auto"),
        "analyzer": job.get("analyzer", ""),
        "transcript_source": job.get("transcript_source", ""),
        "fast_path": bool(job.get("fast_path", False)),
        "focus_prompt": job.get("focus_prompt", ""),
        "source": job.get("source"),
        "clips": clips_pub,
    }


def _read_srt_preview(srt_path: str) -> str:
    if not srt_path or not os.path.exists(srt_path):
        return ""
    try:
        with open(srt_path, "r", encoding="utf-8", errors="ignore") as f:
            return "\n".join(f.read().splitlines()[:18])
    except Exception:
        return ""


def _call_download_video(engine: Dict[str, Any], url: str, out_dir: str, cookies_path: Optional[str], cache_dir: str, on_progress, max_height: int = 1080):
    fn = engine["download_video_url"]
    try:
        params = inspect.signature(fn).parameters
    except Exception:
        params = {}
    kwargs: Dict[str, Any] = {"on_progress": on_progress}
    if "cookies_path" in params:
        kwargs["cookies_path"] = cookies_path
    if "cache_dir" in params:
        kwargs["cache_dir"] = cache_dir
    if "max_height" in params:
        kwargs["max_height"] = max_height
    return fn(url, out_dir, **kwargs)


def _call_download_sections(engine: Dict[str, Any], url: str, ranges, cache_dir: str, duration: float, reference_audio_path: Optional[str], cookies_path: Optional[str], on_progress=None, max_height: int = 1080):
    fn = engine["download_clip_sections"]
    try:
        params = inspect.signature(fn).parameters
    except Exception:
        params = {}
    kwargs: Dict[str, Any] = {
        "duration": duration,
        "reference_audio_path": reference_audio_path,
        "cookies_path": cookies_path,
    }
    if on_progress is not None:
        kwargs["on_progress"] = on_progress
    if "max_height" in params:
        kwargs["max_height"] = max_height
    return fn(url, ranges, cache_dir, **kwargs)


def _call_render_clip(
    engine: Dict[str, Any],
    video_path: str,
    clip_cfg: Dict[str, Any],
    words: List[Dict[str, Any]],
    out_dir: str,
    has_nvenc: bool,
    cancel_event: threading.Event,
    video_start_offset: float = 0.0,
) -> Dict[str, Any]:
    fn = engine["render_clip_assets"]
    try:
        params = inspect.signature(fn).parameters
    except Exception:
        params = {}
    kwargs: Dict[str, Any] = {
        "video_path": video_path,
        "clip_cfg": clip_cfg,
        "words": words,
        "out_dir": out_dir,
        "has_nvenc": has_nvenc,
        "cancel_event": cancel_event,
    }
    if "video_start_offset" in params:
        kwargs["video_start_offset"] = video_start_offset
    return fn(**kwargs)


def _call_find_viral_clips(engine: Dict[str, Any], **kwargs) -> List[Dict[str, Any]]:
    fn = engine["find_viral_clips"]
    try:
        params = inspect.signature(fn).parameters
    except Exception:
        params = {}
    filtered = {k: v for k, v in kwargs.items() if k in params} if params else kwargs
    return fn(**filtered)


def create_hana_api_app(
    engine: Dict[str, Any],
    api_token: str = "",
    output_dir: str = "/content/output",
):
    """Bangun aplikasi FastAPI untuk menjembatani website Hana Video Clipper ke Colab."""
    from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import FileResponse

    os.makedirs(output_dir, exist_ok=True)
    uploads_dir = os.path.join(output_dir, "_uploads")
    jobs_dir = os.path.join(output_dir, "_jobs")
    cache_dir = os.path.join(output_dir, "_cache")
    cookies_dir = os.path.join(output_dir, "_cookies")
    cookies_file = os.path.join(cookies_dir, "cookies.txt")
    for d in (uploads_dir, jobs_dir, cache_dir, cookies_dir):
        os.makedirs(d, exist_ok=True)

    app = FastAPI(title="Hana AI Video Clipper API", version="2.2.0")
    cors_kwargs: Dict[str, Any] = {
        "allow_origins": ["*"],
        "allow_credentials": False,
        "allow_methods": ["*"],
        "allow_headers": ["*"],
        "expose_headers": ["Content-Disposition", "Accept-Ranges", "Content-Length", "Content-Range"],
    }
    if "allow_private_network" in inspect.signature(CORSMiddleware.__init__).parameters:
        cors_kwargs["allow_private_network"] = True
    app.add_middleware(CORSMiddleware, **cors_kwargs)

    expected_token = str(api_token or "").strip()
    sources: Dict[str, Dict[str, Any]] = {}
    jobs: Dict[str, Dict[str, Any]] = {}
    state_lock = threading.Lock()
    render_lock = threading.Lock()

    def _get_cookies_path() -> Optional[str]:
        resolver = engine.get("resolve_cookies_path")
        if callable(resolver):
            try:
                found = resolver(output_dir)
                if found and os.path.isfile(found):
                    return found
            except Exception:
                pass
        if os.path.isfile(cookies_file) and os.path.getsize(cookies_file) > 0:
            return cookies_file
        return None

    def _yunet_ready() -> bool:
        path = str(engine.get("YUNET_MODEL_PATH") or DEFAULT_YUNET_PATH)
        return os.path.isfile(path) and os.path.getsize(path) > 0

    def verify_auth(request: Request, token: Optional[str] = Query(default=None)) -> None:
        if not expected_token:
            return
        provided = (request.headers.get("X-Hana-Token") or token or "").strip()
        if not provided or not hmac.compare_digest(provided, expected_token):
            raise HTTPException(status_code=401, detail="Token keamanan tidak valid atau kosong.")

    def _find_clip(job: Dict[str, Any], clip_id: str) -> Optional[Dict[str, Any]]:
        for c in job.get("clips", []):
            if c["clip_id"] == clip_id:
                return c
        return None

    def _resolve_video_for_range(job_id: str, start: float, end: float) -> Tuple[str, float]:
        with state_lock:
            job = jobs[job_id]
            sections = list(job.get("sections") or [])
            full_path = str(job.get("source_path") or "")
            video_url = str(job.get("video_url") or "")
            ref_audio = str(job.get("audio_path") or "")
            src_dur = float((job.get("source") or {}).get("duration") or 0.0)
            job_cache = str(job.get("cache_dir") or cache_dir)
            job_dir = os.path.join(jobs_dir, job_id)

        for sec in sections:
            sec_path = str(sec.get("path") or "")
            if (
                sec_path
                and os.path.isfile(sec_path)
                and float(sec.get("cover_start", 0.0)) <= start + 0.25
                and end <= float(sec.get("end", 0.0)) + 0.5
            ):
                return sec_path, float(sec.get("start", 0.0))

        if full_path and os.path.isfile(full_path):
            return full_path, 0.0

        cookies_path = _get_cookies_path()
        dl_sections = engine.get("download_clip_sections")
        if video_url and callable(dl_sections):
            try:
                new_secs = dl_sections(
                    video_url,
                    [(start, end)],
                    job_cache,
                    duration=src_dur,
                    reference_audio_path=ref_audio if (ref_audio and os.path.isfile(ref_audio)) else None,
                    cookies_path=cookies_path,
                )
                if new_secs:
                    sec = new_secs[0]
                    with state_lock:
                        jobs[job_id].setdefault("sections", []).append(sec)
                    return sec["path"], float(sec.get("start", 0.0))
            except Exception:
                pass

        if video_url:
            src_info = _call_download_video(
                engine,
                video_url,
                os.path.join(job_dir, "source"),
                cookies_path=cookies_path,
                cache_dir=job_cache,
                on_progress=None,
            )
            with state_lock:
                jobs[job_id]["source_path"] = src_info["path"]
            return src_info["path"], 0.0

        raise RuntimeError("Video sumber tidak tersedia untuk merender ulang klip.")

    def _render_single_clip_worker(job_id: str, clip_id: str) -> None:
        with render_lock:
            with state_lock:
                job = jobs.get(job_id)
                if not job:
                    return
                clip = _find_clip(job, clip_id)
                if not clip:
                    return
                words = list(job.get("words") or [])
                has_nvenc = bool(engine.get("HAS_NVENC", False))
                clip_dir = os.path.join(jobs_dir, job_id, "clips", clip_id)
                cfg = {
                    "start": clip["start"],
                    "end": clip["end"],
                    "title": clip["title"],
                    "framing": clip["framing"],
                    "subtitle_style": clip["subtitle_style"],
                    "subtitle_pos": clip["subtitle_pos"],
                    "show_subtitles": clip["show_subtitles"],
                    "show_hook_title": clip["show_hook_title"],
                    "quality": clip["quality"],
                }
                cancel_event = job["cancel_event"]

            try:
                video_path, sec_offset = _resolve_video_for_range(job_id, float(cfg["start"]), float(cfg["end"]))
                res = _call_render_clip(
                    engine,
                    video_path=video_path,
                    clip_cfg=cfg,
                    words=words,
                    out_dir=clip_dir,
                    has_nvenc=has_nvenc,
                    cancel_event=cancel_event,
                    video_start_offset=sec_offset,
                )
                srt_preview = _read_srt_preview(res.get("srt_path", ""))
                with state_lock:
                    clip["status"] = "done"
                    clip["error"] = None
                    clip["size_mb"] = round(float(res.get("size_mb", 0.0)), 2)
                    clip["encoder"] = str(res.get("encoder") or ("h264_nvenc" if has_nvenc else "libx264"))
                    clip["resolved_framing"] = str(res.get("resolved_framing") or clip["framing"])
                    clip["srt_preview"] = srt_preview
                    clip["version"] = int(clip.get("version", 1)) + 1
                    clip["files"] = {
                        "video": res.get("video_path", ""),
                        "preview": res.get("preview_path") or res.get("video_path", ""),
                        "srt": res.get("srt_path", ""),
                        "thumbnail": res.get("thumbnail_path", ""),
                    }
            except Exception as exc:
                with state_lock:
                    clip["status"] = "error"
                    clip["error"] = str(exc)

    @app.get("/api/health")
    def health(_: None = Depends(verify_auth)):
        has_nvenc = bool(engine.get("HAS_NVENC", False))
        gpu_name = _detect_gpu_name(engine)
        gpu_short = _short_gpu_name(gpu_name, has_nvenc)
        return {
            "ok": True,
            "app": "Hana AI Video Clipper Engine",
            "version": "2.2.0",
            "mode": "video_clipper",
            "gpu_nvenc": has_nvenc,
            "gpu_name": gpu_name or ("NVIDIA GPU" if has_nvenc else "CPU"),
            "gpu_short": gpu_short,
            "encoder": "h264_nvenc" if has_nvenc else "libx264",
            "cpu_cores": int(engine.get("CPU_CORES", os.cpu_count() or 2)),
            "whisper_model": str(engine.get("WHISPER_MODEL", "medium")),
            "has_gemini_default": bool(str(engine.get("GEMINI_API_KEY") or "").strip()),
            "has_cookies": bool(_get_cookies_path()),
            "yunet_ready": _yunet_ready(),
            "auth_required": bool(expected_token),
        }

    @app.post("/api/cookies")
    async def upload_cookies(request: Request, _: None = Depends(verify_auth)):
        raw_bytes = b""
        content_type = (request.headers.get("content-type") or "").lower()
        if "multipart/form-data" in content_type:
            form = await request.form()
            up = form.get("file")
            if up is None or not hasattr(up, "read"):
                raise HTTPException(status_code=400, detail="File cookies.txt tidak ditemukan pada permintaan.")
            raw_bytes = await up.read(MAX_COOKIES_BYTES + 1)
        else:
            try:
                body = await request.json()
            except Exception:
                raise HTTPException(status_code=400, detail="Format permintaan cookies tidak valid.")
            if not isinstance(body, dict):
                raise HTTPException(status_code=400, detail="Body JSON cookies tidak valid.")
            raw_bytes = str(body.get("content") or "").encode("utf-8")

        if len(raw_bytes) > MAX_COOKIES_BYTES:
            raise HTTPException(status_code=413, detail="Ukuran cookies.txt maksimal 2 MB.")
        text = raw_bytes.decode("utf-8", errors="ignore").strip()
        if not text:
            raise HTTPException(status_code=400, detail="File cookies.txt kosong.")

        os.makedirs(cookies_dir, exist_ok=True)
        tmp_path = cookies_file + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        try:
            os.chmod(tmp_path, 0o600)
        except Exception:
            pass
        os.replace(tmp_path, cookies_file)
        line_count = sum(1 for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#"))
        return {"ok": True, "has_cookies": True, "lines": line_count}

    @app.delete("/api/cookies")
    def remove_cookies(_: None = Depends(verify_auth)):
        if os.path.exists(cookies_file):
            try:
                os.remove(cookies_file)
            except Exception as exc:
                raise HTTPException(status_code=500, detail=f"Gagal menghapus cookies.txt: {exc}")
        return {"ok": True, "has_cookies": False}

    @app.post("/api/upload-video")
    async def upload_video(
        file: UploadFile = File(...),
        _: None = Depends(verify_auth),
    ):
        orig_name = file.filename or "video.mp4"
        ext = os.path.splitext(orig_name)[1].lower()
        if ext not in VIDEO_EXTS:
            raise HTTPException(
                status_code=400,
                detail=f"Format video '{ext}' tidak didukung. Gunakan: {', '.join(sorted(VIDEO_EXTS))}",
            )

        source_id = f"src_{uuid.uuid4().hex[:10]}"
        safe_name = f"{source_id}_{_sanitize_filename(orig_name, default_ext=ext)}"
        dest_path = os.path.join(uploads_dir, safe_name)

        total_bytes = 0
        try:
            with open(dest_path, "wb") as out_f:
                while True:
                    chunk = await file.read(UPLOAD_CHUNK_BYTES)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > MAX_VIDEO_BYTES:
                        raise HTTPException(status_code=413, detail="Ukuran video maksimal 1 GB.")
                    out_f.write(chunk)
        except HTTPException:
            if os.path.exists(dest_path):
                os.remove(dest_path)
            raise
        except Exception as exc:
            if os.path.exists(dest_path):
                os.remove(dest_path)
            raise HTTPException(status_code=500, detail=f"Gagal menyimpan video: {exc}")

        if total_bytes == 0:
            if os.path.exists(dest_path):
                os.remove(dest_path)
            raise HTTPException(status_code=400, detail="File video kosong.")

        probed = engine["probe_video"](dest_path)
        meta = {
            "source_id": source_id,
            "path": dest_path,
            "filename": orig_name,
            "title": os.path.splitext(orig_name)[0],
            "size_bytes": total_bytes,
            "duration": float(probed.get("duration", 0.0)),
            "width": int(probed.get("width", 1920)),
            "height": int(probed.get("height", 1080)),
        }
        with state_lock:
            sources[source_id] = meta

        return {
            "ok": True,
            "source_id": source_id,
            "filename": orig_name,
            "size_bytes": total_bytes,
            "duration": meta["duration"],
            "width": meta["width"],
            "height": meta["height"],
        }

    @app.post("/api/clip-jobs")
    def start_clip_job(payload: Dict[str, Any], _: None = Depends(verify_auth)):
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Body JSON tidak valid.")

        source_type = str(payload.get("source_type") or "").strip().lower()
        video_url = str(payload.get("video_url") or "").strip()
        source_id = str(payload.get("source_id") or "").strip()

        if source_type not in ("url", "upload"):
            raise HTTPException(status_code=400, detail="source_type harus 'url' atau 'upload'.")
        if source_type == "url" and not re.match(r"^https?://", video_url, re.IGNORECASE):
            raise HTTPException(status_code=400, detail="Link video tidak valid. Gunakan URL http:// atau https://.")
        if source_type == "upload":
            with state_lock:
                if source_id not in sources:
                    raise HTTPException(status_code=404, detail="Video unggahan tidak ditemukan. Silakan unggah ulang.")

        clip_count = max(1, min(10, int(payload.get("clip_count") or 4)))
        min_dur = max(8.0, min(180.0, float(payload.get("min_dur") or 25.0)))
        max_dur = max(min_dur, min(180.0, float(payload.get("max_dur") or 60.0)))
        framing = str(payload.get("framing") or "auto").lower()
        if framing not in VALID_FRAMINGS:
            framing = "auto"
        subtitle_style = str(payload.get("subtitle_style") or "karaoke_box").lower()
        if subtitle_style not in VALID_SUB_STYLES:
            subtitle_style = "karaoke_box"
        subtitle_pos = str(payload.get("subtitle_pos") or "bottom_safe").lower()
        if subtitle_pos not in VALID_SUB_POS:
            subtitle_pos = "bottom_safe"
        show_subtitles = bool(payload.get("show_subtitles", True))
        show_hook_title = bool(payload.get("show_hook_title", False))
        language = str(payload.get("language") or "auto").lower()
        quality = str(payload.get("quality") or "hd").lower()
        if quality not in VALID_QUALITIES:
            quality = "hd"
        focus_prompt = " ".join(str(payload.get("focus_prompt") or "").split())[:280]
        transcribe_mode = str(payload.get("transcribe_mode") or "auto").lower()
        if transcribe_mode not in VALID_TRANSCRIBE_MODES:
            transcribe_mode = "auto"
        gemini_key = str(payload.get("gemini_api_key") or engine.get("GEMINI_API_KEY") or "").strip()
        whisper_model = str(engine.get("WHISPER_MODEL") or "medium")
        fast_min_dur = float(engine.get("FAST_PARTIAL_MIN_DURATION_S") or 180.0)

        job_id = uuid.uuid4().hex[:12]
        job_dir = os.path.join(jobs_dir, job_id)
        os.makedirs(job_dir, exist_ok=True)
        cancel_event = threading.Event()

        with state_lock:
            jobs[job_id] = {
                "job_id": job_id,
                "status": "queued",
                "stage": "intake",
                "progress": 2.0,
                "message": "Menyiapkan antrean pemrosesan...",
                "error": None,
                "language": language,
                "analyzer": "",
                "transcript_source": "",
                "fast_path": False,
                "focus_prompt": focus_prompt,
                "source": None,
                "source_path": "",
                "video_url": video_url if source_type == "url" else "",
                "audio_path": "",
                "cache_dir": cache_dir,
                "sections": [],
                "words": [],
                "segments": [],
                "clips": [],
                "cancel_event": cancel_event,
            }

        def _set(stage: str, pct: float, msg: str, status: str = "running") -> None:
            with state_lock:
                j = jobs.get(job_id)
                if j and not cancel_event.is_set():
                    j["status"] = status
                    j["stage"] = stage
                    j["progress"] = round(max(0.0, min(100.0, float(pct))), 1)
                    j["message"] = msg

        def _save_transcript_cache(path: str, tr_obj: Dict[str, Any]) -> None:
            if not path or not (tr_obj.get("segments") or []):
                return
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(tr_obj, f, ensure_ascii=False)
            except Exception:
                pass

        def _load_transcript_cache(path: str) -> Optional[Dict[str, Any]]:
            if not path or not os.path.isfile(path):
                return None
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("segments"), list) and data["segments"]:
                    if transcribe_mode == "whisper" and data.get("source") != "whisper":
                        return None
                    os.utime(path, None)
                    return data
            except Exception:
                return None
            return None

        def _pipeline() -> None:
            with render_lock:
                if cancel_event.is_set():
                    with state_lock:
                        j = jobs[job_id]
                        j["status"] = "cancelled"
                        j["stage"] = "cancelled"
                        j["message"] = "Proses dibatalkan."
                    return
                try:
                    pruner = engine.get("prune_cache_dir")
                    if callable(pruner):
                        try:
                            pruner(cache_dir)
                        except Exception:
                            pass

                    cookies_path = _get_cookies_path()
                    video_path = ""
                    source_meta: Optional[Dict[str, Any]] = None
                    segments: List[Dict[str, Any]] = []
                    words: List[Dict[str, Any]] = []
                    reactions: List[Dict[str, Any]] = []
                    heatmap: List[Dict[str, Any]] = []
                    chapters: List[Dict[str, Any]] = []
                    audio_signals: Optional[Dict[str, List[float]]] = None
                    energy_curve: List[float] = []
                    detected_lang = language
                    transcript_source = ""
                    used_fast_path = False

                    yt_id_fn = engine.get("extract_youtube_id")
                    vid = yt_id_fn(video_url) if (source_type == "url" and callable(yt_id_fn)) else ""
                    probe_meta_fn = engine.get("probe_youtube_metadata")

                    # --- FAST PATH: YouTube metadata + captions/audio first -> partial sections ---
                    if source_type == "url" and vid and callable(probe_meta_fn):
                        try:
                            _set("intake", 6.0, "Membaca metadata, chapter & kurva replay YouTube...")
                            meta = probe_meta_fn(video_url, cache_dir, cookies_path=cookies_path)
                            total_dur = float(meta.get("duration") or 0.0)
                            if total_dur <= 0:
                                raise RuntimeError("METADATA_INCOMPLETE")

                            source_meta = {
                                "type": "url",
                                "url": video_url,
                                "video_id": vid,
                                "title": meta.get("title") or "Video Sumber",
                                "duration": round(total_dur, 2),
                                "width": int(meta.get("width") or 1920),
                                "height": int(meta.get("height") or 1080),
                            }
                            heatmap = list(meta.get("heatmap") or [])
                            chapters = list(meta.get("chapters") or [])
                            with state_lock:
                                jobs[job_id]["source"] = source_meta
                                jobs[job_id]["fast_path"] = True

                            if cancel_event.is_set():
                                raise RuntimeError("CANCELLED")

                            # 1) Try transcript cache first, then native captions (auto mode)
                            tr_cache_path = os.path.join(cache_dir, f"source_{vid}.{language}.transcript.json")
                            tr: Optional[Dict[str, Any]] = _load_transcript_cache(tr_cache_path)

                            if tr is None and transcribe_mode == "auto" and callable(engine.get("fetch_youtube_captions")):
                                _set("transcribe", 18.0, "Mengambil subtitle bawaan YouTube (mode cepat)...")
                                tr = engine["fetch_youtube_captions"](meta, language=language)

                            # 2) Download lightweight audio (<=70 kbps, cached) for 3D FFT & optional Whisper
                            audio_path = ""
                            dl_audio_fn = engine.get("download_youtube_audio")
                            if callable(dl_audio_fn):
                                try:
                                    _set("transcribe", 26.0, "Mengunduh audio ringan untuk analisis energi 3D...")
                                    audio_path = dl_audio_fn(
                                        video_url,
                                        vid,
                                        cache_dir,
                                        cookies_path=cookies_path,
                                        on_progress=lambda p, m: _set("transcribe", p, m),
                                    )
                                    if audio_path and os.path.isfile(audio_path):
                                        with state_lock:
                                            jobs[job_id]["audio_path"] = audio_path
                                except Exception:
                                    audio_path = ""

                            if cancel_event.is_set():
                                raise RuntimeError("CANCELLED")

                            if audio_path and callable(engine.get("compute_audio_signals")):
                                try:
                                    audio_signals = engine["compute_audio_signals"](audio_path, total_dur)
                                    energy_curve = list(audio_signals.get("loudness_jump") or [])
                                except Exception:
                                    audio_signals = None

                            # 3) Run Whisper L4 if captions missing or whisper explicitly requested
                            if tr is None:
                                wav_path = os.path.join(job_dir, "audio_16k.wav")
                                has_wav = False
                                if audio_path and os.path.isfile(audio_path):
                                    if audio_path.lower().endswith(".wav"):
                                        wav_path = audio_path
                                        has_wav = True
                                    else:
                                        try:
                                            engine["extract_audio_wav"](audio_path, wav_path)
                                            has_wav = os.path.isfile(wav_path)
                                        except Exception:
                                            has_wav = False
                                if has_wav:
                                    if not energy_curve:
                                        energy_curve = engine["compute_audio_energy"](wav_path)
                                    tr = engine["transcribe_video"](
                                        wav_path,
                                        language=language,
                                        model_size=whisper_model,
                                        device="auto",
                                        on_progress=lambda p, m: _set("transcribe", p, m),
                                    )
                                    if wav_path != audio_path and os.path.exists(wav_path):
                                        try:
                                            os.remove(wav_path)
                                        except Exception:
                                            pass
                                else:
                                    _set("transcribe", 46.0, "Audio belum tersedia, beralih ke unduhan penuh...")
                                    raise RuntimeError("FALLBACK_FULL_DOWNLOAD")

                            segments = tr.get("segments") or []
                            words = tr.get("words") or []
                            reactions = tr.get("reactions") or []
                            detected_lang = tr.get("language") or language
                            transcript_source = str(tr.get("source") or ("youtube_captions" if transcribe_mode == "auto" else "whisper"))
                            if segments:
                                _save_transcript_cache(tr_cache_path, {
                                    "language": detected_lang,
                                    "segments": segments,
                                    "words": words,
                                    "reactions": reactions,
                                    "source": transcript_source,
                                })
                            used_fast_path = True
                        except Exception as fast_exc:
                            msg_exc = str(fast_exc)
                            if msg_exc == "CANCELLED" or "masih live" in msg_exc.lower():
                                raise
                            # Graceful fallback to standard full-video download
                            used_fast_path = False
                            with state_lock:
                                jobs[job_id]["fast_path"] = False

                    # --- STANDARD PATH: Upload or non-YouTube URL or Fast Path fallback ---
                    if not used_fast_path:
                        if source_type == "url":
                            _set("intake", 8.0, "Mengunduh video dari link sumber...")
                            src_info = _call_download_video(
                                engine,
                                video_url,
                                os.path.join(job_dir, "source"),
                                cookies_path=cookies_path,
                                cache_dir=cache_dir,
                                on_progress=lambda p, m: _set("intake", p, m),
                            )
                            source_meta = {
                                "type": "url",
                                "url": video_url,
                                "title": src_info.get("title") or "Video Sumber",
                                "duration": float(src_info.get("duration") or 0.0),
                                "width": int(src_info.get("width") or 1920),
                                "height": int(src_info.get("height") or 1080),
                            }
                            video_path = src_info["path"]
                        else:
                            with state_lock:
                                up = dict(sources[source_id])
                            _set("intake", 22.0, "Memuat video unggahan...")
                            video_path = up["path"]
                            source_meta = {
                                "type": "upload",
                                "filename": up["filename"],
                                "title": up["title"],
                                "duration": float(up.get("duration") or 0.0),
                                "width": int(up.get("width") or 1920),
                                "height": int(up.get("height") or 1080),
                            }

                        with state_lock:
                            jobs[job_id]["source"] = source_meta
                            jobs[job_id]["source_path"] = video_path

                        if cancel_event.is_set():
                            raise RuntimeError("CANCELLED")

                        wav_path = os.path.join(job_dir, "audio_16k.wav")
                        _set("transcribe", 26.0, "Mengekstrak audio & sinyal energi 3D...")
                        has_wav = False
                        total_dur_est = float(source_meta.get("duration") or 0.0)
                        try:
                            engine["extract_audio_wav"](video_path, wav_path)
                            has_wav = os.path.exists(wav_path)
                            if has_wav:
                                if callable(engine.get("compute_audio_signals")):
                                    audio_signals = engine["compute_audio_signals"](wav_path, max(1.0, total_dur_est))
                                energy_curve = engine["compute_audio_energy"](wav_path)
                        except Exception:
                            has_wav = False
                            energy_curve = []

                        if cancel_event.is_set():
                            raise RuntimeError("CANCELLED")

                        if has_wav:
                            tr = engine["transcribe_video"](
                                wav_path,
                                language=language,
                                model_size=whisper_model,
                                device="auto",
                                on_progress=lambda p, m: _set("transcribe", p, m),
                            )
                            transcript_source = str(tr.get("source") or "whisper")
                        else:
                            _set("transcribe", 48.0, "Video tanpa trek audio terdeteksi, lanjut ke analisis...")
                            tr = {"language": language if language != "auto" else "id", "segments": [], "words": [], "reactions": []}
                            transcript_source = "none"

                        segments = tr.get("segments") or []
                        words = tr.get("words") or []
                        reactions = tr.get("reactions") or []
                        detected_lang = tr.get("language") or language

                        if os.path.exists(wav_path):
                            try:
                                os.remove(wav_path)
                            except Exception:
                                pass

                    with state_lock:
                        jobs[job_id]["segments"] = segments
                        jobs[job_id]["words"] = words
                        jobs[job_id]["language"] = detected_lang
                        jobs[job_id]["transcript_source"] = transcript_source

                    if cancel_event.is_set():
                        raise RuntimeError("CANCELLED")

                    # --- Viral Highlight Selection (Gemini numbered / Local 6-signal scorer) ---
                    _set("analyze", 52.0, "Menganalisis momen viral (replay, energi 2–4 kHz & hook)...")
                    assert source_meta is not None
                    total_dur = float(source_meta.get("duration") or 0.0)
                    if total_dur <= 0 and segments:
                        total_dur = max(float(s.get("end", 0.0)) for s in segments)
                        source_meta["duration"] = round(total_dur, 2)

                    picked = _call_find_viral_clips(
                        engine,
                        segments=segments,
                        duration=max(1.0, total_dur),
                        energy_curve=energy_curve,
                        clip_count=clip_count,
                        min_dur=min_dur,
                        max_dur=max_dur,
                        gemini_api_key=gemini_key,
                        language=detected_lang,
                        audio_signals=audio_signals,
                        heatmap=heatmap,
                        chapters=chapters,
                        reactions=reactions,
                        focus_prompt=focus_prompt,
                    )

                    clips_state: List[Dict[str, Any]] = []
                    for idx, item in enumerate(picked, start=1):
                        cid = f"clip_{idx}_{uuid.uuid4().hex[:6]}"
                        suggested = str(item.get("suggested_framing") or "").lower()
                        chosen_framing = framing
                        if framing == "face_track" and suggested == "blur_fit":
                            chosen_framing = "blur_fit"
                        clips_state.append({
                            "clip_id": cid,
                            "rank": int(item.get("rank", idx)),
                            "title": str(item.get("title") or f"Klip #{idx}"),
                            "hook_line": str(item.get("hook_line") or item.get("title") or ""),
                            "reason": str(item.get("reason") or ""),
                            "viral_score": int(item.get("viral_score", 82)),
                            "start": round(float(item["start"]), 2),
                            "end": round(float(item["end"]), 2),
                            "framing": chosen_framing,
                            "resolved_framing": chosen_framing,
                            "subtitle_style": subtitle_style,
                            "subtitle_pos": subtitle_pos,
                            "show_subtitles": show_subtitles,
                            "show_hook_title": show_hook_title,
                            "quality": quality,
                            "hashtags": list(item.get("hashtags") or []),
                            "analyzer": str(item.get("analyzer") or "local_l4_scorer"),
                            "status": "pending",
                            "error": None,
                            "size_mb": 0.0,
                            "encoder": "",
                            "srt_preview": "",
                            "version": 1,
                            "files": {},
                        })

                    with state_lock:
                        jobs[job_id]["clips"] = clips_state
                        jobs[job_id]["analyzer"] = clips_state[0]["analyzer"] if clips_state else "local_l4_scorer"

                    # --- Fast Path Video Acquisition: Partial Sections vs Full Fallback ---
                    target_max_h = 2160 if quality == "uhd" else 1080
                    if used_fast_path and not video_path and clips_state:
                        dl_sections_fn = engine.get("download_clip_sections")
                        ref_audio = ""
                        with state_lock:
                            ref_audio = str(jobs[job_id].get("audio_path") or "")
                        if total_dur >= fast_min_dur and callable(dl_sections_fn):
                            try:
                                _set("render", 56.0, "Mengunduh potongan momen 4K terpilih..." if target_max_h >= 2160 else "Mengunduh hanya potongan momen terpilih (mode hemat)...")
                                ranges = [(float(c["start"]), float(c["end"])) for c in clips_state]
                                secs = _call_download_sections(
                                    engine,
                                    video_url,
                                    ranges,
                                    cache_dir,
                                    duration=total_dur,
                                    reference_audio_path=ref_audio if (ref_audio and os.path.isfile(ref_audio)) else None,
                                    cookies_path=cookies_path,
                                    on_progress=lambda p, m: _set("render", p, m),
                                    max_height=target_max_h,
                                )
                                with state_lock:
                                    jobs[job_id]["sections"] = secs
                            except Exception:
                                secs = []

                        with state_lock:
                            has_secs = bool(jobs[job_id].get("sections"))
                        if not has_secs:
                            _set("render", 56.0, "Mengunduh video penuh 4K untuk merender klip..." if target_max_h >= 2160 else "Mengunduh video penuh untuk merender klip...")
                            src_info = _call_download_video(
                                engine,
                                video_url,
                                os.path.join(job_dir, "source"),
                                cookies_path=cookies_path,
                                cache_dir=cache_dir,
                                on_progress=lambda p, m: _set("render", 56.0 + max(0.0, min(1.0, (p - 5.0) / 20.0)) * 8.0, m),
                                max_height=target_max_h,
                            )
                            video_path = src_info["path"]
                            with state_lock:
                                jobs[job_id]["source_path"] = video_path

                    # --- Render all clips into vertical 9:16 MP4 + SRT + Thumbnail ---
                    has_nvenc = bool(engine.get("HAS_NVENC", False))
                    total_c = max(1, len(clips_state))
                    for i, clip in enumerate(clips_state):
                        if cancel_event.is_set():
                            raise RuntimeError("CANCELLED")
                        base_pct = 65.0 + (33.0 * i / total_c)
                        _set("render", base_pct, f"Merender klip {i + 1}/{total_c} ({_framing_label(clip['framing'])})...")
                        with state_lock:
                            clip["status"] = "rendering"
                        clip_video_path, sec_offset = _resolve_video_for_range(job_id, float(clip["start"]), float(clip["end"]))
                        clip_dir = os.path.join(job_dir, "clips", clip["clip_id"])
                        clip_cfg_payload = {
                            "start": clip["start"],
                            "end": clip["end"],
                            "title": clip["title"],
                            "framing": clip["framing"],
                            "subtitle_style": clip["subtitle_style"],
                            "subtitle_pos": clip["subtitle_pos"],
                            "show_subtitles": clip["show_subtitles"],
                            "show_hook_title": clip["show_hook_title"],
                            "quality": clip["quality"],
                        }
                        try:
                            res = _call_render_clip(
                                engine,
                                video_path=clip_video_path,
                                clip_cfg=clip_cfg_payload,
                                words=words,
                                out_dir=clip_dir,
                                has_nvenc=has_nvenc,
                                cancel_event=cancel_event,
                                video_start_offset=sec_offset,
                            )
                        except Exception as render_exc:
                            err_s = str(render_exc).lower()
                            can_fallback_full = (
                                source_type == "url"
                                and sec_offset > 0.0
                                and ("stream" in err_s or "audio-only" in err_s or "matches no streams" in err_s)
                            )
                            if not can_fallback_full:
                                raise
                            if clip_video_path and os.path.isfile(clip_video_path):
                                try:
                                    os.remove(clip_video_path)
                                except Exception:
                                    pass
                            _set("render", base_pct, "Potongan cepat tidak valid, beralih ke unduhan video penuh...")
                            src_info = _call_download_video(
                                engine,
                                video_url,
                                os.path.join(job_dir, "source"),
                                cookies_path=cookies_path,
                                cache_dir=cache_dir,
                                on_progress=lambda p, m: _set("render", base_pct, m),
                            )
                            video_path = src_info["path"]
                            with state_lock:
                                jobs[job_id]["source_path"] = video_path
                                jobs[job_id]["sections"] = []
                            res = _call_render_clip(
                                engine,
                                video_path=video_path,
                                clip_cfg=clip_cfg_payload,
                                words=words,
                                out_dir=clip_dir,
                                has_nvenc=has_nvenc,
                                cancel_event=cancel_event,
                                video_start_offset=0.0,
                            )
                        srt_preview = _read_srt_preview(res.get("srt_path", ""))
                        with state_lock:
                            clip["status"] = "done"
                            clip["size_mb"] = round(float(res.get("size_mb", 0.0)), 2)
                            clip["encoder"] = str(res.get("encoder") or ("h264_nvenc" if has_nvenc else "libx264"))
                            clip["resolved_framing"] = str(res.get("resolved_framing") or clip["framing"])
                            clip["srt_preview"] = srt_preview
                            clip["files"] = {
                                "video": res.get("video_path", ""),
                                "preview": res.get("preview_path") or res.get("video_path", ""),
                                "srt": res.get("srt_path", ""),
                                "thumbnail": res.get("thumbnail_path", ""),
                            }

                    with state_lock:
                        j = jobs[job_id]
                        j["status"] = "done"
                        j["stage"] = "done"
                        j["progress"] = 100.0
                        j["message"] = f"Selesai! {len(clips_state)} klip vertikal siap ditinjau & diunduh."
                except Exception as exc:
                    with state_lock:
                        j = jobs[job_id]
                        if str(exc) == "CANCELLED" or cancel_event.is_set():
                            j["status"] = "cancelled"
                            j["stage"] = "cancelled"
                            j["message"] = "Pemrosesan dibatalkan."
                        else:
                            j["status"] = "error"
                            j["stage"] = "error"
                            j["error"] = str(exc)
                            j["message"] = f"Gagal memproses video: {exc}"

        threading.Thread(target=_pipeline, daemon=True).start()
        return {"job_id": job_id, "status": "queued"}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str, _: None = Depends(verify_auth)):
        with state_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job pemrosesan tidak ditemukan.")
            return _public_job(job)

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, _: None = Depends(verify_auth)):
        with state_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
            job["cancel_event"].set()
            if job["status"] == "queued":
                job["status"] = "cancelled"
                job["stage"] = "cancelled"
                job["message"] = "Dibatalkan."
            return {"ok": True, "status": "cancelling"}

    @app.post("/api/jobs/{job_id}/clips/{clip_id}/rerender")
    def rerender_clip(job_id: str, clip_id: str, payload: Dict[str, Any], _: None = Depends(verify_auth)):
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Body JSON tidak valid.")
        with state_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
            clip = _find_clip(job, clip_id)
            if not clip:
                raise HTTPException(status_code=404, detail="Klip tidak ditemukan.")
            src_dur = float((job.get("source") or {}).get("duration") or 3600.0)

            if "title" in payload:
                clip["title"] = str(payload["title"] or "").strip()[:80] or clip["title"]
            if "hook_line" in payload:
                clip["hook_line"] = str(payload["hook_line"] or "").strip()[:140]
            if "start" in payload or "end" in payload:
                st = max(0.0, float(payload.get("start", clip["start"])))
                en = min(src_dur, float(payload.get("end", clip["end"])))
                if en - st < 3.0:
                    raise HTTPException(status_code=400, detail="Durasi klip minimal 3 detik.")
                clip["start"] = round(st, 2)
                clip["end"] = round(en, 2)
            if "framing" in payload and str(payload["framing"]).lower() in VALID_FRAMINGS:
                new_fr = str(payload["framing"]).lower()
                clip["framing"] = new_fr
                if new_fr != "auto":
                    clip["resolved_framing"] = new_fr
            if "subtitle_style" in payload and str(payload["subtitle_style"]).lower() in VALID_SUB_STYLES:
                clip["subtitle_style"] = str(payload["subtitle_style"]).lower()
            if "subtitle_pos" in payload and str(payload["subtitle_pos"]).lower() in VALID_SUB_POS:
                clip["subtitle_pos"] = str(payload["subtitle_pos"]).lower()
            if "show_subtitles" in payload:
                clip["show_subtitles"] = bool(payload["show_subtitles"])
            if "show_hook_title" in payload:
                clip["show_hook_title"] = bool(payload["show_hook_title"])
            if "quality" in payload and str(payload["quality"]).lower() in VALID_QUALITIES:
                clip["quality"] = str(payload["quality"]).lower()

            clip["status"] = "rendering"
            clip["error"] = None
            pub = _public_clip(clip)

        threading.Thread(target=_render_single_clip_worker, args=(job_id, clip_id), daemon=True).start()
        return {"ok": True, "clip": pub}

    @app.post("/api/jobs/{job_id}/clips")
    def add_manual_clip(job_id: str, payload: Dict[str, Any], _: None = Depends(verify_auth)):
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Body JSON tidak valid.")
        with state_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
            if not (job.get("source_path") or job.get("sections") or job.get("video_url")):
                raise HTTPException(status_code=400, detail="Video sumber belum siap.")
            src_dur = float((job.get("source") or {}).get("duration") or 3600.0)
            st = max(0.0, float(payload.get("start") or 0.0))
            en = min(src_dur, float(payload.get("end") or (st + 30.0)))
            if en - st < 3.0:
                raise HTTPException(status_code=400, detail="Durasi klip manual minimal 3 detik.")
            framing = str(payload.get("framing") or "auto").lower()
            if framing not in VALID_FRAMINGS:
                framing = "auto"
            sub_style = str(payload.get("subtitle_style") or "karaoke_box").lower()
            if sub_style not in VALID_SUB_STYLES:
                sub_style = "karaoke_box"
            cid = f"clip_m_{uuid.uuid4().hex[:6]}"
            rank = len(job["clips"]) + 1
            clip = {
                "clip_id": cid,
                "rank": rank,
                "title": str(payload.get("title") or f"Klip Manual #{rank}").strip()[:80],
                "hook_line": str(payload.get("title") or "Potongan manual pilihanmu").strip()[:120],
                "reason": "Potongan manual sesuai rentang waktu pilihanmu.",
                "viral_score": 80,
                "start": round(st, 2),
                "end": round(en, 2),
                "framing": framing,
                "resolved_framing": framing,
                "subtitle_style": sub_style,
                "subtitle_pos": str(payload.get("subtitle_pos") or "bottom_safe").lower(),
                "show_subtitles": bool(payload.get("show_subtitles", True)),
                "show_hook_title": bool(payload.get("show_hook_title", False)),
                "quality": str(payload.get("quality") or "hd").lower(),
                "hashtags": ["#shorts", "#fyp", "#klip"],
                "analyzer": "manual",
                "status": "rendering",
                "error": None,
                "size_mb": 0.0,
                "encoder": "",
                "srt_preview": "",
                "version": 1,
                "files": {},
            }
            job["clips"].append(clip)
            pub = _public_clip(clip)

        threading.Thread(target=_render_single_clip_worker, args=(job_id, cid), daemon=True).start()
        return {"ok": True, "clip_id": cid, "status": "rendering", "clip": pub}

    def _serve_clip_asset(job_id: str, clip_id: str, asset_key: str, media_type: str, ext: str):
        with state_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
            clip = _find_clip(job, clip_id)
            if not clip:
                raise HTTPException(status_code=404, detail="Klip tidak ditemukan.")
            files = clip.get("files", {})
            path = files.get(asset_key)
            if asset_key == "preview" and (not path or not os.path.exists(path)):
                path = files.get("video")
            fname = f"{_sanitize_stem(clip.get('title'), 'hana_clip')}{ext}"
        if not path or not os.path.exists(path):
            raise HTTPException(status_code=404, detail=f"File {asset_key} belum tersedia.")
        return FileResponse(
            path,
            media_type=media_type,
            filename=fname,
            headers={"Cache-Control": "private, max-age=3600"},
        )

    @app.get("/api/jobs/{job_id}/clips/{clip_id}/preview")
    def get_clip_preview(job_id: str, clip_id: str, _: None = Depends(verify_auth)):
        return _serve_clip_asset(job_id, clip_id, "preview", "video/mp4", "_preview.mp4")

    @app.get("/api/jobs/{job_id}/clips/{clip_id}/video")
    def get_clip_video(job_id: str, clip_id: str, _: None = Depends(verify_auth)):
        return _serve_clip_asset(job_id, clip_id, "video", "video/mp4", ".mp4")

    @app.get("/api/jobs/{job_id}/clips/{clip_id}/srt")
    def get_clip_srt(job_id: str, clip_id: str, _: None = Depends(verify_auth)):
        return _serve_clip_asset(job_id, clip_id, "srt", "application/x-subrip; charset=utf-8", ".srt")

    @app.get("/api/jobs/{job_id}/clips/{clip_id}/thumbnail")
    def get_clip_thumb(job_id: str, clip_id: str, _: None = Depends(verify_auth)):
        return _serve_clip_asset(job_id, clip_id, "thumbnail", "image/png", "_thumb.png")

    return app


def _ensure_cloudflared() -> str:
    existing = shutil.which("cloudflared")
    if existing:
        return existing
    target = "/usr/local/bin/cloudflared"
    if os.path.exists(target):
        return target
    url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
    print("Mengunduh Cloudflare Quick Tunnel client...")
    urllib.request.urlretrieve(url, target)
    st = os.stat(target)
    os.chmod(target, st.st_mode | stat.S_IEXEC)
    return target


def _stop_previous_bridge() -> None:
    prev_srv = globals().pop("_HANA_UVICORN_SERVER", None)
    if prev_srv is not None:
        try:
            prev_srv.should_exit = True
        except Exception:
            pass
    prev_cf = globals().pop("_HANA_CF_PROC", None)
    if prev_cf is not None:
        try:
            prev_cf.terminate()
            prev_cf.wait(timeout=3)
        except Exception:
            try:
                prev_cf.kill()
            except Exception:
                pass


def _run_colab_bridge() -> None:
    import uvicorn
    from IPython.display import HTML, display

    _stop_previous_bridge()
    cf_bin = _ensure_cloudflared()

    token = ""
    if PAKAI_TOKEN:
        token = TOKEN_KUSTOM.strip() or f"HANA-{secrets.token_hex(2).upper()}"

    engine_ctx = globals()
    engine_ctx["GEMINI_API_KEY"] = str(GEMINI_API_KEY or "").strip()
    engine_ctx["WHISPER_MODEL"] = str(WHISPER_MODEL or "medium").strip()

    app = create_hana_api_app(engine_ctx, api_token=token, output_dir="/content/output")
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
        raise RuntimeError("Gagal memperoleh URL Cloudflare Tunnel dalam 25 detik. Coba jalankan ulang Cell 4.")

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

    yunet_path = str(globals().get("YUNET_MODEL_PATH") or DEFAULT_YUNET_PATH)
    yunet_label = "YuNet ONNX" if os.path.isfile(yunet_path) else "Haar Fallback"
    gemini_label = "Aktif (Gemini API)" if engine_ctx["GEMINI_API_KEY"] else "Lokal L4 (Heatmap + FFT)"
    studio_base = (STUDIO_URL.strip() or "https://hana.atnan.my.id/").rstrip("/") + "/"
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
        <div style="font-size:15px;font-weight:600;letter-spacing:-0.02em;">Hana AI Video Clipper — API Bridge v2.2</div>
        <div style="display:flex;align-items:center;gap:6px;font-size:12px;color:#a1a1aa;">
          <span style="width:7px;height:7px;border-radius:999px;background:#22c55e;display:inline-block;"></span>
          <span>Live</span>
        </div>
      </div>
      <div style="font-size:12px;color:#a1a1aa;margin-bottom:6px;">Hardware: <span style="color:#f4f4f5;font-family:monospace;">{encoder_label}</span></div>
      <div style="font-size:12px;color:#a1a1aa;margin-bottom:14px;">Whisper: <span style="color:#f4f4f5;font-family:monospace;">{engine_ctx['WHISPER_MODEL']}</span> &nbsp;·&nbsp; Wajah: <span style="color:#f4f4f5;">{yunet_label}</span> &nbsp;·&nbsp; Skor: <span style="color:#f4f4f5;">{gemini_label}</span></div>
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
        Biarkan cell ini tetap berjalan selama kamu memakai website. Unggah cookies.txt langsung dari modal Koneksi Colab di website jika YouTube membatasi akses.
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
