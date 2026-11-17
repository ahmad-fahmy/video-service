"""
scraper-api — application entrypoint.

All business logic lives in the app/ package:
  app/config.py              Settings (pydantic-settings)
  app/models.py              Request / response schemas
  app/services/instagram.py  Instagram web API + cookie helpers
  app/services/storage.py    S3 upload via boto3
  app/routers/scraper.py     POST /metadata, POST /download
  app/routers/cookie.py      POST /instagram/cookie
  app/routers/health.py      GET /health/meta
  app/sources/               Source adapters (instagram graph | web)
"""
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI

from app.config import get_settings
from app.routers import cookie, health, scraper


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Create required directories on startup."""
    settings = get_settings()
    os.makedirs(settings.download_dir, exist_ok=True)
    os.makedirs(settings.cookies_dir, exist_ok=True)
    print(
        f"[startup] bucket={settings.s3_bucket} "
        f"region={settings.s3_region} "
        f"endpoint={settings.s3_endpoint or 'AWS'}",
        flush=True,
    )
    yield
    # nothing to clean up on shutdown


app = FastAPI(
    title="scraper-api",
    description="Instagram reel scraper — metadata extraction and S3 upload via yt-dlp.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(scraper.router)
app.include_router(cookie.router)
app.include_router(health.router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}
