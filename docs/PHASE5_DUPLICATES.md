# Phase 5 duplicate assessment and review

## Scope and data

The isolated FastAPI router compares live, confirmed grievances. A suggestion is an invitation to review whether two reports describe the same incident. Citizens keep both references, both histories, and their individual resolution and dispute rights. No duplicate operation writes to a grievance, draft, tracking or status-history row. No organizer history, historical approval, or RAG index is a source of duplicate authority.

Only registered, routed, in-progress and reopened records with an authorized department, confirmed owner/draft relationship, unrestricted current category, unrestricted grievance snapshots and an explicitly false grievance human-review flag enter detection. New Phase 3 registrations awaiting human review are excluded. Unknown policy fails closed. Read permission is checked independently on both records. Grievance IDs, versions, states, approved scores and allowlisted reasons are the only user-visible assessment data. Neither complaint text nor actual location values reach the scoring adapter or the response.

## Ranking and limits

Detection first filters by authoritative department, exact category, active status and a symmetric time window around the source record. It inspects at most 100 recent matching rows by default, with deterministic ID ordering. This is a bounded shortlist; high volume can exclude an older relevant complaint. It sorts evaluated proposals by descending score and ascending other grievance ID and returns at most 20. Recent suggestions can also be paged in score order. Pages can be sparse when previously eligible records lose authorization, privacy clearance or projection approval.

| Component | Default weight | Interpretation |
| --- | ---: | --- |
| Semantic issue similarity | 0.45 | Cosine of two finite, normalized vectors in one compatible local model space, clipped to [0,1]. Both projections required. |
| Category | 0.15 | Same authoritative category required. |
| Locality | 0.20 | Trimmed, case-insensitive equality of existing broad labels. |
| Taluka | 0.10 | Same comparison. An explicit taluka conflict excludes the pair. |
| Temporal proximity | 0.10 | Falls linearly from 1 to 0 over seven days. Missing timestamps exclude the pair. |

At least one geographic label must agree. Missing labels are reported as null and contribute zero; the remaining weights are not renormalized. No address geocoding, translation or location inference is used. The engineering defaults are a semantic floor of 0.55 and combined threshold of 0.78. A trusted service configuration can change weights, time window, shortlist size and thresholds. The exact scoring policy and components are recorded with each suggestion. Different locality, missing fields and stale projections can reduce or eliminate coverage. Matching words alone never authorize a link.

ApprovedVectors accepts only a grievance UUID and current version. LocalProjectionVectors requires a trusted current projection explicitly approved for duplicate detection and a verified local E5 encoder. RAG query approval by itself supplies no duplicate authorization. The composition receives no client-provided text or vectors. The application registers no default projection authority or model. Isolated tests inject small fictional vectors across English, Hindi and Marathi fixtures. Those results verify wiring and policy, not language quality. Before activation, establish purpose-specific projection approval, coordinated revocation, model/version binding and retention under deployment controls.

## Storage and review

Migration 174bb971a05d follows 0d74c4a21f88. It creates six empty tables and grants no authority.

- duplicate_review_mandates explicitly associates a reviewer with a department. A deployment operator must provision and revoke mandates under controlled privileges. There is no management endpoint.
- duplicate_pairs holds a unique lexically ordered pair of distinct grievance FKs, the department, both grievance versions, assessment, review state and optimistic version. A pair in the accepted state is a two-member group. The fixed pair encodes both explicit memberships without a separate join table. A grievance can appear in multiple independently reviewed pairs. Two accepted pairs that share a member never create another pair or a larger group.
- duplicate_groups records one separately audited, explicitly reviewed roster of three to eight grievances. duplicate_group_members binds each member and version to that roster; the composite primary key prevents repeated membership. Assembly requires every pair in the submitted roster to have its own current acceptance, as well as current staff and mandate checks. Repeating the same roster in another order returns the same group. Viewing the group rechecks every member and edge. Withdrawal of any supporting edge, changed versions or tighter privacy hides the group and preserves its membership and audit history. Fixed rosters cannot silently acquire new members. duplicate_group_withdrawals records a single authorized and audited removal of the entire roster without withdrawing any constituent pair. Historical rosters stay retained.
- duplicate_decisions retains the outcome, relationship version and both current grievance versions. Its unique audit FK identifies the authenticated actor, UTC time, reason, target and server correlation ID. Database guards reject updates and deletion of decision history. A populated duplicate schema prevents migration downgrade.

Detection reuses an existing pending pair; a changed assessment increments its version. Detection never reopens accepted, rejected or withdrawn pairs. Review requires current scoped staff read/update permissions and a separate department mandate. Accept and reject require current eligibility and bound grievance versions. Accept recomputes similarity against current approved inputs. A decision compares-and-swaps the expected pair version and previous state and appends the decision and audit in the same transaction. Stale or repeated review returns conflict. A failed audit rolls everything back. Withdrawal supersedes the accepted relationship while preserving the original decision. An authorized reviewer can withdraw a known pair following a status/version change if both current privacy and department checks still pass. Restricted or transferred pairs are withheld from ordinary review and require a separately designed controlled maintenance process.

Each operation uses a fresh transaction and existing ordered release-domain locks. SQLite reserves its writer before eligibility reads. This is intentionally conservative and can serialize unrelated work. Real PostgreSQL lock contention, database privileges, privacy races under operational writers and load behavior require genuine validation. Direct SQL, uncontrolled mandate changes and arbitrary callbacks are outside the application guarantee.

## Handoff checklist

- Implemented: isolated detection/list/review/group/withdraw endpoints, deterministic scoring, retention-protected migration, audit rollback, CAS review, adversarial fictional integration tests.
- Before mounting: approve staff workflow and purpose-bound projection authority; test actual offline multilingual embeddings and location/issue ambiguity; adjudicate thresholds independently; exercise PostgreSQL migrations, privileges, failure recovery and concurrency. Complete outstanding Phase 4 runtime gates.
- Phase 6 SLA design may reference explicit accepted pairs as contextual metadata only. Each grievance keeps its original deadline and independent lifecycle. Phase 7 orchestration may request authorized proposals; agent output cannot approve or withdraw a relationship, change priority or bypass human review. Neither phase is implemented here.
