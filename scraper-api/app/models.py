from typing import Optional
from pydantic import BaseModel, HttpUrl, field_validator


class MetadataRequest(BaseModel):
    url: str
    platform: str = "instagram"
    max_videos: int = 10
    video_offset: int = 0

    @field_validator("max_videos")
    @classmethod
    def clamp_max_videos(cls, v: int) -> int:
        return max(1, min(v, 50))


class MetadataResponse(BaseModel):
    stdout: str
    stderr: str
    returncode: int


class DownloadRequest(BaseModel):
    source_id: str
    source_url: str
    platform: str = "instagram"
    media_id: Optional[str] = None
    thumbnail_url: Optional[str] = None


class DownloadResponse(BaseModel):
    original_key: str
    thumbnail_url: Optional[str] = None
    success: bool


class CookieRequest(BaseModel):
    cookie: str


class CookieResponse(BaseModel):
    success: bool
    expires_at: str
    user_id: str
