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

Use separate fictional and official namespaces. Official use requires an approved import, trusted approval and query projections, verified local model artifacts, validated local vector storage, restricted storage, and outbound denial. PostgreSQL runtime and release concurrency remain pending. See [data pipeline and dependency proposal](RAG_DATA_PIPELINE.md), [shared contracts](RAG_CONTRACTS.md) and [retrieval safety](RAG_RETRIEVAL.md).

SQLite is the preferred local vector backend. The sealed indexer supplies complete approved rows to the existing generation publisher. Its default storage uses SQLite and NumPy. Chroma remains available by explicit adapter injection. Neither backend activates the HTTP route. The generation pointer governs local publication; a future PostgreSQL release transaction must still serialize the final authorization, approval version checks and audit commit.

## Release boundary (4H.1)

Search and recommendation generation remain internal. A release candidate captures the decision UUID, actor and grievance versions, domain epoch, projection revision/digest, actual generation UUID and ordered attested rows. The receipt service validates those values in a caller-owned transaction. It returns no business result and takes no PostgreSQL locks. Official requests to the unmounted recommendation handler remain unavailable until the finalizer exists. SQLite's immutable generation protects vector storage only.

### Writers to coordinate in 4H.2

| Writer | Existing boundary and required coordination |
| --- | --- |
| Account creation, deactivation and deletion | Registration creates the user, citizen assignment and initial actor version in one transaction. Provisioning, deactivation, deletion and restoration must participate in the release lock protocol. Keep historical receipt actor IDs after account deletion. |
| Department membership, roles and permissions | Registration assigns the citizen role. Identity/policy migrations seed roles, permissions and mappings. Subsequent assignment or scope changes must advance actor versions; role definitions and shared permission changes must lock and advance all affected domains. Cover inserts even when no grant existed. |
| Draft confirmation, ownership and registration | Draft/clarification services use version-checked mutations. Confirmation binds the draft and creates the grievance, assignment and snapshots atomically. Registration currently locks the category before the draft update. Align lock order before enabling release. A later change to a confirmed draft relationship or grievance owner, category, department or review flags must invalidate existing candidates. Unconfirmed draft edits need no global epoch bump. |
| Category privacy, departments and historical data | The importer owns a transaction covering all datasets. Actual changes to policy, roster, history relationships or import provenance must lock the domain first and advance its epoch. A verified no-op import need not advance it. Administrative corrections and deletes use the same protocol. |
| Projections, approvals and attestations | Current projection callbacks and the local historical manifest have no coordinated PostgreSQL writer. Publish new immutable revisions through one transaction, revoking prior approvals and advancing the epoch. Never overwrite a revision's digest or attest a different document. |
| Generations | The indexer stages files and the local publisher replaces its filesystem pointer under a process lock. For production, stage immutable artifacts first, then switch the database domain's active generation and epoch atomically. A local pointer alone cannot authorize disclosure. |
| Administrative SQL, maintenance, restore and mutation callbacks | Trusted protected-mutation callbacks run inside a caller-controlled workflow. Require all write paths, including bulk operations, restore and seed changes, to acquire the same parent locks or disable release during maintenance. |

Finalization requires a fresh PostgreSQL transaction after search. Lock domains, actor version rows, grievance and confirmed draft, projections, category policies, then historical approvals and attestations; sort IDs within each class and include both domains on reassignment. Re-read active account, grants, assignment, privacy, attestations and published generation under the locks. Commit audit and restricted receipt before disclosure. Test both orderings against each writer with independent PostgreSQL connections. SQLite fixture tests do not establish this guarantee.
