# Samadhan AI

**An Autonomous, Proactive AI-Powered Grievance Redressal Ecosystem**

Team BedRock · HackFusion 4.0

Civic complaints can be difficult to submit, route and track across departments. Samadhan AI aims to help citizens describe grievances and help officers assess, route and resolve them, with human oversight and privacy controls.

## Current status

Phase 2B adds opt-in database-backed registration, login and short-lived access tokens to the FastAPI foundation. Authentication is disabled by default until configured. The repository also contains SQLAlchemy models, Alembic migrations, a deterministic privacy decision function, health endpoints and an importer tested with fictional fixtures. Authentic dataset validation and PostgreSQL execution remain pending. The application is not production-ready.

Phase 2C adds reusable database-backed authorization guards with explicit role permissions, ownership primitives and department isolation. Citizen draft and tracking endpoints enforce current ownership and permissions; authentication alone does not authorize business access. LangGraph agents, historical RAG, duplicate detection, SLA intelligence, voice, dashboards, notifications and government integrations remain planned.

Phase 2D adds a conservative category-policy provider boundary and transaction-aware durable audit service. The boundary forwards fixed metadata only; no complaint text or personal data is sent. These foundations are not yet integrated into grievance intake or a real AI provider.

Phase 2E adds a protected-mutation transaction pattern, server-generated request IDs, migration-aware readiness and a restricted mock-provider result contract. These are foundations, not production clearance; real-data provider processing remains disabled pending a concurrency and privacy design.

## Stack and architecture

The implemented backend uses Python, FastAPI, Pydantic Settings, SQLAlchemy 2, Alembic, SQLite, pytest and Ruff. PostgreSQL deployment and React/Vite/TypeScript portals, LangGraph, ChromaDB and Langfuse are planned and unverified. See [architecture](docs/ARCHITECTURE.md) and [database design](docs/DATABASE_DESIGN.md).

```text
services/api/app/       Backend foundation and importer
services/api/alembic/   Migration environment and revisions
services/api/tests/     Isolated backend tests
docs/                   Design and setup guides
data/official/          Ignored local source CSVs; currently unavailable
apps/, packages/, infra/  Planned components (placeholders)
```

## Quick start (Windows PowerShell)

From the repository root, with Python 3.11+ installed:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
Copy-Item .env.example .env
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

The development API is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). The migration uses `SAMADHAN_DATABASE_URL` and creates the default local `samadhan.db`; do not use these instructions against an existing database without reviewing its migration state. See [local setup](docs/LOCAL_SETUP.md) for configuration, health checks and troubleshooting.

```powershell
python -m pytest -v
python -m ruff check services/api
```

## Datasets and safety

The three official synthetic CSVs and original guide are unavailable. Expected counts, provisional headers, safe ingestion and fixture tests are documented in [dataset setup](docs/DATASET_SETUP.md). Never commit official source CSVs or credentials. Privacy policy decisions fail closed when either policy flag is unknown; real grievance-data provider processing remains disabled. Details and limitations are in [security](docs/SECURITY.md).

## Roadmap and documents

See the [implementation plan](docs/IMPLEMENTATION_PLAN.md), [API contracts](docs/API_CONTRACTS.md), [agent workflow design](docs/AGENT_WORKFLOWS.md), [phase checklist](docs/PHASE_1_CHECKLIST.md) and [project status](docs/PROJECT_STATUS.md). Phase 1 remains open pending authentic dataset validation, PostgreSQL execution and independent review.

Phase 3A adds draft, live-grievance and status-event database foundations in revision `5c23fa81208a`. Subsequent Phase 3 work adds citizen draft and registration endpoints; agents and real provider processing remain unimplemented. See [database design](docs/DATABASE_DESIGN.md) for legacy handling and downgrade risks.

## Phase 3 citizen workflow

Authenticated citizens can create and edit a confidential draft, run conservative local analysis, answer optional clarifications, preview a version, explicitly confirm it and track the resulting grievance. Candidate matches remain proposals and all newly registered grievances enter human review. No real complaint data is sent to external providers. See [API contracts](docs/API_CONTRACTS.md) for examples and limitations.

## Phase 4 review candidate

The published Milestone 12D rehearsal is at 3061b02. The current candidate adds strict source witnesses, department-scoped authenticated historical review, separate resolution attestation, and receipt-bound recommendation validation. Local evidence uses fictional reviewers and isolated SQLite. Official historical release and the production recommendation router remain disabled. See [project status](docs/PROJECT_STATUS.md), [database security](docs/DATABASE_SECURITY.md) and the [Phase 4 acceptance matrix](docs/PHASE4_TASKS.md) for the current state.
