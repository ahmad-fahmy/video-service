# Video Service Architecture

This document outlines the architecture of the `video-service`, its internal components, and its integration with the Eka Portal.

## System Context Diagram

The high-level interaction between the `video-service`, its users (via Portal), and external infrastructure.

```mermaid
graph TD
    User["User (Internal Admin)"]
    Portal["Eka Portal (Web App)"]
    VideoService["Video Service (Transcoder)"]
    S3["S3 Storage (AWS/Minio)"]
    Kafka["Kafka (Message Broker)"]

    User -->|Manage Videos| Portal
    Portal -->|Queue Transcoding Job| Kafka
    Kafka -->|Dispatch Job| VideoService
    VideoService -->|Download/Upload Videos| S3
    VideoService -->|Transcoding Callback| Portal
```

---

## Container Diagram

A detailed look into the applications and data stores within the `video-service` ecosystem.

```mermaid
graph LR
    subgraph VideoServiceBoundary ["Video Service Ecosystem"]
        Dashboard["Video Dashboard (Vite/React)"]
        BackendAPI["Backend API (Go/Fiber)"]
        Worker["Transcoding Worker (Go)"]
        Postgres[("Job DB (Postgres)")]
    end

    subgraph External ["External Systems"]
        Kafka["Kafka"]
        S3["S3 Bucket"]
        Portal["Eka Portal"]
    end

    Dashboard -->|Monitor & Retry| BackendAPI
    BackendAPI -->|Read/Update Jobs| Postgres
    Worker -->|Track Job Progress| Postgres
    
    Kafka -->|Consume Job Payload| Worker
    Worker -->|Run FFmpeg| Worker
    Worker -->|Upload Transcoded Files| S3
    Worker -->|Notify Success/Failure| Portal
```

---

## Sequence Diagram: Transcoding Flow

The end-to-end flow from the moment a video is uploaded to the portal until the portal is notified of the transcoding completion.

```mermaid
sequenceDiagram
    participant P as Eka Portal
    participant K as Kafka
    participant W as Transcoding Worker
    participant DB as Postgres DB
    participant S3 as S3 Storage

    P->>K: Publish 'video_transcoding' event (payload)
    K->>W: Consume message
    W->>DB: Create Job Record (PENDING)
    
    W->>S3: Download source video
    W->>DB: Update Status (PROCESSING)
    
    rect rgb(240, 240, 240)
        Note right of W: FFmpeg Processing
        W->>W: Transcode to 360p, 480p, etc.
    end

    W->>S3: Upload transcoded versions
    W->>DB: Update Status (SUCCESS) & Render Info
    
    W->>P: POST HTTP Callback (video_code, urls, duration)
    Note over W,P: Portal updates its own database
```

---

## Component Responsibilities

| Component | Responsibility |
| :--- | :--- |
| **Backend API** | Provides endpoints for the Dashboard to list jobs, view logs, and trigger retries. |
| **Transcoding Worker** | Scalable consumer that performs the heavy lifting (FFmpeg), S3 interactions, and final callbacks. |
| **Video Dashboard** | A modern UI for administrators to monitor the health of the transcoding pipeline. |
| **Kafka** | Decouples the Portal from the Transcoder, ensuring jobs are not lost if the worker is busy. |
| **PostgreSQL** | Persistent storage for job states, error messages, and duration info. |
| **S3** | Source of truth for raw and processed video files. |
