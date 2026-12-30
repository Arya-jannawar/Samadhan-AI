# Architecture

Phase 10 adds an isolated HTTPX adapter behind the existing workflow tools. Only the officer lab composes voice and automation routers. A request-scoped outbox switch joins case mutations to simulated delivery events in SQLite. See the [Phase 10 guide](PHASE10_VOICE_AND_ACTIONS.md).

## Implemented foundation

Health, opt-in authentication and citizen draft and tracking routes are served. The importer and privacy function are Python components, not exposed workflows. SQLite is tested locally; the configured PostgreSQL path has not been exercised.

```mermaid
flowchart LR
    Client -->|health and authentication requests| API[FastAPI routes]
    API -->|connectivity and revision check| DB[(SQLite development database)]
    Migration[Alembic migration] --> DB
    Importer[Python dataset importer] -->|transaction| DB
    CSV[Local CSV files] --> Importer
    Policy[Deterministic privacy function]
    API --> Logs[Structured logging configuration]
```

The privacy and authorization foundations support citizen intake and a fixed-metadata mock provider boundary. Draft and confirmation writes use transactional audit; database-level audit immutability remains unimplemented.

Phase 2A added identity, role, permission and department-scoped assignment tables through migration `60bab2a3c2bb`. That migration seeded definitions but no grants or user accounts; Phase 2C adds the policy mappings separately.

Phase 2B adds opt-in registration, login and current-user routes. The registration service hashes passwords and commits the user and global citizen assignment atomically. Login verifies current database state and issues short-lived JWTs; current-user requests validate the token and reload the account.

Phase 2C adds a deny-by-default authorization service and reusable guards for global permissions, department-scoped server-loaded resources and resource ownership. Every decision reads current assignments and grants from the database and constrains them to the documented policy matrix. There are no protected grievance business routes yet. Future resource loaders must obtain owner and department identifiers from authoritative persisted records, not from client assertions.

Phase 2D adds a privacy boundary that reads category flags from the database, checks current department permission, rejects all caller-supplied payload fields and records the authorization and provider-access decisions before invoking a mockable provider callback with fixed non-sensitive metadata. The category ID is not evidence of a grievance's classification or department: real intake must establish that relationship from authoritative persisted records before this boundary can be integrated. No real provider or free-text sanitization is implemented.

Phase 2E uses server-generated UUIDs for request correlation, checks Alembic heads at readiness, and adds a transaction-owning protected-mutation helper. The provider boundary records an initial decision, rechecks policy and permission in a new transaction and records that result before calling the mock. This narrows but does not eliminate the time-of-check/time-of-use gap. It accepts only a fixed `{"acknowledged": true}` provider result and never writes that result to business records.

## Target architecture — planned

```mermaid
flowchart LR
    Citizen[Citizen portal — planned] --> API[FastAPI application — expanded]
    Officer[Officer/admin portal — planned] --> API
    API --> Auth[Authentication and RBAC — planned]
    API --> Policy[Deterministic policy engine — integration planned]
    API --> DB[(PostgreSQL — deployment planned)]
    Policy --> Agents[LangGraph agents — planned]
    Agents --> RAG[Historical RAG — planned]
    RAG --> Chroma[(ChromaDB — planned)]
    Agents --> SLA[SLA intelligence — planned]
    Agents --> Integrations[Controlled mock integrations — planned]
    Agents --> Trace[Langfuse observability — planned]
```

The intended system requires citizen confirmation before registration, human review for sensitive or uncertain cases, backend authorization, and no automatic rejection, silent duplicate merge or sensitive-case closure. Those end-to-end safeguards are requirements, not completed capabilities. Provider calls must be blocked until deterministic privacy checks permit them.

The planned modular monolith keeps HTTP, services, policy, persistence and adapters separate. See [agent workflows](AGENT_WORKFLOWS.md), [API contracts](API_CONTRACTS.md), [database design](DATABASE_DESIGN.md) and [implementation plan](IMPLEMENTATION_PLAN.md).

## Phase 3A database foundation

A confidential citizen-owned draft is distinct from a live grievance. Registration and lifecycle services do not yet exist. New persisted owner, department, category, status, version and privacy fields support future server-side guards; `load_authorizable_grievance` rejects incomplete legacy or unrouted resources but does not itself authorize an actor. Protected operations must load state, enforce current RBAC and policy, and append audit and status events in the same transaction.

## Citizen intake implementation

```mermaid
flowchart LR
  C[Authenticated citizen] --> API[Draft and tracking API]
  API --> Auth[Current DB permissions and owner check]
  Auth --> Local[Local extraction and candidate matching]
  Auth --> DB[(Drafts, clarifications, grievances)]
  API --> Audit[Transactional audit and status events]
  Local --> DB
```

Only database category-name matches are proposed; there is no semantic model, translation, confidence score or external provider. Review is required even for a false/false candidate. The protected transaction helper rechecks authorization, enforces version predicates, and writes audit with the mutation. PostgreSQL runtime behavior and external-data provider concurrency remain unverified.

```mermaid
sequenceDiagram
  Citizen->>API: GET preview for draft
  API->>DB: Load owned version and current category data
  API-->>Citizen: Preview and short-lived version-bound token
  Citizen->>API: Confirm true, version, preview token
  API->>DB: Recheck actor, permission, owner and version
  API->>DB: Confirm draft; insert grievance, status event and audit
  DB-->>API: Commit atomically
  API-->>Citizen: Owner-only tracking reference
```

## Phase 7 workflow integration

An explicitly composed LangGraph StateGraph now coordinates local service handoffs. The [implemented graph](PHASE7_WORKFLOWS.md) has separate citizen and department staff entry paths.

## Phase 8 citizen portal

A Vite SPA uses a same-origin proxy, runtime-validated DTOs and an in-memory authenticated query cache. A separate FastAPI factory composes the ephemeral workflow router only for a local SQLite lab. [Frontend modules and boundaries](PHASE8_CITIZEN_PORTAL.md)

## Phase 9 case management

The Vite officer workspace uses the existing FastAPI authentication and decision services. A distinct loopback factory composes case management, RAG, duplicate, SLA and ephemeral workflow routes. The citizen portal consumes the isolated resolution contract through an explicit flag. [Architecture and routes](PHASE9_OFFICER_PORTAL.md)

## Phase 11 offline verification

The isolated benchmark projects typed workflow events into an OTLP payload entirely in memory. Local SQL audit records retain authority. [Trace design and approval boundary](PHASE11_EVALUATION_AND_OBSERVABILITY.md#langfuse-integration-decision)

## Omnichannel Communication Layer

WhatsApp Cloud API, Gmail OAuth 2.0, and the Citizen/Officer Web Portals share the same authoritative `GrievanceDraft`, `Grievance`, `CaseDecision`, `DraftAttachment`, and `WhatsAppNotification` outbox tables, coordinated by `OmnichannelMemory` (`services/api/app/services/omnichannel.py`) and documented in [COMMUNICATION_INTEGRATIONS.md](COMMUNICATION_INTEGRATIONS.md).

## Integration Health & Recovery

Administrator-only integration diagnostics, deduplicated alerting, stalled-worker recovery, and failed-job management are implemented in `services/api/app/services/integrations.py` and `apps/officer-portal/src/integrations.tsx` (gated on `system.manage_configuration`).

## Privacy & Identity Isolation

Anonymous submissions, deterministic PII redaction (`redact_pii`), sensitive grievance detection, and audited identity disclosure (`IdentityDisclosureLog`) are implemented in `services/api/app/services/privacy_protection.py`.
