# Architecture

## Purpose and boundaries

Samadhan AI is a human-supervised civic grievance platform. It accepts a citizen's draft complaint, creates a real grievance only after citizen confirmation, recommends classification and routing, and supports authorized officers through resolution. AI is advisory; authorization, validation, policy, state changes and audit records are deterministic backend responsibilities.

The initial deployment is a modular monolith: one FastAPI service and two React applications sharing versioned API contracts. This keeps hackathon delivery understandable while preserving clean seams for future workers, notifications and integrations.

## Components

| Component | Responsibility | Owns |
| --- | --- | --- |
| Citizen portal | Language selection, text/voice intake, review, tracking, feedback/dispute | browser session and presentation state |
| Officer portal | Authorized department queue, review, status updates, audit view | presentation state only |
| Admin features | Controlled configuration and operational views | presentation state only |
| API service | Authentication, authorization, validation, workflows, audit and REST contracts | transactional business rules |
| Policy engine | Deterministic sensitive/identity hiding rules, routing eligibility, review gates | policy decisions |
| Agent orchestrator | LangGraph handoffs and advisory outputs | execution trace and recommendations |
| Data layer | SQLAlchemy repositories and Alembic migrations | PostgreSQL/SQLite persistence |
| Retrieval adapter | Chroma historical-record indexing and search | vector index references only |
| Integrations | Explicitly authorized notifications or department connectors | tool execution records |

Dependencies flow inward: UI -> API -> services -> repositories/adapters. Agents call read-only tools and request controlled actions; they never import repositories or write records directly. The policy engine is callable by services and the orchestrator, but never calls an LLM.

## Runtime flows

1. A citizen submits a draft. The API validates it, applies privacy screening, and records a draft plus audit event.
2. If policy permits, the orchestrator derives recommendations and evidence. If not, it marks the draft for human review without sending protected text to an external provider.
3. The citizen reviews and explicitly confirms the draft. A transactional service assigns the reference, creates the grievance and routing/review task, and audits the transition.
4. Officers access only authorized records; the service redacts fields according to category policy and records every consequential action.

## Data and provider strategy

PostgreSQL is the production transactional store; SQLite is limited to development and isolated tests. Chroma stores embeddings and only an opaque historical-record reference plus approved retrieval metadata. The official CSV datasets remain external to git until explicitly approved and are ingested idempotently into `historical_grievances` only. Real submissions are never mixed with history/evaluation data.

The LLM provider interface supports Groq first, Gemini and Ollama optionally. Providers receive only policy-approved minimised content. Provider failures degrade to deterministic intake capture and human review; they do not block a citizen from submitting a confirmed grievance.

## Folder structure

```text
apps/
  citizen-portal/                 # Vite/React citizen UI (Phase 8)
  officer-portal/                 # Vite/React officer/admin UI (Phase 9)
services/api/
  app/api/v1/                     # HTTP routers
  app/core/                       # settings, logging, security, policy
  app/db/                         # sessions and migration integration
  app/models/                     # ORM entities
  app/repositories/               # persistence-only access
  app/schemas/                    # Pydantic request/response contracts
  app/services/                   # transactions and business rules
  app/agents/                     # LangGraph and provider adapters
  alembic/                        # schema migrations
  tests/                          # API, service and integration tests
packages/contracts/               # generated/shared client contract artifacts
packages/ui/                      # shared accessible UI primitives
data/official/                    # approved local CSV mount only; no source data in git
data/runtime/                     # ignored local runtime data
infra/docker/                     # container definitions
.github/workflows/                # CI
docs/                             # architecture and operating documents
```

## Non-functional requirements

Every request receives correlation IDs and structured logs. Consequential actions generate immutable audit events containing actor, action, target, policy outcome and safe explanation. Health/readiness endpoints distinguish API availability from database/vector/provider availability. APIs are versioned under `/api/v1`.
