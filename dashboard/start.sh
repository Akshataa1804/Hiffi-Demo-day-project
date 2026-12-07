#!/bin/sh
set -e
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/hiphop-clips-skill/.venv311/bin/python"

echo "Starting Hiffi Backend on http://localhost:8000 ..."
(cd "$ROOT/dashboard/backend" && "$PY" -m uvicorn main:app --host 127.0.0.1 --port 8000) &
BACK_PID=$!

echo "Starting Hiffi Frontend on http://localhost:3000 ..."
(cd "$ROOT/dashboard/frontend" && npm run dev) &
FRONT_PID=$!

trap "kill $BACK_PID $FRONT_PID 2>/dev/null || true" EXIT INT TERM
wait
