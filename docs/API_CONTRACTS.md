# API contracts

## Local product judging candidate

A complete OpenAPI comparison against the source at `b3b0076a7055e1d92d6deba56fced5eb477326cd` found identical production documents (17 paths, 19 operations). The explicit Windows lab has 59 paths and 62 operations. Five operations are new. Existing lab operation specifications compared equal. Some lab responses are dynamic dictionaries; the browser rehearsal verifies their runtime fields separately.

| Lab operation (under /api/v1) | Authority and outcome |
|---|---|
| GET /casework/mine/drafts/{gid}/proposal-labels | Authenticated draft reader. Returns current version, directory labels and a provisional catalog suggestion or abstention. |
| POST /casework/mine/{gid}/routing-draft/{destination} | Authenticated owner, current eligible case and destination, approved C028 source. Prepares an explicit confirmation draft. |
| POST /voice/local-dictation | Authenticated creator, explicit consent and optionally version-bound authorized draft. Bounded WAV stream; Windows local recognizer or a safe error. |
| GET /casework/cases/{gid}/reviewed-groups | Authorized scoped case reader; each returned roster passes current privacy, member/version and relationship checks. |
| GET /casework/departments/{dep}/cases/{gid}/automation-audit | Requires audit permission and visible departmental case. Returns up to 20 allowlisted audit records with an organizer-format actor, source actor and optional model/score. |

The owner tracking view exposes eligible routing destinations. Department choices display catalog names. A human transfer can now fulfill the separate version-bound C028 complaint. No new SQL migration or production router registration was required. [Judging instructions](PRODUCT_READINESS.md).


The local lab exposes authenticated /voice and /automation operations. After uncertain writes read the scoped request receipt or case history. Never retry a mutation on a timeout alone. See the [Phase 10 guide](PHASE10_VOICE_AND_ACTIONS.md).

## Implemented endpoints

| Method and route | Purpose | Responses |
| --- | --- | --- |
| `GET /api/v1/health/live` | Process liveness | `200 {"status":"ok"}` |
| `GET /api/v1/health/ready` | Check connectivity and database Alembic revision against application migration heads | `200 {"status":"ready"}` or `503 {"detail":"service unavailable","correlation_id":"..."}` |

Both health endpoints are unauthenticated. FastAPI provides OpenAPI at `/openapi.json` and interactive documentation at `/docs`. Authentication endpoints are available when explicitly enabled and configured; citizen draft and tracking endpoints enforce current database permissions and server-loaded ownership.

| Method and route | Purpose | Responses |
| --- | --- | --- |
| `POST /api/v1/auth/register` | Create account with global citizen role | `201` safe user `{id,email,display_name}`; `409` registration failure; `422` invalid request; `503` disabled or missing role |
| `POST /api/v1/auth/login` | Verify credentials and issue access token | `200 {access_token,token_type:"bearer",expires_in:900}` by default; `401` generic failure |
| `GET /api/v1/auth/me` | Resolve current enabled user from Bearer access token | `200` safe user; `401` invalid credentials |

Bearer failures include `WWW-Authenticate: Bearer`. Registration returning 409 for duplicates has an account-enumeration trade-off; rate limiting and a production registration policy remain needed. Extra privilege-related request fields are rejected. Validation errors omit submitted values.

All HTTP requests receive a new server-generated canonical UUID. Incoming `X-Correlation-ID` values are ignored, including valid UUIDs. The response header contains the server ID, which is also used in request-local logs and audit events. This changes the earlier client-supplied-ID contract.

Handled domain errors use JSON fields `type`, `title`, `status`, `detail`, and `correlation_id`. Unexpected errors return a generic `500` JSON body with `type`, `title`, `status` and `correlation_id`. Framework HTTP errors include safe `detail` and `correlation_id` fields. Validation errors now return a generic `detail: "Invalid request"` and correlation ID, rather than echoing user-controlled field names or values. Error shapes are not yet fully unified.

## Planned contracts — not implemented

Feedback, disputes, officer queues, review decisions, general status changes, and admin department/category/SLA/audit routes remain proposed. Appropriate authorization guards, row-level scope, idempotency keys, pagination and policy enforcement must be integrated before those routes are exposed. See [architecture](ARCHITECTURE.md) and [agent workflows](AGENT_WORKFLOWS.md).

Future protected endpoints must derive ownership and department scope through a server-side resource loader and apply the appropriate guard. Missing or invalid authentication is 401; an authenticated user denied by a guard receives 403. Resource loaders should use a consistent 404 policy for nonexistent or protected resources where revealing existence would be sensitive. No debug authorization routes are exposed.

Phase 2D introduces no new HTTP routes. Its privacy boundary and audit append API are internal Python services; audit access endpoints remain planned and must require `audit.read` with appropriate redaction.

Phase 3A adds no HTTP routes. Tracking references identify records and are not bearer credentials. Future routes must authenticate, load authoritative records by server-side lookup, check ownership or department permission, and fail closed for incomplete records; browser owner, category, department and authorization assertions are untrusted.

## Phase 3 citizen API

All routes below require a bearer access token and current database authorization. Responses use `Cache-Control: no-store` and `Pragma: no-cache`. IDs in paths are UUIDs. Invalid request bodies return a generic 422 without echoing submitted text. Missing or foreign resources are 404; stale state/version is 409. `limit` defaults to 20, ranges from 1 to 100; `offset` defaults to 0 and is bounded at 10000. Results are sorted by creation time and UUID.

| Method and path | Behavior |
| --- | --- |
| `POST /api/v1/grievance-drafts` | Create an owned draft. |
| `GET /api/v1/grievance-drafts` | List owned drafts, bounded pagination. |
| `GET /api/v1/grievance-drafts/{id}` | Get an owned draft. |
| `PATCH /api/v1/grievance-drafts/{id}` | Edit supplied fields with `expected_version`; stale classifications and affected clarification answers are superseded. |
| `POST /api/v1/grievance-drafts/{id}/abandon` | Abandon an editable draft with `expected_version`. |
| `POST /api/v1/grievance-drafts/{id}/analyze` | Local conservative extraction and advisory candidate matching; increments version. |
| `GET /api/v1/grievance-drafts/{id}/clarifications` | List optional unanswered draft-bound questions. |
| `POST /api/v1/grievance-drafts/{id}/clarifications/{question_id}/answer` | Record answer or explicit unknown with `expected_version`. |
| `GET /api/v1/grievance-drafts/{id}/preview` | Owner-only preview and 15-minute token bound to actor, draft and version. |
| `POST /api/v1/grievance-drafts/{id}/confirm` | Explicit confirmation; atomically creates one review-required grievance. |
| `GET /api/v1/grievances` | List owned confirmed grievances, including unrouted cases. |
| `GET /api/v1/grievances/{id}` | Owner-only grievance detail. |
| `GET /api/v1/grievances/by-reference/{reference}` | Owner-only lookup; reference alone is not authorization. |
| `GET /api/v1/grievances/{id}/history` | Owner-only, bounded status history. |

Fictional example create request: `{"complaint_text":"Fictional water issue","language":"en","locality":"Fictional area"}`. Complaint text is Unicode, nonblank and at most 10,000 characters; location fields are optional and at most 255 characters. Unexpected ownership, classification or privilege fields are rejected. Example edit: `{"expected_version":1,"taluka":"Fictional taluka"}`. Example clarification: `{"expected_version":2,"unknown":true}`. For confirmation use the token returned by preview: `{"expected_version":3,"confirmed":true,"preview_token":"<preview token>"}`. A preview token demonstrates that a preview was issued, not that it was actually read.

Confirmation is idempotent for the same authenticated owner and previewed version: an authorized retry returns the existing grievance, not another initial status event. A later changed version conflicts. A preview expires after 15 minutes for new registrations. An expired, correctly signed preview may identify only an already completed replay after current authentication, ownership and permissions are rechecked; it cannot create a grievance. Concurrent confirmation uses a version predicate and the unique source-draft constraint; the loser rechecks in a fresh transaction. Tracking references are random identifiers, not credentials.

Editing a locality or taluka supersedes its active clarification answer if the value changes or the field is explicitly cleared. Changing complaint text supersedes the onset answer. Superseded answers remain stored as history, but are excluded from current questions and preview. Unrelated answers, including explicit unknowns, remain active. Clearing a field also clears a prior unknown for that field and permits its question to be asked again. Every successful edit increments the version, so a preview token issued before the edit cannot confirm the revised draft.

A fictional abbreviated registration response is `{"id":"00000000-0000-4000-8000-000000000001","reference":"SAM-FICTIONAL","status":"awaiting_human_review","complaint_text":"Fictional water issue","language":"en","human_review_required":true,"version":1}`. Actual responses also include the documented optional location and timestamp fields; the placeholder reference is illustrative, not a generated value.

## Historical recommendations (fictional integration app only)

`POST /api/v1/grievances/{grievance_id}/recommendations` takes a UUID, bearer token and JSON object such as `{"top_k": 2}`. An empty object requests five records. The sole field accepts integers from 1 through 50. The server selects the actor, persisted scope, approved projection, model, dataset, generation, decision UUID and correlation UUID. The production app does not register this route.

| HTTP | Response |
| --- | --- |
| 200 | Advisory with ordered opaque historical IDs, allowlisted suggestion/summary, deterministic provenance, limitations and mandatory human review; or insufficient evidence with empty supporting IDs. |
| 401 / 422 | Missing, invalid or inactive identity / invalid UUID or request. Validation responses omit submitted values. |
| 404 | Uniform resource denial for missing, inaccessible, unconfirmed, restricted or review-required grievances. |
| 503 | Safe unavailable result, including disabled domain, incompatible or corrupt generation, adapter failure or exhausted consistency retries. |
| 500 | Generic error on failed audit/receipt persistence or uncertain commit acknowledgement. No evidence is delivered. |

Responses use `Cache-Control: no-store`, `Pragma: no-cache` and the server-generated `X-Correlation-ID`. No score, text, citizen identifier, decision UUID or private receipt metadata is returned. A new HTTP request is a new decision.

## Internal review integration

Reviewer operations are internal Python services. No route accepts reviewer IDs, manifest paths, model choices, database URLs or activation instructions. The recommendation router can be mounted by the isolated test application using server-owned composition. Its existing authenticated HTTP statuses, uniform resource denial, no-store responses, correlation and mandatory human review also apply to the future official composition. Production leaves the router unmounted.

## Phase 5 duplicate routes (isolated composition only)

All paths are relative to /api/v1. Require an authenticated current staff account. Clients supply neither scope nor actor identity. Successful responses use Cache-Control: no-store.

| Method and route | Input | Result |
| --- | --- | --- |
| POST /grievances/{id}/duplicate-candidates | top_k, 1–20 (default 5) | Ranked candidates, insufficient_information, or unavailable (503). Each candidate includes the pair ID, other grievance ID, review version, scoring policy, components and reasons. |
| GET /grievances/{id}/duplicate-candidates | limit 1–20, offset 0–10000 | Current eligible pending proposals in score order. |
| POST /duplicate-pairs/{id}/review | version; decision accept or reject; typed reason | Both explicitly reviewed members, relationship state and new version. |
| POST /duplicate-groups | Three to eight distinct grievance IDs and current versions; reason same_incident | Creates an explicitly reviewed roster after every member pair has been accepted. |
| GET /duplicate-groups/{id} | None | Members of a currently visible accepted pair or explicit larger roster. |
| POST /duplicate-groups/{id}/withdraw | version; reason incorrect_link or new_information | Withdrawn pair or explicit roster. Roster withdrawal preserves independent pair decisions. |

Accept uses same_incident. Reject uses different_incident or insufficient_support. Missing or invalid tokens yield 401. Missing and inaccessible resources share 404. An otherwise authorized reader without review authority receives 403. Stale or conflicting actions return 409; invalid request fields return 422. Adapter, transaction or audit failure cannot create a successful decision.

## Phase 6 SLA intelligence

The isolated v1 router exposes individual SLA reads and explicit assessment refreshes, current alerts, department and reviewed duplicate-group summaries, and escalation proposal and review operations. Its [route table and response semantics](PHASE6_SLA.md) apply only to explicitly composed environments.

## Phase 7 workflow integration

An isolated test app can mount POST /api/v1/workflows, GET /api/v1/workflows/{key}, GET /api/v1/workflows/{key}/events and POST /api/v1/workflows/{key}/resume. Start accepts a draft or grievance reference. Resume requires the current ticket, workflow revision, gate-specific decision and appropriate versioned payload. Cancellation is a resume decision. Status includes the latest controlled action result. Missing authentication yields 401, inaccessible resources yield 404, and stale or replayed decisions yield 409. [Workflow details](PHASE7_WORKFLOWS.md)

## Phase 8 citizen portal

The portal consumes the existing auth, draft, clarification, versioned preview/confirm and owner-scoped tracking routes. Guided sessions call the isolated workflow router with server-issued run and interrupt IDs. [Page-to-API mapping](PHASE8_CITIZEN_PORTAL.md)

## Phase 9 case management

The isolated `/api/v1/casework` family provides current scopes, bounded department queues, case detail, versioned human decisions, citizen resolutions, administrative projections and authorized workflow events. The normal application retains its existing route inventory. [Route and transition reference](PHASE9_OFFICER_PORTAL.md)

## Phase 11 offline verification

The ordinary production OpenAPI inventory contains 17 paths. The trace view consumes only isolated officer casework events under the existing audit and scope checks. [Phase 11 contract verification](PHASE11_ASSURANCE.md#officer-agent-trace-dashboard)

## Functional judging lab

The marked local lab adds an authenticated receipt-draft operation. Officer case detail returns a local inference advisory and history identifies the decision actor. The existing owner-scoped resolutions GET adds a Boolean receipt_available capability. The UI requires an affirmative value. The preparation and confirmation writes independently enforce current eligibility. The frozen production inventory is unchanged. [Implementation and reproduction](JUDGING_FUNCTIONAL.md)

### Local intake and desk projections

The authenticated officer lab adds GET /casework/intake, GET /casework/intake-reviewers, POST /casework/intake/{gid}/delegate, GET and POST /casework/mine/{gid}/referral, GET /casework/department-totals and department-scoped analytics and runs endpoints. The owner resolution projection includes progress, department, elapsed-day catalog target and any established deadline. See [Local grievance desk review](LOCAL_DESK_REVIEW.md) for authorization and evidence.

### Integrated extraction and isolated provider routes

The existing draft extraction response can now return an ISO calendar date in `incident_date` when the citizen explicitly identifies the onset and supplies one valid unambiguous ISO date. Otherwise the field remains null. Consumers that assumed the value was always null should accept a nullable date. The production path/method inventory is unchanged. The structured provider eligibility and suggestion endpoints are mounted only by the isolated officer lab factory.
