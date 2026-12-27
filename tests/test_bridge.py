"""Test suite & local mock bridge server for Hana Video Clipper Colab API Bridge.

Usage:
  python3 tests/test_bridge.py                      # Run automated tests
  python3 tests/test_bridge.py --serve --port 8000  # Run live mock bridge server
"""

import argparse
import ast
import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid

from PIL import Image, ImageDraw
import uvicorn

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT_DIR, "colab"))
import bridge_cell  # noqa: E402

# Minimal valid-header MP4 bytes so browser/player checks recognize video/mp4
DUMMY_MP4 = (
    b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"
    b"\x00\x00\x00\x08free"
    b"\x00\x00\x00\x18mdat" + b"\x00" * 16
)


def make_mock_engine(step_delay: float = 0.08):
    themes = {
        "cyber_ai": {"bg_top": (7, 11, 26), "bg_bottom": (16, 26, 58), "accent": (56, 189, 248)},
        "history_gold": {"bg_top": (22, 16, 12), "bg_bottom": (46, 31, 20), "accent": (245, 190, 75)},
        "emerald_facts": {"bg_top": (6, 20, 18), "bg_bottom": (12, 44, 40), "accent": (52, 211, 153)},
        "crimson_drama": {"bg_top": (22, 8, 14), "bg_bottom": (48, 16, 26), "accent": (251, 113, 133)},
        "midnight_violet": {"bg_top": (13, 9, 28), "bg_bottom": (30, 18, 60), "accent": (192, 132, 252)},
    }
    scene_renderers = {k: None for k in ("hook", "stat", "bullets", "timeline", "compare", "quote", "media", "cta")}

    def validate_project(project, verbose=False):
        if not isinstance(project, dict):
            raise ValueError("PROJECT harus berupa dictionary.")
        theme = project.get("theme", "cyber_ai")
        if theme not in themes:
            raise ValueError(f"Tema '{theme}' tidak dikenal.")
        scenes = project.get("scenes", [])
        if not scenes:
            raise ValueError("Daftar scene tidak boleh kosong.")
        warnings = []
        for idx, sc in enumerate(scenes, start=1):
            st = sc.get("type", "hook")
            if st not in scene_renderers:
                raise ValueError(f"Scene {idx}: tipe '{st}' tidak dikenal.")
            if len(str(sc.get("narration", "")).split()) > 45:
                warnings.append(f"Scene {idx} [{st}]: narasi cukup panjang (>45 kata).")
        return warnings

    def render_storyboard_bytes(project, show_safe_zone=False):
        validate_project(project)
        scenes = project["scenes"]
        t = themes[project.get("theme", "cyber_ai")]
        tw, th, pad = 270, 480, 16
        cols = min(3, len(scenes))
        rows = (len(scenes) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * th + (rows + 1) * pad), (9, 9, 11))
        draw = ImageDraw.Draw(sheet)
        for i, sc in enumerate(scenes):
            r, c = divmod(i, cols)
            x0, y0 = pad + c * (tw + pad), pad + r * (th + pad)
            draw.rounded_rectangle([x0, y0, x0 + tw, y0 + th], radius=12, fill=t["bg_bottom"], outline=t["accent"], width=2)
            draw.text((x0 + 18, y0 + 24), f"#{i+1} {sc.get('type', 'hook').upper()}", fill=t["accent"])
            draw.text((x0 + 18, y0 + 60), str(sc.get("title", ""))[:32], fill=(248, 250, 252))
            if show_safe_zone:
                draw.rectangle([x0, y0, x0 + tw, y0 + 36], outline=(239, 68, 68), width=2)
                draw.rectangle([x0, y0 + th - 68, x0 + tw, y0 + th], outline=(239, 68, 68), width=2)
        buf = io.BytesIO()
        sheet.save(buf, format="PNG")
        return buf.getvalue()

    def render_video_with_progress(project, output_path, quality, on_progress, cancel_event):
        stem = os.path.splitext(output_path)[0]
        srt_path = stem + ".srt"
        thumb_path = stem + "_thumb.png"
        t = themes[project.get("theme", "cyber_ai")]

        stages = [
            ("narration", 18.0, "Menyiapkan narasi AI (edge-tts)..."),
            ("audio", 35.0, "Meracik audio studio & BGM auto-ducking..."),
            ("thumbnail", 45.0, "Membuat cover thumbnail PNG..."),
            ("frames", 70.0, f"Merender frame ({'720p' if quality == 'draft' else '1080p'} · h264_nvenc)..."),
            ("frames", 94.0, "Menggabungkan video & audio MP4..."),
        ]
        for st, pct, msg in stages:
            if cancel_event.is_set():
                raise RuntimeError("CANCELLED")
            on_progress(st, pct, msg)
            time.sleep(step_delay)

        with open(output_path, "wb") as f:
            f.write(DUMMY_MP4)

        srt_lines = []
        cursor = 0.0
        for i, sc in enumerate(project["scenes"], start=1):
            dur = max(2.2, len(str(sc.get("narration", "")).split()) / 2.6 + 0.5)
            txt = str(sc.get("narration") or sc.get("title") or f"Scene {i}")[:48]
            t0 = f"00:00:{int(cursor):02d},000"
            t1 = f"00:00:{int(cursor + dur):02d},000"
            srt_lines.append(f"{i}\n{t0} --> {t1}\n{txt}\n")
            cursor += dur
        with open(srt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(srt_lines))

        thumb = Image.new("RGB", (540, 960), t["bg_top"])
        d = ImageDraw.Draw(thumb)
        d.rounded_rectangle([32, 32, 508, 928], radius=24, fill=t["bg_bottom"], outline=t["accent"], width=3)
        title = str(project["scenes"][0].get("title", "Hana Video Clipper"))
        d.text((64, 380), title[:34], fill=(250, 250, 250))
        d.text((64, 430), title[34:68], fill=t["accent"])
        d.text((64, 840), str(project.get("watermark", "@hanastudio")), fill=(186, 206, 236))
        thumb.save(thumb_path, format="PNG")

        return {
            "video_path": output_path,
            "srt_path": srt_path,
            "thumbnail_path": thumb_path,
            "duration": round(cursor, 2),
            "size_mb": round(len(DUMMY_MP4) / (1024 * 1024) + 0.12, 2),
            "encoder": "h264_nvenc",
            "elapsed": round(step_delay * len(stages), 1),
        }

    return {
        "THEMES": themes,
        "SCENE_RENDERERS": scene_renderers,
        "INDONESIAN_VOICES": {
            "pria": "id-ID-ArdiNeural",
            "wanita": "id-ID-GadisNeural",
            "en_pria": "en-US-AndrewNeural",
            "en_wanita": "en-US-AvaNeural",
        },
        "HAS_NVENC": True,
        "GPU_NAME": "NVIDIA L4",
        "CPU_CORES": 12,
        "find_font": lambda w="bold": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "validate_project": validate_project,
        "render_storyboard_bytes": render_storyboard_bytes,
        "render_video_with_progress": render_video_with_progress,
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


def _multipart_upload(url: str, field_name: str, filename: str, content: bytes, kind: str, headers=None):
    boundary = f"----HanaBoundary{uuid.uuid4().hex}"
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"kind\"\r\n\r\n{kind}\r\n".encode("utf-8"),
        (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field_name}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: image/png\r\n\r\n"
        ).encode("utf-8")
        + content
        + b"\r\n",
        f"--{boundary}--\r\n".encode("utf-8"),
    ]
    hdrs = dict(headers or {})
    hdrs["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    return _http_req(url, method="POST", data=b"".join(parts), headers=hdrs)


def run_tests() -> None:
    token = "HANA-TEST"
    with tempfile.TemporaryDirectory() as tmpdir:
        app = bridge_cell.create_hana_api_app(make_mock_engine(0.08), api_token=token, output_dir=tmpdir)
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
        auth = {"X-Hana-Token": token, "Origin": "https://atnan49.github.io"}
        sample_project = {
            "theme": "cyber_ai",
            "voice": "pria",
            "series_tag": "TES STUDIO",
            "watermark": "@hana",
            "scenes": [
                {"type": "hook", "badge": "TES", "title": "Judul Uji Coba", "narration": "Halo dunia ini uji coba singkat."},
                {"type": "stat", "value": 85, "suffix": "%", "title": "Akurasi", "narration": "Ini adegan statistik untuk verifikasi."},
            ],
        }

        try:
            # 1. Auth rejection without token
            code, _, _ = _http_req(f"{base}/api/health")
            assert code == 401, f"Expected 401 without token, got {code}"

            # 2. Health with token + CORS (including PNA preflight for Chromium/Starlette 1.x)
            code, hdrs, body = _http_req(
                f"{base}/api/health",
                "OPTIONS",
                headers={
                    "Origin": "http://127.0.0.1:5173",
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "x-hana-token",
                    "Access-Control-Request-Private-Network": "true",
                },
            )
            assert code == 200, f"Expected 200 OPTIONS preflight, got {code}: {body}"
            hdrs_l = {k.lower(): v for k, v in hdrs.items()}
            assert hdrs_l.get("access-control-allow-origin") == "*"

            code, hdrs, body = _http_req(f"{base}/api/health", headers=auth)
            assert code == 200, f"Expected 200 health, got {code}: {body}"
            hjson = json.loads(body.decode("utf-8"))
            assert hjson["ok"] is True and hjson["encoder"] == "h264_nvenc"
            assert hjson["gpu_name"] == "NVIDIA L4"
            assert hjson["gpu_short"] == "L4"
            assert hjson["cpu_cores"] == 12
            assert bridge_cell._short_gpu_name("NVIDIA L4", True) == "L4"
            assert bridge_cell._short_gpu_name("Tesla T4", True) == "T4"
            assert bridge_cell._short_gpu_name("NVIDIA A100-SXM4-40GB", True) == "A100"
            assert bridge_cell._short_gpu_name("", False) == "CPU"
            assert hdrs.get("access-control-allow-origin") == "*" or hdrs.get("Access-Control-Allow-Origin") == "*"
            print("[OK] /api/health auth (401/200), CORS, PNA preflight & L4 GPU detection")

            # 3. Validate valid & invalid projects
            code, _, body = _http_req(f"{base}/api/validate", "POST", {"project": sample_project}, auth)
            assert code == 200 and json.loads(body)["valid"] is True
            code, _, _ = _http_req(f"{base}/api/validate", "POST", {"project": {"theme": "cyber_ai", "scenes": []}}, auth)
            assert code == 400
            print("[OK] /api/validate valid & empty rejection")

            # 4. Storyboard preview returns PNG
            code, hdrs, body = _http_req(
                f"{base}/api/preview-storyboard",
                "POST",
                {"project": sample_project, "show_safe_zone": True},
                auth,
            )
            assert code == 200 and body[:8] == b"\x89PNG\r\n\x1a\n", f"Invalid PNG storyboard: code={code}"
            print(f"[OK] /api/preview-storyboard ({len(body)} bytes PNG)")

            # 5. Upload media
            tiny_img = Image.new("RGB", (64, 64), (56, 189, 248))
            ibuf = io.BytesIO()
            tiny_img.save(ibuf, format="PNG")
            code, _, body = _multipart_upload(f"{base}/api/upload-media", "file", "sample.png", ibuf.getvalue(), "image", auth)
            assert code == 200, f"Upload failed: {code} {body}"
            ujson = json.loads(body)
            assert ujson["ok"] is True and os.path.exists(ujson["path"])
            print(f"[OK] /api/upload-media -> {ujson['filename']}")

            # 6. Render job enqueue + poll + download artifacts via ?token=
            code, _, body = _http_req(
                f"{base}/api/render",
                "POST",
                {"project": sample_project, "quality": "draft", "filename": "tes_hana"},
                auth,
            )
            assert code == 200, f"Render start failed: {code} {body}"
            job_id = json.loads(body)["job_id"]
            job = {}
            for _ in range(40):
                time.sleep(0.1)
                c, _, b = _http_req(f"{base}/api/jobs/{job_id}", headers=auth)
                assert c == 200
                job = json.loads(b)
                if job["status"] in ("done", "error", "cancelled"):
                    break
            assert job["status"] == "done", f"Render did not complete: {job}"
            assert job["progress"] == 100.0 and job["result"]["srt_preview"]

            for asset, magic in (("video", b"ftypmp42"), ("srt", b"00:00:"), ("thumbnail", b"\x89PNG")):
                c, _, b = _http_req(f"{base}/api/jobs/{job_id}/{asset}?token={token}")
                assert c == 200 and magic in b, f"Asset {asset} invalid: code={c}"
            print(f"[OK] /api/render -> poll -> /video, /srt, /thumbnail (job={job_id})")

            # 7. Validate Colab .ipynb integrity
            nb_path = os.path.join(ROOT_DIR, "colab", "Hana_Video_Clipper_Colab.ipynb")
            with open(nb_path, "r", encoding="utf-8") as f:
                nb = json.load(f)
            assert len(nb["cells"]) == 11, f"Expected 11 cells, got {len(nb['cells'])}"
            for i, cell in enumerate(nb["cells"]):
                if cell["cell_type"] == "code":
                    src = "".join(cell["source"])
                    cleaned = "\n".join(ln if not ln.lstrip().startswith("!") else "pass" for ln in src.splitlines())
                    ast.parse(cleaned, filename=f"nb_cell_{i}.py")
            print("[OK] colab/Hana_Video_Clipper_Colab.ipynb (11 cells, AST valid)")
            print("\nALL BRIDGE TESTS PASSED!")
        finally:
            srv.should_exit = True
            t.join(timeout=3)


def serve_mock(port: int, token: str) -> None:
    tmpdir = tempfile.mkdtemp(prefix="hana_mock_bridge_")
    app = bridge_cell.create_hana_api_app(make_mock_engine(0.45), api_token=token, output_dir=tmpdir)
    print(f"Hana Mock Colab Bridge listening on http://127.0.0.1:{port} (token={token or 'NONE'})")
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
