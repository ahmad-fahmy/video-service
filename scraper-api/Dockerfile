FROM python:3.12-slim

# System deps: ffmpeg for yt-dlp muxing, curl for healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv package manager
RUN pip install --no-cache-dir uv

WORKDIR /app

# Copy project definition first for layer caching
COPY pyproject.toml .

# Install dependencies (no dev extras)
RUN uv sync --no-dev

# Copy application source
COPY app app/
COPY main.py .
COPY .env .

# Prepare working directoriesd
RUN mkdir -p /tmp/downloads /cookies && chmod 777 /tmp/downloads /cookies

EXPOSE 7000

CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7000"]
