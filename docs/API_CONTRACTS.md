# API contracts

## Implemented endpoints

| Method and route | Purpose | Responses |
| --- | --- | --- |
| `GET /api/v1/health/live` | Process liveness | `200 {"status":"ok"}` |
| `GET /api/v1/health/ready` | Execute `SELECT 1` against the configured database | `200 {"status":"ready"}` or `503 {"detail":"database unavailable"}` |

Both health endpoints are unauthenticated. FastAPI provides OpenAPI at `/openapi.json` and interactive documentation at `/docs`. Authentication endpoints are available when explicitly enabled and configured; reusable authorization guards exist but no grievance business endpoint uses them yet.

| Method and route | Purpose | Responses |
| --- | --- | --- |
| `POST /api/v1/auth/register` | Create account with global citizen role | `201` safe user `{id,email,display_name}`; `409` registration failure; `422` invalid request; `503` disabled or missing role |
| `POST /api/v1/auth/login` | Verify credentials and issue access token | `200 {access_token,token_type:"bearer",expires_in:900}` by default; `401` generic failure |
| `GET /api/v1/auth/me` | Resolve current enabled user from Bearer access token | `200` safe user; `401` invalid credentials |

Bearer failures include `WWW-Authenticate: Bearer`. Registration returning 409 for duplicates has an account-enumeration trade-off; rate limiting and a production registration policy remain needed. Extra privilege-related request fields are rejected. Validation errors omit submitted values.

All HTTP responses pass through correlation middleware. `X-Correlation-ID` values of 1–64 ASCII letters, digits, dots, underscores or hyphens are preserved; invalid or absent values are replaced with a UUID. The response header contains the effective value.

Handled domain errors use JSON fields `type`, `title`, `status`, `detail`, and `correlation_id`. Unexpected errors return a generic `500` JSON body with `type`, `title`, `status` and `correlation_id`. Readiness failure uses FastAPI's `detail` format, and other framework errors can use FastAPI's default format. Error responses are not yet universally standardized.

## Planned contracts — not implemented

Draft capture/analysis/confirmation, tracking, feedback, disputes, officer queues, review decisions, status changes, duplicate decisions, and admin department/category/SLA/audit routes remain proposed. Appropriate authorization guards, row-level scope, idempotency keys, pagination and policy enforcement must be integrated before those routes are exposed. See [architecture](ARCHITECTURE.md) and [agent workflows](AGENT_WORKFLOWS.md).

Future protected endpoints must derive ownership and department scope through a server-side resource loader and apply the appropriate guard. Missing or invalid authentication is 401; an authenticated user denied by a guard receives 403. Resource loaders should use a consistent 404 policy for nonexistent or protected resources where revealing existence would be sensitive. No debug authorization routes are exposed.

Phase 2D introduces no new HTTP routes. Its privacy boundary and audit append API are internal Python services; audit access endpoints remain planned and must require `audit.read` with appropriate redaction.
