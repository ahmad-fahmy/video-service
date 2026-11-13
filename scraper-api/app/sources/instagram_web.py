"""Instagram source via cookie-based web API + yt-dlp (legacy, IG_SOURCE=web)."""
import glob
import json
import os
import subprocess
from typing import Optional

import requests

from app.config import Settings
from app.services import instagram as ig_service
from app.sources.base import DownloadedMedia, MediaItem, SourceError

# yt-dlp format: best Instagram quality (native up to 1080p)
_IG_FORMAT = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
_YT_DLP_DOWNLOAD_FLAGS = [
    "--merge-output-format", "mp4",
    "--no-playlist",
    "--no-warnings",
    "--retries", "10",
    "--fragment-retries", "10",
    "--socket-timeout", "60",
    "--http-chunk-size", "10M",
]
_THUMB_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
}


class InstagramWebAdapter:
    def __init__(self, settings: Settings):
        self._settings = settings

    def list_media(self, url: str, max_videos: int, offset: int) -> list[MediaItem]:
        result = ig_service.fetch_reels_metadata(url, max_videos, offset, self._settings)
        if result.get("returncode") != 0:
            raise SourceError(result.get("stderr") or "instagram web scraping failed")

        items: list[MediaItem] = []
        for line in (result.get("stdout") or "").splitlines():
            if not line.strip():
                continue
            raw = json.loads(line)
            items.append(MediaItem(
                media_id="",
                shortcode=raw.get("id", ""),
                caption=raw.get("description", ""),
                permalink=raw.get("webpage_url", ""),
                thumbnail_url=raw.get("thumbnail", ""),
                timestamp=raw.get("timestamp", 0),
                username=raw.get("account_handler", ""),
                duration=raw.get("duration", 0),
                view_count=raw.get("view_count", 0),
            ))
        return items

    def _download_thumbnail(self, source_id: str, thumbnail_url: str, dest_dir: str) -> Optional[str]:
        path = os.path.join(dest_dir, f"{source_id}_thumb.jpg")
        try:
            print(f"[download] fetching thumbnail: {thumbnail_url}", flush=True)
            resp = requests.get(thumbnail_url, headers=_THUMB_HEADERS, timeout=30)
            resp.raise_for_status()
            with open(path, "wb") as f:
                f.write(resp.content)
            return path
        except Exception as e:
            print(f"[download] failed to process thumbnail: {e}", flush=True)
            return None

    def download(
        self,
        source_id: str,
        source_url: str,
        media_id: Optional[str],
        thumbnail_url: Optional[str],
        dest_dir: str,
    ) -> DownloadedMedia:
        thumbnail_path = self._download_thumbnail(source_id, thumbnail_url, dest_dir) if thumbnail_url else None

        template = os.path.join(dest_dir, f"{source_id}.%(ext)s")
        cookies = ig_service.yt_dlp_cookies_args(self._settings)
        result = subprocess.run(
            ["yt-dlp", "-f", _IG_FORMAT, *_YT_DLP_DOWNLOAD_FLAGS, *cookies, "-o", template, source_url],
            capture_output=True,
            timeout=580,
        )
        if result.returncode != 0:
            err = result.stderr.decode(errors="replace")
            print(f"[download] yt-dlp failed: {err[:500]}", flush=True)
            raise SourceError(f"yt-dlp failed: {err[:300]}")

        files = [f for f in glob.glob(os.path.join(dest_dir, f"{source_id}.*")) if not f.endswith("_thumb.jpg")]
        if not files:
            raise SourceError(f"No file was downloaded for {source_id}")
        return DownloadedMedia(video_path=files[0], thumbnail_path=thumbnail_path)
