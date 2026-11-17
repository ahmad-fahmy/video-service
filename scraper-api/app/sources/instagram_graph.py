"""Instagram source via the official Meta Graph API (Facebook Login flavour)."""
import os
from datetime import datetime
from urllib.parse import urlparse
from typing import Optional

import requests

from app.config import Settings
from app.sources.base import DownloadedMedia, MediaItem, SourceAuthError, SourceError

_SHORTCODE_SEARCH_MAX_PAGES = 5

_MEDIA_FIELDS = (
    "id,shortcode,media_type,media_product_type,media_url,"
    "thumbnail_url,permalink,caption,timestamp,username"
)


def _epoch(raw: str) -> int:
    return int(datetime.strptime(raw, "%Y-%m-%dT%H:%M:%S%z").timestamp())


def _to_item(media: dict) -> MediaItem:
    return MediaItem(
        media_id=media["id"],
        shortcode=media.get("shortcode", ""),
        caption=media.get("caption", ""),
        permalink=media.get("permalink", ""),
        thumbnail_url=media.get("thumbnail_url", ""),
        timestamp=_epoch(media["timestamp"]) if media.get("timestamp") else 0,
        username=media.get("username", ""),
    )


def _handle_from_url(url: str) -> str:
    path = urlparse(url if "://" in url else f"https://{url}").path
    return path.strip("/").split("/")[0].lstrip("@").lower()


def _shortcode_from(source_url: str, source_id: str) -> str:
    parts = [p for p in urlparse(source_url).path.split("/") if p]
    if len(parts) >= 2 and parts[0] in ("reel", "reels", "p", "tv"):
        return parts[1]
    return source_id.split("_", 1)[-1]


def _is_downloadable_reel(media: dict) -> bool:
    return (
        media.get("media_product_type") == "REELS"
        and media.get("media_type") == "VIDEO"
        and bool(media.get("media_url"))
    )


class InstagramGraphAdapter:
    def __init__(self, settings: Settings, http: Optional[object] = None):
        self._settings = settings
        self._http = http or requests.Session()
        self._base = f"https://graph.facebook.com/{settings.meta_graph_version}/"
        self._ig_user_ids: dict[str, str] = {}

    def _get(self, path: str, params: dict) -> dict:
        try:
            resp = self._http.get(
                self._base + path,
                params={**params, "access_token": self._settings.meta_access_token},
                timeout=30,
            )
            payload = resp.json()
        except Exception as exc:
            # Exception text may contain the request URL incl. access_token
            raise SourceError(f"Graph request failed: {type(exc).__name__}") from None
        error = payload.get("error") if isinstance(payload, dict) else None
        if error:
            message = error.get("message", "unknown Graph API error")
            if error.get("code") == 190:
                raise SourceAuthError(f"META token invalid: {message}")
            raise SourceError(f"Graph API error {error.get('code')}: {message}")
        if resp.status_code >= 400:
            raise SourceError(f"Graph API HTTP {resp.status_code}")
        return payload

    def _linked_accounts(self) -> dict[str, str]:
        if not self._ig_user_ids:
            payload = self._get("me/accounts", {"fields": "instagram_business_account{id,username}", "limit": 100})
            for page in payload.get("data", []):
                account = page.get("instagram_business_account") or {}
                if account.get("id"):
                    self._ig_user_ids[account.get("username", "").lower()] = account["id"]
        return self._ig_user_ids

    def _resolve_ig_user_id(self, handle: Optional[str]) -> str:
        if self._settings.meta_ig_user_id:
            return self._settings.meta_ig_user_id
        accounts = self._linked_accounts()
        if handle in accounts:
            return accounts[handle]
        if handle is None and len(accounts) == 1:
            return next(iter(accounts.values()))
        raise SourceError(f"IG account @{handle} is not linked to any Page of this token")

    def _iter_media(self, ig_user_id: str, max_pages: Optional[int] = None):
        params = {"fields": _MEDIA_FIELDS, "limit": 50}
        pages = 0
        while True:
            payload = self._get(f"{ig_user_id}/media", params)
            yield from payload.get("data", [])
            pages += 1
            after = ((payload.get("paging") or {}).get("cursors") or {}).get("after")
            if not (payload.get("paging") or {}).get("next") or not after:
                return
            if max_pages and pages >= max_pages:
                return
            params = {**params, "after": after}

    def list_media(self, url: str, max_videos: int, offset: int) -> list[MediaItem]:
        ig_user_id = self._resolve_ig_user_id(_handle_from_url(url))
        items: list[MediaItem] = []
        skipped = 0
        for media in self._iter_media(ig_user_id):
            if not _is_downloadable_reel(media):
                if media.get("media_product_type") == "REELS":
                    print(f"[instagram_graph] skip {media.get('shortcode')}: no media_url (licensed audio?)", flush=True)
                continue
            if skipped < offset:
                skipped += 1
                continue
            items.append(_to_item(media))
            if len(items) >= max_videos:
                break
        return items

    def _search_ig_user_ids(self) -> list[str]:
        if self._settings.meta_ig_user_id:
            return [self._settings.meta_ig_user_id]
        return list(self._linked_accounts().values())

    def _find_media_id(self, shortcode: str) -> str:
        for ig_user_id in self._search_ig_user_ids():
            for media in self._iter_media(ig_user_id, max_pages=_SHORTCODE_SEARCH_MAX_PAGES):
                if media.get("shortcode") == shortcode:
                    return media["id"]
        raise SourceError(f"media {shortcode} not found in the latest {_SHORTCODE_SEARCH_MAX_PAGES} pages of any linked account")

    def _save(self, url: str, path: str) -> None:
        try:
            with self._http.get(url, stream=True, timeout=300) as resp:
                if resp.status_code >= 400:
                    raise SourceError(f"media file HTTP {resp.status_code}")
                with open(path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=1024 * 1024):
                        f.write(chunk)
        except SourceError:
            raise
        except Exception as exc:
            # Exception text may contain the signed CDN URL
            raise SourceError(f"media file download failed: {type(exc).__name__}") from None

    def download(
        self,
        source_id: str,
        source_url: str,
        media_id: Optional[str],
        thumbnail_url: Optional[str],
        dest_dir: str,
    ) -> DownloadedMedia:
        if not media_id:
            media_id = self._find_media_id(_shortcode_from(source_url, source_id))
        media = self._get(media_id, {"fields": "media_url,thumbnail_url"})
        if not media.get("media_url"):
            raise SourceError(f"media {media_id} has no media_url (licensed audio?)")

        video_path = os.path.join(dest_dir, f"{source_id}.mp4")
        self._save(media["media_url"], video_path)

        thumbnail_path = None
        fresh_thumbnail = media.get("thumbnail_url") or thumbnail_url
        if fresh_thumbnail:
            thumbnail_path = os.path.join(dest_dir, f"{source_id}_thumb.jpg")
            try:
                self._save(fresh_thumbnail, thumbnail_path)
            except Exception as exc:
                print(f"[instagram_graph] thumbnail failed for {source_id}: {exc}", flush=True)
                thumbnail_path = None
        return DownloadedMedia(video_path=video_path, thumbnail_path=thumbnail_path)

    def check(self) -> dict:
        owner = self._get("me", {"fields": "id,name"})
        if self._settings.meta_ig_user_id:
            account = self._get(self._settings.meta_ig_user_id, {"fields": "id,username"})
            accounts = [{"id": account.get("id", ""), "username": account.get("username", "")}]
        else:
            accounts = [{"id": i, "username": u} for u, i in self._linked_accounts().items()]
        return {
            "status": "ok",
            "token_owner": owner.get("name", owner.get("id", "")),
            "ig_accounts": accounts,
        }
