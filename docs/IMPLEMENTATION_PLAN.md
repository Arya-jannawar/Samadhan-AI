# Implementation Plan

Phase 10 reuses the existing confirmation, duplicate and escalation workflows. Before Phase 11, obtain separate approval for evaluation inputs, audio eligibility, retention and spend. Keep real communication and production routes disabled. See the [Phase 10 guide](PHASE10_VOICE_AND_ACTIONS.md).

## Dependency order and acceptance criteria

1. **Phase 0 — foundation:** architecture documents, ignored secrets/runtime data, target folder structure and standards. Complete when reviewed and approved.
2. **Phase 1 — backend/data:** FastAPI configuration, ORM models, Alembic, repositories and idempotent official-data importer. Complete when SQLite tests validate supplied dataset schema/counts/foreign keys without modifying source files.
3. **Phase 2 — identity/privacy:** auth, RBAC, department scoping and category policy enforcement. Complete when unauthorized/cross-scope and sensitive-view tests fail safely.
4. **Phase 3 — intake:** draft, confirmation, classification-provider abstraction and human review. Complete when confirmation is required and provider policy paths are tested.
5. **Phase 4 — retrieval:** approved historical-data Chroma pipeline. Complete when evidence links are traceable and historical/real data remain segregated.
6. **Phase 5 — duplicates:** candidate generation plus officer decision. Complete when no merge/delete is possible automatically.
7. **Phase 6 — SLA:** policy calculation, alerts and escalation proposals. Complete when due-time calculations and audit trails are tested.
8. **Phase 7 — orchestration:** LangGraph handoffs, tool guards and observability. Complete when conditional safety branches and denied actions are covered.
9. **Phase 8 — citizen UI:** accessible responsive intake/tracking/feedback flows against real APIs.
10. **Phase 9 — officer/admin UI:** authorized queues, audit, review and configuration against real APIs.
11. **Phase 10 — voice/languages/notifications:** supported language and voice flows, explicit mock or real integration status.
12. **Phase 11 — assurance:** end-to-end, security, observability and performance checks.
13. **Phase 12 — delivery:** Docker, Compose, CI, runbooks and an evidence-based demo.

## Test and deployment strategy

Backend uses pytest and HTTPX: unit tests for policy/state transitions, repository integration tests against SQLite, and contract/API tests. Frontend uses Vitest and React Testing Library, then an end-to-end smoke suite once both applications exist. PR #2 implements Ruff and pytest on Ubuntu with Python 3.11. Formatting, type checks, dependency scanning and secret scanning remain planned. The kickoff proposes Next.js for the portals; earlier plans reference Vite. Confirm the frontend choice before scaffolding either portal and reuse the FastAPI contracts. Docker Compose will run API, PostgreSQL, optional Chroma/Redis and UIs; SQLite remains test/local-only. No test result is claimed until executed.

## Inputs needed before Phase 1

The three official CSV files and their dataset guide must be made available at the documented local paths or an approved mount. Confirm authentication approach (local development identity versus external provider), retention requirements, the official category-policy field names, and whether provider calls are permitted in the demo environment.

## Phase 4 acceptance gates

The [Phase 4 acceptance matrix](PHASE4_TASKS.md) tracks the imported fictional reviewer lifecycle, disabled official integration, PostgreSQL lab, genuine model, network isolation and human evaluation separately. Phase 5 work can be isolated behind fictional contracts only after a separate owner decision. No production evidence dependency may be assumed while these gates are open.

## Duplicate workflow handoff

Phase 5 supplies a single backend implementation for future staff portals. Reuse its scoped API and explicit review lifecycle. Preserve each grievance and its deadline in future SLA work. Any future orchestration must route proposals to authorized human review. See [Phase 5](PHASE5_DUPLICATES.md).

## Phase 6 SLA intelligence

Publish and review the isolated evaluator first. Validate operational policy, historical eligibility and scoring separately. Exercise assignment, policy, mandate and simultaneous decision writers against PostgreSQL before any activation decision. A future orchestrator can consume the typed review result only after explicit owner approval. See [Phase 6](PHASE6_SLA.md).

## Phase 7 workflow integration

Review the isolated graph, approve a durable store and run restart, retention and multiprocess reconciliation tests before exposing an operational workflow API. [Phase 7 controls](PHASE7_WORKFLOWS.md)

## Phase 8 citizen portal

Citizen intake and tracking now have a local UI. Phase 9 needs owner-approved resolution, feedback and dispute contracts before the citizen UI can support those lifecycle actions. [Integration handoff](PHASE8_CITIZEN_PORTAL.md)

## Phase 9 case management

Review the isolated Phase 9 candidate and its fictional citizen-to-officer-to-citizen path. Operational authority, database privileges, PostgreSQL concurrency and independent deployment approval precede any activation. [Acceptance gates](PHASE9_OFFICER_PORTAL.md)

## Phase 11 offline verification

Freeze and adjudicate the held-out roster before requesting individual text, audio and embedding pilots. Durable saver installation and PostgreSQL provisioning each require a separate decision. [Gates and budgets](PHASE11_EVALUATION_AND_OBSERVABILITY.md#approval-register)
