"""Application settings — loaded once at startup via pydantic-settings."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # S3 / Storage
    s3_endpoint: str = ""          # empty → real AWS
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = ""
    s3_region: str = "ap-southeast-3"

    # Instagram
    instagram_cookie: str = ""     # raw browser Cookie header string

    # Paths
    cookies_dir: str = "/cookies"
    download_dir: str = "/tmp/downloads"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance (reads env once)."""
    return Settings()
