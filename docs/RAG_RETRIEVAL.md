# Historical retrieval and recommendations

## Staff API

The unmounted `POST /api/v1/grievances/{grievance_id}/recommendations` accepts a grievance UUID and optional `top_k` from 1-50, default 5. Request schema excludes department, owner, policy and dataset overrides, as well as query text. The default service dependency supplies no backend. Future mounting must include grievance middleware and no-store response handling.

The route starts with existing bearer authentication. It loads the confirmed draft and persisted owner, assignment, category and privacy in a fresh transaction. Staff need current `grievance.read_department` in the authoritative department. Missing, legacy, unrouted, review-required or privacy-blocked cases and current authorization denials use the existing 404 boundary. Unknown privacy fails closed.

## Sealed retrieval path

1. A trusted server resolver receives only the live grievance UUID. Its reviewed projection binds grievance UUID and version, policy version, exact sanitized text digest and approval status. Exclude raw complaint text and identifiers when authoring the projection. An absent, revoked or stale projection yields insufficient evidence. The integrated path has no category-label fallback.
2. Use the local E5 query embedding boundary and filter by current department and category. Bind candidates to the actual searched generation, expected model, dataset and policy. Validate result shape, duplicates, similarity, top-k, ordering, metadata and generation before use.
3. Recheck current staff scope, current SQL historical relationships and privacy. Match each candidate to the current trusted approval, document revision, dataset and policy versions, and sanitized content digest. A reviewed resolution field must be part of that same approval. Revalidate selected evidence and the active generation before returning. A proximity score does not attest to resolution.
4. Return a deterministic advisory review suggestion and verified source IDs, insufficient evidence, or safe unavailability. Human review is mandatory. The route never changes grievance state. The older category-label/retrieval fixture path can operate only with explicit fictional test opt-in. Official retrieval uses the sealed path and a verified local model.

## Audit and concurrency before activation

The route commits the existing `authorization.check` audit event before release. An audit append or commit failure suppresses the result. Denied requests use an unresolved target. The companion `rag.recommendation` event uses the outcome and reason pairs defined in [security controls](SECURITY.md#historical-recommendation-audit). Omit complaint text, embeddings, credentials and historical evidence content.

Use immutable generations and repeat authoritative reads near release. This reduces stale results but does not serialize reassignment, role revocation, privacy changes, manifest changes and audit commit. Before production activation, review a common authority epoch and a shared release/write protocol. For PostgreSQL, evaluate canonical lock order on live grievance assignment, relevant grants and policy rows with the writers, plus a consistent approval/generation epoch check through the audit-before-release transaction. Test concurrent release and revocation under the selected isolation model. Local manifest and vector publication also require administrator-controlled directories and coordinated updates.

Run `python -m pytest services/api/tests/test_rag_contracts.py services/api/tests/test_rag_pipeline.py services/api/tests/test_rag_retrieval.py services/api/tests/test_rag_recommendations.py` and the full suite. Activate the route only after approved configuration, authentic projections, real offline model and selected backend validation, and isolation review.

SQLite filters by the current department and optional category before exact cosine ranking. A read-only connection belongs to one immutable generation. The active generation, selected approvals, query projection and current SQL scope are rechecked by the sealed integration. Switching scorers does not authorize evidence or make the file pointer part of the PostgreSQL audit transaction.

## Recommendation outcome audit

The unmounted route records both the authorization check and a distinct recommendation outcome in the same transaction. Official sealed HTTP release is gated until 4H.2. The existing injected fictional test path can exercise advisory response and commit-failure behavior; it supplies no authoritative revisioned advisory receipt. Direct internal evaluation remains available. Non-advisory HTTP decisions record a restricted receipt. No candidate or receipt fields extend the public response. Denial retains the uniform 404 and unresolved audit target.

Audit append, flush or commit errors suppress the result. An acknowledgement error after a successful commit can leave a durable event despite the caller receiving an error. Never blindly retry an advisory. The production finalizer must allocate one decision ID before its transaction and retain it across commit reconciliation. Use a fresh independent primary connection to look up that decision and verify its audit, actor, request and evidence binding. A match proves a decision committed, not delivery or current permission. Do not replay evidence without fresh authorization. If commit status remains ambiguous, return unavailable and reconcile out of band. A failed transaction cannot durably record its own failure.
