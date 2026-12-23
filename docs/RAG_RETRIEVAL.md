# Track A historical retrieval and recommendations

The staff route is implemented for coordinated integration. The shared application does not mount it. Its default dependency supplies no backend. The only executable integration fixture uses the existing in-memory index with fictional records in an isolated database.

## Staff API

`POST /api/v1/grievances/{grievance_id}/recommendations` accepts a UUID path and JSON such as `{"top_k": 5}`. Default top-k is 5 and the contract permits 1–50. A deployment can set a lower maximum. The caller cannot supply complaint text, department, owner, category, model, dataset or policy overrides. Mount under the existing grievance middleware so success, validation failures and errors use `Cache-Control: no-store`.

The route uses the existing bearer authentication dependency. In a fresh transaction it loads a confirmed draft with a consistent persisted grievance owner and verified category and department assignment. Current `grievance.read_department` governs access. Citizens and unscoped admins receive the same 404 as missing, unrouted, legacy or privacy-blocked cases. Current category policy and all live sensitivity, identity-hiding and review flags must permit this narrow local workflow. Unknown values deny access. Auth and validation failures use the existing safe handlers.

A successful response is an advisory review suggestion with verified historical IDs or an `insufficient_evidence` result. Both require human review. An unavailable result uses HTTP 503 and a safe reason code. The route commits an existing `authorization.check` audit entry before releasing a result. A denied lookup uses an unresolved target. Audit failure suppresses the result. The route has no public historical search and does not change grievance lifecycle state.

## Evidence validation and team handoff

1. Derive category and department from the persisted case. The local label resolver accepts only its category UUID and returns a reviewed label. The embedding adapter receives the label without complaint text, source payload, location or identifiers. No external grievance-data processing is enabled.
2. Match the expected index, model, dimensions, dataset, dataset version and policy version. Check the embedding batch, vector dimensions and finite nonzero components. Validate complete adapter response shapes, canonical IDs, finite cosine scores, rank order, duplicates and top-k before using any candidate. A malformed response yields an unavailable result. A well-shaped candidate outside the allowed category, department or generation is discarded.
3. Re-read the live authorization and privacy scope after search. Select historical UUID and SQL relationship IDs, then check their scope and current category privacy. Consult the trusted approval source for the current shared `SourceProvenance` record before returning evidence. An absent or stale approval excludes the candidate. Similarity remains internal and never substantiates an action or outcome.
4. Default to insufficient evidence until a reviewed resolution verifier can attest to the supporting documents. An advisory result invites staff to review the verified precedents and carries no historical resolution narrative or executable action.

Avani's adapter implements the published `VectorIndexAdapter` and `EmbeddingProvider` contracts. Use normalized cosine similarity with the specified tie break and enforce both filters. Publish complete generations atomically and preserve the last good generation on build failure. Approval lookup in Track A is a callable taking the active SQL session and historical UUID and returning the current shared `SourceProvenance` or no match. This is a consumer boundary only. The teams still need to agree on manifest storage, revocation, revision generation and consistency guarantees. The existing importer does not establish approvals or validate authentic resolution fields.

A future recommendation provider would accept verified evidence projections and return a proposed allowlisted suggestion with supporting IDs. The caller would revalidate the IDs against its verified evidence, enforce human review, and convert unavailable or invalid results to a safe status. Provider configuration and any expanded input projection require separate review. Today the suggestion is deterministic, and the category label query only supplies category-level context.

Production wiring must use the official dataset kind and a reviewed local embedder and index, with offline configuration and no hosted processing. Fictional usage requires explicit test opt-in in the service and the HTTP route never sets it. No dependencies, migrations, shared contracts or main router registration change in this track.

## Integration acceptance

- Mount the route with existing authentication, privacy, no-store and safe-error handling. Inject a trusted local label and approval source, a reviewed offline adapter and an expected index descriptor through configuration.
- Coordinate any dedicated retrieval audit terminology. The existing authorization entry records the access decision. Richer provenance audit logging needs an allowlisted policy and must exclude evidence content and vectors.
- Demonstrate canonical UUID decoding, correct score conversion and depth limits, current policy and approval revocation, atomic publication, safe retry and rollback behavior, and filesystem protections for index artifacts.
- Restrict offline dependency and model configuration before enabling the route. Validate authentic data semantics and PostgreSQL concurrency in disposable environments. Under future deployment isolation, align query scope, SQL approvals, category flags and index generation with a reviewed consistency strategy. Rechecks in this slice do not eliminate concurrent change windows.
- Run `python -m pytest services/api/tests/test_rag_contracts.py services/api/tests/test_rag_retrieval.py services/api/tests/test_rag_recommendations.py` and the complete regression suite. Fixture checks establish behavior without measuring authentic retrieval quality.
