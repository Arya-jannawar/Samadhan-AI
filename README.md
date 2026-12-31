# Samadhan AI

Team BedRock built Samadhan AI for the HackFusion district grievance challenge. Citizens report civic issues across multiple channels, review the proposed classification and details, and confirm registration. Authorized officers, supervisors, and administrators review cases within their RBAC scope, assign department tasks, collect field photo evidence, and record resolutions — while citizens track progress and accept or dispute outcomes.

## Demo Video

- [HackFusion 4.0 Walkthrough Video (Google Drive)](https://drive.google.com/file/d/1GOV5uodEj6g61ZwmwAJItlc8FlgWMSVQ/view)

## Key Features

- **Multichannel Citizen Intake**:
  - **Manual Form**, **AI Chatbot**, **Voice Assistant** (with editable transcripts), **Public WhatsApp Cloud API** (text, voice notes, images, and GPS without portal pairing), **Gmail Integration** (OAuth 2.0 intake and thread-aware replies), and **Anonymous / Confidential Reporting** (token-based tracking and vault isolation).
  - **Multilingual Support**: English, Hindi, Marathi, Hinglish, and Roman Marathi with intent gating so greetings, spam, and unrelated messages never create grievances.
  - **Consent-based GPS & Reverse Geocoding**: Optional ~1 km coarsening with OpenStreetMap Nominatim locality/taluka/district suggestions, always editable with manual fallback.
- **Before & After Field Photo Evidence**:
  - Citizens can attach an optional **before photo** at intake (reusing consented location or falling back gracefully when GPS/camera is unavailable); precise coordinates are restricted to authorized reviewers.
  - Officers can capture/upload an **after photo** on Case Details with local advisory comparison and mandatory human review.
- **Officer & Admin Workflows**:
  - **Initial Review (`/intake`, `/intake/:id`)**: Privacy-sealed review of unrouted and protected submissions, supporting reviewer designation, department routing, clarification requests, and invalid-report rejection.
  - **Priority-Tiered Assignment & Department Tasks**: Supports **Department Supervisor** (high/urgent), **Duty Officer**, and **System Administrator** tiers, grievance-matched task defaults, and RBAC-scoped department transfers.
  - **Live Policy (V1–V4), RAG, Duplicates & SLA**: Dynamic policy/schema updates preserving case IDs and original submission deadlines, cosine-similarity historical precedent retrieval, duplicate detection, and SLA escalation alerts.

## Architecture & Repository Layout

| Path | Responsibility |
|---|---|
| [`apps/citizen-portal`](apps/citizen-portal) | React, TypeScript, Vite citizen portal (port `5173`) |
| [`apps/officer-portal`](apps/officer-portal) | React, TypeScript, Vite officer & admin workspace (port `5174`) |
| [`services/api`](services/api) | FastAPI backend, SQLAlchemy + Alembic, LangGraph workflows, RAG, SLA, WhatsApp & Gmail services (port `8000`) |
| [`infra/docker`](infra/docker) & [`DEPLOYMENT.md`](DEPLOYMENT.md) | Dockerfiles, Railway service configs, backup/init scripts, and deployment guides |
| [`docs/`](docs/) | Architecture, API contracts, security, Railway deployment, and environment configuration |

## Local Quick Start

### Windows (PowerShell)

From the repository root with Python 3.11 and Node 24.x:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c services/api/workflow-constraints.txt -e ".[dev,workflow]"
foreach ($portal in 'citizen-portal','officer-portal') {
    Push-Location "apps/$portal"
    try { npm ci --legacy-peer-deps --ignore-scripts --engine-strict --no-audit --no-fund }
    finally { Pop-Location }
}
```

Start the three services:

```powershell
# 1. Backend API (port 8000)
$env:SAMADHAN_DATABASE_URL="sqlite:///./samadhan-local.db"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir services/api --host 127.0.0.1 --port 8000

# 2. Citizen Portal (port 5173)
Push-Location apps/citizen-portal; npm run dev

# 3. Officer Portal (port 5174)
Push-Location apps/officer-portal; npm run dev
```

### Linux Unified Lab

```bash
bash scripts/linux-lab.sh
```

This starts one unified FastAPI on `http://127.0.0.1:8000`, Citizen Portal on `http://127.0.0.1:5173`, and Officer Portal on `http://127.0.0.1:5174`. Place HackFusion CSVs under `data/official/` before first start (see [dataset setup](docs/DATASET_SETUP.md)).

## Railway Deployment

Production deployment guides and configs for Railway (`services/api/railway.toml`, `apps/citizen-portal/railway.toml`, `apps/officer-portal/railway.toml`) are documented in:

- [Deployment Overview](DEPLOYMENT.md)
- [Railway Deployment Guide](docs/RAILWAY_DEPLOYMENT.md)
- [Environment Configuration](docs/ENVIRONMENT_CONFIGURATION.md)
- [Backup and Recovery](docs/BACKUP_AND_RECOVERY.md)
- [Communication Integrations (WhatsApp & Gmail)](docs/COMMUNICATION_INTEGRATIONS.md)

## Evidence and limits

The frozen local implementation passed 593 backend tests, with three skips for Windows symlink privileges and optional product NumPy checks. Citizen and officer suites passed 24 and 13 tests respectively. Both frontend builds passed. The recorded browser rehearsal exercised transfer, sensitive review, grouping, escalation, citizen feedback and signed-in model controls.

On four fictional versions of one pipe-leak report, the final pilot proposed C003 in English and Marathi and abstained for Hindi and code-mixed text. Marathi synthetic transcription still had six word edits on five reference words. On five positive retrieval queries, recall@3 was 0.90; three unsupported queries returned no candidates. A different-fault pair scored higher than a paraphrase, so officers must review duplicate suggestions. Independent accuracy, natural-speech quality, calibrated risk and population impact remain unmeasured. The organizer's synthetic history supports local development. The organizer evaluates on other inputs.

[Current 33-clause review and measurements](docs/MODEL_RELIABILITY_AND_JUDGING.md) · [Phase 11 assurance](docs/PHASE11_ASSURANCE.md) · [Original judging requirements](https://hackfusion.in/problem-statement)
