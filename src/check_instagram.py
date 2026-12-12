"""Helper script to verify Instagram Login (IGA...) or Facebook Graph (EAA...) tokens."""

from __future__ import annotations

import os
import sys

import requests
from dotenv import load_dotenv

from .config import ROOT_DIR, load_config


def _check_instagram_login_token(token: str) -> int:
    print("Detected Instagram Login token (graph.instagram.com — no Facebook Page needed).")
    resp = requests.get(
        "https://graph.instagram.com/v22.0/me",
        params={"fields": "id,user_id,username,account_type", "access_token": token},
        timeout=20,
    )
    if resp.status_code != 200:
        print(f"ERROR ({resp.status_code}): {resp.text}")
        return 1
    data = resp.json()
    ig_id = data.get("user_id") or data.get("id")
    print(f"  Username:     @{data.get('username', 'unknown')}")
    print(f"  Account type: {data.get('account_type', 'unknown')}")
    print(f"  IG_USER_ID:   {ig_id}")
    print("\nSuccess! Add IG_ACCESS_TOKEN (and optionally IG_USER_ID) to GitHub Actions Secrets.")
    return 0


def _check_facebook_graph_token(token: str, api_version: str) -> int:
    base_url = f"https://graph.facebook.com/{api_version}"
    print(f"Checking Facebook Graph token against {base_url}...")
    perm_resp = requests.get(
        f"{base_url}/me/permissions",
        params={"access_token": token},
        timeout=20,
    )
    if perm_resp.status_code != 200:
        print(f"ERROR: Token rejected ({perm_resp.status_code}): {perm_resp.text}")
        return 1

    perms = {
        p["permission"]: p["status"]
        for p in perm_resp.json().get("data", [])
        if "permission" in p
    }
    print("Granted permissions:")
    required = ["instagram_basic", "instagram_content_publish", "pages_show_list", "pages_read_engagement"]
    for req in required:
        print(f"  - {req}: {perms.get(req, 'MISSING')}")

    acct_resp = requests.get(
        f"{base_url}/me/accounts",
        params={
            "fields": "id,name,instagram_business_account{id,username}",
            "access_token": token,
        },
        timeout=20,
    )
    if acct_resp.status_code != 200:
        print(f"ERROR: Could not list linked pages ({acct_resp.status_code}): {acct_resp.text}")
        return 1

    pages = acct_resp.json().get("data", [])
    if not pages:
        print("\nNo Facebook Pages found for this token.")
        return 1

    found_ig = False
    for page in pages:
        ig = page.get("instagram_business_account")
        if ig and ig.get("id"):
            found_ig = True
            print(f"  Page: {page.get('name')} ({page.get('id')})")
            print(f"    -> IG_USER_ID: {ig['id']} (@{ig.get('username', 'unknown')})")

    if not found_ig:
        print("\nNo linked Instagram Business/Creator account was found.")
        return 1

    print("\nSuccess! Add IG_USER_ID and IG_ACCESS_TOKEN to GitHub Actions Secrets.")
    return 0


def main() -> int:
    load_dotenv(ROOT_DIR / ".env")
    config = load_config()
    api_version = config.get("instagram", {}).get("graph_api_version", "v27.0")

    token = (sys.argv[1] if len(sys.argv) > 1 else os.getenv("IG_ACCESS_TOKEN", "")).strip()
    if not token:
        print("Usage: python -m src.check_instagram <IG_ACCESS_TOKEN>")
        print("Or set IG_ACCESS_TOKEN in .env first.")
        return 1

    if token.startswith("IGA"):
        return _check_instagram_login_token(token)
    return _check_facebook_graph_token(token, api_version)


if __name__ == "__main__":
    raise SystemExit(main())
