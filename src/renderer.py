"""FFmpeg Reel editor: stitch clips, burn captions + progress bar, mix audio, export MP4."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


def _escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape local path for FFmpeg libass filter on both Windows and Linux."""
    posix = path.resolve().as_posix()
    # Escape drive colon on Windows (C:/... -> C\\:/...)
    return posix.replace(":", "\\:")


def render_reel(
    scene_clips: list[Path],
    voice_audio: Path,
    music_audio: Path,
    ass_path: Path,
    duration_sec: float,
    out_mp4: Path,
    out_cover: Path,
    work_dir: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Assemble final 1080x1920 H.264/AAC Instagram Reel and validate via ffprobe."""
    video_cfg = config.get("video", {})
    width = int(video_cfg.get("width", 1080))
    fps = int(video_cfg.get("fps", 30))
    music_vol = float(video_cfg.get("music_volume", 0.12))
    accent_hex = str(video_cfg.get("accent_color_hex", "#FFD400")).lstrip("#")

    concat_list = work_dir / "concat.txt"
    lines = [f"file '{clip.resolve().as_posix()}'" for clip in scene_clips]
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

    stitched_mp4 = work_dir / "stitched.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(stitched_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    ass_escaped = _escape_ffmpeg_filter_path(ass_path)
    filter_complex = (
        f"[0:v]ass='{ass_escaped}',"
        f"drawbox=x=0:y=0:w={width}:h=10:color=0x222222@0.65:t=fill[vbase];"
        f"color=c=0x{accent_hex}@0.95:s={width}x10:r={fps}:d={duration_sec:.3f}[bar];"
        f"[vbase][bar]overlay=x='-W+W*min(1\\,t/{duration_sec:.3f})':y=0:shortest=1,"
        f"format=yuv420p[vout];"
        f"[1:a]aresample=48000,loudnorm=I=-15:TP=-1.5:LRA=9[v];"
        f"[2:a]aresample=48000,volume={music_vol:.3f}[m];"
        "[v][m]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[a]"
    )

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(stitched_mp4),
            "-i",
            str(voice_audio),
            "-i",
            str(music_audio),
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-profile:v",
            "high",
            "-level",
            "4.1",
            "-r",
            str(fps),
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-t",
            f"{duration_sec:.3f}",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg render failed:\n{proc.stderr[-1500:]}")

    # Extract cover image around 1.2s for preview / verification
    cover_ts = min(1.2, max(0.2, duration_sec * 0.1))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{cover_ts:.2f}",
            "-i",
            str(out_mp4),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(out_cover),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    probe_raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(out_mp4),
        ],
        text=True,
    )
    probe = json.loads(probe_raw)
    v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
    a_stream = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    return {
        "path": str(out_mp4),
        "cover": str(out_cover),
        "width": int(v_stream["width"]),
        "height": int(v_stream["height"]),
        "video_codec": v_stream["codec_name"],
        "audio_codec": a_stream["codec_name"],
        "duration_sec": round(float(probe["format"]["duration"]), 2),
        "size_mb": round(int(probe["format"]["size"]) / (1024 * 1024), 2),
    }
