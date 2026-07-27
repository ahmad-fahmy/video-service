"""Instagram service — cookie management and reel metadata fetching."""
import json
import os
import subprocess
import time
from urllib.parse import urlparse, unquote

from curl_cffi import requests
from app.config import Settings


# ─── Cookie Utilities ─────────────────────────────────────────────────────────

def parse_cookie_string(raw: str) -> dict[str, str]:
    """Parse 'key=val; key=val' cookie string into a dict (URL-decoded values)."""
    result: dict[str, str] = {}
    for part in raw.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        name, _, value = part.partition("=")
        result[name.strip()] = unquote(value.strip())
    return result


def write_netscape_cookie_file(raw_cookie: str, cookies_dir: str) -> str:
    """
    Convert raw cookie string to Netscape format and persist to
    <cookies_dir>/instagram.txt. Returns the file path.
    """
    domain = ".instagram.com"
    expiry = str(int(time.time()) + 365 * 24 * 3600)
    lines = ["# Netscape HTTP Cookie File"]
    for name, value in parse_cookie_string(raw_cookie).items():
        lines.append(f"{domain}\tTRUE\t/\tFALSE\t{expiry}\t{name}\t{value}")

    os.makedirs(cookies_dir, exist_ok=True)
    cookie_path = os.path.join(cookies_dir, "instagram.txt")
    with open(cookie_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return cookie_path


def load_cookies(settings: Settings) -> dict[str, str]:
    """
    Load Instagram cookies with priority:
    1. /cookies/instagram.txt (Netscape file, persisted)
    2. INSTAGRAM_COOKIE env var (raw string)
    Returns an empty dict if neither is available.
    """
    cookie_file = os.path.join(settings.cookies_dir, "instagram.txt")

    if os.path.isfile(cookie_file):
        cookies: dict[str, str] = {}
        with open(cookie_file) as f:
            for line in f:
                line = line.strip()
                if line.startswith("#") or not line:
                    continue
                parts = line.split("\t")
                if len(parts) == 7:
                    cookies[parts[5]] = parts[6]
        return cookies

    if settings.instagram_cookie:
        return parse_cookie_string(settings.instagram_cookie)

    return {}


def yt_dlp_cookies_args(settings: Settings) -> list[str]:
    """Return ['--cookies', '<path>'] args for yt-dlp if a cookie file is available."""
    cookie_file = os.path.join(settings.cookies_dir, "instagram.txt")
    if os.path.isfile(cookie_file):
        return ["--cookies", cookie_file]

    if settings.instagram_cookie:
        path = write_netscape_cookie_file(settings.instagram_cookie, settings.cookies_dir)
        return ["--cookies", path]

    return []


# ─── Instagram Web API ────────────────────────────────────────────────────────

_IG_HEADERS_BASE = {
    "X-IG-App-ID": "936619743392459",
    "X-ASBD-ID": "129660",
    "X-IG-WWW-Claim": "0",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": "https://www.instagram.com/",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
    ),
    "Sec-Ch-Ua": '"Not?A_Brand";v="99", "Chromium";v="134", "Google Chrome";v="134"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"macOS"',
}


def resolve_user_id(username: str, headers: dict, cookies: dict) -> tuple[str, str]:
    """
    Resolve a username to its numeric Instagram user id. Returns (user_id, error).

    web_profile_info intermittently 400s with a "laser.provider ... has been deleted"
    schema error, so fall back to the topsearch endpoint when it fails.
    """
    # Primary: web_profile_info
    try:
        resp = requests.get(
            f"https://www.instagram.com/api/v1/users/web_profile_info/?username={username}",
            headers=headers, cookies=cookies, timeout=30, impersonate="chrome110",
        )
        if resp.status_code == 200:
            uid = resp.json().get("data", {}).get("user", {}).get("id", "")
            if uid:
                return uid, ""
        print(f"[instagram] web_profile_info failed ({resp.status_code}: {resp.text[:120]}), trying topsearch", flush=True)
    except Exception as exc:
        print(f"[instagram] web_profile_info error: {exc}, trying topsearch", flush=True)

    # Fallback: topsearch (returns matching users with their numeric pk)
    try:
        resp = requests.get(
            "https://www.instagram.com/web/search/topsearch/?context=blended&query=" + username,
            headers=headers, cookies=cookies, timeout=30, impersonate="chrome110",
        )
        if resp.status_code != 200:
            return "", f"HTTP {resp.status_code} on topsearch: {resp.text[:200]}"
        for entry in resp.json().get("users", []):
            u = entry.get("user", {})
            if u.get("username", "").lower() == username.lower():
                return str(u.get("pk", "")), ""
        return "", f"User @{username} not found via topsearch"
    except Exception as exc:
        return "", f"topsearch error: {exc}"


def fetch_reels_metadata(url: str, max_videos: int, video_offset: int, settings: Settings) -> dict:
    """
    Fetch Instagram reels for a user profile via Instagram's internal web API
    using curl_cffi to bypass TLS fingerprinting (HTTP 429 Too Many Requests).

    Returns:
        dict with keys: stdout (JSONL string), stderr (str), returncode (int)
    """
    cookies = load_cookies(settings)

    if not cookies.get("sessionid"):
        return {
            "stdout": "",
            "stderr": "No Instagram sessionid found. Use POST /instagram/cookie first.",
            "returncode": 1,
        }

    # Extract @username from URL
    parsed = urlparse(url)
    path_parts = [p for p in parsed.path.split("/") if p and p not in ("reels", "tv", "tagged")]
    username = path_parts[0].lstrip("@") if path_parts else ""

    print(f"[instagram] fetching reels for @{username} (max={max_videos}) via curl_cffi", flush=True)

    headers = {**_IG_HEADERS_BASE, "X-CSRFToken": cookies.get("csrftoken", "")}

    try:
        # 1. Resolve user ID (web_profile_info is flaky — falls back to topsearch)
        user_id, err = resolve_user_id(username, headers, cookies)
        if not user_id:
            return {"stdout": "", "stderr": err, "returncode": 1}

        print(f"[instagram] user_id={user_id}", flush=True)

        # 2. Fetch reels via clips endpoint
        items = []
        max_id = ""
        skipped = 0

        while len(items) < max_videos:
            data = {
                "target_user_id": user_id,
                "page_size": 33,
                "include_feed_video": "true",
            }
            if max_id:
                data["max_id"] = max_id

            reels_resp = requests.post(
                "https://www.instagram.com/api/v1/clips/user/",
                data=data,
                headers={**headers, "Content-Type": "application/x-www-form-urlencoded"},
                cookies=cookies,
                timeout=30,
                impersonate="chrome110",
            )

            if reels_resp.status_code != 200:
                msg = f"HTTP {reels_resp.status_code} on clips: {reels_resp.text[:200]}"
                print(f"[instagram] {msg}", flush=True)
                if not items:
                    return {"stdout": "", "stderr": msg, "returncode": 1}
                break

            resp_json = reels_resp.json()
            new_items = resp_json.get("items", [])
            
            if not new_items:
                break
            
            for item in new_items:
                if skipped < video_offset:
                    skipped += 1
                    continue
                items.append(item)
                if len(items) >= max_videos:
                    break

            paging = resp_json.get("paging_info", {})
            if not paging.get("more_available"):
                break
                
            max_id = paging.get("max_id", "")
            if not max_id:
                break
                
            time.sleep(1.5) # Prevent aggressive rate limits between pages

        lines: list[str] = []
        for item in items:
            media = item.get("media", item)
            shortcode = media.get("code", media.get("shortcode", ""))
            caption_obj = media.get("caption", {})
            caption_text = caption_obj.get("text", "") if isinstance(caption_obj, dict) else ""
            hashtags = [w.lstrip("#") for w in caption_text.split() if w.startswith("#")]
            candidates = (media.get("image_versions2", {}).get("candidates") or [{}])
            thumbnail = (candidates[0] or {}).get("url", "")

            lines.append(json.dumps({
                "id": shortcode,
                "title": caption_text[:150],
                "description": caption_text,
                "url": f"https://www.instagram.com/reel/{shortcode}/",
                "webpage_url": f"https://www.instagram.com/reel/{shortcode}/",
                "thumbnail": thumbnail,
                "duration": media.get("video_duration", 0),
                "timestamp": media.get("taken_at", 0),
                "tags": hashtags,
                "view_count": media.get("play_count", 0),
                "account_handler": username,
            }))

        print(f"[instagram] found {len(lines)} reels", flush=True)
        return {"stdout": "\n".join(lines), "stderr": "", "returncode": 0}

    except Exception as exc:
        msg = str(exc)
        print(f"[instagram] error: {msg}", flush=True)
        return {"stdout": "", "stderr": msg, "returncode": 1}
