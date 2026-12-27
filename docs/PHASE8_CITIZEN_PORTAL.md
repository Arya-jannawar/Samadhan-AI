# Phase 8 citizen portal

The HackFusion prototype exposes the citizen's own intake and tracking operations. The browser calls the local FastAPI server through a same-origin proxy. The workflow composition uses a disposable SQLite database and keeps interrupts in process memory.

## Run locally on Windows

Use the repository Python 3.11 environment prepared for Phase 7 and Node 24.11.1 with npm 11.6.2. In the first PowerShell terminal, start at the repository root. These commands create a new database and secret for this local session.

```powershell
Set-Location 'D:\HackFusion 4\Samadhan-AI'
$lab = Join-Path $env:TEMP ("samadhan-citizen-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $lab | Out-Null
$env:SAMADHAN_DATABASE_URL = 'sqlite:///' + (Join-Path $lab 'citizen.sqlite').Replace('\','/')
$env:SAMADHAN_AUTH_ENABLED = 'true'
$env:SAMADHAN_JWT_SECRET = .\.venv\Scripts\python.exe -c "import base64,secrets;print(base64.b64encode(secrets.token_bytes(48)).decode())"
$env:PYTHONPATH = (Resolve-Path 'services/api').Path
.\.venv\Scripts\python.exe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Migration failed' }
.\.venv\Scripts\python.exe -m uvicorn backend:create_citizen_lab --factory --app-dir apps/citizen-portal/dev --host 127.0.0.1 --port 8000 --no-access-log
```

For the ordinary citizen API, use `app.main:app` in place of the factory and omit `--factory --app-dir apps/citizen-portal/dev`. In a second PowerShell terminal run the following. Set the workflow flag only when using the isolated factory.

```powershell
Set-Location 'D:\HackFusion 4\Samadhan-AI\apps\citizen-portal'
npm.cmd ci --legacy-peer-deps --ignore-scripts --engine-strict --no-fund
$env:VITE_WORKFLOW_ENABLED = 'true'
npm.cmd run dev
```

Open [the loopback portal](http://127.0.0.1:5173). The development server proxies `/api` to port 8000. `VITE_API_BASE_URL` defaults to `/api/v1` and must resolve to the same origin. All Vite environment values are public. The reviewed npm lock pins package versions and integrity hashes. The legacy-peer flag reproduces the reviewed tree with npm 11.6.2 on Windows, where plain ci rejected optional WASI peer entries. The installed tree occupied approximately 203 MiB.

## Pages and contracts

| Page | Operation and boundary |
| --- | --- |
| Home | Public introduction, intake and tracking links, language switch, privacy, human review and keyboard help |
| Register and sign in | POST auth/register and auth/login, then GET auth/me. Route guards wait for a validated profile. Reload, expiry, authenticated 401 or sign-out ends the in-memory session. |
| Dashboard | Two independent owner-scoped, paginated queries for grievances and drafts. Ten records per page. |
| New or existing draft | Create or version-edit text, language, locality and taluka. Local rules analyze supplied text. Questions come from the server and allow an answer or an explicit unknown. |
| Review | GET the current preview. Explicit consent submits its server token and expected version. Conflicts invalidate the preview. An ambiguous confirmation requires checking the saved record. |
| Guided intake | Explicit development flag enables start, status, clarification, confirmation, recheck and cancel through the isolated workflow API. Resumes carry the current server ticket and revision. A lost run directs the citizen back to saved drafts. |
| Tracking | Look up an owned reference, then retrieve its details and paginated status events. The detail contract supplies no department display name, SLA forecast, separate resolution narrative or feedback/dispute mutation. |

## Code map

`apps/citizen-portal/src/App.tsx` defines routes. `shell.tsx` contains public navigation and landing content. `auth.tsx`, `dashboard.tsx` and `intake.tsx` implement the screens. `api.ts` owns bearer-token memory, cache clearing, cancellation and safe failure handling. `contracts.ts` validates wire responses. `common.tsx` and `components/ui/button.tsx` supply shared controls. `i18n.tsx` owns interface strings, status labels and date formatting. `style.css` defines responsive layouts, focus states and reduced-motion rules. Tests in `src/test` use fictional transport responses. `dev/backend.py` composes the isolated API.

Each request gets a correlation ID. Requests use no-store and omit ambient browser credentials. The client rejects redirects and cross-origin API configuration. Mutations have no automatic retries. Plain text rendering and allowlisted error messages keep private server diagnostics and submitted HTML out of the interface. Authorization and ownership remain server decisions.

English, Hindi and Marathi are available for the interface. Backend question wording is displayed as supplied. Native-speaker review, assistive-technology user testing and multilingual model evaluation remain open.

## Validation and handoff

```powershell
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

From the repository root, run `.\.venv\Scripts\python.exe -m pytest -q` and `.\.venv\Scripts\python.exe -m ruff check services/api apps/citizen-portal/dev`. Browser testing must target a new disposable database with fictional accounts. Exercise registration, login, draft save, analysis, preview, explicit confirmation, reference lookup, timeline, workflow start/status/cancel and logout. Check widths of 390, 820 and 1440 px. The deployment host would need a same-origin API and SPA fallback for page routes.

Phase 9 can develop the officer UI against separate fictional contracts. Citizen feedback, disputes and resolution updates require approved owner-scoped APIs, audit behavior and officer-side transition rules before connection. Production workflow persistence, PostgreSQL concurrency, runtime model and offline evaluation, historical evidence review, provider approval and deployment security remain separate acceptance gates.

## Local acceptance evidence

The Python 3.11 regression run passed 478 tests, skipped three and failed zero in 654.65 seconds. The Windows symlink fixture was unavailable and two tests depend on optional NumPy. SQLAlchemy emitted 68 existing deprecation warnings. All 14 frontend integration tests passed. TypeScript, ESLint, Ruff and the production bundle passed. The bundler reported dependency-level `use client` directives in the browser build. npm audit reported zero known vulnerabilities for the reviewed tree.

A real Microsoft Edge session on loopback registered and authenticated a fictional account, saved and analyzed a draft, confirmed the server preview, read its recorded timeline, retrieved it by reference, started/refreshed/cancelled a separate guided session and signed out. The development database was migrated from empty. Landing layouts were captured and inspected at 390 × 844, 820 × 980 and 1440 × 900. These checks cover the local development composition. Hosted CI and deployment acceptance are separate.
