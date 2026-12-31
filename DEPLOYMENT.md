# Samadhan AI — Railway Production Deployment Guide

Samadhan AI is configured for deployment on **Railway** using three services from the existing repository and extension branch (without altering `main` or organizer datasets).

## Railway Service Architecture

| Service | Root / Config | Dockerfile | Health Check | Persistent Volume |
|---|---|---|---|---|
| `samadhan-api` | Repo root + `services/api/railway.toml` | `infra/docker/Dockerfile.backend` | `/api/v1/health/ready` | Mount `/data` (SQLite DB + evidence/state) |
| `samadhan-citizen` | Repo root + `apps/citizen-portal/railway.toml` | `infra/docker/Dockerfile.frontend` (`APP_DIR=apps/citizen-portal`) | `/` | None (stateless SPA) |
| `samadhan-officer` | Repo root + `apps/officer-portal/railway.toml` | `infra/docker/Dockerfile.frontend` (`APP_DIR=apps/officer-portal`) | `/` | None (stateless SPA) |

> **Cost Optimization Note:** `samadhan-citizen` and `samadhan-officer` are stateless Node 24 SPA containers (`scripts/serve-spa.mjs`). Background workers (SLA sweep, outbox retries, Gmail polling) stay inside `samadhan-api` (`--workers 1`) so SQLite WAL has a single writer on `/data/samadhan.db` without needing a separate worker service or PostgreSQL.

## Quick Start (Dashboard or Railway CLI)

See [docs/RAILWAY_DEPLOYMENT.md](docs/RAILWAY_DEPLOYMENT.md), [docs/ENVIRONMENT_CONFIGURATION.md](docs/ENVIRONMENT_CONFIGURATION.md), and [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md).
