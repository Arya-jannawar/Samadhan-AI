# Samadhan AI

**An Autonomous, Proactive AI-Powered Grievance Redressal Ecosystem**

Team BedRock · HackFusion 4.0

Civic complaints can be difficult to submit, route and track across departments. Samadhan AI aims to help citizens describe grievances and help officers assess, route and resolve them, with human oversight and privacy controls.

## HackFusion demo (local lab)

For judges and rehearsal, use the **[step-by-step demo script](docs/DEMO_SCRIPT.md)** covering auto-resolved receipt service, sensitive human review, and duplicate/escalation paths. On Linux, start the three-port lab with:

```bash
chmod +x scripts/linux-lab.sh && ./scripts/linux-lab.sh
```

Observability expectations and timeline setup: **[observability guide](docs/OBSERVABILITY.md)**. Map requirements to implementation: [HackFusion problem statement](https://hackfusion.in/problem-statement).

## Current status

The local judging branch demonstrates a citizen-confirmed replacement tracking receipt and an officer-side English extractive summary, sentiment and uncalibrated confidence score. The dedicated fictional receipt policy has no matching supplied Category Master row. Organizer-category auto-resolution remains unverified. The receipt is issued as a separate resolved request, and the original grievance keeps its status. [Implementation, limits and browser rehearsal](docs/JUDGING_FUNCTIONAL.md)

The [Phase 11 offline assurance report](docs/PHASE11_ASSURANCE.md) covers the isolated officer case timeline, fictional multilingual evaluation, local telemetry, benchmark results and remaining approval gates.

The isolated Phase 10 lab connects the React portals, LangGraph, SQLite and FastAPI for human-reviewed actions and simulated delivery. Microphone recordings stay on the device. Groq is disabled. See the [Phase 10 report](docs/PHASE10_VOICE_AND_ACTIONS.md) for verified scope, startup and outstanding approvals.

The FastAPI backend supports opt-in authentication, scoped authorization, privacy controls, citizen intake and confirmed registration. Phase 4 implements historical retrieval, immutable SQLite vector generations, authenticated historical review and transactional advisory receipts. The complete release path runs with fictional fixtures. The controlled HackFusion ingestion was validated separately. Actual historical review, PostgreSQL enforcement, offline multilingual E5 evaluation and deployment acceptance remain pending. Production release domains are disabled and the recommendation router is unmounted.

See the [Phase 4 acceptance tracker](docs/PHASE4_TASKS.md) for the distinction between local test evidence and external acceptance gates.

## Stack and architecture

The backend uses Python, FastAPI, Pydantic Settings, SQLAlchemy 2, Alembic, SQLite, pytest and Ruff. React/Vite/TypeScript portals and LangGraph run in the isolated lab. PostgreSQL deployment, ChromaDB and Langfuse remain outside this release. See [architecture](docs/ARCHITECTURE.md) and [database design](docs/DATABASE_DESIGN.md).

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

## Duplicate detection

Phase 5 provides a backend-only advisory duplicate workflow for authorized staff. The isolated router can propose, review and withdraw explicit pair relationships. A reviewer can also assemble an exact larger roster when every member pair has been approved. Production registration does not invoke it. See the [Phase 5 design and acceptance checklist](docs/PHASE5_DUPLICATES.md).

## Phase 6 SLA intelligence

The isolated Phase 6 backend calculates individual deadlines, ranks authorized work and records human escalation decisions. Start with the [SLA policy and evaluation guide](docs/PHASE6_SLA.md). The API requires explicit test composition.

## Phase 7 workflow integration

The [isolated Phase 7 workflow](docs/PHASE7_WORKFLOWS.md) uses LangGraph with local checkpoints and explicit citizen and staff decisions.

## Phase 8 citizen portal

The citizen portal supports English, Hindi and Marathi intake, explicit confirmation and tracking. See the [Phase 8 setup and portal guide](docs/PHASE8_CITIZEN_PORTAL.md).

## Phase 9 case management

The officer workspace and citizen resolution panel run against a disposable authenticated FastAPI lab. See the [Phase 9 case management guide](docs/PHASE9_OFFICER_PORTAL.md) for the three-terminal setup, permission matrix and browser captures.

## Phase 11 offline verification

The [Phase 11 final review](docs/PHASE11_FINAL_REVIEW.md) contains the regression evidence, publication review and seven approval decisions. The [requirements reconciliation](docs/PHASE11_EVALUATION_AND_OBSERVABILITY.md) links the measured fixture results.
