import pytest

from app.config import Settings
from app.sources.base import SourceError
from app.sources.instagram_graph import InstagramGraphAdapter
from tests.fakes import FakeHttp, FakeResponse, page, reel

FRESH = {"media_url": "https://cdn.example/fresh.mp4", "thumbnail_url": "https://cdn.example/fresh.jpg"}


def _adapter(routes):
    settings = Settings(_env_file=None, meta_access_token="tok", meta_ig_user_id="178")
    http = FakeHttp(routes)
    return InstagramGraphAdapter(settings, http=http), http


def _files():
    return {
        "https://cdn.example/fresh.mp4": FakeResponse(content=b"VIDEO"),
        "https://cdn.example/fresh.jpg": FakeResponse(content=b"THUMB"),
    }


def test_download_refreshes_media_url_by_media_id(tmp_path):
    adapter, _ = _adapter({"18001": FakeResponse({"id": "18001", **FRESH}), **_files()})

    result = adapter.download(
        source_id="ig_SC1",
        source_url="https://www.instagram.com/reel/SC1/",
        media_id="18001",
        thumbnail_url="https://cdn.example/expired.jpg",
        dest_dir=str(tmp_path),
    )

    assert open(result.video_path, "rb").read() == b"VIDEO"
    assert result.video_path.endswith("ig_SC1.mp4")
    assert open(result.thumbnail_path, "rb").read() == b"THUMB"


def test_download_finds_media_by_shortcode_when_media_id_missing(tmp_path):
    adapter, _ = _adapter({
        "178/media": page([reel(1)], after="c1"),
        "178/media?after=c1": page([reel(7, id="18007")]),
        "18007": FakeResponse({"id": "18007", **FRESH}),
        **_files(),
    })

    result = adapter.download("ig_SC7", "https://www.instagram.com/reel/SC7/", None, None, str(tmp_path))

    assert open(result.video_path, "rb").read() == b"VIDEO"


def test_download_shortcode_search_stops_after_five_pages(tmp_path):
    routes = {"178/media": page([reel(0)], after="c1")}
    for n in range(1, 6):
        routes[f"178/media?after=c{n}"] = page([reel(n)], after=f"c{n + 1}")
    adapter, http = _adapter(routes)

    with pytest.raises(SourceError, match="SC99"):
        adapter.download("ig_SC99", "https://www.instagram.com/reel/SC99/", None, None, str(tmp_path))
    assert len(http.calls) == 5


def test_download_fails_when_media_has_no_media_url(tmp_path):
    adapter, _ = _adapter({"18001": FakeResponse({"id": "18001", "thumbnail_url": FRESH["thumbnail_url"]})})

    with pytest.raises(SourceError, match="media_url"):
        adapter.download("ig_SC1", "https://www.instagram.com/reel/SC1/", "18001", None, str(tmp_path))


def test_download_shortcode_fallback_uses_the_only_linked_account_without_ig_user_id(tmp_path):
    settings = Settings(_env_file=None, meta_access_token="tok", meta_ig_user_id="")
    http = FakeHttp({
        "me/accounts": FakeResponse({"data": [
            {"id": "p2", "instagram_business_account": {"id": "178", "username": "audimarissa9898"}},
        ]}),
        "178/media": page([reel(1, id="18001")]),
        "18001": FakeResponse({"id": "18001", **FRESH}),
        **_files(),
    })
    adapter = InstagramGraphAdapter(settings, http=http)

    result = adapter.download("ig_SC1", "https://www.instagram.com/reel/SC1/", "", None, str(tmp_path))

    assert open(result.video_path, "rb").read() == b"VIDEO"


def test_download_file_error_does_not_leak_signed_url(tmp_path):
    adapter, _ = _adapter({
        "18001": FakeResponse({"id": "18001", **FRESH}),
        "https://cdn.example/fresh.mp4": FakeResponse(status=403),
    })

    with pytest.raises(SourceError) as excinfo:
        adapter.download("ig_SC1", "https://www.instagram.com/reel/SC1/", "18001", None, str(tmp_path))
    assert "cdn.example" not in str(excinfo.value)


def test_download_shortcode_fallback_searches_every_linked_account(tmp_path):
    settings = Settings(_env_file=None, meta_access_token="tok", meta_ig_user_id="")
    http = FakeHttp({
        "me/accounts": FakeResponse({"data": [
            {"id": "p1", "instagram_business_account": {"id": "111", "username": "ekahospital"}},
            {"id": "p2", "instagram_business_account": {"id": "222", "username": "ekahospital_bsd"}},
        ]}),
        "111/media": page([reel(1)]),
        "222/media": page([reel(9, id="18009")]),
        "18009": FakeResponse({"id": "18009", **FRESH}),
        **_files(),
    })
    adapter = InstagramGraphAdapter(settings, http=http)

    result = adapter.download("ig_SC9", "https://www.instagram.com/reel/SC9/", None, None, str(tmp_path))

    assert open(result.video_path, "rb").read() == b"VIDEO"
