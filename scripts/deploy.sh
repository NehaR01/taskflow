#!/usr/bin/env bash
# Build and start all services, then verify the app
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose up -d --build
./scripts/health_check.sh
