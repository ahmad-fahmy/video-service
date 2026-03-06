# Video Service

Microservice stack for video transcoding, job monitoring, and Instagram reel scraping.

## Services

| Service | Path | Port | Description |
|---------|------|------|-------------|
| `video-backend` | `backend/` | `9011` | Go service — Kafka consumer, FFmpeg transcoder, REST API |
| `video-dashboard` | `dashboard/` | `3000` | React + Tailwind UI for job monitoring & manual retry |
| `scraper-api` | `scraper-api/` | `7000` | Python FastAPI — Instagram reel metadata & download → S3 |

## Project Structure

```
video-service/
├── backend/          # Go service (Kafka + FFmpeg + PostgreSQL)
│   ├── .env.example  # Backend env vars template
│   └── ...
├── dashboard/        # React + Tailwind monitoring dashboard
├── scraper-api/      # Instagram scraper (FastAPI + yt-dlp + boto3)
│   ├── README.md     # Scraper-api specific docs
│   ├── .env.example  # Scraper env vars template
│   └── ...
├── docker-compose.yml
└── .env.template     # Backend / shared env vars reference
```

## Quick Start (Docker Compose)

```bash
# 1. Configure backend env
cp backend/.env.sample backend/.env
# Edit backend/.env — fill in S3, Kafka, PostgreSQL credentials

# 2. Configure scraper-api env
cp scraper-api/.env.example scraper-api/.env
# Edit scraper-api/.env — fill in S3 and INSTAGRAM_COOKIE

# 3. Start all services
docker compose up --build

# 4. Access
#   Dashboard:    http://localhost:3000
#   Backend API:  http://localhost:9011
#   Scraper API:  http://localhost:7000
```

## Running Locally (Without Docker)

### Prerequisites
- **Go** 1.24+
- **Python** 3.12+ with `uv` (`pip install uv`)
- **Node.js** 20+
- **FFmpeg** (`brew install ffmpeg` on Mac)
- **PostgreSQL** + **Kafka** running

### Backend
```bash
cd backend
cp .env.sample .env   # fill in credentials
go mod tidy
go run main.go
# → http://localhost:9011
```

### Dashboard
```bash
cd dashboard
npm install
npm run dev
# → http://localhost:3000
```

### Scraper API
```bash
cd scraper-api
cp .env.example .env  # fill in S3 credentials + INSTAGRAM_COOKIE
uv sync
uv run uvicorn main:app --port 7000 --reload
# → http://localhost:7000
```

## Features

- **Job Tracking** — PostgreSQL tracks job state: PENDING → PROCESSING → SUCCESS / FAILED
- **Auto-Monitoring** — Dashboard polls job status and error logs in real time
- **Manual Retry** — Failed jobs can be retried directly from the dashboard
- **Instagram Scraping** — Fetch reel metadata and download videos directly to S3
- **Microservice Design** — Decoupled from the main Portal service via Kafka

## Resource Recommendations

| Component | CPU | RAM | Disk |
|-----------|-----|-----|------|
| video-backend | 2–4 vCPU | 4–8 GB | — |
| video-dashboard | 0.5 vCPU | 512 MB | — |
| scraper-api | 1–2 vCPU | 1–2 GB | 20 GB (tmp downloads) |
| **Total** | **4–8 vCPU** | **8–16 GB** | **100 GB SSD** |

## Service Documentation

- [`scraper-api/README.md`](scraper-api/README.md) — Instagram scraper endpoints, cookie setup, env vars
