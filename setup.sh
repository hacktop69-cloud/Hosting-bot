#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  echo "Create .env first: BOT_TOKEN=your_bot_token and ADMIN_IDS=7233128595"
  exit 1
fi
docker build -f Sandbox.Dockerfile -t nexhost-sandbox:latest .
docker compose up -d --build
docker compose logs -f nex-host
