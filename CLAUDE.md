# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Monorepo of three independently-deployed services for video transcoding and Instagram reel scraping. Decoupled from the main **Eka Portal** via Kafka + HTTP callbacks.

| Service | Path | Port | Stack |
|---------|------|------|-------|
| `video-backend` | `backend/` | `9011` (docker) | Go 1.24, Echo v4, GORM/Postgres, kafka-go, aws-sdk-go-v2 |
| `video-dashboard` | `dashboard/` | `3000` | React 18, Vite, TypeScript, Tailwind |
| `scraper-api` | `scraper-api/` | `7000` | Python 3.12, FastAPI, yt-dlp, boto3 (uv-managed) |

## Commands

```bash
# Backend (Go) — from backend/
go run main.go              # runs API server + Kafka worker together
go build ./...
go test ./...
go test ./internal/worker   # single package
go vet ./...

# Dashboard — from dashboard/
npm run dev                 # vite dev server
npm run build               # tsc + vite build

# Scraper API — from scraper-api/
uv sync
uv run uvicorn main:app --port 7000 --reload

# Everything via Docker
docker compose up --build
```

No repo-wide Makefile or test runner — each service builds/tests on its own.

## Architecture

### backend/ — one binary, two roles
`main.go` boots both concurrently: `config.SetupDB()` + `config.SetupS3()`, then `go api.StartHTTPServer()` (Echo REST API) and `worker.StartKafkaWorker()` (blocking Kafka consumer).

- **Transcoding worker** (`internal/worker/worker.go`): consumes the `KAFKA_TOPIC_VIDEO_TRANSCODING` topic (group `video-transcoder-group`), writes a `TranscodingJob` row (PENDING→PROCESSING→SUCCESS/FAILED), downloads source from S3, runs FFmpeg per quality in `domain.DefaultVideoQualities` (currently 360p + 720p; 1080p is commented out in `domain/models.go`), uploads renditions, then POSTs a callback to the Portal.
- **REST API** (`internal/api/`): serves the dashboard. Routes for transcoding jobs (`/api/jobs`), plus scraping management — `/api/social-accounts`, `/api/scraping-runs`, `/api/summary`. These scraping tables are driven by an external orchestrator (see below), not by this backend directly.
- Layering: `api/` (handlers) → `usecase/` (business logic, one file per domain) → `config.DB` GORM. `domain/models.go` holds all models, constants, and payload structs. `pkg/helper` has shared response envelopes (`JSONPaginationResponse`, etc.).
- **GORM AutoMigrate** runs on startup (`config.SetupDB`) for `TranscodingJob`, `SocialAccount`, `ScrapingRun` — schema changes = edit the struct, no separate migration files. Table names are overridden via `TableName()` (`video_transcoding_jobs`, `video_social_accounts`, `video_scraping_runs`).

### scraper-api/ — stateless
No database. `app/routers/scraper.py` exposes `POST /metadata` (list a profile's reels via Instagram web API) and `POST /download` (yt-dlp → S3 `originals/<id>.mp4`). `POST /instagram/cookie` refreshes the session cookie (persisted Netscape format under `cookies/`). Requires a valid Instagram session cookie to work at all — see `scraper-api/README.md`.

### Data / control flow
- Transcoding: Portal → Kafka → worker → S3 + Postgres → HTTP callback → Portal.
- Scraping: an external workflow orchestrator (n8n-style; note the `ScrapingRun.ExecutionURL` field and "Workflow" commits) calls the backend's `/api/social-accounts` + `/api/scraping-runs` to track runs, and calls `scraper-api` to fetch/download reels. This backend stores the scraping *state*; scraper-api does the actual scraping.

## Gotchas

- **Env var naming differs per service.** Backend uses `SQL_DB_WRITE_DSN`, `KAFKA_BROKERS`, `KAFKA_TOPIC_VIDEO_TRANSCODING`, `API_PORT`, and S3 keys suffixed `_PORTAL` (`S3_ACCESS_KEY_PORTAL`, `S3_REGION_PORTAL`, `S3_ENDPOINT_PORTAL`, …). Scraper-api uses unsuffixed `S3_ACCESS_KEY`, `S3_BUCKET`, `INSTAGRAM_COOKIE`, etc.
- `API_PORT` defaults to `9000` in code (`api/handler.go`) but docker-compose maps `9011`; set it explicitly.
- The Kafka worker has a custom `kafkaResolver` that remaps `localhost`/`127.0.0.1` to `host.docker.internal` — works around brokers advertising `localhost` when the worker runs in Docker.
- CI is GitLab (`.gitlab-ci.yml`), split by path: `backend/**` and `scraper-api/**` trigger separate child pipelines. Branches: `main`, `staging`, `train`.
