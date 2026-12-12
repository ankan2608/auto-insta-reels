"""Free neural TTS synthesis with word-level timestamps and scene alignment."""

from __future__ import annotations

import asyncio
import math
import re
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import edge_tts
import numpy as np

from .scriptwriter import ReelScript

TICKS_PER_SECOND = 10_000_000.0


@dataclass
class WordTiming:
    """Single word timing entry in seconds."""

    word: str
    start_sec: float
    end_sec: float


@dataclass
class SceneTiming:
    """Time span in seconds for a single Reel scene."""

    index: int
    start_sec: float
    end_sec: float
    duration_sec: float


@dataclass
class VoiceTrack:
    """Synthesized narration audio alongside word and scene timings."""

    audio_path: Path
    duration_sec: float
    words: list[WordTiming]
    scenes: list[SceneTiming]


def _probe_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


async def _run_edge_tts(
    text: str,
    out_audio: Path,
    voice: str,
    rate: str,
    pitch: str,
) -> list[WordTiming]:
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        boundary="WordBoundary",
    )
    words: list[WordTiming] = []
    out_audio.parent.mkdir(parents=True, exist_ok=True)
    with out_audio.open("wb") as audio_file:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_file.write(chunk["data"])
            elif ctype == "WordBoundary":
                start_sec = float(chunk["offset"]) / TICKS_PER_SECOND
                dur_sec = max(0.08, float(chunk["duration"]) / TICKS_PER_SECOND)
                word_text = str(chunk.get("text", "")).strip()
                if word_text:
                    words.append(
                        WordTiming(
                            word=word_text,
                            start_sec=start_sec,
                            end_sec=start_sec + dur_sec,
                        )
                    )
    return words


def _estimate_word_timings(text: str, total_duration: float) -> list[WordTiming]:
    """Fallback proportional word timings when WordBoundary events are unavailable."""
    tokens = [t for t in re.split(r"\s+", text.strip()) if t]
    if not tokens:
        return []
    weights = [max(2, len(re.sub(r"[^a-zA-Z0-9]", "", tok))) for tok in tokens]
    total_w = float(sum(weights))
    usable_dur = max(1.0, total_duration - 0.35)
    cursor = 0.12
    timings: list[WordTiming] = []
    for tok, w in zip(tokens, weights):
        dur = usable_dur * (w / total_w)
        timings.append(WordTiming(word=tok, start_sec=cursor, end_sec=cursor + dur))
        cursor += dur
    return timings


def _generate_mock_voice_wav(text: str, out_wav: Path) -> tuple[float, list[WordTiming]]:
    """Generate soft rhythmic placeholder audio + estimated timings for offline dry tests."""
    tokens = [t for t in re.split(r"\s+", text.strip()) if t]
    duration = max(12.0, round(len(tokens) / 2.6 + 0.8, 2))
    sample_rate = 24000
    t = np.linspace(0.0, duration, int(sample_rate * duration), endpoint=False)
    # Soft rhythmic tone envelope so downstream mixing/ffprobe validates real audio
    envelope = 0.5 + 0.5 * np.sin(2.0 * math.pi * 2.5 * t)
    wave_data = (0.04 * envelope * np.sin(2.0 * math.pi * 220.0 * t)).astype(np.float32)
    pcm = np.clip(wave_data * 32767.0, -32768, 32767).astype(np.int16)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())

    return duration, _estimate_word_timings(text, duration)


def _align_scenes(
    script: ReelScript,
    words: list[WordTiming],
    total_duration: float,
) -> list[SceneTiming]:
    """Map each scene's spoken segment sequentially onto word timestamps."""
    scene_word_counts = [
        max(1, len([w for w in re.split(r"\s+", s.spoken_segment.strip()) if w]))
        for s in script.scenes
    ]
    total_scene_words = sum(scene_word_counts)

    if not words:
        cursor = 0.0
        result: list[SceneTiming] = []
        for idx, count in enumerate(scene_word_counts):
            dur = total_duration * (count / total_scene_words)
            end = total_duration if idx == len(scene_word_counts) - 1 else cursor + dur
            result.append(SceneTiming(idx, cursor, end, end - cursor))
            cursor = end
        return result

    result = []
    word_idx = 0
    prev_end = 0.0
    n_words = len(words)

    for idx, count in enumerate(scene_word_counts):
        if idx == len(scene_word_counts) - 1:
            end_sec = total_duration
        else:
            # Proportional index protects against minor punctuation tokenization diffs
            target_ratio = sum(scene_word_counts[: idx + 1]) / total_scene_words
            target_idx = min(n_words - 1, max(word_idx, round(target_ratio * n_words) - 1))
            next_start = (
                words[target_idx + 1].start_sec
                if target_idx + 1 < n_words
                else total_duration
            )
            end_sec = max(
                prev_end + 1.2,
                (words[target_idx].end_sec + next_start) / 2.0,
            )
            end_sec = min(end_sec, total_duration - 1.2 * (len(scene_word_counts) - 1 - idx))
            word_idx = target_idx + 1

        result.append(
            SceneTiming(
                index=idx,
                start_sec=prev_end,
                end_sec=end_sec,
                duration_sec=max(1.0, end_sec - prev_end),
            )
        )
        prev_end = end_sec

    return result


def synthesize_voice(
    script: ReelScript,
    out_dir: Path,
    config: dict[str, Any],
    mock: bool = False,
) -> VoiceTrack:
    """Synthesize narration audio and align words and scenes."""
    narration = script.narration
    tts_cfg = config.get("tts", {})
    voice = tts_cfg.get("voice", "en-US-AndrewMultilingualNeural")
    rate = tts_cfg.get("rate", "+4%")
    pitch = tts_cfg.get("pitch", "+0Hz")

    if mock:
        out_wav = out_dir / "voice.wav"
        duration, words = _generate_mock_voice_wav(narration, out_wav)
        scenes = _align_scenes(script, words, duration)
        return VoiceTrack(audio_path=out_wav, duration_sec=duration, words=words, scenes=scenes)

    raw_mp3 = out_dir / "voice_raw.mp3"
    padded_wav = out_dir / "voice.wav"
    try:
        words = asyncio.run(_run_edge_tts(narration, raw_mp3, voice, rate, pitch))
        # Pad 0.45s clean tail and convert to uniform 48kHz mono WAV
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(raw_mp3),
                "-af",
                "apad=pad_dur=0.45",
                "-ar",
                "48000",
                "-ac",
                "1",
                str(padded_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        duration = _probe_audio_duration(padded_wav)
        if not words:
            words = _estimate_word_timings(narration, duration)
        scenes = _align_scenes(script, words, duration)
        return VoiceTrack(audio_path=padded_wav, duration_sec=duration, words=words, scenes=scenes)
    except Exception as exc:
        print(f"[tts] edge-tts unavailable ({exc}); falling back to local mock voice timing.")
        duration, words = _generate_mock_voice_wav(narration, padded_wav)
        scenes = _align_scenes(script, words, duration)
        return VoiceTrack(audio_path=padded_wav, duration_sec=duration, words=words, scenes=scenes)
