import array
import html
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path


STYLE_KEYWORDS = {
    "Podcast": [
        "cerita", "jujur", "rahasia", "ternyata", "fakta", "masalah", "kenapa",
        "menurut", "pengalaman", "gila", "serius", "kaget", "story", "truth", "secret", "honestly",
    ],
    "Gaming": [
        "clutch", "kill", "win", "menang", "kalah", "gila", "boom", "combo",
        "ultimate", "rank", "pro", "epic", "bro", "omg", "no way", "insane", "what",
    ],
    "Edukasi": [
        "cara", "tips", "trik", "langkah", "penting", "kesalahan", "hindari",
        "belajar", "paham", "contoh", "rumus", "strategi", "how", "why", "mistake", "learn", "step",
    ],
    "Motivasi": [
        "sukses", "gagal", "bangkit", "disiplin", "mindset", "fokus", "mimpi",
        "uang", "bisnis", "waktu", "berubah", "konsisten", "success", "mindset", "discipline", "never",
    ],
}

HOOK_WORDS = {
    "kenapa", "mengapa", "rahasia", "ternyata", "jangan", "cara", "tips", "trik",
    "fakta", "kesalahan", "penting", "bahaya", "wajib", "stop", "tunggu", "coba",
    "bayangkan", "jujur", "serius", "gila", "kaget", "bukan", "sebenarnya",
    "why", "how", "secret", "truth", "mistake", "never", "stop", "best", "worst",
    "crazy", "actually", "listen", "imagine", "wait", "warning", "hack",
}


def get_ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def get_ytdlp_cmd():
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    try:
        import yt_dlp  # noqa: F401

        return [sys.executable, "-m", "yt_dlp"]
    except Exception:
        return None


def probe_media(file_path: Path, ffmpeg_exe: str = None, default_duration: int = 90):
    """Probe duration, resolution, and audio presence using ffmpeg -i stderr."""
    info = {
        "duration_sec": default_duration,
        "width": 1280,
        "height": 720,
        "has_audio": True,
    }
    ffmpeg_exe = ffmpeg_exe or get_ffmpeg_exe()
    if not ffmpeg_exe or not file_path.exists():
        return info

    try:
        proc = subprocess.run(
            [ffmpeg_exe, "-hide_banner", "-i", str(file_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=12,
        )
        stderr = proc.stderr or ""
        dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
        if dur_match:
            h, m, s = int(dur_match.group(1)), int(dur_match.group(2)), float(dur_match.group(3))
            info["duration_sec"] = max(5, int(round(h * 3600 + m * 60 + s)))

        dim_match = re.search(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})", stderr)
        if dim_match:
            info["width"] = int(dim_match.group(1))
            info["height"] = int(dim_match.group(2))

        info["has_audio"] = "Audio:" in stderr
    except Exception:
        pass
    return info


def _parse_vtt_time(ts: str) -> float:
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return 0.0


def parse_vtt_file(vtt_path: Path):
    """Parse WebVTT file into clean, deduplicated timed cues."""
    if not vtt_path.exists():
        return []
    raw = vtt_path.read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"\r?\n\r?\n", raw)
    cues = []
    time_re = re.compile(
        r"(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})\s*-->\s*(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})"
    )

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        t_idx = next((i for i, ln in enumerate(lines) if time_re.search(ln)), None)
        if t_idx is None:
            continue
        m = time_re.search(lines[t_idx])
        start = _parse_vtt_time(m.group(1))
        end = _parse_vtt_time(m.group(2))
        if end <= start:
            continue

        text_lines = lines[t_idx + 1 :]
        text = " ".join(text_lines)
        # Strip VTT inline tags like <00:00:01.000> or <c>
        text = re.sub(r"<[^>]+>", "", text)
        text = html.unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        if not text or text.startswith("[") and text.endswith("]"):
            continue

        # Deduplicate rolling YouTube auto-captions
        if cues:
            prev = cues[-1]
            if text == prev["text"]:
                prev["end"] = max(prev["end"], end)
                continue
            if prev["text"] in text and len(text) > len(prev["text"]):
                # Keep only the newly appended suffix if overlapping
                suffix = text.replace(prev["text"], "", 1).strip()
                if suffix and (start - prev["start"]) < 4.5:
                    text = suffix
            elif text in prev["text"] and (start - prev["start"]) < 3.0:
                continue

        # Filter super-short phantom overlaps from auto-subs (< 0.18s)
        if end - start < 0.18 and cues:
            continue

        cues.append({"start": round(start, 2), "end": round(end, 2), "text": text})

    return cues


def fetch_youtube_subtitles(yt_id: str, work_dir: Path, ytdlp_cmd=None):
    """Download Indonesian or English subtitles via yt-dlp without downloading video."""
    ytdlp_cmd = ytdlp_cmd or get_ytdlp_cmd()
    if not ytdlp_cmd or not yt_id:
        return []

    sub_dir = work_dir / "subs"
    sub_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        *ytdlp_cmd,
        "--skip-download",
        "--write-sub",
        "--write-auto-sub",
        "--sub-langs",
        "id,id-ID,en,en-US,en-orig",
        "--sub-format",
        "vtt",
        "--no-warnings",
        "-o",
        str(sub_dir / "cap.%(ext)s"),
        f"https://www.youtube.com/watch?v={yt_id}",
    ]
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=25)
    except Exception:
        return []

    vtt_files = sorted(sub_dir.glob("*.vtt"))
    if not vtt_files:
        return []

    # Prefer Indonesian over English, shorter language tag first
    def rank_vtt(p: Path):
        name = p.name.lower()
        if ".id." in name or ".id-id." in name:
            return (0, len(name))
        if ".en." in name or ".en-orig." in name:
            return (1, len(name))
        return (2, len(name))

    vtt_files.sort(key=rank_vtt)
    return parse_vtt_file(vtt_files[0])


def download_youtube_with_progress(
    yt_id: str,
    job_clip_dir: Path,
    ffmpeg_exe: str,
    ytdlp_cmd=None,
    max_quality: str = "720p",
    progress_cb=None,
):
    """Download YouTube video preferring fast H.264 (avc1) with live progress callback."""
    ytdlp_cmd = ytdlp_cmd or get_ytdlp_cmd()
    if not ytdlp_cmd or not yt_id:
        return None, "yt-dlp tidak tersedia"

    dl_template = str(job_clip_dir / "source.%(ext)s")
    h_cap = "1080" if max_quality != "720p" else "720"
    fmt = (
        f"bv*[height<={h_cap}][vcodec^=avc1][ext=mp4]+ba[ext=m4a]/"
        f"bv*[height<={h_cap}][ext=mp4]+ba[ext=m4a]/"
        f"b[height<={h_cap}][ext=mp4]/b"
    )
    cmd = [
        *ytdlp_cmd,
        "--newline",
        "--progress",
        "--no-warnings",
        "--concurrent-fragments",
        "4",
        "--ffmpeg-location",
        ffmpeg_exe,
        "-f",
        fmt,
        "--merge-output-format",
        "mp4",
        "-o",
        dl_template,
        f"https://www.youtube.com/watch?v={yt_id}",
    ]

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )

    dl_re = re.compile(
        r"\[download\]\s+(\d+(?:\.\d+)?)%\s+of\s+([^\s]+)(?:\s+at\s+([^\s]+))?(?:\s+ETA\s+([^\s]+))?"
    )
    last_emit = 0.0
    last_lines = []
    started = time.time()
    max_seconds = 900  # 15 min ceiling for very long podcasts

    try:
        while True:
            if time.time() - started > max_seconds:
                proc.kill()
                return None, "Waktu unduh YouTube melebihi batas 15 menit"
            line = proc.stdout.readline()
            if not line and proc.poll() is not None:
                break
            if not line:
                continue
            stripped = line.strip()
            if stripped:
                last_lines.append(stripped)
                if len(last_lines) > 15:
                    last_lines.pop(0)

            m = dl_re.search(stripped)
            if m and progress_cb:
                now = time.time()
                pct_dl = float(m.group(1))
                if now - last_emit >= 0.7 or pct_dl >= 99.5:
                    last_emit = now
                    size_str = m.group(2)
                    speed_str = m.group(3) or ""
                    eta_str = m.group(4) or ""
                    # Map 0..100% download into 20..44% overall job progress
                    overall = 20 + int((pct_dl / 100.0) * 24)
                    extra = f" • {speed_str}" if speed_str else ""
                    if eta_str and eta_str != "Unknown":
                        extra += f" • ETA {eta_str}"
                    progress_cb(
                        min(44, overall),
                        f"Mengunduh video YouTube ({pct_dl:.0f}% dari {size_str}{extra})...",
                    )
            elif "[Merger]" in stripped and progress_cb:
                progress_cb(45, "Menggabungkan video & audio sumber...")

        rc = proc.wait()
        if rc == 0:
            candidates = [
                p
                for p in job_clip_dir.glob("source.*")
                if not p.name.endswith(".part") and not p.name.endswith(".ytdl")
            ]
            if candidates:
                # Prefer merged source.mp4 if present
                mp4_main = job_clip_dir / "source.mp4"
                return (mp4_main if mp4_main.exists() else candidates[0]), ""
        return None, " | ".join(last_lines[-3:]) or f"yt-dlp exit {rc}"
    except Exception as exc:
        try:
            proc.kill()
        except Exception:
            pass
        return None, str(exc)


def analyze_audio_energy(file_path: Path, ffmpeg_exe: str, duration_sec: int):
    """Compute per-second normalized RMS energy [0..1] using ffmpeg 2kHz PCM output."""
    if not ffmpeg_exe or not file_path or not file_path.exists():
        return []

    sample_rate = 2000
    cmd = [
        ffmpeg_exe,
        "-v",
        "error",
        "-i",
        str(file_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-f",
        "s16le",
        "pipe:1",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        if proc.returncode != 0 or not proc.stdout:
            return []
        raw = proc.stdout
        even_len = len(raw) - (len(raw) % 2)
        if even_len <= 0:
            return []
        samples = array.array("h")
        samples.frombytes(raw[:even_len])

        per_sec = []
        total_samples = len(samples)
        num_secs = max(1, min(duration_sec + 2, (total_samples + sample_rate - 1) // sample_rate))
        for sec in range(num_secs):
            s0 = sec * sample_rate
            s1 = min(total_samples, s0 + sample_rate)
            if s1 <= s0:
                break
            chunk = samples[s0:s1]
            # Stride by 2 for speed (~4000 ops/sec)
            sq_sum = 0.0
            cnt = 0
            for val in chunk[::2]:
                sq_sum += val * val
                cnt += 1
            rms = math.sqrt(sq_sum / max(1, cnt))
            per_sec.append(rms)

        if not per_sec:
            return []
        peak = max(per_sec) or 1.0
        # Use 95th percentile as reference ceiling so single bang doesn't flatten speech
        sorted_vals = sorted(per_sec)
        p95 = sorted_vals[min(len(sorted_vals) - 1, int(len(sorted_vals) * 0.95))] or peak
        norm = [min(1.0, v / max(p95, 1.0)) for v in per_sec]
        return norm
    except Exception:
        return []


def _snap_boundary(target_sec: int, duration_sec: int, cues: list, energy: list, is_start: bool):
    """Snap cut timestamp to nearest sentence boundary or quiet pause within +-3s."""
    lo = max(0, target_sec - 3)
    hi = min(duration_sec, target_sec + 3)

    if cues:
        best_cue_t = None
        best_dist = 999.0
        for c in cues:
            cand = c["start"] if is_start else c["end"]
            if lo <= cand <= hi:
                dist = abs(cand - target_sec)
                if dist < best_dist:
                    best_dist = dist
                    best_cue_t = cand
        if best_cue_t is not None:
            return max(0, min(duration_sec, int(round(best_cue_t))))

    if energy:
        best_sec = target_sec
        best_e = 999.0
        for s in range(max(0, lo), min(len(energy), hi + 1)):
            if energy[s] < best_e:
                best_e = energy[s]
                best_sec = s
        return max(0, min(duration_sec, best_sec))

    return max(0, min(duration_sec, target_sec))


def _make_smart_title(seg_cues: list, style: str, index: int, fallback_title: str, has_energy: bool):
    if seg_cues:
        # Pick the punchiest / hookiest cue from the first half of the segment
        first_half = seg_cues[: max(1, len(seg_cues) // 2)]
        best_line = max(
            first_half,
            key=lambda c: (
                (2 if "?" in c["text"] else 0)
                + sum(1 for w in re.findall(r"\w+", c["text"].lower()) if w in HOOK_WORDS)
                + min(len(c["text"]) / 40.0, 1.5)
            ),
        )["text"]
        clean = best_line.strip(" .,;:-")
        if len(clean) > 54:
            clean = clean[:51].rsplit(" ", 1)[0] + "..."
        if len(clean) >= 8:
            return clean[0].upper() + clean[1:]

    if has_energy:
        labels = {
            "Podcast": f"Momen Energi Tinggi #{index}",
            "Gaming": f"Highlight Aksi & Reaksi #{index}",
            "Edukasi": f"Poin Kunci Penjelasan #{index}",
            "Motivasi": f"Klimaks Pesan Utama #{index}",
        }
        return f"{labels.get(style, 'Highlight Terbaik')} — {fallback_title[:24]}"

    return f"Segmen Pilihan #{index} — {fallback_title[:28]}"


def _score_window(start_s: int, end_s: int, cues: list, energy: list, style: str):
    dur = max(1, end_s - start_s)
    reasons = []

    # 1. Audio energy score (0..1)
    audio_score = 0.5
    if energy and start_s < len(energy):
        win_e = energy[start_s : min(len(energy), end_s)]
        if win_e:
            avg_e = sum(win_e) / len(win_e)
            peak_e = max(win_e)
            diffs = [abs(win_e[i] - win_e[i - 1]) for i in range(1, len(win_e))]
            dyn = (sum(diffs) / len(diffs)) if diffs else 0.0
            active_ratio = sum(1 for v in win_e if v > 0.22) / len(win_e)
            audio_score = min(1.0, 0.42 * avg_e + 0.28 * peak_e + 0.15 * min(1.0, dyn * 3.0) + 0.15 * active_ratio)
            if peak_e > 0.78 and dyn > 0.1:
                reasons.append("Lonjakan audio & ekspresi kuat")
            elif active_ratio > 0.72:
                reasons.append("Alur bicara padat tanpa jeda kosong")

    # 2. Transcript hook & semantic score (0..1)
    seg_cues = [c for c in cues if c["end"] > start_s and c["start"] < end_s]
    text_score = 0.0
    if seg_cues:
        full_text = " ".join(c["text"] for c in seg_cues)
        words = re.findall(r"\w+", full_text.lower())
        wps = len(words) / dur
        # Ideal spoken pace: 1.8 - 3.6 words/sec
        pace_score = max(0.0, 1.0 - abs(wps - 2.6) / 2.6)

        opening_text = " ".join(c["text"] for c in seg_cues if c["start"] < start_s + 6).lower()
        opening_words = set(re.findall(r"\w+", opening_text))
        hook_hits = len(opening_words & HOOK_WORDS)
        has_question = "?" in opening_text or "?" in full_text
        has_numbers = bool(re.search(r"\b\d+\b", opening_text))

        style_words = set(STYLE_KEYWORDS.get(style, []))
        style_hits = len(set(words) & style_words)

        hook_bonus = min(1.0, hook_hits * 0.28 + (0.25 if has_question else 0.0) + (0.18 if has_numbers else 0.0))
        style_bonus = min(1.0, style_hits * 0.2)
        text_score = min(1.0, 0.40 * pace_score + 0.38 * hook_bonus + 0.22 * style_bonus)

        if has_question or hook_hits > 0:
            reasons.append("Kalimat hook kuat di 5 detik awal")
        if style_hits > 0:
            reasons.append(f"Topik sangat cocok dengan gaya {style}")

    if cues:
        combined = 0.45 * audio_score + 0.55 * text_score
    elif energy:
        combined = audio_score
    else:
        combined = 0.5

    if not reasons:
        reasons.append("Retensi stabil & komposisi durasi ideal")

    viral_score = int(round(74 + min(0.99, combined) * 24))
    return combined, viral_score, seg_cues, " • ".join(reasons[:2])


def select_smart_clips(
    duration_sec: int,
    cues: list,
    energy: list,
    clip_length: str,
    style: str,
    max_clips: int,
    title: str,
    requested_count: int = 0,
):
    """Analyze video transcript + audio RMS energy to pick best viral segments."""
    length_map = {
        "short": (15, 28),
        "medium": (30, 50),
        "long": (55, 85),
    }
    min_len, max_len = length_map.get(clip_length, (30, 50))
    target_len = int((min_len + max_len) / 2)
    duration_sec = max(12, int(duration_sec))

    analysis_method = "transcript+audio" if (cues and energy) else ("audio_energy" if energy else ("transcript" if cues else "heuristic"))

    if duration_sec <= min_len + 4:
        seg_cues = [c for c in cues if c["end"] > 0 and c["start"] < duration_sec]
        clip_title = _make_smart_title(seg_cues, style, 1, title, bool(energy))
        caption_preview = " ".join(c["text"] for c in seg_cues[:4]) if seg_cues else f"Highlight penuh dari {title[:45]}"
        return [
            {
                "index": 1,
                "clip_id": "clip_1",
                "title": clip_title,
                "hook": "Video ringkas dengan hook utama sejak detik awal",
                "hook_reason": "Durasi video sudah ideal untuk format pendek",
                "start_sec": 0,
                "end_sec": duration_sec,
                "duration_sec": duration_sec,
                "viral_score": 93,
                "tags": [style, f"{duration_sec}s", analysis_method],
                "caption_preview": caption_preview[:200],
                "cues": seg_cues,
                "analysis_method": analysis_method,
                "render_mode": "preview",
                "file_url": None,
            }
        ]

    # Generate candidate windows every ~5 seconds across video
    step = max(4, min(10, duration_sec // 30))
    candidates = []
    # Skip first 3s intro noise on long videos if possible
    first_start = 3 if duration_sec > 70 else 0
    for s in range(first_start, max(first_start + 1, duration_sec - min_len + 1), step):
        raw_end = min(duration_sec, s + target_len)
        snapped_s = _snap_boundary(s, duration_sec, cues, energy, is_start=True)
        snapped_e = _snap_boundary(raw_end, duration_sec, cues, energy, is_start=False)
        if snapped_e - snapped_s < min_len:
            snapped_e = min(duration_sec, snapped_s + min_len)
        if snapped_e - snapped_s > max_len:
            snapped_e = snapped_s + max_len
        if snapped_e - snapped_s < 10:
            continue

        score, viral_score, seg_cues, reason = _score_window(snapped_s, snapped_e, cues, energy, style)
        candidates.append(
            {
                "start_sec": snapped_s,
                "end_sec": snapped_e,
                "score": score,
                "viral_score": viral_score,
                "seg_cues": seg_cues,
                "reason": reason,
            }
        )

    if not candidates:
        candidates.append(
            {
                "start_sec": 0,
                "end_sec": min(duration_sec, target_len),
                "score": 0.75,
                "viral_score": 88,
                "seg_cues": cues[:8],
                "reason": "Highlight pembuka video",
            }
        )

    # Sort descending by quality score, then pick non-overlapping windows
    candidates.sort(key=lambda c: c["score"], reverse=True)
    desired = max_clips if requested_count <= 0 else min(max_clips, requested_count)
    desired = min(desired, max(1, duration_sec // max(12, min_len)))

    chosen = []
    for cand in candidates:
        # Ensure at least 75% separation from already picked segments
        overlap = False
        for picked in chosen:
            inter = max(0, min(cand["end_sec"], picked["end_sec"]) - max(cand["start_sec"], picked["start_sec"]))
            if inter > 4:
                overlap = True
                break
        if not overlap:
            chosen.append(cand)
        if len(chosen) >= desired:
            break

    # Sort chosen clips by viral_score descending so #1 is the best clip!
    chosen.sort(key=lambda c: c["viral_score"], reverse=True)

    clips = []
    for idx, item in enumerate(chosen, start=1):
        seg_cues = item["seg_cues"]
        dur = item["end_sec"] - item["start_sec"]
        clip_title = _make_smart_title(seg_cues, style, idx, title, bool(energy))
        excerpt = " ".join(c["text"] for c in seg_cues[:5]).strip()
        if not excerpt:
            excerpt = f"Segmen energi tinggi ({item['reason']})"
        if len(excerpt) > 220:
            excerpt = excerpt[:217].rsplit(" ", 1)[0] + "..."

        style_tags = {
            "Podcast": "#podcastindonesia #podcastclips #fyp #viralindonesia",
            "Gaming": "#gamingindonesia #clutch #fyp #shortsgaming",
            "Edukasi": "#edukasi #tipsbermanfaat #belajar #fyp",
            "Motivasi": "#motivasi #mindset #selfimprovement #fyp",
        }
        social_caption = f"{clip_title}\n\n{excerpt}\n\n{style_tags.get(style, '#fyp #autoclip #reels')}"

        clips.append(
            {
                "index": idx,
                "clip_id": f"clip_{idx}",
                "title": clip_title,
                "hook": item["reason"],
                "hook_reason": item["reason"],
                "start_sec": item["start_sec"],
                "end_sec": item["end_sec"],
                "duration_sec": dur,
                "viral_score": item["viral_score"],
                "tags": [style, f"{dur}s", "AI Audio+Teks" if cues else "AI Audio Peak"],
                "caption_preview": excerpt,
                "social_caption": social_caption,
                "cues": seg_cues,
                "analysis_method": analysis_method,
                "render_mode": "preview",
                "file_url": None,
            }
        )
    return clips


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def build_ass_file(
    ass_path: Path,
    cues: list,
    clip_start: float,
    clip_end: float,
    caption_style: str,
    width: int,
    height: int,
    hook_banner: str = "",
    watermark_text: str = "",
):
    """Generate ASS subtitle file with punchy chunked captions and optional watermark."""
    if caption_style == "none" and not watermark_text:
        return False

    # Scale font sizes proportionally to PlayRes
    cap_font = max(32, int(height * 0.044)) if height > width else max(28, int(height * 0.048))
    wm_font = max(20, int(height * 0.022))

    if caption_style == "hormozi":
        cap_style_line = (
            f"Style: Caption,Arial,{cap_font},&H0000EAFF,&H00FFFFFF,&H00000000,&HAA000000,"
            f"-1,0,0,0,100,100,0,0,1,4,2,2,40,40,{int(height * 0.16)},1"
        )
    else:
        cap_style_line = (
            f"Style: Caption,Arial,{int(cap_font * 0.86)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,"
            f"-1,0,0,0,100,100,0,0,3,2,0,2,40,40,{int(height * 0.12)},1"
        )

    wm_style_line = (
        f"Style: Watermark,Arial,{wm_font},&H55FFFFFF,&H55FFFFFF,&H88000000,&H00000000,"
        f"-1,0,0,0,100,100,0,0,1,2,0,9,24,24,24,1"
    )

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        cap_style_line,
        wm_style_line,
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    has_events = False

    if watermark_text:
        dur_str = _fmt_ass_time(max(1.0, clip_end - clip_start))
        lines.append(
            f"Dialogue: 2,0:00:00.00,{dur_str},Watermark,,0,0,0,,{_escape_ass_text(watermark_text)}"
        )
        has_events = True

    if caption_style != "none":
        rel_cues = []
        for c in cues or []:
            cs = max(clip_start, float(c["start"]))
            ce = min(clip_end, float(c["end"]))
            if ce - cs < 0.15:
                continue
            rel_cues.append((cs - clip_start, ce - clip_start, c["text"]))

        # Chunk long lines into snappy 3-5 word TikTok/Reels phrases
        chunk_size = 4 if caption_style == "hormozi" else 7
        for rs, re_t, txt in rel_cues:
            words = txt.split()
            if not words:
                continue
            chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
            span = max(0.3, re_t - rs)
            per = span / len(chunks)
            for idx, ch in enumerate(chunks):
                t0 = rs + idx * per
                t1 = rs + (idx + 1) * per
                if caption_style == "hormozi":
                    ch = ch.upper()
                lines.append(
                    f"Dialogue: 1,{_fmt_ass_time(t0)},{_fmt_ass_time(t1)},Caption,,0,0,0,,{_escape_ass_text(ch)}"
                )
                has_events = True

        # If no transcript cues exist, show a crisp opening hook caption for first 4 seconds
        if not rel_cues and hook_banner:
            show_end = min(4.2, max(1.5, clip_end - clip_start))
            txt = hook_banner.upper() if caption_style == "hormozi" else hook_banner
            lines.append(
                f"Dialogue: 1,0:00:00.20,{_fmt_ass_time(show_end)},Caption,,0,0,0,,{_escape_ass_text(txt)}"
            )
            has_events = True

    if not has_events:
        return False

    ass_path.write_text("\n".join(lines), encoding="utf-8")
    return True


def render_clip_mp4(
    ffmpeg_exe: str,
    source_path: Path,
    out_path: Path,
    start_sec: float,
    duration_sec: float,
    aspect_ratio: str = "9:16",
    framing: str = "blur_fit",
    caption_style: str = "hormozi",
    cues: list = None,
    hook_banner: str = "",
    watermark_text: str = "",
    max_quality: str = "720p",
    has_audio: bool = True,
):
    """Render a crisp MP4 clip with smart framing, audio normalization, and burned-in ASS captions."""
    high_res = max_quality in ("1080p", "4K")
    if aspect_ratio == "9:16":
        out_w, out_h = (1080, 1920) if high_res else (720, 1280)
    elif aspect_ratio == "1:1":
        out_w, out_h = (1080, 1080) if high_res else (720, 720)
    else:
        out_w, out_h = (1920, 1080) if high_res else (1280, 720)

    ass_name = f"{out_path.stem}.ass"
    ass_path = out_path.parent / ass_name
    has_ass = build_ass_file(
        ass_path=ass_path,
        cues=cues or [],
        clip_start=float(start_sec),
        clip_end=float(start_sec) + float(duration_sec),
        caption_style=caption_style,
        width=out_w,
        height=out_h,
        hook_banner=hook_banner,
        watermark_text=watermark_text,
    )

    # Build filtergraph
    if aspect_ratio == "9:16" and framing == "blur_fit":
        # Blurred full-height background + crisp centered foreground (zero content cropped!)
        fg = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},boxblur=20:3,eq=brightness=-0.10[bgb];"
            f"[fg]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fgscaled];"
            f"[bgb][fgscaled]overlay=(W-w)/2:(H-h)/2"
        )
        if has_ass:
            fg += f",ass={ass_name}[vout]"
        else:
            fg += "[vout]"
        cmd = [
            ffmpeg_exe,
            "-y",
            "-ss",
            str(start_sec),
            "-i",
            str(source_path.resolve()),
            "-t",
            str(duration_sec),
            "-filter_complex",
            fg,
            "-map",
            "[vout]",
        ]
        if has_audio:
            cmd.extend(["-map", "0:a?", "-af", "dynaudnorm=f=150:g=15"])
    else:
        if aspect_ratio == "9:16":
            vf = f"crop='min(iw,ih*9/16)':'ih',scale={out_w}:{out_h}:force_original_aspect_ratio=decrease,pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2"
        elif aspect_ratio == "1:1":
            vf = f"crop='min(iw,ih)':'min(iw,ih)',scale={out_w}:{out_h}"
        else:
            vf = f"scale={out_w}:{out_h}:force_original_aspect_ratio=decrease,pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2"
        if has_ass:
            vf += f",ass={ass_name}"
        cmd = [
            ffmpeg_exe,
            "-y",
            "-ss",
            str(start_sec),
            "-i",
            str(source_path.resolve()),
            "-t",
            str(duration_sec),
            "-vf",
            vf,
        ]
        if has_audio:
            cmd.extend(["-af", "dynaudnorm=f=150:g=15"])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "21",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(out_path.name),
        ]
    )

    proc = subprocess.run(
        cmd,
        cwd=str(out_path.parent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    return proc.returncode == 0 and out_path.exists(), proc.stderr
