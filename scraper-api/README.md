# scraper-api

Instagram reel scraper microservice — wraps `yt-dlp` + Instagram's internal web API and uploads downloaded videos directly to S3.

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
| `INSTAGRAM_COOKIE` | — | — | Raw browser Cookie header string |
| `COOKIES_DIR` | — | `/cookies` | Directory for Netscape cookie files |

---

## API Endpoints

### `GET /health`
Liveness probe.
```json
{ "status": "ok" }
```

---

### `POST /metadata`
Fetch the latest reels from an Instagram profile.

**Request**
```json
{
  "url": "https://www.instagram.com/username/",
  "max_videos": 10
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

Each line in `stdout` is a JSON object with fields: `id`, `title`, `description`, `url`, `webpage_url`, `thumbnail`, `duration`, `tags`, `view_count`.

> Requires a valid Instagram session cookie (see [Cookie Setup](#cookie-setup)).

---

### `POST /download`
Download a reel via `yt-dlp` and upload it to S3 as `originals/<source_id>.mp4`.

**Request**
```json
{
  "source_id": "ig_shortcode123",
  "source_url": "https://www.instagram.com/reel/shortcode123/"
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
