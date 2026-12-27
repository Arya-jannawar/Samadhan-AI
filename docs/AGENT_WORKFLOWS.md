# Agent Workflows and Safety Gates

The intake node checks current policy and projects only reviewed fixture codes. Unsupported input interrupts for review. Classification proposals lack calibrated confidence and cannot authorize registration. Staff decisions run outside replayable graph nodes. See the [Phase 10 guide](PHASE10_VOICE_AND_ACTIONS.md).

## Isolated Phase 7 runtime

The [implemented topology, checkpoint boundary and approval contracts](PHASE7_WORKFLOWS.md) describe the current experimental runtime. The sections below record earlier phase designs.

## Governing rule

Phase 2D provides internal privacy and audit primitives only; no LangGraph agents or real provider integrations exist. Future intake must resolve category policy from persisted authoritative data before external processing; routing, resolution and closure must recheck current authorization and privacy in their own transaction, require human review for restricted or unknown cases, and never automatically reject or determine legal liability. AI output is advisory. Ownership, department and permissions can change between a prior check and an action, so action services must revalidate at execution time and use appropriate transactional locking/isolation.

Before Phase 3 can process real grievance data, each persisted resource must bind the owner, department assignment, authoritative category, current state, version, privacy flags and human-review status. Client IDs and authorization booleans are not proof. A reviewed execution contract must re-read or lock authoritative state, check resource version and policy version, revalidate permission immediately before execution, and handle changes after checks. PostgreSQL row locks or optimistic versioning and SQLite's serialized-writer behavior have different limits; neither SQLite tests nor an extra check prove race freedom across external calls.

LangGraph coordinates recommendations and handoffs. Only service-layer commands, after deterministic authorization and policy checks, may create or change application records. Agent outputs are structured proposals, never commands.

## Intake graph

`capture -> language normalisation -> privacy/safety gate -> extraction -> missing-information check -> classification -> retrieval -> duplicate check -> review summary -> citizen confirmation gate`.

The privacy gate branches first. If sensitive or identity-hiding policy applies, external LLM use is blocked unless a later approved policy permits a minimised path; the case is sent to Human Review. Low confidence, conflicting categories, unsafe audio, unsupported language, provider failure and incomplete mandatory fields also branch to human review or a citizen clarification request. The graph records only status, confidence, safe reason and tool result.

## Agent responsibilities

| Agent | Input/output | Cannot do |
| --- | --- | --- |
| Intake | draft -> structured proposed fields | register or reject a grievance |
| Classification | proposed category/department + confidence | override category policy |
| Privacy and Safety Gate | deterministic policy outcome | delegate its decision to an LLM |
| RAG | approved query -> historical evidence references | access real submissions without authorization |
| Duplicate Detection | candidate relation + score | merge, delete or hide grievances |
| SLA Intelligence | deadline risk recommendation | change a status or escalate externally by itself |
| Action | authorized command request -> controlled tool result | bypass RBAC, policy or audit |
| Human Review | assigned task and officer decision | be auto-completed by model output |

## Controlled action protocol

An agent proposes a typed action. The action service validates actor identity, role, department scope, current state, category flags and idempotency; it then executes one allowlisted repository/integration operation inside a transaction and emits an audit event. Denials are returned as safe policy reasons and logged. No agent has database credentials beyond the API's service account.

## Phase 3A resource contract

Drafts and grievances now persist the fields required for future integration. A draft's proposed category is not authoritative. Before any future operation, load persisted owner, assignment, category, status, version, snapshots and review state, recheck current permissions and current category flags, and reject incomplete or conflicting data. A snapshot cannot relax current policy. A version column alone does not prevent races; use a version predicate and an appropriate database transaction. Real grievance-data providers remain disabled.

## Implemented local intake

Local extraction structures the verbatim citizen complaint and explicitly supplied broad location fields and leaves semantic fields unknown. Exact category-name matching is a provisional candidate, never verified classification. Three optional language-specific questions can be answered or marked unknown; this is deterministic code, not an AI agent. Citizen confirmation and human review are separate. No external service receives grievance data.

Relevant draft edits supersede affected clarification answers in the same audited, version-checked transaction. A locality or taluka change affects that question; a complaint text change affects onset. Unrelated active answers remain available. A cleared field can be asked again, and the changed draft requires a new version-bound preview before confirmation.

## Phase 11 offline verification

Authorized lab officers can inspect recorded node transitions, handoffs, interruptions and outcomes by correlation ID. [Dashboard setup and evidence](PHASE11_ASSURANCE.md#officer-agent-trace-dashboard)
