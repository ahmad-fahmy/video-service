#!/usr/bin/env bash
set -e  # stop kalau ada error

VENV_PATH=".venv"
SERVICES="video-service-scraper-api"

echo "Membuat virtualenv di $VENV_PATH"
python3 -m venv "$VENV_PATH"

echo "Mengaktifkan venv dan install requirements"
source "$VENV_PATH/bin/activate"
pip install --upgrade pip
curl -LsSf https://astral.sh/uv/0.7.19/install.sh | sh
uv sync --frozen

echo "♻️  Restart semua service PM2"
echo "🔁 Restarting $SERVICE ..."
pm2 stop "$SERVICE" || true
pm2 start "$SERVICE"
echo "✅ Selesai restart $SERVICE"

echo "🎉 Deploy selesai untuk semua service!"