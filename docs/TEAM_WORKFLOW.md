# Phase 4 team workflow

The owner reviews and manually commits the shared Phase 4A foundation on `samadhan-rebuild`. Both developers start from the same published SHA after review.

| Developer | Owner-managed feature branch | Owned paths under `services/api/app/` |
| --- | --- | --- |
| Arya | `feature/phase4-rag-arya` | `rag/retrieval.py`, `rag/recommendations.py`, `rag/safety.py`, `api/v1/rag.py`, `schemas/rag.py`, and retrieval and recommendation tests. |
| Avani | `feature/phase4-vector-avani` | `rag/preprocessing.py`, `rag/embeddings.py`, `rag/vector_store.py`, `rag/indexer.py`, and data preparation and indexing tests. |

Coordinate edits to `rag/contracts.py`, configuration, dependencies, migrations, `main.py`, shared documentation and `TASKS.md`. Review interface changes together before either branch depends on them. Track compatibility with the index descriptor and run the shared contract tests against each adapter. Arya can develop against the fictional adapter after the shared baseline is available. Avani can verify indexing independently with isolated fictional records. Reserve router wiring, configuration, audit taxonomy, the approval manifest decision and dependency pins for coordinated integration. Humans manage all Git writes.
