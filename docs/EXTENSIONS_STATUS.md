# HackFusion extension status

The active implementation is in the separate `feat/hackfusion-extensions` worktree at `D:/HackFusion4.0/Samadhan-AI-extensions`, based on upstream `samadhan-rebuild` at `bbe2f23`. The local recovery branch pointed to the base, and the reported commit `b359558` was unavailable in the local repository. The extension worktree contains the recovered implementation.

| Extension | Working path and evidence | Remaining work |
| --- | --- | --- |
| E1 Live policy updates | Existing category and SLA services retain policy and deadline history. | Organizer V2–V4 packages, runtime activation, and the pothole acceptance run are open. |
| E2 Adversarial inputs | A fictional water complaint with an admin instruction reached human review, retained its content, and could not obtain staff access. The existing authorization logger retained the denial without report text or email. | Review of all indirect retrieval paths against real approved model artifacts remains open. |
| E3 Department tasks | Officer API coverage creates parallel pipe and streetlight work, blocks road work on the pipe prerequisite, stops an unchanged A→B→A hand-off, and keeps resolution blocked until all work finishes. The portal exposes the case task list and personal task queue. | Validate the multi-actor workflow through the browser with real scoped test accounts and confirm the senior officer assignment policy. |
| E4 Field verification | The officer portal compares JPEG and PNG photos locally. The lab API retains both files, byte digests, officer-entered metadata and observations, the case revision, and the audit event. A focused API test covers replay, stale revisions, scope revocation, and download. | Embedded metadata extraction, independent scene or repair classification, and a separate verification approval queue remain open. |
| E5 Connectivity and unanswered requests | The authenticated portal queues confirmations of existing reviewed drafts in the current tab. Refresh and reconnect reuse the same signed preview, and the server enforces one grievance per draft. | Offline authoring before the first server save, closed-tab recovery, guided workflow resumption, reminders, and urgent triage remain open. |
| E6 Recurrence | Department analytics surfaces scoped cases with matching locality, taluka and category, a recorded human resolution between submissions, and a 30-day minimum interval. Direct accepted or pending duplicate pairs are excluded. | Cross-category asset linkage, multi-incident grouping, and historical embedding execution remain open. |
| E7 Reopening and escalation | The casework API already reopens the original case and the SLA service records alerts and escalation reviews. | Durable duty-officer, supervisor and senior reassignment with separate deadlines and final intervention is open. |

## Field-review workflow

Use an isolated officer lab and an ordinary confirmed grievance visible in the officer's department. A staff member with the department update permission can expand **Field photo review**, select two JPEG or PNG files up to 2 MiB each, enter available capture time and locality, and choose **Compare photos**. **Save photos and observations** stores a record. Refresh and sign in again to verify that the record and authenticated downloads persist.

The format and size checks restrict uploads. The server independently compares the original bytes through SHA-256. Brightness similarity, crop candidates, and entered capture metadata are advisory. A saved record always requires human review and grants no authority to change case state. The API returns downloadable bytes as an attachment, and makes case and department privacy checks again on each request. Use fictional photos with no identifying details.

### Lab API additions

- `GET /api/v1/casework/departments/{dep}/cases/{gid}/field-reviews` lists the selected case's review records with limit and offset.
- `POST /api/v1/casework/departments/{dep}/cases/{gid}/field-reviews` saves two encoded photos and observations for a specific case version. Repeating the request UUID with identical content returns the same review. A changed payload or stale case version requires review before submission.
- `GET /api/v1/casework/departments/{dep}/cases/{gid}/field-reviews/{rid}/{before|after}` downloads one authorized photo and records the release.

The field review changes live in `field_reviews.py`, `field_review.py`, `fieldVerification.tsx`, `photoComparison.ts`, and the existing case view and lab router. Migration `c42ba8057d19` adds the review table after task migration `f12c7d080214`. Downgrades refuse to remove retained data.

## Verification

- The unchanged base backend run finished with 593 passed, 4 failed, and 3 skipped on Windows. The four failures reproduced the SQLite 3.38.4 foreign-key error classification issue. The extension branch already contains the targeted fix in `6547a6f`.
- The extension backend regression finished with 601 passed, zero failures, and 3 skipped. Two skips require NumPy, and one requires Windows symlink permissions. The run reported 68 existing SQLAlchemy deprecation warnings.
- Focused field review, department task, recurrence, and grievance schema tests passed together, 33 in total.
- Citizen portal tests passed, 29 in total. Officer portal tests passed, 15 in total. Both portals passed TypeScript, ESLint, and production builds.
- Disposable SQLite upgraded, downgraded both new migrations while empty, then upgraded again. A separate browser fixture with retained photos rejected downgrade and stayed at `c42ba8057d19`. The production OpenAPI inventory remained at 17 paths and 19 operations.
- An isolated Edge rehearsal passed citizen registration, officer review and resolution, citizen dispute, and responsive layouts. It also compared two fictional photos, saved the review, then verified the persisted record after reload and reauthentication. The case with unknown privacy flags excluded the field review panel. The photo test used a separately seeded ordinary case.
- LangGraph checkpoint reconstruction, the authenticated fictional RAG release and withdrawal path, and offline trace projection passed locally. The RAG check uses fixture embeddings. No current external Langfuse trace or real E5 run is established. The reviewed E5 artifacts and isolated runtime are unavailable locally, and the prior private Langfuse pilot is evidence for an older revision.
