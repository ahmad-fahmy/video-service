"""Test doubles for Meta Graph HTTP calls."""
import json

GRAPH = "https://graph.facebook.com/v27.0/"


class FakeResponse:
    def __init__(self, payload=None, status=200, content=b""):
        self.status_code = status
        self._payload = payload if payload is not None else {}
        self.content = content
        self.text = json.dumps(self._payload)

    def json(self):
        return self._payload

    def iter_content(self, chunk_size=8192):
        yield self.content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeHttp:
    """Route GET calls by Graph path (or absolute URL) to queued responses."""

    def __init__(self, routes):
        self.routes = {k: list(v) if isinstance(v, list) else [v] for k, v in routes.items()}
        self.calls = []

    def get(self, url, params=None, timeout=None, stream=False):
        self.calls.append((url, dict(params or {})))
        key = url[len(GRAPH):] if url.startswith(GRAPH) else url
        if params and "after" in params:
            key = f"{key}?after={params['after']}"
        queue = self.routes.get(key)
        if not queue:
            raise AssertionError(f"unexpected GET {key}")
        return queue.pop(0) if len(queue) > 1 else queue[0]


def reel(n, **overrides):
    item = {
        "id": f"1800000000000000{n}",
        "shortcode": f"SC{n}",
        "media_type": "VIDEO",
        "media_product_type": "REELS",
        "media_url": f"https://cdn.example/{n}.mp4",
        "thumbnail_url": f"https://cdn.example/{n}.jpg",
        "permalink": f"https://www.instagram.com/reel/SC{n}/",
        "caption": f"caption {n} #sehat",
        "timestamp": "2026-11-12T03:04:05+0000",
        "username": "audimarissa9898",
    }
    item.update(overrides)
    return {k: v for k, v in item.items() if v is not None}


def page(items, after=None):
    payload = {"data": items}
    if after:
        payload["paging"] = {"cursors": {"after": after}, "next": f"{GRAPH}x?after={after}"}
    return FakeResponse(payload)
