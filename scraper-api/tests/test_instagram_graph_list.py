import pytest

from app.config import Settings
from app.sources.base import SourceAuthError, SourceError
from app.sources.instagram_graph import InstagramGraphAdapter
from tests.fakes import FakeHttp, FakeResponse, page, reel

PROFILE = "https://www.instagram.com/audimarissa9898/"


def _adapter(routes):
    settings = Settings(_env_file=None, meta_access_token="tok", meta_ig_user_id="178")
    http = FakeHttp(routes)
    return InstagramGraphAdapter(settings, http=http), http


def test_list_media_keeps_only_reels_with_media_url():
    adapter, _ = _adapter({"178/media": page([
        reel(1),
        reel(2, media_type="IMAGE", media_product_type="FEED"),
        reel(3, media_url=None),
        reel(4),
    ])})

    items = adapter.list_media(PROFILE, max_videos=10, offset=0)

    assert [i.shortcode for i in items] == ["SC1", "SC4"]
    first = items[0]
    assert first.media_id == "18000000000000001"
    assert first.timestamp == 1794452645
    assert first.caption == "caption 1 #sehat"
    assert first.username == "audimarissa9898"


def test_list_media_applies_offset_across_pages_and_stops_when_full():
    adapter, http = _adapter({
        "178/media": page([reel(1), reel(2)], after="c1"),
        "178/media?after=c1": page([reel(3), reel(4)], after="c2"),
        "178/media?after=c2": page([reel(5)]),
    })

    items = adapter.list_media(PROFILE, max_videos=2, offset=1)

    assert [i.shortcode for i in items] == ["SC2", "SC3"]
    assert len(http.calls) == 2


def test_list_media_logs_reels_skipped_for_missing_media_url(capsys):
    adapter, _ = _adapter({"178/media": page([reel(3, media_url=None)])})

    assert adapter.list_media(PROFILE, max_videos=10, offset=0) == []
    assert "SC3" in capsys.readouterr().out


def test_list_media_raises_auth_error_on_invalid_token():
    adapter, _ = _adapter({"178/media": FakeResponse(
        {"error": {"message": "Error validating access token", "code": 190}}, status=400,
    )})

    with pytest.raises(SourceAuthError, match="META token invalid"):
        adapter.list_media(PROFILE, max_videos=10, offset=0)


def test_list_media_raises_source_error_on_other_graph_error():
    adapter, _ = _adapter({"178/media": FakeResponse(
        {"error": {"message": "(#4) Application request limit reached", "code": 4}}, status=400,
    )})

    with pytest.raises(SourceError, match="request limit"):
        adapter.list_media(PROFILE, max_videos=10, offset=0)


ACCOUNTS = FakeResponse({"data": [
    {"id": "p1", "instagram_business_account": {"id": "999", "username": "other"}},
    {"id": "p2", "instagram_business_account": {"id": "178", "username": "audimarissa9898"}},
    {"id": "p3"},
]})


def test_list_media_resolves_ig_user_id_from_handle_once():
    settings = Settings(_env_file=None, meta_access_token="tok", meta_ig_user_id="")
    http = FakeHttp({"me/accounts": ACCOUNTS, "178/media": page([reel(1)])})
    adapter = InstagramGraphAdapter(settings, http=http)

    adapter.list_media(PROFILE, max_videos=1, offset=0)
    adapter.list_media("https://instagram.com/AudiMarissa9898?igsh=x", max_videos=1, offset=0)

    paths = [url.rsplit("/v27.0/", 1)[1] for url, _ in http.calls]
    assert paths == ["me/accounts", "178/media", "178/media"]


def test_list_media_raises_when_handle_not_linked_to_any_page():
    settings = Settings(_env_file=None, meta_access_token="tok", meta_ig_user_id="")
    adapter = InstagramGraphAdapter(settings, http=FakeHttp({"me/accounts": ACCOUNTS}))

    with pytest.raises(SourceError, match="unknownhandle"):
        adapter.list_media("https://www.instagram.com/unknownhandle/", max_videos=1, offset=0)


class _ExplodingHttp:
    def get(self, url, params=None, timeout=None, stream=False):
        import requests
        raise requests.ConnectionError(f"Max retries exceeded with url: {url}?access_token={params['access_token']}")


def test_list_media_network_error_does_not_leak_token():
    settings = Settings(_env_file=None, meta_access_token="SECRET-TOKEN", meta_ig_user_id="178")
    adapter = InstagramGraphAdapter(settings, http=_ExplodingHttp())

    with pytest.raises(SourceError) as excinfo:
        adapter.list_media(PROFILE, max_videos=1, offset=0)
    assert "SECRET-TOKEN" not in str(excinfo.value)
    assert "ConnectionError" in str(excinfo.value)


def test_list_media_raises_on_http_error_without_error_body():
    adapter, _ = _adapter({"178/media": FakeResponse({}, status=502)})

    with pytest.raises(SourceError, match="502"):
        adapter.list_media(PROFILE, max_videos=1, offset=0)
