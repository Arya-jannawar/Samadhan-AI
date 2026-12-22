# Security Design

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

Phase 2C provides deny-by-default permission guards, using active-user state, current role assignments and current database grants constrained by an explicit role-permission matrix. Scoped staff access requires a matching existing department; global permissions do not imply grievance access. Ownership checks require a server-loaded owner ID. Authorization events contain allowlisted event/reason codes and validated correlation IDs, not identity, token or complaint content; they are not immutable audit events. Future resource loaders and endpoints must enforce server-side ownership and department lookup; no grievance business routes exist yet.

## Phase 2D privacy and audit boundary

Category policy is loaded from the database. The nine combinations of sensitive/identity-hiding flags deny external access and require review unless both are explicitly false. Missing categories or malformed flags fail closed. Even when eligible and authorized, the boundary rejects every caller-provided payload field and sends only fixed server-generated category-policy metadata to an injected callback. No unstructured complaint text, names, contact details, exact locations, raw ORM data, nested metadata, images or audio are forwarded. This is not comprehensive anonymization; future free-text or media processing needs separate design and review. The current category lookup does not prove a grievance was correctly classified or routed.

Audience projection emits only allowlisted status values, with authorized citizen/staff context required by trusted callers. It never includes identity or precise location; even a system administrator cannot bypass this projection. Human review is required for sensitive, identity-hiding and unknown policies. Automatic rejection, legal-liability determination, identity disclosure and autonomous resolution are prohibited by current policy primitives, but real workflow enforcement has not been integrated.

The audit append service validates actor identifiers and fixed action, outcome, reason and target types; it does not accept arbitrary payloads or prompt text. For durable audit it accepts only canonical UUID correlation IDs or no ID, to avoid storing arbitrary client-supplied strings; the existing HTTP middleware accepts a broader format, so future integration must handle a non-UUID request ID before calling this boundary. `AI_SYSTEM`, model IDs and confidence remain disabled until a genuine trusted AI integration exists. Service-level append-only does not prevent direct database mutation. Use the caller-owned transaction for successful protected mutations and audit together; let failures abort it. For a denied decision, first roll back the failed business transaction, then use a new transaction to persist the denial. The provider boundary requires a fresh session, commits its authorization/privacy decisions before any callback, and never swallows audit failures. A successful decision records permission to attempt processing, not provider completion. Permission or category policy could change between that commit and the callback; the present boundary only sends fixed metadata, and future real-data integrations require an explicit concurrency strategy. Durable audit access and immutable storage are not implemented.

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
