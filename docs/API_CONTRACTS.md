# API contracts

## Implemented endpoints

| Method and route | Purpose | Responses |
| --- | --- | --- |
| `GET /api/v1/health/live` | Process liveness | `200 {"status":"ok"}` |
| `GET /api/v1/health/ready` | Execute `SELECT 1` against the configured database | `200 {"status":"ready"}` or `503 {"detail":"database unavailable"}` |

Both endpoints are unauthenticated. No authentication or authorization implementation exists. FastAPI provides OpenAPI at `/openapi.json` and interactive documentation at `/docs`.

All HTTP responses pass through correlation middleware. `X-Correlation-ID` values of 1–64 ASCII letters, digits, dots, underscores or hyphens are preserved; invalid or absent values are replaced with a UUID. The response header contains the effective value.

Handled domain errors use JSON fields `type`, `title`, `status`, `detail`, and `correlation_id`. Unexpected errors return a generic `500` JSON body with `type`, `title`, `status` and `correlation_id`. Readiness failure uses FastAPI's `detail` format, and other framework errors can use FastAPI's default format. Error responses are not yet universally standardized.

## Planned contracts — not implemented

Draft capture/analysis/confirmation, tracking, feedback, disputes, officer queues, review decisions, status changes, duplicate decisions, and admin department/category/SLA/audit routes remain proposed. Authentication, row-level scope, idempotency keys, pagination and policy enforcement must be implemented before those routes are exposed. See [architecture](ARCHITECTURE.md) and [agent workflows](AGENT_WORKFLOWS.md).
