#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Edit .env and set BOT_TOKEN, then run this script again."
  exit 1
fi
docker build -f Sandbox.Dockerfile -t nexhost-sandbox:latest .
docker compose up -d --build
docker compose logs -f nex-host
