"""End-to-end automated Instagram Reels pipeline entrypoint."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .captions import write_ass_captions
from .config import OUTPUT_DIR, load_config, load_history, load_secrets, save_history
from .instagram_publisher import publish_reel
from .media import generate_ambient_music, prepare_scene_clips
from .renderer import render_reel
from .research import normalize_text, research_topics
from .scriptwriter import generate_reel_script
from .tts import synthesize_voice


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Automated $0 Instagram Reels pipeline")
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Offline dry test using curated topic, template script, and procedural media.",
    )
    parser.add_argument(
        "--render-only",
        action="store_true",
        help="Research, script, and render MP4 locally without posting to Instagram.",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish the rendered Reel to Instagram via Meta Graph API.",
    )
    parser.add_argument(
        "--topic",
        type=str,
        default="",
        help="Optional custom topic override instead of automatic research.",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=OUTPUT_DIR / "latest",
        help="Directory to write generated assets and final reel.mp4.",
    )
    parser.add_argument(
        "--no-history",
        action="store_true",
        help="Do not write to data/history.json (useful for test renders).",
    )
    return parser.parse_args()


def _record_history(
    history: dict[str, Any],
    source_url: str,
    source_title: str,
    reel_title: str,
    publish_info: dict[str, Any] | None,
) -> None:
    if source_url and source_url not in history["used_urls"]:
        history["used_urls"].append(source_url)
    norm_title = normalize_text(source_title)
    existing_norms = {normalize_text(t) for t in history["used_titles"]}
    if source_title and norm_title not in existing_norms:
        history["used_titles"].append(source_title)

    history["posts"].append(
        {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "reel_title": reel_title,
            "source_title": source_title,
            "source_url": source_url,
            "published": bool(publish_info),
            "instagram": publish_info or {},
        }
    )
    # Keep lists bounded cleanly
    history["used_urls"] = history["used_urls"][-500:]
    history["used_titles"] = history["used_titles"][-500:]
    history["posts"] = history["posts"][-200:]


def main() -> int:
    args = parse_args()
    config = load_config()
    secrets = load_secrets()
    history = load_history()

    work_dir: Path = args.work_dir
    work_dir.mkdir(parents=True, exist_ok=True)
    topic = args.topic.strip() or secrets.custom_topic

    print("[1/6] Researching fresh topics...")
    candidates = research_topics(config, history, custom_topic=topic, mock=args.mock)
    print(f"      Found {len(candidates)} candidate(s); top: {candidates[0].title}")

    print("[2/6] Generating Reel script and visual plan...")
    script = generate_reel_script(
        candidates=candidates,
        config=config,
        api_key=secrets.gemini_api_key,
        mock=args.mock,
    )
    print(f"      Title: {script.title} ({len(script.scenes)} scenes)")

    print("[3/6] Synthesizing voiceover and word timestamps...")
    voice_track = synthesize_voice(script, work_dir, config, mock=args.mock)
    print(
        f"      Duration: {voice_track.duration_sec:.2f}s "
        f"({len(voice_track.words)} word timings)"
    )

    print("[4/6] Writing word-synced ASS captions and preparing visuals/music...")
    ass_path = write_ass_captions(
        script=script,
        words=voice_track.words,
        total_duration=voice_track.duration_sec,
        out_path=work_dir / "captions.ass",
        config=config,
    )
    scene_durations = [s.duration_sec for s in voice_track.scenes]
    scene_clips = prepare_scene_clips(
        scenes=script.scenes,
        scene_durations=scene_durations,
        work_dir=work_dir,
        config=config,
        pexels_api_key="" if args.mock else secrets.pexels_api_key,
    )
    music_wav = generate_ambient_music(voice_track.duration_sec, work_dir / "music.wav")

    print("[5/6] Rendering 1080x1920 Reel MP4...")
    out_mp4 = work_dir / "reel.mp4"
    out_cover = work_dir / "cover.jpg"
    render_info = render_reel(
        scene_clips=scene_clips,
        voice_audio=voice_track.audio_path,
        music_audio=music_wav,
        ass_path=ass_path,
        duration_sec=voice_track.duration_sec,
        out_mp4=out_mp4,
        out_cover=out_cover,
        work_dir=work_dir,
        config=config,
    )
    print(
        f"      Rendered {render_info['width']}x{render_info['height']} "
        f"{render_info['duration_sec']}s ({render_info['size_mb']} MB) -> {out_mp4}"
    )

    full_caption = script.full_instagram_caption()
    (work_dir / "caption.txt").write_text(full_caption + "\n", encoding="utf-8")

    should_publish = (args.publish or secrets.auto_publish) and not (args.render_only or args.mock)
    publish_info: dict[str, Any] | None = None

    if should_publish:
        if not secrets.ig_access_token and not secrets.make_webhook_url:
            raise RuntimeError(
                "Publishing requested, but neither IG_ACCESS_TOKEN nor MAKE_WEBHOOK_URL is configured."
            )
        print("[6/6] Publishing Reel to Instagram...")
        publish_info = publish_reel(
            video_path=out_mp4,
            caption=full_caption,
            ig_user_id=secrets.ig_user_id,
            access_token=secrets.ig_access_token,
            config=config,
            make_webhook_url=secrets.make_webhook_url,
        )
    else:
        print("[6/6] Skipping Instagram upload (render-only / mock mode).")

    metadata = {
        "script": script.model_dump(),
        "caption_full": full_caption,
        "render": render_info,
        "publish": publish_info,
    }
    (work_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    if not args.mock and not args.no_history:
        _record_history(
            history=history,
            source_url=script.source_url,
            source_title=script.source_title,
            reel_title=script.title,
            publish_info=publish_info,
        )
        save_history(history)
        print("[done] Updated data/history.json.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
