# Phase 11 evaluation and observability

The [final review and seven approval decisions](PHASE11_FINAL_REVIEW.md) supersede the earlier regression and candidate counts below.

**Readiness decision.** The offline prototype is ready for owner review and separately authorized evaluation pilots. Genuine model quality, durable recovery, hosted CI and production acceptance remain open. This report reconciles the original master brief with the earlier offline delivery. The [requirement ledger](phase11/master-requirements.json) preserves the individual requirements, their context, classifications and section evidence.

## Repository and input provenance

Original attachment SHA-256: `d1dd9ba4bcba1f70b838d0ce5ac5daada5cb5a73bef99d34408b2585b331df33`. Local and live target refs matched `7fdcdc2b7a412eea49b6b58cd9e5d3d3a5e473bd` on samadhan-rebuild. The GitHub query found zero open PRs targeting this branch. The last three commits are by Arya-jannawar. Existing trace work and the separate context handoff were preserved. Phase 10 recorded 526 backend passes and three skips. The local participant guide and team problem statement identify synthetic 20/30/800 inventories, independent privacy checks, multilingual assistance and fictional routing. This review accessed the guides and existing lab plans without importing organizer CSVs or starting model/database labs.

Intel Core Ultra 5 125H, installed memory 15.43 GiB, Windows 11 Home build 26300, D: free 110.59 GiB at preflight. A subsequent available-memory reading during regression was 1.49 GiB. This leaves the PostgreSQL and E5 resource gates open. The approved environment includes Python 3.11.9, FastAPI 0.168.5, SQLAlchemy 2.1.10, HTTPX 0.29.0, Pydantic 2.14.4, LangGraph 1.3.6/checkpoint 4.4.2, Node 24.11.1 and npm 11.6.2. The existing project manifests, constraints and lockfiles govern installation. No new dependencies were installed.

## All 25 section decisions

| § | Requirement | Classification | Evidence or outstanding boundary |
|---:|---|---|---|
| 1 | Repository and resource preflight | Implemented and validated | Live ref, contributor review, Git state, resources, guides, prior lab plans and fingerprints. |
| 2 | External provider proposals | Implemented and validated | Separate model, cost, rate, data and privacy budgets. Account controls require owner confirmation. |
| 3 | Evaluation data integrity | Partially implemented | Frozen digest, language roster, review metadata and exact normalized leakage checks. Human identity verification, semantic overlap review and new held-out data remain open. |
| 4 | Genuine LLM evaluation | Blocked by approval or resources | Single-case harness validates the structured result, agreements, usage, failure and timing on an injected transport. Zero live calls or human clarification-relevance scores. |
| 5 | Classification | Partially implemented | Six fictional cases scored overall and by language, including confusion matrix and per-class F1. Trusted operational directory and independently reviewed sensitive cases unavailable. |
| 6 | Genuine speech evaluation | Blocked by approval or resources | Bound WAV, consent, field and locality checks, word/character error counts and timing. Zero externally approved clips. |
| 7 | Historical RAG | Partially implemented | Receipt-backed release, withdrawal, scope and exact search tested. Genuine E5 and independent semantic relevance pending. |
| 8 | Duplicates | Partially implemented | Pairwise precision, recall, F1, FPR, FNR and review fraction on controlled pairs. Independent difficult-negative incident labels pending. |
| 9 | SLA | Partially implemented | Deadline accuracy, breach counts, cohort and escalation service regressions. Operational ranking and fairness validation pending. |
| 10 | Langfuse proposal | Implemented and validated | Official SDK/HTTP, hosted and self-hosted options reviewed below. Zero-network projection tested; hosted behavior pending. |
| 11 | Privacy-safe telemetry | Partially implemented | Typed events, opaque run and correlation, node/agent, handoff, errors, fixed codes and diagnostic failure isolation. No genuine model usage represented as a local event. |
| 12 | Trace dashboard | Partially implemented | Existing real browser trace, scoped authorization, filters, timing, interrupts, loading/empty/error and execution modes. Live model/export scenarios remain gated. |
| 13 | Durable SQLite checkpoints | Blocked by approval or resources | Declared compatibility and exact wheel identities reviewed. Memory rehearsal passes. Durable reopen, process restart and multi-worker business resume remain unvalidated. |
| 14 | Security | Partially implemented | [Control assessment](SECURITY_ASSESSMENT.md), regression and new origin preflight check. Deployment ingress and full transitive security review remain open. |
| 15 | Performance | Implemented and validated | [Measured local lanes](PERFORMANCE_REPORT.md) include API, SQL, graph, vector search, pair, SLA, JS/CSS, CPU and peak memory. No provider latency claim. |
| 16 | Accessibility/localization | Partially implemented | Keyboard, focus outline, reduced-motion emulation, sampled contrast, viewport and language controls. Residual English UI, native-speaker and assistive-technology review remain open. |
| 17 | Evaluation reporting | Implemented and validated | JSON with denominators, confusion, language-level results, comparator and unavailable observations. No fabricated confidence or human decisions. |
| 18 | Hosted CI | Implemented but not validated | Config and individual jobs checked locally. Hosted execution has not been triggered. |
| 19 | PostgreSQL preparation | Partially implemented | [Privilege, contention and recovery plan](SECURITY_ASSESSMENT.md#postgresql-acceptance-preparation). Execution and provisioning remain gated. |
| 20 | Complete regression | Implemented and validated | Final measurements and source fingerprints below. Optional skips remain explicit. |
| 21 | Production isolation | Implemented and validated | Standard factory has 17 citizen/auth/health paths; experimental services remain isolated. |
| 22 | Documentation | Implemented and validated | Four required documents, existing project records, assurance report and evidence inventory. |
| 23 | Restrictions | Implemented and validated | No installs, inference, model downloads, external tracing, organizer import, real dispatch, provisioning, spend or deployment. Read-only public research, Git/PR inspection and requested npm advisory checks only. |
| 24 | Git coordination | Implemented and validated | Unstaged work preserved. HEAD and index checked. Owner retains publication. |
| 25 | Final acceptance report | Implemented and validated | This report and linked evidence identify fulfilled work, blocked outcomes, local startup, exact file inventory and release decisions. |

## Earlier two-group regression and reconciliation evidence

The complete Python 3.11.9 regression collected **539 distinct cases** on the final source. The first pass returned 535 passed, three skipped and one setup error. The Alembic subprocess for `test_invalid_question_answer_and_state` exited during migration of a fresh fixture. The preserved database passed SQLite integrity checking at revision `439d4e1f51a7`. The entire clarification module passed on immediate isolated retry (4/4). Across distinct cases the final outcomes are **536 passed, three skipped, zero still failing**. The first-pass setup failure remains unexplained. The skips were two optional NumPy tests and one Windows symlink test. The 68 warnings concerned an existing SQLAlchemy deprecation. Focused checks passed 7/7 separately. [Machine-readable validation](phase11/validation.json)

The citizen suite passed **24/24** and the officer suite **13/13**. Both portals passed TypeScript, ESLint and production builds. Both npm audits reported zero known vulnerabilities. Ruff and pip check passed. Disposable SQLite upgraded to head, passed the migration check, downgraded to base, upgraded again and passed the check at `b1ae729cf830`. The in-process memory saver recovered its review interrupt after rebuilding the graph. Edge exercised case lifecycle, recorded timeline, correlation match/miss, keyboard focus and reduced motion. The production route inventory remained at 17 paths. Hosted CI was not run.

| Measured outcome | Fixture result | Evaluation population |
|---|---:|---|
| Classification accuracy and macro F1 | 4/6 and 0.6556 | Six fictional cases, two per language |
| Automation coverage and selective accuracy | 3/6 and 3/3 | Deterministic intake |
| Retrieval MRR and recall@2 | 0.60 and 0.60 | Five positive queries; one additional expected abstention |
| Duplicate precision, recall and F1 | 1.0 each | Three positive and three negative fictional pairs |
| SLA agreement | 6/6 | Two breaches, zero missed breaches and zero false alarms |
| Genuine LLM, speech and E5 | Zero evaluated | No approved independent data or external runs |

The [full scoring output](phase11/evaluation.json) includes per-language results and the fixed comparator. [Benchmark measurements](PERFORMANCE_REPORT.md) and the [security and accessibility assessment](SECURITY_ASSESSMENT.md) detail the resource bounds and remaining gaps.

At the end of the earlier reconciliation there were 26 tracked modifications and 28 untracked files. The [inventory](phase11/changed-files.json) retains the original 53 Phase 11 publication candidates and the separately preserved context document. Initial and final HEAD matched the published baseline, with no staged paths. Index SHA-256 remained `63f61709c6eb030611fc1dbe51033d2e7ab17407efde81a0022cb6f11cb96bd3`. The initial source fingerprint was `193dcad9e3aa441c908fda11918101a9692e3585c6dd90c3dc2f3623e172a424`. Across 216 source, test and configuration files the pre- and post-regression fingerprint was `68e954234d231fd2238385f0bce75d54f0f0a536ff533f2724af427266630982`. Tracked diff whitespace and unpublished Phase 11 text-file whitespace checks passed.

**Next decision.** Arya can review the unpublished engineering candidate. Before an external pilot, obtain independent human review and freeze the permitted input roster, confirm resources or account privacy and billing controls, then approve the exact individual proposal below. The subsequent single-process regression and retained fixture investigation are recorded in the final review. Production acceptance and Phase 12 remain pending.

## Approval register

The [evaluation methodology](EVALUATION_METHODOLOGY.md) specifies provenance, exact candidate inputs, independent review, failure handling, environment variables and limits. Each decision requires separate owner approval.

| Scope | Proposed ceiling | Outstanding decision |
|---|---|---|
| Groq GPT-OSS 20B | Three requests, 12,000 total input and 3,000 output tokens. USD 0.00312 at list price. | Only three existing fictional projections qualify for consideration. Verify account controls and token bounds; authorized spend USD 0. |
| Whisper Large V3 Turbo | Three individually approved WAVs, 90 seconds total. USD 0.001 nominal list-price maximum. | No approved audio inventory or external consent. |
| Multilingual E5 | One CPU run, nine fictional documents, up to eleven fictional queries. USD 0 cloud. | Pinned artifacts, corrected lock, OS egress denial, resource and data gates. |
| SQLite saver | Three pinned Windows AMD64 wheels, 352,111 compressed bytes. | Isolated clone of reviewed environment only. Native compatibility, disk behavior and business recovery require testing. |
| Langfuse | Zero new packages or network operations for local preparation. Future pilot at most three fictional runs × eight spans in one batch. | Confirm project, region, deletion, quota and USD 0 budget. No public trace URL. |
| PostgreSQL | One disposable target plus a separate restore target. | Resource and privilege review before provisioning. |

### Durable saver proposal

PyPI metadata for langgraph-checkpoint-sqlite 3.2.0 requires Python >=3.11, langgraph-checkpoint >=4.3.1,<5, meteorjson >=3.13.0, aiosqlite >=0.20 and sqlite-vec >=0.1.6. Python 3.11.9, checkpoint 4.4.2 and meteorjson 3.13.0 satisfy the installed part of that constraint. All three candidate version records had zero published vulnerability entries when inspected. This verifies declared compatibility only. [Saver](https://pypi.org/pypi/langgraph-checkpoint-sqlite/3.2.0/json) · [aiosqlite](https://pypi.org/pypi/aiosqlite/0.22.1/json) · [sqlite-vec](https://pypi.org/pypi/sqlite-vec/0.1.9/json)

Proposed wheel lock for a disposable copy of the prepared environment:

```text
langgraph-checkpoint-sqlite==3.2.0 --hash=sha256:0b55d2023e513b7999d52190af083006e382d522404fcf68b9f41891ca13aede
aiosqlite==0.22.1 --hash=sha256:21c002eb13823fad740196c5a2e9d8e62f6243bd9e7e4a1f87fb5e44ecb4fceb
sqlite-vec==0.1.9 --hash=sha256:4a28dc12fa4b53d7b1dced22da2488fade444e96b5d16fd2d698cd670675cf32
```

Wheel lengths respectively 41,902, 17,405 and 292,804 bytes. Installed/native footprint remains unmeasured. Only after approval, use the disposable interpreter:

```powershell
python -m pip install --no-index --no-deps --only-binary=:all: --require-hashes --find-links <verified-wheelhouse> -r <approved-three-wheel-lock>
python -m pip check
python -m services.api.benchmarks.checkpoint_rehearsal sqlite
```

Create a new private checkpoint file independent of SQL business authority. Start new threads there; expire existing in-memory threads normally. Persist actor, case, source department, expected version, expiry, terminal state and single-use ticket revision. Keep the strict serializer, use compare-and-swap ticket consumption and verify the current SQL scope on resume. Require crash, two-process contention, cleanup and receipt reconciliation evidence before factory activation. The proposed lab needs no destructive Alembic migration.

### Langfuse integration decision

The existing HTTP adapter calls Groq; no HTTP trace exporter is mounted. The I/O-free prepare_span function takes an allowlisted Event, uses its run UUID as trace ID and node as agent/span name, requires a nonzero span ID, checks timestamps and emits an OTLP JSON envelope. It supplies no credentials, raw inputs, outputs, or hidden model content. Local SQL audit remains authoritative. A configured provider indicates configuration only.

The smallest future exporter could use the existing HTTPX against a fixed approved Langfuse project endpoint /api/public/otel/v1/traces with the version-4 ingestion header, zero redirects, no automatic retry and one bounded reviewed payload. Local preparation needs no exporter or SDK. Langfuse recommends its SDK for full Python instrumentation. SDK 5.3.0 has a 713,944-byte wheel, depends on HTTPX, Pydantic, OpenTelemetry SDK/exporter and others, and constrains packaging to <27. The reviewed environment has packaging 26.4, which satisfies that upper bound. Full transitive compatibility has not been resolved. Zero advisories were listed on this SDK version; transitives and installed size remain unverified. [OTLP](https://langfuse.com/integrations/native/opentelemetry) · [SDK](https://langfuse.com/docs/observability/sdk/overview) · [Metadata](https://pypi.org/pypi/langfuse/5.3.0/json)

Hobby lists 50,000 units/month and 30 days of data access. Access duration alone does not determine deletion. Require confirmed retention, region, billing and quota. Vendor self-host example recommends 4 cores, 16 GiB RAM and 100 GiB disk, with about 980 MB of compressed images including ClickHouse, PostgreSQL and Redis. This laptop's installed memory is below the example VM recommendation. Neither option was provisioned. [Pricing](https://langfuse.com/pricing) · [Self-host sizing](https://langfuse.com/self-hosting/deployment/docker-compose)

## Reproduction and publication

Use the [disposable lab recipe](PHASE10_VOICE_AND_ACTIONS.md#local-startup), then the [auditor setup and trace switch](PHASE11_ASSURANCE.md#officer-agent-trace-dashboard). The standard app has no evaluation router. Start with the [methodology](EVALUATION_METHODOLOGY.md), [performance measurements](PERFORMANCE_REPORT.md) and [security assessment](SECURITY_ASSESSMENT.md).

For Arya only, after reviewing the [changed-file inventory](phase11/changed-files.json) and verifying baseline, paths and index again:

```powershell
$paths = (Get-Content -Raw docs/phase11/changed-files.json | ConvertFrom-Json).publication_paths
git add -- $paths
git diff --cached --check
git diff --cached --stat
git commit -m "Complete Phase 11 offline evaluation and assurance"
git push origin HEAD:refs/heads/samadhan-rebuild
```

No Git write was executed. The untracked context handoff is excluded from the proposed path list.
