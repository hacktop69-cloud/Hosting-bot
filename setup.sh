#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .env ]; then cp .env.example .env; fi
if ! grep -q '^HOST_DATA_DIR=' .env; then echo "HOST_DATA_DIR=$(pwd)/data" >> .env; fi
mkdir -p "$(grep '^HOST_DATA_DIR=' .env | tail -1 | cut -d= -f2-)/workspaces"
if ! grep -q '^BOT_TOKEN=' .env || grep -q 'PUT_YOUR_TELEGRAM_BOT_TOKEN_HERE' .env; then
  echo "Edit .env and set BOT_TOKEN, then run this script again."
  exit 1
fi
docker build -f Sandbox.Dockerfile -t nexhost-sandbox:latest .
docker compose up -d --build
docker compose logs -f nex-host
