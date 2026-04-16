"""Scraper router — /metadata and /download endpoints."""
import os
import glob
import subprocess
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.config import Settings, get_settings
from app.models import (
    DownloadRequest,
    DownloadResponse,
    MetadataRequest,
    MetadataResponse,
)
from app.services import instagram as ig_service
import requests
from app.services import storage as storage_service

from app.services.notification import send_notification, get_wib_timestamp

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

router = APIRouter(tags=["scraper"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post("/metadata", response_model=MetadataResponse)
async def metadata(body: MetadataRequest, settings: SettingsDep) -> MetadataResponse:
    """
    Fetch Instagram reel metadata for a profile URL.

    Returns JSONL in `stdout` — one JSON object per reel.
    Requires a valid Instagram session cookie.
    """
    if not body.url:
        raise HTTPException(status_code=400, detail="url is required")

    try:
        result = ig_service.fetch_reels_metadata(body.url, body.max_videos, body.video_offset, settings)
        if result.get("returncode") != 0:
            print(f"[metadata] scraping failed: {result.get('stderr')}", flush=True)
            url = settings.base_url_cms + "video-management/scraping-histories?p[i]=0&p[s]=10&g[0][i]=status&g[0][v][0]=failed"
            await send_notification(
                template_code="IG_DOWNLOAD_FAILED",
                title="[Video Automation Alert] Instagram Scraping Failed",
                params=["FAILED", "Scraping", get_wib_timestamp(), url, body.url],
                settings=settings
            )
            raise HTTPException(status_code=500, detail=result.get("stderr"))
        
        return MetadataResponse(**result)
    except HTTPException:
        raise
    except Exception as exc:
        print(f"[metadata] error: {exc}", flush=True)
        url = settings.base_url_cms + "video-management/scraping-histories?p[i]=0&p[s]=10&g[0][i]=status&g[0][v][0]=failed"
        await send_notification(
            template_code="IG_DOWNLOAD_FAILED",
            title="[Video Automation Alert] Instagram Scraping Failed",
            params=["FAILED", "Scraping", get_wib_timestamp(), url, body.url],
            settings=settings
        )
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/download", response_model=DownloadResponse)
def download(body: DownloadRequest, settings: SettingsDep) -> DownloadResponse:
    """
    Download an Instagram reel via yt-dlp and upload it to S3.

    The video is stored at `originals/<source_id>.mp4` in the configured bucket.
    """
    if not body.source_id or not body.source_url:
        raise HTTPException(status_code=400, detail="source_id and source_url are required")

    os.makedirs(settings.download_dir, exist_ok=True)
    download_template = os.path.join(settings.download_dir, f"{body.source_id}.%(ext)s")
    cookies = ig_service.yt_dlp_cookies_args(settings)

    print(f"[download] start: {body.source_id}", flush=True)
    try:
        # 1. Download Thumbnail if provided
        s3_thumbnail_url = None
        if body.thumbnail_url:
            thumbnail_local_path = os.path.join(settings.download_dir, f"{body.source_id}_thumb.jpg")
            try:
                print(f"[download] fetching thumbnail: {body.thumbnail_url}", flush=True)
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
                }
                thumb_resp = requests.get(body.thumbnail_url, headers=headers, timeout=30)
                thumb_resp.raise_for_status()
                with open(thumbnail_local_path, "wb") as f:
                    f.write(thumb_resp.content)
                
                thumbnail_key = f"public/videos/thumbnails/{body.source_id}.jpg"
                storage_service.upload_file(thumbnail_local_path, thumbnail_key, settings)
                s3_thumbnail_url = f"https://{settings.s3_bucket}.s3.{settings.s3_region}.amazonaws.com/{thumbnail_key}"
                print(f"[download] thumbnail uploaded: {s3_thumbnail_url}", flush=True)
            except Exception as e:
                print(f"[download] failed to process thumbnail: {e}", flush=True)

        # 2. Download Video
        result = subprocess.run(
            ["yt-dlp", "-f", _IG_FORMAT, *_YT_DLP_DOWNLOAD_FLAGS, *cookies, "-o", download_template, body.source_url],
            capture_output=True,
            timeout=580,
        )

        if result.returncode != 0:
            err = result.stderr.decode(errors="replace")
            print(f"[download] yt-dlp failed: {err[:500]}", flush=True)
            raise HTTPException(status_code=500, detail=f"yt-dlp failed: {err[:300]}")

        # Find the actual file downloaded by yt-dlp
        downloaded_files = glob.glob(os.path.join(settings.download_dir, f"{body.source_id}.*"))
        # Filter out our thumbnail file if it's there
        downloaded_files = [f for f in downloaded_files if not f.endswith("_thumb.jpg")]
        
        if not downloaded_files:
            print(f"[download] no file found for {body.source_id}", flush=True)
            raise HTTPException(status_code=500, detail=f"No file was downloaded for {body.source_id}")

        actual_download_path = downloaded_files[0]
        
        # Force the S3 key to use .mp4 extension regardless of local file extension
        original_key = f"public/videos/originals/{body.source_id}.mp4"

        print(f"[download] uploading video to S3: {original_key}", flush=True)
        storage_service.upload_file(actual_download_path, original_key, settings)
        
        # https://{bucket}.s3.{region}.amazonaws.com/{key}
        full_url = f"https://{settings.s3_bucket}.s3.{settings.s3_region}.amazonaws.com/{original_key}"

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
        # Cleanup
        for path in glob.glob(os.path.join(settings.download_dir, f"{body.source_id}*")):
            try:
                os.remove(path)
            except OSError:
                pass


