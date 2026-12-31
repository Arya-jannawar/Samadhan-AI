#!/usr/bin/env sh
set -eu

if [ -n "${SAMADHAN_DATA_DIR:-}" ]; then
  mkdir -p "${SAMADHAN_DATA_DIR}"
fi

export SAMADHAN_SCHEDULER_ENABLED="${SAMADHAN_SCHEDULER_ENABLED:-true}"

python -m alembic upgrade head
exec uvicorn app.main:app --app-dir services/api --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
