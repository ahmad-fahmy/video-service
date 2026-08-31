"""Self-check for resolve_user_id: cache hit, persistence, and topsearch fallback."""
import tempfile

from app.config import Settings
from app.services import instagram as ig


class _Resp:
    def __init__(self, status_code, json_data=None, text="", content_type="application/json"):
        self.status_code = status_code
        self._json = json_data
        self.text = text
        self.headers = {"content-type": content_type}

    def json(self):
        return self._json


def _settings(tmp):
    return Settings(cookies_dir=tmp)


def test():
    with tempfile.TemporaryDirectory() as tmp:
        st = _settings(tmp)
        calls = []

        def fake_get(url, **kw):
            calls.append(url)
            if "web_profile_info" in url:
                return _Resp(400, text='{"message":"laser.provider ... deleted"}')
            return _Resp(200, {"users": [{"user": {"username": "MyCardia.EkaHospital", "pk": 72729931090}}]})

        ig.requests.get = fake_get

        # 1. web_profile_info 400 → falls through to topsearch
        uid, err = ig.resolve_user_id("mycardia.ekahospital", {}, {}, st)
        assert uid == "72729931090", uid
        assert err == "", err
        assert len(calls) == 2, calls

        # 2. second call is served from the persisted cache — no HTTP at all
        uid2, _ = ig.resolve_user_id("mycardia.ekahospital", {}, {}, st)
        assert uid2 == "72729931090"
        assert len(calls) == 2, f"cache miss, extra calls: {calls}"

        # 3. cache survives a fresh process (it is a file, not a global)
        uid3, _ = ig.resolve_user_id("mycardia.ekahospital", {}, {}, _settings(tmp))
        assert uid3 == "72729931090"
        assert len(calls) == 2

        # 4. both endpoints down → error names both, nothing cached
        def all_down(url, **kw):
            calls.append(url)
            return _Resp(429, text="blocked", content_type="text/html")

        ig.requests.get = all_down
        uid4, err4 = ig.resolve_user_id("someone.else", {}, {}, st)
        assert uid4 == ""
        assert "web_profile_info 429" in err4 and "topsearch 429" in err4, err4
        assert ig._load_user_ids(st) == {"mycardia.ekahospital": "72729931090"}

    print("ok")


if __name__ == "__main__":
    test()
