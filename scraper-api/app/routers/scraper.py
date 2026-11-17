"""Scraper router — /metadata and /download endpoints."""
import glob
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.config import Settings, get_settings
from app.models import (
    DownloadRequest,
    DownloadResponse,
    MetadataRequest,
    MetadataResponse,
)
from app.services import storage as storage_service
from app.services.notification import send_notification, get_wib_timestamp
from app.sources.base import MediaItem, UnsupportedPlatformError
from app.sources.registry import AdapterFactory, get_adapter_factory

router = APIRouter(tags=["scraper"])

SettingsDep = Annotated[Settings, Depends(get_settings)]
AdapterFactoryDep = Annotated[AdapterFactory, Depends(get_adapter_factory)]

_WIB = timezone(timedelta(hours=7))


def _title(item: MediaItem) -> str:
    if item.caption.strip():
        return item.caption[:150]
    posted = datetime.fromtimestamp(item.timestamp, _WIB).strftime("%d %b %Y")
    return f"Reel @{item.username} {posted}"


def _to_jsonl_line(item: MediaItem) -> str:
    url = item.permalink or f"https://www.instagram.com/reel/{item.shortcode}/"
    return json.dumps({
        "id": item.shortcode,
        "media_id": item.media_id,
        "title": _title(item),
        "description": item.caption,
        "url": url,
        "webpage_url": url,
        "thumbnail": item.thumbnail_url,
        "duration": item.duration,
        "timestamp": item.timestamp,
        "tags": [w.lstrip("#") for w in item.caption.split() if w.startswith("#")],
        "view_count": item.view_count,
        "account_handler": item.username,
    })


async def _notify_scraping_failed(profile_url: str, settings: Settings) -> None:
    url = settings.base_url_cms + "video-management/scraping-histories?p[i]=0&p[s]=10&g[0][i]=status&g[0][v][0]=failed"
    await send_notification(
        template_code="IG_DOWNLOAD_FAILED",
        title="[Video Automation Alert] Instagram Scraping Failed",
        params=["FAILED", "Scraping", get_wib_timestamp(), url, profile_url],
        settings=settings
    )


@router.post("/metadata", response_model=MetadataResponse)
async def metadata(body: MetadataRequest, settings: SettingsDep, adapters: AdapterFactoryDep) -> MetadataResponse:
    """
    Fetch reel metadata for a profile URL via the platform's source adapter.

    Returns JSONL in `stdout` — one JSON object per reel.
    """
    if not body.url:
        raise HTTPException(status_code=400, detail="url is required")

    try:
        adapter = adapters(body.platform)
    except UnsupportedPlatformError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        items = adapter.list_media(body.url, body.max_videos, body.video_offset)
    except Exception as exc:
        print(f"[metadata] scraping failed: {exc}", flush=True)
        await _notify_scraping_failed(body.url, settings)
        raise HTTPException(status_code=500, detail=str(exc))

    print(f"[metadata] found {len(items)} reels", flush=True)
    return MetadataResponse(stdout="\n".join(_to_jsonl_line(i) for i in items), stderr="", returncode=0)


@router.post("/download", response_model=DownloadResponse)
def download(body: DownloadRequest, settings: SettingsDep, adapters: AdapterFactoryDep) -> DownloadResponse:
    """
    Download a reel via the source adapter and upload it to S3.

    The video is stored at `public/videos/originals/<source_id>.mp4` in the configured bucket.
    """
    if not body.source_id or not body.source_url:
        raise HTTPException(status_code=400, detail="source_id and source_url are required")

    try:
        adapter = adapters(body.platform)
    except UnsupportedPlatformError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    os.makedirs(settings.download_dir, exist_ok=True)
    s3_base = f"https://{settings.s3_bucket}.s3.{settings.s3_region}.amazonaws.com"

    print(f"[download] start: {body.source_id}", flush=True)
    try:
        media = adapter.download(
            body.source_id, body.source_url, body.media_id, body.thumbnail_url, settings.download_dir,
        )

        s3_thumbnail_url = None
        if media.thumbnail_path:
            try:
                thumbnail_key = f"public/videos/thumbnails/{body.source_id}.jpg"
                storage_service.upload_file(media.thumbnail_path, thumbnail_key, settings)
                s3_thumbnail_url = f"{s3_base}/{thumbnail_key}"
                print(f"[download] thumbnail uploaded: {s3_thumbnail_url}", flush=True)
            except Exception as e:
                print(f"[download] failed to process thumbnail: {e}", flush=True)

        original_key = f"public/videos/originals/{body.source_id}.mp4"
        print(f"[download] uploading video to S3: {original_key}", flush=True)
        storage_service.upload_file(media.video_path, original_key, settings)

        full_url = f"{s3_base}/{original_key}"
        print(f"[download] done: {full_url}", flush=True)
        return DownloadResponse(original_key=full_url, thumbnail_url=s3_thumbnail_url, success=True)

    except subprocess.TimeoutExpired:
        print(f"[download] timeout: {body.source_id}", flush=True)
        raise HTTPException(status_code=408, detail="download/upload timeout (>580s)")
    except HTTPException:
        raise
    except Exception as exc:
        print(f"[download] exception: {exc}", flush=True)
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        for path in glob.glob(os.path.join(settings.download_dir, f"{body.source_id}*")):
            try:
                os.remove(path)
            except OSError:
                pass
