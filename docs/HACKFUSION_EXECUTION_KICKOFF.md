# Samadhan AI: HackFusion implementation kickoff

Date: 2026-12-24
Branch: `feat/hackfusion-implementation-kickoff`
Base: `samadhan-rebuild`

## Verified starting point

This is **not** a new empty repository. Reuse the existing Python/FastAPI modular-monolith implementation, SQLAlchemy/Alembic models, opt-in authentication, citizen draft/confirmation/registration flow, deterministic policy and privacy controls, transactional audit, synthetic data importer, and disabled historical retrieval foundation. Do not replace them with an Express/Prisma stack without a documented migration justification.

The supplied prototype files match the hashes already documented in `docs/DATASET_SETUP.md`:

| Input | Rows | SHA-256 |
| --- | ---: | --- |
| department_directory.csv | 20 | b4d2be047f36ad622db6fdedd98284b4c3b20996321df671a4a9e21b162938b1 |
| grievance_category_master.csv | 30 | ac74d7cf079cba9f1d4d668151be216285b42eac82a6e021c1fd0c6404e74c94 |
| mock_grievance_history.csv | 800 | 75c0dc27811ea86db86975f81e061a1940b7dbb8a1eeadf1c02e0b1754d3418e |

They are synthetic. Do not publish personal data or make actual department dispatches. Source CSVs remain gitignored.

## Product and engineering constraints

- Team contributions go through pull requests reviewed by Arya. For the one-week demo, prioritize a demonstrable, secure MVP, not unsupported production-readiness claims.
- Hybrid: TypeScript for Next.js portals and Python for FastAPI, LangGraph and AI components.
- One existing authoritative FastAPI backend; do **not** create a second competing Express API.
- OpenAI/Gemini model-provider abstraction, disabled for sensitive/unsanitized data until authorization and privacy controls are verified.
- Start with local SQLite for existing isolated tests and disposable PostgreSQL for real concurrency validation. Migrate to PostgreSQL only after explicit verification.
- Citizen, officer, supervisor and admin views may share one Next.js application with role-based routes and server-enforced authorization.
- Web first; voice and WhatsApp use adapters to the same server-side complaint workflow after web is end-to-end.
- Category master is authoritative for routing, SLA snapshots, sensitivity, identity hiding and auto-resolution eligibility. Auto-resolution eligibility is not permission to close without verified resolution and required human/citizen approval.
- Duplicates are suggestions, never silent merges. Preserve each grievance ID and status.
- User-consented identity linking is required for cross-channel status access.

## Current code reality

The repository already documents Phase 3 registration and Phase 4 RAG foundations. Staff recommendation HTTP release is intentionally **unmounted**. Genuine model inference, current-policy sanitized projections, reviewed historical evidence, PostgreSQL concurrency and coordinated-release safety must be validated before activation. LangGraph, staff operational workflows, public observability, officer portals, voice and WhatsApp are not complete merely because there are design documents.

## Seven-day prioritized implementation sequence

### Day 1: source integrity and executable baseline

1. From a full checkout, run `python -m pytest`, `python -m ruff check services/api`, and Alembic migration checks on disposable SQLite; log the actual results.
2. Use fictional fixtures in CI. Milestone 12B already validated controlled SQLite ingestion; any further authentic import requires separate owner authorization.
3. After separate lab and data authorization, establish disposable PostgreSQL and run the existing Alembic chain. Test complete 20/30/800 import, unchanged rerun, rollback and FK integrity under PostgreSQL.
4. Review existing endpoints and services before adding any new route. Keep privacy/release gates off.
5. Use the existing PR #2 backend workflow for Ruff and the full pytest suite, including SQLite migration and fictional import fixtures. Hosted Ubuntu results and genuine PostgreSQL validation are separate acceptance gates.

**Definition of done:** baseline evidence, reviewed dataset import, PostgreSQL migration log and no premature retrieval activation.

### Day 2: first citizen-to-officer vertical slice

1. Build a Next.js citizen UI around existing draft, clarify, preview, confirm and tracking endpoints.
2. Build minimal read-only staff review queue with server enforced department scope and redacted sensitive fields.
3. Add transactional status history and review actions only when compatible with current state-machine and audit contracts.
4. Verify no client can register, view or mutate another citizen's complaint.

**Definition of done:** testable multilingual-text complaint journey using existing local conservative extraction, explicit confirmation and human review.

### Day 3: constrained LangGraph intake

1. Wrap the existing safe intake as a LangGraph state machine instead of bypassing authoritative backend writes.
2. Define typed graph state, routing nodes, validated category proposals and failure paths.
3. Introduce provider abstraction with mock adapter first; real providers require per-field privacy approval and redacted input.
4. Add English/Hindi/Marathi evaluation fixtures including ambiguous and sensitive complaints.
5. Keep final category selection and all status changes behind backend policy gates.

**Definition of done:** reproducible, traced, policy-compatible graph over mock or approved sanitized input.

### Day 4: retrieval and duplicate proposals

1. Complete the outstanding RAG release acceptance checklist first: exact historical evidence eligibility, sanitized projections, genuine offline E5 verification, PostgreSQL writer/finalizer concurrency and rollback testing.
2. If those tests pass and owner authorizes activation, mount a tightly scoped staff-only recommendation route.
3. Build duplicate *candidates* using category, broad taluka/locality, time window and approved semantic similarity. Persist only reviewable proposals.
4. Human-confirmed incident links cannot overwrite individual grievance records.

**Definition of done:** staff advice is evidence-linked and privacy-safe, or remains visibly disabled with tests showing why.

### Day 5: SLA, escalation and command center

1. Compute date-based demonstration SLA due dates from category policy snapshots and grievance submission date.
2. Display approaching/overdue cases, department queue, confidence and policy-gate reasons.
3. Trigger idempotent mock escalation tasks with durable audit, rate limits and human review for protected cases.
4. Benchmark a transparent historical statistical baseline before attempting ML; do not leak outcome fields as predictors.

**Definition of done:** reproducible SLA alert with audit and mock delivery receipt, not unsupported predictions.

### Day 6: voice and WhatsApp adapters

1. Attach ElevenLabs voice conversation to the same draft and confirmation backend, with correct consent and safe data projection.
2. Attach Meta WhatsApp test webhook with signature verification, replay protection and test-only send path.
3. Avoid unverifiable cross-channel identity joins; require verified account linking.
4. Do not let channel adapters bypass policy or audit.

**Definition of done:** web reliable; one or both secondary channels work in a test environment, otherwise demo an adapter simulator.

### Day 7: adversarial tests, observability and demo

1. Test routine case, sensitive human-only case, duplicate suggestion, SLA escalation and citizen dispute/reopen.
2. Verify every AI action has actor, timestamp, affected ID, model/tool, confidence, policy reason and redacted decision summary.
3. Capture privacy-safe Langfuse/LangSmith traces for public judges.
4. Complete deployment/readme/API instructions, failure modes and a two-to-five-minute demo.
5. Present synthetic data and unverified production assumptions explicitly.

**Definition of done:** independently reproducible paths, scoped permissions, no unauthorized closings, observable tool activity and clear limitations.

## Immediate next engineering ticket

**PostgreSQL baseline and source import verification.** This is the most important unresolved prerequisite in the current codebase, ahead of new agent development. It must use a disposable database, preserve importer and release invariants, test rollback and concurrency, and record observed test output. Until verified, continue to use the existing SQLite dev foundation and do not activate restricted retrieval.

## Stop conditions

Never commit secrets or source CSVs; never send sensitive free text to an unapproved model; never activate the currently unmounted RAG route on the basis of fictional fixture tests; never claim the app is production-ready without real provider, PostgreSQL, security and privacy acceptance.
