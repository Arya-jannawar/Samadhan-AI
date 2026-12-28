# Samadhan AI · Windows judging guide

Local branch `product/judging-readiness` starts at the published revision `b3b0076a7055e1d92d6deba56fced5eb477326cd`. The application uses the existing React/Vite, FastAPI, SQLite, LangGraph, Python 3.11 and Node installations. [Organizer requirement matrix](HACKFUSION_MATRIX.md).

## Start and sign in

Double-click **Start-Samadhan.cmd** in this worktree or run it from PowerShell.

```powershell
.\Start-Samadhan.cmd
```

Wait for **Ready**. Open [Citizen services](http://127.0.0.1:5193) and [Officer workspace](http://127.0.0.1:5194). The API uses loopback port 8190. Ctrl+C stops the services owned by the launcher. The three ports must be available. Dependencies must already exist in the virtual environment and both frontend dependency directories. This workstation reuses the installed environments.

**Citizen.** Choose **Create account**, enter a display name, email and password, then sign in. A full page reload or token expiry requires a new login. Accounts, drafts and cases persist.

**Officer.** With the launcher stopped, use `.\Start-Samadhan.cmd --provision-staff` once. Enter and confirm the password in the masked graphical dialog for `officer@phase9.example.com`. Subsequent starts use the ordinary command. The account receives a departmental role. An empty authorized queue is valid. An owner may explicitly grant initial review of an unassigned fictional case using `--grant-fictional-case REFERENCE`; it accepts only lab cases belonging to the fictional account domain. The scenario command below prepares the judging roles separately.

**Storage.** The default folder is `%LOCALAPPDATA%\SamadhanAI\judging`. A lab marker, launcher lock, migrations, stable database URL and Windows-user-protected DPAPI signing key establish a repeatable setup. Startup verifies readiness through the API and each portal proxy. The SQLite file contains cleartext fictional data and belongs in a private Windows profile. Use a new external folder with `--data-dir` for isolation. The launcher rejects unmarked, nonempty directories.

**Organizer import.** The default lab on this workstation contains 20 departments, 30 categories and 800 synthetic historical grievances. To reproduce the import use `.\Start-Samadhan.cmd --organizer-dir "..\Deatils" --check`. It verifies the exact source files, schemas, keys, privacy and assignments. Thirty historical automation indicators require review. Ingestion alone grants no release authority.

## Authentication diagnosis

The inspected original configuration disabled authentication and had an empty signing secret. Its selected `samadhan.db` had zero tables. A separate `samadhan-demo.db` had migration `174bb971a05d` and zero users. The former demo instructions generated a new database and signing key per launch. These conditions explain unavailable authentication and accounts disappearing between setups. An earlier server on the old ports correctly returned 401 for deliberately invalid credentials. There is insufficient request evidence to identify the cause of one particular earlier user's 401.

## Reproducible judging scenarios

```powershell
.\Start-Samadhan.cmd --new-rehearsal --rehearsal-audit
```

This command creates a **new** folder, imports the organizer batch, opens a masked graphical dialog for two distinct passwords and their confirmations and prints the group, escalation and actual LangGraph run IDs. The optional audit flag explicitly gives the fictional officer global administrator/audit access **in this new rehearsal**. Department/case visibility is checked separately. The account identifiers are `browser@phase9.example.com` and `officer@phase9.example.com`. Use separate browser windows. To resume the same records, use `.\Start-Samadhan.cmd --data-dir "<printed rehearsal folder>"`. The persisted case and action audit survive. The live graph timeline requires a new run after restart.

1. **Intake.** Choose English, हिन्दी or मराठी. Type a fictional report, or consent, record a short phrase, stop, play it back and choose local transcription. Edit and select **Use reviewed transcript** before saving. Recognition uses a matching installed Windows recognizer; only English was available here. Follow the clarification questions, review the structured preview and confirm. The directory suggestion may abstain.
2. **Routine C028.** Open **PHASE11-TRACE-FIXTURE** in citizen tracking. Choose **Report incorrect routing**, select the lighting department printed at startup, preview and confirm. The correction case is **Awaiting human review**. In the **Fictional Civic Services** officer queue open the original lighting complaint. Choose **Transfer**, select the C009 streetlight category in the requested destination and record a version-confirmed decision. Open the correction as its owner. **Resolved** includes the verified transfer and its audit receipt. Accept to close or dispute to reopen. The underlying streetlighting issue stays routed. No physical repair is claimed.
3. **Sensitive C017.** Create a draft with “Fictional harassment report for protected review.” Analyze and start the guided session. Show **Sensitive-case review**. Automatic closure and external processing remain unavailable.
4. **Group and breach.** Open **DEMO-PARK-1** in the lighting department. Select **Duplicate review → Find reviewed groups for this case → View group of 3 cases**. The rehearsal supplies three synthetic incident reports and simulated reviewers; the service checks all three pairs. Histories and deadlines stay separate. In **SLA and escalation**, open the pending proposal or inspect its printed ID. The recorded breach uses a rehearsal clock advanced 15 days.
5. **Officer AI and feedback.** Inspect the ordinary parent before the transfer. Show **AI decision support**, the extractive summary, inferred tone and uncalibrated score. Open **Local case timeline** and filter by the correlation in `scenario.json`. **Case automation audit** shows persisted receipts, tool, timestamp, model and score when available. Separate citizen acceptance/dispute, officer-approved simulated work order and simulated notification journeys are exercised by the browser harness.

**Recording sequence.** Use 25 seconds for problem and intake, 70 for the C028 before/after, 35 for sensitive review, 50 for the group and breach, and 40 for trace, feedback and limitations. Label the fictional records, local inference and simulated clock/delivery on screen. The new local judging video runs 2m15s and concentrates on the required scenarios. The new seven-slide presentation accompanies it. The existing public source, private Langfuse batch and earlier film describe older revisions.

## Agent execution

| Component | Mechanism and boundary |
|---|---|
| Intake and clarification | LangGraph checks actor/resource privacy, then local extraction, missing details, classification and human confirmation. Location, taluka and onset determine follow-ups. Lost sessions can reopen the SQL draft. |
| Category and routing | Authoritative category/subcategory matches and limited English/Hindi/Marathi aliases bind candidate department IDs. An independent local TF-IDF directory ranker uses score and margin to suggest or abstain. The advisory cannot authorize action. |
| Privacy | Both supplied flags, current category, snapshots, department, roles and case mandates control release and writes. Unknown values retain review. |
| Historical RAG | Sealed historical projections, independent approvals, attestation and current authorization precede release. E5 and an approved source generation are unavailable here. Offline historical search reports a category proxy without releasing records. |
| Duplicate review | Current scope, category, time and broad locality constrain pair ranking. Three version-bound fictional projections use a small concept vocabulary in the rehearsal. Other cases lack approved vectors. Group discovery rechecks the complete roster within a transaction. |
| SLA | Imported category days, priority, original department and effective date govern an elapsed-day clock. Severity, urgency, workload and population can inform advisory ranking. An alert/proposal retains human review. |
| Resolution and actions | C028 checks the actual transfer and current eligibility inside the transaction that writes the child decision, audit, history and notification. The separate replacement receipt is a fictional digital service. Work orders and delivery are simulated. |
| Observability | The auditor sees real run events and durable action receipts. The organizer-format projection maps stored SYSTEM to AI_SYSTEM for an allowlist and differentiates inference from deterministic fulfillment. Missing confidence remains absent. |
| Reliability | Intake/classification have a bounded retry. Versioned human approvals, current scope checks and uncertain-write reconciliation protect actions. SQLite stores authoritative state. In-memory LangGraph checkpoints do not survive a server restart. |

See [Local grievance desk review](LOCAL_DESK_REVIEW.md) for sealed intake, department staffing, analytics, trace discovery and current judging limitations.

## Reproduce tests and evaluation

Use the repository root. Set `$env:PYTHONPATH=(Resolve-Path services/api).Path`. Choose a new validation directory on a drive with sufficient space and set TEMP and TMP there. The browser smoke uses a separate set of loopback ports. Tests targeting the normal launcher ports require those ports to be free.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -rs --tb=short --basetemp="$env:TEMP\suite" --junitxml="$env:TEMP\suite.xml"
.\.venv\Scripts\python.exe -B tools\windows_acceptance.py "$env:TEMP\auth.json"
New-Item -ItemType Directory "$env:TEMP\browser"
.\.venv\Scripts\python.exe -B apps\officer-portal\dev\browser_smoke.py "$env:TEMP\browser" "..\Deatils"
.\.venv\Scripts\python.exe -B ..\HackFusion-submission\ci\assert_openapi.py
```

The browser harness creates a new database, provisions random fictional credentials and drives Edge. Set SAMADHAN_TEST_WAV to a synthetic English audio file to exercise actual offline dictation. In each portal run `npm.cmd run test`, `typecheck`, `lint` and `build`. Also run Ruff, pip check and Alembic upgrade/check on a fresh DB. The aggregate evaluation entry point is `apps/officer-portal/dev/evaluate_catalog.py OUTPUT.json` using the authenticated environment returned by `tools/start_local.py:environment(DEFAULT)`. The corpus must have the pinned import checksums. The fixture and latency commands are `python -m services.api.benchmarks.phase11` and `python -m services.api.benchmarks.phase11_performance`.

The private local evidence packet lives under the sibling **HackFusion-submission/product-readiness** folder. Source, media, CI dispatch, public tracing and submission each retain their existing approval boundaries.
