# scraper-api

Instagram reel scraper microservice. It reads reels through a **source adapter** and uploads the downloaded videos directly to S3. The adapter is selected by `IG_SOURCE`:

- `graph`: the official Meta Instagram Graph API. Recommended.
- `web`: legacy `yt-dlp` + cookie-based Instagram web API.

Built with **FastAPI** (`uv`-managed), designed to run as a sidecar service alongside `video-service`.

---

## Quick Start

### Local Development

```bash
# 1. Install uv (if not installed)
pip install uv

# 2. Install dependencies
uv sync

# 3. Configure environment
cp .env.example .env
# Edit .env — fill in S3_* and INSTAGRAM_COOKIE

# 4. Run
uv run uvicorn main:app --host 0.0.0.0 --port 7000 --reload
```

### Docker

```bash
# From the video-service root:
docker compose build scraper-api
docker compose up scraper-api -d

curl http://localhost:7000/health
```

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `S3_ACCESS_KEY` | ✅ | — | AWS / MinIO access key |
| `S3_SECRET_KEY` | ✅ | — | AWS / MinIO secret key |
| `S3_BUCKET` | ✅ | — | Target bucket name |
| `S3_REGION` | — | `ap-southeast-3` | AWS region |
| `S3_ENDPOINT` | — | _(empty = AWS)_ | Custom endpoint for MinIO/LocalStack |
| `IG_SOURCE` | — | `web` | `graph` (official Meta API) or `web` (legacy cookie + yt-dlp) |
| `META_ACCESS_TOKEN` | graph | — | System User token (`instagram_basic`, `pages_show_list`, `pages_read_engagement`) |
| `META_GRAPH_VERSION` | — | `v27.0` | Graph API version |
| `META_IG_USER_ID` | — | _(resolved from handle)_ | Only for a single account. Leave it empty for multiple accounts: each `account_url` is resolved through `me/accounts` |
| `INSTAGRAM_COOKIE` | web | — | Raw browser Cookie header string |
| `COOKIES_DIR` | — | `/cookies` | Directory for Netscape cookie files |

---

## API Endpoints

### `GET /health`
Liveness probe.
```json
{ "status": "ok" }
```

### `GET /health/meta`
Checks that `META_ACCESS_TOKEN` is valid and lists the IG business accounts it can read. Every IG account to scrape must be linked to a Page that is assigned to the System User. It returns `503` when the token is invalid or expired.
```json
{ "status": "ok", "token_owner": "video-scraper-bot", "ig_accounts": [{ "id": "178…", "username": "ekahospital" }] }
```

---

### `POST /metadata`
Fetch the latest reels from an Instagram profile.

**Request**
```json
{
  "url": "https://www.instagram.com/username/",
  "platform": "instagram",
  "max_videos": 10,
  "video_offset": 0
}
```

**Response**
```json
{
  "stdout": "<JSONL — one JSON object per reel>",
  "stderr": "",
  "returncode": 0
}
```

Each line in `stdout` is a JSON object with fields: `id` (shortcode), `media_id`, `title`, `description`, `url`, `webpage_url`, `thumbnail`, `duration`, `timestamp`, `tags`, `view_count`, `account_handler`.

- `video_offset` skips the newest N reels. Use it only for a manual backfill.
- If the caption is empty, `title` falls back to `Reel @<username> <DD Mon YYYY>`.
- In `graph` mode, `media_id` is the Graph media id. `duration` and `view_count` are always `0`, and reels without `media_url` (licensed audio) are skipped.
- In `web` mode, a valid Instagram session cookie is required (see [Cookie Setup](#cookie-setup)), and `media_id` is empty.

---

### `POST /download`
Download a reel through the source adapter and upload it to S3 as `public/videos/originals/<source_id>.mp4`, with the thumbnail at `public/videos/thumbnails/<source_id>.jpg`.

In `graph` mode, a fresh `media_url` is fetched with `media_id`, because the URL from `/metadata` expires after about one day. If `media_id` is empty, the reel is looked up by the shortcode from `source_url` in the newest 5 pages of every linked account.

**Request**
```json
{
  "source_id": "ig_shortcode123",
  "source_url": "https://www.instagram.com/reel/shortcode123/",
  "media_id": "18012345678901234",
  "thumbnail_url": "https://..."
}
```

**Response**
```json
{
  "original_key": "originals/ig_shortcode123.mp4",
  "success": true
}
```

---

### `POST /instagram/cookie`
Set / refresh the Instagram session cookie at runtime (persisted to `/cookies/instagram.txt`).

**Request**
```json
{
  "cookie": "sessionid=xxx; csrftoken=yyy; ds_user_id=zzz; ..."
}
```

**Response**
```json
{ "success": true, "expires_at": "2027-03-05T00:00:00+00:00", "user_id": "12345" }
```

---

## Cookie Setup

Instagram requires a valid browser session to access the reels API.

1. Open [instagram.com](https://www.instagram.com) in Chrome and log in.
2. Open **DevTools** → **Network** tab → click any `instagram.com` request.
3. Under **Request Headers**, copy the full value of the **`Cookie`** header.
4. Either:
   - Set `INSTAGRAM_COOKIE=<paste>` in `.env` before starting the service, **or**
   - POST it at runtime: `POST /instagram/cookie { "cookie": "<paste>" }`

Cookies are persisted in `cookies/instagram.txt` (Netscape format) so they survive restarts.

---

## Project Structure

```
scraper-api/
├── main.py           # FastAPI application
├── app/sources/      # Source adapters (base, registry, instagram_graph, instagram_web)
├── tests/            # pytest (uv run pytest)
├── pyproject.toml    # uv project + dependencies
├── Dockerfile        # python:3.12-slim + ffmpeg + uv
├── .env.example      # Environment variable template
└── cookies/          # Netscape cookie files (mounted volume in Docker)
```

---

## Dependencies

| Package | Purpose |
|---------|---------|
| `fastapi` + `uvicorn` | Web framework |
| `yt-dlp` | Video download |
| `boto3` | S3 upload |
| `requests` | Instagram web API calls |
| `instaloader` | Instagram session utilities |
