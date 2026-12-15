import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.routers.health import get_graph_adapter
from app.sources.instagram_graph import InstagramGraphAdapter
from main import app
from tests.fakes import FakeHttp, FakeResponse


@pytest.fixture
def client_with(request):
    def build(routes, ig_user_id="178"):
        settings = Settings(_env_file=None, meta_access_token="tok", meta_ig_user_id=ig_user_id)
        app.dependency_overrides[get_graph_adapter] = lambda: InstagramGraphAdapter(settings, http=FakeHttp(routes))
        return TestClient(app)
    yield build
    app.dependency_overrides.clear()


def test_health_meta_ok_when_token_valid(client_with):
    client = client_with({
        "me": FakeResponse({"id": "61500", "name": "video-scraper-bot"}),
        "178": FakeResponse({"id": "178", "username": "audimarissa9898"}),
    })

    resp = client.get("/health/meta")

    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "token_owner": "video-scraper-bot",
        "ig_accounts": [{"id": "178", "username": "audimarissa9898"}],
    }


def test_health_meta_lists_every_linked_account_when_ig_user_id_empty(client_with):
    client = client_with({
        "me": FakeResponse({"id": "61500", "name": "video-scraper-bot"}),
        "me/accounts": FakeResponse({"data": [
            {"id": "p1", "instagram_business_account": {"id": "111", "username": "ekahospital"}},
            {"id": "p2", "instagram_business_account": {"id": "222", "username": "ekahospital_bsd"}},
            {"id": "p3"},
        ]}),
    }, ig_user_id="")

    resp = client.get("/health/meta")

    assert resp.status_code == 200
    assert resp.json()["ig_accounts"] == [
        {"id": "111", "username": "ekahospital"},
        {"id": "222", "username": "ekahospital_bsd"},
    ]


def test_health_meta_503_when_token_invalid(client_with):
    client = client_with({"me": FakeResponse({"error": {"message": "Session has expired", "code": 190}}, status=400)})

    resp = client.get("/health/meta")

    assert resp.status_code == 503
    assert "META token invalid" in resp.json()["detail"]
