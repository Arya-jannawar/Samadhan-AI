# Current master spec coverage

- [x] Reuse the existing citizen and officer portals, dataset importer, LangGraph workflow, routing and policy gates, historical retrieval, duplicate review, case actions, SLA scoring and local traces.
- [x] Add a local WhatsApp sandbox. Authenticated delivery retries reuse the same draft. The citizen can review, confirm and track it through the existing portal.
- [x] Add an optional local SLA sweep. A configured staff account refreshes visible active cases in one department and produces the existing reviewable alerts.
- [x] Add a lab supporting-file flow. Citizens can replace or remove a PDF, PNG or JPEG before confirmation. Confirmed files stay private and visible only to the owner and eligible staff.
- [ ] Verify production file retention and scanning requirements and add live WhatsApp media delivery.
- [ ] Add streaming chat if needed beyond the current turn-based interface. Validate natural-speech quality in all three languages.
- [ ] Provision and validate live channel credentials, delivery, PostgreSQL and the hosted environment. Keep synthetic judging runs separate from operational data.

See [demo steps and lab limits](docs/DEMO_SCRIPT.md#whatsapp-sandbox-and-sla-monitor).

## Phase 3 implementation

[Phase 10 acceptance checklist](docs/PHASE10_VOICE_AND_ACTIONS.md) covers offline integration and the remaining live-provider, audio and production gates. Earlier phase records follow.

Phase 3 is accepted for continued development at `868fe84f8a32d3c242ec80aeb79e006f30ee98ac`. See [project status](docs/PROJECT_STATUS.md#qualified-phase-3-acceptance) and the [Phase 4 acceptance checklist](docs/PHASE4_TASKS.md).

- [x] 3B — Authenticated draft intake and owner-scoped mutations. Focused and security regressions: 84 passed (one TestClient warning).
- [x] 3C — Conservative validated local extraction without external processing; 63 focused and regression tests passed (one TestClient warning).
- [x] 3D — Conservative candidate classification and fail-closed safety. Classification/privacy regressions: 92 passed; owner isolation/authorization: 16 passed (one TestClient warning each).
- [x] 3E — Deterministic, resumable optional clarification. Related regression: 26 passed; final draft-bound question and migration checks: 11 passed (one TestClient warning).
- [x] 3F — Explicit confirmation, atomic registration and citizen tracking. Registration/privacy regression: 68 passed; final registration/clarification/authorization checks: 20 passed (one TestClient warning).
- [x] 3G — Integration and engineering review checks. The Phase 3H baseline suite passed 209 tests; PostgreSQL and authentic dataset validation remain pending.
- [x] 3H — Clarification reconciliation and final validation: two consecutive full runs each passed 221 tests with one existing TestClient deprecation warning; PostgreSQL and authentic dataset validation remain pending.

Baseline: `e38a11a269a42291d2cdd7232dc257452fb9fc4d`; 169 tests passed, one TestClient deprecation warning. Authentic dataset and PostgreSQL validation remain pending.

3G: multilingual end-to-end and registration tests reported 14 passed. The first full run reported 170 passed and 38 fixture-discovery setup errors; the shared fixture registration was corrected and a combined authentication/registration/clarification run then reported 40 passed. Earlier full runs reported 208 passed, followed by 209 passed after the expired-preview retry test was added. The Phase 3H baseline also reported 209 passed. Each successful run reported one existing TestClient deprecation warning.

3H: the new locality/taluka regression first reproduced the defect with two failures. After correction, the focused security/importer suite passed 159 tests, the final reconciliation/migration/expired-preview selection passed 13 tests, and both consecutive full runs passed 221 tests. SQLite migration upgrade, schema check, disposable downgrade and re-upgrade passed. A downgrade is blocked if it would discard supersession semantics. Independent review is still required.

## Phase 4 solo development

- [x] Keep the shared 4A contracts and add the local trusted approval, E5 embedding, and immutable generation interfaces.
- [x] Exercise the offline integration with fictional encoders and storage, including authorization, approval revalidation and audit-before-release.
- [ ] Review and approve Windows dependency resolution and the pinned E5 artifacts. Validate real E5 with outbound access denied. Real Chroma validation is required only if that optional backend is selected.
- [x] Validate the owner-authorized guide and CSV import on disposable SQLite (Milestones 12A and 12B).
- [ ] Validate the historical review workflow, PostgreSQL concurrency and future router activation.

See the [Phase 4 checklist](docs/PHASE4_TASKS.md). The repository owner manages Git writes.

- [x] Implement SQLite immutable vector generations, standard-library and NumPy exact scoring, and a seeded storage benchmark.
- [ ] Validate genuine offline E5 inference, reviewed historical evidence and the PostgreSQL release protocol.

## Phase 4H

- [x] Add disabled release-domain and receipt foundations, strict candidate validation and action-specific RAG outcome auditing.
- [ ] Coordinate writers, implement PostgreSQL finalization and exercise both commit orderings with independent transactions. See [release architecture](docs/RAG_ARCHITECTURE.md#release-boundary-4h1).
- [ ] Obtain owner approval before runtime activation.

## Phase 4 import verification

- [x] Separate original CSV privacy flags from current category policy in identical-import verification. Preserve release epochs and retained evidence on a verified rerun.
- [x] Verify Milestone 8 publication on `samadhan-rebuild` at `342b61c`.
- [x] Document Milestone 6 writer permissions, maintenance and recovery, and the PostgreSQL acceptance matrix in the [database security design](docs/DATABASE_SECURITY.md).
- [x] Verify publication of the Milestone 6 design. Function implementation, PostgreSQL enforcement tests and release activation require separate approval.

## Phase 4 recommendation integration

- [x] Verify Milestone 6 publication and connect the isolated fictional HTTP route to the transactional finalizer.
- [x] Verify Milestone 13 publication at e0dc6e9.
- [x] Milestone 12B verified the 20/30/800 import, no-op, policy tightening and rollback. See [dataset setup](docs/DATASET_SETUP.md#milestone-12b-controlled-trial).
- [x] Implement the HackFusion v1 semantic validator and verify strict import using fictional fixtures.
- [x] Rehearse historical review boundaries with fictional data and document the owner review procedure.
- [ ] Approve a scoped, transactionally audited reviewer workflow before any actual historical review. Genuine PostgreSQL, model and activation gates remain open.

## Phase 4 handoff

- [x] Bind new strict import batches to immutable per-record provenance and protect the historical reviewer boundary with current authentication, department authorization and operation-specific mandates.
- [x] Exercise independent fictional approval and attestation through indexing, finalization, audit, revocation and preserved receipt history.
- [x] Prepare bounded offline model evaluation, hash verification and opt-in PostgreSQL lab scenarios.
- [ ] Owner review of the additive migration, protected reviewer identities, mandate operator, review inputs and compromise procedures.
- [ ] Run the isolated PostgreSQL deployment, privilege, concurrency, failure and recovery lanes. Verify actual role separation for every supported operation.
- [ ] Approve dependency remediation, acquire verified artifacts, enforce outbound denial and run genuine E5 with independently adjudicated labels.
- [ ] Authorize controlled official ingestion with review witnesses, two-person review, advisory integration acceptance and separate production deployment review. See [the acceptance matrix](docs/PHASE4_TASKS.md).

## Phase 5 duplicate review

- [x] Implement and exercise isolated live-grievance matching, scoped mandates, explicit pair groups, retained decisions and transactional audit.
- [ ] Review the working changes and migration. Before activation, validate PostgreSQL enforcement, purpose-specific projection approvals and independently labelled multilingual results. Keep production routing disabled.

## Phase 6 SLA intelligence

- [x] Implement the bounded evaluator, policy snapshots, scoped alerts, human review and SQLite retention tests.
- [ ] Obtain operational clock and adjustment rules, validate the scoring policy with independently reviewed outcomes, and exercise database enforcement on PostgreSQL.
- [ ] Review publication and production controls separately. Keep notification delivery and Phase 7 orchestration disabled.

## Phase 7 workflow integration

- [x] Implement the isolated LangGraph runtime and fictional workflow tests.
- [ ] Review the workflow candidate, real PostgreSQL and durable recovery gates before deployment or frontend integration.

## Phase 8 citizen portal

Review the citizen portal for publication. Native-speaker and assistive-technology review remain open. Coordinate citizen feedback and dispute contracts with Phase 9. [Phase 8 handoff](docs/PHASE8_CITIZEN_PORTAL.md)

## Phase 9 case management

Review the isolated officer workspace, scoped mandates, resolution/dispute flows and retained migration for publication. Operational mandate issuance, PostgreSQL validation, accessibility review and deployment remain open. [Phase 9 handoff](docs/PHASE9_OFFICER_PORTAL.md)

## Phase 11 offline verification

Owner decisions still open include independently adjudicated inputs, separately scoped provider pilots, the SQLite saver and PostgreSQL laboratory. See the [acceptance register](docs/PHASE11_EVALUATION_AND_OBSERVABILITY.md#approval-register).
