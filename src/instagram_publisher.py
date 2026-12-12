"""Free Instagram Reels publishing via Instagram Login API, Facebook Graph API, or Webhook."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import requests


def _upload_to_temp_host(video_path: Path) -> str:
    """Upload MP4 to a 1-hour self-expiring host so Meta/Make can fetch video_url."""
    errors: list[str] = []

    # 1. litterbox.catbox.moe (1h expiry, up to 1 GB)
    try:
        with video_path.open("rb") as fh:
            resp = requests.post(
                "https://litterbox.catbox.moe/resources/internals/api.php",
                data={"reqtype": "fileupload", "time": "1h"},
                files={"fileToUpload": (video_path.name, fh, "video/mp4")},
                timeout=120,
            )
        url = resp.text.strip()
        if resp.status_code == 200 and url.startswith("https://"):
            head = requests.head(url, allow_redirects=True, timeout=15)
            if head.status_code in {200, 206}:
                print(f"[upload] Staged MP4 on 1h temp host: {url}")
                return url
        errors.append(f"litterbox returned {resp.status_code}: {url[:120]}")
    except Exception as exc:
        errors.append(f"litterbox error: {exc}")

    # 2. uguu.se (~3h expiry, under 35 MB)
    try:
        with video_path.open("rb") as fh:
            resp = requests.post(
                "https://uguu.se/upload",
                files={"files[]": (video_path.name, fh, "video/mp4")},
                timeout=120,
            )
        data = resp.json()
        url = (data.get("files") or [{}])[0].get("url", "").strip()
        if resp.status_code == 200 and url.startswith("https://"):
            head = requests.head(url, allow_redirects=True, timeout=15)
            if head.status_code in {200, 206}:
                print(f"[upload] Staged MP4 on 3h temp host: {url}")
                return url
        errors.append(f"uguu returned {resp.status_code}: {data}")
    except Exception as exc:
        errors.append(f"uguu error: {exc}")

    raise RuntimeError("All temp video hosts failed: " + " | ".join(errors))


def _poll_container(
    base_url: str,
    container_id: str,
    access_token: str,
    poll_interval: int,
    poll_timeout: int,
) -> None:
    """Poll Meta media container until processing finishes."""
    print("[instagram] Polling container processing status...")
    deadline = time.monotonic() + poll_timeout
    while True:
        status_resp = requests.get(
            f"{base_url}/{container_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=20,
        )
        status_data = status_resp.json()
        status_code = status_data.get("status_code")
        print(f"[instagram] Container status: {status_code}")

        if status_code == "FINISHED":
            return
        if status_code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"Instagram container processing failed: {status_data}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Timed out waiting for container {container_id}: {status_data}")
        time.sleep(poll_interval)


def _publish_via_instagram_login(
    video_path: Path,
    caption: str,
    ig_user_id: str,
    access_token: str,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Publish Reel using Instagram Login (graph.instagram.com) without Business Suite."""
    ig_cfg = config.get("instagram", {})
    poll_interval = int(ig_cfg.get("poll_interval_seconds", 5))
    poll_timeout = int(ig_cfg.get("poll_timeout_seconds", 240))
    share_to_feed = bool(ig_cfg.get("share_to_feed", True))
    base_url = "https://graph.instagram.com/v22.0"

    if not ig_user_id:
        me_resp = requests.get(
            f"{base_url}/me",
            params={"fields": "id,user_id,username", "access_token": access_token},
            timeout=20,
        )
        me_data = me_resp.json()
        ig_user_id = str(me_data.get("user_id") or me_data.get("id") or "").strip()
        if not ig_user_id:
            raise RuntimeError(f"Could not resolve IG_USER_ID from /me: {me_data}")
        print(f"[instagram] Resolved IG account: @{me_data.get('username', '')} ({ig_user_id})")

    video_url = _upload_to_temp_host(video_path)
    print("[instagram] Creating Reel container via graph.instagram.com...")
    create_resp = requests.post(
        f"{base_url}/{ig_user_id}/media",
        json={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": share_to_feed,
            "access_token": access_token,
        },
        timeout=30,
    )
    create_data = create_resp.json()
    if create_resp.status_code != 200 or "id" not in create_data:
        raise RuntimeError(f"Failed to create Instagram Login container: {create_data}")

    container_id = create_data["id"]
    _poll_container(base_url, container_id, access_token, poll_interval, poll_timeout)

    pub_resp = requests.post(
        f"{base_url}/{ig_user_id}/media_publish",
        json={"creation_id": container_id, "access_token": access_token},
        timeout=30,
    )
    pub_data = pub_resp.json()
    if pub_resp.status_code != 200 or "id" not in pub_data:
        raise RuntimeError(f"Instagram media_publish failed: {pub_data}")

    media_id = pub_data["id"]
    permalink = ""
    meta_resp = requests.get(
        f"{base_url}/{media_id}",
        params={"fields": "id,permalink", "access_token": access_token},
        timeout=20,
    )
    if meta_resp.status_code == 200:
        permalink = meta_resp.json().get("permalink", "")

    print(f"[instagram] Published Reel ID: {media_id} {permalink}")
    return {"mode": "instagram_login", "media_id": media_id, "container_id": container_id, "permalink": permalink}


def _publish_via_facebook_graph(
    video_path: Path,
    caption: str,
    ig_user_id: str,
    access_token: str,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Publish Reel directly via Meta Business Graph API resumable upload."""
    if not ig_user_id:
        raise ValueError("IG_USER_ID is required when using a Facebook Graph token.")

    ig_cfg = config.get("instagram", {})
    api_version = ig_cfg.get("graph_api_version", "v27.0")
    poll_interval = int(ig_cfg.get("poll_interval_seconds", 5))
    poll_timeout = int(ig_cfg.get("poll_timeout_seconds", 240))
    share_to_feed = bool(ig_cfg.get("share_to_feed", True))
    base_url = f"https://graph.facebook.com/{api_version}"

    lim_resp = requests.get(
        f"{base_url}/{ig_user_id}/content_publishing_limit",
        params={"fields": "config,quota_usage", "access_token": access_token},
        timeout=20,
    )
    if lim_resp.status_code == 200:
        data = lim_resp.json().get("data") or []
        if data:
            usage = data[0].get("quota_usage", 0)
            quota_total = data[0].get("config", {}).get("quota_total", 50)
            print(f"[instagram] 24h publishing quota usage: {usage}/{quota_total}")
            if int(usage) >= int(quota_total):
                raise RuntimeError(f"Instagram 24h publishing limit reached ({usage}/{quota_total}).")

    file_size = os.path.getsize(video_path)
    print(f"[instagram] Creating resumable REELS container ({file_size / (1024 * 1024):.2f} MB)...")
    create_resp = requests.post(
        f"{base_url}/{ig_user_id}/media",
        data={
            "media_type": "REELS",
            "upload_type": "resumable",
            "caption": caption,
            "share_to_feed": "true" if share_to_feed else "false",
            "access_token": access_token,
        },
        timeout=30,
    )
    create_data = create_resp.json()
    if create_resp.status_code != 200 or "id" not in create_data or "uri" not in create_data:
        raise RuntimeError(f"Failed to create Facebook Graph media container: {create_data}")

    container_id = create_data["id"]
    upload_uri = create_data["uri"]
    with video_path.open("rb") as fh:
        upload_resp = requests.post(
            upload_uri,
            headers={
                "Authorization": f"OAuth {access_token}",
                "offset": "0",
                "file_size": str(file_size),
                "Content-Type": "application/octet-stream",
            },
            data=fh,
            timeout=180,
        )
    if upload_resp.status_code != 200:
        raise RuntimeError(f"Meta binary upload failed ({upload_resp.status_code}): {upload_resp.text}")

    _poll_container(base_url, container_id, access_token, poll_interval, poll_timeout)

    pub_resp = requests.post(
        f"{base_url}/{ig_user_id}/media_publish",
        data={"creation_id": container_id, "access_token": access_token},
        timeout=30,
    )
    pub_data = pub_resp.json()
    if pub_resp.status_code != 200 or "id" not in pub_data:
        raise RuntimeError(f"Instagram media_publish failed: {pub_data}")

    media_id = pub_data["id"]
    permalink = ""
    meta_resp = requests.get(
        f"{base_url}/{media_id}",
        params={"fields": "id,permalink", "access_token": access_token},
        timeout=20,
    )
    if meta_resp.status_code == 200:
        permalink = meta_resp.json().get("permalink", "")

    print(f"[instagram] Published Reel ID: {media_id} {permalink}")
    return {"mode": "facebook_graph", "media_id": media_id, "container_id": container_id, "permalink": permalink}


def _publish_via_webhook(
    video_path: Path,
    caption: str,
    webhook_url: str,
) -> dict[str, Any]:
    """Stage MP4 on a 1h public host and send video_url + caption to Make/Zapier webhook."""
    video_url = _upload_to_temp_host(video_path)
    print("[webhook] Sending Reel payload to Make/Zapier webhook...")
    resp = requests.post(
        webhook_url,
        json={"video_url": video_url, "caption": caption},
        timeout=30,
    )
    if resp.status_code not in {200, 201, 202, 204}:
        raise RuntimeError(f"Webhook call failed ({resp.status_code}): {resp.text}")
    print(f"[webhook] Triggered successfully ({resp.status_code}).")
    return {"mode": "webhook", "status_code": resp.status_code, "video_url": video_url}


def publish_reel(
    video_path: Path,
    caption: str,
    ig_user_id: str,
    access_token: str,
    config: dict[str, Any],
    make_webhook_url: str = "",
) -> dict[str, Any]:
    """Auto-detect Instagram Login token (IGA...), Facebook Graph token (EAA...), or Webhook."""
    if not video_path.exists():
        raise FileNotFoundError(f"Rendered video not found: {video_path}")

    if make_webhook_url and not access_token:
        return _publish_via_webhook(video_path, caption, make_webhook_url)

    if not access_token:
        raise ValueError("Provide either IG_ACCESS_TOKEN or MAKE_WEBHOOK_URL to publish.")

    # Tokens from 'API setup with Instagram login' start with IGA and target graph.instagram.com
    if access_token.startswith("IGA") or not ig_user_id:
        return _publish_via_instagram_login(video_path, caption, ig_user_id, access_token, config)

    return _publish_via_facebook_graph(video_path, caption, ig_user_id, access_token, config)
