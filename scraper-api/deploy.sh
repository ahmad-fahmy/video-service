#!/usr/bin/env bash
set -e

VENV_PATH=".venv"
SERVICE="video-service-scraper-api"

echo "📦 Setup virtualenv"
rm -rf $VENV_PATH
python3 -m venv $VENV_PATH

echo "⚡ Activate venv"
source $VENV_PATH/bin/activate

echo "⬆️ Upgrade pip"
pip install --upgrade pip

echo "📥 Install uv"
curl -LsSf https://astral.sh/uv/0.7.19/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

echo "📦 Install dependencies"
uv sync --frozen

echo "♻️ Restart PM2 service"

pm2 restart $SERVICE || pm2 start ecosystem.config.js

echo "💾 Save PM2 state"
pm2 save

echo "✅ Deploy selesai"