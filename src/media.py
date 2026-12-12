"""Visual asset acquisition (Pexels B-roll + built-in motion graphics) and ambient music."""

from __future__ import annotations

import math
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

from .scriptwriter import ScenePlan

ACCENT_PALETTES = {
    "cyan": ((8, 22, 38), (0, 210, 255), (14, 70, 110)),
    "gold": ((26, 20, 8), (255, 208, 0), (110, 74, 12)),
    "emerald": ((8, 28, 20), (16, 220, 140), (14, 90, 62)),
    "crimson": ((30, 10, 16), (255, 72, 98), (115, 22, 42)),
}


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _create_procedural_scene_video(
    scene: ScenePlan,
    scene_idx: int,
    duration_sec: float,
    out_mp4: Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> Path:
    """Render a smooth 30fps animated dark-gradient motion clip with topic card."""
    canvas_w, canvas_h = 1280, 2276
    bg_rgb, accent_rgb, glow_rgb = ACCENT_PALETTES.get(
        scene.accent_color, ACCENT_PALETTES["cyan"]
    )

    # Vertical gradient base with centered radial glow via numpy
    yy, xx = np.mgrid[0:canvas_h, 0:canvas_w].astype(np.float32)
    cy = canvas_h * (0.38 if scene_idx % 2 == 0 else 0.48)
    cx = canvas_w * (0.45 if scene_idx % 2 == 0 else 0.55)
    dist = np.sqrt(((xx - cx) / (canvas_w * 0.65)) ** 2 + ((yy - cy) / (canvas_h * 0.45)) ** 2)
    radial = np.clip(1.0 - dist, 0.0, 1.0) ** 2.2
    vert_grad = np.clip(yy / canvas_h, 0.0, 1.0)

    img_arr = np.zeros((canvas_h, canvas_w, 3), dtype=np.float32)
    for c in range(3):
        base_c = bg_rgb[c] * (1.15 - 0.55 * vert_grad)
        img_arr[:, :, c] = np.clip(base_c + radial * glow_rgb[c] * 1.4, 0, 255)

    img = Image.fromarray(img_arr.astype(np.uint8), mode="RGB").convert("RGBA")
    overlay = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Subtle architectural grid
    grid_color = (accent_rgb[0], accent_rgb[1], accent_rgb[2], 22)
    step = 96
    for gx in range(0, canvas_w, step):
        draw.line([(gx, 0), (gx, canvas_h)], fill=grid_color, width=2)
    for gy in range(0, canvas_h, step):
        draw.line([(0, gy), (canvas_w, gy)], fill=grid_color, width=2)

    # Floating glowing rings/bokeh
    rng = np.random.default_rng(seed=100 + scene_idx * 37)
    for _ in range(16):
        px = int(rng.integers(120, canvas_w - 120))
        py = int(rng.integers(260, canvas_h - 420))
        rad = int(rng.integers(18, 95))
        alpha = int(rng.integers(20, 60))
        draw.ellipse(
            [px - rad, py - rad, px + rad, py + rad],
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], alpha),
            outline=(accent_rgb[0], accent_rgb[1], accent_rgb[2], min(110, alpha + 35)),
            width=2,
        )

    # Center-top visual focal badge for the beat
    card_w, card_h = 840, 250
    card_x0 = (canvas_w - card_w) // 2
    card_y0 = 640
    draw.rounded_rectangle(
        [card_x0, card_y0, card_x0 + card_w, card_y0 + card_h],
        radius=36,
        fill=(10, 14, 24, 175),
        outline=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 210),
        width=4,
    )

    tag_font = _load_font(34)
    label_font = _load_font(54)
    draw.text(
        (canvas_w // 2, card_y0 + 62),
        f"SCENE 0{scene_idx + 1}",
        font=tag_font,
        fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 235),
        anchor="mm",
    )
    draw.text(
        (canvas_w // 2, card_y0 + 150),
        scene.on_screen_label[:26],
        font=label_font,
        fill=(248, 250, 255, 255),
        anchor="mm",
    )

    combined = Image.alpha_composite(img, overlay).convert("RGB")
    bg_png = out_mp4.with_suffix(".png")
    combined.save(bg_png, format="PNG")

    total_frames = max(fps, int(math.ceil(duration_sec * fps)))
    # Smooth slow zoom-in (alternate direction per scene)
    zoom_expr = (
        f"zoom='1.0+0.12*(on/{total_frames})'"
        if scene_idx % 2 == 0
        else f"zoom='1.12-0.12*(on/{total_frames})'"
    )
    vf = (
        f"zoompan={zoom_expr}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={total_frames}:s={width}x{height}:fps={fps},format=yuv420p"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            str(bg_png),
            "-t",
            f"{duration_sec:.3f}",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-an",
            str(out_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return out_mp4


def _download_pexels_clip(
    query: str,
    api_key: str,
    out_raw: Path,
    used_video_ids: set[int],
) -> Path | None:
    """Download a vertical HD MP4 clip from Pexels API."""
    resp = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": api_key},
        params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 6},
        timeout=15,
    )
    resp.raise_for_status()
    videos = resp.json().get("videos", [])
    for vid in videos:
        vid_id = int(vid.get("id", 0))
        if vid_id in used_video_ids:
            continue
        files = vid.get("video_files", [])
        hd_files = [
            f
            for f in files
            if f.get("file_type") == "video/mp4" and int(f.get("height", 0)) >= 1080
        ]
        chosen = (
            min(hd_files, key=lambda f: abs(int(f.get("width", 1080)) - 1080))
            if hd_files
            else next((f for f in files if f.get("file_type") == "video/mp4"), None)
        )
        if not chosen or not chosen.get("link"):
            continue

        with requests.get(chosen["link"], stream=True, timeout=30) as dl:
            dl.raise_for_status()
            with out_raw.open("wb") as fh:
                for chunk in dl.iter_content(chunk_size=65536):
                    if chunk:
                        fh.write(chunk)
        used_video_ids.add(vid_id)
        return out_raw
    return None


def _normalize_broll_clip(
    raw_mp4: Path,
    duration_sec: float,
    out_mp4: Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> Path:
    """Loop/trim and scale/crop stock footage to uniform 1080x1920 with subtle darkening."""
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps},eq=brightness=-0.10:contrast=1.08,format=yuv420p"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-stream_loop",
            "-1",
            "-i",
            str(raw_mp4),
            "-t",
            f"{duration_sec:.3f}",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-an",
            str(out_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return out_mp4


def prepare_scene_clips(
    scenes: list[ScenePlan],
    scene_durations: list[float],
    work_dir: Path,
    config: dict[str, Any],
    pexels_api_key: str = "",
) -> list[Path]:
    """Acquire Pexels vertical clips or procedural motion clips for every scene."""
    video_cfg = config.get("video", {})
    width = int(video_cfg.get("width", 1080))
    height = int(video_cfg.get("height", 1920))
    fps = int(video_cfg.get("fps", 30))
    use_pexels = bool(pexels_api_key and video_cfg.get("prefer_pexels_broll", True))

    clips_dir = work_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    used_video_ids: set[int] = set()
    clip_paths: list[Path] = []

    for idx, (scene, dur) in enumerate(zip(scenes, scene_durations)):
        out_mp4 = clips_dir / f"scene_{idx:02d}.mp4"
        if use_pexels:
            try:
                raw_path = _download_pexels_clip(
                    scene.stock_query,
                    pexels_api_key,
                    clips_dir / f"raw_{idx:02d}.mp4",
                    used_video_ids,
                )
                if raw_path is not None:
                    clip_paths.append(
                        _normalize_broll_clip(raw_path, dur, out_mp4, width, height, fps)
                    )
                    continue
            except Exception as exc:
                print(f"[media] Pexels clip skipped for scene {idx + 1}: {exc}")

        clip_paths.append(
            _create_procedural_scene_video(scene, idx, dur, out_mp4, width, height, fps)
        )

    return clip_paths


def generate_ambient_music(duration_sec: float, out_wav: Path) -> Path:
    """Synthesize copyright-free stereo ambient pad music matching Reel duration."""
    sr = 44100
    n_samples = int(math.ceil(duration_sec * sr))
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False)

    # Gentle 4-chord ambient progression (Dm9 -> Bbmaj7 -> Fmaj7 -> Csus2)
    chords = [
        (146.83, 220.00, 261.63, 329.63),
        (116.54, 174.61, 220.00, 293.66),
        (174.61, 220.00, 261.63, 329.63),
        (130.81, 196.00, 293.66, 392.00),
    ]
    bar_len = max(3.5, duration_sec / 4.0)
    left = np.zeros(n_samples, dtype=np.float32)
    right = np.zeros(n_samples, dtype=np.float32)

    for idx, freqs in enumerate(chords):
        start_t = idx * bar_len
        end_t = (idx + 1) * bar_len
        mask = (t >= start_t) & (t < end_t)
        if not np.any(mask):
            continue
        local_t = t[mask] - start_t
        local_dur = max(0.5, float(local_t[-1]))
        fade = np.minimum(local_t / 0.8, 1.0) * np.minimum((local_dur - local_t) / 0.8, 1.0)
        fade = np.clip(fade, 0.0, 1.0)
        pad_l = np.zeros_like(local_t)
        pad_r = np.zeros_like(local_t)
        for f_idx, freq in enumerate(freqs):
            detune = 1.0 + (0.0025 if f_idx % 2 == 0 else -0.0025)
            pad_l += np.sin(2.0 * math.pi * freq * local_t)
            pad_r += np.sin(2.0 * math.pi * freq * detune * local_t)
        left[mask] += (pad_l / len(freqs)) * fade
        right[mask] += (pad_r / len(freqs)) * fade

    shimmer = 0.82 + 0.18 * np.sin(2.0 * math.pi * 0.25 * t)
    global_fade = np.minimum(t / 0.8, 1.0) * np.minimum(np.maximum(duration_sec - t, 0.0) / 1.5, 1.0)
    stereo = np.stack([left * shimmer * global_fade, right * shimmer * global_fade], axis=1)
    pcm = np.clip(stereo * 0.35 * 32767.0, -32768, 32767).astype(np.int16)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

    return out_wav
