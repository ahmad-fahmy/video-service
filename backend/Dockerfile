# Stage 1: Build the Go binary
FROM golang:1.24-alpine AS builder

# Install build dependencies
RUN apk add --no-cache git

WORKDIR /app
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -o video-backend .

# Stage 2: Final image with FFmpeg
FROM alpine:3.18

# Install FFmpeg, certificates, and timezone data
RUN apk add --no-cache ffmpeg ca-certificates tzdata

WORKDIR /app
COPY --from=builder /app/video-backend .
COPY .env .env

# Expose API port
EXPOSE 9000

CMD ["./video-backend"]
