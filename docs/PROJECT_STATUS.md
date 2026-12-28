# Project status

The local product candidate on `product/judging-readiness` adds persistent Windows startup, organizer-backed C028 routing correction, local dictation and a reproducible three-scenario judging rehearsal. Its classification and retrieval evaluations use organizer synthetic data. See [judging guide](PRODUCT_READINESS.md) and [requirement matrix](HACKFUSION_MATRIX.md). Earlier phase entries below describe their respective milestones.

The local Phase 10 lab supports fictional end-to-end casework with retained approvals, simulated work orders and simulated notifications. Live provider evaluation, microphone validation, telephone service and production release remain pending. See the [Phase 10 guide](PHASE10_VOICE_AND_ACTIONS.md).

At Phase 1 acceptance, authentic dataset validation was pending. Milestone 12B below records the subsequent controlled ingestion. Historically, at the start of Phase 1F, `samadhan-rebuild` was at `d2afe3358d761d2e3b823c50e7be9aba64c899ea`, three commits ahead of the local `origin/samadhan-rebuild` tracking reference (`bc461e6`), with no local changes. This is a local tracking comparison, not a fresh remote query. The earlier commits `a24d6eb` and `bc461e6` are already included in that tracking reference. After a documentation commit, use `git status -sb` and `git log --oneline --decorate` for the current state.

## Evidence

- Foundation and remediation: `a076013`, `a24d6eb`, `bc461e6`.
- SQLite migration revision `439d4e1f51a7`: `1839398`.
- Fictional dataset importer tests: `ada27c6`.
- Health, policy and security QA: `d2afe33`; three consecutive full runs each reported 35 passed with one TestClient warning.
- Phase 1F documentation prepared: isolated virtual-environment install, SQLite migration, health endpoints, 35 tests and Ruff passed; independent review remains pending. The default system temp drive was full during the first install attempt; an isolated D: temp directory was used successfully.

## Remaining work

At this earlier checkpoint the official CSVs and guide were unavailable. PostgreSQL execution is untested. An earlier intermittent Alembic subprocess failure was not reproduced and remains unexplained. Starlette TestClient reports an HTTPX deprecation warning. Authentication is available only when explicitly enabled; citizen routes use current permissions and ownership checks, while staff workflows remain unimplemented. End-to-end privacy enforcement, immutable audit, agents, RAG, frontend and external integrations do not exist yet.

Milestone 12B subsequently validated the owner-authorized import on SQLite. PostgreSQL execution remains pending.

## Deferred review findings

Readiness checks connectivity and migration heads. API error bodies are safer but not fully unified. Structured logging intentionally omits raw messages and needs a safe, useful event vocabulary. Official CSV schema is provisional; PostgreSQL execution is unverified. At that checkpoint there was no CI pipeline. PR #2 subsequently added backend validation for pull requests targeting samadhan-rebuild and manual dispatch. These remain open engineering and operational concerns, not completed features.

## Phase 2A schema foundation

Revision `60bab2a3c2bb` adds identity and scope tables and nullable audit metadata. Four role definitions and seven permission definitions are seeded, with no user assignments or permission grants at migration time. Schema tests do not establish access-control enforcement. Phase 1's authentic dataset and PostgreSQL validation remain pending independently.

## Phase 2B authentication

Opt-in registration, Argon2id password verification, short-lived JWT login and current-user identity resolution are implemented. New accounts receive only a citizen assignment. This does not implement authorization or any grievance, department or administrative access. Rate limiting, email verification, password recovery, token revocation and production security review remain pending. No new migration is required.

Phase 2B.1 addresses request correlation in authentication events, malformed JWT claim handling, configuration error redaction and cache controls for token and identity responses. It requires no schema migration. Independent review and the remaining production safeguards are still needed.

Phase 2C adds the `b7e4a19c5d20` permission mapping migration and reusable database-backed, deny-by-default guards for global, department and ownership permissions. At that milestone no grievance endpoint or ownership/department schema was implemented; Phase 3A adds the latter. Durable auditing, authorization-management APIs, production security review, authentic datasets and PostgreSQL runtime validation remain pending.

Phase 2D adds a fixed-metadata provider boundary, audience projection and transaction-aware audit append service with migration `c3f9a42e10d7`. Only authorization and privacy decisions through this boundary are durably recorded; regular authorization diagnostics are not. Real grievance workflows, providers, end-to-end privacy, database-enforced audit immutability and PostgreSQL runtime validation remain pending.

Phase 2E adds server-controlled request IDs, a transaction-owning mutation helper, revalidated fixed-metadata provider access and migration-aware readiness. No new migration or grievance workflow is introduced. It does not establish production readiness or eliminate races across provider calls; Phase 3 must satisfy the authoritative-resource contract in [agent workflows](AGENT_WORKFLOWS.md).

## Phase 3A

Revision `5c23fa81208a` adds persisted draft and status-event tables and extends live grievances without inventing legacy owners or classifications. It does not implement capture, registration, transitions, endpoints, agents or provider processing. Authentic data validation, PostgreSQL execution, production security and independent review remain open.

## Phase 3B draft intake

Authenticated citizens can create, list, inspect, edit and abandon their own drafts. Updates use version predicates and mandatory transactional audit; authentication, authorization and privacy regression plus draft tests reported 84 passed. Confirmation, registration, extraction, clarification and real providers are not implemented by this milestone.

## Phase 3C local analysis

Owner-only version-checked analysis returns a strictly validated local result, retaining the verbatim complaint and citizen-provided location while marking inferred semantic fields unknown. It performs no translation, inference or provider call. Focused and regression tests: 63 passed. Registration and clarification remain pending.

## Phase 3D candidate classification

Analysis can propose exact category-name matches from the database, without asserting semantic confidence or authoritatively classifying or routing. Every candidate remains subject to human review. A separate owner loader handles valid confirmed unrouted grievances without weakening the general department loader. Classification/privacy regressions reported 92 passed; owner-isolation and authorization tests reported 16 passed.

## Phase 3E clarification

Revision `a48f2b63091c` adds typed optional clarification answers. Owner-authorized, version-checked responses can explicitly record unknown and question IDs are draft-bound. Relevant tests reported 26 passed, then 11 passed after draft-bound question validation. No real provider calls or registration are introduced.

## Phase 3F registration

Citizen preview tokens bind an actor, draft and version; explicit confirmation writes the draft state, one live grievance, an initial status event and audit in one transaction. Owner-only tracking includes unrouted grievances. Provisional candidates remain in human review. Registration/privacy regression reported 68 passed; registration, clarification and authorization checks reported 20 passed. Phase 3G subsequently added integration validation; PostgreSQL validation remains pending.

## Phase 3G integration

Fictional multilingual end-to-end and registration tests reported 14 passed. An initial full run had 170 passing and 38 fixture-discovery setup errors; shared fixture registration was corrected. Subsequent full runs passed, and the Phase 3H baseline reported 209 passed with the existing TestClient deprecation warning. SQLite migration upgrade, schema checks, disposable downgrade and re-upgrade passed for the earlier revision. PostgreSQL, authentic datasets, production security and independent review remain pending. This is not a production-readiness claim.

## Phase 3H clarification reconciliation

The previous implementation retained changed locality and taluka answers as active, allowing stale preview information and suppression of questions after a field was cleared. Revision `d19b4c82e713` preserves superseded answer history while current queries use only active rows. Draft edits, supersession, version increments and mandatory audit share a transaction. The defect was reproduced with two failing tests before correction. Focused security/importer validation passed 159 tests; final reconciliation, migration and expired-preview checks passed 13; two consecutive complete runs each passed 221 tests with one existing TestClient deprecation warning. Isolated SQLite upgrade, schema checks, disposable downgrade and re-upgrade passed. Downgrade refuses to discard supersession semantics. PostgreSQL and authentic dataset validation remain pending.

## Qualified Phase 3 acceptance

The owner accepted Phase 3 for continued development at `868fe84f8a32d3c242ec80aeb79e006f30ee98ac` on `samadhan-rebuild`, with Alembic revision `d19b4c82e713`. Independent review verified the remote HEAD, combined commit inventory and relevant clarification, registration and migration source. The reported engineering baseline was two consecutive full runs of 221 passing tests. The independent review did not run the suite locally.

Production deployment remains outside this acceptance. PostgreSQL runtime verification, authentic dataset validation, genuine LLM integration and production security hardening remain pending.

## Phase 4A shared foundation

The shared contracts and fictional adapter define the boundary between data preparation and retrieval. See [RAG architecture](RAG_ARCHITECTURE.md), [shared contracts](RAG_CONTRACTS.md), [team workflow](TEAM_WORKFLOW.md) and [Phase 4 acceptance](PHASE4_TASKS.md). The Phase 4A contracts remain the shared baseline for the local pipeline. Real grievance-data external processing remains disabled.

Phase 4A engineering validation passed the 221 existing tests and four new contract tests in separate runs. Both runs reported the existing Starlette TestClient deprecation warning.

## Phase 4 solo development

The `samadhan-rebuild` starting point `e468940986c3c831e6fc1c24f974ab49a79b6cf1` passed 252 tests. Arya owns the local approval and privacy projection, offline E5 adapter, complete Chroma generation adapter, and sealed integration with existing staff retrieval. The recommendation route remains unmounted. Fixtures exercise the new boundaries without processing authentic data or invoking real Chroma and E5.

The final full suite passed 272 tests, with one skipped Windows symlink test and one existing Starlette TestClient deprecation warning. The focused RAG run passed 51 tests with the same skip. Importer and privacy regressions passed 72 tests. Ruff and whitespace checks passed.

Release remains pending owner approval of the dependency lock and immutable model artifacts, real offline E5 trials and validation of any optional Chroma deployment, authentic import and privacy review, PostgreSQL concurrency validation, and API activation. See [the data pipeline](RAG_DATA_PIPELINE.md), [solo workflow](TEAM_WORKFLOW.md) and [acceptance criteria](PHASE4_TASKS.md).

## Phase 4 SQLite vector backend

Baseline 441b105d168fc5efb6dcba92f4cca3cafd1a6baa passed 272 tests with one skip. The SQLite backend passed all 19 dedicated tests. The combined RAG, privacy, authorization and importer selection passed 152 tests with one skip. The final suite passed 294 tests with one skipped host symlink test and one existing Starlette TestClient deprecation warning. Ruff and whitespace checks passed. Actual NTFS junction rejection, spawned writer interruption and fresh-process reopen were validated on Windows.

Real SQLite benchmarks covered 800, 5,000 and 10,000 fictional vectors with both scorers. At 800 vectors the median top-5 query took 17.33 ms with NumPy and 39.41 ms with the reference scorer. See [benchmark measurements](RAG_DATA_PIPELINE.md#observed-windows-results). The optional Chroma adapter and recommendation router remain disabled by default. Model and authentic dataset validation, power-loss durability and PostgreSQL release consistency remain open.

## Phase 4H.1 audit and release foundation

Additive revision `9da14f0cb681` follows `d19b4c82e713`. It preserves existing audit history, backfills actor authorization versions at 1, and seeds disabled official and fictional domains. Each domain can designate at most one active generation through a nullable unique slot. The migration creates no approvals, attestations, active generations or receipts. Downgrade refuses to remove retained receipts. Existing account registration initializes the new actor version in its own transaction.

The unmounted recommendation route records action-specific outcomes. A strict internal candidate and restricted receipt service exercise evidence binding in disposable databases. The production event/receipt finalizer, participating writer locks and real PostgreSQL concurrency tests remain pending. See [writer inventory](RAG_ARCHITECTURE.md#release-boundary-4h1), [receipt contracts](RAG_CONTRACTS.md#internal-release-provenance) and [commit reconciliation](RAG_RETRIEVAL.md#recommendation-outcome-audit).

## Phase 4H.2A coordinated release writers

The accepted foundation baseline at `aa090f0` passed 300 tests with one Windows symlink skip. Internal writers now coordinate account, assignment, policy, intake, import, revision and staged generation changes. Existing schema revision `9da14f0cb681` supports these operations. Domain enablement and HTTP evidence release remain prohibited pending privilege enforcement, finalization and PostgreSQL concurrency validation. See the [writer inventory](RAG_ARCHITECTURE.md#coordinated-release-writers-4h2a).

## Phase 4H.2B transactional finalization

Baseline `9764287` passed 306 tests with one host symlink skip. The new internal fictional workflow binds a revisioned query to the embedding input and revalidates the selected evidence under shared locks before the audit and receipt commit. The schema head remains `9da14f0cb681`. PostgreSQL concurrency, writer privilege enforcement and offline artifact integrity remain acceptance gates. The recommendation router and production release stay disabled. See the [validation boundaries](RAG_RETRIEVAL.md#internal-transactional-finalization-4h2b).

Local validation passed all 30 dedicated finalization tests. Related regressions passed 189 tests with one Windows symlink skip. The complete suite passed 336 tests with the same skip and one existing Starlette TestClient deprecation warning. Ruff passed. SQLite fixtures and injected transaction failures cover functional behavior; PostgreSQL concurrency remains unverified.

## Phase 4 milestone 7 — awaiting owner review

From baseline `7645da37`, revision `b3c742a8d190` adds write-once vector artifact and approval-manifest checksums to the existing SQL generation authority. Disposable SQLite validation covered upgrade, schema comparison, downgrade, re-upgrade, retention protection and legacy records. The integrity and release regression selection passed 101 tests with one skip. The full suite passed 352 tests with one Windows symlink-creation skip and one existing TestClient deprecation warning. Ruff passed. PostgreSQL execution, deployment access controls, genuine E5, authentic data, and production release remain pending. Milestone 8 requires publication and owner confirmation of the new HEAD.

## Phase 4 milestone 8 — import verification

Milestone 7 was published at `19c5010a2d7c73bbdd82dc81e1c3f6e6cafdb390`. Revision `e91a62f347bc` retains coordinated category-policy writes for verification against complete imported source payloads. Authentic dataset validation, PostgreSQL execution, privilege enforcement, and production activation remain pending.

Fictional SQLite validation passed 37 importer tests in 52.89 seconds and 110 release, privacy, authorization, artifact and migration regressions in 107.73 seconds. The full suite passed 365 tests in 309.78 seconds, with one Windows symlink-creation skip and the existing Starlette TestClient warning. This adds 13 passing cases to the accepted baseline. Ruff and whitespace checks passed.

## Phase 4 milestone 6 — database privilege and maintenance design

Milestone 8 was verified on the published branch at `342b61c27510c8f9c901a35ddaf11c7cf38a8abd`. The [database security design](DATABASE_SECURITY.md) is ready for owner review. It covers writer permissions, isolated credentials, audit and receipt retention, and fenced maintenance and recovery. No SQL grants, functions, migrations or application changes were applied. The prior regression baseline remains 365 passed and one skipped; this documentation-only milestone did not rerun pytest. The migration head remains `e91a62f347bc`. PostgreSQL enforcement and concurrency tests are planned. Production release stays disabled.

## Phase 4 milestone 13 — dependency-independent integration

Published Milestone 6 baseline `1ea7aa61b355b87f7cd80a157599d1403a575147`. The isolated test API uses the revisioned preparation and receipt finalizer. Production configuration supplies no recommendation backend and the application does not include the router. Schema head remains `e91a62f347bc`.

Validation on the isolated fictional app passed 17 HTTP tests in 23.54 seconds. Security, import, artifact, finalization and migration regressions passed 203 tests in 231.68 seconds. The full suite passed 381 tests in 356.23 seconds, with one Windows symlink-creation skip and one existing Starlette TestClient deprecation warning. The earlier HTTP regression moved into the dedicated suite; net increase over the accepted baseline is 16 passing tests. Ruff and whitespace checks passed.

## Milestone 12B controlled dataset ingestion

Milestone 13 is published at e0dc6e9. The owner-authorized local HackFusion inputs passed the guarded SQLite trial at revision e91a62f347bc. The importer preserved all 850 rows. Identical batches left every table unchanged, including after a coordinated privacy restriction. An injected failure rolled back the complete batch and a fresh retry succeeded. Both disabled release domains remained disabled. The trial produced zero live grievances, approvals, attestations, generations or receipts. Both source-bearing databases were removed. See [dataset setup](DATASET_SETUP.md#milestone-12b-controlled-trial) for scope, checksums and remaining review requirements. The accepted full-suite baseline remains 381 passed, one skipped and zero failed.

## Milestone 12C prototype semantic validation

Milestone 12B is published at 482cddbde6d019844dc8708446b5af5e9ad38414. The strict local import now selects hackfusion-synthetic-v1. Structural, routing, privacy and historical outcome checks run before the existing import transaction and consume the same immutable source bytes. The legacy minimum-header entry point remains available. Fictional tests cover file replacement after validation, blocking failures, identical reruns and coordinated privacy changes. The [dataset contract](DATASET_SETUP.md#hackfusion-synthetic-v1) defines acceptance and review findings. The [historical review procedure](RAG_DATA_PIPELINE.md#historical-evidence-review-after-semantic-validation) describes the separate human decisions still required.

This milestone used fictional test records. The earlier controlled SQLite trial remains the ingestion evidence for the owner-authorized source. Migration head remains e91a62f347bc. PostgreSQL, genuine offline E5, reviewed historical evidence, production privileges and deployment acceptance remain pending. The production recommendation router and release domains remain disabled.

Validation passed on disposable fictional inputs. The 44 dedicated tests took 1.74 seconds. The 122 existing focused regressions took 136.85 seconds. The full suite passed 425 tests in 339.68 seconds, with one Windows symlink-creation skip, zero failures and the existing Starlette TestClient deprecation warning. This adds 44 passing tests to the accepted baseline. Ruff and tracked and untracked whitespace checks passed.

## Milestone 12D historical evidence review rehearsal

Verified the published 12C commit 86e113b8a202dad3e359e932cda58d2f3ba9307e and Alembic head e91a62f347bc. This milestone changes tests and documentation only. All inputs and decisions in the rehearsal were fictional.

| Lifecycle check | Evidence and boundary |
| --- | --- |
| Import to review | The dedicated lifecycle test strictly imports fictional Resolved and Closed records, verifies the history checksum and checks the proposed sanitized field projection. An otherwise complete fictional manifest cannot publish approval in a database with import metadata. Both domains stay disabled there. |
| Projection, scope and generation | Existing pipeline, retrieval, generation-writer and artifact-integrity tests cover SQL scope and policy, partial manifests, wrong domains, sealed vector bytes and generation replacement. The finalization fixture uses a separate import-free database, simulated trusted approvals, a fictional encoder and a test-only ready domain. |
| Release | Existing finalization and HTTP tests exercise actor scope, acknowledged audit and ordered evidence receipts, rollback on persistence failure and suppression of unsupported evidence. No official release path was exercised. |
| Withdrawal and replacement | The dedicated lifecycle tests exercise the coordinated writer after an acknowledged advisory. A new decision at the current epoch omits only the withdrawn document or attestation, despite the old vector generation. Ordered evidence from the first decision survives. Replacing a revision retires its attestation. A stale revision and a subsequent category restriction both prevent a new attestation. |
| Reviewer mandate | The writers trust the caller. Neither a logged-in reviewer with a current mandate nor an atomic reviewer decision record is required by those helpers. The test simulates review and does not prove denial for an unauthorized reviewer. |

The [owner review procedure](RAG_DATA_PIPELINE.md#owner-procedure-for-a-future-authorized-historical-review) covers screening, sanitized fields, corroboration, provenance, revocation and aggregate reporting. The next decision is whether to authorize the [reviewer permission and audit design](SECURITY.md#reviewer-authority-gap). PostgreSQL enforcement, genuine human review and production activation remain pending.

The four dedicated lifecycle tests passed in 31.55 seconds. The existing targeted suites passed 233 tests in 436.80 seconds, with one Windows symlink-creation skip and zero failures. Each invocation emitted the existing Starlette TestClient deprecation warning. Ruff and whitespace checks passed. The recorded full-suite baseline remains 425 passed, one skipped and zero failed.

## Phase 4 combined validation and external gates

The published 12D baseline was 3061b02fd2c06337c48f0759f4e92e9026a88eaf on samadhan-rebuild. The local changes add revision 0d74c4a21f88 after e91a62f347bc. Existing approvals acquire no reviewer provenance through migration. New review mandates require deliberate operator action.

The combined serial pytest run completed with **435 passed, 1 skipped, 0 failed in 812.17 s**. Windows symlink creation was unavailable and Starlette reported the existing TestClient/httpx deprecation. The focused reviewer and acceptance modules passed six tests in 68.81 s. The opt-in evaluation wiring smoke passed separately with a fictional encoder in 27.17 s. It produced no measured E5 quality result. Disposable SQLite validated upgrade, schema comparison, empty downgrade and re-upgrade. A separate populated in-memory downgrade was refused and preserved its mandate and migration head. An earlier file-backed ad hoc probe encountered a Windows temporary-file cleanup lock. PostgreSQL compilation covered only the new migration delta. No PostgreSQL database connection or change to an existing database was part of acceptance.

The independent review workflow remains unavailable for actual historical evidence pending operator authorization and two separate human authorities. No authentic data was imported in this execution. Historic 12B counts describe a controlled import, not eligibility. Both production release domains remain disabled by default; recommendations remain unmounted. The acceptance matrix in PHASE4_TASKS.md and lab procedures in DATABASE_SECURITY.md and RAG_DATA_PIPELINE.md distinguish fictional verification from runtime, human and deployment gates.

## Team integration validation

Merge 0fcabbc incorporates the historical RAG implementation and PR #2 (backend CI and the HackFusion kickoff). The combined local run with the reviewed checkout hardening passed 435 tests in 422.50 s, with one Windows symlink skip and one Starlette deprecation warning. Twelve focused checks passed in 43.85 s. SQLite upgrade, downgrade, re-upgrade, schema checks and retained-authority downgrade protection passed. Hosted Ubuntu CI and the genuine runtime and human review gates in PHASE4_TASKS.md remain separate. The production recommendation route is unmounted.

## Phase 5 candidate

Built on published 3a7dda7 with PRs #1 and #2 integrated. Migration 174bb971a05d adds pair assessments, department mandates, explicit group membership and retained decisions. The Phase 5 router remains unmounted. PostgreSQL, actual projection authority, offline E5, independent evaluation and production acceptance remain open. See the [Phase 5 checklist](PHASE5_DUPLICATES.md).

Phase 5 local acceptance used fictional fixtures and disposable SQLite databases. The final full suite completed with 448 passed, 1 skipped and 0 failed in 2563.20 seconds. The skip was Windows symlink creation; the existing Starlette TestClient deprecation warning remains. The focused duplicate, authorization, privacy/audit and migration run passed 67 tests in 76.93 seconds. The new schema round-trip verified six empty tables, foreign keys, eight retention triggers and schema parity after re-upgrade. Populated downgrade protection passed. Ruff and tracked/untracked whitespace checks passed. Genuine PostgreSQL and ML validation remain pending.

## Phase 6 SLA intelligence

Phase 6 adds a dependency-independent, fictional-fixture SLA evaluation lane on revision `24c6a19be803`. The published Phase 5 baseline is `a947372d72122ccd9c579cefe08b3fc1785b2f87`. Operational policies, representative outcome evaluation, PostgreSQL concurrency and privilege checks, delivery approval and the outstanding Phase 4/5 gates remain open. See [Phase 6](PHASE6_SLA.md).

## Phase 7 workflow integration

The optional graph runtime composes existing services with an ephemeral checkpointer. Runtime topology, limits and external gates are documented in [Phase 7 workflows](PHASE7_WORKFLOWS.md).

## Phase 8 citizen portal

Phase 8 implements the local citizen portal against authenticated FastAPI contracts. The isolated development composition adds ephemeral workflow operations. Production activation and Phase 9 require separate review. [Portal scope and validation](PHASE8_CITIZEN_PORTAL.md)

## Phase 9 case management

Phase 8 is published at `6dd0bb7846d414ea9ee0d14ea77a57409be7402c`. Phase 9 adds a loopback-only case workspace, read-only administration and citizen resolution feedback for owner review. See [Phase 9 evidence and acceptance boundaries](PHASE9_OFFICER_PORTAL.md).

Local validation completed with 486 backend tests passed and 3 skipped, 16 citizen tests passed and 8 officer tests passed. Edge exercised the complete fictional resolution and citizen acceptance path. Owner publication and external runtime acceptance remain open.

## Phase 11 offline verification

The offline candidate has completed local portal, backend and migration validation. Genuine provider quality, hosted CI and durable restart acceptance remain pending. [Phase 11 decision and evidence](PHASE11_EVALUATION_AND_OBSERVABILITY.md)

## Integrated Windows judging revision

The local integration is based on the default branch at `6b32825329676b133b4f8a382edd43954cfe312d`. Use the [integrated requirement audit](INTEGRATED_HACKFUSION_REVIEW.md) and [rehearsal sequence](DEMO_SCRIPT.md) for this checkout. Earlier published CI, media and private tracing attest to their respective earlier revisions.
