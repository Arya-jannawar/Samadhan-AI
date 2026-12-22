# Security Design

## Controls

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
