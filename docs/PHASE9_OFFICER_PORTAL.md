# Phase 9 officer and administrator workspace

This is an isolated HackFusion prototype for human case decisions. The SPA runs on 5174, the citizen portal on 5173 and a single loopback FastAPI process on 8000. Both frontends use authenticated same-origin proxies. The normal application factory continues to expose only the existing citizen, authentication and health routes.

## Screens and authority

| Screen | Current server-side authority | Information and actions |
| --- | --- | --- |
| Staff sign-in | Existing active account and bearer token | Profile lookup, session expiry and logout. Staff grants are created separately. |
| Department queue | Current department read grant, confirmed owner/draft relationship, applicable case and privacy mandates | SQL-filtered cases, server aggregates and bounded pages with stable ordering. Filters include reference, department, status, category, assignment, date, review, saved SLA priority and recorded alert condition. |
| Initial review | Department update permission and explicit `case.review_initial` permission for this actor, case and destination | Human selects a category belonging to the target department, confirms a reason and submits the expected version. |
| Case detail | Current scoped visibility | Citizen statement and broad location when permitted, human decision and status history, current assignment, category, department and review indicator. Original statements, advisory results and officer decisions are displayed separately. Unknown or hidden identity policy withholds free text and locality. |
| Allocation and transfer | `department.manage_assignments` plus current scoped visibility | Assign or reassign an eligible active officer. A cross-department transfer also checks the destination management grant and destination privacy mandates and clears current assignment. |
| Investigation and resolution | Current assigned officer and current department update permission | Start work, then submit an explicitly confirmed citizen-facing resolution. |
| Citizen tracking | Current ownership and citizen permission | Read resolution revisions, accept with optional feedback, or dispute with a reason. |
| Decision support | Existing RAG, duplicate and SLA services recheck their own permissions, mandates, versions and privacy gates | Request a receipt-backed advisory, compare permitted cases, review a pair, assemble/inspect/withdraw a group, inspect individual deadline/risk, propose an escalation or submit a supervisor decision. |
| Workflow monitor | Current actor owns the run and the existing workflow runtime authorizes the resource | Bounded local event pages, node filter, run status, human gate, handoff, tool, retry, failure and correlation. Ephemeral runs expire or are lost on restart. |
| Administration and audit | `system.manage_configuration` for directory views, `audit.read` for case audit | Bounded tables for departments, categories and both privacy flags, opaque user IDs and active flags, department assignments, role-permission mappings, and correlation-filtered case audit events. |

Actor identity comes from the bearer and current SQL user. Authenticated citizens can sign in but receive no staff data without the corresponding grants. System administrators receive no implicit case access. The browser clears private query state and the in-memory token on logout, authenticated 401 or expiry. Reload ends the session.

Case permissions are named rows keyed by **actor, grievance, department and permission**. A named initial-review grant applies to one unassigned confirmed case. Independent `case.handle_sensitive` and `case.handle_identity_hidden` grants are required when the corresponding current or retained flag is true or unknown. On routing, the unassigned access path closes. Unknown snapshots remain restrictive after classification. Case handling does not confer provider access or clear separate duplicate, historical evidence or SLA privacy gates.

## Transitions, versions and retention

| Explicit action | From | To or effect |
| --- | --- | --- |
| Classify and route | Unassigned, awaiting human review | Routed to the approved category's department |
| Assign or reassign | Routed, in progress, reopened | Retained assignment decision, incremented version |
| Transfer | Routed, in progress, reopened | Routed in destination with fresh allocation required |
| Start investigation | Routed or reopened | In progress |
| Submit resolution | In progress | Resolved, awaiting citizen decision |
| Citizen accepts | Resolved | Closed |
| Citizen disputes | Resolved | Reopened |

Every command binds the current grievance version. Acceptance and dispute also bind the exact current resolution decision ID. The case service owns a fresh SQLite root transaction, reserves the write lock before checking current authority, locks release domains, writes the audit, appends decision and status records, advances the release epochs and commits. An audit error aborts the transaction. A lost acknowledgement requires reading the saved record. Replaying the old version cannot append another decision.

Migration `24c6a19be803 → c91e5a20d4f7` creates `case_review_mandates` and `case_decisions` without granting authority or modifying legacy records. A decision has an audit FK, a per-case unique version, classified department/category, optional assignee and a binding to the resolution when applicable. Retention triggers protect decisions against update/delete. Downgrade refuses populated case tables. The original grievance ID, registration, owner, SLA clock, previous decisions and receipts survive subsequent actions.

## Integration contracts

All paths below are relative to `/api/v1` in the **officer lab factory**.

- `GET /casework/access` returns the current staff scopes and admin/audit capabilities.
- `GET /casework/departments/{dep}/queue`, `/options` and `/cases/{gid}` provide the queue, selectors and details. A denied department returns 403. An inaccessible case inside an authorized scope returns 404.
- `POST /casework/departments/{dep}/cases/{gid}/decisions` accepts a confirmed command with expected version and action-specific fields. A transfer derives its destination from the reviewed category in SQL.
- `GET /casework/mine/{gid}/resolutions` and `POST /casework/mine/{gid}/decisions` support the citizen panel enabled by `VITE_CASEWORK_ENABLED=true`.
- `GET /casework/admin/{section}` provides read-only administrative projections. `GET /casework/runs/{run}/events` filters and paginates the existing authorized event buffer.
- The lab explicitly composes the existing Phase 4 recommendation, Phase 5 duplicate, Phase 6 SLA and Phase 7 workflow routers. Their complete route inventory is in the isolated server's `/openapi.json`. The ordinary server has 17 paths.
- A RAG response can supply an advisory and opaque supporting IDs. The current public contract omits the internal receipt ID and historical resolution narratives. The UI checks provenance and result structure and never fabricates either field. Unavailable or inconsistent release results show no evidence.
- SLA risk is an advisory heuristic. Queue indicators count recorded authorized alerts. Absence of an alert does not establish that the case met its deadline. Historical statistics require a trusted eligible source. Untested or missing deadline policies yield insufficient information. Escalation review records a decision without delivery.

## Three-terminal local setup

Use Python 3.11 in the prepared repository environment and Node 24.11.1 with npm 11.6.2. The approved officer lock matches the Phase 8 dependency entries and integrity hashes. No global installation is required. Check that ports 8000, 5173 and 5174 are free before starting.

**Terminal 1 — disposable backend and explicit fictional authority**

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

The CLI prompts for a new password for `officer@phase9.example.com`. It gives this fictional user a department role. Each individual initial-review grant requires a separate explicit command.

**Terminal 2 — citizen UI**

```powershell
Set-Location 'D:\HackFusion 4\Samadhan-AI\apps\citizen-portal'
$env:VITE_CASEWORK_ENABLED='true'
npm.cmd run dev
```

Open the citizen portal at `http://127.0.0.1:5173`, register a fictional citizen using `@phase9.example.com`, submit a fictional issue and confirm the preview. Copy its tracking reference. In terminal 1 run the following with that exact reference.

```powershell
.\.venv\Scripts\python.exe apps/officer-portal/dev/fictional_authority.py --grant-fictional-case <fictional-reference>
```

**Terminal 3 — officer UI**

```powershell
Set-Location 'D:\HackFusion 4\Samadhan-AI\apps\officer-portal'
# Only for an approved fresh project-local installation
npm.cmd ci --legacy-peer-deps --ignore-scripts --engine-strict --no-fund
npm.cmd run dev
```

Open `http://127.0.0.1:5174` and sign in with the fictional staff credentials. Route the case, assign an eligible officer, start the investigation and submit a resolution. In the citizen portal reopen tracking to accept or dispute. To stop the lab, stop each Vite process and use `Stop-Process -Id $apiProcess.Id` in terminal 1 for the API process you started.

## Reproduce validation

Run `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd test`, `npm.cmd run build` and `npm.cmd audit` in each portal. From the repository root use the repo Python for `-m pytest -v`, `-m pytest services/api/tests/test_casework.py -v`, `-m ruff check services/api apps/officer-portal/dev` and `-m pip check`. Test migrations only in a disposable database.

The Windows Edge harness creates its own disposable database, short-lived credentials, browser profile and child processes. It drives the actual frontend and backend. Start it with all three lab ports free.

```powershell
$artifacts = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ('samadhan-e2e-' + [guid]::NewGuid()))
.\.venv\Scripts\python.exe apps/officer-portal/dev/browser_smoke.py $artifacts.FullName
```

[Desktop capture](phase9/desktop.png) · [Tablet capture](phase9/tablet.png) · [Mobile capture](phase9/mobile.png)

## Acceptance boundaries

English, Hindi and Marathi are available for core navigation, queue and human decisions. Advanced review panels retain English technical terms. Native-speaker, accessibility and real operator acceptance remain open. The fictional lab deliberately grants no operational staff, auditor, SLA or historical authority. PostgreSQL privileges, recovery and concurrency, durable workflow checkpoints, offline E5, multilingual evaluation, authorized real evidence, real notification policy, hosted CI and deployment approval remain separate gates.

## Candidate file inventory

| Directory | Change | Files |
| --- | --- | --- |
| `.` | Modified | `README.md`, `TASKS.md` |
| `apps/citizen-portal/src` | New | `resolutions.tsx` |
| `apps/citizen-portal/src` | Modified | `dashboard.tsx` |
| `apps/citizen-portal/src/test` | Modified | `portal.test.tsx` |
| `apps/officer-portal` | New | `.gitignore`, `eslint.config.js`, `index.html`, `package-lock.json`, `package.json`, `tsconfig.json`, `vite.config.ts` |
| `apps/officer-portal/dev` | New | `browser_smoke.py`, `fictional_authority.py`, `officer_lab.py` |
| `apps/officer-portal/src` | New | `App.tsx`, `api.ts`, `cases.tsx`, `contracts.ts`, `intelligence.tsx`, `labels.ts`, `main.tsx`, `style.css`, `ui.tsx` |
| `apps/officer-portal/src/test` | New | `officer.test.tsx`, `setup.ts` |
| `docs` | New | `PHASE9_OFFICER_PORTAL.md` |
| `docs` | Modified | `API_CONTRACTS.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `IMPLEMENTATION_PLAN.md`, `LOCAL_SETUP.md`, `PROJECT_STATUS.md`, `SECURITY.md` |
| `docs/phase9` | New | `desktop.png`, `mobile.png`, `tablet.png` |
| `services/api/alembic/versions` | New | `c91e5a20d4f7_retain_scoped_case_management_decisions.py` |
| `services/api/app/api/v1` | New | `casework.py` |
| `services/api/app/models` | New | `casework.py` |
| `services/api/app/models` | Modified | `__init__.py` |
| `services/api/app/services` | New | `casework.py` |
| `services/api/app/services` | Modified | `audit.py` |
| `services/api/tests` | New | `test_casework.py` |

## Completed local validation

| Check | Observed result |
| --- | --- |
| Python 3.11.9 full regression | 486 passed, 3 skipped, 0 failed in 576.02 s. Eight new casework tests passed. One Windows symlink fixture and two optional NumPy tests skipped. SQLAlchemy emitted 68 existing deprecation warnings. |
| Officer frontend | 8 tests passed, including access control, unsafe text, confirmation, evidence validation, duplicate pair version, escalation context binding and supervisor decisions. TypeScript, ESLint and Vite build passed. |
| Citizen frontend | 16 tests passed, including the existing 14 and two new resolution failure/reconciliation tests. TypeScript, ESLint and both ordinary and casework-enabled builds passed. |
| Dependencies | Approved officer installation added 255 packages. Officer npm tree consistent. Both npm audits reported zero known vulnerabilities. Python pip check and Ruff passed. The Vite builds reported dependency-level use-client directive warnings. |
| SQLite | Upgrade, schema comparison, empty downgrade to previous revision and base, and re-upgrade passed. A populated case downgrade and attempted decision deletion were rejected. |
| Browser and database | Real Edge registered a fictional citizen, confirmed a draft, then drove a separate staff login, classification/routing, assignment, investigation and resolution. Citizen acceptance closed the original case. The disposable database contained five case decisions, five matching case audits, zero historical grievances and two disabled release domains. |
| Repository | Unstaged candidate on samadhan-rebuild. The dependency fingerprints matched before and after installation. Tracked and new text-file whitespace checks passed. |

### Scenario evidence

Routine closure ran through both real portals. Restricted review, mandate revocation, independent privacy flags, cross-department access, stale acceptance, dispute/reopen and a second resolution ran through authenticated FastAPI tests on migrated SQLite. Duplicate review and SLA escalation ran through the existing fictional service/API regressions and officer UI contract tests. The browser run exercised the routine closure path. Recovery coverage includes simultaneous routing, audit rollback and a lost post-commit acknowledgement reconciled through the saved case.
