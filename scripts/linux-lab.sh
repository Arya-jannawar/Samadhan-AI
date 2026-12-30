#!/usr/bin/env bash
# Disposable Phase 10/11 officer lab on Linux. Run from repository root with Node 24.x.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if ! command -v node >/dev/null; then
  echo "Node.js is required (use Node 24.11+)." >&2
  exit 1
fi
NODE_MAJOR="$(node -p "process.versions.node.split('.')[0]")"
if [[ "$NODE_MAJOR" != "24" ]]; then
  echo "Warning: CI uses Node 24. Current: $(node -v)" >&2
fi
LAB="${SAMADHAN_OFFICER_LAB:-/tmp/samadhan-lab-run}"
mkdir -p "$LAB"
touch "$LAB/.fictional-lab"
JWT="${SAMADHAN_JWT_SECRET:-$(.venv/bin/python -c 'import base64,secrets;print(base64.b64encode(secrets.token_bytes(48)).decode())')}"
cat >"$LAB/lab.env" <<EOF
SAMADHAN_OFFICER_LAB=$LAB
SAMADHAN_DATABASE_URL=sqlite:////$LAB/fictional.sqlite
SAMADHAN_AUTH_ENABLED=true
SAMADHAN_JWT_SECRET=$JWT
SAMADHAN_DEMO_LOGIN=1
SAMADHAN_DEMO_MODE=unified
SAMADHAN_RAG_DEMO_RELEASE=approved
SAMADHAN_LIVE_POLICY=1
PYTHONPATH="$ROOT/services/api:$ROOT/apps/officer-portal/dev"
# Agent intake (default on): SAMADHAN_AGENT_INTAKE=approved — needs OPENAI_API_KEY or GROQ_API_KEY in repo .env
SAMADHAN_AGENT_INTAKE=approved
SAMADHAN_AGENT_AUTOPILOT=approved
# Optional structured intake: SAMADHAN_STRUCTURED_INTAKE=approved
EOF
set -a
# shellcheck source=/dev/null
source "$LAB/lab.env"
set +a
if [[ ! -f "$LAB/fictional.sqlite" ]]; then
  .venv/bin/python -m alembic upgrade head
fi
.venv/bin/python apps/officer-portal/dev/import_lab_datasets.py
.venv/bin/python -c "from demo_lab import ensure_demo_lab; ensure_demo_lab()"
if [[ -f "$ROOT/.env" ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$ROOT/.env"
  set +a
fi
export SAMADHAN_OFFICER_LAB="$LAB"
export SAMADHAN_DATABASE_URL="sqlite:////$LAB/fictional.sqlite"
export SAMADHAN_DEMO_LOGIN=1
export PYTHONPATH="$ROOT/services/api:$ROOT/apps/officer-portal/dev"
set -a
# shellcheck source=/dev/null
source "$LAB/lab.env"
set +a
.venv/bin/python apps/officer-portal/dev/demo_login.py
for p in officer-portal citizen-portal; do
  (cd "apps/$p" && npm ci --legacy-peer-deps --ignore-scripts --engine-strict --no-audit --no-fund)
done
mkdir -p "$LAB/logs"
nohup .venv/bin/python -m uvicorn app.demo_factory:create_unified_demo_app --factory \
  --app-dir "$ROOT/services/api" --host 127.0.0.1 --port 8000 --no-access-log \
  >"$LAB/logs/api.log" 2>&1 &
echo $! >"$LAB/logs/api.pid"
(
  export VITE_API_BASE_URL=http://127.0.0.1:8000 VITE_DEMO_LOGIN=true VITE_PHASE10_LAB=true VITE_CASEWORK_ENABLED=true VITE_PHASE11_LAB=true VITE_AGENT_INTAKE=true VITE_AGENT_AUTOPILOT=true
  cd apps/citizen-portal && nohup npm run dev >"$LAB/logs/citizen.log" 2>&1 &
  echo $! >"$LAB/logs/citizen.pid"
)
(
  export VITE_API_BASE_URL=http://127.0.0.1:8000 VITE_DEMO_LOGIN=true VITE_PHASE10_LAB=true VITE_CASEWORK_ENABLED=true VITE_WORKFLOW_ENABLED=true VITE_PHASE11_LAB=true
  cd apps/officer-portal && nohup npm run dev >"$LAB/logs/officer.log" 2>&1 &
  echo $! >"$LAB/logs/officer.pid"
)
sleep 3
echo "API:     http://127.0.0.1:8000/docs"
echo "Citizen: http://127.0.0.1:5173"
echo "Officer: http://127.0.0.1:5174"
echo "Lab dir: $LAB"
echo "Demo logins: $LAB/demo-credentials.txt (password Demo-Lab-2026!)"
echo "Stop: kill \$(cat $LAB/logs/*.pid)"