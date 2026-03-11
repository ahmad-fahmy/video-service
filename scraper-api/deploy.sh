#!/usr/bin/env bash
set -e

SERVICE="video-service-scraper-api"

echo "📥 Install uv (jika belum ada)"
curl -LsSf https://astral.sh/uv/install.sh | sh || true
export PATH="$HOME/.local/bin:$PATH"

echo "📦 Sync dependencies"
uv sync --frozen

echo "📂 Ensure cookies directory exists"
mkdir -p cookies

echo "♻️ Restart PM2 service"
pm2 restart $SERVICE || pm2 start ecosystem.config.js

echo "💾 Save PM2 state"
pm2 save

echo "✅ Deploy selesai"