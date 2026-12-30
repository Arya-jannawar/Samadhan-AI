# Observability and agent traceability

HackFusion requires judges to follow the **agentic pipeline** (intake → RAG → policy → decision → action) with a **live or exportable trace**.

## What ships in this repository

| Layer | Mechanism | PII / text |
|-------|-----------|------------|
| Workflow graph | LangGraph runtime with bounded in-memory events | No complaint text in events; allowlisted nodes/tools/outcomes only |
| Officer case timeline | `GET /casework/departments/{dep}/cases/{gid}/trace` | Requires `audit.read`; correlation UUID filter |
| Audit trail | SQL `audit_events` with correlation IDs | Authorization-focused; not a full CoT log |
| Officer UI | **Agent cockpit** + **Decision support** + **Local case timeline** (`VITE_PHASE11_LAB`) | Displays policy gate, advisory, SLA, RAG IDs |

Production `app.main` does **not** mount workflow or casework routers. Traces are exercised through the **officer lab** factory (`officer_lab:create_officer_lab`).

## Enabling the timeline in the lab

1. `VITE_PHASE11_LAB=true` on the officer portal.
2. Grant audit read to the fictional officer:  
   `fictional_authority.py --enable-fictional-auditor`
3. Open a routed case → **Local case timeline** → paste workflow **correlation** from workflow monitor or API responses.

Events expire after **900 seconds** or API restart (ephemeral registry).

## Langfuse / LangSmith (submission link)

An opt-in adapter lives at [`services/api/app/observability/langfuse_sink.py`](../services/api/app/observability/langfuse_sink.py). When `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `LANGFUSE_HOST` are set, workflow node spans are sent on each LangGraph event (node, outcome, handoff only — no complaint text).

For submission:

1. Create a Langfuse project with **fictional data only** and note retention.
2. Add the three env vars to your untracked `.env` (see [`.env.example`](../.env.example)).
3. Place the **public dashboard URL** (or latest trace from `public_trace_url()` after a demo run) in the root `README.md`.

Until that adapter is approved, use the **in-app timeline** plus saved screenshots in `docs/phase11/agent-trace.png` as engineering evidence.

## AI_SYSTEM audit shape

Authorization and advisory actions append audit rows with actor type `SYSTEM`, model identifier, optional tone score, correlation UUID, and outcome codes. This satisfies the spirit of the problem statement’s AI actor logging; extend with explicit `reasoning` fields only after privacy review.