#!/usr/bin/env bash
# Local synthetic lab. Run with Node 24 and the repository dependencies installed.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
lab="${SAMADHAN_OFFICER_LAB:-$PWD/data/runtime/live-lab}"
export SAMADHAN_OFFICER_LAB="$lab"
export SAMADHAN_DATABASE_URL="sqlite:///$lab/fictional.sqlite"
export SAMADHAN_AUTH_ENABLED=true SAMADHAN_LIVE_POLICY=1
export PYTHONPATH="$PWD/services/api:$PWD/apps/officer-portal/dev"
export SAMADHAN_JWT_SECRET="$(openssl rand -base64 48)"
if [[ ! -e "$lab" ]]; then
  mkdir -p "$lab"
  touch "$lab/.fictional-lab"
fi
[[ -f "$lab/.fictional-lab" ]] || { echo "Choose a marked fictional lab"; exit 1; }
.venv/bin/python -m alembic upgrade head
if [[ ! -f "$lab/staff.txt" ]]; then
  .venv/bin/python apps/officer-portal/dev/prepare_policy_lab.py
fi
export SAMADHAN_DEMO_LOGIN=1 VITE_DEMO_LOGIN=true
.venv/bin/python apps/officer-portal/dev/demo_login.py
echo "Fictional staff logins: $lab/staff.txt"
.venv/bin/python -m uvicorn officer_lab:create_officer_lab --factory --app-dir apps/officer-portal/dev --host 127.0.0.1 --port 8000 --no-access-log &
api=$!
unset SAMADHAN_JWT_SECRET
export VITE_PHASE10_LAB=true VITE_CASEWORK_ENABLED=true VITE_WORKFLOW_ENABLED=true VITE_PHASE11_LAB=true VITE_LIVE_POLICY=true
(cd apps/citizen-portal && exec node node_modules/vite/bin/vite.js) &
citizen=$!
(cd apps/officer-portal && exec node node_modules/vite/bin/vite.js) &
officer=$!
trap 'kill "$api" "$citizen" "$officer" 2>/dev/null || true' EXIT
wait -n "$api" "$citizen" "$officer"
