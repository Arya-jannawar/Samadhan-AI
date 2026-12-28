# Phase 11 security assessment

**Scope.** Local FastAPI, SQLite, fake transports and two browser portals, with fictional identities and existing regression fixtures. The trust boundary is an authenticated server with current SQL authority. Browser flags and UUID knowledge confer no authority. File-system ownership, privileged operators and approved dependency provenance are explicit assumptions. This is a control assessment for the prototype.

| Threat or failure | Implemented control and local evidence | Residual boundary |
|---|---|---|
| Authentication, expired tokens, cross-citizen reads | Opt-in bearer authentication, current SQL identity and ownership. test_auth_api, test_jwt_security, test_authorization, test_draft_api and registration regressions. | Key lifecycle, TLS termination and deployed policy remain operational decisions. |
| Cross-department visibility, revoked mandates, independent sensitivity/identity hiding | Case visibility checks current department, ownership linkage, snapshot flags and current policy. test_casework includes revocation during trace selection, transfer and sensitive/hidden grants. | SQLite evidence; independent PostgreSQL transaction schedules pending. |
| Prompt injection, malformed model responses, unsupported data | Reviewed exact input projection, strict output structure, bounded HTTP response, allowlisted missing fields/IDs, deterministic review. test_phase10_boundaries, test_voice_actions and test_workflow exercise rejection using fictional transports. | Live model behavior and wider field projections unmeasured. |
| Unauthorized proposals, stale approvals, replay, duplicate execution | Scope, version, request ownership, approval ticket and current policy checked at mutation. test_workflow, test_voice_actions, test_duplicates, test_sla. | No durable multi-worker ticket fence has been accepted. |
| Audit rollback and uncertain commits | Business mutation, durable decision and audit share a SQL transaction. Re-read the retained request before any retry. test_casework and test_phase10_boundaries; lost diagnostic trace does not change graph outcome. | Disk recovery, backup and independent-writer evidence pending. |
| Destination control and signatures | Existing fixed in-process destination, canonical signed fields, retained attempts and completed-event replay checks. test_voice_actions and test_phase10_boundaries. | No real webhook, telephony or dispatch conformance claim. |
| Audio type, consent, resource limits | Bound bytes, header, PCM format, duration, consent, ownership/version and exact reviewed fixture. Test harness also requires the nominated audio digest before scoring. | No accepted citizen microphone upload or external fixture roster. |
| Browser rendering and CORS | Existing officer text-rendering and logout tests; isolated same-origin proxies. Reconciliation tests confirm an untrusted-origin preflight receives no access-control-allow-origin on the standard API. | Coverage is limited to the tested application composition. |
| Secrets, telemetry and provider errors | Allowlisted event schema and local OTLP projection. text_case emits codes/counts and suppresses arbitrary error strings and response prose. CI has read-only contents access; no credentials needed for tests. | No blanket certification of source history, machine logs or dependency stack. External export disabled. |
| Request sizes and resource exhaustion | App-specific input bounds, 32 KiB provider response limit, 128 registry entries, 900s expiry, 100 returned trace entries, bounded decision and retry budgets. Existing capacity and limit tests and bounded performance fixtures. | Whole-HTTP-body limits before framework parsing and real ingress rate limits need deployment controls. |
| Dependencies | pip check, locked frontend audits, dependency metadata review. Current pinned checkpoint candidates had zero advisories reported by their PyPI version endpoints at inspection. | pip check verifies compatibility metadata. Advisory absence for a package version does not establish transitive security. E5 wheel lock disposition remains open. |

## Accessibility and localization review

Both portals provide a skip link, visible focus style and reduced-motion rules. Edge navigated the skip link with keyboard focus, advanced with Tab, verified the target exists, checked a visible outline and emulated reduced motion. The existing case journey covered three queue widths, registration, confirmation, mandatory voice consent and typed fallback. Citizen tests exercise voice controls and multilingual labels. The officer skip link now follows the selected language. Trace controls expose a label, invalid UUID state, live status and alert. Unicode text is rendered as text. Some technical event codes, general officer errors and administration labels remain English. Native-speaker and assistive-technology sessions are pending. No independent dialog focus-trap or every-state visual contrast audit was performed.

Static palette samples from the primary page styles are recorded in [the performance report](PERFORMANCE_REPORT.md). They cover only those foreground/background pairs. Real-device audio and pronunciation need separate consent. No WCAG certification is claimed.

## PostgreSQL acceptance preparation

No service was provisioned. Use the [existing privilege and recovery plan](DATABASE_SECURITY.md) and the guarded postgres_lab.py and postgres_review_cases.py entry points only after a disposable target, approved identity set, resource ceiling, backup target and retention window exist. In order:

1. Verify isolated target/nonce and separate migration, reviewer, application and finalizer identities. Run bootstrap and migrations with the migration role. Compare schema and grants, deny runtime DDL and direct protected writes.
2. Use independent connections for privilege and contention lanes. Exercise both commit orders for routing versus transfer, revocation versus finalization, and decision versus audit. Assert one authority and one version advance.
3. Run connection-loss and release rollback cases. Resolve ambiguous writes by retained receipt ID. Confirm historical references survive revocation and that no externally visible advisory precedes audit.
4. Back up the disposable SQL and sealed artifacts, restore into a second isolated target, verify checksums, roles, receipts and recovery ordering. Capture aggregate timing, SQLSTATEs and sanitized results. Destroy only owner-designated disposable targets after approval.

Phase 5/6 case retention, Phase 9/10 casework and outbox, and Phase 11 case trace scope/revocation have SQLite execution evidence only. The checklist prepares a future acceptance run; it grants no database authority.

## Functional judging candidate

Receipt fulfillment rechecks current owner, source privacy, duplicate status and policy at confirmation. Direct and guided confirmations share the same transaction. The UI capability grants no authority. Replay, policy change, atomicity and dispute tests cover system-issued resolutions. Officer inference is local, restricted by department and independent privacy flags, and cannot act on grievances. [Implementation and reproduction](JUDGING_FUNCTIONAL.md)
