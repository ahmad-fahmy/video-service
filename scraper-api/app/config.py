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
    ig_source: str = "web"         # web (cookie) | graph (official Meta API)

    # Meta Graph API
    meta_access_token: str = ""
    meta_graph_version: str = "v27.0"
    meta_ig_user_id: str = ""      # empty → resolved from handle via me/accounts

    # Paths
    cookies_dir: str = "/cookies"
    download_dir: str = "/tmp/downloads"

    # Notifications (REST API)
    notification_api_url: str = "https://devapi.ekahospital.com/vega/support-service/v1/notification/send"
    notification_api_key: str = "b90O9tpaAwTuOlBUJjYmvIXH4zbwORIe"
    notification_email_receivers: str = ""
    base_url_cms: str = "https://wcontentscr.ekahospital.com/"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance (reads env once)."""
    return Settings()

settings = get_settings()
