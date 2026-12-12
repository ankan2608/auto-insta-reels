"""Generate Instagram Reels word-synced .ass captions and hook overlay."""

from __future__ import annotations

import platform
import re
from pathlib import Path
from typing import Any

from .scriptwriter import ReelScript
from .tts import WordTiming


def _hex_to_ass_bgr(hex_color: str) -> str:
    """Convert #RRGGBB hex string into ASS &H00BBGGRR format."""
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        return "&H0000D4FF"
    rr, gg, bb = cleaned[0:2], cleaned[2:4], cleaned[4:6]
    return f"&H00{bb.upper()}{gg.upper()}{rr.upper()}"


def _fmt_ass_time(seconds: float) -> str:
    """Format seconds as H:MM:SS.cc for ASS subtitles."""
    sec = max(0.0, seconds)
    hrs = int(sec // 3600)
    mins = int((sec % 3600) // 60)
    secs = sec % 60.0
    return f"{hrs}:{mins:02d}:{secs:05.2f}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _chunk_words(words: list[WordTiming], words_per_chunk: int = 2) -> list[list[WordTiming]]:
    """Group spoken words into snappy 1-3 word Reels caption chunks."""
    chunks: list[list[WordTiming]] = []
    current: list[WordTiming] = []
    for word in words:
        current.append(word)
        char_len = sum(len(w.word) for w in current)
        ends_sentence = word.word.endswith((".", "!", "?", ",", "।"))
        if len(current) >= words_per_chunk or char_len >= 16 or ends_sentence:
            chunks.append(current)
            current = []
    if current:
        chunks.append(current)
    return chunks


def write_ass_captions(
    script: ReelScript,
    words: list[WordTiming],
    total_duration: float,
    out_path: Path,
    config: dict[str, Any],
) -> Path:
    """Write a styled 1080x1920 ASS subtitle file with active-word highlights."""
    video_cfg = config.get("video", {})
    width = int(video_cfg.get("width", 1080))
    height = int(video_cfg.get("height", 1920))
    accent_bgr = _hex_to_ass_bgr(video_cfg.get("accent_color_hex", "#FFD400"))
    chunk_size = int(video_cfg.get("caption_words_per_chunk", 2))
    handle = str(video_cfg.get("brand_handle", "")).strip()

    language = str(config.get("language", "en")).strip().lower()
    if language.startswith("hi"):
        font_name = "Nirmala UI" if platform.system() == "Windows" else "Noto Sans Devanagari"
    else:
        font_name = "Arial" if platform.system() == "Windows" else "DejaVu Sans"

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font_name},74,&H00FFFFFF,{accent_bgr},&H000A0A0A,&H80000000,-1,0,0,0,100,100,0,0,1,6,3,2,60,60,470,1
Style: Hook,{font_name},52,&H00111111,&H00111111,{accent_bgr},{accent_bgr},-1,0,0,0,100,100,0,0,3,18,0,8,70,70,220,1
Style: Handle,{font_name},32,&H77FFFFFF,&H77FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,60,60,360,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: list[str] = []

    # Top hook pill for first 3.2 seconds
    if script.hook_banner:
        hook_end = min(3.2, total_duration)
        hook_txt = _escape_ass(script.hook_banner.upper())
        events.append(
            f"Dialogue: 2,{_fmt_ass_time(0.05)},{_fmt_ass_time(hook_end)},Hook,,0,0,0,,"
            f"{{\\fad(150,200)}}{hook_txt}"
        )

    # Subtle brand watermark in safe lower-middle zone
    if handle:
        events.append(
            f"Dialogue: 0,{_fmt_ass_time(0.0)},{_fmt_ass_time(total_duration)},Handle,,0,0,0,,"
            f"{_escape_ass(handle)}"
        )

    # Active-word highlighted captions (strictly non-overlapping)
    chunks = _chunk_words(words, words_per_chunk=chunk_size)
    prev_caption_end = 0.0
    for c_idx, chunk in enumerate(chunks):
        chunk_end_cap = (
            chunks[c_idx + 1][0].start_sec if c_idx + 1 < len(chunks) else total_duration - 0.05
        )
        for w_idx, active_word in enumerate(chunk):
            seg_start = max(prev_caption_end, active_word.start_sec)
            if w_idx + 1 < len(chunk):
                seg_end = max(seg_start + 0.02, chunk[w_idx + 1].start_sec)
            else:
                target_end = max(seg_start + 0.02, active_word.end_sec + 0.18)
                seg_end = max(seg_start + 0.02, min(chunk_end_cap, target_end))
            prev_caption_end = seg_end

            styled_parts: list[str] = []
            for j, token in enumerate(chunk):
                display_word = re.sub(r"[.,;:।]+$", "", token.word) or token.word
                safe = _escape_ass(display_word.upper())
                if j == w_idx:
                    styled_parts.append(
                        f"{{\\c{accent_bgr}\\fscx110\\fscy110}}{safe}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}"
                    )
                else:
                    styled_parts.append(safe)

            line_text = " ".join(styled_parts)
            events.append(
                f"Dialogue: 1,{_fmt_ass_time(seg_start)},{_fmt_ass_time(seg_end)},Caption,,0,0,0,,"
                f"{line_text}"
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path
