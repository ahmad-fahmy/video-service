"""Instagram service — cookie management and reel metadata fetching."""
import json
import os
import re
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


_GRAPHQL_URL = "https://www.instagram.com/graphql/query"

# PolarisProfilePostsQuery — the query instagram.com itself runs for a profile grid.
# Keyed by username, so no numeric user id lookup is needed at all.
#
# If Instagram rotates this id the call returns {"errors":[...],"data":null}. To find
# the current one: open a profile in Chrome DevTools → Network → filter "graphql/query"
# → scroll the grid → copy the doc_id of the request whose response contains
# xdt_api__v1__feed__user_timeline_graphql_connection.
_GRAPHQL_DOC_ID = "9310670392322965"
_GRAPHQL_FRIENDLY_NAME = "PolarisProfilePostsQuery"
_TIMELINE_KEY = "xdt_api__v1__feed__user_timeline_graphql_connection"


def _fetch_dtsg(username: str, headers: dict, cookies: dict) -> str:
    """
    Scrape the session-bound fb_dtsg token from the profile page HTML.

    Since Oct 2026 graphql/query 302s to the homepage (→ 200 HTML shell) unless the
    POST carries fb_dtsg + X-FB-Friendly-Name. Returns "" if the page has no token
    (session logged out / checkpointed).

    ponytail: one extra profile GET (~700KB) per metadata call. Cache the token per
    session if call volume ever makes that matter.
    """
    resp = requests.get(
        f"https://www.instagram.com/{username}/",
        headers={"User-Agent": headers["User-Agent"]},
        cookies=cookies, timeout=30, impersonate="chrome110",
    )
    m = re.search(r'"DTSGInitialData",\[\],\{"token":"([^"]+)"', resp.text)
    return m.group(1) if m else ""


def _duration_seconds(node: dict) -> float:
    """
    Pull video length out of the DASH manifest (mediaPresentationDuration="PT84.07S").

    This GraphQL query does not expose video_duration directly, but every reel
    node carries a manifest that states it.
    """
    m = re.search(
        r'mediaPresentationDuration="PT(?:(\d+)H)?(?:(\d+)M)?([\d.]+)S"',
        node.get("video_dash_manifest") or "",
    )
    if not m:
        return 0.0
    hours, minutes, seconds = m.groups()
    return int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(seconds)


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
        fb_dtsg = _fetch_dtsg(username, headers, cookies)
        if not fb_dtsg:
            msg = "fb_dtsg not found on profile page [COOKIE DEAD or account checkpointed - log in via browser, then refresh via POST /instagram/cookie]"
            print(f"[instagram] {msg}", flush=True)
            return {"stdout": "", "stderr": msg, "returncode": 1}

        # Page through the profile grid with the same GraphQL query the Instagram
        # web app uses, then keep only reels (product_type == "clips").
        #
        # The old two-step (resolve @username -> numeric id, then /api/v1/feed/user/)
        # is gone: both id resolvers were unreliable (web_profile_info 400s for some
        # business accounts, topsearch is IP-blocked) and /api/v1/feed/user/ has since
        # been gated to Instagram's HTML shell, same as /api/v1/clips/user/ before it.
        items = []
        cursor = ""
        skipped = 0

        while len(items) < max_videos:
            variables = {
                "username": username,
                "data": {"count": 33},
                "__relay_internal__pv__PolarisIsLoggedInrelayprovider": True,
                "__relay_internal__pv__PolarisShareSheetV3relayprovider": False,
            }
            if cursor:
                variables["after"] = cursor

            resp = requests.post(
                _GRAPHQL_URL,
                data={"doc_id": _GRAPHQL_DOC_ID, "variables": json.dumps(variables), "fb_dtsg": fb_dtsg},
                headers={
                    **headers,
                    "X-FB-Friendly-Name": _GRAPHQL_FRIENDLY_NAME,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Origin": "https://www.instagram.com",
                    "Referer": f"https://www.instagram.com/{username}/",
                },
                cookies=cookies,
                timeout=30,
                impersonate="chrome110",
            )

            # JSON body is served as text/javascript when fb_dtsg is sent; HTML = rejected.
            content_type = resp.headers.get("content-type", "")
            if resp.status_code != 200 or "html" in content_type:
                msg = (
                    f"HTTP {resp.status_code} ({content_type or 'no content-type'}) on graphql"
                    f"{' [COOKIE DEAD - refresh via POST /instagram/cookie]' if resp.status_code == 401 else ''}"
                    f": {resp.text[:200]}"
                )
                print(f"[instagram] {msg}", flush=True)
                if not items:
                    return {"stdout": "", "stderr": msg, "returncode": 1}
                break

            payload = resp.json()
            connection = (payload.get("data") or {}).get(_TIMELINE_KEY)
            if connection is None:
                msg = (
                    f"graphql returned no timeline (doc_id {_GRAPHQL_DOC_ID} may be stale): "
                    f"{json.dumps(payload.get('errors') or payload)[:200]}"
                )
                print(f"[instagram] {msg}", flush=True)
                if not items:
                    return {"stdout": "", "stderr": msg, "returncode": 1}
                break

            edges = connection.get("edges", [])
            if not edges:
                break

            for edge in edges:
                node = edge.get("node") or {}
                if node.get("product_type") != "clips":
                    continue
                if skipped < video_offset:
                    skipped += 1
                    continue
                items.append(node)
                if len(items) >= max_videos:
                    break

            page_info = connection.get("page_info") or {}
            if not page_info.get("has_next_page"):
                break

            cursor = page_info.get("end_cursor") or ""
            if not cursor:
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
                "duration": media.get("video_duration") or _duration_seconds(media),
                "timestamp": media.get("taken_at", 0),
                "tags": hashtags,
                "view_count": media.get("play_count") or media.get("view_count") or 0,
                "account_handler": username,
            }))

        print(f"[instagram] found {len(lines)} reels", flush=True)
        return {"stdout": "\n".join(lines), "stderr": "", "returncode": 0}

    except Exception as exc:
        msg = str(exc)
        print(f"[instagram] error: {msg}", flush=True)
        return {"stdout": "", "stderr": msg, "returncode": 1}
