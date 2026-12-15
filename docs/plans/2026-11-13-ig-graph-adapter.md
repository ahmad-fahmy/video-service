# Plan: IG Graph API adapter (PR 1)

Source of decisions: `docs/research/instagram-official-api-migration.md` and the grilling session from 2026-11-11 to 2026-11-13.

## Goal
Change the scraper-api IG source from the cookie-based web endpoints to the official Instagram Graph API, behind an adapter and the `IG_SOURCE=graph|web` flag. The `/metadata` and `/download` JSONL contract stays the same. Two things change on top of it: an extra `media_id` field, and n8n edits to 3 nodes.

## Scope PR 1 (branch `feature/scraping-ig`)

### scraper-api
1. **`app/sources/base.py`**
   - `MediaItem` dataclass: `media_id, shortcode, caption, permalink, thumbnail_url, media_url, timestamp, username`.
   - `duration` and `view_count` are always `0`. Graph does not return them, and n8n and the portal fall back to `|| 0`.
   - `DownloadedMedia` dataclass: `video_path, thumbnail_path`.
   - `SourceAdapter` Protocol: `list_media(url, max_videos, offset)` and `download(source_id, source_url, media_id, thumbnail_url, dest_dir)`.
   - `SourceError` and `SourceAuthError`. `SourceAuthError` is raised when the token is invalid (Meta code 190).
2. **`app/sources/instagram_graph.py`** (`InstagramGraphAdapter`)
   - `ig_user_id` comes from `META_IG_USER_ID` first (the main path for prod).
   - Fallback: resolve the handle from the URL via `me/accounts?fields=instagram_business_account{id,username}`, which only works if the System User has the Page assigned, and cache the result in-process.
   - `list_media`:
     - Page through `GET /{ig_user_id}/media`.
     - Keep only items where `media_product_type == REELS` and `media_type == VIDEO`.
     - Skip items with no `media_url` (licensed audio) and log them.
     - Skip `offset` items, then take `max_videos`.
     - `timestamp` looks like `2026-11-12T03:04:05+0000`. Parse it with `%Y-%m-%dT%H:%M:%S%z` and convert it to epoch seconds.
   - `download`:
     - Call `GET /{media_id}?fields=media_url,thumbnail_url`, falling back to a shortcode search through `/media` when `media_id` is empty. The fallback is capped at 5 pages.
     - Stream the video and the thumbnail to `dest_dir`.
     - Raise `SourceError` if there is still no `media_url`.
3. **`app/sources/instagram_web.py`** (`InstagramWebAdapter`): wraps the existing code (`fetch_reels_metadata`, yt-dlp) without changing its behaviour.
4. **`app/sources/registry.py`**: `get_adapter(platform, settings)`. For `instagram`, `IG_SOURCE` selects graph or web. An unknown platform is a `SourceError` and the router returns 400.
5. **`app/models.py`**
   - `MetadataRequest.platform = "instagram"` (n8n already sends it).
   - `DownloadRequest.media_id: Optional[str]` and `DownloadRequest.platform = "instagram"`.
6. **`app/config.py`** adds `ig_source="web"`, `meta_access_token=""`, `meta_graph_version="v27.0"` and `meta_ig_user_id=""`.
7. **`app/routers/scraper.py`**
   - `/metadata` gets its items through the adapter, then serializes JSONL with the same keys plus `media_id`.
   - Title fallback is `Reel @{username} {DD Mon YYYY}`.
   - `/download` gets the files through the adapter. Uploading to S3 and the notifications stay in the router.
8. **`GET /health/meta`** calls `me?fields=id,name` with the token. It returns 200 when the token works and 503 when it is invalid.
9. **pytest** is added via `uv add --dev pytest`, with `testpaths = ["tests"]` so that the root `test_fetch_reels.py` is not collected. Tests live in `tests/`, and HTTP to Meta and S3 is faked.
10. **`.env.example`** and the README document the new env vars and how to get a System User token.

### n8n (`social-scraper.json`, imported manually after deploy)
- **Parse Video List**: add `mediaId: video.media_id || ''`.
- **Download & Upload ke S3**: add the `media_id` and `platform` params (`/download` picks its adapter by `platform`).
- **Hitung Statistik**: `newVideoOffset = 0`. Scheduled runs always fetch the latest videos, and offset is only for manual backfill.

### Docs
- Commit `docs/research/…` and this plan.

## Test seams
| Seam | What is tested | Fake |
|---|---|---|
| `InstagramGraphAdapter.list_media` | REELS filter, licensed audio skipped, offset and paging, handle resolve, error 190 maps to `SourceAuthError` | HTTP session (Meta responses) |
| `InstagramGraphAdapter.download` | refresh by media_id, shortcode fallback, missing `media_url` raises an error | HTTP session |
| `POST /metadata` (TestClient) | JSONL shape (`id`=shortcode, `media_id`, epoch `timestamp`, title fallback), unknown platform returns 400 | adapter in the registry |
| `POST /download` (TestClient) | S3 key `public/videos/originals/<source_id>.mp4`, response contract | adapter and storage |
| `GET /health/meta` | 200 when the token works, 503 when it is invalid | HTTP session |

## Rollout
0. **Before the first run of the newly imported n8n JSON** (in both `web` and `graph` mode), reset `video_offset` on every account to `0` with `PUT /api/social-accounts/:id`. "Hitung Statistik" only saves 0 *after* a run, so the first run would still use the old offset (30–60+) and skip the newest reels.
1. Merge, then deploy to staging with `IG_SOURCE=graph` and the dummy token (BM Audim). Import the n8n JSON and run it.
2. Prod BM Eka: create the App and System User, then do a read-only dry-run (`/health/meta` and `/metadata`, no download). Check what share of reels are licensed. If it is above 30%, revisit Q4.
3. Prod: set `IG_SOURCE=graph` and run in parallel for 1–2 weeks. Then log out of the cookie session.

## Out of scope (separate PR or ticket)
- PR 2 cleanup: web adapter, cookie router, yt-dlp, `cookies/instagram.txt`, `instagram-cookie-refresh.json`, `test_fetch_reels.py`.
- CMS "Scrape Now" fix.
- Hardcoded `notification_api_key` in `config.py`.

## Implementation status (2026-11-13)
- All of PR 1 is implemented, and 28 pytest tests pass (`uv run pytest`).
- Multiple IG accounts (all owned by the hospital) are supported with one token. Leave `META_IG_USER_ID` empty. Each `account_url` is resolved through `me/accounts`, the shortcode fallback searches every linked account, and `/health/meta` lists all linked accounts.
- Request/network errors to Graph and the CDN are wrapped without the URL, so the token and the signed URL never reach logs or responses.
- **Not yet tested live** against the real Graph API, S3 or n8n. That needs a local smoke test with the dummy token.
