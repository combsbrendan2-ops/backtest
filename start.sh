#!/usr/bin/env bash
# One command to run everything locally:
#   1. pull/refresh data (uses the cache, so it's fast after the first run)
#   2. start the Python API on http://localhost:8000
#   3. start the web terminal on http://localhost:3000
# Usage: ./start.sh            (normal)
#        ./start.sh --skip-pull (don't touch the network)
set -euo pipefail
cd "$(dirname "$0")"

if [[ "${1:-}" != "--skip-pull" ]]; then
  echo "==> Pulling data (cached after the first run)"
  python scripts/pull_data.py
fi

if [[ ! -d web/node_modules ]]; then
  echo "==> Installing web dependencies (first run only)"
  (cd web && npm install)
fi

echo "==> Starting API on http://localhost:8000"
uvicorn api.main:app --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT INT TERM

echo "==> Starting terminal on http://localhost:3000"
cd web && npm run dev
