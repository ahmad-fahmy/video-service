import json

import pytest
from fastapi.testclient import TestClient

from app.routers import scraper
from app.sources.base import DownloadedMedia, MediaItem, SourceError
from app.sources.registry import get_adapter_factory
from main import app


class FakeAdapter:
    def __init__(self, items=None, error=None):
        self.items = items or []
        self.error = error
        self.list_calls = []
        self.download_calls = []

    def list_media(self, url, max_videos, offset):
        self.list_calls.append((url, max_videos, offset))
        if self.error:
            raise self.error
        return self.items

    def download(self, source_id, source_url, media_id, thumbnail_url, dest_dir):
        self.download_calls.append((source_id, source_url, media_id, thumbnail_url))
        if self.error:
            raise self.error
        video = f"{dest_dir}/{source_id}.mp4"
        thumb = f"{dest_dir}/{source_id}_thumb.jpg"
        open(video, "wb").write(b"VIDEO")
        open(thumb, "wb").write(b"THUMB")
        return DownloadedMedia(video_path=video, thumbnail_path=thumb)


@pytest.fixture
def client(monkeypatch, tmp_path):
    notifications = []
    uploads = []

    async def fake_notify(**kwargs):
        notifications.append(kwargs)

    monkeypatch.setattr(scraper, "send_notification", fake_notify)
    monkeypatch.setattr(scraper.storage_service, "upload_file", lambda path, key, settings: uploads.append((open(path, "rb").read(), key)))

    settings = scraper.get_settings().model_copy(update={"download_dir": str(tmp_path), "s3_bucket": "bkt", "s3_region": "ap-southeast-3"})
    app.dependency_overrides[scraper.get_settings] = lambda: settings

    holder = {"adapter": FakeAdapter(), "platforms": []}

    def factory():
        def build(platform):
            holder["platforms"].append(platform)
            if platform != "instagram":
                raise scraper.UnsupportedPlatformError(platform)
            return holder["adapter"]
        return build

    app.dependency_overrides[get_adapter_factory] = factory
    c = TestClient(app)
    c.holder, c.notifications, c.uploads = holder, notifications, uploads
    yield c
    app.dependency_overrides.clear()


def _item(**overrides):
    base = dict(
        media_id="18001", shortcode="SC1", caption="Tips sehat #sehat #eka",
        permalink="https://www.instagram.com/reel/SC1/", thumbnail_url="https://cdn/1.jpg",
        timestamp=1794452645, username="audimarissa9898",
    )
    base.update(overrides)
    return MediaItem(**base)


def test_metadata_returns_jsonl_contract_with_media_id(client):
    client.holder["adapter"] = FakeAdapter([_item()])

    resp = client.post("/metadata", json={"url": "https://www.instagram.com/audimarissa9898/", "max_videos": 5, "video_offset": 2})

    assert resp.status_code == 200
    assert resp.json()["returncode"] == 0
    line = json.loads(resp.json()["stdout"])
    assert line == {
        "id": "SC1",
        "media_id": "18001",
        "title": "Tips sehat #sehat #eka",
        "description": "Tips sehat #sehat #eka",
        "url": "https://www.instagram.com/reel/SC1/",
        "webpage_url": "https://www.instagram.com/reel/SC1/",
        "thumbnail": "https://cdn/1.jpg",
        "duration": 0,
        "timestamp": 1794452645,
        "tags": ["sehat", "eka"],
        "view_count": 0,
        "account_handler": "audimarissa9898",
    }
    assert client.holder["adapter"].list_calls == [("https://www.instagram.com/audimarissa9898/", 5, 2)]
    assert client.holder["platforms"] == ["instagram"]


def test_metadata_title_falls_back_when_caption_empty(client):
    client.holder["adapter"] = FakeAdapter([_item(caption="")])

    resp = client.post("/metadata", json={"url": "https://www.instagram.com/audimarissa9898/"})

    line = json.loads(resp.json()["stdout"])
    assert line["title"] == "Reel @audimarissa9898 12 Nov 2026"
    assert line["description"] == ""


def test_metadata_rejects_unknown_platform(client):
    resp = client.post("/metadata", json={"url": "https://tiktok.com/@x", "platform": "tiktok"})

    assert resp.status_code == 400
    assert client.notifications == []


def test_metadata_notifies_and_fails_when_source_errors(client):
    client.holder["adapter"] = FakeAdapter(error=SourceError("META token invalid: expired"))

    resp = client.post("/metadata", json={"url": "https://www.instagram.com/audimarissa9898/"})

    assert resp.status_code == 500
    assert "META token invalid" in resp.json()["detail"]
    assert len(client.notifications) == 1


def test_download_uploads_video_and_thumbnail_to_s3(client):
    resp = client.post("/download", json={
        "source_id": "ig_SC1",
        "source_url": "https://www.instagram.com/reel/SC1/",
        "media_id": "18001",
        "thumbnail_url": "https://cdn/1.jpg",
    })

    assert resp.status_code == 200
    assert resp.json() == {
        "original_key": "https://bkt.s3.ap-southeast-3.amazonaws.com/public/videos/originals/ig_SC1.mp4",
        "thumbnail_url": "https://bkt.s3.ap-southeast-3.amazonaws.com/public/videos/thumbnails/ig_SC1.jpg",
        "success": True,
    }
    assert sorted(client.uploads) == [
        (b"THUMB", "public/videos/thumbnails/ig_SC1.jpg"),
        (b"VIDEO", "public/videos/originals/ig_SC1.mp4"),
    ]
    assert client.holder["adapter"].download_calls == [
        ("ig_SC1", "https://www.instagram.com/reel/SC1/", "18001", "https://cdn/1.jpg"),
    ]


def test_download_returns_500_when_source_fails(client):
    client.holder["adapter"] = FakeAdapter(error=SourceError("media 18001 has no media_url (licensed audio?)"))

    resp = client.post("/download", json={"source_id": "ig_SC1", "source_url": "https://www.instagram.com/reel/SC1/", "media_id": "18001"})

    assert resp.status_code == 500
    assert "licensed audio" in resp.json()["detail"]
    assert client.uploads == []


def test_download_uses_adapter_for_requested_platform(client):
    resp = client.post("/download", json={"source_id": "tt_1", "source_url": "https://tiktok.com/@x/video/1", "platform": "tiktok"})

    assert resp.status_code == 400
    assert client.holder["platforms"] == ["tiktok"]
    assert client.uploads == []
