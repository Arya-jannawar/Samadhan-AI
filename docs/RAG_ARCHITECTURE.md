# Historical RAG architecture

The shared contracts describe versioned historical provenance and advisory results. The local pipeline implements a trusted manifest, offline CPU embedding boundary, complete vector generations and sealed retrieval. The staff recommendation route remains unmounted.

```mermaid
flowchart LR
    I[Verified SQL import] --> P[Trusted historical approval and SQL privacy]
    P --> E[Local E5 passage embedding]
    E --> V[Immutable vector generation]
    C[Authenticated staff request] --> S[Current SQL scope]
    S --> Q[Approved complaint projection]
    Q --> M[Local E5 query embedding]
    M --> V
    V --> R[Revalidate SQL policy, approvals and generation]
    R --> A[Commit audit]
    A --> H[Advisory result for human review]
```

SQL stores the internal historical UUID, foreign keys and source payload. The imported assignment can differ from the category's default department. The external CSV identifiers and unrestricted payload stay in SQL. Evidence and index metadata use opaque UUIDs and allowlisted provenance. The manifest checks a complete roster and binds the dataset and policy versions, approved fields and exact sanitized digest to each historical record. Current SQL sensitivity and identity-hiding flags must both explicitly permit processing. Index candidates are untrusted until revalidated.

The live query projection is server-owned and binds the current grievance and version to sanitized approved text. An absent or stale projection yields insufficient evidence. Index-generation binding and per-evidence revalidation prevent release of candidates that no longer match their approval at the time of those checks. The response is deterministic, requires human review, and carries no raw source payload, embeddings, resolution narrative or executable action.

Use separate fictional and official namespaces. Official use requires an approved import, trusted approval and query projections, verified local model artifacts, real Chroma validation, restricted storage, and outbound denial. PostgreSQL runtime and release concurrency remain pending. See [data pipeline and dependency proposal](RAG_DATA_PIPELINE.md), [shared contracts](RAG_CONTRACTS.md) and [retrieval safety](RAG_RETRIEVAL.md).
