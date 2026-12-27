# Shared RAG contracts

The internal interfaces are defined in `services/api/app/rag/contracts.py`. Models are strict, immutable and reject unrecognized fields. Validation checks structure; trusted services must establish approval, authorization and provenance independently. Do not serialize validation inputs or raw exceptions to logs or API responses.

| Interface | Purpose |
| --- | --- |
| `HistoricalGrievanceId`, `ApprovedMetadata` | Opaque SQL historical UUID and allowlisted UUIDs for category and historical assignment. Use the internal UUID instead of the imported external ID or citizen identifiers. |
| `SourceProvenance`, `ApprovedHistoricalDocument` | Source kind and dataset version, approval document revision and policy version, plus a bounded approved projection for local embedding. |
| `EmbeddingModel`, `EmbeddingProvider` | Local batch embedding, with versioned identity and declared dimensions. Preserve order and return one finite, nonzero vector per input. |
| `IndexSpec`, `IndexedDocument` | Immutable compatibility descriptor and a text-free index entry. Match index, contract, model, dimension, dataset and policy versions. |
| `MetadataFilter`, `RetrievalQuery`, `VectorQuery` | Server-derived department required, category optional. Application query binds a grievance UUID and approved local text. Adapter query carries only the vector and filters. Top-k is 1–50 and defaults to 5 at the application boundary. |
| `VectorHit`, `RetrievedEvidence` | Index returns candidates with metadata, provenance and cosine similarity. Evidence includes historical UUID, approved metadata, source provenance and index version after SQL verification. Similarity stays internal to vector selection. |
| `RetrievalResult`, `RecommendationResult` | Explicit success, no evidence or insufficient evidence, and unavailable states. A recommendation carries allowlisted suggestion and summary codes, supporting IDs, limitations, deterministic provenance and mandatory human review. |
| `RAGError`, `IndexHealth` | Stable safe error codes and readiness state. No transport messages, raw content or storage paths. |

`VectorIndexAdapter.create(spec)` creates a local index or confirms an identical existing index. It rejects incompatible descriptors. `upsert(spec, documents)` replaces entries by history UUID, validates the whole batch and never exposes partial writes to retrieval. An adapter without transactional multirow writes must stage a generation and publish only after completion. `search(spec, query)` enforces both filters when supplied, verifies dimensions and uses finite cosine similarity sorted descending with UUID tie breaks. An empty compatible index returns no hits. `health()` reports whether the configured index is usable and returns its actual descriptor when ready. Incompatible models, storage failures and invalid adapter responses must surface as safe unavailable outcomes. A ready index is not proof of successful import or eligible evidence.

Recommendations may invite staff to review validated precedents. Where resolution actions are absent or unverified, report insufficient evidence rather than inferring an action or outcome. Recommendations cannot change a grievance, execute an action or determine legal liability. The fixture adapter is in-memory, single-index and fictional-only. Run `python -m pytest services/api/tests/test_rag_contracts.py` to exercise it.

## Sealed local integration

The shared `contracts.py` is unchanged. The local path supplements it with:

| Interface | Purpose |
| --- | --- |
| `ApprovalAuthority.current()`, `ApprovalSnapshot`, `DocumentApproval` | One trusted server-owned manifest for indexing and retrieval. Complete roster, approval status, versioned SQL bindings and exact sanitized digest. |
| `E5Embedder.embed_query()`, `embed_passages()` | Same immutable model, dimensions and vector validation, with explicit E5 text prefixes for each use. |
| `LocalVectorStore.publish()`, `current()`, `search_published()` | Publish a complete snapshot, compare the expected current generation, and bind search outputs to the actual searched generation. |
| `GenerationSearch`, `SealedHit` | Actual generation identity and compatibility descriptor, bounded candidates and per-hit sanitized digest. The adapter receives vectors and metadata only. |
| `ApprovedQueryProjection`, `IntegratedRecommendations` | Local reviewed query projection binding grievance UUID and version, policy version, approved text digest and status. Recheck SQL, authority, resolution field and generation before advisory release. |

The live integration uses these sealed extensions. The v1 in-memory API remains useful for fictional tests. See [the data pipeline](RAG_DATA_PIPELINE.md) and [release behavior](RAG_RETRIEVAL.md).

SQLite implements the sealed `GenerationStorage` interface. A private marker describes the UUID, count, model, dimensions and source versions before storage builds the snapshot. The database stores that same descriptor once, and search checks it against the generation directory and marker. Publication still requires the publisher's final revalidation and atomic pointer replacement. Use `LocalVectorStore(root)` for SQLite/NumPy or inject `SQLiteGenerationStorage("stdlib")` for the independent reference path. Both return sealed hits with the approved digest and document revision. No approval field is inferred from a legacy upsert.

## Internal release provenance

`ReleaseCandidate` and `SelectedEvidence` are frozen, strict internal types. An advisory candidate requires 1–50 distinct ordered historical IDs, document revisions and attestation revisions. Document and projection digests are lowercase SHA-256 hex. Selected hits must belong to the actual searched generation and match the persisted domain, versions, digest and attestation. An absent authority yields unavailable; an available authority with no approved projection, history or resolution cannot substantiate an advisory. No candidate is manufactured from legacy evidence. Candidate validation is neither a permission check nor a public API.

The receipt service accepts a new allowlisted audit input. It validates the advisory candidate before writing, appends the associated audit event itself, then flushes the derived receipt and evidence in the same caller-owned transaction. It cannot attach a new receipt to an earlier event. Foreign keys bind the same-domain generation, projection and evidence revisions. A unique (decision, position) with positions 1–50 bounds evidence rows; a composite foreign key allows children only on advisory receipts. Denied receipts contain only decision, audit association, internal actor and outcome. Cross-row audit classification, exact ordered evidence, nonempty advisory evidence and current revision checks are enforced by the receipt service inside its caller's transaction. Direct SQL must be restricted. Revision immutability and coordinated writer participation remain operational requirements for 4H.2.

The fictional HTTP integration accepts only RecommendationRequest and returns RecommendationResult for business outcomes. The ordered supporting IDs in an advisory correspond to committed receipt evidence. The server generates one decision UUID per request and retains it across bounded internal retries. Human review is mandatory. See the [HTTP contract](API_CONTRACTS.md#historical-recommendations-fictional-integration-app-only).

## Reviewer intent and traceability

ReviewIntent contains the operation, expected domain epoch, historical UUID, exact document revision/digest, source checksum and, for withdrawal, attestation UUID. Attesting requires a corroboration-packet digest. The server provides the domain/specification, trusted manifest location, authentication settings, primary session factory and correlation UUID. The actor is derived from verified credentials. A decision response is the affected revision UUID after commit. The manifest remains a controlled projection source. A manifest entry by itself cannot authorize an imported document.

Source witnesses and append-only decision records are introduced at 0d74c4a21f88. Existing receipts, generations and approvals are retained. Earlier records without authenticated provenance remain ineligible for official release.
