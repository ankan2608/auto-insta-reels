# Automated Instagram Reels ($0 Cloud Pipeline)

Runs **100% in the cloud** on **GitHub Actions** (your PC can stay completely off) and posts directly to Instagram using free APIs—no credit card required.

## What It Does Automatically

1. **Research (`src/research.py`):** Pulls fresh stories from free RSS feeds, Hacker News, and Wikipedia, skipping anything already recorded in `data/history.json`.
2. **Script & Visual Plan (`src/scriptwriter.py`):** Uses the **Gemini API Free Tier** (`google-genai`) to write a 30–40s hook-driven narration, scene visual queries, Instagram caption, and hashtags.
3. **Voiceover & Word Timings (`src/tts.py`):** Generates free neural speech (`edge-tts`) with exact word-level timestamps.
4. **Captions & Video Edit (`src/captions.py`, `src/media.py`, `src/renderer.py`):**
   - Pulls free vertical HD B-roll clips from **Pexels** (optional free key) or renders built-in animated dark-tech motion scenes automatically when no Pexels key is set.
   - Adds copyright-free procedural ambient music, animated top progress bar, hook banner, and word-highlighted `.ass` Reels captions (`1080x1920`, H.264 + AAC).
5. **Auto-Publish (`src/instagram_publisher.py`):** Uploads directly via the official **Meta Instagram Graph API** (`upload_type=resumable` -> `media_publish`).
6. **Cloud Schedule (`.github/workflows/auto_reel.yml`):** Runs daily on GitHub's Ubuntu servers, saves `reel.mp4` as a workflow artifact, and commits `data/history.json` so topics never repeat and the 60-day schedule never expires.

## Customizing Your Page

Edit `config.json` to change:
- `language` (`"hi"` for Hindi/Hinglish or `"en"` for English)
- `niche` and `research.rss_feeds` for any topic (science, finance, true crime, motivation, AI news, etc.)
- `tts.voice` (`"hi-IN-MadhurNeural"` male Hindi, `"hi-IN-SwaraNeural"` female Hindi, or any `edge-tts` voice)
- `video.brand_handle`, `video.accent_color_hex`, and `video.prefer_pexels_broll`
- `.github/workflows/auto_reel.yml` `cron` schedule (default `30 12 * * *` = 6:00 PM IST daily)

## Full Setup Guide

See [SETUP_GUIDE.md](SETUP_GUIDE.md) for click-by-click instructions (no credit card needed).
