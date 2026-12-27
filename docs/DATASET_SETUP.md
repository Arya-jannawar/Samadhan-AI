# Dataset setup

Arya authorized the local HackFusion synthetic prototype inputs for the Milestone 12B SQLite trial. The importer uses these canonical dataset names. The source files can remain outside the repository.

| File | Expected rows |
| --- | ---: |
| `department_directory.csv` | 20 |
| `grievance_category_master.csv` | 30 |
| `mock_grievance_history.csv` | 800 |

The repository ignores `data/official/*.csv` and retains `.gitkeep`. Keep source files unchanged and outside version control. These are the minimum headers enforced by the importer. The trial separately checked the exact ordered headers of the approved files.

- Department: `department_id`, `department_name`.
- Category: `category_id`, `category`, `responsible_department_id`, `sensitive`, `identity_hiding`.
- History: `grievance_id`, `category_id`, `department_id`.

The importer reads UTF-8/UTF-8-BOM CSV, checks headers, malformed rows, required values, ID uniqueness and lengths, boolean values, row counts and department/category references. It preserves all source columns in JSON and uses stable external IDs. It writes the three datasets and checksums in one transaction; it never writes live grievances. Repeating an identical batch is a no-op. Changed checksums, partial prior import metadata and pre-existing external-ID conflicts are rejected for manual review; records are never silently overwritten or merged. A historical record's assigned department can differ from the category's default.

Transaction ownership: pass a fresh, transaction-free SQLAlchemy session. A query or an explicit transaction activates the session; the importer rejects it with `dataset_transaction_active` without committing or rolling back caller work. On a fresh session the importer owns its transaction and rolls back its own failed batch. An identical-checksum rerun checks success status, recorded counts, every expected external ID and source payload, mapped fields and relationships; mismatches require manual review and are not repaired. This check does not establish provenance for unrelated extra records or guard against concurrent changes after the transaction completes.

The Milestone 12B trial used `OfficialDatasetImporter(session, paths).import_all()`. For a future owner-authorized prototype batch, select the strict entry point documented below. Map each canonical dataset stem to its approved local path. A future ingestion needs its own authorization, guarded empty SQLite target and preflight. Keep the original bytes in place.

## Milestone 12B controlled trial

The approved source directory was `D:\HackFusion 4\Deatils`. Arya confirmed these local copies for prototype ingestion. Independent organizer chain of custody remains unverified.

| Source file in the materials directory | Rows × columns | SHA-256 before and after the trial |
| --- | --- | --- |
| department_directory (2).csv | 20 × 10 | b4d2be047f36ad622db6fdedd98284b4c3b20996321df671a4a9e21b162938b1 |
| grievance_category_master.csv | 30 × 12 | ac74d7cf079cba9f1d4d668151be216285b42eac82a6e021c1fd0c6404e74c94 |
| mock_grievance_history (3).csv | 800 × 20 | 75c0dc27811ea86db86975f81e061a1940b7dbb8a1eeadf1c02e0b1754d3418e |
| HackFusion_Dataset_Guide.pdf | Guide | 42c28fb48c7316243c36707fd35a30c40501a559baeb8f63a5d374a2c0fa990d |

Both disposable targets migrated to e91a62f347bc with foreign keys enabled. All external IDs, 850 complete source payloads, mapped names, category privacy flags, department and category links, and three completed import checksums matched. Both disabled domain epochs advanced from 1 to 2. An identical batch left all tables unchanged.

Tightening one unrestricted category through the coordinated writer created one policy-write record and advanced both epochs to 3. Every original flag and both stricter operational flags survived the next import. A separate post-flush fault restored every table to its pre-import state, including epochs of 1. A fresh session then imported the full batch. Neither target contained live grievances, historical approvals, attestations, generations or receipts. Both databases were removed.

The trial checked strict BOM-prefixed UTF-8 CSV, exact header order, required values, ID uniqueness, positive SLAs, chronological dates, synthetic origin, demo contact markers, recognized statuses and actors, and category-to-history policy consistency. At 12B these checks exceeded the minimum-header importer contract. Milestone 12C adds a reusable strict profile for future batches. Preserve the original labels. Human review of field projections, privacy, approval provenance and resolution evidence is required before any indexing or use in recommendations. PostgreSQL validation remains pending.

## Identical imports after a policy change

The three successful import runs bind the original file bytes by SHA-256, dataset name and row count. For each external ID the importer compares every original CSV field, including extra columns, to the stored `source_payload`. This covers the original category flags and external relationship IDs. It also verifies mapped names and the category-to-department and history-to-category/department foreign keys. Historical import creates only historical rows. A verified rerun writes nothing and leaves both release epochs unchanged.

`categories.is_sensitive` and `categories.is_identity_hiding` are current operational settings. A coordinated change records the new pair in `category_policy_writes` in the same transaction. Verification expects that pair when present and the parsed original flags otherwise. Differences in file bytes, missing or changed payloads, inconsistent relationships or unexplained operational drift require manual review. Never reconstruct original values from the current flags or reimport to repair a policy.

Revision `e91a62f347bc` creates an empty verification table. Existing run checksums, payloads, live policies and retained decisions are preserved. A legacy policy difference without reliable writer evidence remains unverifiable. Downgrade is blocked while a verification record exists.

## HackFusion synthetic v1

Use the ordered header tuples in **services/api/app/services/dataset_semantics.py** as the executable schema for **hackfusion-synthetic-v1**. The guide describes synthetic demo files and important fields. The exact order and additional columns come from the reconciled prototype files. Those additional columns are is_real_contact, notes, responsible_department, policy_note and data_origin. The v1 acceptance rules below reflect the local application profile. Changes in a later organizer release require separate reconciliation.

**Standalone check.** Pass the three canonical dataset stems mapped to local byte strings to validate_sources. The default checks arbitrary batch sizes. Selecting fixed_batch=True adds 20/30/800 row-count checks. UTF-8 with or without a BOM is supported. Exact header membership and order, strict comma-separated parsing, matching row widths, nonempty unpadded unique external IDs (maximum 128 characters), mapped name lengths and references are checked. Only resolution date and resolution text may be empty. Fields are retained verbatim. A header extension needs an explicit contract revision.

**Strict import.** Call OfficialDatasetImporter(session, paths).import_hackfusion() with a fresh session. It reads each file once, validates the fixed batch and returns (report, import_results). A blocked report returns an empty results list before a transaction opens. Missing files, unsupported path keys, transaction conflicts and database integrity failures are errors. A review-required batch may be preserved as historical source. Both accepted outcomes enter the existing importer using the same immutable byte strings, including for the stored checksums. Never retry a blocked batch through import_all(). That separate legacy API keeps the minimum-header behavior for existing callers. Contract acceptance does not verify that the owner authorized these particular bytes. Check the independently approved fingerprints and target before any new ingestion.

| Subject | v1 decision |
| --- | --- |
| Source privacy | Parse literal True and False independently for each flag. Compare both historical flags to the source category. Reject missing, malformed or conflicting flags. Reimport verifies the original payload alongside the latest coordinated operational policy. |
| Demo routing | Require a false real-contact marker, a placeholder address at example.invalid, the observed mock-only contact-channel label and an opaque ASCII webhook token made of letters, digits, underscores or hyphens. Require SYNTHETIC_DEMO for historical origin. This allowlist confines the prototype to inert metadata. No value identifies a verified actor, dispatch target or approval. |
| Dates | Require a valid Gregorian YYYY-MM-DD submission date. An outcome date may equal the submission date or follow it. Date-only values establish no intraday order, time zone, working calendar or pause rules. |
| SLA and priority | Validate each SLA snapshot as a positive integer in days. Validate priority against LOW, MEDIUM, HIGH and CRITICAL. History may differ from category defaults or use previously unseen positive SLA values. No breach or prediction follows from calendar-day subtraction. |
| Status and actor | Submitted and In Progress require empty outcome fields, NOT_RESOLVED and a false automatic-closure marker. Resolved and Closed require a valid date, nonblank outcome text and a recognized outcome actor. HUMAN_OFFICER and AI_SYSTEM_DEMO are labels in the file. |
| Historical automation | Retain and flag restricted automatic-closure markers and ambiguous actor/status combinations, including AI_SYSTEM_DEMO with ai_auto_closed=True and status=Resolved. Multiple findings may apply. Historical labels never trigger live transitions. |
| Future duplicate analysis | Duplicate external IDs within a file block the batch. Different IDs with similar language or locations remain distinct. Any future similarity review needs approved sanitized inputs and human adjudication. |

**Report interpretation.** The report contains the version, canonical dataset counts, outcome and sorted (dataset, severity, code, occurrences) findings. Counts reflect parsed records. An undecodable or syntactically unreadable file has no usable count and reports zero with a blocking finding. Occurrences count checks, so a row can contribute to several codes. Raw values and external IDs are excluded. Blocking findings cover file/schema/ID/relationship integrity, invalid values, conflicting source privacy, unsafe routing and missing or contradictory outcomes. Review-only codes are ambiguous_automation, restricted_automation, category_label_drift and department_label_drift. Blocking takes precedence when both severities occur. An accepted report means the batch passed this profile. Historical evidence requires separate human review for every outcome.

## Reviewable source batches

Future owner-authorized organizer ingestion calls import_hackfusion(review_dataset="official_historical") on a protected fresh target. It verifies the exact three published fingerprints and strict schema on the same bytes used for the atomic import. The transaction records each imported history UUID, import run, original payload digest and department/category in rag_review_sources. The strict fictional composition selects fictional_fixture explicitly, rejects any matching organizer fingerprint and binds its dataset version to the history CSV digest. The minimum-header entry point rejects recognized organizer bytes. Neither legacy imports nor earlier approvals acquire a source witness by inference. A strict rerun cannot promote an unwitnessed legacy batch. Preserve existing records and use a separately approved fresh target or explicit reconciliation design.

The source witness grants no right to index or release evidence. The internal reviewer selects a sanitized manifest entry and an independent verifier reviews the exact resolution revision. See the [review procedure](RAG_DATA_PIPELINE.md#owner-procedure-for-a-future-authorized-historical-review).
