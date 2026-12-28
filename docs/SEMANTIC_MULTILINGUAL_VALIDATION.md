# Semantic and multilingual judging validation

This local review builds on commit b8ab718a131196a41a51b8ec03d35dd2eeac0a27 and the previous 587-pass backend run. The original judging clauses and source materials are indexed in [the integrated HackFusion review](INTEGRATED_HACKFUSION_REVIEW.md). The approved fixture controls appear in the authenticated Windows lab, separately from operational intake and routing.

## Evaluation authority

The owner approved four exact fictional pipe-leak sentences (English, Hindi, Marathi and Hindi–English) and local synthetic recordings of those sentences. The Hindi, Marathi and mixed fixtures use the isolated espeakng-loader 0.2.4 wheel (SHA-256 41f1e08ac9deda2efd1ea9de0b81dab9f5ae3c4b24284f76533d0a7b1dd7abd7). These four inputs share one incident family. Repeated executions and translations cannot supply independent sample size. WER and CER on their synthesizer text can assess technical transcription only. Normalize both strings with NFC, case folding and collapsed whitespace; retain punctuation and compare Unicode code points for CER.

The earlier independent review packet contains 30 proposals. The owner confirmed that no further adjudicated packet is available. Independent classification accuracy and macro F1, independent relevance, duplicate precision/recall/F1, and natural-speech WER/CER are unavailable. No human sign-off was supplied. No operational citizen text or audio entered these runs.

## E5 environment and evidence boundary

The owner approved runtime-only wheel lock SHA-256 1cde4ec043a5f02514d865844089d799fb587746912c84b65afaf86673bff7e5. Its 45 pinned Windows wheels are a dependency-closed subset of the previous 68. Pytest is absent in the isolated interpreter. The host regression environment remains separate. The lock and wheel inventory were cross-checked, wheel hashes verified, current PyPI version metadata checked, and the installed runtime dependencies checked inside the worker. The cited pytest advisory affects the prior pin; its package is excluded from E5 inference. This is a dependency disposition, not a general security certification. [GitHub advisory](https://github.com/advisories/GHSA-6w46-j5rx-g56g)

A fresh Python 3.11 process in a Windows AppContainer ran with zero capabilities. An ordinary control connected to the test listener and the restricted Python process could not. A write attempt in its staged code/runtime root was denied. Only the six previously pinned model/tokenizer files at revision 614241f622f53c4eeff9890bdc4f31cfecc418b3 may load. The worker checks the approved projection roster before encoding, uses offline Hugging Face settings, disables remote code and telemetry, runs on CPU, and exits after each batch.

The owner approved the fictional retrieval corpus at SHA-256 fcb11566f460a079fd6a05e3d076bb789487add5ed16b1ceba2a91ce61212ea0. Only W1–W3, D1, L1–L2 and eight query projections enter the retrieval test. The revoked, restricted and unverified-resolution passages are excluded before encoding. Four additional approved incident projections supply six pair comparisons. The complete encoder input is bound to SHA-256 4885741abc34953ab572cda53a59e9a5497f56b506f296da7584c4e0a73d4455.

Historical search uses the application’s sealed SQLite vector generation, exact cosine search, department/category filters and source digests. Source IDs returned to the officer are fictional candidate references. Operational historical evidence still requires a verified resolution, independent approval and current authorization. No historical resolution is released by this lab. The duplicate service scores actual E5 vectors under stipulated same-area, different-area and late-arrival conditions. Independent duplicate labels and naturally observed incident locations are absent. No grievance is merged or closed.

## Local judging procedure

1. Sign in to the Windows officer portal with an authorized departmental account. In **Local intake demonstration**, select the fixture language and run the model. The category is advisory; the responsible department comes from the category directory. Unsupported places and onsets are withheld. The displayed follow-up question uses the selected language and the fields still missing after validation.
2. Use **Inspect fictional semantic results**. Inspect scoped source IDs, cosine scores, source fingerprints and the context-dependent incident comparisons. A similarity score does not establish that two reports concern the same incident.
3. In the citizen dashboard choose a fixture language and use **Transcribe the fictional recording**. Edit the returned text. This action never opens the microphone, registers a grievance or changes its owner.
4. To reproduce the technical measurements, run tools/measure_multilingual_pilot.py with a fresh output directory and tools/semantic_pilot.py in the approved Windows lab environment. Set PYTHONPATH to the checkout and services/api. The local staging utilities, AppContainer and 4 GiB preflight are required. Keep the approved E5 runtime, six model files and digested roster outside Git.

## Measured language probes

Each row represents one sentence, one Qwen cold process and one Whisper cold process. A validated proposal passed schema and policy checks. Semantic correctness still needs a reviewer. Elapsed times include process startup and loading. Memory is peak working set, rounded to MiB.

| Input | Qwen category / department | Deterministic category | Qwen seconds / MiB | Whisper seconds / MiB | Word edits / words | Character edits / characters |
|---|---|---|---|---|---|---|
| English | C003 / D002 | C003 | 7.05 / 1731 | 11.42 / 767 | 0/5 | 0/26 |
| Hindi | C005 / D002 | Abstained | 9.28 / 1732 | 12.64 / 768 | 4/8 | 9/32 |
| Marathi | C007 / D003 | C003 | 9.45 / 1732 | 13.50 / 769 | 12/5 | 50/33 |
| Hindi–English | C003 / D002 | Abstained | 7.77 / 1731 | 20.22 / 768 | 7/8 | 20/34 |

Qwen proposed three different categories for variants of the same incident. For Marathi, the proposed department also differed. All four proposals require confirmation. The Marathi transcription repeated words, so insertions produced a WER above 100%. The code-mixed transcription was English and lost much of the source meaning. Preserve editable transcripts and the text path. None of the four speech outputs establishes natural-speech accuracy.

## Regression

The complete Python 3.11 run passed 590 tests in 610.55 seconds, with zero failures or setup errors. The three skips concern Windows symlink creation and two optional NumPy comparisons in the product environment. The separate E5 interpreter has its own dependencies. The citizen suite passed 24 tests and the officer suite passed 13. Both TypeScript checks, lint checks and production builds passed. Ruff, product pip check and the exact production OpenAPI inventory (17 paths, 19 operations) passed.

## Organizer requirements cross-check

The original 33-clause assessment and organizer source index remain in the integrated review. This table distinguishes newly exercised behavior from retained evidence and outstanding delivery requirements.

| Clause | Status | Evidence for this revision or retained limitation |
|---|---|---|
| A1 “Voice & text intake handling informal, colloquial complaints” | Partially implemented | Browser typed submission and editable English OS dictation exercised. Whisper technical measurements above. |
| A1 “Fluent support for Marathi, Hindi, and English” | Partially implemented | Four scripted language probes. Fluency and natural voice quality remain unmeasured. |
| A1 “Extracts structured payload: Category, Description, Location, Urgency, & Missing Details” | Partially implemented | Four schema-validated proposals with missing place and onset. Urgency still requires review. |
| A1 “Citizen confirmation gate before final ticket submission” | Fully implemented and validated | Citizen preview, confirmation and registration exercised in the lifecycle journey. |
| A2 “Grievance Category Master Sheet strictly enforced as ground truth” | Fully implemented and validated | Rehearsal loaded 20 departments and 30 categories. C003 routing observed. |
| A2 “Autonomous evaluation of Sensitive & Identity-Hiding policy flags” and “Sensitive cases must NEVER be auto-closed” | Fully implemented and validated | C017 stayed on the sensitive path. No sensitive content entered the model fixtures. |
| A2 “Confidence threshold gating for automatic decisions” | Partially implemented | Qwen category disagreement and deterministic abstentions observed. Threshold calibration unavailable. |
| A3 “Dense semantic vector embeddings of inbound complaints” and “Top-k similarity retrieval from the Mock Grievance History dataset” | Partially implemented | Genuine E5 is limited to individually authorized fictional projections. Organizer history has no new release authorization. |
| A3 “Synthesizes past resolutions and precedents as supporting context”; evidence rationale for agents/reviewers | Blocked by external authorization | Fictional source receipts and actual authorized prior resolutions are distinct. Independent release and attestation are outstanding. |
| A4 “Multi-factor clustering: semantic embeddings + geographic location + time window” | Partially implemented | Location and time are controlled test conditions. Independent cross-language incident groups are unavailable. |
| A4 “Preserves unique tracking reference numbers for every citizen”; “Zero silent drops” | Fully implemented and validated | Three-member reviewed group retained the individual records in the browser rehearsal. |
| A5 “Analyzes historical resolution durations against configured department SLAs” | Partially implemented | Prior chronological cohort evidence retained. No independent improvement demonstrated in this review. |
| A5 “Identifies tickets at high risk of deadline breach or chronic recurrence”; preventative alerts and bottleneck insights | Partially implemented | One active breach alert in the test portal. Predictive quality remains unestablished. |
| A6 “Executes state changes directly in the mock database/backend” | Fully implemented and validated | C028 transfer, assignment, investigation and resolution exercised in isolated application state. |
| A6 “Autonomous assignment to designated department assignees” | Partially implemented | Human designation and assignment observed. General autonomous assignment remains partial. |
| A6 mock webhooks/workflows; simulated channels including email/WhatsApp | Simulated | Rehearsal used local simulated effects. No channel delivery receipt is claimed. |
| B “No CMS Provided”, “Full Agent Interaction” and guide §6 own mock backend | Fully implemented and validated | Actual API and SQLite state changes underlie both browser journeys. |
| B/guide §§1–4.1 three datasets; validate keys, types and referential integrity | Fully implemented and validated | Catalog load and validation confirmed for the organizer-supplied synthetic rehearsal data. |
| B “Mandatory AI_SYSTEM Actor Logging”; guide §4.8 actor/time/model/confidence/tool/record/rule/summary | Partially implemented | Prior audit coverage and regression retained. The lab model metrics apply only to bounded pilot invocations. |
| C “Integrated Observability Platform” and “Live Trace Link”; guide §7 hand-offs, tool calls, retrieved IDs, outputs, confidence, gates, timestamps, action results | Blocked by external authorization | Previously verified private judging traces remain private. Public URL outstanding. |
| C explain why auto-resolution was approved/rejected | Partially implemented | C028 transfer and sensitive-case hold exercised. Reason coverage remains bounded by implemented policies. |
| D / guide §8 “Working chat-based grievance submission and tracking interface” | Partially implemented | Citizen draft, human review, status and resolution acceptance exercised. No open-ended multilingual quality claim. |
| D / §8 officer/admin “queue, AI summary, sentiment, confidence and policy-gate reason” | Partially implemented | Officer case view produced a local summary and uncalibrated sentiment evidence. The Qwen fixture is a separate advisory. |
| D “Duplicate groups and SLA/escalation alerts visible in the admin view” | Fully implemented and validated | A verified group and one active breach alert rendered in departmental analytics. |
| E “Citizen must be able to accept or dispute a resolution; a dispute reopens the case automatically” | Fully implemented and validated | Acceptance and dispute/reopening both exercised. |
| E mock work-order/escalation trigger on routing, resolution or escalation | Partially implemented | Local escalation and outbox workflows retained. All-transition coverage remains incomplete. |
| F “No Automated Rejections or Liability”, no sensitive closure | Fully implemented and validated | C017 human review and separate authorized routine transfer observed. |
| F “Full Explainability” and “No Fabricated Truths” | Partially implemented | Actual workflow runs and correlation filter exercised. Semantic similarity and model advisories require interpretation. |
| F “Holistic Priority Scoring” | Partially implemented | Heuristic priority retains previous evidence. Population fairness and calibrated risks remain unmeasured. |
| G seven scoring dimensions | Partially implemented | Dimension mapping carried forward. Organizer scoring and real-world impact remain unverified. |
| H / guide §8 “GitHub repository with clean code and README for the mock APIs” | Blocked by external authorization | The local revision has no new publication authorization. |
| H “Demo Video (2 to 5 minutes)”, auto-resolved routine, sensitive retained, duplicate or escalation | Partially implemented | Three required scenarios rehearsed. A current approved 2–5 minute recording is outstanding. |
| H “Observability Public Link” | Blocked by external authorization | Public trace sharing and external submission require separate owner authorization. |

## E5 retrieval and incident results

The isolated worker encoded six approved passages, eight queries and four incident projections into normalized 384-dimensional vectors. Whole-process elapsed time was 28.23 s, including 26.60 s for imports and verified model loading. Peak working set was 1,382 MiB. The four incidents took 90 ms to encode, the passage batch 37 ms and the eight queries 80 ms. The host verifies all model paths through the volume root before launch. Inside the AppContainer the same checks cover every directory and file beneath the volume root. This preserves the operating-system denial of access to drive-root metadata.

| Retrieval method | Positive queries | Precision@3 | Recall@3 | MRR@3 |
|---|---:|---:|---:|---:|
| Scoped lexical baseline | 5 | 0.5333 | 1.0000 | 0.8667 |
| Scoped E5 exact cosine | 5 | 0.5333 | 1.0000 | 1.0000 |

The denominator for precision is three even when a scope contains fewer than three sources. The other three queries had no eligible labelled match. E5 returned ordinary scoped candidates for all three, so rankings alone cannot support abstention or evidence release. Zero resolutions were released. Scores come from authored relevance expectations in a small, filtered corpus.

For all six language pairs, cosine ranged from 0.8528 to 0.9690. With the same stipulated category and locality and a one-day interval, the duplicate service returned candidate scores from 0.9195 to 0.9718. Changing the locality withheld all six candidates. Moving the later report outside the policy window also withheld all six. These controlled comparisons do not measure duplicate precision or recall on distinct real incidents.

A second isolated run on the restaged final worker returned identical rankings, source digests, cosine values and duplicate decisions. It took 15.56 s including 14.07 s of initialization, with a peak working set of 1,381 MiB. Timing varies with host load and filesystem caching.

## Browser and persistence verification

The isolated Edge rehearsal exercised submission, C003/D002 water routing, assignment, investigation, resolution, acceptance, the C028 transfer, the C017 sensitive gate, receipt dispute/reopening, a three-member group, SLA escalation and the officer analytics display. A separate signed-in browser journey invoked Marathi Qwen and viewed E5 source references in the officer portal, then invoked code-mixed Whisper and inspected its editable text in the citizen portal. Both journeys used separate fictional databases. The OS-local English dictation control and the Whisper fixture control are different paths.

The restarted API and both local portal proxies returned HTTP 200 for readiness, and both portal home pages returned HTML. An unauthenticated request to the semantic route returned HTTP 401 on all three listeners. A separate API policy check exercised seven denied requests, including citizen access to officer semantics, mismatched fixture/task, unknown language, free text and missing consent. All returned their expected 401, 403 or 422 without invoking a model subprocess. All 46 table contents and the sealed signing key matched the pre-restart fingerprints. SQLite integrity and foreign-key checks passed at Alembic revision `c1f47a8d2390`.

### Local evidence

The adjacent private evidence directory contains the four Qwen/Whisper result pairs (local evidence packet), deterministic comparison (local evidence packet), E5 final results (local evidence packet), worker isolation checks (local evidence packet), browser pilot log (local evidence packet), lifecycle log (local evidence packet) and restart verification (local evidence packet). The final full regression record is semantic-final.xml (local evidence packet).
