"""Configuration and path helpers for the automated Instagram Reels pipeline."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "output"
ASSETS_DIR = ROOT_DIR / "assets"
HISTORY_PATH = DATA_DIR / "history.json"
CONFIG_PATH = ROOT_DIR / "config.json"


@dataclass(frozen=True)
class RuntimeSecrets:
    """Secrets loaded from environment variables."""

    gemini_api_key: str
    ig_user_id: str
    ig_access_token: str
    pexels_api_key: str
    make_webhook_url: str
    auto_publish: bool
    custom_topic: str


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load pipeline configuration from JSON."""
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_secrets() -> RuntimeSecrets:
    """Load API credentials and runtime flags from .env / environment."""
    load_dotenv(ROOT_DIR / ".env")
    return RuntimeSecrets(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        ig_user_id=os.getenv("IG_USER_ID", "").strip(),
        ig_access_token=os.getenv("IG_ACCESS_TOKEN", "").strip(),
        pexels_api_key=os.getenv("PEXELS_API_KEY", "").strip(),
        make_webhook_url=os.getenv("MAKE_WEBHOOK_URL", "").strip(),
        auto_publish=os.getenv("AUTO_PUBLISH", "false").strip().lower() in {"1", "true", "yes"},
        custom_topic=os.getenv("CUSTOM_TOPIC", "").strip(),
    )


def load_history(path: Path = HISTORY_PATH) -> dict[str, Any]:
    """Load topic and post history used for deduplication."""
    if not path.exists():
        return {"used_urls": [], "used_titles": [], "posts": []}
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    data.setdefault("used_urls", [])
    data.setdefault("used_titles", [])
    data.setdefault("posts", [])
    return data


def save_history(history: dict[str, Any], path: Path = HISTORY_PATH) -> None:
    """Persist topic and post history atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(history, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    tmp_path.replace(path)
