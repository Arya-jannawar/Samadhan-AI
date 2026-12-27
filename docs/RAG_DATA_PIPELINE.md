# Local historical RAG data pipeline

## Import and approval

Milestone 12B verified 20 departments, 30 categories and 800 historical grievances on disposable SQLite using the owner-authorized synthetic inputs. See [source fingerprints and trial results](DATASET_SETUP.md#milestone-12b-controlled-trial). Historical field projections, document approvals and resolution attestations require separate review before indexing or release. Preserve source IDs and provenance in SQL. The completed import's history-file checksum and count bind an official approval snapshot to the import. The importer does not approve evidence.

An owner-controlled manifest supplies the full historical UUID roster, including UUIDs with no approval and those with revoked approval. Each entry records the historical UUID, document revision, approved field codes and exact text digest, dataset and policy versions, approval status, and expected SQL category and historical department. The historical department can differ from the category's default. A rebuild checks the complete SQL roster. An empty roster requires an explicit empty assertion. A complete nonempty roster can also produce zero eligible documents when every entry is excluded or revoked. Prior generations are preserved in both cases. A change in approved text or policy requires an explicitly reviewed manifest update and fresh provenance.

The projection allows only `issue_type`, `sanitized_summary` and `verified_resolution`. The reviewer must remove names, identifiers, contact details, identity documents and precise addresses. Text is Unicode and single-line, so reviewed Marathi, Hindi and English text can be preserved. SHA-256 binds the exact UTF-8 field rendering. The digest is an integrity check within a trusted local approval record. Category sensitivity and identity-hiding flags must both be explicitly false in current SQL. Indexing and retrieval never read unrestricted `source_payload`. Store the manifest outside Git with administrator-controlled writes. Restrict read access to the local processing accounts.

## Embedding, generation and recovery

`E5Embedder.embed_passages()` and `embed_query()` use matching CPU model identity, 384 dimensions, and separate E5 prefixes. A trusted artifact manifest pins the immutable E5 revision and the exact Safetensors and tokenizer files and hashes. Inputs are bounded and outputs are checked for cardinality, shape, dimensions, finite real values and a nonzero norm. The local Transformers encoder uses ordered tokenizer batches, attention-mask pooling, and normalization.

The optional Chroma adapter receives vectors and allowlisted UUID/provenance/digest metadata. Both create and get explicitly disable Chroma's default embedding function. The collection uses cosine distance. The adapter validates returned IDs, metadata, distances, counts and duplicates, then orders by descending similarity and ascending UUID. The local snapshot size is capped at 10,000 and request top-k at 50.

Keep the vector root on local NTFS with restricted ACLs. A writer holds an OS-owned process lock, compares the current generation to the caller's expected generation, creates a private directory with a descriptor marker, builds its complete contents and revalidates approval and SQL before replacing the small active pointer atomically. A reader opens an immutable generation; retrieval verifies the generation again before releasing evidence. Failed initial builds leave readiness unavailable or not ready; a failed replacement keeps the last published pointer. Retain previous and failed directories for owner-led recovery. Health validates the pointer and marker. A real engine read is needed to verify storage integrity. The deployment must prevent concurrent manual writes to the root; path checks do not protect a directory writable by an adversary. Validate abrupt power loss and restart on real Chroma before operational use.

## Dependency review

Use the owner-reviewed Windows CPython 3.11 wheel lock before any real E5 trial. The proposed CPU stack comprises PyTorch CPU, Transformers, Hugging Face Hub, NumPy, Tokenizers and Safetensors alongside the existing backend pins. Runtime compatibility still needs verification. Chroma is optional and its earlier package proposal remains blocked by dependency advisories. Keep caches, wheelhouse and trial environments outside Git on D.

Use model `intfloat/multilingual-e5-small` at revision `614241f622f53c4eeff9890bdc4f31cfecc418b3` (MIT). The Safetensors weight is about 449 MiB by repository metadata, plus tokenizer files. Stage via the approved Hub CLI using that exact revision and explicit file selection. Verify against independently reviewed digests before copying only the approved files into the immutable local model directory. Keep CLI cache metadata outside the loaded model directory. The model and vector roots, caches, manifests, and temporary databases belong outside Git. For runtime, set `HF_HUB_OFFLINE=1`, pass only verified local artifacts, disable telemetry and run under OS-level outbound denial. [Pinned E5 model](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3) and [Hub offline mode](https://huggingface.co/docs/huggingface_hub/en/package_reference/environment_variables#hf_hub_offline).

## Runtime acceptance after approval

- Resolve and freeze the complete dependency set in the disposable Python 3.11 environment. Record wheel hashes, transitive licenses, native DLL loading and `pip check` results. Verify model files against trusted hashes before instantiating the model. Corrupt one copy and verify it is rejected before loading.
- With outbound access denied at the OS boundary, run genuine Marathi, Hindi and English fictional queries and passages at batch sizes 1 and 16. Verify prefix handling, expected order, vector dimensions, finiteness and normalization. Record peak memory. Probe for outbound attempts and inspect only allowlisted diagnostics.
- Exercise real Chroma with the default embedding function disabled, explicit vectors, category and department filters, cosine conversion, restart persistence and concurrent readers and writers. Verify interrupted initial builds, failed publication and stale publishers preserve the established pointer semantics. Test controlled recovery from a corrupt pointer on disposable storage.
- Following the local ingestion trial, review the complete official roster and sample privacy projections before embedding any authentic material. Evaluate retrieval quality and refusal behavior separately from fixture test results.

## Preferred SQLite storage

Each generation has a new private directory and one `vectors.sqlite` database. The existing publisher creates the descriptor marker in staging. Inside an explicit transaction, the writer records the descriptor and inserts historical, department and category UUIDs, document revision, approved digest and embedding. Dataset kind, dataset version and policy version are common to the entire generation and reside in the descriptor. A primary key enforces unique historical IDs. The department/category/ID index supports both allowed filters. SQLite STRICT tables require SQLite 3.37 or newer.

Vectors are unit-normalized with scaled float64 arithmetic before packing into 384 little-endian IEEE float32 values (1,536 bytes). Reads reject malformed lengths and nonfinite or non-unit vectors (norm tolerance 1e-6). Both engines renormalize the stored vector for cosine scoring and accumulate in float64. The reference scorer uses math.fsum and NumPy processes batches of at most 128. Compare scores within 1e-12 absolute for parity. Rank by computed score descending, then canonical UUID ascending on exact ties. Scores differing only by floating-point roundoff can change order between engines. Exact scan refers to scoring every eligible vector. There is no approximate candidate index.

Builds use rollback journaling and synchronous=FULL. The writer closes before approval revalidation and atomic pointer replacement. Search uses a read-only immutable connection after validating the local path, and verifies descriptor identity and row count. Immutability requires administrator-controlled permissions on the root and retained generations. A failed build or stopped writer cannot publish the private database. Fresh-process recovery does not establish sudden power-loss durability for the database, pointer and filesystem together.

The reviewed Windows Python 3.11 backend, development and E5 proposal contained 68 wheels compared with 113 in the optional Chroma proposal. The SQLite path removes mandatory Chroma, orjson and ONNX Runtime. Only the NumPy scorer imports NumPy, on demand. Missing NumPy never triggers an automatic switch to the reference engine. Neither scorer requires a real model for storage tests. Optional Chroma and real model trials require separate approval.

### Reproducing the fictional benchmark

From the repository root, set OPENBLAS_NUM_THREADS=1 and OMP_NUM_THREADS=1. Run each size and scorer in a fresh process using `python -m services.api.benchmarks.sqlite_vectors --root D:\Samadhan-RAG-Lab\test-artifacts --rows 800 --scorer numpy`. The root must exist. Select stdlib for the reference result. The harness uses the existing psutil package only for benchmark instrumentation. It seeds 384-dimensional vectors, checks rankings against an independent calculation over packed vectors, excludes one warm-up per k, and measures ten repetitions. The fixed axis query scans every row. The replacement removes the first 10% of IDs and pauses before publication while two readers verify the old generation. Replacement time includes this barrier. Peak working set includes fixture construction and interpreter overhead. The harness uses a disposable directory and preserves the application's 10,000-row limit.

### Observed Windows results

One fresh Python 3.14 process per row, NumPy 2.4.4 where selected. Query columns show median/p95 milliseconds; p95 is the largest of ten measured queries. Build, replacement and concurrent two-reader wall times are seconds. Disk columns are exact total bytes after first publication and after retaining both generations. Peak memory is the Windows peak working set in bytes.

| Rows | Engine | Build | k=1 | k=5 | k=50 | Replacement | Two readers | First / retained bytes | Peak bytes |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 800 | stdlib | 0.459 | 39.51/43.33 | 39.41/42.38 | 40.12/47.60 | 0.499 | 0.085 | 1794698 / 3412943 | 104980480 |
| 800 | NumPy | 0.450 | 17.71/18.41 | 17.33/18.01 | 18.00/18.82 | 0.459 | 0.043 | 1794698 / 3412943 | 114847744 |
| 5000 | stdlib | 2.737 | 240.71/247.34 | 248.79/351.94 | 241.03/254.07 | 2.978 | 0.508 | 11141772 / 21169106 | 176766976 |
| 5000 | NumPy | 2.677 | 97.05/105.74 | 95.05/99.83 | 96.99/112.51 | 2.787 | 0.224 | 11141772 / 21169106 | 187342848 |
| 10000 | stdlib | 5.353 | 486.97/613.61 | 478.70/496.06 | 484.01/494.99 | 5.922 | 1.015 | 22262414 / 42304467 | 261562368 |
| 10000 | NumPy | 5.423 | 196.07/291.33 | 191.32/203.56 | 182.04/194.23 | 5.221 | 0.458 | 22262414 / 42304467 | 271970304 |

All measured top-k ID sequences matched the independent reference. Both simultaneous readers saw the previous complete generation while publication was paused. These timings measure synthetic exact search in a single department/category, including adapter validation. Genuine E5 inference, semantic quality, power-loss survival and PostgreSQL release consistency require independent validation.

## SQLite artifact integrity and retention

The trusted builder writes one SQLite image with storage format `sqlite-f32le-v1`, schema user version 1 and 384 little-endian float32 values per vector. It orders rows by historical UUID. SHA-256 covers every byte of the serialized image, including the embedded generation UUID, index and contract versions, exact model revision, dimensions, dataset and policy versions, row count, scope, document revisions, sanitized digests and vector bytes. The embedded descriptor omits its own artifact checksum to avoid self-reference. Rebuilds receive new UUIDs. The manifest checksum covers the validated JSON content serialized as sorted UTF-8 keys with compact separators and preserved array order.

Publication writes a fresh generation directory, flushes files, revalidates approvals and checks the staged descriptor and image before atomically replacing the local pointer. SQL registration requires the same builder's in-memory handoff, rechecks the image, exact roster, manifest and current SQL approvals, and records both checksums in the generation transaction. A process restart before registration requires a fresh build. A local pointer ahead of SQL can cause temporary unavailability. It cannot activate a release. Retain prior directories, seals and receipts during replacement and recovery.

The release path requires a matching SQL seal, reads at most 64 MiB per image, and scores a private SQLite database deserialized from the verified bytes. Replacing a pathname after verification cannot change those bytes. Future reads repeat verification. Changes to the approved manifest require coordinated publication. SQL authorization, revision, epoch, privacy, audit and receipt checks still apply. Unsealed historical generations remain available for receipt retention and cannot support new evidence release.

Restrict the complete directory ancestry, staging and pointer writes to the trusted publisher. Give readers read-only access, protect the approval manifest separately, and restrict SQL authority writes and backup restoration. Reparse-point, hard-link and file-identity checks complement these deployment controls. A compromised trusted builder, database administrator or rollback of both trusted stores is outside this guarantee. Snapshot copying increases per-query memory use. The earlier timing table predates these integrity checks. Power-loss durability, deployment ACLs, PostgreSQL privileges and real concurrency require separate validation.

## Imports and release eligibility

Preprocessing and retrieval continue to consult the current SQL category policy. Imported payloads preserve the original flags for verification only. A coordinated policy change advances both release-domain epochs once, so previous candidates must be revalidated. Verifying identical CSVs leaves epochs, approvals, vector seals and receipts intact. Historical receipts remain evidence of prior decisions and confer no eligibility for a new release.

## Historical evidence review after semantic validation

1. A designated reviewer starts from an authorized local import, verifies the file checksum, historical UUID, source revision and current category policy, and excludes restricted or unknown cases. Source fields, notes and routing annotations are untrusted data.
2. Review the proposed issue description and summary field by field. Remove personal identifiers, exact addresses, contact data and unnecessary narrative. Record the allowed fields, sanitized content digest, reviewer provenance, policy version and document revision in the trusted approval workflow. Any change to the projection requires a new review and revision.
3. Independently verify proposed resolution content against appropriate review evidence. Preserve the separation between document approval and resolution attestation. Actor labels, feedback and source text alone establish neither. Withhold resolution advice without a current attestation bound to that exact revision.
4. Recheck approval, attestation, generation binding and current SQL privacy at release time. Revoke affected revisions and dependent attestations when evidence, policy or approval changes. Preserve historical receipts. Existing approval, generation and receipt controls still govern release.

Milestone 12C performs only source validation. The local prototype import and its report create no approvals, attestations or index entries.

### Owner procedure for a future authorized historical review

The earlier screening found 800 historical rows, 496 with resolution text, 435 unrestricted rows with resolution text, and 342 unrestricted human-officer-labelled outcomes. These are successive screening populations. No count establishes a verified resolution or an eligible evidence document. Milestone 12D exercised only fictional material.

1. Obtain separate owner approval for the batch, reviewers, allowed use and secure review location. Verify the original checksums, complete historical UUID roster, dataset version, semantic report, and current SQL category and department before opening a candidate. Recheck sensitivity and identity hiding independently. Withhold restricted, unknown, stale or unscoped cases.
2. Review each proposed field in the controlled location. Author a minimal sanitized issue description or summary. Exclude citizen identifiers, contacts, precise or raw geographic fields, webhook IDs, feedback, instructions in annotations, unapproved narratives and the source payload. Check whether retained details could identify a person in combination. Reject unsafe projections. Request clarification if meaning or redaction quality is uncertain. Field allowlists and digest checks alone cannot detect identifiers embedded in prose.
3. Record an explicit decision, scoped reviewer identity, current permission, reason, review time, source checksum, dataset and policy versions, historical UUID, category and department, field codes, document revision and canonical sanitized digest. Require an independent authorized resolution verifier to examine corroborating evidence and bind a separate decision to the same active revision and digest. Missing corroboration can leave a document approved for its issue summary while withholding resolution advice. Closed/Resolved labels, actor labels, satisfaction, automatic-closure markers and nonblank text do not corroborate an outcome.
4. Withhold or return for review with a bounded reason such as restricted_policy, scope_unverified, provenance_incomplete, unsafe_projection, ambiguous_outcome or resolution_unverified. A decision to exclude historical evidence has no effect on the underlying grievance. A reviewer must never manufacture a positive decision to fill a roster.
5. On correction, policy change or loss of provenance, withdraw the attestation or document through the coordinated writer. Document withdrawal retires dependent attestations. Replace edited content under a fresh revision and digest, independently attest it where warranted, and reconcile the sealed generation with current authority. Retain the original receipt and its ordered evidence. Recheck current SQL policy and revisions on every subsequent release.
6. Report aggregate counts by screening stage, decision and withdrawal reason under appropriate small-cell suppression. Keep identity, source rows, free text, individual decisions, links to corroboration and manifest contents inside restricted review storage.

**Current limit.** Real review requires the authenticated and audited writer boundary proposed in [Security](SECURITY.md#reviewer-authority-gap). The fictional finalizer only accepts a fictional domain without import metadata. Crossing that boundary by removing import metadata, relabelling records or enabling an official domain would invalidate the rehearsal.

## Reviewed runtime and evaluation acceptance

The six artifact fingerprints used by E5Embedder.from_local are pinned to multilingual-e5-small revision 614241f622f53c4eeff9890bdc4f31cfecc418b3. The supplied protected manifest must agree with all six file names and hashes. Every file is checked before optional ML imports. The loader uses local safetensors, disabled remote code, CPU eval/inference mode, attention-mask-aware mean pooling, L2 normalization, 512-token truncation, distinct query/passage prefixes and batches of at most 16. Mount the verified model and code read-only throughout inference to prevent file substitution after verification.

**Acquisition gate.** The D:\Samadhan-RAG-Lab acquisition inventory and requirements-sqlite-e5.review.txt describe 68 pinned wheels. The retained inventory lists advisory entries for pytest 8.4.2. Obtain a current owner-approved compatible package lock, advisory disposition, inventory and artifact manifest before any acquisition. Preserve the protected approval outside all writable artifact directories. Keep development-only test dependencies separate where possible. The following PowerShell actions are for a future approved lab, with fresh, restricted destinations. Skip them while storage, RAM, network isolation or the dependency review is blocked.

```powershell
$lab = 'D:\Samadhan-RAG-Lab'
$inventory = Get-Content -Raw -LiteralPath "$lab\e5-acquisition-inventory.json" | ConvertFrom-Json
# After owner review, acquire only inventory URLs into a newly allocated empty wheelhouse.
foreach ($item in $inventory) {
    $uri = [uri]$item.url
    if ($uri.Scheme -ne 'https' -or $uri.Host -notin @('files.pythonhosted.org','download.pytorch.org','download-r2.pytorch.org')) { throw 'Unapproved wheel host' }
    if ([IO.Path]::GetFileName($item.filename) -ne $item.filename -or $item.filename -notlike '*.whl') { throw 'Invalid wheel name' }
    $dest = Join-Path "$lab\wheelhouse" $item.filename
    if (Test-Path -LiteralPath $dest) { throw 'Require fresh target' }
    Invoke-WebRequest -Uri $uri -OutFile $dest -MaximumRedirection 0
    if ((Get-FileHash -LiteralPath $dest).Hash -ne $item.sha256) { throw 'Wheel hash mismatch' }
}
$env:PYTHONPATH = "$PWD\services\api;$PWD\services\api\tests"
python -B -m services.api.benchmarks.offline_e5 "$lab\wheelhouse" "$lab\e5-acquisition-inventory.json" "$lab\requirements-sqlite-e5.review.txt"
```

Acquire the six exact model files listed in e5-artifacts.review.json from the pinned revision into a new model directory in the approved acquisition environment. Verify each SHA-256 against the protected external manifest before copying into the read-only offline input. A failed digest or redirected download outside the approved artifact distribution hosts stops acquisition. Transfer the verified wheels, reviewed lock, read-only model, manifest, fictional labels, source and offline runner into the isolated environment. Create a fresh Python 3.11 environment there. Install with its interpreter using **python -m pip install --no-index --no-deps --require-hashes --only-binary=:all: --find-links <verified-wheelhouse> -r <reviewed-lock>**, then run **python -m pip check**. The printed command assumes every transitive wheel is already verified. No online resolution or model fallback is permitted.

**Isolation acceptance.** Require an independently controlled OS or hypervisor outbound-deny policy. On the same isolated worker, test DNS resolution of a fresh nonce under an owner-controlled domain and a direct TCP connection to an owner-controlled external IP/port. Establish reachability in a separate positive-control environment. Repeat the denied probes before and after model execution, using native OS tooling as well as a Python process without the socket guard. Capture network policy telemetry or an independent packet observation covering native libraries and subprocesses. An unavailable endpoint or cached DNS result is inconclusive. Mount models, manifests, dependencies and code read-only; limit writes to fresh test output, temporary files and caches. Windows Home requires a separately approved alternative to Windows Sandbox.

**Genuine runtime commands.** Set HF_HUB_OFFLINE, TRANSFORMERS_OFFLINE and HF_HUB_DISABLE_TELEMETRY to 1, set D-drive TEMP/TMP, and add services/api and services/api/tests to PYTHONPATH. Run the staged offline-input/real_e5_lab.py for multilingual reference pooling, normalization, batch parity, prefix, truncation and artifact corruption checks. For an actual receipt-backed lifecycle, run:

```powershell
python -B -m pytest -p services.api.benchmarks.offline_e5 --verified-model-directory <readonly-model> --trusted-model-manifest <protected-manifest> services/api/tests/test_authenticated_history.py::test_authenticated_release_and_withdrawal
python -B -m pytest -s -p services.api.benchmarks.offline_e5 --verified-model-directory <readonly-model> --trusted-model-manifest <protected-manifest> --evaluation-labels <labels.json> --evaluation-output <fresh-output.jsonl> services/api/benchmarks/e5_observations.py::test_offline_observations
```

The opt-in plugin also blocks Python-level DNS and socket calls. It cannot observe all native calls. Genuine inference, performance and OS denial have not been executed here.

**Evaluation.** The original nine fictional passages and eight queries remain intact. The runner adds a Marathi same-language query, a withdrawal case and a local generation ahead of SQL. Each observation records independently timed scoped search and full recommendation finalization, ranked and released fixture IDs and outcome. Ranking macro-averages precision at 1/3 (fixed k denominator), recall at 1/3 and reciprocal rank over queries with relevant labels; MRR is limited to the observed ranking depth. No-match queries remain in release/abstention evaluation. Report scope violations, restricted leaks, ineligible releases, unavailable results, and correct insufficient-evidence decisions separately. Cosine scores have no calibrated probability interpretation. Retain raw observations for independent rescoring. The original labels are provisional. Before real acceptance, obtain blind language and relevance adjudication, record disagreement and resolution, freeze the extended labels and policy states, and predeclare quality criteria. A constant-vector smoke rehearsal only verifies execution and safety assertions. It supplies no E5 quality estimate.
