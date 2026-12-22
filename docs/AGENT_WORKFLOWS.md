# Agent Workflows and Safety Gates

## Governing rule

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
