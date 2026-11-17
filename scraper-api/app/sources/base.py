"""Source adapter contract — one adapter per social platform."""
from dataclasses import dataclass
from typing import Optional, Protocol


class SourceError(Exception):
    """Source failed to list or fetch media."""


class SourceAuthError(SourceError):
    """Source credentials are invalid or expired."""


class UnsupportedPlatformError(SourceError):
    """No adapter registered for the requested platform."""

    def __init__(self, platform: str):
        super().__init__(f"platform '{platform}' is not supported")


@dataclass
class MediaItem:
    media_id: str
    shortcode: str
    caption: str
    permalink: str
    thumbnail_url: str
    timestamp: int
    username: str
    duration: float = 0
    view_count: int = 0


@dataclass
class DownloadedMedia:
    video_path: str
    thumbnail_path: Optional[str] = None


class SourceAdapter(Protocol):
    def list_media(self, url: str, max_videos: int, offset: int) -> list[MediaItem]:
        ...

    def download(
        self,
        source_id: str,
        source_url: str,
        media_id: Optional[str],
        thumbnail_url: Optional[str],
        dest_dir: str,
    ) -> DownloadedMedia:
        ...
