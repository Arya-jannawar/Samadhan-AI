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
