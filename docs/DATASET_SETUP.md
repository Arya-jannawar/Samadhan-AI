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

The Python entry point is *OfficialDatasetImporter(session, paths).import_all()*. Map each canonical dataset stem to its approved local path. A future ingestion needs its own authorization, guarded empty SQLite target and preflight. Keep the original bytes in place.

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

The trial checked strict BOM-prefixed UTF-8 CSV, exact header order, required values, ID uniqueness, positive SLAs, chronological dates, synthetic origin, demo contact markers, recognized statuses and actors, and category-to-history policy consistency. These trial checks exceed the permanent importer contract. Specify and test semantic validation for future inputs, including optional resolution fields, actor/status combinations and ambiguous demo automation labels. Preserve the original labels. Human review of field projections, privacy, approval provenance and resolution evidence is required before any indexing or use in recommendations. PostgreSQL validation remains pending.

## Identical imports after a policy change

The three successful import runs bind the original file bytes by SHA-256, dataset name and row count. For each external ID the importer compares every original CSV field, including extra columns, to the stored `source_payload`. This covers the original category flags and external relationship IDs. It also verifies mapped names and the category-to-department and history-to-category/department foreign keys. Historical import creates only historical rows. A verified rerun writes nothing and leaves both release epochs unchanged.

`categories.is_sensitive` and `categories.is_identity_hiding` are current operational settings. A coordinated change records the new pair in `category_policy_writes` in the same transaction. Verification expects that pair when present and the parsed original flags otherwise. Differences in file bytes, missing or changed payloads, inconsistent relationships or unexplained operational drift require manual review. Never reconstruct original values from the current flags or reimport to repair a policy.

Revision `e91a62f347bc` creates an empty verification table. Existing run checksums, payloads, live policies and retained decisions are preserved. A legacy policy difference without reliable writer evidence remains unverifiable. Downgrade is blocked while a verification record exists.
