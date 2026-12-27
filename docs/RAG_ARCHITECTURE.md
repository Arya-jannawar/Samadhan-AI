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

Search and recommendation generation remain internal. A release candidate captures the decision UUID, actor and grievance versions, domain epoch, projection revision/digest, actual generation UUID and ordered attested rows. The receipt service validates those values in a caller-owned transaction. It returns no business result and takes no PostgreSQL locks. Official HTTP release remains disabled pending deployment validation. SQLite's immutable generation protects vector storage only.

### Coordinated release writers (4H.2A)

Trusted SQL writers use one operation per caller-owned root transaction. Enter with no pending writes or prior row locks. Propagate any exception out of the transaction so the business update, version advances and associated audit all roll back together. Helpers flush but never commit. Existing registration, protected mutation and import entry points still own their transactions. These services confer no administrative permission.

| Writer | Coordination and invalidation |
| --- | --- |
| Account registration | Take shared locks on both domains before reading the citizen role. The new user, initial assignment and stable actor version 1 become visible together. Password rehash does not change authorization. |
| Account status and scoped assignments | Lock both domains shared, then the actor version for update. Increment it once for a changed status or grant. Identical operations preserve the version. Hard deletion, identity restore and role or permission definition editing require release-disabled maintenance. |
| Role-permission mapping | Lock both domains exclusively, lock every affected actor version in primary-key order, require the existing role policy allowlist on grants, and advance both epochs and each affected actor exactly once. |
| Citizen confirmation and registration | Acquire both domains, actor, and draft before category policy. The locked draft protects the initially absent grievance. Preserve version-checked confirmation, privacy snapshots, status event and audit. First registration advances both epochs. Replay and ordinary editable draft or clarification changes leave epochs alone. |
| Grievance and privacy changes | Shared SQL resources can affect both datasets. Reassignment locks both domains, grievance, confirmed draft and category. It preserves ownership and lifecycle status, retains restrictive or unknown snapshots, requires human review and increments the grievance version and both epochs. Category policy changes advance both epochs. Confirmed owner transfers, rebinding, independent lifecycle edits and clearing review or privacy restrictions have no supported writer. |
| Dataset import | Lock both domains before reading import history. The same transaction inserts the complete roster and advances both epochs. A verified identical rerun returns before invalidation. Source correction or deletion requires release-disabled maintenance. Import creates no approvals. |
| Query, historical and resolution approvals | Lock the target domain and require its expected epoch. Query publication checks the current confirmed grievance, version and privacy. Historical publication checks the trusted complete manifest, SQL roster, dataset provenance and current category policy. Explicit resolution attestation requires a verified resolution field and the exact active document revision and digest. Replacement retires prior revisions in place; document revocation retires its active attestation. Preserve IDs, digests and receipt children. Each successful publication or withdrawal advances one epoch. |
| Generation replacement | Stage immutable files via the existing indexer before entering the SQL writer. The SQLite boundary checks marker and embedded descriptor, exact ID/scope/revision/digest roster, trusted manifest and SQL approvals. Require expected epoch, previous active ID and unused new ID. Archive the previous SQL slot, insert the new descriptor and advance one epoch in a transaction. Both domain status and old files are preserved. Other storage formats require their own verified artifact inventory before activation. |
| Maintenance and protected callbacks | The trusted callback framework controls commit and audit, but cannot inspect arbitrary DML. Direct ORM writes, SQL, bulk operations, restores, migration seeds, manifest-file replacement and external administrative tools can bypass these services. Restrict credentials and filesystem access. |

Acquire all affected release domain rows first, ordered by immutable primary key. Actor versions follow, then grievances and confirmed drafts (grievance first if both exist), projections, categories, historical approvals and attestations. Within a table, acquire all needed rows in one ordered query. Domain locks protect missing projection, grant-policy, approval and generation slots; the actor lock protects absent individual grants. Acquire the strongest required mode at entry. SQLAlchemy `with_for_update(read=True)` emits PostgreSQL `FOR SHARE`; the default emits `FOR UPDATE`. Shared readers may coexist, while a conflicting writer waits until transaction end. Plain reads do not acquire these row locks. No embedding or search runs under them. The existing version triggers reject non-increasing UPDATEs; the application performs the increments. SQLite omits these row locks and supplies functional validation only. [PostgreSQL row locking](https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS)

Before production, separate maintenance and runtime database identities, remove unrestricted table DML from untrusted clients and restrict manifest, artifact and backup writes to reviewed principals. For unsupported changes: disable release at every entry point, drain in-flight decisions and writers, perform approved maintenance, verify retained provenance and rebuild or invalidate all affected versions and generations before any separately approved restart. Application checks alone cannot enforce this procedure.

4H.2B implements projection-to-search binding, authorization rechecks and transactional audit/receipt finalization in the fictional workflow. PostgreSQL lock behavior and ambiguous commit recovery still require genuine runtime validation. Exercise both transaction orderings of every writer versus finalization on independent PostgreSQL connections, including lock timeout, deadlock, rollback, absent children and concurrent cross-domain changes. Domain enablement, router mounting and production evidence release remain prohibited.

## Internal release transaction (4H.2B)

Candidate preparation and finalization use separate sessions. The fictional finalizer acquires shared locks in the coordinated writer order, repeats staff authorization and privacy checks, and persists the restricted decision before returning supporting IDs. The HTTP path stays disconnected. See the [finalization protocol and 4H.2C test plan](RAG_RETRIEVAL.md#internal-transactional-finalization-4h2b).

The proposed deployment gives generation publication and receipt finalization separate credentials. Candidate preparation can read approved projections; only a locked finalization operation can append a decision. Maintenance must drain outstanding responses and fence the primary before repairs or restore. PostgreSQL enforcement and fault testing remain pending. See the [database privilege and maintenance design](DATABASE_SECURITY.md).

## Milestone 13 internal HTTP integration

The test-only HTTP composition now runs the 4H.2B primary-session finalizer. Authorization and receipt persistence share its final transaction. The audit-only HTTP advisory path has been removed. Authentication and finalization use separate sessions; SQL remains on the trusted primary. The production router remains unmounted.

## Historical import and fictional release isolation

A complete import binds its source checksum and roster in SQL. A fictional approval snapshot is rejected when import metadata exists. Official snapshots require matching completed import metadata and are excluded by the current recommendation finalizer. Separate rehearsals therefore cover strict import and simulated release. The positive release fixture supplies a simulated enabled fictional domain in a disposable database. It exercises the release transaction without establishing a supported activation procedure. See the [review procedure](RAG_DATA_PIPELINE.md#owner-procedure-for-a-future-authorized-historical-review) and [reviewer authorization gap](SECURITY.md#reviewer-authority-gap).

## Continuous witnessed historical workflow

The earlier 12D isolation finding applies to unmarked legacy imports. The continuous fictional rehearsal now begins with a strict, explicitly fixture-bound import. It uses real application reviewer authentication and authorization, distinct fictional reviewers, immutable source witnesses, revision-bound human-simulated decisions, an index built from reviewed fields, a sealed SQLite generation, SQL registration, scoped preparation and acknowledged transactional receipts. Withdrawing an attestation suppresses subsequent advice while earlier ordered evidence remains readable. The only ready-domain transition in this rehearsal is isolated test setup. No official domain was activated.

An organizer-backed composition has additional byte-inventory and genuine-model checks. It will require actual controlled review and an independently authorized deployment. The data guide and challenge call for historical context, privacy-preserving review and officer oversight. Policy-document retrieval and any later grievance automation require their own approved inputs and scope.
