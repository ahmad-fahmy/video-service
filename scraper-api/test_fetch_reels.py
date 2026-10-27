"""Self-check for fetch_reels_metadata: clips filter, offset, paging, stale doc_id."""
import json
import tempfile

from app.config import Settings
from app.services import instagram as ig

DASH = '<MPD mediaPresentationDuration="PT84.5S"></MPD>'


def _node(code, product_type="clips"):
    return {"node": {
        "code": code, "product_type": product_type,
        "caption": {"text": f"caption {code} #tag"},
        "image_versions2": {"candidates": [{"url": f"https://cdn/{code}.jpg"}]},
        "taken_at": 1700000000, "video_dash_manifest": DASH,
    }}


class _Resp:
    def __init__(self, payload, status=200, ct="application/json"):
        self.status_code, self._p, self.headers, self.text = status, payload, {"content-type": ct}, json.dumps(payload)

    def json(self):
        return self._p


def _page(codes, has_next, cursor=None, types=None):
    types = types or {}
    return {"data": {ig._TIMELINE_KEY: {
        "edges": [_node(c, types.get(c, "clips")) for c in codes],
        "page_info": {"has_next_page": has_next, "end_cursor": cursor},
    }}}


def _settings(tmp):
    st = Settings(cookies_dir=tmp)
    ig.write_netscape_cookie_file("sessionid=abc; csrftoken=xyz", tmp)
    return st


def test_duration_formats():
    """Instagram writes both PT70.1S and the full PT0H0M39.1S — both must parse."""
    def d(v):
        return ig._duration_seconds({"video_dash_manifest": f'<MPD mediaPresentationDuration="{v}"></MPD>'})

    assert d("PT70.12281S") == 70.12281
    assert d("PT0H0M39.103S") == 39.103          # older reels, seen on @lifeatekahospital
    assert d("PT1M24.5S") == 84.5
    assert d("PT1H2M3S") == 3723.0
    assert ig._duration_seconds({}) == 0.0       # no manifest at all
    print("ok (duration formats)")


def test():
    with tempfile.TemporaryDirectory() as tmp:
        st = _settings(tmp)
        url = "https://www.instagram.com/eka_hospital/reels/"
        profile = _Resp({}, ct="text/html")
        profile.text = '..."DTSGInitialData",[],{"token":"DTSG1"}...'
        ig.requests.get = lambda *a, **k: profile

        # 0. graphql POST carries fb_dtsg + friendly name (without them IG 302s to the HTML shell)
        sent = {}
        ig.requests.post = lambda *a, **k: sent.update(k) or _Resp(_page([], False))
        ig.fetch_reels_metadata(url, 1, 0, st)
        assert sent["data"]["fb_dtsg"] == "DTSG1", sent["data"]
        assert sent["headers"]["X-FB-Friendly-Name"] == "PolarisProfilePostsQuery"

        # 1. non-reels are filtered out; duration comes from the DASH manifest
        #    (JSON arrives as text/javascript once fb_dtsg is sent)
        pages = [_page(["a", "b", "c"], False, types={"b": "feed", "c": "carousel_container"})]
        ig.requests.post = lambda *a, **k: _Resp(pages[0], ct="text/javascript; charset=utf-8")
        out = ig.fetch_reels_metadata(url, 10, 0, st)
        rows = [json.loads(l) for l in out["stdout"].splitlines()]
        assert out["returncode"] == 0
        assert [r["id"] for r in rows] == ["a"], rows
        assert rows[0]["duration"] == 84.5, rows[0]["duration"]
        assert rows[0]["tags"] == ["tag"], rows[0]["tags"]
        assert rows[0]["account_handler"] == "eka_hospital"

        # 2. paging follows end_cursor and stops at max_videos
        seq = [_page(["a", "b"], True, "CUR1"), _page(["c", "d"], False)]
        seen = []

        def paged(*a, **k):
            v = json.loads(k["data"]["variables"])
            seen.append(v.get("after"))
            return _Resp(seq[len(seen) - 1])

        ig.requests.post = paged
        out = ig.fetch_reels_metadata(url, 3, 0, st)
        assert [json.loads(l)["id"] for l in out["stdout"].splitlines()] == ["a", "b", "c"]
        assert seen == [None, "CUR1"], seen

        # 3. video_offset skips from the front
        ig.requests.post = lambda *a, **k: _Resp(_page(["a", "b", "c"], False))
        out = ig.fetch_reels_metadata(url, 2, 1, st)
        assert [json.loads(l)["id"] for l in out["stdout"].splitlines()] == ["b", "c"]

        # 4. a rotated doc_id gives data:null — must fail loudly, not silently return zero reels
        ig.requests.post = lambda *a, **k: _Resp({"data": None, "errors": [{"message": "execution error"}]})
        out = ig.fetch_reels_metadata(url, 5, 0, st)
        assert out["returncode"] == 1
        assert "doc_id" in out["stderr"] and "stale" in out["stderr"], out["stderr"]

        # 5. HTML instead of JSON (endpoint gated) is reported, not fed to .json()
        ig.requests.post = lambda *a, **k: _Resp({}, 200, "text/html")
        out = ig.fetch_reels_metadata(url, 5, 0, st)
        assert out["returncode"] == 1 and "text/html" in out["stderr"], out["stderr"]

        # 6. dead cookie is named explicitly
        ig.requests.post = lambda *a, **k: _Resp({}, 401, "text/html")
        out = ig.fetch_reels_metadata(url, 5, 0, st)
        assert "COOKIE DEAD" in out["stderr"], out["stderr"]

        # 6b. profile page without fb_dtsg (logged out / checkpoint) fails before graphql
        profile.text = "<html>login</html>"
        out = ig.fetch_reels_metadata(url, 5, 0, st)
        assert out["returncode"] == 1 and "fb_dtsg" in out["stderr"], out["stderr"]

        # 7. no sessionid at all
        # empty dir AND no env cookie -> nothing to authenticate with
        empty = Settings(cookies_dir=tempfile.mkdtemp(), instagram_cookie="")
        out = ig.fetch_reels_metadata(url, 5, 0, empty)
        assert out["returncode"] == 1 and "sessionid" in out["stderr"]

    print("ok")


if __name__ == "__main__":
    test_duration_formats()
    test()
