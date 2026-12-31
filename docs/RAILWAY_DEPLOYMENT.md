# Railway Deployment Architecture & Runbook

## 1. Service Configuration

All three Railway services build from the repository root using Dockerfiles in `infra/docker/` so shared `packages/` and `alembic.ini` are available at build time.

### A. Backend API (`samadhan-api`)
- **Config File:** `services/api/railway.toml`
- **Dockerfile:** `infra/docker/Dockerfile.backend`
- **Start Command:** `/app/services/api/start.sh` (runs `python -m alembic upgrade head` then `uvicorn app.main:app --app-dir services/api --host 0.0.0.0 --port "${PORT:-8000}" --workers 1`)
- **Health Check:** `GET /api/v1/health/ready` (timeout `120s`)
- **Persistent Volume:** Mount **1 volume** at `/data`. Set `SAMADHAN_DATA_DIR=/data` and `SAMADHAN_DATABASE_URL=sqlite:////data/samadhan.db`.
- **SQLite Concurrency:** `services/api/app/db/session.py` enables `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, and `PRAGMA busy_timeout=5000`. Keep replicas = `1` (`--workers 1`).

### B. Citizen Portal (`samadhan-citizen`) & Officer Portal (`samadhan-officer`)
- **Config Files:** `apps/citizen-portal/railway.toml` and `apps/officer-portal/railway.toml`
- **Dockerfile:** `infra/docker/Dockerfile.frontend`
- **Docker Build Args:**
  - Citizen: `APP_DIR=apps/citizen-portal`, `VITE_API_BASE_URL=https://<backend-domain>/api/v1` (or `/api/v1` if using `API_UPSTREAM_URL` proxy)
  - Officer: `APP_DIR=apps/officer-portal`, `VITE_API_BASE_URL=https://<backend-domain>/api/v1`
- **Start Command:** `node /app/serve-spa.mjs` (binds `0.0.0.0:$PORT`, serves `dist/` with `index.html` SPA fallback so refresh/deep links work, and optionally proxies `/api/*` if `API_UPSTREAM_URL` is set).

## 2. Railway Pricing & Resource Estimates

- **Backend (`samadhan-api`):** ~250–512 MB RAM (without local heavy PyTorch models), 1 vCPU, 1 GB persistent volume (`/data`).
- **Frontends (`samadhan-citizen`, `samadhan-officer`):** ~30–64 MB RAM each at runtime (Node 24 static server).
- **Railway Plan Limitations:** Railway's Free/Trial tier provides limited monthly execution credits and does not guarantee persistent always-on background execution once trial credits expire; Hobby (\$5/month) or Pro is required for continuous 24/7 uptime and persistent volumes. Do not activate billable resources without owner approval.

## 3. Railway CLI Deployment Workflow (Manual, Authorized Only)

```bash
railway login
railway init --name "Samadhan AI"
# Create services samadhan-api, samadhan-citizen, samadhan-officer, attach /data volume to samadhan-api,
# set environment variables from docs/ENVIRONMENT_CONFIGURATION.md, then deploy from the extension branch:
railway up --service samadhan-api
railway up --service samadhan-citizen
railway up --service samadhan-officer
```

## 4. Production Scheduler, Dataset Import & Staff Initialization

- **Background Scheduler:** `services/api/start.sh` enables `SAMADHAN_SCHEDULER_ENABLED=true` (60s interval by default). It runs `run_scheduler_tick` inside FastAPI `lifespan`, recovering stalled jobs, scanning SLA reminders, delivering WhatsApp/email outboxes, and recording a persistent heartbeat in `integration_health_records` (`background_workers`), with graceful shutdown on `SIGTERM`.
- **Organizer Datasets & Staff Accounts:** Run once against the mounted `/data/samadhan.db`:
  ```bash
  python scripts/railway_init.py --import-datasets /path/to/organizer-csvs --init-accounts
  ```
  Set `SAMADHAN_ADMIN_EMAIL` / `SAMADHAN_ADMIN_PASSWORD` (and optionally `SAMADHAN_OFFICER_EMAIL` / `SAMADHAN_OFFICER_PASSWORD`) in Railway Variables before running.

## 5. Verified Local 3-Container Measurements (2026-12-30)

- **Docker Images:** `samadhan-api:local` (`339 MB`), `samadhan-citizen:local` (`257 MB`), `samadhan-officer:local` (`251 MB`).
- **Simultaneous Container RAM:** `samadhan-api` (`82.18 MiB`), `samadhan-citizen` (`20.68 MiB`), `samadhan-officer` (`18.32 MiB`) — **121.18 MiB combined**.
- **Verified E2E Checks:** Portal-to-backend proxy & CORS (`200`), SPA deep-link refresh (`200 text/html`), organizer dataset import (`20/30/800`), admin/officer initialization, scheduler heartbeat (`healthy` with `asyncio.Lock` overlap guard), and `/data` volume persistence across container recreation.
