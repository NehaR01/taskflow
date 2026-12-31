#!/usr/bin/env bash
# Retry the health endpoint; show logs if it never answers
set -euo pipefail
URL="${1:-http://localhost:8080/health}"
for attempt in $(seq 1 10); do
  if curl -fsS "$URL"; then echo; echo "Healthy"; exit 0; fi
  echo "Attempt $attempt failed, retrying..."; sleep 3
done
echo "Health check failed" >&2
docker compose logs --tail=30 app nginx >&2 || true
exit 1
