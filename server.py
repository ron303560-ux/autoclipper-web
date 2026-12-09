import html
import io
import json
import mimetypes
import os
import re
import shutil
import socket
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess

from clipper_engine import (
    analyze_audio_energy,
    download_youtube_with_progress,
    fetch_youtube_subtitles,
    get_ffmpeg_exe,
    get_ytdlp_cmd,
    probe_media,
    render_clip_mp4,
    select_smart_clips,
)

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
CLIPS_DIR = DATA_DIR / "clips"
DB_PATH = DATA_DIR / "autoclipper.db"

for folder in (PUBLIC_DIR, DATA_DIR, UPLOADS_DIR, CLIPS_DIR):
    folder.mkdir(parents=True, exist_ok=True)

HOST = os.environ.get("AUTOCLIP_HOST", "0.0.0.0")
PORT = int(os.environ.get("AUTOCLIP_PORT", "8080"))

OWNER_WA_LOCAL = os.environ.get("AUTOCLIP_WA_LOCAL", "089505823008")
OWNER_WA_INTL = os.environ.get("AUTOCLIP_WA_INTL", "6289505823008")

PLANS = [
    {
        "id": "free",
        "name": "Starter Gratis",
        "price_idr": 0,
        "credits_monthly": 20,
        "watermark": True,
        "max_clips_per_video": 3,
        "max_quality": "720p",
        "features": [
            "20 Kredit gratis saat daftar",
            "Maks. 3 auto-clip per video",
            "Ekspor 720p dengan watermark",
            "AI Analisis Audio & Transkrip",
        ],
    },
    {
        "id": "creator",
        "name": "Creator Pro",
        "price_idr": 99000,
        "credits_monthly": 150,
        "watermark": False,
        "max_clips_per_video": 8,
        "max_quality": "1080p",
        "popular": True,
        "features": [
            "150 Kredit / bulan (~30 video)",
            "Tanpa watermark",
            "Ekspor 1080p + Blur BG / Full 9:16",
            "Auto caption viral burned-in & trim editor",
        ],
    },
    {
        "id": "agency",
        "name": "Agency & Clipper Team",
        "price_idr": 249000,
        "credits_monthly": 500,
        "watermark": False,
        "max_clips_per_video": 15,
        "max_quality": "4K",
        "features": [
            "500 Kredit / bulan + antrean prioritas",
            "Batch export hingga 15 klip/video (.zip)",
            "Kualitas maksimal 1080p/4K tanpa watermark",
            "Akses multi-akun tim clipper",
        ],
    },
]

CREDIT_PACKS = [
    {"id": "pack_50", "name": "50 Kredit", "credits": 50, "price_idr": 39000, "bonus": "Hemat 10%"},
    {"id": "pack_150", "name": "150 Kredit", "credits": 150, "price_idr": 99000, "bonus": "Best Value"},
    {"id": "pack_500", "name": "500 Kredit", "credits": 500, "price_idr": 279000, "bonus": "Bonus 50 Kredit"},
]

DB_LOCK = threading.Lock()


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with DB_LOCK:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS account (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                plan_id TEXT NOT NULL,
                credits INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                source_type TEXT NOT NULL,
                source_url TEXT,
                youtube_id TEXT,
                file_path TEXT,
                title TEXT NOT NULL,
                author TEXT,
                thumbnail_url TEXT,
                duration_sec INTEGER NOT NULL,
                aspect_ratio TEXT NOT NULL,
                clip_length TEXT NOT NULL,
                style TEXT NOT NULL,
                credits_used INTEGER NOT NULL,
                status TEXT NOT NULL,
                progress INTEGER NOT NULL,
                status_message TEXT,
                clips_json TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
            """
        )
        existing_job_cols = {r[1] for r in cur.execute("PRAGMA table_info(jobs)").fetchall()}
        for col_name, col_def in {
            "framing": "TEXT NOT NULL DEFAULT 'blur_fit'",
            "caption_style": "TEXT NOT NULL DEFAULT 'hormozi'",
            "clip_count": "INTEGER NOT NULL DEFAULT 0",
            "analysis_summary": "TEXT DEFAULT ''",
            "source_local_path": "TEXT DEFAULT ''",
        }.items():
            if col_name not in existing_job_cols:
                cur.execute(f"ALTER TABLE jobs ADD COLUMN {col_name} {col_def}")

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                item_id TEXT NOT NULL,
                description TEXT NOT NULL,
                amount_idr INTEGER NOT NULL,
                credits_delta INTEGER NOT NULL,
                payment_method TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
            """
        )
        existing_tx_cols = {r[1] for r in cur.execute("PRAGMA table_info(transactions)").fetchall()}
        for col_name, col_def in {
            "invoice_code": "TEXT DEFAULT ''",
            "buyer_name": "TEXT DEFAULT ''",
            "buyer_contact": "TEXT DEFAULT ''",
            "wa_url": "TEXT DEFAULT ''",
        }.items():
            if col_name not in existing_tx_cols:
                cur.execute(f"ALTER TABLE transactions ADD COLUMN {col_name} {col_def}")

        # Recover any interrupted jobs left in queued/processing from prior server run
        stale = cur.execute(
            "SELECT id, clips_json FROM jobs WHERE status IN ('queued', 'processing')"
        ).fetchall()
        for row in stale:
            jid = row["id"]
            clips = json.loads(row["clips_json"] or "[]")
            jdir = CLIPS_DIR / jid
            if clips and jdir.exists():
                for clip in clips:
                    mp4 = jdir / f"{clip['clip_id']}.mp4"
                    if mp4.exists():
                        clip["render_mode"] = "mp4"
                        clip["file_url"] = f"/api/clips/{jid}/{clip['clip_id']}.mp4"
                cur.execute(
                    "UPDATE jobs SET status='completed', progress=100, status_message=?, clips_json=? WHERE id=?",
                    ("Dipulihkan setelah restart server.", json.dumps(clips, ensure_ascii=False), jid),
                )
            else:
                cur.execute(
                    "UPDATE jobs SET status='completed', progress=100, status_message=? WHERE id=?",
                    ("Proses terhenti saat server restart. Silakan buat ulang job.", jid),
                )

        cur.execute("SELECT COUNT(*) FROM account WHERE id = 1")
        if cur.fetchone()[0] == 0:
            now = int(time.time())
            cur.execute(
                "INSERT INTO account (id, name, email, plan_id, credits, created_at) VALUES (1, ?, ?, ?, ?, ?)",
                ("Creator Demo", "creator@clipcuan.id", "free", 25, now),
            )
            cur.execute(
                "INSERT INTO transactions (id, kind, item_id, description, amount_idr, credits_delta, payment_method, status, created_at, invoice_code) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "tx_welcome",
                    "bonus",
                    "welcome_25",
                    "Bonus Kredit Pendaftaran Awal",
                    0,
                    25,
                    "SYSTEM",
                    "PAID",
                    now,
                    "INV-WELCOME",
                ),
            )
        conn.commit()
        conn.close()


def has_binary(name):
    if name == "ffmpeg":
        return get_ffmpeg_exe() is not None
    if name == "yt-dlp":
        return get_ytdlp_cmd() is not None
    return shutil.which(name) is not None


def extract_youtube_id(url: str):
    if not url:
        return None
    url = url.strip()
    patterns = [
        r"(?:v=|/v/|embed/|shorts/|live/)([A-Za-z0-9_-]{11})",
        r"youtu\.be/([A-Za-z0-9_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url
    return None


def fetch_youtube_metadata(url: str, yt_id: str):
    fallback = {
        "youtube_id": yt_id,
        "title": f"Video YouTube ({yt_id})",
        "author": "YouTube Creator",
        "thumbnail_url": f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg",
        "duration_sec": 300,
        "source": "fallback",
    }
    oembed_url = f"https://www.youtube.com/oembed?url={urllib.parse.quote(f'https://www.youtube.com/watch?v={yt_id}', safe='')}&format=json"
    try:
        req = urllib.request.Request(
            oembed_url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AutoClipper/2.1"},
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            fallback["title"] = html.unescape(data.get("title") or fallback["title"])
            fallback["author"] = data.get("author_name") or fallback["author"]
            fallback["thumbnail_url"] = data.get("thumbnail_url") or fallback["thumbnail_url"]
            fallback["source"] = "oembed"
    except Exception:
        pass

    ytdlp_cmd = get_ytdlp_cmd()
    if ytdlp_cmd:
        try:
            proc = subprocess.run(
                [*ytdlp_cmd, "--dump-single-json", "--no-warnings", "--skip-download", f"https://www.youtube.com/watch?v={yt_id}"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                meta = json.loads(proc.stdout)
                fallback["title"] = meta.get("title") or fallback["title"]
                fallback["author"] = meta.get("uploader") or meta.get("channel") or fallback["author"]
                fallback["thumbnail_url"] = meta.get("thumbnail") or fallback["thumbnail_url"]
                if meta.get("duration"):
                    fallback["duration_sec"] = max(12, int(meta["duration"]))
                fallback["source"] = "yt-dlp"
        except Exception:
            pass

    return fallback


def update_job(job_id: str, **fields):
    with DB_LOCK:
        conn = get_db()
        keys = []
        values = []
        for k, v in fields.items():
            keys.append(f"{k} = ?")
            values.append(v)
        values.append(job_id)
        conn.execute(f"UPDATE jobs SET {', '.join(keys)} WHERE id = ?", values)
        conn.commit()
        conn.close()


def _get_plan_config(plan_id: str):
    return next((p for p in PLANS if p["id"] == plan_id), PLANS[0])


def process_job_worker(job_id: str, plan_id: str = "free"):
    with DB_LOCK:
        conn = get_db()
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        conn.close()
    if not row:
        return

    job = dict(row)
    plan_cfg = _get_plan_config(plan_id)
    max_clips = plan_cfg["max_clips_per_video"]
    max_quality = plan_cfg["max_quality"]
    watermark_text = "ClipCuan.ai" if plan_cfg["watermark"] else ""

    job_clip_dir = CLIPS_DIR / job_id
    job_clip_dir.mkdir(parents=True, exist_ok=True)
    clips = json.loads(job.get("clips_json") or "[]")

    try:
        ytdlp_cmd = get_ytdlp_cmd()
        ffmpeg_exe = get_ffmpeg_exe()
        source_video_path = Path(job["file_path"]) if job.get("file_path") else None
        cues = []
        dl_error = ""

        # Stage 1: Fetch YouTube subtitles
        if job["source_type"] == "youtube" and ytdlp_cmd and job.get("youtube_id"):
            update_job(job_id, status="processing", progress=14, status_message="Mengambil transkrip & subtitle YouTube...")
            cues = fetch_youtube_subtitles(job["youtube_id"], job_clip_dir, ytdlp_cmd=ytdlp_cmd)

        # Stage 2: Download YouTube video with live percentage progress (no more 28% freeze!)
        if job["source_type"] == "youtube" and ytdlp_cmd and ffmpeg_exe and job.get("youtube_id"):
            update_job(job_id, status="processing", progress=20, status_message="Memulai unduhan video sumber dari YouTube...")

            def on_dl_progress(pct, msg):
                update_job(job_id, progress=pct, status_message=msg)

            dl_path, dl_error = download_youtube_with_progress(
                yt_id=job["youtube_id"],
                job_clip_dir=job_clip_dir,
                ffmpeg_exe=ffmpeg_exe,
                ytdlp_cmd=ytdlp_cmd,
                max_quality=max_quality,
                progress_cb=on_dl_progress,
            )
            if dl_path and dl_path.exists():
                source_video_path = dl_path

        # Stage 3: Probe actual media & analyze audio energy peaks
        duration_sec = int(job["duration_sec"] or 120)
        has_audio = True
        energy = []
        if source_video_path and source_video_path.exists() and ffmpeg_exe:
            update_job(
                job_id,
                progress=48,
                status_message="Menganalisis energi suara, jeda bicara & momen viral...",
                source_local_path=str(source_video_path),
            )
            media = probe_media(source_video_path, ffmpeg_exe, default_duration=duration_sec)
            duration_sec = media["duration_sec"]
            has_audio = media["has_audio"]
            if has_audio:
                energy = analyze_audio_energy(source_video_path, ffmpeg_exe, duration_sec)
        else:
            update_job(job_id, progress=48, status_message="Menyusun kandidat segmen highlight...")

        # Stage 4: Smart segment selection
        clips = select_smart_clips(
            duration_sec=duration_sec,
            cues=cues,
            energy=energy,
            clip_length=job["clip_length"],
            style=job["style"],
            max_clips=max_clips,
            title=job["title"],
            requested_count=int(job.get("clip_count") or 0),
        )

        summary_parts = []
        if cues:
            summary_parts.append(f"{len(cues)} baris transkrip dianalisis")
        if energy:
            summary_parts.append(f"{len(energy)} detik profil energi audio dipindai")
        if not summary_parts:
            summary_parts.append("Mode analisis heuristik cepat")
        analysis_summary = " • ".join(summary_parts)

        update_job(
            job_id,
            duration_sec=duration_sec,
            progress=58,
            status_message=f"Terpilih {len(clips)} klip terbaik! Memulai render MP4...",
            clips_json=json.dumps(clips, ensure_ascii=False),
            analysis_summary=analysis_summary,
        )

        # Stage 5: Render MP4 clips with smart framing + burned-in captions
        framing = job.get("framing") or "blur_fit"
        caption_style = job.get("caption_style") or "hormozi"

        if source_video_path and source_video_path.exists() and ffmpeg_exe:
            total = max(1, len(clips))
            for idx, clip in enumerate(clips):
                out_path = job_clip_dir / f"{clip['clip_id']}.mp4"
                ok, _err = render_clip_mp4(
                    ffmpeg_exe=ffmpeg_exe,
                    source_path=source_video_path,
                    out_path=out_path,
                    start_sec=clip["start_sec"],
                    duration_sec=clip["duration_sec"],
                    aspect_ratio=job["aspect_ratio"],
                    framing=framing,
                    caption_style=caption_style,
                    cues=clip.get("cues") or cues,
                    hook_banner=clip["title"],
                    watermark_text=watermark_text,
                    max_quality=max_quality,
                    has_audio=has_audio,
                )
                if ok:
                    clip["render_mode"] = "mp4"
                    clip["file_url"] = f"/api/clips/{job_id}/{clip['clip_id']}.mp4"
                else:
                    if job["source_type"] == "upload" and job.get("file_path"):
                        clip["render_mode"] = "browser_clipper"
                        clip["file_url"] = f"/api/uploads/{Path(job['file_path']).name}"
                    else:
                        clip["render_mode"] = "youtube_segment"

                pct = 58 + int(((idx + 1) / total) * 40)
                update_job(
                    job_id,
                    progress=pct,
                    status_message=f"Merender klip {idx + 1}/{total} ({job['aspect_ratio']}, caption {caption_style})...",
                    clips_json=json.dumps(clips, ensure_ascii=False),
                )
        else:
            for clip in clips:
                if job["source_type"] == "upload" and job.get("file_path"):
                    clip["render_mode"] = "browser_clipper"
                    clip["file_url"] = f"/api/uploads/{Path(job['file_path']).name}"
                else:
                    clip["render_mode"] = "youtube_segment"

        mp4_count = sum(1 for c in clips if c.get("render_mode") == "mp4")
        if mp4_count > 0:
            mode_note = f"Selesai! {mp4_count} klip MP4 siap tonton & unduh ({analysis_summary})."
        elif dl_error:
            mode_note = f"Mode preview YouTube ({dl_error[:120]})"
        else:
            mode_note = f"Selesai! {len(clips)} segmen viral siap diputar ({analysis_summary})."

        update_job(
            job_id,
            status="completed",
            progress=100,
            status_message=mode_note,
            clips_json=json.dumps(clips, ensure_ascii=False),
        )
    except Exception as exc:
        update_job(
            job_id,
            status="completed",
            progress=100,
            status_message=f"Selesai dengan catatan ({exc})",
            clips_json=json.dumps(clips, ensure_ascii=False),
        )


def format_job(row):
    item = dict(row)
    item["clips"] = json.loads(item.pop("clips_json", "[]"))
    item["share_download_path"] = f"/dl/{item['id']}"
    return item


def build_share_download_page(job: dict) -> str:
    title = html.escape(job.get("title") or "Hasil Auto-Clip")
    author = html.escape(job.get("author") or "Creator")
    summary = html.escape(job.get("analysis_summary") or job.get("status_message") or "")
    job_id = html.escape(job["id"])
    clips = job.get("clips") or []
    mp4_clips = [c for c in clips if c.get("render_mode") == "mp4" and c.get("file_url")]

    cards_html = []
    for c in clips:
        ctitle = html.escape(c.get("title") or f"Klip #{c.get('index')}")
        chook = html.escape(c.get("hook") or "")
        dur = int(c.get("duration_sec") or 0)
        score = int(c.get("viral_score") or 85)
        furl = c.get("file_url") or ""
        if c.get("render_mode") == "mp4" and furl:
            media_html = f'<video controls preload="metadata" src="{html.escape(furl)}"></video>'
            dl_btn = f'<a class="btn" href="{html.escape(furl)}?download=1">⬇ Download MP4 ({dur}s)</a>'
        else:
            media_html = '<div class="empty">Klip dalam mode preview</div>'
            dl_btn = ""
        cards_html.append(
            f"""
            <article class="card">
              <div class="meta-row">
                <span class="badge">🔥 Skor {score}</span>
                <span class="time">{dur} detik</span>
              </div>
              <h3>#{int(c.get('index', 1))} {ctitle}</h3>
              <p class="hook">{chook}</p>
              {media_html}
              <div class="actions">{dl_btn}</div>
            </article>
            """
        )

    zip_btn = (
        f'<a class="btn btn-zip" href="/api/jobs/{job_id}/download-all">📦 Download Semua Klip (.zip)</a>'
        if mp4_clips
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Download Klip: {title} — ClipCuan.ai</title>
  <style>
    :root {{ --bg:#080b12; --card:#121826; --border:rgba(148,163,184,0.18); --text:#f1f5f9; --muted:#94a3b8; --primary:#10b981; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:Inter,"Segoe UI",system-ui,sans-serif; background:var(--bg); color:var(--text); padding:28px 18px 60px; }}
    .wrap {{ max-width:1060px; margin:0 auto; }}
    .top {{ display:flex; justify-content:space-between; align-items:center; gap:14px; flex-wrap:wrap; margin-bottom:22px; padding-bottom:18px; border-bottom:1px solid var(--border); }}
    h1 {{ margin:0 0 6px; font-size:1.5rem; }}
    .sub {{ color:var(--muted); font-size:0.9rem; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:16px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:16px; padding:16px; display:flex; flex-direction:column; gap:10px; }}
    .meta-row {{ display:flex; justify-content:space-between; align-items:center; }}
    .badge {{ background:rgba(16,185,129,0.18); color:#6ee7b7; padding:3px 10px; border-radius:999px; font-size:0.78rem; font-weight:700; }}
    .time {{ color:#38bdf8; font-size:0.8rem; font-weight:600; }}
    h3 {{ margin:0; font-size:1rem; }}
    .hook {{ margin:0; color:var(--muted); font-size:0.84rem; }}
    video {{ width:100%; max-height:360px; border-radius:10px; background:#000; }}
    .btn {{ display:inline-flex; justify-content:center; align-items:center; padding:10px 14px; border-radius:10px; background:var(--primary); color:#04120c; font-weight:800; text-decoration:none; font-size:0.88rem; }}
    .btn-zip {{ background:#38bdf8; color:#05131c; }}
    .btn-back {{ background:rgba(255,255,255,0.08); color:var(--text); }}
    .top-actions {{ display:flex; gap:10px; flex-wrap:wrap; }}
    .empty {{ padding:30px; text-align:center; color:var(--muted); background:rgba(0,0,0,0.3); border-radius:10px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="top">
      <div>
        <h1>✂️ {title}</h1>
        <div class="sub">{author} • {summary}</div>
      </div>
      <div class="top-actions">
        {zip_btn}
        <a class="btn btn-back" href="/">← Kembali ke Studio</a>
      </div>
    </div>
    <div class="grid">
      {''.join(cards_html) if cards_html else '<div class="empty">Belum ada klip tersedia.</div>'}
    </div>
  </div>
</body>
</html>"""


def format_idr_text(amount: int) -> str:
    return f"Rp {int(amount):,}".replace(",", ".")


def get_lan_ips() -> list:
    ips = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127.") and ip not in ips:
            ips.insert(0, ip)
    except Exception:
        pass
    return ips


def build_project_zip_bytes() -> bytes:
    buf = io.BytesIO()
    include_files = [
        ("server.py", BASE_DIR / "server.py"),
        ("clipper_engine.py", BASE_DIR / "clipper_engine.py"),
        ("public/index.html", PUBLIC_DIR / "index.html"),
        ("public/styles.css", PUBLIC_DIR / "styles.css"),
        ("public/app.js", PUBLIC_DIR / "app.js"),
    ]
    req_txt = "yt-dlp>=2025.1.1\nimageio-ffmpeg>=0.5.1\n"
    start_bat = (
        "@echo off\n"
        "echo Menjalankan ClipCuan Auto-Clipper...\n"
        "pip install -r requirements.txt\n"
        "python server.py\n"
        "pause\n"
    )
    readme_md = (
        "# ClipCuan.ai — Web Auto Clipper\n\n"
        "## Cara Menjalankan\n"
        "1. Install Python 3.10+\n"
        "2. Jalankan `pip install -r requirements.txt`\n"
        "3. Jalankan `python server.py` (atau klik 2x `START.bat`)\n"
        "4. Buka `http://127.0.0.1:8080` di PC atau `http://<IP-LAN-PC>:8080` di HP (satu Wi-Fi).\n"
    )
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, fpath in include_files:
            if fpath.exists():
                zf.write(fpath, arcname=f"autoclipper-web/{arcname}")
        zf.writestr("autoclipper-web/requirements.txt", req_txt)
        zf.writestr("autoclipper-web/START.bat", start_bat)
        zf.writestr("autoclipper-web/README.md", readme_md)
    return buf.getvalue()


class AutoClipHandler(BaseHTTPRequestHandler):
    server_version = "ClipCuanHTTP/2.1"

    def log_message(self, format, *args):
        return

    def send_json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, content: str, status=HTTPStatus.OK):
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def serve_file(self, file_path: Path, download_name: str = None):
        if not file_path.exists() or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return

        mime_type, _ = mimetypes.guess_type(str(file_path))
        if not mime_type:
            mime_type = "application/octet-stream"

        file_size = file_path.stat().st_size
        range_header = self.headers.get("Range")

        if range_header and range_header.startswith("bytes="):
            byte_range = range_header.replace("bytes=", "").split(",")[0].strip()
            start_str, end_str = byte_range.split("-")
            start = int(start_str) if start_str else 0
            end = int(end_str) if end_str else file_size - 1
            end = min(end, file_size - 1)
            if start > end or start >= file_size:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{file_size}")
                self.end_headers()
                return
            chunk_len = end - start + 1
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Type", mime_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
            self.send_header("Content-Length", str(chunk_len))
            if download_name:
                self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
            self.end_headers()
            with open(file_path, "rb") as f:
                f.seek(start)
                remaining = chunk_len
                while remaining > 0:
                    buf = f.read(min(65536, remaining))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    remaining -= len(buf)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(file_size))
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.end_headers()
        with open(file_path, "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            self.send_json({"ok": True, "service": "ClipCuan Auto-Clipper v2.1"})
            return

        if path == "/api/bootstrap":
            with DB_LOCK:
                conn = get_db()
                account = dict(conn.execute("SELECT * FROM account WHERE id = 1").fetchone())
                jobs = [format_job(r) for r in conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 25").fetchall()]
                txs = [dict(r) for r in conn.execute("SELECT * FROM transactions ORDER BY created_at DESC LIMIT 40").fetchall()]
                conn.close()
            total_revenue_idr = sum(t["amount_idr"] for t in txs if t["status"] == "PAID")
            pending_wa_orders = sum(1 for t in txs if t["status"] == "PENDING_WA")
            lan_urls = [f"http://{ip}:{PORT}" for ip in get_lan_ips()]
            self.send_json(
                {
                    "account": account,
                    "plans": PLANS,
                    "credit_packs": CREDIT_PACKS,
                    "jobs": jobs,
                    "transactions": txs,
                    "payment_config": {
                        "owner_wa_local": OWNER_WA_LOCAL,
                        "owner_wa_intl": OWNER_WA_INTL,
                    },
                    "network_info": {
                        "port": PORT,
                        "lan_urls": lan_urls,
                        "project_download_path": "/api/project/download",
                    },
                    "capabilities": {
                        "ffmpeg": has_binary("ffmpeg"),
                        "yt_dlp": has_binary("yt-dlp"),
                        "smart_analyzer": True,
                    },
                    "owner_metrics": {
                        "total_revenue_idr": total_revenue_idr,
                        "total_jobs": len(jobs),
                        "paid_orders": sum(1 for t in txs if t["amount_idr"] > 0 and t["status"] == "PAID"),
                        "pending_wa_orders": pending_wa_orders,
                    },
                }
            )
            return

        if path == "/api/project/download":
            data = build_project_zip_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="ClipCuan_AutoClipper_Web.zip"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/api/jobs":
            with DB_LOCK:
                conn = get_db()
                jobs = [format_job(r) for r in conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 25").fetchall()]
                conn.close()
            self.send_json({"jobs": jobs})
            return

        # Shareable download page for clients/users
        dl_match = re.fullmatch(r"/dl/([^/]+)", path)
        if dl_match:
            job_id = dl_match.group(1)
            with DB_LOCK:
                conn = get_db()
                row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
                conn.close()
            if not row:
                self.send_html("<h1>Halaman download tidak ditemukan</h1>", status=HTTPStatus.NOT_FOUND)
                return
            self.send_html(build_share_download_page(format_job(row)))
            return

        zip_match = re.fullmatch(r"/api/jobs/([^/]+)/download-all", path)
        if zip_match:
            job_id = zip_match.group(1)
            job_dir = (CLIPS_DIR / job_id).resolve()
            if not str(job_dir).startswith(str(CLIPS_DIR.resolve())) or not job_dir.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "Folder klip tidak ditemukan")
                return
            mp4s = sorted(job_dir.glob("clip_*.mp4"))
            if not mp4s:
                self.send_error(HTTPStatus.NOT_FOUND, "Belum ada file MP4 untuk diunduh")
                return
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
                for p in mp4s:
                    zf.write(p, arcname=p.name)
            data = buf.getvalue()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="{job_id}_clips.zip"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path.startswith("/api/jobs/"):
            job_id = path.split("/api/jobs/", 1)[1].strip("/")
            with DB_LOCK:
                conn = get_db()
                row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
                conn.close()
            if not row:
                self.send_json({"error": "Job tidak ditemukan"}, status=HTTPStatus.NOT_FOUND)
                return
            self.send_json({"job": format_job(row)})
            return

        if path.startswith("/api/clips/"):
            rel = path.split("/api/clips/", 1)[1]
            target = (CLIPS_DIR / rel).resolve()
            if not str(target).startswith(str(CLIPS_DIR.resolve())):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            query = urllib.parse.parse_qs(parsed.query)
            dl_name = target.name if query.get("download") == ["1"] else None
            self.serve_file(target, download_name=dl_name)
            return

        if path.startswith("/api/uploads/"):
            filename = os.path.basename(path.split("/api/uploads/", 1)[1])
            target = (UPLOADS_DIR / filename).resolve()
            if not str(target).startswith(str(UPLOADS_DIR.resolve())):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self.serve_file(target)
            return

        if path == "/" or path == "":
            self.serve_file(PUBLIC_DIR / "index.html")
            return

        static_target = (PUBLIC_DIR / path.lstrip("/")).resolve()
        if str(static_target).startswith(str(PUBLIC_DIR.resolve())) and static_target.is_file():
            self.serve_file(static_target)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/jobs/"):
            job_id = path.split("/api/jobs/", 1)[1].strip("/")
            with DB_LOCK:
                conn = get_db()
                conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
                conn.commit()
                conn.close()
            job_dir = (CLIPS_DIR / job_id).resolve()
            if str(job_dir).startswith(str(CLIPS_DIR.resolve())) and job_dir.exists():
                shutil.rmtree(job_dir, ignore_errors=True)
            self.send_json({"ok": True})
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/youtube/info":
            try:
                body = self.read_json_body()
                url = body.get("url", "")
                yt_id = extract_youtube_id(url)
                if not yt_id:
                    self.send_json({"error": "Link YouTube tidak valid. Contoh: https://www.youtube.com/watch?v=..."}, status=HTTPStatus.BAD_REQUEST)
                    return
                meta = fetch_youtube_metadata(url, yt_id)
                self.send_json({"video": meta})
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/upload":
            try:
                raw_name = self.headers.get("X-Filename", "video.mp4")
                safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(raw_name))
                if not safe_name:
                    safe_name = "video.mp4"
                unique_name = f"{uuid.uuid4().hex[:10]}_{safe_name}"
                dest = UPLOADS_DIR / unique_name
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0:
                    self.send_json({"error": "File video kosong"}, status=HTTPStatus.BAD_REQUEST)
                    return
                if length > 500 * 1024 * 1024:
                    self.send_json({"error": "Maksimal ukuran upload 500 MB"}, status=HTTPStatus.BAD_REQUEST)
                    return
                remaining = length
                with open(dest, "wb") as f:
                    while remaining > 0:
                        chunk = self.rfile.read(min(65536, remaining))
                        if not chunk:
                            break
                        f.write(chunk)
                        remaining -= len(chunk)
                media = probe_media(dest, get_ffmpeg_exe(), default_duration=90)
                self.send_json(
                    {
                        "file_id": unique_name,
                        "file_url": f"/api/uploads/{unique_name}",
                        "title": Path(safe_name).stem.replace("_", " "),
                        "duration_sec": media["duration_sec"],
                        "width": media["width"],
                        "height": media["height"],
                    }
                )
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/jobs/create":
            try:
                body = self.read_json_body()
                source_type = body.get("source_type", "youtube")
                aspect_ratio = body.get("aspect_ratio", "9:16")
                clip_length = body.get("clip_length", "medium")
                style = body.get("style", "Podcast")
                framing = body.get("framing", "blur_fit")
                caption_style = body.get("caption_style", "hormozi")
                clip_count = int(body.get("clip_count") or 0)
                credits_cost = 5

                with DB_LOCK:
                    conn = get_db()
                    account = dict(conn.execute("SELECT * FROM account WHERE id = 1").fetchone())
                    if account["credits"] < credits_cost:
                        conn.close()
                        self.send_json(
                            {
                                "error": "Kredit tidak cukup! Top-up paket kredit atau upgrade via WhatsApp (089505823008) untuk lanjut.",
                                "code": "INSUFFICIENT_CREDITS",
                            },
                            status=HTTPStatus.PAYMENT_REQUIRED,
                        )
                        return

                    plan_id = account["plan_id"]
                    yt_id = None
                    source_url = None
                    file_path = None
                    title = body.get("title") or "Video Auto Clip"
                    author = body.get("author") or "Creator"
                    thumbnail_url = body.get("thumbnail_url") or ""
                    duration_sec = int(body.get("duration_sec") or 180)

                    if source_type == "youtube":
                        source_url = body.get("url", "").strip()
                        yt_id = extract_youtube_id(source_url)
                        if not yt_id:
                            conn.close()
                            self.send_json({"error": "Link YouTube tidak valid"}, status=HTTPStatus.BAD_REQUEST)
                            return
                        if not body.get("title"):
                            meta = fetch_youtube_metadata(source_url, yt_id)
                            title = meta["title"]
                            author = meta["author"]
                            thumbnail_url = meta["thumbnail_url"]
                            duration_sec = meta["duration_sec"]
                    elif source_type == "upload":
                        file_id = os.path.basename(body.get("file_id", ""))
                        candidate = UPLOADS_DIR / file_id
                        if not file_id or not candidate.exists():
                            conn.close()
                            self.send_json({"error": "File video upload tidak ditemukan"}, status=HTTPStatus.BAD_REQUEST)
                            return
                        file_path = str(candidate)
                        media = probe_media(candidate, get_ffmpeg_exe(), default_duration=90)
                        duration_sec = int(body.get("duration_sec") or media["duration_sec"])
                    else:
                        conn.close()
                        self.send_json({"error": "Tipe sumber tidak didukung"}, status=HTTPStatus.BAD_REQUEST)
                        return

                    job_id = f"job_{uuid.uuid4().hex[:10]}"
                    now = int(time.time())

                    conn.execute(
                        "UPDATE account SET credits = credits - ? WHERE id = 1",
                        (credits_cost,),
                    )
                    conn.execute(
                        """
                        INSERT INTO jobs (
                            id, source_type, source_url, youtube_id, file_path, title, author,
                            thumbnail_url, duration_sec, aspect_ratio, clip_length, style,
                            credits_used, status, progress, status_message, clips_json, created_at,
                            framing, caption_style, clip_count, analysis_summary, source_local_path
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            job_id,
                            source_type,
                            source_url,
                            yt_id,
                            file_path,
                            title,
                            author,
                            thumbnail_url,
                            duration_sec,
                            aspect_ratio,
                            clip_length,
                            style,
                            credits_cost,
                            "queued",
                            8,
                            "Mempersiapkan analisis AI...",
                            "[]",
                            now,
                            framing,
                            caption_style,
                            clip_count,
                            "",
                            file_path or "",
                        ),
                    )
                    conn.execute(
                        "INSERT INTO transactions (id, kind, item_id, description, amount_idr, credits_delta, payment_method, status, created_at, invoice_code) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            f"tx_{uuid.uuid4().hex[:8]}",
                            "usage",
                            job_id,
                            f"Auto Clip: {title[:40]}",
                            0,
                            -credits_cost,
                            "CREDITS",
                            "PAID",
                            now,
                            job_id.upper(),
                        ),
                    )
                    conn.commit()
                    updated_account = dict(conn.execute("SELECT * FROM account WHERE id = 1").fetchone())
                    job_row = dict(conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())
                    conn.close()

                worker = threading.Thread(target=process_job_worker, args=(job_id, plan_id), daemon=True)
                worker.start()

                self.send_json({"job": format_job(job_row), "account": updated_account}, status=HTTPStatus.CREATED)
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        rerender_match = re.fullmatch(r"/api/jobs/([^/]+)/clips/([^/]+)/rerender", path)
        if rerender_match:
            job_id, clip_id = rerender_match.group(1), rerender_match.group(2)
            try:
                body = self.read_json_body()
                with DB_LOCK:
                    conn = get_db()
                    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
                    account = dict(conn.execute("SELECT * FROM account WHERE id = 1").fetchone())
                    conn.close()
                if not row:
                    self.send_json({"error": "Job tidak ditemukan"}, status=HTTPStatus.NOT_FOUND)
                    return

                job = dict(row)
                clips = json.loads(job["clips_json"])
                clip = next((c for c in clips if c["clip_id"] == clip_id), None)
                if not clip:
                    self.send_json({"error": "Klip tidak ditemukan"}, status=HTTPStatus.NOT_FOUND)
                    return

                start_sec = max(0, int(body.get("start_sec", clip["start_sec"])))
                end_sec = min(int(job["duration_sec"] or 9999), int(body.get("end_sec", clip["end_sec"])))
                if end_sec - start_sec < 3:
                    self.send_json({"error": "Durasi klip minimal 3 detik"}, status=HTTPStatus.BAD_REQUEST)
                    return

                new_title = (body.get("title") or clip["title"]).strip()[:80]
                caption_style = body.get("caption_style") or job.get("caption_style") or "hormozi"
                framing = body.get("framing") or job.get("framing") or "blur_fit"
                custom_caption = (body.get("caption_preview") or "").strip()

                clip["start_sec"] = start_sec
                clip["end_sec"] = end_sec
                clip["duration_sec"] = end_sec - start_sec
                clip["title"] = new_title
                if custom_caption:
                    clip["caption_preview"] = custom_caption

                ffmpeg_exe = get_ffmpeg_exe()
                job_clip_dir = CLIPS_DIR / job_id
                source_path = None
                if job.get("source_local_path") and Path(job["source_local_path"]).exists():
                    source_path = Path(job["source_local_path"])
                elif job.get("file_path") and Path(job["file_path"]).exists():
                    source_path = Path(job["file_path"])
                else:
                    found = [p for p in job_clip_dir.glob("source.*") if not p.name.endswith(".part")]
                    if found:
                        source_path = found[0]

                if not (source_path and ffmpeg_exe):
                    self.send_json({"error": "File video sumber tidak tersedia untuk render ulang"}, status=HTTPStatus.BAD_REQUEST)
                    return

                plan_cfg = _get_plan_config(account["plan_id"])
                watermark_text = "ClipCuan.ai" if plan_cfg["watermark"] else ""
                media = probe_media(source_path, ffmpeg_exe, default_duration=int(job["duration_sec"] or 120))
                out_path = job_clip_dir / f"{clip_id}.mp4"

                cues_to_use = clip.get("cues") or []
                banner_text = custom_caption or new_title

                ok, err = render_clip_mp4(
                    ffmpeg_exe=ffmpeg_exe,
                    source_path=source_path,
                    out_path=out_path,
                    start_sec=start_sec,
                    duration_sec=end_sec - start_sec,
                    aspect_ratio=job["aspect_ratio"],
                    framing=framing,
                    caption_style=caption_style,
                    cues=cues_to_use,
                    hook_banner=banner_text,
                    watermark_text=watermark_text,
                    max_quality=plan_cfg["max_quality"],
                    has_audio=media["has_audio"],
                )
                if not ok:
                    self.send_json({"error": f"Render ulang gagal: {err[-240:]}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                    return

                clip["render_mode"] = "mp4"
                clip["file_url"] = f"/api/clips/{job_id}/{clip_id}.mp4"
                update_job(job_id, clips_json=json.dumps(clips, ensure_ascii=False))

                with DB_LOCK:
                    conn = get_db()
                    updated_row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
                    conn.close()
                self.send_json({"ok": True, "clip": clip, "job": format_job(updated_row)})
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/billing/checkout":
            try:
                body = self.read_json_body()
                kind = body.get("kind")
                item_id = body.get("item_id")
                payment_method = body.get("payment_method", "WHATSAPP_QRIS")
                buyer_name = (body.get("buyer_name") or "Creator").strip()[:60]
                buyer_contact = (body.get("buyer_contact") or "").strip()[:80]
                mode = body.get("mode", "whatsapp")  # "whatsapp" (pending admin confirm) or "demo_instant"
                now = int(time.time())

                with DB_LOCK:
                    conn = get_db()
                    if kind == "plan":
                        plan = next((p for p in PLANS if p["id"] == item_id), None)
                        if not plan:
                            conn.close()
                            self.send_json({"error": "Paket langganan tidak ditemukan"}, status=HTTPStatus.BAD_REQUEST)
                            return
                        desc = f"Langganan {plan['name']} (+{plan['credits_monthly']} Kredit)"
                        amount_idr = plan["price_idr"]
                        credits_delta = plan["credits_monthly"]
                    elif kind == "pack":
                        pack = next((p for p in CREDIT_PACKS if p["id"] == item_id), None)
                        if not pack:
                            conn.close()
                            self.send_json({"error": "Paket kredit tidak ditemukan"}, status=HTTPStatus.BAD_REQUEST)
                            return
                        desc = f"Top-Up {pack['name']}"
                        amount_idr = pack["price_idr"]
                        credits_delta = pack["credits"]
                    else:
                        conn.close()
                        self.send_json({"error": "Jenis transaksi tidak valid"}, status=HTTPStatus.BAD_REQUEST)
                        return

                    invoice_code = f"INV-{uuid.uuid4().hex[:6].upper()}"
                    tx_id = f"tx_{uuid.uuid4().hex[:8]}"
                    wa_msg = (
                        f"Halo Admin ClipCuan.ai, saya mau bayar & aktivasi order berikut:\n"
                        f"• Invoice: {invoice_code}\n"
                        f"• Produk: {desc}\n"
                        f"• Nominal: {format_idr_text(amount_idr)}\n"
                        f"• Metode: {payment_method}\n"
                        f"• Nama: {buyer_name}\n"
                        f"• Kontak: {buyer_contact or '-'}\n\n"
                        f"Mohon info QRIS / rekening untuk saya transfer ya Min!"
                    )
                    wa_url = f"https://wa.me/{OWNER_WA_INTL}?text={urllib.parse.quote(wa_msg)}"

                    # Free plan or demo_instant activates immediately; paid WA order waits for owner confirmation
                    is_instant = (amount_idr == 0) or (mode == "demo_instant")
                    tx_status = "PAID" if is_instant else "PENDING_WA"

                    if is_instant:
                        if kind == "plan":
                            conn.execute(
                                "UPDATE account SET plan_id = ?, credits = credits + ? WHERE id = 1",
                                (item_id, credits_delta),
                            )
                        else:
                            conn.execute(
                                "UPDATE account SET credits = credits + ? WHERE id = 1",
                                (credits_delta,),
                            )

                    conn.execute(
                        """
                        INSERT INTO transactions (
                            id, kind, item_id, description, amount_idr, credits_delta,
                            payment_method, status, created_at, invoice_code, buyer_name, buyer_contact, wa_url
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            tx_id,
                            kind,
                            item_id,
                            desc,
                            amount_idr,
                            credits_delta,
                            payment_method,
                            tx_status,
                            now,
                            invoice_code,
                            buyer_name,
                            buyer_contact,
                            wa_url,
                        ),
                    )
                    conn.commit()
                    tx_row = dict(conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone())
                    account = dict(conn.execute("SELECT * FROM account WHERE id = 1").fetchone())
                    txs = [dict(r) for r in conn.execute("SELECT * FROM transactions ORDER BY created_at DESC LIMIT 40").fetchall()]
                    conn.close()

                self.send_json(
                    {
                        "ok": True,
                        "transaction": tx_row,
                        "invoice_code": invoice_code,
                        "wa_url": wa_url,
                        "wa_message": wa_msg,
                        "owner_wa_local": OWNER_WA_LOCAL,
                        "account": account,
                        "transactions": txs,
                    }
                )
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/billing/confirm":
            try:
                body = self.read_json_body()
                tx_id = body.get("tx_id")
                with DB_LOCK:
                    conn = get_db()
                    tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
                    if not tx:
                        conn.close()
                        self.send_json({"error": "Transaksi tidak ditemukan"}, status=HTTPStatus.NOT_FOUND)
                        return
                    tx = dict(tx)
                    if tx["status"] == "PAID":
                        conn.close()
                        self.send_json({"error": "Transaksi sudah berstatus PAID"}, status=HTTPStatus.BAD_REQUEST)
                        return

                    if tx["kind"] == "plan":
                        conn.execute(
                            "UPDATE account SET plan_id = ?, credits = credits + ? WHERE id = 1",
                            (tx["item_id"], tx["credits_delta"]),
                        )
                    elif tx["kind"] == "pack":
                        conn.execute(
                            "UPDATE account SET credits = credits + ? WHERE id = 1",
                            (tx["credits_delta"],),
                        )
                    conn.execute("UPDATE transactions SET status = 'PAID' WHERE id = ?", (tx_id,))
                    conn.commit()
                    account = dict(conn.execute("SELECT * FROM account WHERE id = 1").fetchone())
                    txs = [dict(r) for r in conn.execute("SELECT * FROM transactions ORDER BY created_at DESC LIMIT 40").fetchall()]
                    conn.close()
                self.send_json({"ok": True, "account": account, "transactions": txs})
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/billing/reject":
            try:
                body = self.read_json_body()
                tx_id = body.get("tx_id")
                with DB_LOCK:
                    conn = get_db()
                    conn.execute("UPDATE transactions SET status = 'CANCELLED' WHERE id = ? AND status = 'PENDING_WA'", (tx_id,))
                    conn.commit()
                    txs = [dict(r) for r in conn.execute("SELECT * FROM transactions ORDER BY created_at DESC LIMIT 40").fetchall()]
                    conn.close()
                self.send_json({"ok": True, "transactions": txs})
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")


def main():
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), AutoClipHandler)
    print(f"ClipCuan Auto-Clipper v2.1 running at http://{HOST}:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
