# Phase 7 isolated LangGraph workflows

The experimental application composes one `WorkflowRuntime(Tools(...))` per process, overrides the workflow router's runtime dependency and mounts it only in its isolated FastAPI instance. The normal app has no graph routes. A citizen starts with an existing draft. Staff start a separate run against a registered grievance using their own authenticated identity. Registration does not transfer citizen credentials or create a staff session.

## Executed topology

```mermaid
flowchart LR
    Start --> Privacy
    Privacy --> Intake
    Intake --> Classification
    Intake --> Human
    Classification --> Human
    Privacy --> Human
    Privacy --> RAG
    RAG --> Duplicate
    Duplicate --> SLA
    Duplicate --> Human
    SLA --> Human
    Human --> Privacy
    Human --> SLA
    Privacy --> Finish
    SLA --> Finish
    Human --> Finish
```

Each processing node can also finish with a safe failure. Intake and classification allow a single shared timeout retry after rechecking SQL. Each invocation has a recursion limit of 20. A run can consume seven non-cancellation human decisions before terminating on the next request. The classifier uses the authoritative classified draft. A provider proposal must agree with its category and department and supply finite confidence of at least 0.8. This provisional threshold has no measured predictive accuracy. Proposed, missing and restricted classifications require human review. A recheck only reads current SQL. The workflow cannot approve its own classification.

| Node | Service boundary and recorded information |
|---|---|
| Privacy | Current citizen ownership and permissions, or existing staff scope. For drafts check reviewed classification, category privacy, identity hiding and independent human-review flag. |
| Intake | Existing local extraction and clarification-question service. Only missing-field codes reach an optional offline provider. |
| Classification | Local SQL authority, optional structured fictional proposal. No real model is configured. |
| Historical | Existing transactional finalizer with authorization audit and a run-bound decision ID. Only the advisory status and successful receipt reference enter the checkpoint. Historical text and supporting records stay outside it. |
| Duplicate | Existing scoped detector can record an audited candidate pair. One current candidate is eligible for human review. The graph never accepts it automatically. |
| SLA | Existing scoped evaluator records its own audited assessment and eligible proposal. A human decision rechecks the mandate and snapshot. |
| Human | Genuine LangGraph interrupt. Clarification, confirmation, sensitive or uncertain classification, duplicate and escalation review each bind a distinct pending decision. |
| Finish | Registered, advisory, cancelled, denied, conflict, unavailable, reconciliation required or exhausted budget. |

## State, permissions and replay

Version 1 state uses opaque UUIDs, language and status codes, current resource version, gate, optional question or proposal identifiers and version, receipt reference, classification identifiers, and bounded counters. Citizen text, clarification answers, preview tokens, credentials, evidence content and reasoning stay outside the graph. The web surface returns a bounded status projection. Consult the existing owner-only preview route for the exact version and token before confirmation.

The server registry binds each thread to one authenticated actor and resource. Every status, events or resume request rechecks access. A resume must match the server-issued interrupt ticket, revision, allowed decision and current resource context. A process-local lock serializes competing requests. Business mutations use the original transactional services, with current ownership, department permissions, review mandates and audit. A model cannot select a mutation. The only public graph operations are start, status, events and resume. Status transition, reassignment, dispatch and arbitrary tool invocation have no binding.

The incoming human payload exists only during the service call. The graph receives an allowlisted decision code. It resumes the interrupted node from its beginning, so business mutations are deliberately outside the replayable interrupt node. Unacknowledged mutation or checkpoint failure ends in reconciliation without automatically repeating an action. The database and checkpointer do not share an atomic commit. Use existing registration, proposal and audit records to reconcile. A new run must not be used as an automatic retry.

## Persistence and observability

LangGraph's in-memory saver uses an explicit empty application-class deserialization allowlist. Checkpoints belong to the isolated process. Runs have a 15-minute lifetime, cleanup on next access and a cap of 128 entries. Restart loses pending interrupts. SQL remains authoritative for grievances, audits, recommendations, duplicate reviews and SLA decisions. No workflow migrations, durable recovery, cross-process leases or default operational grants were introduced.

Local structured events carry run and correlation IDs, node, UTC start/finish, handoff, allowlisted tool, safe error/outcome and retry count. They are available under the same resource authorization as status. LangSmith tracing is disabled for graph invocations and no external sink is configured. A future trace adapter must receive only this allowlisted event representation under a separately approved policy.

## Dependency and runtime gates

LangGraph 1.3.6 requires Python 3.11 or newer. The reviewed Windows resolution added 24 packages (4,280,141 compressed wheel bytes) and kept installed backend packages fixed, including FastAPI 0.168.5, Pydantic 2.14.4 and SQLAlchemy 2.1.10. LangChain Core 1.9.7 supplies the protocol implementation. Checkpoint 4.4.2 supplies the in-memory saver. Prebuilt, SDK and LangSmith are upstream dependencies even though the application uses no hosted agent, provider or tracing service. The reviewed versions exceed the fixes for checkpoint and LangChain deserialization issues. PyPI reported no active advisories for the exact 24 releases during review. [LangGraph metadata](https://pypi.org/project/langgraph/1.3.6/), [checkpoint advisory](https://github.com/langchain-ai/langgraph/security/advisories/GHSA-g48c-2wqr-h844), [core advisory](https://github.com/langchain-ai/langchain/security/advisories/GHSA-pjwx-r37v-7724)

CI selects the workflow extra and constrains the graph dependency delta. CI still resolves the existing backend dependency ranges and platform-specific wheels. These constraints are not a complete cross-platform lock. The core package can be used without the optional graph extra. LangGraph's durable SQLite saver requires a separate package and dependencies including aiosqlite and sqlite-vec. Its installation, security review and runtime acceptance remain pending. A durable design must bind actor/run ownership, atomically consume unique tickets with compare-and-set versions, reconcile acknowledged business commits against receipts, redact and expire checkpoint history, and test restart and competing workers before activation.

## Frontend handoff and external acceptance

An isolated client starts with kind and resource ID, displays the safe status and pending gate, and submits the matching ticket and version. Clarification and confirmation need explicit citizen input. Staff decisions use their own authenticated sessions and existing department mandates. A conflict requires a fresh authorized read. A reconciliation outcome requires human investigation. No frontend or external notification is included.

Production requires database privileges and concurrency tests, durable ownership and checkpoint recovery, operational human classification/review authority, real-provider controls and approved data policies, deployment hardening, privacy review and owner approval. Earlier historical evidence, multilingual retrieval, duplicate and SLA operational acceptance gates still apply.

## Local validation

On the repository Python 3.11.9 environment, the real graph integration module passed all 16 cases in 62.94 seconds. The complete regression suite collected 481 cases and finished with 478 passed, three skipped and zero failures in 833.79 seconds. Windows could not create the symlink for the symlink-rejection case. The NumPy filtered search and cross-batch parity cases require the optional accelerator. There were 68 SQLAlchemy deprecation warnings for the existing Result.tuples() call. Ruff, pip check, whitespace checks and the disposable SQLite upgrade and schema check passed. The sole Alembic head was 24c6a19be803. Production OpenAPI omitted all 19 experimental route operations.

The 210-file candidate fingerprint before and after the full suite was 178354ad8a9f9831968695f39e49433df81bc5a5b11e377195148a5afb1720bb. This results entry was added afterward. The installed dependency delta accounted for 15,859,528 bytes in package RECORD entries. A separate Windows dry run for durable checkpointing selected langgraph-checkpoint-sqlite 3.2.0, aiosqlite 0.22.1 and sqlite-vec 0.1.9 (352,111 compressed bytes). Those packages remain outside the approved installation. Hosted CI, durable restart, multi-worker coordination and production activation remain pending.
