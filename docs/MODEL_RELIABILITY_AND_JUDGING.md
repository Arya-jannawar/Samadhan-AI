# Model reliability and HackFusion judging

## Decisions and measured behavior

All model runs used the pinned CPU workers in the network-isolated Windows pilot. The officer can request an advisory only for an approved fixture. The citizen can edit a fixture transcript. Real case routing, human review, citizen confirmation and historical release retain their existing authorization requirements.

The prior Qwen prompt offered English subcategories and accepted any ordinary catalog ID. A valid ID did not establish semantic support. The new prompt includes existing multilingual aliases from the directory, requires the reported fault to match, and explicitly permits ambiguity. The lexical comparison normalizes Unicode to NFC and collapses whitespace. Extraction retains the original source for span checks. The grammar now permits an onset only when the date parser supports it and withholds locality unless independently established. In an intermediate English run the model offered “water pipe” as a location and simultaneously asked for the location. The grammar now prevents that conflict. Schema validation and the field-policy check still apply after decoding.

The E5 catalog pilot encodes all 25 ordinary subcategory names as passages and each approved utterance as a query. It requires cosine of at least 0.85 and a lead of at least 0.02 over the next category. The lexical pilot uses the existing catalog feature extractor and its 0.30 minimum and 0.08 lead on the ordinary catalog. It is a catalog comparison, distinct from the separately recorded full-directory deterministic baseline. A Qwen suggestion needs at least one supporting comparison and no contrary qualifying comparison. An invalid proposal or lack of agreement yields human review. Neither score is calibrated. These thresholds are provisional engineering choices.

| Fixture | Raw Qwen | Lexical | E5 decision (nearest ID, lead) | Final suggestion | WER before / after | CER before / after | Cold seconds Qwen / E5 / Whisper |
|---|---|---|---|---|---|---|---|
| en | C003 | C003 | C003 (C003, 0.070) | C003 | 0.0% / 0.0% | 0.0% / 0.0% | 11.0 / 15.6 / 10.4 |
| hi | C004 | abstain | abstain (C004, 0.002) | abstain | 50.0% / 50.0% | 28.1% / 28.1% | 16.1 / 28.6 / 10.4 |
| mr | C003 | C003 | abstain (C004, 0.019) | C003 | 240.0% / 120.0% | 151.5% / 54.5% | 18.5 / 19.5 / 29.9 |
| mixed | C003 | abstain | abstain (C003, 0.018) | abstain | 87.5% / 62.5% | 58.8% / 52.9% | 20.5 / 19.9 / 26.4 |

The original Qwen categories in this order were C003, C005, C007 and C003. The recorded full-directory deterministic run proposed C003 for English and Marathi and abstained for Hindi and code-mixed. These four inputs are translations or variants of one incident. Agreement measures and engineering regression outcomes cannot establish accuracy or macro F1.

## Voice findings

Every approved source was mono, signed 16-bit PCM at 22.05 kHz and passed its individual SHA-256 check. The worker resampled to 16 kHz. Peak normalization up to 2× offered no consistent benefit and remains experimental. Forcing Hindi on the code-mixed recording increased WER to 100%. Automatic language selection with greedy decoding returned a better technical result on that recording. Marathi had an immediately repeated clause. Retrying with greedy decoding on that signal reduced word errors from 12 to 6, at the cost of a second cold process. The text path and editable original-language transcript remain available. Language choice, peak normalization and decoding were explored on these same recordings. Script choice, voice quality and acoustic-model limitations cannot be separated using four synthetic utterances. No new model was acquired.

## Retrieval and incident comparison

On the five authored positive queries, a 0.85 cosine floor after department and category filtering preserved MRR@3 of 1.000. Precision@3 fell from 0.533 to 0.467 and recall@3 from 1.000 to 0.900. The three queries without eligible relevant evidence now return empty lists, compared with three lists containing candidates previously. The sparse baseline on these positive queries was 0.533 precision, 1.000 recall and 0.867 MRR. Precision uses a fixed denominator of three even in small scopes. Both the misses and the abstentions matter. Provenance and source digests remain checked. No resolution was released.

The six cross-language comparisons of the pipe incident produced candidates only in compatible time and locality conditions. On the separately permitted water-supply stress checks, the W1/W2 paraphrases scored 0.903 with the same stipulated location and time. W1/W3 described different faults but scored even higher, 0.918. Both pairs would enter human review. This hard negative demonstrates that ordinary category, place and cosine similarity do not prove common incident identity. No automatic grouping or transfer of ownership occurs. These are authored semantic contrasts without independently verified incident membership.

## Independent evaluation

No adjudicated packet or consented natural-speech set was available. The 30 proposed cases retain pending labels. Independent reviewers must supply language-specific expected categories, matched relevance judgements and incident membership, plus consent and transcripts for natural audio. Freeze the evaluation split and select thresholds and decoder settings on separate development data before estimating independent accuracy, macro F1, duplicate precision/recall, retrieval relevance or natural-speech WER/CER. Organizer historical records and citizen grievances were excluded from these model calls.

## Organizer clauses and submission checklist

The table covers all 33 organizer clauses. Browser evidence applies to the fictional rehearsal. Statistical quality, publication, reviewer decisions and organizer scoring have separate evidence requirements.

| Clause | Status | Evidence or outstanding condition |
|---|---|---|
| A1 “Voice & text intake handling informal, colloquial complaints” | Partially implemented | Editable Whisper output; four synthetic-language probes. Natural speech and fluency remain unverified. |
| A1 “Fluent support for Marathi, Hindi, and English” | Partially implemented | Editable Whisper output; four synthetic-language probes. Natural speech and fluency remain unverified. |
| A1 “Extracts structured payload: Category, Description, Location, Urgency, & Missing Details” | Partially implemented | Source-constrained extraction and missing-field questions; independent slot quality is unknown. |
| A1 “Citizen confirmation gate before final ticket submission” | Fully implemented and validated | Citizen preview, confirmation and registration exercised in the lifecycle journey. |
| A2 “Grievance Category Master Sheet strictly enforced as ground truth” | Fully implemented and validated | Rehearsal loaded 20 departments and 30 categories. C003 routing observed. |
| A2 “Autonomous evaluation of Sensitive & Identity-Hiding policy flags” and “Sensitive cases must NEVER be auto-closed” | Fully implemented and validated | C017 stayed on the sensitive path. No sensitive content entered the model fixtures. |
| A2 “Confidence threshold gating for automatic decisions” | Partially implemented | Catalog concurrence and abstention enforced in the pilot. Independent calibration is outstanding. |
| A3 “Dense semantic vector embeddings of inbound complaints” and “Top-k similarity retrieval from the Mock Grievance History dataset” | Partially implemented | Scoped fictional E5 search now abstains on three unsupported queries. Organizer-history release remains gated. |
| A3 “Synthesizes past resolutions and precedents as supporting context”; evidence rationale for agents/reviewers | Blocked by external authorization | Fictional source receipts and actual authorized prior resolutions are distinct. Independent release and attestation are outstanding. |
| A4 “Multi-factor clustering: semantic embeddings + geographic location + time window” | Partially implemented | Cross-language pairs, contextual exclusions and a same-service hard negative evaluated. Same-context false candidates remain possible. |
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
| H “Demo Video (2 to 5 minutes)”, auto-resolved routine, sensitive retained, duplicate or escalation | Partially implemented | Local current-revision captioned video and judging deck prepared for review. Public artifact URLs need owner approval. |
| H “Observability Public Link” | Blocked by external authorization | Public trace sharing and external submission require separate owner authorization. |

Public repository: [Samadhan-AI](https://github.com/Arya-jannawar/Samadhan-AI). The new local changes have no published revision. A current public trace URL, hosted video/presentation URLs and external submission remain pending. The local media and trace candidate are in the private reliability-judging folder beside this checkout.


## Reproduction and evidence

Use the pinned Python 3.11 product environment from the checkout root. Set PYTHONPATH to the checkout and services/api. The owner-approved CPU pilot requires at least 4 GiB available RAM and 8 GiB free disk. Run tools/prepare_semantic_worker.py to stage and recheck both closed rosters, then tools/measure_multilingual_pilot.py with a new output directory, and tools/semantic_pilot.py for retrieval and duplicate comparisons. Each native process exits before another model runs. The model IDs, input hashes, native timings, process memory, raw proposals and transcripts are in the local JSON records.

The sealed E5 catalog roster SHA-256 is `ecec72db160e44a1a3ca1bef4aaa13b83ecbea3d042b136682c6371774721592`. The portal service accepts only enumerated fixtures and languages. The isolated route check verified seven denial cases including absent authentication, a citizen accessing officer semantics, mismatched fixtures, extra text, unsupported language and missing consent. Neither arbitrary text nor a denied request starts a model process. The API and both proxies returned 401 for unauthenticated semantic requests. The production inventory still matches all 17 paths and 19 operations.

Local evidence: paired model observations (local evidence packet), threshold and duplicate measurements (local evidence packet), portal model journey (local evidence packet), scenario journey (local evidence packet), database and restart checks (local evidence packet), and exact judging trace approval scope (local evidence packet). Local data, evidence, model files and private traces remain outside the public repository.


### Local judging deliverables

- Captioned scenario film, 2 minutes 32 seconds (local evidence packet). Current isolated Edge scenario footage plus three stills from actual authenticated model runs. The film is silent. Both notifications and external effects are simulated.
- Nine-slide judging presentation (local evidence packet) and film transcript (local evidence packet).
- The signed-in journey exercised the C028 correction after verified transfer, mandatory C017 review, retained duplicate identities, SLA escalation, citizen acceptance and reopening. The four-span trace proposal covers a separate ordinary fictional workflow on the current source. No public judging URL exists for it yet.

## Final regression and restart

One complete Python 3.11 regression against the final implementation passed 593 tests, with 3 skips, zero failures and zero setup errors in 843.31 seconds. Skips cover Windows symlink creation and two optional NumPy comparisons in the product environment. Citizen tests passed 24/24 and officer tests passed 13/13. Both TypeScript checks, ESLint checks, production builds, Ruff, pip check and whitespace checks passed. Both portals were restarted with the existing data directory. All 46 tables and the sealed signing key matched the initial fingerprints, and all three readiness endpoints returned HTTP 200.

Complete regression XML (local evidence packet) · Submission checklist (local evidence packet)
