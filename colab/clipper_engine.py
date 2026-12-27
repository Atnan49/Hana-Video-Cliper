"""Core AI Video Clipper engine for Google Colab L4 GPU (and local tests).

Upgraded clean-room pipeline featuring:
1. YouTube Captions First + Lightweight Audio + Partial Section Downloads + LRU Cache + Cookies
2. Multi-signal Viral Highlight Scoring (YouTube Heatmap, 2-4 kHz Audio FFT, Reactions,
   Linguistic Boundary Guards, Numbered-Segment LLM Ranking & Focus Prompt)
3. OpenCV YuNet ONNX Face Tracking + Auto Dual-Split Podcast 9:16 Framing + NVENC Guardrails

Can be imported directly in tests, or split cleanly into Cell 2 and Cell 3
of Hana_Video_Clipper_Colab.ipynb using the PART 2 marker below.
"""

import array
import ctypes
import glob
import html
import json
import math
import os
import re
import shutil
import site
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

WIDTH = 1080
HEIGHT = 1920
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
MAX_VIDEO_BYTES = 1024 * 1024 * 1024  # 1 GB
CACHE_MAX_BYTES = 4 * 1024 * 1024 * 1024  # 4 GB LRU cap in Colab
CACHE_MAX_AGE_HOURS = 24.0
FAST_PARTIAL_MIN_DURATION_S = 180.0
LEAD_IN = 0.15
TAIL_OUT = 0.35
ROLLING_CAPTION_MIN_OVERLAP = 8
YUNET_MODEL_PATH = "/usr/local/share/hana/face_detection_yunet_2023mar.onnx"

HOOK_TRIGGERS_ID = (
    "ternyata", "rahasia", "jangan", "kenapa", "mengapa", "fakta", "kesalahan",
    "cara", "padahal", "bayangkan", "bayangin", "pernah", "yang bikin", "tips",
    "penting", "jujur", "gagal", "bahaya", "wajib", "gak nyangka", "nggak nyangka",
    "sumpah", "astaga", "gila", "parah", "kocak", "ngakak", "plot twist", "kok bisa",
    "kenapa bisa", "ketahuan", "bocorin", "faktanya", "aslinya", "kenyataannya",
    "berhenti", "mulai sekarang",
)

HOOK_TRIGGERS_EN = (
    "secret", "why", "mistake", "never", "stop doing", "truth", "nobody",
    "actually", "imagine", "how to", "the problem", "here is", "here's why",
    "crazy", "insane", "unbelievable", "shocking", "plot twist", "exposed",
    "regret", "confession", "worst mistake", "turns out", "big lie",
)

STORY_SETUP_PATTERNS = (
    "dulu gua pernah", "dulu gue pernah", "dulu aku pernah", "waktu itu",
    "ceritanya gini", "awal mulanya", "kejadiannya", "suatu hari", "sampai akhirnya",
    "i remember when", "one time i", "back when", "years ago", "picture this",
    "what happened was", "until one day",
)

CONTRAST_TWIST_PATTERNS = (
    "padahal", "ternyata", "kenyataannya", "aslinya", "faktanya", "bukannya",
    "justru", "gilanya", "anehnya", "parahnya", "lucunya", "ironisnya",
    "orang kira", "orang mikir", "turns out", "in reality", "the catch",
    "nobody tells you", "instead of", "ironically", "worst part",
)

PROMO_FILLER_PATTERNS = (
    "jangan lupa like", "jangan lupa subscribe", "jangan lupa komen",
    "jangan lupa follow", "subscribe dulu", "tekan tombol lonceng",
    "link di deskripsi", "link ada di deskripsi", "link di bio",
    "kode promo", "promo code", "sponsored by", "sponsor hari ini",
    "terima kasih sudah menonton", "thanks for watching",
    "welcome back to my channel", "halo guys kembali lagi",
)

WEAK_OPENING_WORDS: Set[str] = {
    "tapi", "tetapi", "karena", "karna", "terus", "trus", "dan", "atau",
    "jadi", "yang", "sehingga", "makanya", "padahal", "sedangkan", "soalnya",
    "and", "but", "so", "because", "which", "that", "or", "then", "however",
    "yet", "nor",
}

TRAILING_HANGING_WORDS: Set[str] = {
    "karena", "karna", "tapi", "tetapi", "jadi", "kalau", "kalo", "nah",
    "misalnya", "misal", "terus", "trus", "lalu", "dan", "atau", "yang",
    "dengan", "untuk", "buat", "dari", "ke", "di", "pada", "bahwa", "supaya",
    "agar", "sehingga", "kayak", "kaya", "seperti", "pas", "waktu", "ketika",
    "saat", "makanya", "padahal", "sedangkan", "sementara", "adalah", "yaitu",
    "yakni", "gini", "begini", "sama", "tentang", "soal", "soalnya", "biar",
    "and", "but", "so", "because", "or", "that", "which", "who", "where",
    "when", "if", "then", "with", "for", "from", "to", "in", "on", "at",
    "of", "the", "a", "an", "like", "about", "into", "while", "although",
    "though", "however", "actually", "basically", "meaning", "whether",
}

STOP_WORDS: Set[str] = {
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "untuk", "dengan", "pada",
    "adalah", "akan", "juga", "atau", "tapi", "karena", "kalau", "kalo", "bisa",
    "ada", "tidak", "nggak", "gak", "ga", "aja", "saja", "buat", "jadi", "kita",
    "kamu", "aku", "gua", "gue", "lu", "lo", "saya", "dia", "mereka", "nya",
    "udah", "sudah", "banget", "nih", "sih", "dong", "kan", "kok", "gitu",
    "the", "and", "for", "that", "this", "with", "you", "your", "are", "was",
    "have", "from", "just", "very", "about", "like", "yeah", "okay", "guys",
    "clip", "klip", "video", "moment", "momen", "cari", "bagian", "part",
}

_REACTION_REGEXES: Tuple[Tuple[re.Pattern, str], ...] = (
    (re.compile(r"\[\s*(?:berteriak|teriak|jerit|scream(?:ing)?|shout(?:ing)?|yell(?:ing)?)\s*\]", re.IGNORECASE), "scream"),
    (re.compile(r"\[\s*(?:tertawa|tawa|ketawa|laugh(?:ter|ing)?|giggle|chuckle)\s*\]", re.IGNORECASE), "laugh"),
    (re.compile(r"\[\s*(?:bersorak|sorak|tepuk\s*tangan|cheer(?:ing)?|applause|clap(?:ping)?)\s*\]", re.IGNORECASE), "cheer"),
    (re.compile(r"\[\s*(?:terkesiap|kaget|gasp(?:ing)?)\s*\]", re.IGNORECASE), "gasp"),
)

_CENSOR_TAG_RE = re.compile(r"\[\s*_+\s*\]")
_SOUND_TAG_RE = re.compile(
    r"\[\s*(?:musik|music|lagu|singing|bernyanyi|nyanyi|tertawa|tawa|ketawa|"
    r"laugh(?:ter|ing)?|giggle|chuckle|berteriak|teriak|jerit|scream(?:ing)?|"
    r"shout(?:ing)?|yell(?:ing)?|bersorak|sorak|tepuk\s*tangan|cheer(?:ing)?|"
    r"applause|clap(?:ping)?|sigh(?:ing|s)?|gasp(?:ing)?|groan(?:ing)?|cough(?:ing)?|"
    r"terkesiap|berdehem|batuk|menghela\s*napas|sound\s*effect|sfx|noise|inaudible|unintelligible)\s*\]",
    re.IGNORECASE,
)
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.;:!?])")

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


def _even(val: float) -> int:
    return max(2, int(round(float(val) / 2.0)) * 2)


def extract_youtube_id(url: str) -> str:
    """Extract canonical 11-char/ID segment from watch, youtu.be, shorts, live, or embed URLs."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urllib.parse.urlparse(raw)
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if host == "youtu.be":
            seg = parsed.path.lstrip("/").split("/", 1)[0]
            return re.sub(r"[^a-zA-Z0-9_-]", "", seg)
        if "youtube.com" in host:
            if parsed.path.startswith("/watch"):
                qs = urllib.parse.parse_qs(parsed.query)
                vid = (qs.get("v") or [""])[0]
                return re.sub(r"[^a-zA-Z0-9_-]", "", vid)
            m = re.search(r"/(?:shorts|embed|live)/([^/?#&]+)", parsed.path)
            if m:
                return re.sub(r"[^a-zA-Z0-9_-]", "", m.group(1))
    except Exception:
        return ""
    return ""


def resolve_cookies_path(output_dir: str = "") -> Optional[str]:
    """Locate cookies.txt uploaded via UI, env var YT_COOKIES_PATH, or /content/cookies.txt."""
    candidates = []
    if output_dir:
        candidates.append(os.path.join(output_dir, "_cookies", "cookies.txt"))
    env_ck = os.environ.get("YT_COOKIES_PATH", "").strip()
    if env_ck:
        candidates.append(env_ck)
    candidates.append("/content/cookies.txt")
    for p in candidates:
        if p and os.path.isfile(p) and os.path.getsize(p) > 0:
            return p
    return None


def prune_cache_dir(
    cache_dir: str,
    max_bytes: int = CACHE_MAX_BYTES,
    max_age_hours: float = CACHE_MAX_AGE_HOURS,
    protect_paths: Optional[Set[str]] = None,
) -> Dict[str, int]:
    """Evict expired and oldest LRU cached files so Colab disk stays bounded."""
    if not cache_dir or not os.path.isdir(cache_dir):
        return {"removed_files": 0, "freed_bytes": 0}
    protected = {os.path.abspath(p) for p in (protect_paths or set()) if p}
    cutoff = time.time() - max(0.0, float(max_age_hours)) * 3600.0
    removed = 0
    freed = 0
    entries: List[Tuple[float, int, str]] = []

    for fn in os.listdir(cache_dir):
        full = os.path.join(cache_dir, fn)
        if not os.path.isfile(full):
            continue
        abs_p = os.path.abspath(full)
        try:
            st = os.stat(full)
        except OSError:
            continue
        if st.st_mtime < cutoff and abs_p not in protected:
            try:
                os.remove(full)
                removed += 1
                freed += st.st_size
            except OSError:
                pass
            continue
        entries.append((st.st_mtime, st.st_size, full))

    entries.sort(key=lambda item: item[0])
    total = sum(sz for _, sz, _ in entries)
    for _, sz, full in entries:
        if total <= max_bytes:
            break
        if os.path.abspath(full) in protected:
            continue
        try:
            os.remove(full)
            removed += 1
            freed += sz
            total -= sz
        except OSError:
            pass
    return {"removed_files": removed, "freed_bytes": freed}


def has_video_stream(path: str) -> bool:
    """Return True if media file contains at least one decodable video stream."""
    if not path or not os.path.isfile(path) or os.path.getsize(path) == 0:
        return False
    if not shutil.which("ffprobe"):
        return True
    try:
        res = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=codec_type", "-of", "csv=p=0", path,
            ],
            capture_output=True, text=True, timeout=15,
        )
        return bool(res.returncode == 0 and "video" in (res.stdout or "").lower())
    except Exception:
        return False


def probe_video(path: str) -> Dict[str, Any]:
    """Read video stream metadata via ffprobe, honoring mobile rotation tags."""
    fallback = {
        "duration": 0.0,
        "width": 1920,
        "height": 1080,
        "fps": 30.0,
        "has_audio": True,
        "has_video": True,
    }
    if not path or not os.path.exists(path) or not shutil.which("ffprobe"):
        return fallback
    cmd = [
        "ffprobe",
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_entries",
        "stream=codec_type,width,height,duration,avg_frame_rate,r_frame_rate:stream_tags=rotate:stream_side_data=rotation",
        path,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if res.returncode != 0 or not res.stdout:
            return {**fallback, "has_video": False}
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

        rotation = 0
        if v_stream:
            tags = v_stream.get("tags") or {}
            if tags.get("rotate") is not None:
                rotation = int(round(_safe_float(tags.get("rotate"), 0.0)))
            if rotation == 0:
                for sd in v_stream.get("side_data_list") or []:
                    if isinstance(sd, dict) and sd.get("rotation") is not None:
                        rotation = int(round(_safe_float(sd.get("rotation"), 0.0)))
                        break
        if abs(rotation) % 180 == 90 and width > 0 and height > 0:
            width, height = height, width

        return {
            "duration": round(max(0.0, dur), 2),
            "width": max(1, width),
            "height": max(1, height),
            "fps": fps if fps > 0 else 30.0,
            "has_audio": has_audio,
            "has_video": v_stream is not None,
        }
    except Exception:
        return {**fallback, "has_video": False}


def _detect_ytdlp_js_runtime() -> List[str]:
    """Return --js-runtimes flags for yt-dlp EJS challenge solving."""
    if shutil.which("deno"):
        return []  # yt-dlp enables deno by default
    node_path = shutil.which("node")
    if node_path:
        return ["--js-runtimes", f"node:{node_path}"]
    return []


def _cleanup_partial_downloads(out_dir: str, prefix: str = "source.") -> None:
    if not os.path.isdir(out_dir):
        return
    for fn in os.listdir(out_dir):
        if fn.startswith(prefix) and (
            fn.endswith(".part")
            or fn.endswith(".ytdl")
            or fn.endswith(".temp")
            or re.search(r"\.f\d+\.", fn)
        ):
            try:
                os.remove(os.path.join(out_dir, fn))
            except Exception:
                pass


def _extract_subtitle_tracks(info: Dict[str, Any]) -> Dict[str, Dict[str, Dict[str, str]]]:
    out: Dict[str, Dict[str, Dict[str, str]]] = {"manual": {}, "auto": {}}
    for bucket, src_key in (("manual", "subtitles"), ("auto", "automatic_captions")):
        raw = info.get(src_key)
        if not isinstance(raw, dict):
            continue
        for lang_code, entries in raw.items():
            if not isinstance(entries, list):
                continue
            fmt_map: Dict[str, str] = {}
            for item in entries:
                if not isinstance(item, dict):
                    continue
                ext = str(item.get("ext") or "").strip().lower()
                u = str(item.get("url") or "").strip()
                if ext in ("json3", "vtt") and u and ext not in fmt_map:
                    fmt_map[ext] = u
            if fmt_map:
                out[bucket][str(lang_code).strip()] = fmt_map
    return out


def probe_youtube_metadata(
    url: str,
    cache_dir: str,
    cookies_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch compact YouTube metadata (title, duration, heatmap, chapters, captions) with caching."""
    vid = extract_youtube_id(url)
    os.makedirs(cache_dir, exist_ok=True)
    sidecar = os.path.join(cache_dir, f"source_{vid}.meta.json") if vid else ""

    if sidecar and os.path.isfile(sidecar):
        try:
            with open(sidecar, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if isinstance(cached, dict) and cached.get("id") == vid and _safe_float(cached.get("duration"), 0.0) > 0:
                os.utime(sidecar, None)
                return cached
        except Exception:
            pass

    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp belum terpasang di runtime Colab. Jalankan ulang Cell 1.")

    js_args = _detect_ytdlp_js_runtime()
    attempts: List[List[str]] = []
    if cookies_path and os.path.isfile(cookies_path):
        attempts.append(["--cookies", cookies_path])
    attempts.append([])  # Fallback without cookies if cookies are expired/rejected

    raw_info = None
    last_err = ""
    for ck_args in attempts:
        cmd = [
            "yt-dlp", "--dump-single-json", "--no-playlist", "--skip-download",
            "--no-warnings", "--force-ipv4", *js_args, *ck_args, url,
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            if res.returncode == 0 and res.stdout.strip():
                raw_info = json.loads(res.stdout)
                break
            last_err = (res.stderr or res.stdout or "").strip()
        except Exception as exc:
            last_err = str(exc)

    if not isinstance(raw_info, dict):
        raise RuntimeError(f"Gagal membaca metadata YouTube: {last_err[:220]}")

    live_status = str(raw_info.get("live_status") or "").strip().lower()
    if raw_info.get("is_live") is True or live_status in ("is_live", "is_upcoming"):
        raise RuntimeError("Video ini masih live / belum mulai. Tunggu siaran selesai sebelum dipotong.")

    heatmap_out = []
    for pt in raw_info.get("heatmap") or []:
        if not isinstance(pt, dict):
            continue
        s = _safe_float(pt.get("start_time"), -1.0)
        e = _safe_float(pt.get("end_time"), -1.0)
        v = _safe_float(pt.get("value"), 0.0)
        if s >= 0 and e > s:
            heatmap_out.append({"start_time": round(s, 2), "end_time": round(e, 2), "value": round(v, 4)})

    chapters_out = []
    for ch in raw_info.get("chapters") or []:
        if not isinstance(ch, dict):
            continue
        s = max(0.0, _safe_float(ch.get("start_time"), 0.0))
        e = _safe_float(ch.get("end_time"), 0.0)
        t = " ".join(str(ch.get("title") or "").split())[:100]
        if t and e > s:
            chapters_out.append({"start": round(s, 2), "end": round(e, 2), "title": t})

    meta = {
        "id": str(raw_info.get("id") or vid or ""),
        "title": str(raw_info.get("title") or "Video Sumber").strip(),
        "channel": str(raw_info.get("uploader") or raw_info.get("channel") or "").strip(),
        "duration": round(_safe_float(raw_info.get("duration"), 0.0), 2),
        "width": int(raw_info.get("width") or 1920),
        "height": int(raw_info.get("height") or 1080),
        "language": str(raw_info.get("language") or "").strip(),
        "heatmap": heatmap_out,
        "chapters": chapters_out[:80],
        "subtitle_tracks": _extract_subtitle_tracks(raw_info),
    }

    if sidecar and meta["id"]:
        try:
            with open(sidecar, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False)
        except Exception:
            pass
    return meta


def _extract_reactions(raw_text: str) -> List[str]:
    if not raw_text or "[" not in raw_text:
        return []
    found: List[str] = []
    for pat, kind in _REACTION_REGEXES:
        for _ in pat.finditer(raw_text):
            found.append(kind)
    return found


def _clean_caption_text(raw: str) -> str:
    txt = html.unescape(str(raw or ""))
    txt = re.sub(r"\{\\[^}]*\}", "", txt)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = _CENSOR_TAG_RE.sub(" ", txt)
    txt = _SOUND_TAG_RE.sub(" ", txt)
    txt = txt.replace("\r", " ").replace("\n", " ").replace("\xa0", " ")
    txt = re.sub(r"(?:^|\s)[\[\]_]+(?=\s|$)", " ", txt)
    txt = " ".join(txt.split())
    txt = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", txt)
    if txt and not any(ch.isalnum() for ch in txt):
        return ""
    return txt


def _trim_rolling_overlap(prev_text: str, curr_text: str) -> str:
    if len(prev_text) >= ROLLING_CAPTION_MIN_OVERLAP and curr_text.startswith(prev_text):
        return curr_text[len(prev_text):].strip()
    pw = prev_text.split()
    cw = curr_text.split()
    for k in range(min(len(pw), len(cw)), 1, -1):
        if pw[-k:] == cw[:k]:
            chars = sum(len(w) for w in cw[:k]) + (k - 1)
            if chars >= ROLLING_CAPTION_MIN_OVERLAP:
                return " ".join(cw[k:]).strip()
    return curr_text


def _parse_json3_captions(raw_text: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    data = json.loads(raw_text)
    events = data.get("events") or []
    segments: List[Dict[str, Any]] = []
    words: List[Dict[str, Any]] = []
    reactions: List[Dict[str, Any]] = []

    for ev in events:
        if not isinstance(ev, dict):
            continue
        segs = ev.get("segs")
        if not isinstance(segs, list):
            continue
        t_start = max(0.0, _safe_float(ev.get("tStartMs"), 0.0) / 1000.0)
        d_dur = max(0.1, _safe_float(ev.get("dDurationMs"), 1500.0) / 1000.0)
        t_end = t_start + d_dur

        raw_joined = "".join(str(s.get("utf8") or "") for s in segs if isinstance(s, dict))
        for rk in _extract_reactions(raw_joined):
            reactions.append({"time": round(t_start, 2), "kind": rk})

        clean_line = _clean_caption_text(raw_joined)
        if not clean_line:
            continue

        dropped_prefix = 0
        if segments:
            orig_wc = len(clean_line.split())
            trimmed = _trim_rolling_overlap(segments[-1]["text"], clean_line)
            if not trimmed:
                continue
            dropped_prefix = max(0, orig_wc - len(trimmed.split()))
            clean_line = trimmed
            if t_start < segments[-1]["end"]:
                segments[-1]["end"] = round(max(segments[-1]["start"] + 0.05, t_start), 3)

        seg_words: List[Dict[str, Any]] = []
        has_offsets = any(isinstance(s, dict) and s.get("tOffsetMs") is not None for s in segs)
        if has_offsets:
            for s in segs:
                if not isinstance(s, dict):
                    continue
                wt = _clean_caption_text(s.get("utf8") or "")
                if not wt:
                    continue
                w_st = t_start + max(0.0, _safe_float(s.get("tOffsetMs"), 0.0) / 1000.0)
                for tok in wt.split():
                    seg_words.append({"word": tok, "start": round(w_st, 3), "end": round(w_st + 0.22, 3)})
            if dropped_prefix > 0 and len(seg_words) > dropped_prefix:
                seg_words = seg_words[dropped_prefix:]
            for i in range(len(seg_words) - 1):
                seg_words[i]["end"] = round(max(seg_words[i]["start"] + 0.06, seg_words[i + 1]["start"]), 3)
        else:
            toks = clean_line.split()
            step = max(0.08, (t_end - t_start) / max(1, len(toks)))
            for i, tok in enumerate(toks):
                ws = t_start + i * step
                seg_words.append({"word": tok, "start": round(ws, 3), "end": round(ws + step, 3)})

        if words and seg_words and words[-1]["end"] > seg_words[0]["start"]:
            words[-1]["end"] = round(max(words[-1]["start"] + 0.04, seg_words[0]["start"]), 3)

        words.extend(seg_words)
        segments.append({
            "start": round(t_start, 3),
            "end": round(max(t_start + 0.1, t_end), 3),
            "text": clean_line,
            "words": seg_words,
        })

    return segments, words, reactions


def _parse_vtt_ts(ts: str) -> float:
    m = re.match(r"(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})", ts.strip())
    if not m:
        return 0.0
    h = int(m.group(1) or 0)
    mi, s, ms = int(m.group(2)), int(m.group(3)), int(m.group(4))
    return h * 3600 + mi * 60 + s + ms / 1000.0


def _parse_vtt_captions(raw_text: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    segments: List[Dict[str, Any]] = []
    words: List[Dict[str, Any]] = []
    reactions: List[Dict[str, Any]] = []
    blocks = re.split(r"\r?\n\r?\n", str(raw_text or ""))

    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        ts_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), -1)
        if ts_idx < 0:
            continue
        left, right = lines[ts_idx].split("-->", 1)
        t_start = _parse_vtt_ts(left)
        t_end = _parse_vtt_ts(right.split()[0] if right.split() else right)
        raw_txt = " ".join(lines[ts_idx + 1:])
        for rk in _extract_reactions(raw_txt):
            reactions.append({"time": round(t_start, 2), "kind": rk})
        clean_line = _clean_caption_text(raw_txt)
        if not clean_line or t_end <= t_start:
            continue
        if segments:
            clean_line = _trim_rolling_overlap(segments[-1]["text"], clean_line)
            if not clean_line:
                continue
        toks = clean_line.split()
        step = max(0.08, (t_end - t_start) / max(1, len(toks)))
        seg_words = [
            {"word": tok, "start": round(t_start + i * step, 3), "end": round(t_start + (i + 1) * step, 3)}
            for i, tok in enumerate(toks)
        ]
        words.extend(seg_words)
        segments.append({"start": round(t_start, 3), "end": round(t_end, 3), "text": clean_line, "words": seg_words})

    return segments, words, reactions


def fetch_youtube_captions(
    meta: Dict[str, Any],
    language: str = "auto",
) -> Optional[Dict[str, Any]]:
    """Fetch and parse native YouTube captions (json3 preferred over vtt) without downloading video."""
    tracks = (meta or {}).get("subtitle_tracks") or {}
    preferred: List[str] = []
    req_lang = str(language or "auto").strip().lower()
    meta_lang = str((meta or {}).get("language") or "").strip().lower()
    for code in (req_lang, meta_lang, "id", "en"):
        if code and code != "auto" and code not in preferred:
            preferred.append(code)

    chosen_url = ""
    chosen_fmt = ""
    chosen_lang = meta_lang or "id"

    for bucket in ("manual", "auto"):
        bmap = tracks.get(bucket) or {}
        if not isinstance(bmap, dict):
            continue
        for pref in preferred:
            for code, fdict in bmap.items():
                cl = code.lower()
                if cl == pref or cl.startswith(pref + "-"):
                    if fdict.get("json3"):
                        chosen_url, chosen_fmt, chosen_lang = fdict["json3"], "json3", pref
                        break
                    if fdict.get("vtt"):
                        chosen_url, chosen_fmt, chosen_lang = fdict["vtt"], "vtt", pref
                        break
            if chosen_url:
                break
        if chosen_url:
            break
        if not chosen_url and bmap:
            code, fdict = next(iter(bmap.items()))
            chosen_lang = code.split("-")[0]
            if fdict.get("json3"):
                chosen_url, chosen_fmt = fdict["json3"], "json3"
            elif fdict.get("vtt"):
                chosen_url, chosen_fmt = fdict["vtt"], "vtt"
            if chosen_url:
                break

    if not chosen_url:
        return None

    try:
        req = urllib.request.Request(chosen_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw_text = resp.read().decode("utf-8", errors="replace")
        if chosen_fmt == "json3":
            segs, words, reactions = _parse_json3_captions(raw_text)
        else:
            segs, words, reactions = _parse_vtt_captions(raw_text)
        if not segs:
            return None
        return {
            "language": chosen_lang,
            "segments": segs,
            "words": words,
            "reactions": reactions,
            "source": "youtube_captions",
        }
    except Exception:
        return None


def download_youtube_audio(
    url: str,
    video_id: str,
    cache_dir: str,
    cookies_path: Optional[str] = None,
    on_progress: Optional[Callable[[float, str], None]] = None,
) -> str:
    """Download lightweight audio stream (<=70 kbps preferred) for local scoring / Whisper, with cache."""
    os.makedirs(cache_dir, exist_ok=True)
    if video_id:
        for ext in (".m4a", ".webm", ".opus", ".ogg", ".mp3", ".mp4"):
            cand = os.path.join(cache_dir, f"source_{video_id}_audio{ext}")
            if os.path.isfile(cand) and os.path.getsize(cand) > 0:
                os.utime(cand, None)
                return cand

    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp belum terpasang di runtime Colab.")

    js_args = _detect_ytdlp_js_runtime()
    out_tpl = os.path.join(cache_dir, f"source_{video_id or 'tmp'}_audio.%(ext)s")
    attempts: List[List[str]] = []
    ck = ["--cookies", cookies_path] if (cookies_path and os.path.isfile(cookies_path)) else []
    attempts.append([*ck, "-f", "bestaudio[abr<=70]/worstaudio/bestaudio"])
    attempts.append([*ck, "--extractor-args", "youtube:player_client=android,tv_simply", "-f", "bestaudio[ext=m4a]/bestaudio/best"])
    if ck:
        attempts.append(["-f", "bestaudio[ext=m4a]/bestaudio/best"])

    pct_re = re.compile(r"\[download\]\s+([0-9]+(?:\.[0-9]+)?)%")
    last_err = ""
    for i, extra in enumerate(attempts, start=1):
        if i > 1:
            _cleanup_partial_downloads(cache_dir, prefix=f"source_{video_id or 'tmp'}_audio.")
        cmd = [
            "yt-dlp", "--no-playlist", "--newline", "--no-warnings", "--force-ipv4",
            "--retries", "4", "--fragment-retries", "4", *js_args, *extra, "-o", out_tpl, url,
        ]
        if on_progress:
            on_progress(12.0, f"Mengunduh audio ringan{'' if i == 1 else f' (retry {i})'}...")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        lines: List[str] = []
        assert proc.stdout is not None
        for ln in proc.stdout:
            s = ln.strip()
            if s:
                lines.append(s)
                if len(lines) > 10:
                    lines.pop(0)
            m = pct_re.search(s)
            if m and on_progress:
                p = max(0.0, min(100.0, float(m.group(1))))
                on_progress(12.0 + p * 0.14, f"Mengunduh audio ({p:.0f}%)...")
        if proc.wait() == 0:
            for ext in (".m4a", ".webm", ".opus", ".ogg", ".mp3", ".mp4"):
                cand = os.path.join(cache_dir, f"source_{video_id or 'tmp'}_audio{ext}")
                if os.path.isfile(cand) and os.path.getsize(cand) > 0:
                    return cand
        last_err = " | ".join(lines[-2:])

    raise RuntimeError(f"Gagal mengunduh audio ringan: {last_err[:200]}")


def merge_clip_ranges(
    ranges: Sequence[Tuple[float, float]],
    duration: float = 0.0,
    padding: float = 6.0,
    merge_gap: float = 10.0,
) -> List[Tuple[float, float]]:
    """Pad [start, end] clip ranges and merge close spans to minimize partial downloads."""
    padded: List[Tuple[float, float]] = []
    for rs, re_ts in ranges:
        s = max(0.0, float(rs) - padding)
        e = float(re_ts) + padding
        if duration > 0:
            e = min(float(duration), e)
        if e > s + 0.5:
            padded.append((round(s, 2), round(e, 2)))
    padded.sort(key=lambda r: r[0])

    merged: List[Tuple[float, float]] = []
    for s, e in padded:
        if merged and s <= merged[-1][1] + merge_gap:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def _read_pcm_envelope(media_path: str, start_s: float, dur_s: float, rate: int = 500):
    import numpy as np  # type: ignore

    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if start_s > 0:
        cmd.extend(["-ss", f"{start_s:.3f}"])
    cmd.extend(["-t", f"{max(1.0, dur_s):.3f}", "-i", media_path, "-vn", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"])
    res = subprocess.run(cmd, capture_output=True, timeout=20)
    if res.returncode != 0 or len(res.stdout) < 400:
        return None
    arr = np.frombuffer(res.stdout, dtype=np.float32)
    env = np.abs(arr)
    win = max(1, rate // 40)
    kernel = np.ones(win, dtype=np.float32) / float(win)
    return np.convolve(env, kernel, mode="same")


def sync_section_offset(
    section_path: str,
    reference_audio_path: Optional[str],
    expected_start: float,
    search_before: float = 12.0,
    search_after: float = 8.0,
) -> float:
    """Align partial section t=0 to exact timestamp in full reference audio via FFT correlation."""
    fallback = max(0.0, float(expected_start))
    if not reference_audio_path or not os.path.isfile(reference_audio_path) or not os.path.isfile(section_path):
        return fallback
    try:
        import numpy as np  # type: ignore

        rate = 500
        probe_len = 12.0
        sec_env = _read_pcm_envelope(section_path, 0.0, probe_len, rate=rate)
        if sec_env is None or len(sec_env) < rate * 2 or float(np.std(sec_env)) < 1e-4:
            return fallback

        win_start = max(0.0, expected_start - search_before)
        win_dur = (expected_start + probe_len + search_after) - win_start
        ref_env = _read_pcm_envelope(reference_audio_path, win_start, win_dur, rate=rate)
        if ref_env is None or len(ref_env) <= len(sec_env):
            return fallback

        a = sec_env - float(np.mean(sec_env))
        a_norm = float(np.linalg.norm(a))
        if a_norm < 1e-6:
            return fallback
        b = ref_env - float(np.mean(ref_env))
        n_fft = 1 << (len(a) + len(b) - 1).bit_length()
        corr = np.fft.irfft(np.fft.rfft(b, n_fft) * np.conj(np.fft.rfft(a, n_fft)), n_fft)
        valid = corr[: len(b) - len(a) + 1]
        b_sq = b * b
        csum = np.concatenate(([0.0], np.cumsum(b_sq, dtype=np.float64)))
        win_energy = np.maximum(1e-8, csum[len(a):] - csum[: len(b) - len(a) + 1])
        scores = valid / (a_norm * np.sqrt(win_energy))
        best_idx = int(np.argmax(scores))
        if float(scores[best_idx]) < 0.45:
            return fallback
        return max(0.0, round(win_start + best_idx / float(rate), 3))
    except Exception:
        return fallback


def download_clip_sections(
    url: str,
    ranges: Sequence[Tuple[float, float]],
    cache_dir: str,
    duration: float = 0.0,
    reference_audio_path: Optional[str] = None,
    cookies_path: Optional[str] = None,
    on_progress: Optional[Callable[[float, str], None]] = None,
    max_height: int = 1080,
) -> List[Dict[str, Any]]:
    """Download only the needed timestamp spans at up to 1080p or 4K (2160p) MP4."""
    os.makedirs(cache_dir, exist_ok=True)
    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp belum terpasang.")

    merged = merge_clip_ranges(ranges, duration=duration, padding=6.0, merge_gap=10.0)
    if not merged:
        return []

    target_h = 2160 if int(max_height or 1080) >= 2160 else 1080
    res_tag = "_4k" if target_h >= 2160 else ""
    fmt_main = f"bv*[height<={target_h}][height>=720]+ba/bv*[height<={target_h}]+ba/b[height<={target_h}][vcodec!=none]/best[vcodec!=none]"
    sort_arg = f"res:{target_h},fps,codec:h264:vp9:av1,br"

    vid = extract_youtube_id(url) or "clip"
    js_args = _detect_ytdlp_js_runtime()
    ck = ["--cookies", cookies_path] if (cookies_path and os.path.isfile(cookies_path)) else []
    results: List[Dict[str, Any]] = []

    for idx, (s, e) in enumerate(merged, start=1):
        sec_path = os.path.join(cache_dir, f"sec_{vid}_{int(s)}_{int(e)}{res_tag}.mp4")
        if os.path.isfile(sec_path) and (os.path.getsize(sec_path) <= 10000 or not has_video_stream(sec_path)):
            try:
                os.remove(sec_path)
            except Exception:
                pass
        if not (os.path.isfile(sec_path) and os.path.getsize(sec_path) > 10000):
            if on_progress:
                q_lbl = "4K" if target_h >= 2160 else "HD"
                on_progress(56.0 + (idx - 1) * (10.0 / len(merged)), f"Mengunduh potongan {q_lbl} {idx}/{len(merged)} ({int(s)}d–{int(e)}d)...")
            attempts = [
                [*ck, "-f", fmt_main],
                [*ck, "--extractor-args", "youtube:player_client=android,tv_simply", "-f", fmt_main],
                ["-f", f"b[height<={target_h}][vcodec!=none]/b[height<=720][vcodec!=none]/best[vcodec!=none]"],
            ]
            ok = False
            last_err = ""
            for extra in attempts:
                _cleanup_partial_downloads(cache_dir, prefix=f"sec_{vid}_{int(s)}_{int(e)}{res_tag}.")
                cmd = [
                    "yt-dlp", "--no-playlist", "--no-warnings", "--force-ipv4",
                    "--retries", "3", "--fragment-retries", "3",
                    "--download-sections", f"*{s:.2f}-{e:.2f}",
                    "-S", sort_arg,
                    "--merge-output-format", "mp4",
                    *js_args, *extra, "-o", sec_path, url,
                ]
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=300 if target_h >= 2160 else 240)
                if res.returncode == 0 and os.path.isfile(sec_path) and os.path.getsize(sec_path) > 10000:
                    if has_video_stream(sec_path):
                        ok = True
                        break
                    try:
                        os.remove(sec_path)
                    except Exception:
                        pass
                    last_err = "Potongan hasil unduhan tidak memiliki stream video (audio-only)."
                else:
                    last_err = (res.stderr or res.stdout or "").strip()
            if not ok:
                raise RuntimeError(f"Gagal mengunduh potongan {int(s)}d-{int(e)}d: {last_err[:180]}")

        aligned_start = sync_section_offset(sec_path, reference_audio_path, s)
        probed = probe_video(sec_path)
        sec_dur = probed["duration"] or max(1.0, e - s)
        results.append({
            "start": round(aligned_start, 2),
            "cover_start": round(min(aligned_start, s), 2),
            "end": round(aligned_start + sec_dur, 2),
            "path": sec_path,
            "max_height": target_h,
        })
    return results


def download_video_url(
    url: str,
    out_dir: str,
    cookies_path: Optional[str] = None,
    cache_dir: str = "",
    on_progress: Optional[Callable[[float, str], None]] = None,
    max_height: int = 1080,
) -> Dict[str, Any]:
    """Download full video (up to 1080p or 4K 2160p MP4) with caching, JS runtime, cookies fallback & retries."""
    clean_url = str(url or "").strip()
    if not re.match(r"^https?://", clean_url, re.IGNORECASE):
        raise RuntimeError("Link video tidak valid. Gunakan URL yang diawali https:// atau http://.")

    target_h = 2160 if int(max_height or 1080) >= 2160 else 1080
    res_tag = "_4k" if target_h >= 2160 else ""
    fmt_main = f"bv*[height<={target_h}][height>=720]+ba/bv*[height<={target_h}]+ba/b[height<={target_h}][vcodec!=none]/best[vcodec!=none]"
    sort_arg = f"res:{target_h},fps,codec:h264:vp9:av1,br"

    target_dir = cache_dir or out_dir
    os.makedirs(target_dir, exist_ok=True)
    vid = extract_youtube_id(clean_url)

    # Reuse cached full MP4 if already downloaded and contains a valid video stream
    if vid:
        cached_mp4 = os.path.join(target_dir, f"source_{vid}{res_tag}.mp4")
        if os.path.isfile(cached_mp4):
            if os.path.getsize(cached_mp4) > 20000 and has_video_stream(cached_mp4):
                os.utime(cached_mp4, None)
                title = "Video Sumber"
                meta_p = os.path.join(target_dir, f"source_{vid}.meta.json")
                if os.path.isfile(meta_p):
                    try:
                        with open(meta_p, "r", encoding="utf-8") as mf:
                            title = str(json.load(mf).get("title") or title)
                    except Exception:
                        pass
                probed = probe_video(cached_mp4)
                return {"path": cached_mp4, "title": title, **probed}
            try:
                os.remove(cached_mp4)
            except Exception:
                pass

    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp belum terpasang di runtime Colab. Jalankan ulang Cell 1.")

    prefix = f"source_{vid}{res_tag}" if vid else f"source{res_tag}"
    out_tpl = os.path.join(target_dir, f"{prefix}.%(ext)s")
    js_args = _detect_ytdlp_js_runtime()
    active_ck = cookies_path or resolve_cookies_path()
    cookie_args = ["--cookies", active_ck] if (active_ck and os.path.isfile(active_ck)) else []

    base_cmd = [
        "yt-dlp", "--no-playlist", "--newline", "--no-warnings", "--force-ipv4",
        "--retries", "4", "--fragment-retries", "4",
        "-S", sort_arg,
        "--merge-output-format", "mp4", "--write-info-json", *js_args,
    ]

    is_youtube = bool(re.search(r"(youtube\.com|youtu\.be)", clean_url, re.IGNORECASE))
    if is_youtube:
        attempts: List[Tuple[str, List[str]]] = [
            ("default", [*cookie_args, "-f", fmt_main]),
            ("android,tv_simply", [*cookie_args, "--extractor-args", "youtube:player_client=android,tv_simply", "-f", fmt_main]),
            ("single-stream", ["--extractor-args", "youtube:player_client=default,-web_embedded", "-f", f"b[height<={target_h}][vcodec!=none]/b[height<=720][vcodec!=none]/best[vcodec!=none]"]),
        ]
    else:
        attempts = [("default", [*cookie_args, "-f", fmt_main])]

    if on_progress:
        on_progress(5.0, "Mengunduh video dari link sumber...")

    pct_re = re.compile(r"\[download\]\s+([0-9]+(?:\.[0-9]+)?)%")
    last_lines: List[str] = []
    ret = 1
    total_attempts = len(attempts)

    for attempt_idx, (_label, extra_args) in enumerate(attempts, start=1):
        if attempt_idx > 1:
            _cleanup_partial_downloads(target_dir, prefix=f"{prefix}.")
            if on_progress:
                on_progress(5.0, f"Mencoba ulang unduhan (mode kompatibilitas {attempt_idx}/{total_attempts})...")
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
                "Coba unggah cookies.txt di modal Koneksi Google Colab atau upload MP4 lewat tab Unggah File Video. "
                f"({detail[:220]})"
            )
        raise RuntimeError(f"Gagal mengunduh video dari link tersebut. Pastikan link publik dan bisa diakses. ({detail[:220]})")

    video_path = ""
    info_title = ""
    info_dur = 0.0
    for fn in os.listdir(target_dir):
        full = os.path.join(target_dir, fn)
        ext = os.path.splitext(fn)[1].lower()
        if fn == f"{prefix}.info.json":
            try:
                with open(full, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                info_title = str(meta.get("title") or "").strip()
                info_dur = _safe_float(meta.get("duration"), 0.0)
            except Exception:
                pass
        elif fn.startswith(f"{prefix}.") and ext in VIDEO_EXTS:
            if not video_path or ext == ".mp4":
                video_path = full

    if not video_path or not os.path.exists(video_path):
        raise RuntimeError("File video hasil unduhan tidak ditemukan.")
    if not has_video_stream(video_path):
        try:
            os.remove(video_path)
        except Exception:
            pass
        raise RuntimeError("File hasil unduhan tidak memiliki stream video (mungkin terunduh audio-only).")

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
    """Extract 16 kHz mono 16-bit PCM WAV audio for Whisper and fallback RMS energy analysis."""
    os.makedirs(os.path.dirname(wav_path) or ".", exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", video_path, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav_path,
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
            values: List[float] = []
            while True:
                raw = wf.readframes(framerate)
                if not raw:
                    break
                samples = array.array("h")
                samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
                sl = samples[::n_channels] if n_channels > 1 else samples
                if not sl:
                    values.append(0.0)
                    continue
                rms = math.sqrt(sum(float(s) * float(s) for s in sl) / len(sl))
                values.append(rms)
            if not values:
                return []
            peak = max(values) or 1.0
            return [round(min(1.0, v / peak), 4) for v in values]
    except Exception:
        return []


def compute_audio_signals(media_path: str, duration: float) -> Dict[str, List[float]]:
    """Stream 8 kHz mono PCM via FFmpeg + NumPy into 3 excitement curves (<5 MB RAM)."""
    n_secs = max(1, int(math.ceil(max(1.0, duration))))
    zeros = [0.0] * n_secs
    if not media_path or not os.path.isfile(media_path) or duration > 14400.0:
        return {"loudness_jump": zeros, "excite_2_4k": list(zeros), "contrast_burst": list(zeros)}

    try:
        import numpy as np  # type: ignore

        sr = 8000
        chunk_bytes = sr * 4
        freqs = np.fft.rfftfreq(sr, d=1.0 / sr)
        band_mask = (freqs >= 2000.0) & (freqs <= 4000.0)
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", media_path, "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        rms_vals: List[float] = []
        band_vals: List[float] = []
        deadline = time.monotonic() + min(90.0, max(15.0, duration * 0.02))
        assert proc.stdout is not None
        while len(rms_vals) < n_secs + 4 and time.monotonic() <= deadline:
            raw = proc.stdout.read(chunk_bytes)
            if not raw or len(raw) < 400:
                break
            trimmed = raw[: len(raw) - (len(raw) % 4)]
            arr = np.frombuffer(trimmed, dtype=np.float32)
            rms_vals.append(float(np.sqrt(np.mean(arr * arr))))
            if len(arr) >= 512 and bool(np.any(band_mask)):
                pad = arr if len(arr) == sr else np.pad(arr, (0, max(0, sr - len(arr))))[:sr]
                spec = np.abs(np.fft.rfft(pad))
                band_vals.append(float(np.mean(spec[band_mask])))
            else:
                band_vals.append(0.0)
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            pass

        if not rms_vals:
            raise RuntimeError("empty pcm")

        r_arr = np.array(rms_vals, dtype=np.float32)
        b_arr = np.array(band_vals, dtype=np.float32)
        n = len(r_arr)

        # Rolling 11-second baseline to spot real vocal surges rather than steady loud music
        jump = np.zeros(n, dtype=np.float32)
        contrast = np.zeros(n, dtype=np.float32)
        for i in range(n):
            lo, hi = max(0, i - 5), min(n, i + 6)
            med = float(np.median(r_arr[lo:hi]))
            jump[i] = max(0.0, float(r_arr[i]) - med)
            if i >= 2:
                prev_min = float(np.min(r_arr[max(0, i - 3):i]))
                contrast[i] = max(0.0, float(r_arr[i]) - prev_min)

        def _norm(a):
            p = float(np.percentile(a, 98)) if len(a) else 0.0
            if p <= 1e-6:
                return [0.0] * len(a)
            return [round(float(min(1.0, max(0.0, x / p))), 4) for x in a]

        return {
            "loudness_jump": _norm(jump),
            "excite_2_4k": _norm(b_arr),
            "contrast_burst": _norm(contrast),
        }
    except Exception:
        rms_curve = compute_audio_energy(media_path) if media_path.lower().endswith(".wav") else zeros
        return {"loudness_jump": rms_curve, "excite_2_4k": list(rms_curve), "contrast_burst": list(rms_curve)}


def compute_heatmap_curve(heatmap: Optional[Sequence[Dict[str, Any]]], duration: float) -> List[float]:
    """Convert YouTube 'Most Replayed' buckets into a normalized per-second curve [0..1]."""
    n_secs = max(1, int(math.ceil(max(1.0, duration))))
    curve = [0.0] * n_secs
    if not heatmap:
        return curve
    peak = max(_safe_float(pt.get("value"), 0.0) for pt in heatmap) or 1.0
    for pt in heatmap:
        s = max(0, int(math.floor(_safe_float(pt.get("start_time"), 0.0))))
        e = min(n_secs, int(math.ceil(_safe_float(pt.get("end_time"), s + 1.0))))
        val = max(0.0, min(1.0, _safe_float(pt.get("value"), 0.0) / peak))
        for sec in range(s, e):
            curve[sec] = max(curve[sec], round(val, 4))
    return curve


def _ensure_cuda_libs() -> bool:
    """Register nvidia-cublas-cu12 / nvidia-cudnn-cu12 libs for ctranslate2 dlopen()."""
    candidates: List[str] = []
    seen: Set[str] = set()

    def _add(path: str) -> None:
        norm = os.path.normpath(path) if path else ""
        if norm and norm not in seen and os.path.isdir(norm):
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
        if sp and os.path.isdir(sp):
            for lib_dir in glob.glob(os.path.join(sp, "nvidia", "*", "lib")):
                _add(lib_dir)

    for sys_dir in ("/usr/local/cuda-12/lib64", "/usr/local/cuda-12.2/lib64", "/usr/local/cuda-12.4/lib64", "/usr/local/cuda-12.6/lib64", "/usr/local/cuda/lib64"):
        _add(sys_dir)

    if candidates:
        merged = [p for p in os.environ.get("LD_LIBRARY_PATH", "").split(":") if p]
        for d in candidates:
            if d not in merged:
                merged.append(d)
        os.environ["LD_LIBRARY_PATH"] = ":".join(merged)
        ld_conf_dir = "/etc/ld.so.conf.d"
        if os.path.isdir(ld_conf_dir) and os.access(ld_conf_dir, os.W_OK):
            try:
                with open(os.path.join(ld_conf_dir, "hana_cuda.conf"), "w", encoding="utf-8") as cf:
                    cf.write("\n".join(candidates) + "\n")
                subprocess.run(["ldconfig"], capture_output=True, timeout=10)
            except Exception:
                pass

    rtld_global = getattr(ctypes, "RTLD_GLOBAL", 0)
    for lib_name in ("libcublasLt.so.12", "libcublas.so.12", "libcudnn.so.9", "libcudnn_ops.so.9", "libcudnn_cnn.so.9"):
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
        resolved_dev = "cuda" if (has_cuda and _ensure_cuda_libs()) else "cpu"

    key = (model_size, resolved_dev)
    if key not in _WHISPER_CACHE:
        from faster_whisper import WhisperModel  # type: ignore

        if resolved_dev == "cpu":
            _WHISPER_CACHE[key] = WhisperModel(model_size, device="cpu", compute_type="int8", cpu_threads=min(12, os.cpu_count() or 4))
        else:
            _WHISPER_CACHE[key] = WhisperModel(model_size, device="cuda", compute_type="float16")
    return _WHISPER_CACHE[key]


def _load_wav_as_float32(wav_path: str):
    """Load 16 kHz PCM16 WAV into mono float32 numpy array to bypass PyAV av.open()."""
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
    """Transcribe audio with word timestamps using faster-whisper with PyAV bypass & CPU fallback."""
    lang_arg = None if str(language or "auto").lower() in ("", "auto") else str(language).lower()
    if not wav_path or not os.path.exists(wav_path):
        return {"language": lang_arg or "id", "segments": [], "words": [], "reactions": [], "source": "none"}

    audio_input = _load_wav_as_float32(wav_path)
    if not isinstance(audio_input, str) and len(audio_input) == 0:
        return {"language": lang_arg or "id", "segments": [], "words": [], "reactions": [], "source": "none"}

    def _run_transcribe(target_model: Any, vad_flag: bool) -> Dict[str, Any]:
        seg_iter, info = target_model.transcribe(
            audio_input, language=lang_arg, vad_filter=vad_flag, word_timestamps=True, beam_size=4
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
                ws = round(max(0.0, _safe_float(w.start, 0.0)), 3)
                we = round(max(ws + 0.06, _safe_float(w.end, ws + 0.15)), 3)
                item = {"word": tok, "start": ws, "end": we}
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
            "reactions": [],
            "source": "whisper",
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


def _first_word(text: str) -> str:
    m = re.search(r"[a-zA-Z]+", str(text or "").lower())
    return m.group(0) if m else ""


def _last_word(text: str) -> str:
    words = re.findall(r"[a-zA-Z]+", str(text or "").lower())
    return words[-1] if words else ""


def refine_clip_boundaries(
    segments: Sequence[Dict[str, Any]],
    start_idx: int,
    end_idx: int,
    min_dur: float,
    max_dur: float,
    total_dur: float,
) -> Tuple[int, int, float, float]:
    """Avoid weak opening connectors, hanging tail words, or unanswered questions."""
    n = len(segments)
    if n == 0:
        return 0, 0, 0.0, min(total_dur, max_dur)
    s_i = max(0, min(n - 1, int(start_idx)))
    e_i = max(s_i, min(n - 1, int(end_idx)))

    # Skip weak opening continuation word ("tapi", "karena", "terus", "and", "but") when safe
    while s_i < e_i and _first_word(segments[s_i].get("text", "")) in WEAK_OPENING_WORDS:
        cand_dur = _safe_float(segments[e_i]["end"]) - _safe_float(segments[s_i + 1]["start"])
        if cand_dur >= max(8.0, min_dur * 0.72):
            s_i += 1
        else:
            break

    # Extend past hanging ending connector or unanswered question within +8s soft grace
    soft_max = max_dur + 8.0
    for _ in range(3):
        if e_i >= n - 1:
            break
        cur_txt = str(segments[e_i].get("text") or "").strip()
        cur_dur = _safe_float(segments[e_i]["end"]) - _safe_float(segments[s_i]["start"])
        tail_w = _last_word(cur_txt)
        hangs = (tail_w in TRAILING_HANGING_WORDS) or (cur_txt.endswith("?") and len(cur_txt.split()) <= 10)
        if not hangs and cur_txt.endswith((".", "!", "?")):
            break
        if hangs:
            next_dur = _safe_float(segments[e_i + 1]["end"]) - _safe_float(segments[s_i]["start"])
            if next_dur <= soft_max:
                e_i += 1
                continue
        if cur_dur < min_dur:
            next_dur = _safe_float(segments[e_i + 1]["end"]) - _safe_float(segments[s_i]["start"])
            if next_dur <= soft_max:
                e_i += 1
                continue
        break

    start_ts = max(0.0, _safe_float(segments[s_i]["start"], 0.0) - LEAD_IN)
    end_ts = min(total_dur, _safe_float(segments[e_i]["end"], start_ts + min_dur) + TAIL_OUT)
    if end_ts <= start_ts + 2.0:
        end_ts = min(total_dur, start_ts + max(3.0, min_dur))
    return s_i, e_i, round(start_ts, 2), round(end_ts, 2)


def _extract_focus_terms(focus_prompt: str) -> List[str]:
    tokens = re.findall(r"[a-zA-Z0-9]{3,}", str(focus_prompt or "").lower())
    return [t for t in tokens if t not in STOP_WORDS][:10]


def _clean_title_from_text(text: str, fallback_idx: int) -> str:
    cleaned = re.sub(r"[^\w\s?!'-]+", " ", str(text or "")).strip()
    words = [w for w in cleaned.split() if w]
    if not words:
        return f"Momen Menarik #{fallback_idx}"
    short = " ".join(words[:7]).rstrip(".,;:")
    return short[:1].upper() + short[1:]


def _extract_hashtags(text: str, language: str = "id") -> List[str]:
    freq: Dict[str, int] = {}
    for w in re.findall(r"[a-zA-Z]{4,}", str(text or "").lower()):
        if w not in STOP_WORDS:
            freq[w] = freq.get(w, 0) + 1
    tags = [f"#{k}" for k, _ in sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:2]]
    for d in (["#fyp", "#shorts", "#podcast"] if str(language).startswith("id") else ["#fyp", "#shorts", "#viral"]):
        if d not in tags and len(tags) < 4:
            tags.append(d)
    return tags[:4]


def _window_overlap_ratio(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    inter = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    if inter <= 0:
        return 0.0
    return inter / max(0.1, min(a_end - a_start, b_end - b_start))


def _curve_peak_avg(curve: Sequence[float], start: float, end: float) -> Tuple[float, float]:
    if not curve:
        return 0.0, 0.0
    i0 = max(0, int(math.floor(start)))
    i1 = min(len(curve), max(i0 + 1, int(math.ceil(end))))
    sl = curve[i0:i1]
    if not sl:
        return 0.0, 0.0
    return max(sl), sum(sl) / len(sl)


def _find_clips_with_gemini(
    segments: Sequence[Dict[str, Any]],
    duration: float,
    clip_count: int,
    min_dur: float,
    max_dur: float,
    api_key: str,
    language: str,
    heatmap_curve: Sequence[float],
    audio_signals: Dict[str, List[float]],
    chapters: Sequence[Dict[str, Any]],
    reactions: Sequence[Dict[str, Any]],
    focus_prompt: str,
) -> List[Dict[str, Any]]:
    if not segments:
        return []

    chapter_by_idx: Dict[int, str] = {}
    for ch in chapters or []:
        cs = _safe_float(ch.get("start"), 0.0)
        idx = next((i for i, s in enumerate(segments) if _safe_float(s.get("start"), 0.0) >= cs), -1)
        if idx >= 0 and idx not in chapter_by_idx:
            chapter_by_idx[idx] = str(ch.get("title") or "")

    lines: List[str] = []
    surge_c = audio_signals.get("loudness_jump") or []
    excite_c = audio_signals.get("excite_2_4k") or []
    for i, s in enumerate(segments[:320]):
        if i in chapter_by_idx:
            lines.append(f"--- [CHAPTER: {chapter_by_idx[i]}] ---")
        st = _safe_float(s.get("start"), 0.0)
        en = _safe_float(s.get("end"), st + 1.0)
        cues: List[str] = []
        hm_pk, _ = _curve_peak_avg(heatmap_curve, st, en)
        if hm_pk >= 0.68:
            cues.append("[REPLAY PEAK]")
        sg_pk, _ = _curve_peak_avg(surge_c, st, en)
        ex_pk, _ = _curve_peak_avg(excite_c, st, en)
        if sg_pk >= 0.72 or ex_pk >= 0.75:
            cues.append("[AUDIO SURGE]")
        for r in reactions or []:
            rt = _safe_float(r.get("time"), -1.0)
            if st - 0.5 <= rt <= en + 0.5:
                cues.append(f"[{str(r.get('kind', 'react')).upper()}]")
                break
        cue_str = (" " + " ".join(cues)) if cues else ""
        lines.append(f"[{i}] {int(st // 60):02d}:{int(st % 60):02d}{cue_str} {str(s.get('text', '')).strip()}")

    focus_rule = (
        f"\n- PRIORITAS FOKUS PENGGUNA: \"{focus_prompt.strip()}\". Utamakan segmen yang paling relevan dengan permintaan ini."
        if focus_prompt.strip()
        else ""
    )
    prompt = (
        f"Kamu adalah Head Editor video pendek viral (TikTok/Reels/Shorts). "
        f"Setiap baris diawali NOMOR SEGMEN dalam tanda kurung siku `[i]`. Jawab HANYA dengan nomor segmen `first` dan `last` "
        f"(JANGAN mengarang timestamp!).\n"
        f"Pilih tepat {clip_count} klip terbaik yang TIDAK saling tumpang tindih, durasi masing-masing {min_dur:.0f}–{max_dur:.0f} detik.\n"
        f"Aturan:\n"
        f"- Tolak keras intro/sapaan awal (00:00–00:45), sponsor, kode promo, dan ajakan like/subscribe.\n"
        f"- Mulai tepat pada hook kuat/konflik/twist/reaksi lucu, dan akhiri sesudah punchline/jawaban tuntas.\n"
        f"- Judul (maks 7 kata), hook_line, dan reason wajib dalam Bahasa Indonesia natural.\n"
        f"- suggested_framing: pilih 'dual_split' untuk obrolan/podcast 2 orang, 'face_track' untuk 1 orang, 'blur_fit' untuk screen recording, atau 'auto'.{focus_rule}\n"
        f"Balas JSON array saja.\n\nTRANSKRIP:\n" + "\n".join(lines)[:32000]
    )

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.35,
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "first": {"type": "INTEGER"},
                        "last": {"type": "INTEGER"},
                        "title": {"type": "STRING"},
                        "hook_line": {"type": "STRING"},
                        "reason": {"type": "STRING"},
                        "viral_score": {"type": "INTEGER"},
                        "suggested_framing": {"type": "STRING"},
                        "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
                    },
                    "required": ["first", "last", "title", "hook_line", "reason", "viral_score"],
                },
            },
        },
    }

    payload_bytes = json.dumps(body).encode("utf-8")
    for model_name in ("gemini-2.5-flash", "gemini-2.0-flash"):
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(endpoint, data=payload_bytes, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=35) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            text_out = raw.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            parsed = json.loads(text_out)
            if not isinstance(parsed, list):
                continue
            clips: List[Dict[str, Any]] = []
            for idx, item in enumerate(parsed):
                fi = int(item.get("first", 0))
                li = int(item.get("last", fi))
                if fi < 0 or li < fi or fi >= len(segments):
                    continue
                _, _, st, en = refine_clip_boundaries(segments, fi, min(len(segments) - 1, li), min_dur, max_dur, duration)
                if any(_window_overlap_ratio(st, en, c["start"], c["end"]) >= 0.20 for c in clips):
                    continue
                framing = str(item.get("suggested_framing") or "auto").strip().lower()
                if framing not in ("auto", "face_track", "dual_split", "blur_fit"):
                    framing = "auto"
                tags = [t if str(t).startswith("#") else f"#{t}" for t in (item.get("hashtags") or [])[:4]]
                clips.append({
                    "start": st,
                    "end": en,
                    "title": str(item.get("title") or f"Klip Viral #{idx + 1}").strip()[:72],
                    "hook_line": str(item.get("hook_line") or item.get("title") or "").strip()[:130],
                    "reason": str(item.get("reason") or "Terpilih sebagai momen hook & payoff terkuat oleh Gemini AI.").strip(),
                    "viral_score": int(max(72, min(99, _safe_float(item.get("viral_score"), 86)))),
                    "suggested_framing": framing,
                    "hashtags": tags or _extract_hashtags(item.get("title", ""), language),
                    "analyzer": model_name,
                })
            if clips:
                clips.sort(key=lambda c: -c["viral_score"])
                return clips[:clip_count]
        except Exception:
            continue
    return []


def find_viral_clips(
    segments: Sequence[Dict[str, Any]],
    duration: float,
    energy_curve: Optional[Sequence[float]] = None,
    clip_count: int = 4,
    min_dur: float = 25.0,
    max_dur: float = 60.0,
    gemini_api_key: str = "",
    language: str = "id",
    audio_signals: Optional[Dict[str, List[float]]] = None,
    heatmap: Optional[Sequence[Dict[str, Any]]] = None,
    chapters: Optional[Sequence[Dict[str, Any]]] = None,
    reactions: Optional[Sequence[Dict[str, Any]]] = None,
    focus_prompt: str = "",
) -> List[Dict[str, Any]]:
    """Select top non-overlapping viral clips using heatmap, 3D audio FFT, reactions, focus prompt & boundary guards."""
    safe_count = max(1, min(10, int(clip_count or 4)))
    total_dur = max(1.0, _safe_float(duration, 0.0))
    if segments and total_dur <= 1.0:
        total_dur = max(_safe_float(s.get("end"), 0.0) for s in segments)
    min_d = max(8.0, min(float(min_dur), total_dur))
    max_d = max(min_d, min(float(max_dur), total_dur))

    heatmap_curve = compute_heatmap_curve(heatmap, total_dur)
    sig_map: Dict[str, List[float]] = audio_signals or {
        "loudness_jump": list(energy_curve or []),
        "excite_2_4k": list(energy_curve or []),
        "contrast_burst": list(energy_curve or []),
    }

    key = str(gemini_api_key or "").strip()
    if key and segments:
        ai_clips = _find_clips_with_gemini(
            segments=segments, duration=total_dur, clip_count=safe_count,
            min_dur=min_d, max_dur=max_d, api_key=key, language=language,
            heatmap_curve=heatmap_curve, audio_signals=sig_map,
            chapters=chapters or [], reactions=reactions or [], focus_prompt=focus_prompt,
        )
        if ai_clips:
            for i, c in enumerate(ai_clips, start=1):
                c["rank"] = i
            return ai_clips

    focus_terms = _extract_focus_terms(focus_prompt)
    candidates: List[Dict[str, Any]] = []
    if segments:
        n_segs = len(segments)
        for i in range(n_segs):
            raw_s = max(0.0, _safe_float(segments[i].get("start"), 0.0))
            if raw_s >= total_dur - 4.0:
                break
            for j in range(i, n_segs):
                raw_e = min(total_dur, _safe_float(segments[j].get("end"), raw_s))
                raw_d = raw_e - raw_s
                if raw_d < min_d and j < n_segs - 1:
                    continue
                if raw_d > max_d and j > i:
                    break
                if raw_d < min(8.0, total_dur):
                    continue

                si, ei, st, en = refine_clip_boundaries(segments, i, j, min_d, max_d, total_dur)
                win = segments[si: ei + 1]
                dur = max(1.0, en - st)
                full_text = " ".join(str(s.get("text") or "") for s in win).strip()
                lower_full = full_text.lower()
                opening_txt = " ".join(str(s.get("text") or "") for s in win if _safe_float(s.get("start"), 0.0) <= st + 6.0).lower()

                # 1. Hook, story setup, twist & question signals
                hook_hits = sum(1 for kw in HOOK_TRIGGERS_ID + HOOK_TRIGGERS_EN if kw in opening_txt)
                setup_hits = sum(1 for kw in STORY_SETUP_PATTERNS if kw in opening_txt)
                twist_hits = sum(1 for kw in CONTRAST_TWIST_PATTERNS if kw in lower_full)
                has_q = "?" in opening_txt
                has_num = bool(re.search(r"\b\d+", opening_txt))
                hook_pts = min(30.0, hook_hits * 8.0 + setup_hits * 7.0 + twist_hits * 4.0 + (8.0 if has_q else 0.0) + (5.0 if has_num else 0.0))

                # 2. 3D Audio FFT excitement (loudness jump + 2-4kHz laughter/voice band + contrast burst)
                lj_pk, lj_avg = _curve_peak_avg(sig_map.get("loudness_jump") or [], st, en)
                ex_pk, ex_avg = _curve_peak_avg(sig_map.get("excite_2_4k") or [], st, en)
                cb_pk, _ = _curve_peak_avg(sig_map.get("contrast_burst") or [], st, en)
                audio_pts = min(22.0, (lj_avg * 7.0 + lj_pk * 4.0 + ex_avg * 6.0 + ex_pk * 3.0 + cb_pk * 2.0))

                # 3. YouTube "Most Replayed" heatmap prominence
                hm_pk, hm_avg = _curve_peak_avg(heatmap_curve, st, en)
                heatmap_pts = min(20.0, hm_avg * 12.0 + hm_pk * 8.0)

                # 4. Inline reactions ([tertawa]/[teriak]/[sorak])
                react_count = sum(1 for r in (reactions or []) if st <= _safe_float(r.get("time"), -1.0) <= en)
                react_pts = min(14.0, react_count * 7.0)

                # 5. Pacing & closure
                wps = len(full_text.split()) / dur
                pace_pts = 12.0 if 2.0 <= wps <= 3.7 else (7.0 if 1.3 <= wps <= 4.3 else 2.0)
                end_txt = str(win[-1].get("text") or "").strip()
                close_pts = 6.0 if end_txt.endswith((".", "!", "?")) else 2.0

                # 6. Focus prompt relevance boost
                focus_hits = sum(1 for term in focus_terms if term in lower_full)
                focus_pts = min(28.0, focus_hits * 10.0) if focus_terms else 0.0

                # Penalties: early channel intro (0-45s) & promo/subscribe/sponsor filler
                penalty = 0.0
                if st < 45.0 and total_dur > 180.0:
                    penalty += 16.0
                if any(p in lower_full for p in PROMO_FILLER_PATTERNS):
                    penalty += 22.0

                raw_total = hook_pts + audio_pts + heatmap_pts + react_pts + pace_pts + close_pts + focus_pts - penalty
                score = int(round(max(70.0, min(98.0, 66.0 + raw_total * 0.30))))

                reasons: List[str] = []
                if focus_hits > 0:
                    reasons.append("sesuai fokus yang kamu minta")
                if hm_pk >= 0.65:
                    reasons.append("puncak Most Replayed penonton YouTube")
                if react_count > 0:
                    reasons.append("memuat reaksi tawa/seru di transkrip")
                if ex_pk >= 0.72 or lj_pk >= 0.72:
                    reasons.append("intonasi & lonjakan energi audio 2–4 kHz tinggi")
                if hook_hits > 0 or setup_hits > 0 or has_q:
                    reasons.append("pembuka langsung memicu rasa penasaran")
                if end_txt.endswith((".", "!", "?")):
                    reasons.append("kalimat penutup tuntas")
                reason_text = "Dipilih karena " + ", ".join((reasons or ["tempo bicara padat dengan batas kalimat utuh"])[:2]) + "."

                first_txt = str(win[0].get("text") or "").strip()
                candidates.append({
                    "start": st,
                    "end": en,
                    "score": score,
                    "title": _clean_title_from_text(first_txt, len(candidates) + 1),
                    "hook_line": first_txt[:120],
                    "reason": reason_text,
                    "hashtags": _extract_hashtags(full_text, language),
                    "suggested_framing": "auto",
                    "analyzer": "local_l4_scorer",
                    "_focus": focus_hits,
                })
                if raw_d >= max_d:
                    break

    if not candidates:
        win_len = min(max_d, max(min(12.0, total_dur), total_dur / safe_count))
        step = max(win_len * 0.85, (total_dur - win_len) / max(1, safe_count - 1)) if safe_count > 1 and total_dur > win_len else win_len
        for idx in range(safe_count):
            st = min(max(0.0, total_dur - win_len), idx * step)
            en = min(total_dur, st + win_len)
            hm_pk, _ = _curve_peak_avg(heatmap_curve, st, en)
            candidates.append({
                "start": round(st, 2),
                "end": round(en, 2),
                "score": int(round(78 + hm_pk * 12)),
                "title": f"Momen Sorotan #{idx + 1}",
                "hook_line": f"Potongan otomatis detik {st:.0f} sampai {en:.0f}",
                "reason": "Dipilih berdasarkan energi audio dan pembagian durasi optimal 9:16.",
                "hashtags": ["#shorts", "#fyp", "#highlight"],
                "suggested_framing": "auto",
                "analyzer": "local_l4_scorer",
                "_focus": 0,
            })

    candidates.sort(key=lambda c: (-c.get("_focus", 0), -c["score"], c["start"]))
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
    return path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")


def build_caption_chunks(
    words: Sequence[Dict[str, Any]],
    clip_start: float,
    clip_end: float,
    max_words: int = 3,
    max_chars: int = 18,
) -> List[Dict[str, Any]]:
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
        if rel_words and rs < rel_words[-1]["end"]:
            rel_words[-1]["end"] = round(max(rel_words[-1]["start"] + 0.05, rs), 3)
            if rs < rel_words[-1]["end"]:
                rs = rel_words[-1]["end"]
                re_ = min(clip_dur, max(rs + 0.06, re_))
        if re_ <= rs:
            continue
        rel_words.append({"word": tok, "start": round(rs, 3), "end": round(re_, 3)})

    chunks: List[Dict[str, Any]] = []
    buf: List[Dict[str, Any]] = []
    buf_chars = 0
    for w in rel_words:
        wl = len(w["word"])
        gap = (w["start"] - buf[-1]["end"]) if buf else 0.0
        prev_ended_sentence = bool(buf and buf[-1]["word"].endswith((".", "!", "?")))
        if buf and (prev_ended_sentence or len(buf) >= max_words or buf_chars + 1 + wl > max_chars or gap > 0.65):
            chunks.append({"start": buf[0]["start"], "end": buf[-1]["end"], "words": buf, "text": " ".join(x["word"] for x in buf)})
            buf = [w]
            buf_chars = wl
        else:
            buf_chars += (1 if buf else 0) + wl
            buf.append(w)
    if buf:
        chunks.append({"start": buf[0]["start"], "end": buf[-1]["end"], "words": buf, "text": " ".join(x["word"] for x in buf)})
    return chunks


def build_srt_content(chunks: Sequence[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for idx, ch in enumerate(chunks, start=1):
        st = _safe_float(ch.get("start"), 0.0)
        en = max(st + 0.25, _safe_float(ch.get("end"), st + 1.0))
        txt = str(ch.get("text") or "").strip()
        if txt:
            lines.append(f"{idx}\n{_fmt_srt_time(st)} --> {_fmt_srt_time(en)}\n{txt}\n")
    return "\n".join(lines)


def build_ass_subtitles(
    chunks: Sequence[Dict[str, Any]],
    style: str = "karaoke_box",
    position: str = "bottom_safe",
    res_w: int = WIDTH,
    res_h: int = HEIGHT,
    framing: str = "face_track",
) -> str:
    style_key = str(style or "karaoke_box").lower()
    framing_key = str(framing or "face_track").lower()
    scale = res_h / 1920.0

    if framing_key == "dual_split" and position == "bottom_safe":
        alignment = 5
        margin_v = 0
    else:
        alignment = 2
        margin_v = int(round((640 if position == "mid_lower" else 390) * scale))
    margin_lr = int(round(76 * (res_w / 1080.0)))

    if style_key == "pop_bold":
        font_name = "Montserrat ExtraBold"
        font_size = int(round(78 * scale))
        primary_col = "&H00FFFFFF"
        outline_col = "&H0009090B"
        back_col = "&H96000000"
        border_style = 1
        outline = max(4, int(round(8 * scale)))
        shadow = max(2, int(round(4 * scale)))
        bold = -1
        upper = True
        active_even = r"{\c&H005EEB4B&}"
        active_odd = r"{\c&H001CE8FF&}"
        reset_tag = r"{\c&H00FFFFFF&}"
    elif style_key == "minimal_clean":
        font_name = "Plus Jakarta Sans"
        font_size = int(round(58 * scale))
        primary_col = "&H00D4D4D8"
        outline_col = "&H2809090B"
        back_col = "&H80000000"
        border_style = 1
        outline = max(2, int(round(3.5 * scale)))
        shadow = max(1, int(round(2.5 * scale)))
        bold = -1
        upper = False
        active_even = r"{\c&H00FFFFFF&}"
        active_odd = active_even
        reset_tag = r"{\c&H00D4D4D8&}"
    else:
        # Default: OpusClip / CapCut Pro style (clean outline + soft shadow, zero black box)
        font_name = "Montserrat ExtraBold"
        font_size = int(round(72 * scale))
        primary_col = "&H00FFFFFF"
        outline_col = "&H0009090B"
        back_col = "&H88000000"
        border_style = 1
        outline = max(3, int(round(6.5 * scale)))
        shadow = max(2, int(round(3.5 * scale)))
        bold = -1
        upper = False
        active_even = r"{\c&H0026E0FF&}"
        active_odd = active_even
        reset_tag = r"{\c&H00FFFFFF&}"

    header = "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {res_w}", f"PlayResY: {res_h}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{font_name},{font_size},{primary_col},&H00FFFFFF,{outline_col},{back_col},"
        f"{bold},0,0,0,100,100,0,0,{border_style},{outline},{shadow},{alignment},{margin_lr},{margin_lr},{margin_v},1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])

    raw_events: List[Tuple[float, float, str]] = []
    pop_in_tag = r"{\t(0,70,\fscx103\fscy103)\t(70,145,\fscx100\fscy100)}"
    for ch_idx, ch in enumerate(chunks or []):
        cw = ch.get("words") or []
        if not cw:
            continue
        active_tag = active_even if (ch_idx % 2 == 0) else active_odd
        for ai, aw in enumerate(cw):
            es = _safe_float(aw.get("start"), 0.0)
            if ai < len(cw) - 1:
                ee = max(es + 0.06, _safe_float(cw[ai + 1].get("start"), aw.get("end", es + 0.25)))
            else:
                ee = max(es + 0.14, _safe_float(aw.get("end"), es + 0.35))
            parts = []
            for j, w in enumerate(cw):
                txt = _escape_ass_text(w.get("word", ""))
                if upper:
                    txt = txt.upper()
                parts.append(f"{active_tag}{txt}{reset_tag}" if j == ai else txt)
            line_txt = " ".join(parts)
            if ai == 0:
                line_txt = f"{pop_in_tag}{line_txt}"
            raw_events.append((es, ee, line_txt))

    raw_events.sort(key=lambda ev: ev[0])
    events: List[str] = []
    for i, (es, ee, line_txt) in enumerate(raw_events):
        if i + 1 < len(raw_events):
            ee = min(ee, raw_events[i + 1][0])
        if ee <= es + 0.02:
            continue
        events.append(f"Dialogue: 0,{_fmt_ass_time(es)},{_fmt_ass_time(ee)},Default,,0,0,0,,{line_txt}")
    return header + "\n" + "\n".join(events) + "\n"


def _load_pil_font(size: int, bold: bool = True):
    from PIL import ImageFont

    candidates = [
        "/usr/share/fonts/truetype/hana/Montserrat-ExtraBold.ttf" if bold else "/usr/share/fonts/truetype/hana/PlusJakartaSans-Bold.ttf",
        "/usr/share/fonts/truetype/hana/PlusJakartaSans-ExtraBold.ttf",
        "/usr/share/fonts/truetype/hana/PlusJakartaSans-Bold.ttf",
        "/usr/share/fonts/truetype/plus-jakarta-sans/PlusJakartaSans-ExtraBold.ttf" if bold else "/usr/share/fonts/truetype/plus-jakarta-sans/PlusJakartaSans-Bold.ttf",
        "/usr/share/fonts/truetype/plus-jakarta-sans/PlusJakartaSans-SemiBold.ttf",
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


def render_hook_overlay_png(
    title: str,
    out_png: str,
    res_w: int = WIDTH,
    res_h: int = HEIGHT,
    framing: str = "face_track",
) -> str:
    from PIL import Image, ImageDraw, ImageFilter

    os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
    img = Image.new("RGBA", (res_w, res_h), (0, 0, 0, 0))
    text = str(title or "").strip()
    if not text:
        img.save(out_png, format="PNG")
        return out_png

    scale = res_h / 1920.0
    is_split = str(framing or "face_track").lower() == "dual_split"
    font_size = max(22, int(round((40 if is_split else 46) * scale)))
    font = _load_pil_font(font_size, bold=True)
    max_lines = 1 if is_split else 2
    max_text_w = int(res_w * 0.78)

    measure = ImageDraw.Draw(img, "RGBA")
    lines: List[str] = []
    cur = ""
    for w in text.split():
        cand = f"{cur} {w}".strip()
        bb = measure.textbbox((0, 0), cand, font=font)
        if cur and (bb[2] - bb[0]) > max_text_w:
            if len(lines) + 1 >= max_lines:
                # Fit remaining words gracefully with ellipsis when constrained to 1 line
                ell = cur.rstrip(".,;:") + "…"
                while len(ell) > 6 and (measure.textbbox((0, 0), ell, font=font)[2] - measure.textbbox((0, 0), ell, font=font)[0]) > max_text_w:
                    ell = ell[:-2].rstrip() + "…"
                lines.append(ell)
                cur = ""
                break
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur and len(lines) < max_lines:
        lines.append(cur)
    lines = lines[:max_lines]

    lh_list = []
    max_lw = 0
    for ln in lines:
        bb = measure.textbbox((0, 0), ln, font=font)
        max_lw = max(max_lw, bb[2] - bb[0])
        lh_list.append(max(font_size, bb[3] - bb[1]))

    pad_x = int(round(32 * scale))
    pad_y = int(round(18 * scale))
    line_gap = int(round(8 * scale))
    box_w = min(int(res_w * 0.88), max_lw + pad_x * 2)
    box_h = sum(lh_list) + line_gap * max(0, len(lines) - 1) + pad_y * 2
    x0 = (res_w - box_w) // 2
    y0 = int(round((78 if is_split else 165) * scale))
    radius = int(round(20 * scale))

    # Subtle soft drop shadow behind translucent header pill
    shadow_layer = Image.new("RGBA", (res_w, res_h), (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow_layer, "RGBA")
    sh_off = int(round(8 * scale))
    s_draw.rounded_rectangle(
        [x0, y0 + sh_off, x0 + box_w, y0 + box_h + sh_off],
        radius=radius,
        fill=(0, 0, 0, 120),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=max(2, int(round(12 * scale)))))
    img = Image.alpha_composite(img, shadow_layer)

    draw = ImageDraw.Draw(img, "RGBA")
    draw.rounded_rectangle(
        [x0, y0, x0 + box_w, y0 + box_h],
        radius=radius,
        fill=(9, 9, 11, 168),
        outline=(255, 255, 255, 36),
        width=max(1, int(round(1.5 * scale))),
    )
    cy = y0 + pad_y
    for ln, lh in zip(lines, lh_list):
        bb = draw.textbbox((0, 0), ln, font=font)
        draw.text(((res_w - (bb[2] - bb[0])) // 2, cy - bb[1]), ln, font=font, fill=(250, 250, 250, 255))
        cy += lh + line_gap

    img.save(out_png, format="PNG")
    return out_png


def compute_dual_split_stats(
    frame_boxes_list: Sequence[Sequence[Tuple[float, float, float]]],
    src_w: int,
    src_h: int,
) -> Dict[str, Any]:
    """Detect true simultaneous two-speaker shots (avoids false positives on shot-reverse-shot)."""
    total_samples = len(frame_boxes_list)
    both_count = 0
    left_cxs: List[float] = []
    left_cys: List[float] = []
    right_cxs: List[float] = []
    right_cys: List[float] = []

    for boxes in frame_boxes_list:
        if len(boxes) < 2:
            continue
        left_candidates = [b for b in boxes if b[0] < src_w * 0.47]
        right_candidates = [b for b in boxes if b[0] > src_w * 0.53]
        if not left_candidates or not right_candidates:
            continue
        best_left = max(left_candidates, key=lambda b: b[2])
        best_right = max(right_candidates, key=lambda b: b[2])
        if abs(best_right[0] - best_left[0]) < src_w * 0.22:
            continue
        area_min = max(1e-6, min(best_left[2], best_right[2]))
        area_ratio = max(best_left[2], best_right[2]) / area_min
        if area_ratio < 0.35 or area_ratio > 2.8:
            continue
        both_count += 1
        left_cxs.append(best_left[0])
        left_cys.append(best_left[1])
        right_cxs.append(best_right[0])
        right_cys.append(best_right[1])

    dual_detected = bool(total_samples > 0 and (both_count / total_samples) >= 0.45)

    def _med(vals: List[float], fallback: int) -> int:
        if not vals:
            return fallback
        s = sorted(vals)
        return int(round(s[len(s) // 2]))

    return {
        "dual_detected": dual_detected,
        "left_cx": _med(left_cxs, int(src_w * 0.27)),
        "left_cy": _med(left_cys, int(src_h * 0.40)),
        "right_cx": _med(right_cxs, int(src_w * 0.73)),
        "right_cy": _med(right_cys, int(src_h * 0.40)),
        "both_ratio": round(both_count / total_samples, 3) if total_samples > 0 else 0.0,
    }


def build_shot_locked_keyframes(
    shot_segments: Sequence[Sequence[Tuple[float, float]]],
    crop_w: int,
    max_x: int,
) -> List[Tuple[float, int]]:
    """Lock stationary camera shots at median x and snap instantaneously across scene cuts."""
    bound = max(0, int(max_x))
    center_x = bound // 2
    valid_shots = [list(s) for s in shot_segments if s]
    if not valid_shots:
        return [(0.0, center_x)]

    lock_thresh = max(24, int(crop_w * 0.14))
    deadzone = max(20, int(crop_w * 0.09))
    alpha = 0.16
    out: List[Tuple[float, int]] = []

    for s_idx, shot in enumerate(valid_shots):
        pts = [(max(0.0, float(t)), max(0.0, min(float(bound), float(x)))) for t, x in shot]
        xs = sorted(x for _, x in pts)
        t_start = pts[0][0]
        t_end = pts[-1][0]
        shot_range = xs[-1] - xs[0]

        if shot_range <= lock_thresh:
            med_x = int(round(xs[len(xs) // 2]))
            shot_kfs: List[Tuple[float, int]] = [(round(t_start, 3), med_x)]
            if t_end > t_start + 0.05:
                shot_kfs.append((round(t_end, 3), med_x))
        else:
            smooth_x = pts[0][1]
            cur_x = int(round(smooth_x))
            last_emit_t = t_start
            shot_kfs = [(round(t_start, 3), cur_x)]
            for t, tx in pts[1:]:
                if abs(tx - smooth_x) > deadzone:
                    smooth_x = smooth_x * (1.0 - alpha) + tx * alpha
                    new_x = int(round(max(0.0, min(float(bound), smooth_x))))
                    if abs(new_x - cur_x) >= max(8, int(deadzone * 0.35)):
                        if t - last_emit_t > 0.8:
                            hold_t = max(last_emit_t + 0.01, t - 0.04)
                            shot_kfs.append((round(hold_t, 3), cur_x))
                        shot_kfs.append((round(t, 3), new_x))
                        cur_x = new_x
                        last_emit_t = t
            if t_end > shot_kfs[-1][0] + 0.05:
                shot_kfs.append((round(t_end, 3), cur_x))

        if s_idx > 0 and out:
            prev_t, prev_x = out[-1]
            new_start_x = shot_kfs[0][1]
            if new_start_x != prev_x:
                hold_t = max(prev_t + 0.006, t_start - 0.01)
                if hold_t < t_start:
                    out.append((round(hold_t, 3), prev_x))
            out.extend(shot_kfs)
        else:
            out.extend(shot_kfs)

    return out or [(0.0, center_x)]


def build_crop_x_expr(keyframes: Sequence[Tuple[float, int]], max_x: int) -> str:
    bound = max(0, int(max_x))
    if bound == 0 or not keyframes:
        return "0"
    pts = sorted([(max(0.0, float(t)), max(0, min(bound, int(round(x))))) for t, x in keyframes], key=lambda p: p[0])
    dedup: List[Tuple[float, int]] = []
    for t, x in pts:
        if dedup and abs(t - dedup[-1][0]) < 0.005:
            dedup[-1] = (t, x)
        else:
            dedup.append((t, x))
    if len(dedup) > 60:
        # Preserve adjacent cut-snap pairs (dt <= 0.05s with significant jump) when downsampling
        keep_indices = {0, len(dedup) - 1}
        for i in range(len(dedup) - 1):
            if (dedup[i + 1][0] - dedup[i][0]) <= 0.05 and abs(dedup[i + 1][1] - dedup[i][1]) > 15:
                keep_indices.add(i)
                keep_indices.add(i + 1)
        if len(keep_indices) < 60:
            step = max(1.0, (len(dedup) - 1) / float(60 - len(keep_indices)))
            pos = 0.0
            while len(keep_indices) < 60 and int(round(pos)) < len(dedup):
                keep_indices.add(int(round(pos)))
                pos += step
        dedup = [dedup[i] for i in sorted(keep_indices)[:60]]
    if len(dedup) == 1:
        return str(dedup[0][1])
    expr = str(dedup[-1][1])
    for i in range(len(dedup) - 2, -1, -1):
        t0, x0 = dedup[i]
        t1, x1 = dedup[i + 1]
        seg_expr = str(x0) if x0 == x1 else f"{x0}+{(x1 - x0) / max(0.001, t1 - t0):.3f}*(t-{t0:.3f})"
        expr = f"if(lt(t,{t1:.3f}),{seg_expr},{expr})"
    return f"clip({expr},0,{bound})"


def _create_face_detector(cv2_mod, det_w: int, det_h: int) -> Tuple[str, Any]:
    """Prefer OpenCV YuNet ONNX detector; gracefully fall back to Haar cascade."""
    if os.path.isfile(YUNET_MODEL_PATH) and hasattr(cv2_mod, "FaceDetectorYN"):
        try:
            det = cv2_mod.FaceDetectorYN.create(YUNET_MODEL_PATH, "", (det_w, det_h), 0.65, 0.3, 10)
            return "yunet", det
        except Exception:
            pass
    try:
        cdir = cv2_mod.data.haarcascades
        d1 = cv2_mod.CascadeClassifier(os.path.join(cdir, "haarcascade_frontalface_default.xml"))
        d2 = cv2_mod.CascadeClassifier(os.path.join(cdir, "haarcascade_frontalface_alt2.xml"))
        return "haar", (d1, d2)
    except Exception:
        return "none", None


def analyze_clip_speakers(
    video_path: str,
    start: float,
    end: float,
    src_w: int,
    src_h: int,
    crop_w: int,
) -> Dict[str, Any]:
    """Single-pass speaker analysis via YuNet/Haar returning shot-locked trajectory & simultaneous dual-split centers."""
    max_x = max(0, src_w - crop_w)
    center_x = max_x // 2
    fallback = {
        "detector": "none",
        "single_keyframes": [(0.0, center_x)],
        "dual_detected": False,
        "left_cx": int(src_w * 0.27),
        "left_cy": int(src_h * 0.40),
        "right_cx": int(src_w * 0.73),
        "right_cy": int(src_h * 0.40),
    }
    if not video_path or not os.path.isfile(video_path):
        return fallback
    try:
        import cv2  # type: ignore
    except Exception:
        return fallback

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return fallback
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        sample_step = max(1, int(round(fps / 4.0)))
        small_w = min(480, max(160, src_w))
        scale = small_w / float(max(1, src_w))
        small_h = max(90, int(round(src_h * scale)))
        det_kind, det = _create_face_detector(cv2, small_w, small_h)
        if det_kind == "none":
            return fallback

        start_f = max(0, int(round(start * fps)))
        end_f = max(start_f + 1, int(round(end * fps)))
        cap.set(cv2.CAP_PROP_POS_FRAMES, start_f)

        prev_hist = None
        prev_gray = None
        frame_boxes_list: List[List[Tuple[float, float, float]]] = []
        shot_segments: List[List[Tuple[float, float]]] = [[]]
        last_target_x = float(center_x)
        fi = start_f

        while fi <= end_f:
            ok, frame = cap.read()
            if not ok:
                break
            if (fi - start_f) % sample_step == 0:
                t_rel = max(0.0, (fi - start_f) / fps)
                small = cv2.resize(frame, (small_w, small_h))
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

                hist = cv2.calcHist([gray], [0], None, [32], [0, 256])
                cv2.normalize(hist, hist)
                hist_cut = bool(prev_hist is not None and cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL) < 0.68)
                diff_cut = bool(prev_gray is not None and float(cv2.absdiff(prev_gray, gray).mean()) > 26.0)
                is_cut = hist_cut or diff_cut
                prev_hist = hist
                prev_gray = gray

                if is_cut and shot_segments[-1]:
                    shot_segments.append([])
                    last_target_x = float(center_x)

                boxes: List[Tuple[float, float, float, float]] = []
                if det_kind == "yunet":
                    det.setInputSize((small_w, small_h))
                    _, faces = det.detect(small)
                    if faces is not None:
                        for f in faces:
                            if float(f[14]) >= 0.65:
                                boxes.append((float(f[0]), float(f[1]), float(f[2]), float(f[3])))
                else:
                    d1, d2 = det
                    found = d1.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(28, 28))
                    if len(found) == 0:
                        found = d2.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(28, 28))
                    for fx, fy, fw, fh in found:
                        boxes.append((float(fx), float(fy), float(fw), float(fh)))

                src_boxes: List[Tuple[float, float, float]] = []
                if boxes:
                    for bx, by, bw, bh in boxes:
                        cx_src = (bx + bw * 0.5) / scale
                        cy_src = (by + bh * 0.5) / scale
                        area_src = (bw * bh) / max(1e-6, scale * scale)
                        src_boxes.append((cx_src, cy_src, area_src))

                    fx, fy, fw, fh = max(boxes, key=lambda b: b[2] * b[3])
                    face_cx_src = (fx + fw * 0.5) / scale
                    last_target_x = max(0.0, min(float(max_x), face_cx_src - crop_w * 0.5))

                frame_boxes_list.append(src_boxes)
                shot_segments[-1].append((t_rel, last_target_x))
            fi += 1

        dual_stats = compute_dual_split_stats(frame_boxes_list, src_w, src_h)
        kfs = build_shot_locked_keyframes(shot_segments, crop_w, max_x)

        return {
            "detector": det_kind,
            "single_keyframes": kfs,
            "dual_detected": dual_stats["dual_detected"],
            "left_cx": dual_stats["left_cx"],
            "left_cy": dual_stats["left_cy"],
            "right_cx": dual_stats["right_cx"],
            "right_cy": dual_stats["right_cy"],
        }
    finally:
        cap.release()


def build_dual_split_filter(
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    left_cx: int,
    right_cx: int,
    left_cy: Optional[int] = None,
    right_cy: Optional[int] = None,
) -> str:
    """Build FFmpeg filtergraph stacking left (top) and right (bottom) speakers in 9:16 with eye-line Y framing."""
    half_h = _even(out_h / 2.0)
    pane_ratio = out_w / float(max(1, half_h))
    crop_w = _even(min(src_w * 0.56, src_h * pane_ratio))
    crop_h = _even(min(src_h, crop_w / max(0.2, pane_ratio)))
    if crop_w > src_w:
        crop_w = _even(src_w)
    if crop_h > src_h:
        crop_h = _even(src_h)

    lcy = int(src_h * 0.40) if left_cy is None else int(left_cy)
    rcy = int(src_h * 0.40) if right_cy is None else int(right_cy)

    lx = int(max(0, min(src_w - crop_w, round(left_cx - crop_w * 0.5))))
    rx = int(max(0, min(src_w - crop_w, round(right_cx - crop_w * 0.5))))
    ly = int(max(0, min(src_h - crop_h, round(lcy - crop_h * 0.38))))
    ry = int(max(0, min(src_h - crop_h, round(rcy - crop_h * 0.38))))
    lx -= lx % 2
    rx -= rx % 2
    ly -= ly % 2
    ry -= ry % 2

    return (
        f"[0:v]setpts=PTS-STARTPTS,split=2[sl][sr];"
        f"[sl]crop=w={crop_w}:h={crop_h}:x={lx}:y={ly},scale={out_w}:{half_h}:flags=lanczos+accurate_rnd+full_chroma_int,unsharp=5:5:0.65:3:3:0.15[top];"
        f"[sr]crop=w={crop_w}:h={crop_h}:x={rx}:y={ry},scale={out_w}:{half_h}:flags=lanczos+accurate_rnd+full_chroma_int,unsharp=5:5:0.65:3:3:0.15[bot];"
        f"[top][bot]vstack=inputs=2,drawbox=x=0:y={half_h - 2}:w={out_w}:h=4:color=0x09090B@0.95:t=fill[v0]"
    )


def render_clip_assets(
    video_path: str,
    clip_cfg: Dict[str, Any],
    words: Sequence[Dict[str, Any]],
    out_dir: str,
    has_nvenc: bool = False,
    cancel_event: Optional[threading.Event] = None,
    video_start_offset: float = 0.0,
) -> Dict[str, Any]:
    """Render one vertical 9:16 clip (auto, face_track, dual_split, or blur_fit) with OpusClip/CapCut Pro polish."""
    os.makedirs(out_dir, exist_ok=True)
    if cancel_event and cancel_event.is_set():
        raise RuntimeError("CANCELLED")

    start = max(0.0, _safe_float(clip_cfg.get("start"), 0.0))
    end = max(start + 1.0, _safe_float(clip_cfg.get("end"), start + 25.0))
    dur = round(end - start, 2)
    seek_start = max(0.0, start - max(0.0, float(video_start_offset)))

    req_framing = str(clip_cfg.get("framing") or "auto").lower()
    if req_framing not in ("auto", "face_track", "dual_split", "blur_fit"):
        req_framing = "auto"

    sub_style = str(clip_cfg.get("subtitle_style") or "karaoke_box").lower()
    sub_pos = str(clip_cfg.get("subtitle_pos") or "bottom_safe").lower()
    show_subs = bool(clip_cfg.get("show_subtitles", True))
    show_hook = bool(clip_cfg.get("show_hook_title", False))
    quality_key = str(clip_cfg.get("quality") or "hd").lower()
    is_draft = quality_key == "draft"
    is_uhd = quality_key == "uhd"
    out_w, out_h = (720, 1280) if is_draft else ((2160, 3840) if is_uhd else (WIDTH, HEIGHT))
    title = str(clip_cfg.get("title") or "").strip()

    out_mp4 = os.path.join(out_dir, "clip.mp4")
    out_srt = os.path.join(out_dir, "clip.srt")
    out_ass = os.path.join(out_dir, "clip.ass")
    out_thumb = os.path.join(out_dir, "clip_thumb.png")
    out_hook = os.path.join(out_dir, "hook_overlay.png")

    # Resolve speaker framing first so subtitles & hook overlay match the actual layout
    probed = probe_video(video_path)
    if not probed.get("has_video", True):
        raise RuntimeError("File sumber video tidak memiliki stream video (mungkin audio-only atau rusak).")
    src_w, src_h = probed["width"], probed["height"]
    target_ratio = out_w / float(out_h)
    crop_h = _even(src_h)
    crop_w = min(_even(src_w), _even(crop_h * target_ratio))

    analysis = None
    resolved_framing = req_framing
    if src_w / float(max(1, src_h)) > target_ratio and req_framing in ("auto", "face_track", "dual_split"):
        analysis = analyze_clip_speakers(video_path, seek_start, seek_start + dur, src_w, src_h, crop_w)
        if req_framing == "auto":
            resolved_framing = "dual_split" if analysis["dual_detected"] else "face_track"
    elif req_framing == "auto":
        resolved_framing = "face_track"

    chunks = build_caption_chunks(words, start, end)
    with open(out_srt, "w", encoding="utf-8") as f:
        f.write(build_srt_content(chunks))

    has_ass = False
    if show_subs and chunks:
        with open(out_ass, "w", encoding="utf-8") as f:
            f.write(build_ass_subtitles(chunks, style=sub_style, position=sub_pos, res_w=out_w, res_h=out_h, framing=resolved_framing))
        has_ass = True

    has_hook = False
    if show_hook and title:
        render_hook_overlay_png(title, out_hook, res_w=out_w, res_h=out_h, framing=resolved_framing)
        has_hook = True

    inputs = ["-ss", f"{seek_start:.3f}", "-t", f"{dur:.3f}", "-i", video_path]
    if has_hook:
        inputs.extend(["-loop", "1", "-t", f"{min(3.8, dur):.2f}", "-i", out_hook])

    src_fps = float(probed.get("fps") or 30.0)
    out_fps = 60 if src_fps >= 50.0 else 30
    blur_sigma = int(round(36 * (out_h / 1920.0)))

    filters: List[str] = []
    if resolved_framing == "blur_fit":
        filters.append(
            f"[0:v]setpts=PTS-STARTPTS,split=2[bg][fg];"
            f"[bg]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},gblur=sigma={blur_sigma},eq=brightness=-0.22:contrast=1.04:saturation=0.85[bgb];"
            f"[fg]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease:flags=lanczos+accurate_rnd+full_chroma_int,"
            f"unsharp=5:5:0.5:3:3:0.0[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2[v0]"
        )
    elif resolved_framing == "dual_split" and src_w > src_h:
        lcx = analysis["left_cx"] if analysis else int(src_w * 0.27)
        lcy = analysis["left_cy"] if analysis else int(src_h * 0.40)
        rcx = analysis["right_cx"] if analysis else int(src_w * 0.73)
        rcy = analysis["right_cy"] if analysis else int(src_h * 0.40)
        filters.append(build_dual_split_filter(src_w, src_h, out_w, out_h, lcx, rcx, left_cy=lcy, right_cy=rcy))
    elif src_w / float(max(1, src_h)) > target_ratio:
        kfs = analysis["single_keyframes"] if analysis else [(0.0, max(0, (src_w - crop_w) // 2))]
        x_expr = build_crop_x_expr(kfs, max(0, src_w - crop_w))
        y_off = max(0, (src_h - crop_h) // 2)
        filters.append(
            f"[0:v]setpts=PTS-STARTPTS,crop=w={crop_w}:h={crop_h}:x='{x_expr}':y={y_off},"
            f"scale={out_w}:{out_h}:flags=lanczos+accurate_rnd+full_chroma_int,unsharp=5:5:0.75:3:3:0.25[v0]"
        )
    else:
        filters.append(
            f"[0:v]setpts=PTS-STARTPTS,scale={out_w}:{out_h}:force_original_aspect_ratio=increase:flags=lanczos+accurate_rnd+full_chroma_int,"
            f"crop={out_w}:{out_h},unsharp=5:5:0.65:3:3:0.15[v0]"
        )

    cur_label = "v0"
    if has_hook:
        fade_out_st = max(0.4, min(3.2, dur - 0.4))
        filters.append(
            f"[1:v]format=rgba,fade=t=in:st=0:d=0.25:alpha=1,fade=t=out:st={fade_out_st:.2f}:d=0.35:alpha=1[hk];"
            f"[{cur_label}][hk]overlay=0:0:eof_action=pass[vh]"
        )
        cur_label = "vh"
    if has_ass:
        esc_ass = _escape_ffmpeg_filter_path(out_ass)
        fonts_dir = "/usr/share/fonts/truetype/hana"
        if os.path.isdir(fonts_dir):
            esc_fonts = _escape_ffmpeg_filter_path(fonts_dir)
            filters.append(f"[{cur_label}]ass='{esc_ass}':fontsdir='{esc_fonts}'[vsub]")
        else:
            filters.append(f"[{cur_label}]ass='{esc_ass}'[vsub]")
        cur_label = "vsub"

    # Enforce even frame pacing (true CFR matching 30/60fps source) for buttery-smooth playback
    filters.append(f"[{cur_label}]fps={out_fps}[vout]")
    cur_label = "vout"

    gop = out_fps * 2
    max_rate = "35M" if is_uhd else ("8M" if is_draft else "16M")
    buf_size = "70M" if is_uhd else ("16M" if is_draft else "32M")
    level_args = ["-level:v", "5.2"] if is_uhd else []
    encoder_name = "h264_nvenc" if has_nvenc else "libx264"
    v_args = (
        (
            ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "21", "-b:v", "0", "-maxrate", max_rate, "-bufsize", buf_size, "-g", str(gop)]
            if is_draft
            else [
                "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-profile:v", "high", *level_args,
                "-rc", "vbr", "-cq", "17", "-b:v", "0", "-maxrate", max_rate, "-bufsize", buf_size,
                "-spatial-aq", "1", "-temporal-aq", "1", "-rc-lookahead", "20", "-bf", "2", "-g", str(gop),
            ]
        )
        if has_nvenc
        else (
            ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", max_rate, "-bufsize", buf_size, "-g", str(gop)]
            if is_draft
            else [
                "-c:v", "libx264", "-preset", "medium", "-tune", "film", "-profile:v", "high", *level_args,
                "-crf", "17", "-maxrate", max_rate, "-bufsize", buf_size, "-g", str(gop),
            ]
        )
    )

    audio_args = ["-af", "aresample=async=1:first_pts=0", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"] if probed.get("has_audio", True) else ["-an"]

    def _build_cmd(enc_args: List[str]) -> List[str]:
        return [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            *inputs,
            "-filter_complex", ";".join(filters),
            "-map", f"[{cur_label}]",
            "-map", "0:a?",
            *enc_args,
            "-r", str(out_fps),
            "-pix_fmt", "yuv420p",
            *audio_args,
            "-movflags", "+faststart",
            out_mp4,
        ]

    res = subprocess.run(_build_cmd(v_args), capture_output=True, text=True)
    err_txt = (res.stderr or "").strip()
    is_stream_or_filter_err = any(
        tok in err_txt for tok in ("matches no streams", "Stream specifier", "Invalid argument", "No such filter")
    )
    if res.returncode != 0 and has_nvenc and not is_stream_or_filter_err:
        encoder_name = "libx264"
        fb_args = (
            ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", max_rate, "-bufsize", buf_size, "-g", str(gop)]
            if is_draft
            else ["-c:v", "libx264", "-preset", "medium", "-tune", "film", "-profile:v", "high", *level_args, "-crf", "17", "-maxrate", max_rate, "-bufsize", buf_size, "-g", str(gop)]
        )
        res = subprocess.run(_build_cmd(fb_args), capture_output=True, text=True)
        err_txt = (res.stderr or "").strip()
    if res.returncode != 0:
        err_lines = [ln.strip() for ln in err_txt.splitlines() if ln.strip()]
        summary = " | ".join(err_lines[-2:]) if err_lines else err_txt
        raise RuntimeError(f"FFmpeg gagal merender klip ({encoder_name}): {summary[-360:]}")

    thumb_t = min(1.5, max(0.1, dur * 0.3))
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{thumb_t:.2f}", "-i", out_mp4, "-frames:v", "1", "-q:v", "2", out_thumb],
        capture_output=True, text=True,
    )

    # Lightweight faststart streaming proxy for instant, buffer-free browser preview over Cloudflare Tunnel
    out_preview = os.path.join(out_dir, "clip_preview.mp4")
    prev_enc = (
        ["-c:v", "h264_nvenc", "-preset", "p2", "-rc", "vbr", "-cq", "29", "-b:v", "0", "-maxrate", "1200k", "-bufsize", "2400k", "-g", "60"]
        if encoder_name == "h264_nvenc"
        else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "29", "-maxrate", "1200k", "-bufsize", "2400k", "-g", "60"]
    )
    prev_audio = ["-c:a", "aac", "-b:a", "96k", "-ar", "44100"] if probed.get("has_audio", True) else ["-an"]
    prev_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", out_mp4,
        "-vf", "scale=540:960:flags=bilinear,fps=30",
        *prev_enc,
        "-pix_fmt", "yuv420p",
        *prev_audio,
        "-movflags", "+faststart",
        out_preview,
    ]
    prev_res = subprocess.run(prev_cmd, capture_output=True, text=True)
    if prev_res.returncode != 0 and encoder_name == "h264_nvenc":
        prev_cmd_cpu = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", out_mp4,
            "-vf", "scale=540:960:flags=bilinear,fps=30",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "29", "-maxrate", "1200k", "-bufsize", "2400k", "-g", "60",
            "-pix_fmt", "yuv420p",
            *prev_audio,
            "-movflags", "+faststart",
            out_preview,
        ]
        prev_res = subprocess.run(prev_cmd_cpu, capture_output=True, text=True)
    preview_path = out_preview if (prev_res.returncode == 0 and os.path.isfile(out_preview) and os.path.getsize(out_preview) > 0) else out_mp4

    size_mb = round(os.path.getsize(out_mp4) / (1024 * 1024), 2) if os.path.exists(out_mp4) else 0.0
    return {
        "video_path": out_mp4,
        "preview_path": preview_path,
        "srt_path": out_srt,
        "thumbnail_path": out_thumb,
        "size_mb": size_mb,
        "encoder": encoder_name,
        "duration": dur,
        "resolved_framing": resolved_framing,
    }
