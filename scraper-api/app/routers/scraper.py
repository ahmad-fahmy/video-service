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
from app.services import storage as storage_service

router = APIRouter(tags=["scraper"])

SettingsDep = Annotated[Settings, Depends(get_settings)]

# yt-dlp format: high quality Instagram Master videos (may include VP9)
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


@router.post("/metadata", response_model=MetadataResponse)
def metadata(body: MetadataRequest, settings: SettingsDep) -> MetadataResponse:
    """
    Fetch Instagram reel metadata for a profile URL.

    Returns JSONL in `stdout` — one JSON object per reel.
    Requires a valid Instagram session cookie.
    """
    if not body.url:
        raise HTTPException(status_code=400, detail="url is required")

    result = ig_service.fetch_reels_metadata(body.url, body.max_videos, body.video_offset, settings)
    return MetadataResponse(**result)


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
        if not downloaded_files:
            print(f"[download] no file found for {body.source_id}", flush=True)
            raise HTTPException(status_code=500, detail=f"No file was downloaded for {body.source_id}")

        actual_download_path = downloaded_files[0]
        
        # --- iOS Compatibility Logic ---
        # 1. Detect codec to see if it's VP9 or AV01 (unsupported natively in MP4 on iOS)
        codec_check = subprocess.run([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=codec_name", "-of", "default=noprint_wrappers=1:nokey=1",
            actual_download_path
        ], capture_output=True, text=True)
        
        codec_name = codec_check.stdout.strip().lower()
        print(f"[download] detected codec: {codec_name}", flush=True)
        
        target_path = actual_download_path + ".final.mp4"
        ffmpeg_cmd = ["ffmpeg", "-i", actual_download_path]
        
        if codec_name in ("vp9", "vp09", "av01"):
            # Transcode to H.264 while keeping original resolution
            print(f"[download] transcoding {codec_name} -> h264 for iOS compatibility", flush=True)
            ffmpeg_cmd += [
                "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                "-c:a", "copy", # Audio is usually AAC already
                "-movflags", "+faststart"
            ]
        else:
            # Just remux to move moov atom to front (faststart)
            print("[download] applying faststart optimization (remux only)", flush=True)
            ffmpeg_cmd += ["-c", "copy", "-movflags", "+faststart"]
            
        ffmpeg_cmd += ["-y", target_path]
        
        remux_result = subprocess.run(ffmpeg_cmd, capture_output=True)
        if remux_result.returncode == 0:
            os.replace(target_path, actual_download_path)
        else:
            print(f"[download] ffmpeg processing failed: {remux_result.stderr.decode()[:200]}", flush=True)
            
        # -------------------------------
        
        # Force the S3 key to use .mp4 extension
        original_key = f"public/videos/originals/{body.source_id}.mp4"

        print(f"[download] uploading to S3: {original_key}", flush=True)
        storage_service.upload_file(actual_download_path, original_key, settings)
        
        # https://{bucket}.s3.{region}.amazonaws.com/{key}
        full_url = f"https://{settings.s3_bucket}.s3.{settings.s3_region}.amazonaws.com/{original_key}"

        print(f"[download] done: {full_url}", flush=True)
        return DownloadResponse(original_key=full_url, success=True)

    except subprocess.TimeoutExpired:
        print(f"[download] timeout: {body.source_id}", flush=True)
        raise HTTPException(status_code=408, detail="download/upload timeout (>580s)")
    except HTTPException:
        raise
    except Exception as exc:
        print(f"[download] exception: {exc}", flush=True)
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        for path in glob.glob(os.path.join(settings.download_dir, f"{body.source_id}.*")):
            try:
                os.remove(path)
            except OSError:
                pass


