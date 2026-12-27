# Phase 10 voice and controlled actions

## Acceptance decision

Offline engineering only. The owner approved the disabled Groq integration and offline tests with existing packages. No inference, account probes, real microphone access, telephone calls, installation, paid activity, external delivery, tracing, organizer import, PostgreSQL or deployment took place. The mock transport tests verify contracts and failure behavior. They provide no model accuracy, latency, transcription quality or language-quality evidence.

## Repository and requirements

On 27 December 2026 the live default and samadhan-rebuild refs were e278c6f113d953f430108780f5b100a53dc63bb3. The clean local branch already included Arya's df3086b46f57d8fffef2d26eb9b8b1496f8fa3aa, one commit ahead. Its tree was b5aa45bd71ffdeeca84dc835ed38548bc451303f and the initial index SHA-256 was 52EEB997D291050ECF00B5E49EE0E4A280A7A783EBEB1958057D39954098C76F. Both advertised PR tips were already ancestors, including #1 eda10943 (RAG and evidence) and #2 7a33d757 (HackFusion kickoff and CI). No missing branch changes required synchronization.

The participant Dataset Guide and team submission call for three-language intake, mandatory sensitivity and identity-hiding checks, human review for uncertainty, and mock routing. The lab retains the existing FastAPI and LangGraph architecture. The local commit supplied 29 Phase 10 files including the migration, both interfaces and offline test harness. The follow-up changes harden those paths and add a separately constructed HTTP evaluation adapter.

## Approved provider and dependencies

Python 3.11.9, existing HTTPX 0.29.0 from the development environment, Pydantic 2.14.4, existing LangGraph workflow extra and Node 24.11.1. Zero additional installed bytes. No SDK, browser cloud recognition, model download or dependency change. HTTPX is a development dependency. A separate packaging review is necessary before server distribution. The [HTTPX advisory page](https://github.com/encode/httpx/security/advisories) listed no published advisories at review. [Pydantic advisories](https://github.com/pydantic/pydantic/security/advisories) include validation issues, including [a v1 extra-data issue](https://github.com/pydantic/pydantic/security/advisories/GHSA-r49w-vh47-r4hf). Use v2 strict models, forbid unknown keys and bound response sizes. pip check confirms dependency consistency only. A complete transitive security review remains open.

| Candidate | Published contract and example limits | Decision |
| --- | --- | --- |
| Groq [openai/gpt-oss-20b](https://console.groq.com/docs/model/openai/gpt-oss-20b) | [Strict JSON Schema](https://console.groq.com/docs/structured-outputs), USD 0.17 input and 0.36 output per million tokens. Published free plan 10 requests/min, 100/day, 8k tokens/min, 200k/day. | Approved for offline integration only |
| Groq [whisper-large-v3-turbo](https://console.groq.com/docs/speech-to-text) | Multilingual transcription, USD 0.04/audio hour. Published free plan 10 requests/min, 100/day, 1,800 audio seconds/hour and 7,200/day. | Approved for offline integration with pre-reviewed WAV only |
| [Gemini gemini-3.5-flash-lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite) | Structured output, listed free tier and USD 0.30 input / 2.50 output per million standard tokens. [Project limits](https://ai.google.dev/gemini-api/docs/rate-limits) vary. [Unpaid terms](https://ai.google.dev/gemini-api/terms) can allow product improvement and human review. | Unapproved alternative, no fallback |
| [Twilio India voice](https://www.twilio.com/en-us/voice/pricing/in) | Published toll-free inbound USD 0.3041/min plus USD 20/month. Outbound mobile USD 0.0496/min. No free entitlement assumed. | Isolated simulation only |

These are documentation observations, not quotes for this account. Check [current limits](https://console.groq.com/docs/rate-limits), billing, supported regions, exact model access and model retirement before requesting authorization. [Groq retention](https://console.groq.com/docs/your-data) allows monitoring logs for up to 30 days with legal exceptions. Verify organization controls, processing location and retention agreement before any live evaluation. Do not assume zero retention. [Whisper language codes](https://github.com/openai/whisper/blob/main/whisper/tokenizer.py) include en, hi and mr. Support for a code does not establish usable transcription or code-mixed text performance.

## Data flow and provider boundaries

* Normal intake runs local extraction and SQL-backed questions. The existing StateGraph rechecks the owner, draft version, current category, responsible department and both independent SQL flags. Unknown policy or classification interrupts for review. The lab's GroqLabProvider accepts only injected HTTPX MockTransport. GroqEvaluationProvider uses the fixed Groq HTTPS host, with no redirects, environment proxies or automatic HTTP retries. Only explicit construction plus local GROQ_API_KEY and SAMADHAN_GROQ_EVALUATION=approved can configure that adapter. **Leave both unset.** No application factory creates it. Configuration is not a live health check.
* POST /openai/v1/chat/completions uses a strict schema. The three exact fictional water statements in test_phase10_boundaries.py map to a single issue code. Only language, bounded issue and missing-field codes or trusted category and department UUIDs enter the request. Arbitrary text, including appended instructions, fails closed. No addresses, names, history, SQL or model tools are supplied. A response must have a bounded summary, matching issue and ordered missing fields, a question tied to the first missing field when applicable, a valid paired proposal or null IDs and an allowlisted reason. Model text stays outside the checkpoints and citizen messages. No calibrated confidence exists, so provider classifications go to review. This narrow projection cannot establish general natural-language extraction or semantic classification quality.
* Requests use an eight-second HTTPX phase timeout, a 32 KiB body limit, optional request UUID, one attempt, and sanitized errors for missing credentials, 404, 429, invalid output and transport failures. The graph retains its bounded execution, versioned resume, human interrupts and citizen confirmation. A provider response cannot write a case or approve a tool.
* The citizen portal supports en/hi/mr recording, consent, cancellation, timer, local replay, edit and text fallback. MediaRecorder clips stay in memory and are discarded on cancellation or context change. Browser recording stops at approximately 30 seconds, subject to browser timer scheduling. Browser speech synthesis reads fixed guidance on demand, with stop and mute. Only voices reporting localService and matching the language are selected. OS behavior and voice availability vary. No offline guarantee is made.
* GET /api/v1/voice/drafts/{draft}/eligibility and POST /api/v1/voice/drafts/{draft}/transcript require authenticated ownership and current eligible version. Transcription additionally needs X-Audio-Consent set to explicit, a server-selected exact fixture and validated mono PCM16 WAV at 16, 24, 44.1 or 48 kHz, at most 30 seconds and 2,880,044 bytes. Headers and length are checked independently of MIME. The adapter uses multipart /openai/v1/audio/transcriptions. Consent cannot clear either privacy flag. Unknown spoken content cannot safely be classified before upload, so arbitrary microphone recordings have no external path. No raw audio archive or transcript log is created. Editing and choosing text precede server preview and separate confirmation.
* TelephoneSession is an unmounted, limited form-event simulator using [Twilio legacy signature semantics](https://www.twilio.com/docs/usage/security), a configured URL, trusted identity binding independent of caller ID, ordered events, expiry, language selection, handoff and termination. It does not ingest media. A future media adapter must enforce the same eligibility policy. Full vendor signature support, duplicate handling across processes, retention, consent, call provisioning and real handoff are unverified.

## Controlled operations

The local lab mounts /api/v1/automation. For a department case use /departments/{department}/cases/{case} under that prefix.

| Operation | Enforcement and evidence |
| --- | --- |
| GET case, POST /proposals, POST /proposals/{proposal} | Scoped suggestions and proposals for route, assign, start, resolve and work_order. Request UUID binds actor, version, target and case. Same actor must explicitly approve or reject. Permissions, current scope, mandates, assignment, target and lifecycle are checked again under the SQLite write lock. No independent second reviewer is implied. |
| GET /requests/{request_id} | Read the actor-scoped retained state after a lost acknowledgement. A pending record is awaiting_approval. Approval, business mutation and audit finalize atomically to succeeded or rejected. Exceptions roll back. Uncertainty blocks further UI writes pending reconciliation. No blind replay. |
| Simulated work order | Only the assigned officer in progress can approve. The finalized proposal yields a typed receipt with grievance, department, request, correlation, audit and a fixed inspection description. Duplicate live or successful orders for the same version are blocked. No contractor, status change or physical completion. |
| Existing workflow gates | Registration uses the citizen preview token and expected version. Classification review uses human routing. Duplicate decisions and SLA escalation retain their existing service permissions and proposal versions. No model-selected generic dispatch endpoint. |
| GET /mine/{case}/notifications under the automation prefix | Owner-scoped last 25 events. Officer views are scoped to department. Events cover registration, routing, assignment, resolution submission and acceptance, reopening and approved escalation. Registration before routing can be citizen-only with no department delivery target. |
| POST /notifications/{event}/simulate under the case | Department management authority required. One event per request, at most three attempts. HMAC-SHA256 signs canonical JSON with schema_version, event_id, event_type, timestamp and correlation_id. No grievance narrative, contact or destination URL. The receiver only accepts the fixed in-process destination and rejects altered payloads and completed event replays. A failed attempt is retained. No external delivery claim. |

The lab-only outbox switch is request-scoped. Event insertion shares the business transaction. Unique kind and source prevent duplicate enqueue. Revision b1ae729cf830 follows c91e5a20d4f7 and retains action_proposals, notification_outbox and mock_delivery_attempts. SQLite triggers prevent deletion and protect finalized records. Populated tables block downgrade. Production OpenAPI excludes voice and automation. PostgreSQL trigger behavior and concurrency remain unvalidated.

## Local startup

Use existing installations. In PowerShell terminal 1 from the repository root, use a new marked temporary database.

```powershell
Set-Location 'D:\HackFusion 4\Samadhan-AI'
$env:SAMADHAN_OFFICER_LAB = Join-Path $env:TEMP ('samadhan-officer-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $env:SAMADHAN_OFFICER_LAB | Out-Null
New-Item -ItemType File -Path (Join-Path $env:SAMADHAN_OFFICER_LAB '.fictional-lab') | Out-Null
$env:SAMADHAN_DATABASE_URL = 'sqlite:///' + (Join-Path $env:SAMADHAN_OFFICER_LAB 'fictional.sqlite').Replace('\','/')
$env:SAMADHAN_AUTH_ENABLED = 'true'
$env:SAMADHAN_JWT_SECRET = .\.venv\Scripts\python.exe -c "import base64,secrets;print(base64.b64encode(secrets.token_bytes(48)).decode())"
$env:PYTHONPATH = (Resolve-Path 'services/api').Path
.\.venv\Scripts\python.exe -m alembic upgrade head
if ($LASTEXITCODE) { throw 'Migration failed' }
.\.venv\Scripts\python.exe apps/officer-portal/dev/fictional_authority.py --create-fictional-staff
if ($LASTEXITCODE) { throw 'Fictional setup failed' }
$apiProcess = Start-Process .\.venv\Scripts\python.exe -ArgumentList '-m uvicorn officer_lab:create_officer_lab --factory --app-dir apps/officer-portal/dev --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log' -PassThru -WindowStyle Hidden
```

In a second terminal from the repository root run the citizen portal.

```powershell
$env:VITE_PHASE10_LAB='true'
$env:VITE_CASEWORK_ENABLED='true'
$env:VITE_WORKFLOW_ENABLED='true'
Set-Location apps/citizen-portal
npm.cmd run dev
```

Use http://127.0.0.1:5173 with a fictional @phase9.example.com citizen. Confirm a fictional preview and use the resulting reference in terminal 1.

```powershell
.\.venv\Scripts\python.exe apps/officer-portal/dev/fictional_authority.py --grant-fictional-case <fictional-reference>
```

In a third terminal from the repository root, start the officer portal at http://127.0.0.1:5174.

```powershell
$env:VITE_PHASE10_LAB='true'
Set-Location apps/officer-portal
npm.cmd run dev
```

Use the locally created fictional staff account. Route, assign and start work. Propose and approve a simulated inspection, simulate delivery, then exercise the existing resolution flow. Stop both Vite processes with Ctrl+C and run `Stop-Process -Id $apiProcess.Id` in terminal 1. For an automated isolated run with all three ports free, use the following instead of starting those servers manually.

```powershell
$lab = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
.\.venv\Scripts\python.exe apps/officer-portal/dev/browser_smoke.py $lab.FullName
```

## Validation record

| Check | Observed result |
| --- | --- |
| Python 3.11.9 regression | 505 passed, 3 skipped, 0 failed in 28m 19s. Two optional NumPy skips and one Windows symlink skip. 68 SQLAlchemy Result.tuples() deprecation warnings at generation_authority.py line 82. This run collected 508 tests before the additional cases were added. |
| Final focused regression | 56 passed including 40 Phase 10 and 16 LangGraph cases, one existing SQLAlchemy warning. Includes intercepted HTTPX, multilingual clarification and classification review, malformed output, injection, both flags, consent, replay, scope, audit rollback, lost commit acknowledgement and retention. Final collection counted 529 tests. The runs overlap and do not represent a single 529-test run. |
| SQLite | One head. Disposable upgrade, alembic check, empty downgrade to c91e5a20d4f7, re-upgrade and check passed. Populated downgrade and deletion rejected. |
| Citizen and officer | 24 and 10 tests passed respectively. Both type checks, ESLint and production builds passed. Bundler directive warnings observed. Both npm audits reported zero vulnerabilities. |
| Static checks | Ruff, pip check and whitespace checks passed. Direct production OpenAPI inspection found 17 paths and no experimental operations. |
| Edge on loopback | Real browser with fictional accounts and disposable SQLite. Consent-disabled recording control and text fallback, draft analysis, preview, registration, route, assignment, investigation, approved simulated work order, simulated delivery, resolution and citizen acceptance passed. No microphone or live speech. |
| Evaluation scope | Three language fixtures tested with fictional responses. Edited transcript transfer and playback controls tested with browser mocks. No live model evaluation, recording-to-transcript E2E, pronunciation, semantic relevance or external service metrics. |

The production gates include live account and cost approval, verified privacy and retention controls, wider reviewed projections, multilingual human evaluation, a safe pre-transcription policy or approved local recognizer, real device testing, cross-process recovery and PostgreSQL review. Production routers, historical release, external tracing and all real dispatch remain closed. Phase 11 has not started. Offline contracts are available for planning after owner acceptance.

## Exact inventory and owner publication

Already in local df3086b relative to the published baseline, 29 files.

```text
apps/citizen-portal/src/api.ts
apps/citizen-portal/src/intake.tsx
apps/citizen-portal/src/notifications.tsx
apps/citizen-portal/src/resolutions.tsx
apps/citizen-portal/src/test/voice.test.tsx
apps/citizen-portal/src/voice.tsx
apps/officer-portal/dev/browser_smoke.py
apps/officer-portal/dev/officer_lab.py
apps/officer-portal/src/automation.tsx
apps/officer-portal/src/cases.tsx
apps/officer-portal/src/test/officer.test.tsx
services/api/alembic/versions/b1ae729cf830_isolated_actions.py
services/api/app/api/v1/actions.py
services/api/app/api/v1/voice.py
services/api/app/core/logging.py
services/api/app/models/__init__.py
services/api/app/models/automation.py
services/api/app/services/audit.py
services/api/app/services/casework.py
services/api/app/services/grievance_registration.py
services/api/app/services/mock_delivery.py
services/api/app/services/sla.py
services/api/app/services/telephone.py
services/api/app/services/voice_provider.py
services/api/app/workflow/contracts.py
services/api/app/workflow/graph.py
services/api/app/workflow/tools.py
services/api/tests/test_phase10_boundaries.py
services/api/tests/test_voice_actions.py
```

Unstaged follow-up relative to df3086b, 23 files including this guide. HEAD and the index remain owner-managed.

```text
README.md
TASKS.md
apps/citizen-portal/src/notifications.tsx
apps/citizen-portal/src/test/voice.test.tsx
apps/citizen-portal/src/voice.tsx
apps/officer-portal/src/automation.tsx
apps/officer-portal/src/test/officer.test.tsx
docs/AGENT_WORKFLOWS.md
docs/API_CONTRACTS.md
docs/ARCHITECTURE.md
docs/DATABASE_DESIGN.md
docs/IMPLEMENTATION_PLAN.md
docs/LOCAL_SETUP.md
docs/PROJECT_STATUS.md
docs/SECURITY.md
services/api/app/api/v1/actions.py
services/api/app/api/v1/voice.py
services/api/app/services/mock_delivery.py
services/api/app/services/voice_provider.py
services/api/app/workflow/tools.py
services/api/tests/test_phase10_boundaries.py
services/api/tests/test_voice_actions.py
docs/PHASE10_VOICE_AND_ACTIONS.md
```

Only Arya should run publication commands after reviewing these paths, checking the remote again and resolving any divergence. These commands include the earlier local commit in the eventual push.

```powershell
git status -sb
git ls-remote origin refs/heads/samadhan-rebuild
git diff --check
git diff
git add -- README.md TASKS.md apps/citizen-portal/src/notifications.tsx apps/citizen-portal/src/test/voice.test.tsx apps/citizen-portal/src/voice.tsx apps/officer-portal/src/automation.tsx apps/officer-portal/src/test/officer.test.tsx docs/AGENT_WORKFLOWS.md docs/API_CONTRACTS.md docs/ARCHITECTURE.md docs/DATABASE_DESIGN.md docs/IMPLEMENTATION_PLAN.md docs/LOCAL_SETUP.md docs/PROJECT_STATUS.md docs/SECURITY.md services/api/app/api/v1/actions.py services/api/app/api/v1/voice.py services/api/app/services/mock_delivery.py services/api/app/services/voice_provider.py services/api/app/workflow/tools.py services/api/tests/test_phase10_boundaries.py services/api/tests/test_voice_actions.py docs/PHASE10_VOICE_AND_ACTIONS.md
git diff --cached --check
git diff --cached
git commit -m "Harden Phase 10 offline voice, controlled actions and recovery"
git push origin samadhan-rebuild
```
