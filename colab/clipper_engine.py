"""Core AI Video Clipper engine for Google Colab L4 GPU (and local tests).

Can be imported directly in tests, or split cleanly into Cell 2 and Cell 3
of Hana_Video_Clipper_Colab.ipynb using the PART 2 marker below.
"""

import array
import ctypes
import glob
import json
import math
import os
import re
import shutil
import site
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import wave
from typing import Any, Callable, Dict, List, Optional, Tuple

WIDTH = 1080
HEIGHT = 1920
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
MAX_VIDEO_BYTES = 1024 * 1024 * 1024  # 1 GB

HOOK_TRIGGERS_ID = (
    "ternyata",
    "rahasia",
    "jangan",
    "kenapa",
    "mengapa",
    "fakta",
    "kesalahan",
    "cara",
    "padahal",
    "bayangkan",
    "pernah",
    "yang bikin",
    "tips",
    "penting",
    "jujur",
    "gagal",
    "bahaya",
    "wajib",
    "gak nyangka",
    "nggak nyangka",
    "cuma",
    "mulai sekarang",
    "berhenti",
)

HOOK_TRIGGERS_EN = (
    "secret",
    "why",
    "mistake",
    "never",
    "stop doing",
    "truth",
    "nobody",
    "actually",
    "imagine",
    "how to",
    "the problem",
    "here is",
    "crazy",
    "important",
)

STOP_WORDS = {
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "untuk", "dengan", "pada",
    "adalah", "akan", "juga", "atau", "tapi", "karena", "kalau", "bisa", "ada",
    "tidak", "nggak", "gak", "aja", "saja", "buat", "jadi", "kita", "kamu",
    "aku", "saya", "dia", "mereka", "nya", "the", "and", "for", "that", "this",
    "with", "you", "your", "are", "was", "have", "from", "just", "very", "about",
}

_WHISPER_CACHE: Dict[Tuple[str, str], Any] = {}


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        return v if math.isfinite(v) else default
    except Exception:
        return default


def _parse_fps(rate_str: str) -> float:
    raw = str(rate_str or "").strip()
    if "/" in raw:
        num, den = raw.split("/", 1)
        d = _safe_float(den, 1.0)
        return round(_safe_float(num, 30.0) / d, 3) if d > 0 else 30.0
    return round(_safe_float(raw, 30.0) or 30.0, 3)


def probe_video(path: str) -> Dict[str, Any]:
    """Read basic video stream metadata via ffprobe with safe fallbacks."""
    fallback = {
        "duration": 0.0,
        "width": 1920,
        "height": 1080,
        "fps": 30.0,
        "has_audio": True,
    }
    if not path or not os.path.exists(path) or not shutil.which("ffprobe"):
        return fallback
    cmd = [
        "ffprobe",
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        path,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if res.returncode != 0 or not res.stdout:
            return fallback
        data = json.loads(res.stdout)
        streams = data.get("streams") or []
        v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        has_audio = any(s.get("codec_type") == "audio" for s in streams)
        dur = _safe_float((data.get("format") or {}).get("duration"), 0.0)
        if dur <= 0 and v_stream:
            dur = _safe_float(v_stream.get("duration"), 0.0)
        width = int(v_stream.get("width", 1920)) if v_stream else 1920
        height = int(v_stream.get("height", 1080)) if v_stream else 1080
        fps = _parse_fps(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "30/1") if v_stream else 30.0
        return {
            "duration": round(max(0.0, dur), 2),
            "width": max(1, width),
            "height": max(1, height),
            "fps": fps if fps > 0 else 30.0,
            "has_audio": has_audio,
        }
    except Exception:
        return fallback


def _detect_ytdlp_js_runtime() -> List[str]:
    """Return --js-runtimes flags for yt-dlp EJS challenge solving."""
    if shutil.which("deno"):
        return []  # yt-dlp enables deno by default
    node_path = shutil.which("node")
    if node_path:
        return ["--js-runtimes", f"node:{node_path}"]
    return []


def _cleanup_partial_downloads(out_dir: str) -> None:
    for fn in os.listdir(out_dir):
        if fn.startswith("source.") and (
            fn.endswith(".part")
            or fn.endswith(".ytdl")
            or fn.endswith(".temp")
            or re.match(r"^source\.f\d+\.", fn)
        ):
            try:
                os.remove(os.path.join(out_dir, fn))
            except Exception:
                pass


def download_video_url(
    url: str,
    out_dir: str,
    on_progress: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, Any]:
    """Download a video from YouTube/TikTok/direct link via yt-dlp up to 1080p MP4."""
    clean_url = str(url or "").strip()
    if not re.match(r"^https?://", clean_url, re.IGNORECASE):
        raise RuntimeError("Link video tidak valid. Gunakan URL yang diawali https:// atau http://.")

    os.makedirs(out_dir, exist_ok=True)
    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp belum terpasang di runtime Colab. Jalankan ulang Cell 1.")

    out_tpl = os.path.join(out_dir, "source.%(ext)s")
    js_args = _detect_ytdlp_js_runtime()
    cookie_args: List[str] = []
    for ck_path in (os.environ.get("YT_COOKIES_PATH", ""), "/content/cookies.txt"):
        if ck_path and os.path.isfile(ck_path):
            cookie_args = ["--cookies", ck_path]
            break

    base_cmd = [
        "yt-dlp",
        "--no-playlist",
        "--newline",
        "--no-warnings",
        "--force-ipv4",
        "--retries", "4",
        "--fragment-retries", "4",
        "--merge-output-format", "mp4",
        "--write-info-json",
        *js_args,
        *cookie_args,
    ]

    is_youtube = bool(re.search(r"(youtube\.com|youtu\.be)", clean_url, re.IGNORECASE))
    if is_youtube:
        attempts: List[Tuple[str, List[str]]] = [
            ("default", ["-f", "bv*[height<=1080]+ba/b[height<=1080]/best"]),
            (
                "android,tv_simply",
                [
                    "--extractor-args", "youtube:player_client=android,tv_simply",
                    "-f", "bv*[height<=1080]+ba/b[height<=1080]/best",
                ],
            ),
            (
                "single-stream",
                [
                    "--extractor-args", "youtube:player_client=default,-web_embedded",
                    "-f", "b[height<=1080]/b[height<=720]/best",
                ],
            ),
        ]
    else:
        attempts = [("default", ["-f", "bv*[height<=1080]+ba/b[height<=1080]/best"])]

    if on_progress:
        on_progress(5.0, "Mengunduh video dari link sumber...")

    pct_re = re.compile(r"\[download\]\s+([0-9]+(?:\.[0-9]+)?)%")
    last_lines: List[str] = []
    ret = 1
    total_attempts = len(attempts)

    for attempt_idx, (_label, extra_args) in enumerate(attempts, start=1):
        if attempt_idx > 1:
            _cleanup_partial_downloads(out_dir)
            if on_progress:
                on_progress(
                    5.0,
                    f"Mencoba ulang unduhan YouTube (mode kompatibilitas {attempt_idx}/{total_attempts})...",
                )

        cmd = [*base_cmd, *extra_args, "-o", out_tpl, clean_url]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        last_lines = []
        assert proc.stdout is not None
        for line in proc.stdout:
            stripped = line.strip()
            if stripped:
                last_lines.append(stripped)
                if len(last_lines) > 12:
                    last_lines.pop(0)
            m = pct_re.search(stripped)
            if m and on_progress:
                p = max(0.0, min(100.0, float(m.group(1))))
                on_progress(5.0 + p * 0.2, f"Mengunduh video ({p:.0f}%)...")

        ret = proc.wait()
        if ret == 0:
            break

    if ret != 0:
        detail = " | ".join(last_lines[-3:])
        if "403" in detail or "Forbidden" in detail:
            raise RuntimeError(
                "YouTube memblokir unduhan langsung dari IP Colab (HTTP 403). "
                "Coba unggah file MP4 lewat tab Unggah File Video (atau simpan cookies.txt di /content/cookies.txt). "
                f"({detail[:220]})"
            )
        raise RuntimeError(f"Gagal mengunduh video dari link tersebut. Pastikan link publik dan bisa diakses. ({detail[:220]})")

    video_path = ""
    info_title = ""
    info_dur = 0.0
    for fn in os.listdir(out_dir):
        full = os.path.join(out_dir, fn)
        ext = os.path.splitext(fn)[1].lower()
        if fn.endswith(".info.json"):
            try:
                with open(full, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                info_title = str(meta.get("title") or "").strip()
                info_dur = _safe_float(meta.get("duration"), 0.0)
            except Exception:
                pass
        elif fn.startswith("source.") and ext in VIDEO_EXTS:
            if not video_path or ext == ".mp4":
                video_path = full

    if not video_path or not os.path.exists(video_path):
        raise RuntimeError("File video hasil unduhan tidak ditemukan.")

    probed = probe_video(video_path)
    return {
        "path": video_path,
        "title": info_title or "Video Sumber",
        "duration": probed["duration"] or round(info_dur, 2),
        "width": probed["width"],
        "height": probed["height"],
        "fps": probed["fps"],
        "has_audio": probed["has_audio"],
    }


def extract_audio_wav(video_path: str, wav_path: str) -> str:
    """Extract 16 kHz mono 16-bit PCM WAV audio for Whisper and energy analysis."""
    os.makedirs(os.path.dirname(wav_path) or ".", exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", video_path,
        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
        wav_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Gagal mengekstrak audio dari video: {res.stderr[:220]}")
    return wav_path


def compute_audio_energy(wav_path: str) -> List[float]:
    """Compute normalized 1-second RMS energy curve [0.0..1.0] using stdlib wave."""
    if not wav_path or not os.path.exists(wav_path):
        return []
    try:
        with wave.open(wav_path, "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            if sampwidth != 2 or framerate <= 0:
                return []
            chunk_frames = framerate  # 1 second windows
            values: List[float] = []
            while True:
                raw = wf.readframes(chunk_frames)
                if not raw:
                    break
                samples = array.array("h")
                samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
                if not samples:
                    values.append(0.0)
                    continue
                if n_channels > 1:
                    samples_slice = samples[::n_channels]
                else:
                    samples_slice = samples
                if not samples_slice:
                    values.append(0.0)
                    continue
                sq_sum = 0.0
                for s in samples_slice:
                    sq_sum += float(s) * float(s)
                rms = math.sqrt(sq_sum / len(samples_slice))
                values.append(rms)
            if not values:
                return []
            peak = max(values) or 1.0
            return [round(min(1.0, v / peak), 4) for v in values]
    except Exception:
        return []


def _ensure_cuda_libs() -> bool:
    """Register nvidia-cublas-cu12 / nvidia-cudnn-cu12 libs for ctranslate2 dlopen()."""
    candidates: List[str] = []
    seen = set()

    def _add(path: str) -> None:
        if not path:
            return
        norm = os.path.normpath(path)
        if norm not in seen and os.path.isdir(norm):
            seen.add(norm)
            candidates.append(norm)

    for pkg_name in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            mod = __import__(pkg_name, fromlist=["__path__"])
            for p in getattr(mod, "__path__", []) or []:
                _add(os.path.join(p, "lib"))
                _add(os.path.join(os.path.dirname(p), "lib"))
        except Exception:
            pass

    roots: List[str] = []
    try:
        roots.extend(site.getsitepackages() or [])
    except Exception:
        pass
    roots.extend(sys.path or [])
    for sp in roots:
        if not sp or not os.path.isdir(sp):
            continue
        for lib_dir in glob.glob(os.path.join(sp, "nvidia", "*", "lib")):
            _add(lib_dir)

    for sys_dir in (
        "/usr/local/cuda-12/lib64",
        "/usr/local/cuda-12.2/lib64",
        "/usr/local/cuda-12.4/lib64",
        "/usr/local/cuda-12.6/lib64",
        "/usr/local/cuda/lib64",
    ):
        _add(sys_dir)

    if candidates:
        cur_ld = os.environ.get("LD_LIBRARY_PATH", "")
        cur_parts = [p for p in cur_ld.split(":") if p]
        merged = list(cur_parts)
        for d in candidates:
            if d not in merged:
                merged.append(d)
        os.environ["LD_LIBRARY_PATH"] = ":".join(merged)

        ld_conf_dir = "/etc/ld.so.conf.d"
        if os.path.isdir(ld_conf_dir) and os.access(ld_conf_dir, os.W_OK):
            try:
                conf_path = os.path.join(ld_conf_dir, "hana_cuda.conf")
                with open(conf_path, "w", encoding="utf-8") as cf:
                    cf.write("\n".join(candidates) + "\n")
                subprocess.run(["ldconfig"], capture_output=True, timeout=10)
            except Exception:
                pass

    preload_order = (
        "libcublasLt.so.12",
        "libcublas.so.12",
        "libcudnn.so.9",
        "libcudnn_ops.so.9",
        "libcudnn_cnn.so.9",
    )
    rtld_global = getattr(ctypes, "RTLD_GLOBAL", 0)
    for lib_name in preload_order:
        for d in candidates:
            full = os.path.join(d, lib_name)
            if os.path.exists(full):
                try:
                    ctypes.CDLL(full, mode=rtld_global)
                    break
                except Exception:
                    continue

    try:
        ctypes.CDLL("libcublas.so.12")
        return True
    except Exception:
        return False


def _load_whisper_model(model_size: str = "medium", device: str = "auto"):
    resolved_dev = device
    compute_type = "int8"
    if resolved_dev == "auto":
        has_cuda = False
        try:
            import ctranslate2  # type: ignore

            has_cuda = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            try:
                chk = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=2)
                has_cuda = chk.returncode == 0 and "GPU" in chk.stdout
            except Exception:
                has_cuda = False
        if has_cuda and _ensure_cuda_libs():
            resolved_dev = "cuda"
        else:
            resolved_dev = "cpu"
    if resolved_dev == "cuda":
        compute_type = "float16"

    key = (model_size, resolved_dev)
    if key not in _WHISPER_CACHE:
        from faster_whisper import WhisperModel  # type: ignore

        if resolved_dev == "cpu":
            cpu_threads = min(12, os.cpu_count() or 4)
            _WHISPER_CACHE[key] = WhisperModel(
                model_size, device="cpu", compute_type="int8", cpu_threads=cpu_threads
            )
        else:
            _WHISPER_CACHE[key] = WhisperModel(model_size, device="cuda", compute_type=compute_type)
    return _WHISPER_CACHE[key]


def _load_wav_as_float32(wav_path: str):
    """Load 16 kHz PCM16 WAV into a mono float32 numpy array to bypass PyAV av.open()."""
    try:
        import numpy as np  # type: ignore
    except Exception:
        return wav_path

    try:
        with wave.open(wav_path, "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            if sampwidth != 2 or framerate != 16000:
                return wav_path
            raw = wf.readframes(wf.getnframes())
        if not raw:
            return np.zeros((0,), dtype=np.float32)
        trimmed = raw[: len(raw) - (len(raw) % 2)]
        samples = np.frombuffer(trimmed, dtype="<i2").astype(np.float32) / 32768.0
        if n_channels > 1:
            usable = len(samples) - (len(samples) % n_channels)
            samples = samples[:usable].reshape(-1, n_channels).mean(axis=1)
        return np.ascontiguousarray(samples, dtype=np.float32)
    except Exception:
        return wav_path


def _is_cuda_lib_error(exc: Exception) -> bool:
    msg = str(exc or "").lower()
    return any(tok in msg for tok in ("cublas", "cudnn", "cuda", "cufft", "cusparse", "nvrtc", ".so."))


def transcribe_video(
    wav_path: str,
    language: str = "auto",
    model_size: str = "medium",
    device: str = "auto",
    on_progress: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, Any]:
    """Transcribe audio with word timestamps using faster-whisper on Colab L4 GPU."""
    lang_arg = None if str(language or "auto").lower() in ("", "auto") else str(language).lower()
    if not wav_path or not os.path.exists(wav_path):
        return {"language": lang_arg or "id", "segments": [], "words": []}

    audio_input = _load_wav_as_float32(wav_path)
    if not isinstance(audio_input, str) and len(audio_input) == 0:
        return {"language": lang_arg or "id", "segments": [], "words": []}

    def _run_transcribe(target_model: Any, vad_flag: bool) -> Dict[str, Any]:
        seg_iter, info = target_model.transcribe(
            audio_input,
            language=lang_arg,
            vad_filter=vad_flag,
            word_timestamps=True,
            beam_size=4,
        )
        total_dur = max(1.0, _safe_float(getattr(info, "duration", 1.0), 1.0))
        segments: List[Dict[str, Any]] = []
        all_words: List[Dict[str, Any]] = []

        for seg in seg_iter:
            words_out: List[Dict[str, Any]] = []
            for w in getattr(seg, "words", None) or []:
                tok = str(getattr(w, "word", "") or "").strip()
                if not tok:
                    continue
                item = {
                    "word": tok,
                    "start": round(max(0.0, _safe_float(w.start, 0.0)), 3),
                    "end": round(max(0.0, _safe_float(w.end, 0.0)), 3),
                }
                if item["end"] < item["start"]:
                    item["end"] = item["start"] + 0.15
                words_out.append(item)
                all_words.append(item)

            seg_text = str(getattr(seg, "text", "") or "").strip()
            if seg_text:
                segments.append({
                    "start": round(max(0.0, _safe_float(seg.start, 0.0)), 3),
                    "end": round(max(0.0, _safe_float(seg.end, 0.0)), 3),
                    "text": seg_text,
                    "words": words_out,
                })
            if on_progress:
                frac = min(1.0, _safe_float(seg.end, 0.0) / total_dur)
                on_progress(32.0 + frac * 18.0, f"Mentranskrip audio ({frac * 100:.0f}%)...")

        return {
            "language": str(getattr(info, "language", lang_arg or "id") or "id"),
            "segments": segments,
            "words": all_words,
        }

    if on_progress:
        on_progress(28.0, f"Memuat model Whisper ({model_size})...")
    model = _load_whisper_model(model_size=model_size, device=device)

    if on_progress:
        on_progress(32.0, "Mentranskrip audio & timestamp per kata...")

    try:
        return _run_transcribe(model, True)
    except Exception as exc:
        if _is_cuda_lib_error(exc) and device != "cpu":
            cpu_n = min(12, os.cpu_count() or 4)
            if on_progress:
                on_progress(32.0, f"Beralih ke mode CPU ({cpu_n} core) untuk transkrip...")
            cpu_model = _load_whisper_model(model_size=model_size, device="cpu")
            try:
                return _run_transcribe(cpu_model, True)
            except Exception:
                return _run_transcribe(cpu_model, False)
        if on_progress:
            on_progress(32.0, "Mentranskrip audio (mode kompatibilitas)...")
        return _run_transcribe(model, False)


def _clean_title_from_text(text: str, fallback_idx: int) -> str:
    cleaned = re.sub(r"[^\w\s?!'-]+", " ", str(text or "")).strip()
    words = [w for w in cleaned.split() if w]
    if not words:
        return f"Momen Menarik #{fallback_idx}"
    short = " ".join(words[:7])
    if len(words) > 7:
        short = short.rstrip(".,;:")
    return short[:1].upper() + short[1:]


def _extract_hashtags(text: str, language: str = "id") -> List[str]:
    words = re.findall(r"[a-zA-Z]{4,}", str(text or "").lower())
    freq: Dict[str, int] = {}
    for w in words:
        if w in STOP_WORDS:
            continue
        freq[w] = freq.get(w, 0) + 1
    top = [k for k, _ in sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:2]]
    tags = [f"#{w}" for w in top]
    defaults = ["#fyp", "#shorts", "#edukasi"] if str(language).startswith("id") else ["#fyp", "#shorts", "#viral"]
    for d in defaults:
        if d not in tags and len(tags) < 4:
            tags.append(d)
    return tags[:4]


def _window_overlap_ratio(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    inter = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    if inter <= 0:
        return 0.0
    min_len = max(0.1, min(a_end - a_start, b_end - b_start))
    return inter / min_len


def _score_candidate_window(
    window_segs: List[Dict[str, Any]],
    start: float,
    end: float,
    energy_curve: List[float],
    min_dur: float,
    max_dur: float,
) -> Tuple[float, str, List[str]]:
    dur = max(1.0, end - start)
    full_text = " ".join(s.get("text", "") for s in window_segs).strip()
    opening_text = " ".join(
        s.get("text", "") for s in window_segs if _safe_float(s.get("start"), 0.0) <= start + 6.0
    ).lower()
    words = full_text.split()
    wc = len(words)

    # 1. Opening hook trigger score (0..32)
    hook_hits = 0
    for kw in HOOK_TRIGGERS_ID + HOOK_TRIGGERS_EN:
        if kw in opening_text:
            hook_hits += 1
    has_q = "?" in opening_text
    has_num = bool(re.search(r"\b\d+", opening_text))
    hook_score = min(32.0, hook_hits * 9.0 + (9.0 if has_q else 0.0) + (6.0 if has_num else 0.0))

    # 2. Audio RMS energy & peak excitement (0..26)
    energy_score = 12.0
    peak_energy = 0.0
    if energy_curve:
        i0 = max(0, int(math.floor(start)))
        i1 = min(len(energy_curve), max(i0 + 1, int(math.ceil(end))))
        slice_e = energy_curve[i0:i1]
        if slice_e:
            avg_e = sum(slice_e) / len(slice_e)
            peak_energy = max(slice_e)
            energy_score = min(26.0, avg_e * 18.0 + peak_energy * 8.0)

    # 3. Engaging speech pacing (0..24) — sweet spot 2.0..3.6 words/sec
    wps = wc / dur
    if 2.0 <= wps <= 3.6:
        pace_score = 24.0
    elif 1.4 <= wps < 2.0 or 3.6 < wps <= 4.3:
        pace_score = 17.0
    elif wps > 0.8:
        pace_score = 10.0
    else:
        pace_score = 3.0

    # 4. Closure & sweet-spot duration bonus (0..18)
    end_text = window_segs[-1].get("text", "").strip() if window_segs else ""
    closure_bonus = 9.0 if end_text.endswith((".", "!", "?")) else 4.0
    target_mid = (min_dur + max_dur) * 0.5
    dur_dist = abs(dur - target_mid) / max(1.0, (max_dur - min_dur) * 0.5)
    dur_bonus = max(2.0, 9.0 * (1.0 - min(1.0, dur_dist * 0.7)))

    raw = hook_score + energy_score + pace_score + closure_bonus + dur_bonus
    # Keep displayed viral score realistic in 74..97 range
    score = round(max(74.0, min(97.0, 68.0 + raw * 0.29)))

    reasons: List[str] = []
    if hook_hits > 0 or has_q:
        reasons.append("pembuka langsung memicu rasa penasaran")
    if peak_energy >= 0.72:
        reasons.append("intonasi & energi audio naik tajam")
    if 2.0 <= wps <= 3.6:
        reasons.append("tempo bicara padat & enak diikuti")
    if end_text.endswith((".", "!", "?")):
        reasons.append("kalimat penutup tuntas")
    if not reasons:
        reasons.append("ritme segmen stabil dengan durasi pas untuk Reels/Shorts")

    reason_text = "Dipilih karena " + ", ".join(reasons[:2]) + "."
    return float(score), reason_text, words


def _find_clips_with_gemini(
    segments: List[Dict[str, Any]],
    duration: float,
    clip_count: int,
    min_dur: float,
    max_dur: float,
    api_key: str,
    language: str,
) -> List[Dict[str, Any]]:
    lines = []
    for s in segments[:260]:
        st = _safe_float(s.get("start"), 0.0)
        en = _safe_float(s.get("end"), st)
        txt = str(s.get("text", "")).strip()
        if txt:
            lines.append(f"[{st:.1f}-{en:.1f}] {txt}")
    if not lines:
        return []

    transcript_text = "\n".join(lines)[:28000]
    prompt = (
        f"Kamu adalah editor video pendek viral (TikTok/Reels/Shorts). "
        f"Dari transkrip ber-timestamp berikut (durasi total {duration:.1f} detik), pilih tepat {clip_count} "
        f"klip terbaik yang TIDAK saling tumpang tindih dengan durasi masing-masing {min_dur:.0f}–{max_dur:.0f} detik.\n"
        f"Syarat:\n"
        f"- Mulai dari kalimat hook yang kuat (memicu penasaran/emosi/insight langsung di 3 detik pertama).\n"
        f"- Berakhir di kalimat yang tuntas.\n"
        f"- Semua judul, hook_line, dan reason wajib dalam Bahasa Indonesia natural.\n"
        f"- Judul maksimal 7 kata.\n"
        f"- suggested_framing: pilih 'face_track' untuk obrolan/podcast/wajah, atau 'blur_fit' untuk screen recording/presentasi.\n"
        f"Balas HANYA JSON array sesuai skema.\n\nTRANSKRIP:\n{transcript_text}"
    )

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "title": {"type": "STRING"},
                        "hook_line": {"type": "STRING"},
                        "reason": {"type": "STRING"},
                        "viral_score": {"type": "INTEGER"},
                        "start": {"type": "NUMBER"},
                        "end": {"type": "NUMBER"},
                        "suggested_framing": {"type": "STRING"},
                        "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
                    },
                    "required": ["title", "hook_line", "reason", "viral_score", "start", "end"],
                },
            },
        },
    }

    payload_bytes = json.dumps(body).encode("utf-8")
    for model_name in ("gemini-2.5-flash", "gemini-2.0-flash"):
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(
            endpoint,
            data=payload_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            text_out = (
                raw.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
            parsed = json.loads(text_out)
            if not isinstance(parsed, list):
                continue
            clips: List[Dict[str, Any]] = []
            for idx, item in enumerate(parsed):
                st = max(0.0, min(duration - 5.0, _safe_float(item.get("start"), 0.0)))
                en = max(st + 8.0, min(duration, _safe_float(item.get("end"), st + min_dur)))
                if any(_window_overlap_ratio(st, en, c["start"], c["end"]) >= 0.25 for c in clips):
                    continue
                framing = str(item.get("suggested_framing") or "face_track").strip().lower()
                if framing not in ("face_track", "blur_fit"):
                    framing = "face_track"
                tags = [t if str(t).startswith("#") else f"#{t}" for t in (item.get("hashtags") or [])[:4]]
                if not tags:
                    tags = _extract_hashtags(item.get("title", ""), language)
                clips.append({
                    "start": round(st, 2),
                    "end": round(en, 2),
                    "title": str(item.get("title") or f"Klip Viral #{idx + 1}").strip()[:64],
                    "hook_line": str(item.get("hook_line") or item.get("title") or "").strip()[:120],
                    "reason": str(item.get("reason") or "Terpilih sebagai momen paling menarik oleh analisis Gemini.").strip(),
                    "viral_score": int(max(70, min(99, _safe_float(item.get("viral_score"), 85)))),
                    "suggested_framing": framing,
                    "hashtags": tags,
                    "analyzer": model_name,
                })
            if clips:
                clips.sort(key=lambda c: -c["viral_score"])
                return clips[:clip_count]
        except Exception:
            continue
    return []


def find_viral_clips(
    segments: List[Dict[str, Any]],
    duration: float,
    energy_curve: List[float],
    clip_count: int = 4,
    min_dur: float = 25.0,
    max_dur: float = 60.0,
    gemini_api_key: str = "",
    language: str = "id",
) -> List[Dict[str, Any]]:
    """Select top non-overlapping short clips via Gemini API (optional) or local smart scorer."""
    safe_count = max(1, min(10, int(clip_count or 4)))
    total_dur = max(1.0, _safe_float(duration, 0.0))
    if segments and total_dur <= 1.0:
        total_dur = max(_safe_float(s.get("end"), 0.0) for s in segments)

    min_d = max(8.0, min(float(min_dur), total_dur))
    max_d = max(min_d, min(float(max_dur), total_dur))

    # Optional Gemini API path with automatic local fallback
    key = str(gemini_api_key or "").strip()
    if key and segments:
        ai_clips = _find_clips_with_gemini(
            segments=segments,
            duration=total_dur,
            clip_count=safe_count,
            min_dur=min_d,
            max_dur=max_d,
            api_key=key,
            language=language,
        )
        if ai_clips:
            for i, c in enumerate(ai_clips, start=1):
                c["rank"] = i
            return ai_clips

    # Local smart scorer fallback (100% offline, zero API key needed)
    candidates: List[Dict[str, Any]] = []
    if segments:
        n_segs = len(segments)
        for i in range(n_segs):
            st = max(0.0, _safe_float(segments[i].get("start"), 0.0))
            if st >= total_dur - 4.0:
                break
            win: List[Dict[str, Any]] = []
            for j in range(i, n_segs):
                win.append(segments[j])
                en = min(total_dur, _safe_float(segments[j].get("end"), st))
                d = en - st
                if d < min_d and j < n_segs - 1:
                    continue
                if d > max_d and len(win) > 1:
                    break
                if d >= min(8.0, total_dur):
                    score, reason, words = _score_candidate_window(win, st, en, energy_curve, min_d, max_d)
                    full_txt = " ".join(s.get("text", "") for s in win).strip()
                    first_txt = str(win[0].get("text", "")).strip()
                    candidates.append({
                        "start": round(st, 2),
                        "end": round(en, 2),
                        "score": score,
                        "title": _clean_title_from_text(first_txt, len(candidates) + 1),
                        "hook_line": first_txt[:110],
                        "reason": reason,
                        "hashtags": _extract_hashtags(full_txt, language),
                        "suggested_framing": "face_track",
                        "analyzer": "local_l4_scorer",
                        "_tie": len(words),
                    })
                if d >= max_d:
                    break

    # Fallback if video has no transcript segments or very short duration
    if not candidates:
        win_len = min(max_d, max(min(12.0, total_dur), total_dur / safe_count))
        step = max(win_len * 0.85, (total_dur - win_len) / max(1, safe_count - 1)) if safe_count > 1 and total_dur > win_len else win_len
        for idx in range(safe_count):
            st = min(max(0.0, total_dur - win_len), idx * step)
            en = min(total_dur, st + win_len)
            if en - st < 4.0 and idx > 0:
                break
            e_avg = 0.5
            if energy_curve:
                i0 = max(0, int(st))
                i1 = min(len(energy_curve), max(i0 + 1, int(math.ceil(en))))
                e_slice = energy_curve[i0:i1]
                e_avg = sum(e_slice) / len(e_slice) if e_slice else 0.5
            candidates.append({
                "start": round(st, 2),
                "end": round(en, 2),
                "score": round(78 + e_avg * 14),
                "title": f"Momen Sorotan #{idx + 1}",
                "hook_line": f"Potongan otomatis detik {st:.0f} sampai {en:.0f}",
                "reason": "Dipilih berdasarkan puncak energi audio dan pembagian durasi optimal 9:16.",
                "hashtags": ["#shorts", "#fyp", "#highlight"],
                "suggested_framing": "face_track",
                "analyzer": "local_l4_scorer",
                "_tie": 0,
            })

    candidates.sort(key=lambda c: (-c["score"], -c.get("_tie", 0), c["start"]))
    selected: List[Dict[str, Any]] = []
    for cand in candidates:
        if len(selected) >= safe_count:
            break
        if any(_window_overlap_ratio(cand["start"], cand["end"], s["start"], s["end"]) >= 0.20 for s in selected):
            continue
        selected.append({
            "start": cand["start"],
            "end": cand["end"],
            "title": cand["title"],
            "hook_line": cand["hook_line"],
            "reason": cand["reason"],
            "viral_score": int(cand["score"]),
            "suggested_framing": cand["suggested_framing"],
            "hashtags": cand["hashtags"],
            "analyzer": cand["analyzer"],
        })

    selected.sort(key=lambda c: -c["viral_score"])
    for idx, c in enumerate(selected, start=1):
        c["rank"] = idx
    return selected


# === PART 2: FRAMING, SUBTITLES & RENDER ===

def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms_total, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_ass_time(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs_total, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return str(text or "").replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ").strip()


def _escape_ffmpeg_filter_path(path: str) -> str:
    # Escape characters significant to FFmpeg filtergraph arguments
    return path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")


def build_caption_chunks(
    words: List[Dict[str, Any]],
    clip_start: float,
    clip_end: float,
    max_words: int = 3,
    max_chars: int = 20,
) -> List[Dict[str, Any]]:
    """Shift word timestamps relative to clip_start and group into punchy short-form lines."""
    rel_words: List[Dict[str, Any]] = []
    clip_dur = max(0.2, clip_end - clip_start)
    for w in words or []:
        ws = _safe_float(w.get("start"), -1.0)
        we = _safe_float(w.get("end"), -1.0)
        tok = str(w.get("word") or "").strip()
        if not tok or we <= clip_start or ws >= clip_end:
            continue
        rs = max(0.0, ws - clip_start)
        re_ = min(clip_dur, max(rs + 0.08, we - clip_start))
        rel_words.append({"word": tok, "start": round(rs, 3), "end": round(re_, 3)})

    chunks: List[Dict[str, Any]] = []
    buf: List[Dict[str, Any]] = []
    buf_chars = 0
    for w in rel_words:
        wl = len(w["word"])
        gap = (w["start"] - buf[-1]["end"]) if buf else 0.0
        if buf and (len(buf) >= max_words or buf_chars + 1 + wl > max_chars or gap > 0.65):
            chunks.append({
                "start": buf[0]["start"],
                "end": buf[-1]["end"],
                "words": buf,
                "text": " ".join(x["word"] for x in buf),
            })
            buf = [w]
            buf_chars = wl
        else:
            buf_chars += (1 if buf else 0) + wl
            buf.append(w)
    if buf:
        chunks.append({
            "start": buf[0]["start"],
            "end": buf[-1]["end"],
            "words": buf,
            "text": " ".join(x["word"] for x in buf),
        })
    return chunks


def build_srt_content(chunks: List[Dict[str, Any]]) -> str:
    """Build standard .srt subtitle file contents from caption chunks."""
    lines: List[str] = []
    for idx, ch in enumerate(chunks, start=1):
        st = _safe_float(ch.get("start"), 0.0)
        en = max(st + 0.25, _safe_float(ch.get("end"), st + 1.0))
        txt = str(ch.get("text") or "").strip()
        if not txt:
            continue
        lines.append(f"{idx}\n{_fmt_srt_time(st)} --> {_fmt_srt_time(en)}\n{txt}\n")
    return "\n".join(lines)


def build_ass_subtitles(
    chunks: List[Dict[str, Any]],
    style: str = "karaoke_box",
    position: str = "bottom_safe",
    res_w: int = WIDTH,
    res_h: int = HEIGHT,
) -> str:
    """Build ASS v4+ subtitles with sharp per-word active highlight events."""
    style_key = str(style or "karaoke_box").lower()
    scale = res_h / 1920.0
    margin_v = int(round((680 if position == "mid_lower" else 420) * scale))
    margin_lr = int(round(76 * (res_w / 1080.0)))

    if style_key == "pop_bold":
        font_size = int(round(72 * scale))
        primary_col = "&H00FFFFFF"
        active_tag = r"{\c&H004BF5FA&\fscx108\fscy108}"  # Amber/gold #FAF54B-ish in BGR
        reset_tag = r"{\c&H00FFFFFF&\fscx100\fscy100}"
        border_style = 1
        outline = max(2, int(round(6 * scale)))
        shadow = max(1, int(round(3 * scale)))
        back_col = "&H80000000"
        bold = -1
        upper = True
    elif style_key == "minimal_clean":
        font_size = int(round(56 * scale))
        primary_col = "&H26E4E4E7"
        active_tag = r"{\c&H00FAFAFA&\b1}"
        reset_tag = r"{\c&H26E4E4E7&\b0}"
        border_style = 1
        outline = max(1, int(round(2.5 * scale)))
        shadow = max(1, int(round(2.5 * scale)))
        back_col = "&H90000000"
        bold = 0
        upper = False
    else:  # karaoke_box (default)
        font_size = int(round(60 * scale))
        primary_col = "&H00F8FAFC"
        active_tag = r"{\c&H00F8BD38&\fscx106\fscy106}"  # Cyan #38BDF8 in BGR
        reset_tag = r"{\c&H00F8FAFC&\fscx100\fscy100}"
        border_style = 3
        outline = max(8, int(round(16 * scale)))
        shadow = 0
        back_col = "&H3209090B"
        bold = -1
        upper = False

    header = "\n".join([
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {res_w}",
        f"PlayResY: {res_h}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,Plus Jakarta Sans,{font_size},{primary_col},&H00FFFFFF,&H0009090B,{back_col},"
        f"{bold},0,0,0,100,100,0,0,{border_style},{outline},{shadow},2,{margin_lr},{margin_lr},{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])

    events: List[str] = []
    for ch in chunks or []:
        c_words = ch.get("words") or []
        if not c_words:
            continue
        for active_idx, aw in enumerate(c_words):
            ev_start = _safe_float(aw.get("start"), 0.0)
            if active_idx < len(c_words) - 1:
                ev_end = max(ev_start + 0.06, _safe_float(c_words[active_idx + 1].get("start"), aw.get("end", ev_start + 0.25)))
            else:
                ev_end = max(ev_start + 0.14, _safe_float(aw.get("end"), ev_start + 0.35))
            parts: List[str] = []
            for j, w in enumerate(c_words):
                txt = _escape_ass_text(w.get("word", ""))
                if upper:
                    txt = txt.upper()
                if j == active_idx:
                    parts.append(f"{active_tag}{txt}{reset_tag}")
                else:
                    parts.append(txt)
            events.append(f"Dialogue: 0,{_fmt_ass_time(ev_start)},{_fmt_ass_time(ev_end)},Default,,0,0,0,,{' '.join(parts)}")

    return header + "\n" + "\n".join(events) + "\n"


def _load_pil_font(size: int, bold: bool = True):
    from PIL import ImageFont

    candidates = [
        "/usr/share/fonts/truetype/plus-jakarta-sans/PlusJakartaSans-ExtraBold.ttf" if bold else "/usr/share/fonts/truetype/plus-jakarta-sans/PlusJakartaSans-SemiBold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def render_hook_overlay_png(title: str, out_png: str, res_w: int = WIDTH, res_h: int = HEIGHT) -> str:
    """Render a minimal monochrome hook headline PNG positioned in the top safe-zone."""
    from PIL import Image, ImageDraw

    os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
    img = Image.new("RGBA", (res_w, res_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    text = str(title or "").strip()
    if not text:
        img.save(out_png, format="PNG")
        return out_png

    scale = res_h / 1920.0
    font_size = max(24, int(round(48 * scale)))
    font = _load_pil_font(font_size, bold=True)
    max_text_w = int(res_w * 0.78)

    lines: List[str] = []
    cur = ""
    for w in text.split():
        cand = f"{cur} {w}".strip()
        bb = draw.textbbox((0, 0), cand, font=font)
        if cur and (bb[2] - bb[0]) > max_text_w:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    lines = lines[:2]

    line_heights = []
    max_lw = 0
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        max_lw = max(max_lw, bb[2] - bb[0])
        line_heights.append(max(font_size, bb[3] - bb[1]))

    pad_x = int(round(34 * scale))
    pad_y = int(round(20 * scale))
    line_gap = int(round(10 * scale))
    box_w = min(int(res_w * 0.9), max_lw + pad_x * 2)
    box_h = sum(line_heights) + line_gap * max(0, len(lines) - 1) + pad_y * 2
    x0 = (res_w - box_w) // 2
    y0 = int(round(215 * scale))

    draw.rounded_rectangle(
        [x0, y0, x0 + box_w, y0 + box_h],
        radius=int(round(20 * scale)),
        fill=(9, 9, 11, 215),
        outline=(250, 250, 250, 75),
        width=max(1, int(round(2 * scale))),
    )
    cy = y0 + pad_y
    for ln, lh in zip(lines, line_heights):
        bb = draw.textbbox((0, 0), ln, font=font)
        lw = bb[2] - bb[0]
        draw.text(((res_w - lw) // 2, cy - bb[1]), ln, font=font, fill=(250, 250, 250, 255))
        cy += lh + line_gap

    img.save(out_png, format="PNG")
    return out_png


def build_crop_x_expr(keyframes: List[Tuple[float, int]], max_x: int) -> str:
    """Build a bounded FFmpeg expression interpolating horizontal crop offset X over time."""
    bound = max(0, int(max_x))
    if bound == 0 or not keyframes:
        return "0"

    pts = sorted(
        [(max(0.0, float(t)), max(0, min(bound, int(round(x))))) for t, x in keyframes],
        key=lambda p: p[0],
    )
    # Deduplicate timestamps
    dedup: List[Tuple[float, int]] = []
    for t, x in pts:
        if dedup and abs(t - dedup[-1][0]) < 0.04:
            dedup[-1] = (t, x)
        else:
            dedup.append((t, x))

    # Downsample to max 25 points (24 segments) to keep FFmpeg expression compact
    if len(dedup) > 25:
        step = (len(dedup) - 1) / 24.0
        dedup = [dedup[int(round(i * step))] for i in range(25)]

    if len(dedup) == 1:
        return str(dedup[0][1])

    expr = str(dedup[-1][1])
    for i in range(len(dedup) - 2, -1, -1):
        t0, x0 = dedup[i]
        t1, x1 = dedup[i + 1]
        dt = max(0.001, t1 - t0)
        if x0 == x1:
            seg_expr = str(x0)
        else:
            slope = (x1 - x0) / dt
            seg_expr = f"{x0}+{slope:.3f}*(t-{t0:.2f})"
        expr = f"if(lt(t,{t1:.2f}),{seg_expr},{expr})"
    return f"clip({expr},0,{bound})"


def compute_face_track_keyframes(
    video_path: str,
    start: float,
    end: float,
    src_w: int,
    src_h: int,
    crop_w: int,
) -> List[Tuple[float, int]]:
    """Track primary speaker face via OpenCV Haar cascade with scene-cut snapping."""
    max_x = max(0, src_w - crop_w)
    center_x = max_x // 2
    if max_x <= 4:
        return [(0.0, center_x)]

    try:
        import cv2  # type: ignore
    except Exception:
        return [(0.0, center_x)]

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return [(0.0, center_x)]

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        sample_step = max(1, int(round(fps / 4.0)))  # ~4 fps sampling
        cascade_dir = cv2.data.haarcascades
        det = cv2.CascadeClassifier(os.path.join(cascade_dir, "haarcascade_frontalface_default.xml"))
        det_alt = cv2.CascadeClassifier(os.path.join(cascade_dir, "haarcascade_frontalface_alt2.xml"))

        start_frame = int(round(start * fps))
        end_frame = int(round(end * fps))
        cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

        raw_points: List[Tuple[float, int]] = []
        prev_hist = None
        smooth_x = float(center_x)
        initialized = False

        fi = start_frame
        while fi <= end_frame:
            ok, frame = cap.read()
            if not ok:
                break
            if (fi - start_frame) % sample_step == 0:
                t_rel = max(0.0, (fi - start_frame) / fps)
                small_w = min(480, src_w)
                scale = small_w / float(src_w)
                small_h = max(1, int(round(src_h * scale)))
                small = cv2.resize(frame, (small_w, small_h))
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

                # Detect hard scene cuts to snap immediately instead of panning across cuts
                hist = cv2.calcHist([gray], [0], None, [32], [0, 256])
                cv2.normalize(hist, hist)
                is_cut = False
                if prev_hist is not None:
                    corr = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL)
                    if corr < 0.65:
                        is_cut = True
                prev_hist = hist

                faces = det.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(32, 32))
                if len(faces) == 0:
                    faces = det_alt.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(32, 32))

                target_x = smooth_x
                if len(faces) > 0:
                    # Pick largest prominent face
                    fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])
                    face_cx_src = ((fx + fw * 0.5) / scale)
                    target_x = max(0.0, min(float(max_x), face_cx_src - crop_w * 0.5))
                    if not initialized or is_cut:
                        smooth_x = target_x
                        initialized = True
                    else:
                        # Deadzone to stop tiny jitter
                        if abs(target_x - smooth_x) > crop_w * 0.04:
                            smooth_x = smooth_x * 0.72 + target_x * 0.28
                elif is_cut:
                    smooth_x = float(center_x)

                raw_points.append((round(t_rel, 2), int(round(smooth_x))))
            fi += 1

        if not raw_points:
            return [(0.0, center_x)]

        # Simplify nearly-flat consecutive samples
        simplified = [raw_points[0]]
        for t, x in raw_points[1:-1]:
            if abs(x - simplified[-1][1]) >= max(10, int(crop_w * 0.03)):
                simplified.append((t, x))
        if len(raw_points) > 1:
            simplified.append(raw_points[-1])
        return simplified
    finally:
        cap.release()


def render_clip_assets(
    video_path: str,
    clip_cfg: Dict[str, Any],
    words: List[Dict[str, Any]],
    out_dir: str,
    has_nvenc: bool = False,
    cancel_event: Optional[threading.Event] = None,
) -> Dict[str, Any]:
    """Render one vertical 9:16 clip (MP4 + .SRT + Cover PNG) using FFmpeg."""
    os.makedirs(out_dir, exist_ok=True)
    if cancel_event and cancel_event.is_set():
        raise RuntimeError("CANCELLED")

    start = max(0.0, _safe_float(clip_cfg.get("start"), 0.0))
    end = max(start + 1.0, _safe_float(clip_cfg.get("end"), start + 25.0))
    dur = round(end - start, 2)
    framing = str(clip_cfg.get("framing") or "face_track").lower()
    if framing not in ("face_track", "blur_fit"):
        framing = "face_track"
    sub_style = str(clip_cfg.get("subtitle_style") or "karaoke_box").lower()
    sub_pos = str(clip_cfg.get("subtitle_pos") or "bottom_safe").lower()
    show_subs = bool(clip_cfg.get("show_subtitles", True))
    show_hook = bool(clip_cfg.get("show_hook_title", True))
    is_draft = str(clip_cfg.get("quality") or "hd").lower() == "draft"
    out_w, out_h = (720, 1280) if is_draft else (WIDTH, HEIGHT)
    title = str(clip_cfg.get("title") or "").strip()

    out_mp4 = os.path.join(out_dir, "clip.mp4")
    out_srt = os.path.join(out_dir, "clip.srt")
    out_ass = os.path.join(out_dir, "clip.ass")
    out_thumb = os.path.join(out_dir, "clip_thumb.png")
    out_hook = os.path.join(out_dir, "hook_overlay.png")

    chunks = build_caption_chunks(words, start, end)
    with open(out_srt, "w", encoding="utf-8") as f:
        f.write(build_srt_content(chunks))

    has_ass = False
    if show_subs and chunks:
        with open(out_ass, "w", encoding="utf-8") as f:
            f.write(build_ass_subtitles(chunks, style=sub_style, position=sub_pos, res_w=out_w, res_h=out_h))
        has_ass = True

    has_hook = False
    if show_hook and title:
        render_hook_overlay_png(title, out_hook, res_w=out_w, res_h=out_h)
        has_hook = True

    probed = probe_video(video_path)
    src_w, src_h = probed["width"], probed["height"]
    inputs = ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", video_path]
    if has_hook:
        inputs.extend(["-i", out_hook])

    filters: List[str] = []
    if framing == "blur_fit":
        filters.append(
            f"[0:v]setpts=PTS-STARTPTS,split=2[bg][fg];"
            f"[bg]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},gblur=sigma=28,eq=brightness=-0.16:saturation=0.9[bgb];"
            f"[fg]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2[v0]"
        )
    else:
        target_ratio = out_w / float(out_h)
        if src_w / float(src_h) > target_ratio:
            crop_h = src_h - (src_h % 2)
            crop_w = int(round(crop_h * target_ratio))
            crop_w = min(src_w, crop_w - (crop_w % 2))
            kfs = compute_face_track_keyframes(video_path, start, end, src_w, src_h, crop_w)
            x_expr = build_crop_x_expr(kfs, max(0, src_w - crop_w))
            y_off = max(0, (src_h - crop_h) // 2)
            filters.append(
                f"[0:v]setpts=PTS-STARTPTS,crop=w={crop_w}:h={crop_h}:x='{x_expr}':y={y_off},scale={out_w}:{out_h}:flags=lanczos[v0]"
            )
        else:
            filters.append(f"[0:v]setpts=PTS-STARTPTS,scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}[v0]")

    cur_label = "v0"
    if has_hook:
        filters.append(f"[{cur_label}][1:v]overlay=0:0:enable='between(t,0,3.5)'[vh]")
        cur_label = "vh"
    if has_ass:
        esc_ass = _escape_ffmpeg_filter_path(out_ass)
        filters.append(f"[{cur_label}]ass='{esc_ass}'[vout]")
        cur_label = "vout"

    encoder_name = "h264_nvenc" if has_nvenc else "libx264"
    v_args = (
        ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22" if is_draft else "20"]
        if has_nvenc
        else ["-c:v", "libx264", "-preset", "veryfast" if is_draft else "fast", "-crf", "22" if is_draft else "20"]
    )
    def _build_cmd(enc_args: List[str]) -> List[str]:
        return [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            *inputs,
            "-filter_complex", ";".join(filters),
            "-map", f"[{cur_label}]",
            "-map", "0:a?",
            *enc_args,
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            out_mp4,
        ]

    res = subprocess.run(_build_cmd(v_args), capture_output=True, text=True)
    if res.returncode != 0 and has_nvenc:
        encoder_name = "libx264"
        fallback_args = ["-c:v", "libx264", "-preset", "fast", "-crf", "20"]
        res = subprocess.run(_build_cmd(fallback_args), capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg gagal merender klip ({encoder_name}): {res.stderr[:300]}")

    thumb_t = min(1.5, max(0.1, dur * 0.3))
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{thumb_t:.2f}",
            "-i", out_mp4,
            "-frames:v", "1",
            "-q:v", "2",
            out_thumb,
        ],
        capture_output=True,
        text=True,
    )

    size_mb = round(os.path.getsize(out_mp4) / (1024 * 1024), 2) if os.path.exists(out_mp4) else 0.0
    return {
        "video_path": out_mp4,
        "srt_path": out_srt,
        "thumbnail_path": out_thumb,
        "size_mb": size_mb,
        "encoder": encoder_name,
        "duration": dur,
    }
