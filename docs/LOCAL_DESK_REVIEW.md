# Local grievance desk review

## A complaint missing from department queues

The inspected submission was confirmed by its citizen owner. Registration recorded `awaiting_human_review`, no category or department, two unknown privacy flags and zero case review mandates. D002 (Water Supply Department) had no assigned staff. These conditions exclude the case from every ordinary department queue. The prior interface gave the operator no way to discover this state.

### Completing a water case

1. The citizen opens the existing reference in **My dashboard**. Under **Clarify the service needed**, they can select a catalog service and consent to share the department with intake and the selected service with the reviewer. Water services include C003 pipeline leakage, C004 irregular supply and C005 water quality. A report of “water” alone is insufficient to choose among them.
2. The coordinator opens **Initial review**. The inbox requires both configuration and audit authority and shows only the reference, submission time, designation state and any department explicitly shared by the citizen. A case with no referral requires a separately verified basis for the department choice.
3. The local owner provisions a distinct duty reviewer if the department lacks one. Run the following in PowerShell from the product directory. Replace the workspace path and email with the actual designated values. The existing workspace can stay open. A masked local dialog collects and confirms the new password. Provisioning an existing identity fails.

   ```powershell
   .\Start-Samadhan.cmd --data-dir "<existing rehearsal folder>" --provision-reviewer D002 "<new duty reviewer email>"
   ```

4. The coordinator selects that reviewer, acknowledges the two protected-handling permissions, and confirms designation. The server checks department permissions, the citizen referral where present, version and existing mandates. Designation is atomic and audited. The coordinator cannot designate themselves or the complainant. A reviewer who loses their department role loses access. A designation is not a classification or resolution.
5. The designated reviewer opens their **Case queue**, reviews the service basis, and selects **Classify and route**, the verified category, and then **Assign officer**. The assigned officer starts the investigation and records the resolution after verifying the work. An unknown identity-hiding flag continues to withhold the original free text. A structured referral only identifies a service. It conveys no evidence of a completed repair.
6. The citizen sees the responsible department, recorded actions, service target or confirmed clock when available, local notifications and the resolution. Acceptance closes the case. Dispute reopens it. Eligibility for a routine automated service remains a separate policy decision.

### Reading the dashboards

- **Workflow monitor** lists the signed-in officer's retained grievance runs for the selected department. Select a linked case or inspect recorded stages, timestamps, handoffs, outcomes, decision gates and safe errors. Start an actual case workflow by selecting a visible case. Empty lists are expected after restart or the 15-minute retention interval.
- **Department analytics** shows each accessible department's visible workload. The selected department shows statuses, priority, open cases past their recorded deadline, active breach alerts, fully authorized reviewed groups and resolution events by UTC date. Multiple resolutions of one reopened case count as separate events. Unclassified cases contribute to the designated reviewer's workload only. Cases without an established clock do not contribute to past-deadline counts.
- **Administration** resolves department and category codes and subcategories, formats role labels and distinguishes unknown privacy flags from yes/no. Global assignments are included. Configuration authority and case visibility are checked separately.

## Validation and preservation

The existing workspace restarted on the same SQLite file and DPAPI-protected signing key. An all-row fingerprint across pre-existing application tables matched before and after the additive migration to `c1f47a8d2390`. SQLite reported integrity OK and zero foreign-key violations. No test created a citizen, reviewer, decision or grant in the live workspace. The real reference remained pending for a human decision.

The isolated browser journey used freshly generated credentials and separate citizen, coordinator and D002 reviewer accounts. Database verification found C003 in D002, version 6, status closed, both privacy snapshots still unknown, three case-specific grants and exactly five case decisions in order (route, assign, start, resolve, accept). The same fictional rehearsal also contained a separate three-member duplicate group and an active breach alert. API tests cover consent, ownership, scope, stale requests, replay, self-designation, sealed output, audit and post-decision aggregates.

The production OpenAPI method/path set matched the frozen 17 paths and 19 operations. The desk routes are mounted only in the explicitly authenticated loopback lab. The production app gained no officer or review endpoint. The standard launcher, API and portal URLs are documented in [Product readiness](PRODUCT_READINESS.md).

### Final checks

| Check | Observed result |
|---|---|
| Complete Python 3.11 regression | 563 passed, 3 skipped, 0 failures, 0 setup errors. JUnit recorded 566 cases in 1,363 seconds. Two optional NumPy tests skipped because NumPy was absent. One symlink test skipped because Windows did not permit symlink creation. |
| Citizen / officer portal | 24 / 13 tests passed. Both TypeScript checks, ESLint checks and production builds passed. |
| Edge and API | Completed the water referral and case lifecycle, C028 fulfillment, C017 protection, group and breach review. The analytics page displayed one verified group and one active breach alert. The retained-run monitor, directory codes, privacy withholding, tablet/mobile/desktop queue layouts and citizen service target were exercised in the browser. |
| Storage and launch | Alembic detected no schema drift. SQLite integrity and FK checks passed. Both portal proxies and the API returned readiness HTTP 200. Unauthenticated intake, reviewer directory and department totals returned 401. The named complaint matched the live sealed-inbox predicate. |
| Operator setup | Three offline Tk/launcher tests passed. A separate provisioning test created exactly one new D002 department-admin identity in a disposable database. |
| Dependencies and lint | pip check passed. Ruff passed for the backend application, tests, local officer services and launcher tools. |

The local evidence folder adjacent to the worktree is `runtime-review-20261228`. It contains `regression.xml`, per-portal logs, `catalog.json`, the final browser log and fictional screenshots. The live database and its credentials were kept in the original user-profile workspace.

## Organizer requirements checked against the local product

The [original requirement matrix](HACKFUSION_MATRIX.md) identifies the organizer panels and guide clauses. The table below records the current evidence for those clauses. Historical evidence is identified separately from checks repeated for this review.

| Requirement | Current evidence and limitation |
|---|---|
| A1 voice, informal text and three languages | Edge exercised consent, synthetic microphone capture, OS-local English transcription and text fallback. Windows transcribed the generated phrase “The water pipe is leaking” as “The water pipe easily king”. The citizen can edit the transcript. Installed recognizers were en-US and en-GB. Hindi/Marathi speech and fluent conversation remain unverified. |
| A1 extraction, clarification and confirmation | Draft analysis, missing-field questions, preview and confirmation ran in Edge. Added service-specific water vocabulary, spelling-tolerant catalog suggestions and an optional structured referral. Free-form locality and urgency accuracy lack independent evaluation. |
| A2 catalog labels, sensitivity, identity hiding and confidence gates | 30 organizer categories linked to 20 departments. Verified C003 routing after human authorization and C017 review. Unknown flags remained protected through case closure by a human. Model similarity provides an advisory ranking. Autonomous closure has no calibrated model threshold. |
| A3 dense embeddings, top-k history and supporting resolutions | Local sparse historical search ran on 625 eligible synthetic queries. Its relevance proxy uses category agreement. Dense multilingual E5 inference and independently approved historical evidence release remain pending. |
| A4 incident clustering, geography/time and individual identities | Browser inspected one reviewed group of three separate case IDs. The fixture encoder and scoped eligibility checks support this rehearsal. General-purpose duplicate quality and multilingual embeddings remain unverified. |
| A5 historical SLA durations, prediction and alerts | Date arithmetic matched all 496 synthetic records with resolution dates; 304 lacked dates. The browser inspected a real local escalation proposal. Received clocks and active alerts drive analytics. Future breach prediction and calibration remain unmeasured. |
| A6 state changes, assignees and mock integrations | The water workflow committed five human case decisions. Automated C028 fulfillment ran only after a verified transfer. A mock work order and simulated delivery ran. Actual staff assignment requires authorization; general autonomous assignment to directory duty officers remains incomplete. |
| B mock backend and dataset integrity | Browser used FastAPI and SQLite over loopback. The pinned import read 20 departments, 30 categories and 800 synthetic history records and flagged 30 ambiguous automation records. |
| B AI_SYSTEM logging | The browser inspected the organizer-format projection of an actual local advisory audit. Extending that format to every AI tool remains incomplete. |
| C integrated observability, explanation and public link | A real LangGraph run was discovered in the officer monitor and inspected with correlation filtering. Durable human decisions survive restart. The 11-span historical Langfuse pilot was private. The public judging trace remains an approval and submission gate. |
| D citizen chat/tracking and officer decision support | Browser completed guided submission, status tracking and feedback. Ordinary English officer summary and sentiment used the local model; its confidence is uncalibrated. Unrestricted multilingual chat and multilingual officer inference remain incomplete. |
| D duplicate groups and SLA alerts | Real group membership and an actual breach proposal were visible under the correct department. The new analytics is scoped to current permissions. |
| E acceptance, dispute and side effects | Browser accepted the water resolution and C028 service and disputed a separate receipt. Reopening was observed. Local work orders and notifications are simulated. Exhaustive automatic triggers on every transition remain unverified. |
| F no auto-rejection, liability or sensitive closure | C017 stopped for review. The protected intake flow retained privacy through manual resolution. No autonomous repair, rejection or liability finding was asserted. |
| F explainability, data integrity and holistic priority | The monitor exposes safe reason codes and actual tool outcomes. Unknown priority is explicit. The SLA engine supports multiple signals; population-level fairness, causal impact and comprehensive explanation quality have no independent validation. |
| G scoring dimensions | Architecture, inclusion, feasibility, privacy and traceability have local implementation evidence. Judging scores and social impact require independent assessment. |
| H repository, video and trace deliverables | The earlier local judging video and presentation remain in the existing readiness packet. They predate this desk revision. The three required rehearsal scenarios ran again. Publication of this source revision, a public trace link and final submission remain outstanding. |

### Classification evidence

On the 800 imported synthetic organizer examples, exact name matching returned the correct category for 31 and abstained on 769. Catalog phrase matching returned 94 correct and abstained on 706. The spelling-tolerant TF-IDF advisory returned 512 correct, 287 abstentions and one incorrect suggestion. No restricted record escaped mandatory review. These are development-data comparisons. Independent labels, live model evaluation and representative accuracy remain unavailable.

Six additional authored probes exercised the current local catalog. “pipline leakage” produced a pipeline-leakage advisory. “no tap water” and “dirty water” proposed different water services. “water”, “please help” and “pipe leak and exposed wire” abstained in the similarity adapter. All six retained mandatory human review.

### Reproduction

The browser harness uses ports 8290, 5293 and 5294, an isolated Vite cache and a fresh database in the chosen artifact directory. It can run beside the normal launcher. The new API regression is `services/api/tests/test_intake_desk.py`. See [Product readiness](PRODUCT_READINESS.md) for the suite commands. Keep browser profiles, databases and temporary evidence local.

