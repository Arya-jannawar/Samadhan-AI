# Phase 11 offline assurance

**Decision and baseline.** This is the offline engineering candidate above `samadhan-rebuild` at `7fdcdc2b7a412eea49b6b58cd9e5d3d3a5e473bd`. The current request authorized local engineering and fictional evaluation. The first offline delivery tracked the five priorities supplied in the resume request. The [final reconciliation](PHASE11_EVALUATION_AND_OBSERVABILITY.md) supersedes that delivery for requirement statuses and regression results. Git publication and Phase 12 remain owner decisions.

**First offline delivery results.** All 534 backend cases were collected on the final source: **531 passed, 3 skipped, 0 failed** across four disjoint file groups. Both portal suites passed (**24 citizen, 13 officer**). The loopback browser journey, SQLite schema round trip, production route inspection, machine-readable fixture scoring and bounded benchmarks passed their documented checks. External model quality, independent adjudication and durable SQLite checkpoint recovery remain pending. [Machine-readable verification record](phase11/validation.json)

## Officer Agent Trace Dashboard

In the Phase 10 three-terminal disposable lab, additionally set `$env:VITE_PHASE11_LAB='true'` in the officer terminal before starting Vite. After creating the fictional officer, run the following in the API terminal if the demo requires audit access. This command deliberately grants the existing global system admin role (including configuration visibility) to the fixed fictional officer in the marked database. Normal staff setup keeps its department role. A separate scoped case grant and applicable privacy mandates are still necessary.

```powershell
.\.venv\Scripts\python.exe apps/officer-portal/dev/fictional_authority.py --enable-fictional-auditor
```

Open a visible case. **Local case timeline** reads the last 100 events in chronological order from the lab runtime. Clear the correlation filter and choose Filter for all visible runs. Refresh requests current data. A newly registered case can show an empty timeline. Starting the existing staff workflow endpoint for an eligible, routed fictional case creates real graph events. Viewing or refreshing the timeline never starts a workflow. Draft runs, other grievances and runs originating in another department are excluded. Earlier events expire with their entry after 900 seconds or process restart. The local event list is diagnostic. Business receipts, state and audit live in SQL.

The route is `GET /api/v1/casework/departments/{dep}/cases/{gid}/trace?correlation={uuid}`. Each request checks current audit permission, department access, confirmed ownership linkage and both current and snapshot privacy mandates. It releases the SQLite read transaction before taking the workflow registry lock and rechecks permission and case visibility before releasing a nonempty snapshot. A case transfer removes the prior department's case visibility and the new department cannot inspect prior-department runs. The server accepts only UUID selectors. The dashboard renders enumerated codes and opaque IDs, timestamps, duration, retry, disposition and gate. The provider-configured label describes adapter configuration. Human decision timing ends before downstream graph processing. A lost writer acknowledgment produces a reconciliation outcome and invalidates the one-time resume ticket. Re-reading a proposal by its actor-bound request ID remains the SQL recovery path.

## Evaluation and independent review

The machine-readable [evaluation report](phase11/evaluation.json) contains overall and per-language results, sample sizes, baseline names and the SHA-256 of canonical inventory JSON. [Six fictional cases](phase11/fictional-inventory.json) span English, Hindi and Marathi. Each language has two cases. Labels are engineering expectations. A second account or rerun using those same labels does not constitute independent review.

| Offline metric | Fixed review / empty retrieval / no pair / on-track baseline | Local engineering baseline | Interpretation |
|---|---:|---:|---|
| Category accuracy | 1/6 | 4/6 | Real SQL-backed exact-name classifier over six fictional category names. Two paraphrases do not contain their category name. |
| Macro F1 over present categories | 0.0952 | 0.6556 | Includes review as a label. |
| RAG MRR and recall@2 | 0 / 0 | 0.60 / 0.60 | Five positive queries against two lexical documents per language. One expected abstention was observed in each run. Genuine E5 and evidence-release relevance remain unmeasured. |
| Duplicate F1 | 0 | 1.0 | Real pair comparator on three positive and three negative deliberately constructed examples, with supplied parallel/orthogonal vectors. |
| SLA deadline-state accuracy | 2/6 | 6/6 | Real deadline arithmetic for six points on a 24-hour fictional clock. Exact due time is approaching, strictly later is breached. Operational predictive quality remains open. |
| Speech WER / CER | null / null | null / null | Zero audio observations. NFC and case folding precede whitespace-token WER and code-point CER including internal spaces. Missing transcripts are counted separately from observed empty transcripts. |

**Review procedure.** Give each of two independent native-language reviewers a separate copy of the [blank worksheet](phase11/review-worksheet.json), without the staged labels or output report. Only fictional case IDs and task inputs are needed. Each reviewer records category, relevant document set, duplicate verdict, deadline state and language issues. Reviewers can mark insufficient evidence and request fixture replacement. Speech transcription requires a distinct approved audio manifest and independently transcribed reference. An adjudicator records disagreements, evidence and final labels before candidates are scored. Freeze the inventory version, canonical digest, reviewer provenance, observations and model/configuration version. Actual reviewer identities, votes, adjudication and representative held-out samples remain pending. The code cannot certify human independence.

Run from the repository root with the existing environment. An observations file is a JSON array with one row per inventory ID, fields id, category, ranked, duplicate, deadline_state and nullable transcript. Unknown fields, duplicate ranks or incomplete rosters fail validation. Supply only authorized fictional observations. Reports omit raw text and transcripts. The earlier evidence-release evaluator in services/api/benchmarks/retrieval_evaluation.py additionally checks scope, restricted leaks, eligible releases, abstentions and precision/recall at 1 and 3 using separate observations and labels.

```powershell
.\.venv\Scripts\python.exe -m services.api.benchmarks.phase11
.\.venv\Scripts\python.exe -m services.api.benchmarks.phase11 --observations <fictional-observations.json> --output <new-report.json>
.\.venv\Scripts\python.exe -m services.api.benchmarks.review_packet <new-worksheet.json>
.\.venv\Scripts\python.exe -m services.api.benchmarks.sqlite_vectors --root $env:TEMP --rows 800 --scorer stdlib
.\.venv\Scripts\python.exe -m services.api.benchmarks.checkpoint_rehearsal memory
```

## Bounded live evaluation proposals awaiting separate approval

| Candidate | Proposed allowance for a single evaluation window | Input and stopping rules |
|---|---|---|
| Groq openai/gpt-oss-20b | At most 3 requests, 1 per language, one attempt each, max 1,000 completion tokens each (3,000 total), 8-second HTTP phase timeout. No concurrent traffic. Proposed paid allowance USD 0. | Only the existing reviewed fictional water projection and strict Phase 10 schema. Preflight the selected account's model availability, terms, region, retention and billing with owner authorization. Confirm a zero-charge allowance or leave disabled. Record schema agreement, latency, abstention and errors. Stop on any unexpected output, rate/quota error, timeout, redaction failure or cost uncertainty. |
| Groq whisper-large-v3-turbo | At most 3 requests and 90 seconds of audio total, 1 pre-reviewed WAV per language, max 30 seconds each. Proposed paid allowance USD 0. | Owner must approve each fixture digest, rights, consent, content, retention and destination. Only server-selected PCM WAV accepted by the existing adapter. No microphone uploads. Score WER/CER against frozen independent transcripts. Stop on first eligibility failure, malformed output, unexpected charge or transport error. |

These are proposals for owner review. No account probe, billable request or live inference was run. Broader paraphrase/ambiguity benchmarks require a separately reviewed input projection. The small pilot cannot establish language quality. No fallback model is authorized.

## Telemetry, checkpoint and reliability review

The only instrumentation added at runtime is local. The event schema forbids extra fields and allowlists nodes, gates, errors, tool IDs, outcomes and a 0/1 retry count. `WorkflowRuntime.telemetry()` returns bounded-cardinality per-node/outcome counts and dropped-event count. Counts omit IDs, text, headers and exception details and have process lifetime. They are available to offline code. There is no HTTP exporter. Graph invocation disables LangSmith tracing. A reviewed Langfuse integration would need a separate opt-in adapter that accepts only approved counters or coarse durations, strips actor/case/correlation IDs and all text, enforces sampling and retention, and fails independently of SQL writes. The current checkout has no configured Langfuse client or collector. Dependency, destination, region, data transfer and deployment approval remain open.

**Durable checkpoint preparation.** Graph construction accepts an explicitly supplied saver. The ordinary factory continues to construct the bounded in-memory registry. The isolated rehearsal builds the actual graph, reaches a human interrupt, rebuilds it and checks checkpoint values, interrupt identity and deletion. The memory lane reuses a saver in the same process. The separate SQLite lane closes and reopens its connection in a fresh temporary directory and is prepared for the proposed `langgraph-checkpoint-sqlite` extra. That package is absent. Do not install it under the existing approval. Validate its compatibility with LangGraph 1.3.6 and checkpoint 4.4.2, transitive wheels, license, hashes, serializer requirements and dependency resolution before choosing a pin. Keep pickle fallback disabled and restrict checkpoint database access.

Before supporting durable business resume, store run ownership, source department, resource/version, expiry and single-use ticket revision durably with a compare-and-swap decision fence. Validate current SQL mandates and matched receipts after restart. Uncertain writes require reconciliation. Crash, two-process concurrency, ticket replay, TTL cleanup, disk failure and rollback ordering need separate proof. The prototype never resumes a writer merely because a checkpoint was recovered. PostgreSQL provisioning and operational persistence are pending.

## Verification evidence

The [vector benchmark result](phase11/performance.json) comes from the seeded 800-row, 384-dimensional stdlib SQLite fixture. Each top-k lane verified ranked IDs against the reference and measured ten warm samples after one warmup. Median/p95 in milliseconds were 62.22/69.96 for k=1, 59.51/64.87 for k=5 and 49.83/57.36 for k=50. Initial build took 0.611 seconds. Two reads during replacement completed in 0.123 seconds and observed the prior immutable generation. Working-set instrumentation was unavailable. These timings are one local run under concurrent development load.

The [trace selection benchmark](phase11/trace-performance.json) used 128 registry entries, 32 events per run and 100 timed reads per selector after a warmup. Case-only median/p95 was 0.370/0.512 ms, matching correlation 0.462/0.875 ms, and missing correlation 0.379/0.492 ms. This measures in-memory selection, chronological ordering and truncation. HTTP, SQL authorization, serialization and browser render time fall outside that measurement. Reproduce with `python -m services.api.benchmarks.trace_latency`.

The dashboard unit test exercises the filter with invalid and valid UUIDs, milliseconds, refresh, localized controls, stale-result suppression and malformed event data. Authentication, department visibility, separate sensitive/hidden mandates, revocation, audit access, draft exclusion, origin department, ordering and TTL are covered by backend checks. Edge exercised the real two-portal case lifecycle and authorized empty timeline/refresh on a disposable loopback database. The existing browser smoke also checked queue overflow at desktop/tablet/mobile widths. In the same Edge rehearsal, a second, explicitly seeded ordinary case exercised the existing authenticated graph endpoint. The officer saw real privacy, historical retrieval, duplicate and SLA handoffs, filtered by the request correlation, then received the empty state for an unmatched UUID. The first case retained its original privacy snapshots. See the [captured dashboard](phase11/agent-trace.png). Labels and keyboard-operable form controls were reviewed. Native-speaker and assistive-technology acceptance remain pending.

The GitHub Actions candidate adds independent citizen/officer jobs for locked npm install, typecheck, lint, test and build. The Python job exercises the checkpoint rehearsal and allows 30 minutes for the full regression. Hosted CI has not been triggered.


### Local verification environment and gates

Python 3.11.9, pytest 8.4.2, FastAPI 0.168.5, SQLAlchemy 2.1.10, LangGraph 1.3.6, Node 24.11.1 and npm 11.6.2 on Windows. The existing dependency set passed pip check. Both portals passed TypeScript, ESLint, all Vitest tests (citizen 24, officer 13) and Vite builds. The builds emitted dependency-level use-client directive warnings. Ruff passed on services/api and apps/officer-portal/dev. Disposable SQLite passed upgrade to head, schema comparison, empty downgrade to c91e5a20d4f7, re-upgrade and a second schema comparison. Head remained b1ae729cf830. The standard application exposed 17 OpenAPI paths. Trace, casework, workflow, voice and automation remain isolated from it.

**Backend regression.** The final run partitioned every test_*.py file in services/api/tests once by filename order, using index modulo four and fresh per-group temporary directories. Groups 0 through 3 respectively passed 98, 165, 117 and 151 tests. Group 2 skipped one Windows symlink-creation test. Group 3 skipped two optional NumPy cases. The 68 warnings were the existing SQLAlchemy Result.tuples() deprecations. Group 3 initially encountered a sandbox-denied Windows multiprocessing pipe. Its complete rerun with local worker permission passed. Before the final diagnostic-sink failure regression was added, a separate serial run completed with 530 passed and three skipped in 861.62 seconds. These runs overlap.

The initial local pytest run encountered a Windows temporary-directory permission error; a fresh test directory resolved it. The first complete development run exposed an invalid test-fixture scope (`system`); the correction uses the schema's existing `global` role scope. Production grants and checks were unchanged by that correction. Vitest initially hit a sandbox worker-spawn error and passed with local worker execution enabled. A browser harness attempt appended a second UUID into an occupied filter. The final rehearsal replaced the input selection and verified the matching and nonmatching states.

### Remaining decisions

| Work | Evidence still needed before acceptance |
|---|---|
| Multilingual quality and accessibility | Independent native-speaker labels and disagreement resolution, representative held-out cases, real assistive-technology and device review. |
| Live structured evaluation and ASR | Explicit approval of the bounded proposals, retention, credentials, approved WAV inventory, zero-charge eligibility or an authorized budget. |
| Retrieval and duplicates | Approved model dependencies and downloads, verified offline E5, independent historical review and wider adjudicated matching results. |
| SLA | Operational calendar and adjustment policy, real outcome eligibility and separate assessment of alert usefulness. |
| Checkpointing and telemetry | Dependency approval and SQLite saver close/reopen run, durable ticket and transaction-recovery acceptance, security and privacy review of any external tracing. |
| Infrastructure | Separate PostgreSQL lab and privilege/concurrency validation, hosted CI evidence and explicit deployment review. |

### Reproduce the acceptance lanes

Use a new marked fictional database following the [Phase 10 local startup procedure](PHASE10_VOICE_AND_ACTIONS.md#local-startup). For the automated browser smoke, leave ports 8000, 5173 and 5174 free. The script starts and stops its own services and saves fictional screenshots in the new temporary artifact directory.

```powershell
$runDir = Join-Path $env:TEMP ('phase11-tests-' + [guid]::NewGuid())
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp $runDir -ra
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m ruff check services/api apps/officer-portal/dev
$artifacts = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ('phase11-edge-' + [guid]::NewGuid()))
.\.venv\Scripts\python.exe apps/officer-portal/dev/browser_smoke.py $artifacts.FullName
```

From each portal directory run `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd test` and `npm.cmd run build`. Use the existing prepared dependencies. Check current production composition with `create_app().openapi()["paths"]` in app.main. Tests for case permissions, transfer, audit, uncertainty, checkpoint privacy, trace expiry and correlation reside in [test_casework.py](../services/api/tests/test_casework.py) and [test_workflow.py](../services/api/tests/test_workflow.py). The [evaluation tests](../services/api/tests/test_phase11_evaluation.py) check arithmetic, missing or duplicate observations and reproducibility of the saved result.

The handoff document SAMADHAN_AI_COMPLETE_CONTEXT.md retained SHA-256 `0e3d64f575d67c1c38d6a7d9411d959c72713c8f254f1cb0b7e9c75f1cf18659`. It stays outside the Phase 11 deliverables.
