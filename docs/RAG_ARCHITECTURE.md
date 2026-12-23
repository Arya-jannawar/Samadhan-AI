# Historical RAG architecture

Phase 4A defines internal contracts and a fictional adapter. The production retrieval, indexing and recommendations paths are planned.

```mermaid
flowchart LR
    S[Verified historical import] --> P[Local preprocessing and privacy approval]
    P --> E[Local embeddings]
    E --> I[Versioned local Chroma index]
    Q[Authenticated staff grievance request] --> A[Load SQL assignment and authorize]
    A --> M[Build approved local query]
    M --> I
    I --> V[Recheck SQL scope, privacy and provenance]
    V --> R[Deterministic advisory recommendation or insufficient evidence]
    R --> H[Staff human review]
```

The provisional import contract requires historical grievance, category and department external IDs. SQL stores an internal historical UUID, mapped category and department foreign keys, and raw source columns in `source_payload`. The historical department can differ from the category's default. The source guide and authentic files are unavailable in the workspace. Complaint text, dates, locations, resolution actions and outcomes are unverified and ineligible for any processing until an explicit field allowlist is reviewed. The contract also requires a trusted per-document approval revision and dataset and policy versions. The existing importer does not generate those approval records. Agree on a locally maintained authoritative manifest or schema before enabling production indexing.

Preprocessing checks current category flags and source provenance and rejects unknown, restricted or unverified material. False/false category flags are necessary but insufficient. Index approval also requires a vetted projection and a policy version. Remove personal identifiers and exact addresses before producing approved text, keep raw payloads in SQL, and send only IDs and allowlisted provenance to index metadata. Treat the vectors, index and approval manifest as sensitive storage. The index adapter receives no text. Raw source payloads, embeddings and unrestricted metadata cannot appear in API responses, audit events or logs. Real grievance data stays local, with no hosted embedding, generation, telemetry or vector service.

A future request uses the existing authenticated active-user dependency and current `grievance.read_department` permission. Derive scope from persisted grievance assignment, reject legacy or unrouted staff requests, and apply current category and snapshot rules and human-review constraints. Only approved local query text may be embedded. Index filters constrain candidate search. Before releasing evidence, reload corresponding SQL rows, recheck actual department and category, current category privacy flags and the current approval manifest revision. Discard missing, restricted, malformed, stale or unverifiable hits. A vector hit or similarity score grants no access and cannot establish relevance, a historical action or a resolution outcome. Audit using the existing safe audit boundary before release. Any dedicated audit taxonomy and router registration require coordinated integration.

Design inputs are Python, existing Pydantic and SQLAlchemy, and isolated pytest tests. Production Chroma and a local embedding runtime/model require a coordinated dependency change and a review of versions, licenses, offline operation, reproducibility and storage controls. Pin the local model revision and dimensions, disable outbound telemetry and runtime downloads, and rebuild into a new index version when compatibility inputs change. Keep the feature disabled until the approval source, authentic field projection, adapter and security checks are ready. PostgreSQL execution remains pending.
