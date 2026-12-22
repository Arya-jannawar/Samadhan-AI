# Database Design

## Principles

Use UUID primary keys, UTC timestamps, constrained status enums, foreign keys and Alembic migrations. The database is the authoritative record for operational data; Chroma is a rebuildable retrieval index. PII is minimised, encrypted where required by the deployment, excluded from public views, and never copied into audit payloads unnecessarily.

## Core entities

| Entity | Key relationships | Notes |
| --- | --- | --- |
| `users` | 1:N `user_roles`, `audit_events` | Citizen, officer and administrator identities; no client-supplied role trust |
| `roles`, `permissions`, `user_roles`, `role_permissions` | RBAC join tables | Backend-enforced authorization |
| `departments` | 1:N officers, categories, grievances | Imported/managed department IDs remain stable |
| `category_master` | N:1 department; 1:N grievances | Official `category_id`; owns sensitive and identity-hiding flags |
| `sla_policies` | scoped to category/department | Versioned deterministic due-time rules |
| `grievance_drafts` | optional 1:1 grievance | Pre-confirmation citizen input and extracted fields |
| `grievances` | N:1 citizen/category/department; 1:N status/events | Real confirmed submissions only; immutable public reference |
| `grievance_status_events` | N:1 grievance, optional actor | State transition history and reasons |
| `review_tasks` | N:1 grievance/draft, assigned department/user | Human-review queue and decision |
| `recommendations` | N:1 grievance/draft | AI suggestion, confidence, provider/model and safe explanation; never fact |
| `duplicate_candidates` | two grievance references | Suggested relation, score, officer decision; never auto-merged |
| `feedback`, `disputes` | N:1 grievance | A valid dispute creates a deterministic reopen event |
| `historical_grievances` | N:1 category/department | Separate imported synthetic development history |
| `dataset_import_runs` | 1:N import errors/records | Source checksum, row totals and validation results for idempotency |
| `agent_runs`, `agent_handoffs`, `tool_executions` | linked to draft/grievance | Observability without chain-of-thought |
| `audit_events` | actor/target polymorphic references | Append-only consequential-action trace |
| `notification_deliveries` | N:1 grievance | Explicit delivery attempts and result; no fake success |

## Required relationships and integrity

During official dataset ingestion: `historical_grievances.category_id -> category_master.category_id`, `historical_grievances.department_id -> departments.department_id`, and `category_master.responsible_department_id -> departments.department_id`. The ingestion transaction validates headers, non-null required columns, duplicate official IDs, foreign keys, and expected record counts supplied with the dataset guide. A source checksum and unique source-record key make re-runs idempotent.

`grievances` cannot be inserted from an unconfirmed draft. Category policy is re-evaluated server-side on create and status updates. Sensitive cases require a review task before restricted transitions. Use optimistic versioning on mutable grievance records and append status events rather than overwriting history.

## State model

Draft: `captured -> awaiting_citizen_confirmation -> confirmed | abandoned | needs_human_review`.

Grievance: `registered -> routed | awaiting_human_review -> in_progress -> resolved -> closed`; a valid dispute transitions `resolved|closed -> reopened`. There is no automated rejection or closure transition. Transition permissions are service-layer rules, not UI affordances.
