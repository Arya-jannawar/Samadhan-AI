# Security Design

The server checks both category flags before external processing. Recording consent cannot establish eligibility. Only an exact, server-selected fictional PCM fixture can enter the test transcription route. The live Groq evaluation adapter is excluded from the web lab. See the [Phase 10 guide](PHASE10_VOICE_AND_ACTIONS.md).

The controls below are design commitments unless implemented and tested. Phase 1 does not provide authentication, authorization, provider enforcement, or immutable audit storage. Audit records have actor/action/reason fields, but neither append-only enforcement nor complete event capture is implemented. Field-name redaction is not general PII detection; safe event names and explicitly redacted structured fields must be used, and raw complaint bodies and credentials must not be logged.

The application uses SAMADHAN_DATABASE_URL, SAMADHAN_LOG_LEVEL, SAMADHAN_ENVIRONMENT and the documented SAMADHAN_AUTH/JWT settings. CORS, provider and observability variables in the example are placeholders and do not enable those features. SQLite is a local/test database; production PostgreSQL and secret management require separate configuration and validation.

## Test stability and dependency observations

An earlier Alembic fixture subprocess exited with code 120 and a truncated SQLite traceback. The cause remains unresolved: a file lock, path or subprocess output issue cannot be established from the surviving traceback. Each test uses its own pytest temporary directory and explicitly sets a SQLite URL, the repository working directory, and a separate process environment; engines and sessions are closed. Migration subprocess output is now captured for diagnostics without retries. Migration cycles ran successfully in three consecutive full-suite runs and a standalone run; this does not establish that the original failure is fixed.

The installed Starlette TestClient reports deprecation of its HTTPX integration. Tests still pass; upgrading or replacing that integration requires separate compatibility review. Redaction is field based, and arbitrary free text must not be logged. SQLite foreign keys are enabled by the application engine; PostgreSQL behavior remains untested.

## Implemented foundation

The standalone deterministic privacy function permits minimized external processing only when both sensitivity and identity-hiding flags are explicitly false. Unknown or restricted flags require human review. No provider integration exists, so this function is not yet an enforced provider boundary. Health errors avoid exposing internal exceptions, correlation IDs are constrained, and application logging omits raw message text. The field-redaction helper removes known sensitive keys recursively; it cannot identify all PII or guarantee that other loggers are safe. SQLite connections enable foreign keys. Source CSVs, local databases and `.env` files are ignored by Git.

Phase 2A adds role, permission, user and scope tables, not authorization enforcement. Phase 2B adds opt-in registration and login: passwords are hashed with pwdlib's recommended Argon2id configuration, with library-generated salts and hash upgrades on successful login. Registration atomically assigns only the global citizen role. A current-user dependency verifies an HS256 token and loads the current account; it does not grant access to grievances or departments. Tokens contain a subject ID, issued/expiry times, issuer, audience, unique ID and access type; roles and personal details are excluded. Token signature, algorithm, required claims, expiry, issuer and audience are validated.

Authentication must be explicitly enabled with a securely generated random base64 signing key containing at least 32 bytes. Settings reject missing, malformed, short and obvious low-diversity keys; no program can establish randomness from a single supplied value. Never log passwords, hashes, bearer tokens or source payloads. Authentication event names are allowlisted. Field-based log redaction is not comprehensive PII detection.

Email addresses are trimmed, syntax-validated, lowercased and internationalized domains converted to ASCII IDNA; internationalized local parts are explicitly rejected. Gmail-specific rewriting and email ownership verification are not performed. Duplicate registration returns a generic 409, which can still reveal account existence. Registration/login require rate limiting and brute-force controls before production; email verification, password recovery, token revocation, account lockout and immutable audit also remain unimplemented. Tokens are stateless until expiry (15 minutes by default), but disabled/deleted accounts are rejected on each authenticated request. The legacy audit actor identifier is not a foreign key and nullable audit metadata is not immutable or automatically recorded.

Phase 2B.1 hardens diagnostics: authentication events carry the validated request correlation ID through request-local context, which is reset after each request; signing secrets and other configuration inputs are redacted from settings validation errors. Access-token timestamps must be integers with expiration after issuance, in addition to signature, issuer, audience and expiry checks. Successful login and current-user responses use `Cache-Control: no-store` and `Pragma: no-cache`. These changes do not implement authorization or make the service production-ready.

Phase 2C provides deny-by-default permission guards, using active-user state, current role assignments and current database grants constrained by an explicit role-permission matrix. Scoped staff access requires a matching existing department; global permissions do not imply grievance access. Ownership checks require a server-loaded owner ID. Authorization events contain allowlisted event/reason codes and validated correlation IDs, not identity, token or complaint content; they are not immutable audit events. Citizen routes enforce server-side ownership; future staff routes must enforce authoritative department lookup.

## Phase 2D privacy and audit boundary

Category policy is loaded from the database. The nine combinations of sensitive/identity-hiding flags deny external access and require review unless both are explicitly false. Missing categories or malformed flags fail closed. Even when eligible and authorized, the boundary rejects every caller-provided payload field and sends only fixed server-generated category-policy metadata to an injected callback. No unstructured complaint text, names, contact details, exact locations, raw ORM data, nested metadata, images or audio are forwarded. This is not comprehensive anonymization; future free-text or media processing needs separate design and review. The current category lookup does not prove a grievance was correctly classified or routed.

Audience projection emits only allowlisted status values, with authorized citizen/staff context required by trusted callers. It never includes identity or precise location; even a system administrator cannot bypass this projection. Human review is required for sensitive, identity-hiding and unknown policies. Automatic rejection, legal-liability determination, identity disclosure and autonomous resolution are prohibited by current policy primitives, but officer and closure workflows remain unimplemented.

The audit append service validates actor identifiers and fixed action, outcome, reason and target types; it does not accept arbitrary payloads or prompt text. HTTP middleware generates a new canonical UUID for each request and ignores incoming correlation IDs, aligning logs and audit without persisting arbitrary client strings. `AI_SYSTEM`, model IDs and confidence remain disabled until a genuine trusted AI integration exists. Service-level append-only does not prevent direct database mutation.

The protected-mutation helper owns a fresh transaction, loads authoritative resource state, checks current authorization and resource policy, runs a trusted database-only callback, then appends the required audit record before committing. It rejects an already-active session and blocks `Session.commit()` in callbacks; callbacks must not use independent connections, perform irreversible side effects or be supplied by clients. Authorization/resource denials roll back the mutation and are recorded in a separate transaction. Audit persistence failures propagate. SQLite's single-writer behavior makes independent writes during an existing write transaction unsafe; PostgreSQL will require a reviewed isolation/locking strategy.

The provider boundary records decisions, rechecks permission and category policy in a fresh transaction, records that decision, and only then invokes a fixed-metadata mock callback. The final check and external call are not atomic: permissions or policy can change in the remaining gap. A successful authorization decision is not an execution success; callback exceptions and unexpected outputs produce safe failure statuses, and only a strict acknowledgement result is accepted. Never treat provider output as a trusted business record. Real grievance-data provider processing remains disabled pending authoritative resource binding, policy versioning and a reviewed execution strategy.

### Production readiness assessment

This is not production-ready. Before deployment, implement and verify rate limiting and brute-force controls, email verification and account recovery, token revocation, TLS and deployment configuration, managed secrets, CORS/browser security, dependency and supply-chain checks, database least privilege, audit retention and immutable storage, restricted audit access, backup/recovery, a real provider privacy design and PostgreSQL runtime tests. PostgreSQL audit privilege separation should prevent the application role from modifying or deleting audit rows while allowing appropriately restricted audit reads. No such database privilege policy is installed here.

## Planned controls

- Backend RBAC and department row-level checks on every staff operation; roles and department IDs from browsers are untrusted.
- Short-lived signed access tokens, secure password hashing/identity-provider integration, refresh-token rotation and revocation planning.
- TLS in deployment, secure headers, strict CORS, CSRF protection for cookie flows, input/schema validation, upload limits and rate limits.
- Secrets only through environment/secret management; `.env` is ignored and `.env.example` contains placeholders. CI secret scanning is required.
- Privacy gate applies official `sensitive` and `identity_hiding` flags before provider calls, retrieval display, logs and dashboard rendering.
- Structured audit events are append-only and redact sensitive payloads. Logs never store secrets, raw token values or private reasoning.
- Parameterized ORM access, migration review, dependency vulnerability scanning and least-privilege database credentials mitigate common application and supply-chain risks.

## Risk register

| Risk | Mitigation | Phase |
| --- | --- | --- |
| Sensitive text leaks to cloud model | provider boundary after deterministic policy gate and redaction tests | 3/7 |
| Incorrect automated disposition | no reject/close/merge tools; human gates | 3 onward |
| Cross-department data exposure | service-level scope checks and integration tests | 2 |
| Dataset schema drift | strict ingestion validation, checksum and import report | 1 |
| Prompt injection in complaint text | treat content as untrusted data; structured tool schemas and allowlists | 3/7 |
| Stale/deceptive SLA information | authoritative timestamp/policy computation and event trail | 6 |

Incident response begins by preserving audit logs, disabling affected provider/integration credentials, placing impacted flows into human review and notifying the authorized project owner. No public claims or metrics are generated from unverified data.

## Phase 3A resource security

Draft and grievance complaint text and summaries are confidential and must not be logged or projected to public/provider outputs. No endpoint currently exposes them. The resource loader rejects legacy rows missing authoritative relationships, draft confirmation or matching ownership; it is not an authorization decision. Unrouted and unclassified records require a separate reviewed human-review access design, not a broader grant. Current category policy and the stored snapshot must both permit processing, with unknown or conflicting values requiring review. This policy primitive does not enable real provider processing. Tracking references are identifiers, not secrets. Raw SQL can bypass ORM UUID validation; trusted write services must validate event correlation IDs and actor/reason codes.

## Phase 3 citizen endpoints

All draft and grievance requests authenticate and check current permissions and server-loaded ownership. Draft writes use a separate fresh session so authentication's read transaction cannot be accidentally committed or rolled back; the owned transaction rechecks current user and grants and commits required audit atomically. Request and response error bodies do not echo complaint values; citizen responses are no-store. Tracking references are not credentials. Confirmations require literal boolean `true` and a signed, 15-minute preview token bound to the authenticated actor, draft and expected version. The token is not an authorization grant and is checked alongside current database permissions. An expired signed preview cannot create a grievance; it can identify an already completed replay only after current authentication and ownership checks.

New registrations remain in human review with no automatic routing or closure. Snapshot and current policy must both be considered by future external processing; a later restriction wins. Review and officer endpoints, audit database immutability, token revocation, rate limits, PostgreSQL concurrency verification and production security controls remain outstanding. SQLite's write serialization and test results do not establish PostgreSQL isolation guarantees.

Draft editing and clarification supersession share the protected mutation transaction and mandatory audit. Superseded confidential answers are retained in the database and must receive the same access controls, retention policy and protection as active answers; they are not returned in the current preview. A draft version change invalidates older previews for new registration. Expired signed previews remain usable only for a previously completed, currently authorized idempotent retry. No real grievance data is sent to external providers.

## Historical recommendation audit

Action `rag.recommendation` requires a human actor UUID, correlation UUID and grievance target. Denials use `unresolved`. Enforce the following pairs only.

| Outcome | Allowed reasons |
| --- | --- |
| advisory | verified_resolution_evidence |
| insufficient_evidence | projection_unapproved, no_eligible_history, resolution_unverified |
| unavailable | domain_not_ready, generation_incompatible, authority_unavailable, adapter_unavailable, consistency_retry_exhausted |
| denied | resource_unavailable |

Retain opaque IDs, versions, digests and ordering in access-restricted receipts only. Exclude raw text, emails, provider errors, paths, scores, secrets and embeddings. Ordinary diagnostics must never serialize the candidate, receipt or validation inputs. Preserve prior audit events. Disable direct untrusted writes to authority and receipt tables; this milestone supplies neither tamper-proof storage nor a production release protocol.

## Coordinated release maintenance

The writer services are trusted internal operations. Calling them requires separate administrative authorization. Restrict direct database and artifact writes, including migration and restore credentials. For unsupported writers, drain and disable release before maintenance, then reconcile retained decisions, revisions and active generations. Keep both release domains disabled and the router unmounted. See the [writer and privilege inventory](RAG_ARCHITECTURE.md#coordinated-release-writers-4h2a).

## Finalization acceptance boundaries

The internal finalizer requires a trusted primary session factory, authenticated identity, revisioned approved query and a fictional dataset. A commit acknowledgement failure suppresses evidence even if restricted reconciliation finds a committed receipt. Direct SQL, bulk maintenance, restores, account deletion, permission-definition edits, confirmed-owner rebinding and arbitrary trusted callbacks still require enforceable database privileges and a release-disabled maintenance procedure. SQL generation seals bind the complete vector bytes. See the [artifact integrity contract](RAG_DATA_PIPELINE.md#sqlite-artifact-integrity-and-retention). Require trusted immutable artifact storage, coordinated manifest changes and genuine PostgreSQL concurrency validation before considering activation. See the [release protocol](RAG_RETRIEVAL.md#internal-transactional-finalization-4h2b).

Category privacy changes acquire both release-domain locks in ID order and then the category lock. A changed flag pair, its verification record and both epoch increments commit or roll back together. Runtime decisions read the live category flags. Import verification compares the original payload against the checksummed input and detects operational values that disagree with the last coordinated write or original pair. It cannot establish who wrote a value, detect a change subsequently restored, or defend against a principal that can alter the verification records and policy together. Direct SQL and restores remain unsupported until privileges and maintenance controls are validated on PostgreSQL.

The [Milestone 6 design](DATABASE_SECURITY.md) inventories current writers and proposes SQL function, credential and maintenance boundaries. The current shared engine and Python callback listeners do not provide those database privileges. Actual PostgreSQL grant inspection, denial tests and recovery rehearsals are pending.

For the Milestone 13 test endpoint, the authentication dependency supplies the actor and middleware generates the correlation identifier. Current database permissions, confirmed owner linkage, live category flags, grievance snapshots and review state gate retrieval and are checked again under the finalizer locks. SQL versions, approvals, attestation revisions, generation seals and acknowledged audit/receipt commitment gate advisory delivery. The integration trusts application code and the primary database credentials. PostgreSQL privilege isolation, concurrent revocation, failure recovery and external runtime isolation require independent validation. Production activation remains blocked.

## Prototype source validation

The strict HackFusion import validates and persists the same local byte snapshots. Blocking findings stop before database writes. Reports expose aggregate counts and fixed codes only. Contact and webhook fields, annotations and source narratives remain inert. Historical privacy is checked against the original source category. Current SQL policy and trusted approval revisions independently govern any future evidence release. Review-required automation markers confer no disposition or routing authority. See the [source contract](DATASET_SETUP.md#hackfusion-synthetic-v1) and [historical review procedure](RAG_DATA_PIPELINE.md#historical-evidence-review-after-semantic-validation).

## Reviewer authority gap

The staff recommendation path authenticates and checks current authorization for the requested grievance. Historical revision writers accept a trusted database session and revision inputs. They check the expected domain epoch, SQL relationships, relevant privacy, and revision/digest binding. Document publication also checks a complete trusted manifest and import provenance in the official domain. Withdrawal identifies an active revision in the requested domain. These checks establish which record can change. They do not establish who may change it.

Approval, attestation and revocation currently have no authenticated reviewer argument, active-account check, review permission, reviewer department mandate or transactional reviewer decision audit. A staff recommendation receipt identifies a release decision and cannot substitute for reviewer provenance. An unauthorized-reviewer denial cannot be demonstrated through a supported authenticated entry point. The fictional tests simulate trusted decisions only.

**Design requiring owner approval.** Add separate scoped capabilities for document approval, resolution attestation and withdrawal. Bind an authenticated operator to the current database account, domain and department under the coordinated locks. Apply separation of duties for resolution verification and record operator, reason, time, source checksum, scope, exact revision/digest, dataset/policy versions and decision atomically with the write. Fail closed on missing authority or audit failure. Permit urgent authorized withdrawal after a case becomes restricted. Review schema, privilege and migration implications before implementation. Require genuine PostgreSQL tests for direct-write denial, concurrent privilege revocation, rollback and retained receipts. See the [database privilege design](DATABASE_SECURITY.md).

## Authenticated historical decisions

The internal ReviewService verifies the server-configured access token, then owns a fresh primary transaction. It locks the selected release domain exclusively, checks the expected epoch, locks the actor version and rechecks active account, current department RBAC and an explicit actor/department/domain mandate. The four operations are approve (including replace), attest, revoke and withdraw. Each needs its own mandate. Provisioning is a restricted administrative operation and advances the actor and domain versions. There are no default grants, global reviewer permissions, reviewer HTTP routes or audit-reader endpoints.

The signed-in approver and attester must differ on the same revision. Both must select the exact source checksum, document revision and sanitized digest. Attestation additionally requires a digest referencing a separately held corroboration packet. Its existence, adequacy and custody require human verification. Approval also requires the original source flags and live category policy to permit review. Withdrawal remains available to a scoped operator after privacy tightens. A replacement retires the old revision and its attestations.

The locked revision writer, epoch increment and decision insert share a transaction. Each committed decision stores the actor, scoped identifiers, immutable revision/digest, operation, fixed success reason, timestamp, correlation and source checksum. Denials create no authority. No reviewer-supplied prose, packet content or credentials enter the decision row. Trigger-protected source witnesses and decisions reject updates/deletes; PostgreSQL DDL also rejects truncation. Database owners, administrators and restores remain trusted. The earlier 12D reviewer-gap findings describe the baseline before this change.

Role loss, mandate withdrawal or account deactivation prevents new decisions. Historical reviews retain their original actor and provenance. On compromise, fence release, remove mandates and sessions, enumerate the actor's decisions under restricted investigation, explicitly retire affected attestations or revisions, and reconcile generations before any separately approved resumption. Keep original receipts. Persistent production credential isolation and real concurrent revocation still need verification.

## Duplicate assessments

The unmounted duplicate router uses current authentication, scoped authorization on both grievances, category privacy and independent grievance review flags. Acceptance requires a separate department mandate, current projections, version checks and atomic audit. Operational staff roles receive no implicit review mandates. Approval to process historical RAG data does not authorize duplicate processing. Deployment must supply controlled projection and mandate writers and exercise database enforcement before activation. See [Phase 5](PHASE5_DUPLICATES.md).

## Phase 6 SLA intelligence

Individual SLA access rechecks the live grievance, current department authorization, confirmed ownership provenance and current privacy eligibility. Review and adjustment require additional scoped mandates. Persisted decisions reference transactional, allowlisted audits. Experimental HTTP responses carry `Cache-Control: no-store`. New routes have no production mount. See [SLA controls and remaining gates](PHASE6_SLA.md).

## Phase 7 workflow integration

A checkpoint carries references and safe codes only. The isolated runtime rechecks SQL ownership, scope and policy, consumes versioned actor-bound interrupts and permits only named human commands. Unknown commitment stops replay. [Phase 7 boundaries](PHASE7_WORKFLOWS.md)

## Phase 8 citizen portal

The portal keeps the bearer and private query cache in memory, clears them on logout or expiry, validates typed responses and omits raw error bodies. The API enforces ownership and confirms the preview version. [Portal security and release gates](PHASE8_CITIZEN_PORTAL.md)

## Phase 9 case management

A named initial-review permission binds an actor, one grievance and one destination. Sensitive and identity-hiding checks are independent. SQLite case writes reserve the writer lock before reading grants, commit decisions with audit and advance release epochs. Administrators have no implicit case visibility. [Case security boundaries](PHASE9_OFFICER_PORTAL.md)

## Phase 11 offline verification

The [Phase 11 control assessment](SECURITY_ASSESSMENT.md) identifies tested authorization, audit and provider boundaries, along with remaining deployment and PostgreSQL checks.

## Anonymous Submission & Identity Protection

Anonymous web grievances use `AnonymousSubmission` with HMAC-SHA256 hashed tracking credentials isolated under `anonymous-vault` (`services/api/app/services/privacy_protection.py`), while WhatsApp and Gmail confidential requests disclose channel identifier exposure before proceeding.
