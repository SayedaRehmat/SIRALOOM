#!/usr/bin/env sh
set -eu

echo "[SIRALOOM] applying database migrations..."
alembic upgrade head

# Several people open pages at the same time, and one Python process uses one processor: a quarter of the processors, 1 to 4.
if [ -z "${API_PROCESSES:-}" ]; then
  API_PROCESSES=$(( $(nproc 2>/dev/null || echo 1) / 4 ))
  [ "$API_PROCESSES" -ge 1 ] || API_PROCESSES=1
  [ "$API_PROCESSES" -le 4 ] || API_PROCESSES=4
fi

echo "[SIRALOOM] starting API ($API_PROCESSES processes)..."
exec uvicorn backend.app.main:app --host "${BIND_ADDRESS:-0.0.0.0}" --port "${PORT:-8000}" --workers "$API_PROCESSES"
