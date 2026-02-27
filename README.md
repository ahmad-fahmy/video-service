# Video Transcoding & Monitoring Service

Restructured standalone service to handle video transcoding and job monitoring.

## Project Structure
- `backend/`: Go service (Kafka Consumer + Transcoder + REST API).
- `dashboard/`: React + Tailwind frontend for job monitoring.

## Features
- **Job Tracking**: Uses PostgreSQL to track job state (PENDING, PROCESSING, SUCCESS, FAILED).
- **Auto-Monitoring**: Dashboard polls job status and error logs.
- **Manual Retry**: Failed jobs can be retried directly from the dashboard.
- **Micro-service Design**: Decoupled from the main Portal service via Kafka.

## Deployment with Docker Compose
1. Ensure S3 and Kafka credentials are set in `backend/.env`.
2. Run everything:
   ```bash
   docker-compose up --build
   ```
3. Access Dashboard: `http://localhost:3000`
4. Access Backend API: `http://localhost:9011`

## Running Locally (Without Docker)

### Prerequisites
- **FFmpeg**: Must be installed in your system path (e.g., `brew install ffmpeg` on Mac).
- **Go**: Version 1.24+
- **Node.js**: Version 20+

### 1. Backend Service
```bash
cd backend
go mod tidy
go run main.go
```
The API will start on `http://localhost:9011` (or whatever `API_PORT` is set in `.env`).

### 2. Dashboard Service
```bash
cd dashboard
npm install
npm run dev
```
The UI will start on `http://localhost:3000`. Make sure to update `vite.config.ts` proxy if your backend port is different.

## Resource Recommendations
Refer to the individual service folders for specific requirements. Total recommended for the stack:
- **CPU**: 4-8 vCPU
- **RAM**: 8-16 GB
- **Disk**: 100 GB SSD
