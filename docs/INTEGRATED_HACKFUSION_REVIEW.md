# Integrated HackFusion review

See [the subsequent local multilingual and semantic validation](SEMANTIC_MULTILINGUAL_VALIDATION.md) for the current judging controls, measured language probes and evaluation limits.

Scope: localhost judging on Windows, based on the default-branch merge `6b32825329676b133b4f8a382edd43954cfe312d` and the preserved product workspace. The [original matrix](HACKFUSION_MATRIX.md) identifies the organizer panel and guide clause for each row. The private evidence folder contains fingerprints for 19 supplied source materials. [Rehearsal instructions](DEMO_SCRIPT.md).

| Organizer requirement | Classification | Result and remaining condition |
|---|---|---|
| A1 “Voice & text intake handling informal, colloquial complaints” | Partially implemented | Editable English transcript observed in Edge from a synthetic microphone. One five-word utterance had two word errors. Natural speech remains unevaluated. |
| A1 “Fluent support for Marathi, Hindi, and English” | Partially implemented | Nine authored text probes include English, Hindi, Marathi and code mixing. Local clarification uses an installed matching voice. Only en-US and en-GB recognizers are installed. No fluent-language performance claim. |
| A1 “Extracts structured payload: Category, Description, Location, Urgency, & Missing Details” | Partially implemented | Draft analysis and preview worked in Edge. Explicit onset accepts a valid labeled ISO date. Location, urgency and ambiguity still require citizen clarification. |
| A1 “Citizen confirmation gate before final ticket submission” | Fully implemented and validated | Actual registration required citizen preview/confirmation. Fixed optional questions hiding the confirmation control. Version/owner checks also apply on the guided path. |
| A2 “Grievance Category Master Sheet strictly enforced as ground truth” | Fully implemented and validated | 20 department and 30 category records used in the marked lab. C003 routing, C017 human review and C028 transfer exercised. C028 covers a routing correction only. |
| A2 “Autonomous evaluation of Sensitive & Identity-Hiding policy flags” and “Sensitive cases must NEVER be auto-closed” | Fully implemented and validated | Both flags and unknown policy hold protected cases. Owner requires ordinary verified policy even for the three literal provider fixtures. Restricted cases escaped mandatory review in 0 of 127 synthetic cases. |
| A2 “Confidence threshold gating for automatic decisions” | Partially implemented | Low-margin proposals abstain. No calibrated probability or independent threshold evaluation. A score alone cannot close a case. |
| A3 “Dense semantic vector embeddings of inbound complaints” and “Top-k similarity retrieval from the Mock Grievance History dataset” | Partially implemented | Chronological exact cosine in a 30-axis catalog concept space improved same-category proxy P@3 from 0.8320 to 0.8789. Neural multilingual E5 and human relevance evaluation remain gated. |
| A3 “Synthesizes past resolutions and precedents as supporting context”; evidence rationale for agents/reviewers | Blocked by external authorization | Release requires current authorization, independent approval and attestation. No organizer precedent was approved for disclosure or used as authoritative proof in the demo. |
| A4 “Multi-factor clustering: semantic embeddings + geographic location + time window” | Partially implemented | Three version-bound, roster-scoped grievances used real stored text, multilingual concept vectors and human pair decisions. Independent positive and difficult negative labels are unavailable. |
| A4 “Preserves unique tracking reference numbers for every citizen”; “Zero silent drops” | Fully implemented and validated | Three accepted pairs produced one reviewed group. Separate case references, versions and clocks remained available. |
| A5 “Analyzes historical resolution durations against configured department SLAs” | Partially implemented | 496 dated outcomes checked, 304 undated separated. Temporal category baseline did not improve on global breach prediction. |
| A5 “Identifies tickets at high risk of deadline breach or chronic recurrence”; preventative alerts and bottleneck insights | Partially implemented | Edge observed one active breach and a scoped escalation proposal. Recurrence detection and preventative lead time lack independent validation. |
| A6 “Executes state changes directly in the mock database/backend” | Fully implemented and validated | The C028 transfer and fulfillment, ordinary investigation/resolution, and acceptance/dispute changed database records. |
| A6 “Autonomous assignment to designated department assignees” | Partially implemented | A directory-grounded proposal assists routing. A designated human authorizes routing and individual assignment. Autonomous assignment to a staff member is unverified. |
| A6 mock webhooks/workflows; simulated channels including email/WhatsApp | Simulated | Human-approved actions exercise the local outbox. External notifications and work orders are simulated. |
| B “No CMS Provided”, “Full Agent Interaction” and guide §6 own mock backend | Fully implemented and validated | React portals, authenticated FastAPI, controlled graph tools and SQLite backed the Edge journeys. The default API inventory was checked separately. |
| B/guide §§1–4.1 three datasets; validate keys, types and referential integrity | Fully implemented and validated | Local synthetic imports checked against source fingerprints and relational contracts. Historical records are restricted to the marked environment. |
| B “Mandatory AI_SYSTEM Actor Logging”; guide §4.8 actor/time/model/confidence/tool/record/rule/summary | Partially implemented | Scoped organizer projection reports AI_SYSTEM for allowlisted autonomous actions. The persistent general audit retains SYSTEM/HUMAN. Universal coverage of the organizer schema remains open. |
| C “Integrated Observability Platform” and “Live Trace Link”; guide §7 hand-offs, tool calls, retrieved IDs, outputs, confidence, gates, timestamps, action results | Blocked by external authorization | Local monitor verified. Previous private pilot had 11 owner-verified spans. No public trace or new transmission is approved. |
| C explain why auto-resolution was approved/rejected | Partially implemented | The monitor exposes actual recorded stages, tool outcomes, elapsed time and execution type. The policy display preserves unknown flags and verified fulfillment. Coverage across all future actions remains unverified. |
| D / guide §8 “Working chat-based grievance submission and tracking interface” | Partially implemented | The chat composer, clarification, preview, registration and tracking are connected and exercised in Edge. Free conversation across languages remains limited. |
| D / §8 officer/admin “queue, AI summary, sentiment, confidence and policy-gate reason” | Partially implemented | Officer desk showed a local extractive summary, negative tone and uncalibrated score for the ordinary English case. Sensitive advisory withheld. Generalized multilingual quality is unmeasured. |
| D “Duplicate groups and SLA/escalation alerts visible in the admin view” | Fully implemented and validated | The officer department dashboard showed one reviewed group and one active breach alert from the isolated rehearsal database. |
| E “Citizen must be able to accept or dispute a resolution; a dispute reopens the case automatically” | Fully implemented and validated | The citizen accepted the C028 outcome and disputed the separate replacement receipt. Case states changed to closed/reopened. |
| E mock work-order/escalation trigger on routing, resolution or escalation | Partially implemented | Approval, outbox and escalation were exercised locally. Automatic triggers on all possible transitions remain unverified. |
| F “No Automated Rejections or Liability”, no sensitive closure | Fully implemented and validated | Physical grievances require human resolution. Sensitive cases and uncertain policy are protected. No automated rejection or liability action was demonstrated. |
| F “Full Explainability” and “No Fabricated Truths” | Partially implemented | The case view identifies actual model and policy outcomes. Local graph and tool records provide limited safe evidence. Model accuracy is uncalibrated. |
| F “Holistic Priority Scoring” | Partially implemented | The heuristic uses multiple risk signals and reports missing inputs. A fair or calibrated ranking across populations has not been established. |
| G seven scoring dimensions | Partially implemented | The working rehearsal supplies evidence for the seven judging dimensions. Scores and impact are organizer decisions. |
| H / guide §8 “GitHub repository with clean code and README for the mock APIs” | Blocked by external authorization | The public repository contains the previous published work. The integrated tree is local and awaits owner approval for candidate publication. |
| H “Demo Video (2 to 5 minutes)”, auto-resolved routine, sensitive retained, duplicate or escalation | Partially implemented | Earlier 2m15s media covers the older interface. Three scenarios ran in the integrated UI; the current script and screenshots are available. Current-revision video and owner approval remain outstanding. |
| H “Observability Public Link” | Blocked by external authorization | A public observability URL remains outstanding. Sharing a fictional-only trace requires separate approval. |

## Submission and optional features

The submission panel also calls for the organizer-format presentation/PDF and accessible judging links. The supplied slide templates and earlier media predate this integration. A final populated deck, signed-out access to approved media and the public trace, and external submission still require verification. No external submission occurred.

Department analytics and visual timelines are implemented locally. GIS heatmaps, image verification, cross-citizen satisfaction analytics and incident trend prediction are not implemented. Staff provisioning is available to the owner. No new reviewer was designated for the existing water case. Native-speaker review, accessibility testing with assistive technology, and real-device Hindi/Marathi dictation remain pending.

## Integration and architecture

The preserved product tree at `b3b0076a7055e1d92d6deba56fced5eb477326cd` held 59 local changed or untracked source files. PR #5 introduced eight commits touching 47 paths, with changes to the citizen chat, both portal styles, the policy panel, test tooling, structured provider integration, Linux lab and demo instructions. The upstream merge added 2,697 lines and removed 1,555. All five PR heads were fetched; the remote review found no open PR. The new integration branch contains the local work on top of the published merge. No changes were committed or pushed. The former product directory is still available for comparison.

Ten paths needed manual integration across the README, citizen intake/dashboard/voice, officer lab, app, intelligence, styling and traces, and casework API. Kept the upstream civic design and chat while restoring local workflow controls and access checks. Two default-production provider endpoints moved into the isolated lab. Upstream's unknown-policy fixture exception was removed at the owner's direction. Upstream provider selection was made request-local for correct audit attribution. Only the two approved lockfile font archives were downloaded and integrity-checked. Both portals reuse the existing installed toolchain.

The citizen owns a versioned draft. Local extraction and directory-based scoring can propose a category or abstain. Privacy checks use current catalog flags. An unclassified case enters the sealed coordinator inbox. Only a separately authorized and designated department reviewer can open the case within the applicable privacy restrictions. Department routing, assignment, investigation and resolution are versioned operations. The citizen can accept or dispute a resolution.

The local LangGraph runner links actual intake, policy, tool and human-decision events to an authorized case. Actions recheck scope, version and approval. Graph interruptions use a bounded in-memory checkpoint with sanitized state; the business records and audit events are durable in SQLite. Restart validates account and case continuity. Resuming a lost in-memory graph after process restart and cross-worker exactly-once execution remain unsupported. Historical retrieval, duplicate assessment, SLA and simulated notifications operate through separately scoped services. A single successful graph run does not demonstrate that every service ran.

## Reproducing and interpreting the measurements

Use a newly marked fictional rehearsal with the organizer directory imported locally. The Windows judging guide describes fixture setup. Run the adjacent evaluation script with the same local lab environment and a path outside the checkout for its JSON output. Read-only organizer results require matching dataset checksums. The report records category-level precision, recall, F1, a confusion matrix, adjudication status and abstentions. The private evidence directory beside this checkout holds the run JSON, XML, source hashes and screenshots. Do not publish that directory wholesale.

| Measure | Result | Scope |
|---|---|---|
| Classification and routing | Exact category name 31/800, alias matcher 94/800, directory TF-IDF 517/800. TF-IDF category and department accuracy 64.625%, macro F1 0.7369, 282 abstentions and one incorrect proposal. Local classification latency P50 2.47 ms, P95 3.77 ms. | Supplied synthetic data with supplied labels. The nine authored multilingual probes exercise branches; no independent real-world holdout is available. |
| Historical search | Sparse P@3 / R@3 / MRR@3 of 0.8320 / 0.3827 / 0.9488. Catalog concepts yielded 0.8789 / 0.4374 / 0.9739. | 625 chronological queries. Same-category proxy labels do not establish relevance or resolution quality. No organizer record released. |
| Duplicates | Three accepted pairs, one authorized three-member group. | Scripted positive rehearsal decisions. Independent precision, recall and F1 unavailable. |
| Deadline and risk | 496/496 dated outcomes matched arithmetic, 304 undated. Among 97 later completed cases there were 60 breaches. Category Brier score 0.23705 and global 0.23671. | Category history showed no improvement over the global baseline. 38 cases censored in this split. Current priority remains advisory. |
| Speech | English synthetic microphone utterance: WER 2/5, CER 6/26. | One sentence. Windows provides English recognizers only. Natural speech, Hindi and Marathi WER/CER remain unmeasured. |

Only independently reviewed consented speech, difficult incident pairs, relevant precedents and unseen multilingual complaints can close the quality-evaluation gaps. External model use, additional language resources, E5 weights and provider or trace transmission require a newly bounded authorization. The coded provider projection contains too little natural-language content to evaluate comprehension.

## Final local validation, 28 December 2026

| Check | Final result |
|---|---|
| Full Python 3.11.9 regression | One run, 577 collected, 574 passed, three skipped, zero failures and zero errors in 845.671 seconds. Two optional NumPy cases skipped because NumPy is absent. One symlink case skipped because this Windows session could not create symlinks. No overlapping runs were counted. |
| Citizen and officer portals | 24 citizen and 13 officer tests passed. Both TypeScript checks, ESLint checks and production builds passed. Ruff and pip check passed. |
| Contracts and database | Exact frozen method/path set matched 17 paths and 19 operations. The nullable onset-date response change is described in API_CONTRACTS.md. Empty database upgraded to c1f47a8d2390; Alembic detected no schema drift. Integrity and foreign keys passed on the preserved database. |
| Edge journeys | D002/C003 referral through investigation, resolution and citizen acceptance; C028 actual transfer and fulfillment; C017 restricted review; separate receipt dispute; reviewed duplicate group and SLA breach; responsive desk, actual workflow stages and correlation filtering. |
| Restart and authentication | Disposable restart retained token, draft, citizen/staff login and enforced denials. Three graphical password dialog tests passed. The integrated services then started on the existing marked workspace. Logical records across all 46 tables and the DPAPI-protected key matched before and after. Both portal pages and all three readiness endpoints returned HTTP 200; unauthenticated initial review returned 401. |
| Baseline comparison | Earlier interrupted integration runs are diagnostic only. The final regression supplies the complete result. Earlier hosted CI results apply to their tested published commits. |

Evidence filenames: release-regression.xml, citizen-final-test.log, officer-release-test.log, release-browser.log, intelligence.json, speech-result.json, case-group-results.json, restart-fixture.json, running-services.json, restart-before.json, restart-after.json, openapi.log and source-inventory.json. They are stored locally in the sibling Samadhan-AI-integration-6b32825-evidence directory. The inventory enumerates upstream changes, original unpublished changes and the integrated delta, with SHA-256 fingerprints for files present on disk.

For later restarts of this same workspace, run the following from **this integration checkout** after its current supervisor stops:

```powershell
.\Start-Samadhan.cmd --data-dir "$env:LOCALAPPDATA\SamadhanAI\rehearsal-b_hs9esv"
```

The existing citizen water case still has no category, department, known privacy flags or reviewer mandate. The marked workspace has zero D002 department role assignments. The [sealed referral and reviewer designation procedure](LOCAL_DESK_REVIEW.md) supplies the authorized next step. The named case was observed read-only; it was never used for the fictional rehearsal.
