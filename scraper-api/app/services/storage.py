"""Storage service — S3 upload via boto3."""
import boto3
from botocore.client import BaseClient

from app.config import Settings


def get_s3_client(settings: Settings) -> BaseClient:
    """Build a boto3 S3 client from app settings."""
    kwargs: dict = {
        "aws_access_key_id": settings.s3_access_key,
        "aws_secret_access_key": settings.s3_secret_key,
        "region_name": settings.s3_region,
    }
    if settings.s3_endpoint:
        kwargs["endpoint_url"] = settings.s3_endpoint
    return boto3.client("s3", **kwargs)


def upload_file(local_path: str, s3_key: str, settings: Settings) -> None:
    """Upload a local file to S3 at the given key. Raises on failure."""
    client = get_s3_client(settings)
    with open(local_path, "rb") as f:
        client.upload_fileobj(f, settings.s3_bucket, s3_key)
    print(f"[storage] uploaded {local_path} → s3://{settings.s3_bucket}/{s3_key}", flush=True)
