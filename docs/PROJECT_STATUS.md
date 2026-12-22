# Project status

Phase 1 is approved for engineering progression with authentic dataset validation pending. Historically, at the start of Phase 1F, `samadhan-rebuild` was at `d2afe3358d761d2e3b823c50e7be9aba64c899ea`, three commits ahead of the local `origin/samadhan-rebuild` tracking reference (`bc461e6`), with no local changes. This is a local tracking comparison, not a fresh remote query. The earlier commits `a24d6eb` and `bc461e6` are already included in that tracking reference. After a documentation commit, use `git status -sb` and `git log --oneline --decorate` for the current state.

## Evidence

- Foundation and remediation: `a076013`, `a24d6eb`, `bc461e6`.
- SQLite migration revision `439d4e1f51a7`: `1839398`.
- Fictional dataset importer tests: `ada27c6`.
- Health, policy and security QA: `d2afe33`; three consecutive full runs each reported 35 passed with one TestClient warning.
- Phase 1F documentation prepared: isolated virtual-environment install, SQLite migration, health endpoints, 35 tests and Ruff passed; independent review remains pending. The default system temp drive was full during the first install attempt; an isolated D: temp directory was used successfully.

## Remaining work

The official CSVs and original guide are unavailable, so exact source semantics and authentic 20/30/800 ingestion are unverified. PostgreSQL execution is untested. An earlier intermittent Alembic subprocess failure was not reproduced and remains unexplained. Starlette TestClient reports an HTTPX deprecation warning. Authentication is available only when explicitly enabled; authorization guards are not yet integrated into grievance business routes. End-to-end privacy enforcement, immutable audit, agents, RAG, frontend and external integrations do not exist yet.

Authentic dataset validation and PostgreSQL execution remain pending.

## Deferred review findings

Readiness checks connectivity and migration heads. API error bodies are safer but not fully unified. Structured logging intentionally omits raw messages and needs a safe, useful event vocabulary. Official CSV schema is provisional; PostgreSQL execution is unverified. No GitHub Actions CI pipeline is configured. These remain open engineering and operational concerns, not completed features.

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
