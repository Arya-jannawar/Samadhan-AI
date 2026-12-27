# Local setup (Windows PowerShell)

For Phase 10, use the marked temporary SQLite lab and existing portal installations. Set VITE_PHASE10_LAB=true only in the local portal shells. Leave provider credentials unset for offline testing. See the [Phase 10 guide](PHASE10_VOICE_AND_ACTIONS.md).

## Prerequisites and installation

Install Git and Python 3.11 or newer. From a directory where you want the checkout:

```powershell
git clone https://github.com/Arya-jannawar/Samadhan-AI.git
Set-Location Samadhan-AI
git switch samadhan-rebuild
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
Copy-Item .env.example .env
```

Use the repository root for all commands below. `Copy-Item` should only be run when `.env` does not already exist; preserve an existing configuration. Activation can be omitted by calling `.\.venv\Scripts\python.exe` instead of `python`.

## Configure and migrate

The default `.env` uses `SAMADHAN_DATABASE_URL=sqlite:///./samadhan.db`. It is a local development database and is ignored by Git. Edit the URL before starting the process if using a different database. PostgreSQL requires an appropriate driver and remains untested; do not put credentials in source control.

```powershell
python -m alembic upgrade head
python -m alembic current
python -m alembic check
python -m uvicorn app.main:app --reload
```

Open [Swagger UI](http://127.0.0.1:8000/docs). In another PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/live
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

Liveness reports `ok` independently of the database. Readiness checks connectivity and compares the database revision set with the application's Alembic heads. It returns 503 for unavailable, unmigrated, outdated or unexpected revisions; it does not apply migrations automatically.

## Optional authentication for local development

Authentication is disabled by default. In the same PowerShell session used to start the API, generate an ephemeral **local development** key and enable it:

```powershell
$env:SAMADHAN_JWT_SECRET = python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
$env:SAMADHAN_AUTH_ENABLED = 'true'
python -m uvicorn app.main:app --reload
```

Each newly generated key invalidates earlier tokens. For a persistent deployment, generate a strong unique random key once and provide it via a secret manager; never commit it. The default issuer is `samadhan-ai`, audience is `samadhan-ai-api`, and access tokens expire after 15 minutes. HS256 is the only allowed algorithm. The application refuses to enable authentication with a missing, malformed, short or obviously weak secret.

After migrations and starting the configured API, use fictional example details:

```powershell
$demoCredential = Get-Credential -UserName 'citizen@example.com' -Message 'Choose a fresh password for this disposable citizen'
$registration = @{ email = $demoCredential.UserName; password = $demoCredential.GetNetworkCredential().Password; display_name = 'Example Citizen' } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/register -ContentType 'application/json' -Body $registration
$login = @{ email = $demoCredential.UserName; password = $demoCredential.GetNetworkCredential().Password } | ConvertTo-Json
$token = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/login -ContentType 'application/json' -Body $login
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/auth/me -Headers @{ Authorization = "Bearer $($token.access_token)" }
Remove-Variable demoCredential, registration, login, token
```

Use a fresh password for each disposable lab. Clear the session variables when finished; avoid printing tokens or storing credentials in command history. Email addresses are trimmed, validated and lowercased; internationalized domains are converted to ASCII, while internationalized local parts are rejected. Identity does not imply authorization. Rate limiting, email verification, password recovery and token revocation are not implemented.

## Python 3.11 regression environment

The backend CI job selects Python 3.11 and installs the editable project with the `dev` extra. On Windows, select that interpreter with `py -3.11 -m venv .venv` when creating a fresh environment. Check an existing environment with `python -m pip check` and use the same interpreter for Ruff and pytest.

The fictional evidence-release fixtures explicitly use the SQLite standard-library scorer. They exercise the real storage, ranking, review, audit and retention paths with the core development dependencies. The default SQLite scorer uses NumPy and fails closed when NumPy is missing. Two accelerated-scorer cases require an environment with NumPy: filtered exact search and cross-batch parity. These cases run automatically when NumPy is installed. The missing-NumPy fail-closed test still runs in both environments.

The project declares dependency ranges. The CI command does not pin transitive versions or establish parity with an accelerator-equipped environment. Record interpreter and package versions alongside regression results.

## Tests, lint and datasets

```powershell
python -m pytest -v
python -m ruff check services/api
```

There is no importer CLI. The Python API and a controlled invocation are described in [dataset setup](DATASET_SETUP.md). Authentic datasets and the original guide are not available, so do not run official ingestion until the provisional contract has been verified.

## Troubleshooting

- If PowerShell blocks activation, inspect `Get-ExecutionPolicy -List`; use `.\.venv\Scripts\python.exe` directly or consult your organization's policy before changing it.
- If `python` resolves to another installation, inspect `Get-Command python` and `python --version`; activate the intended environment or use its full executable path.
- For SQLite locking, stop other processes using the same file and retry only after confirming no migration or transaction remains active. Avoid shared network-drive databases.
- For migration errors, run from the repository root, inspect `SAMADHAN_DATABASE_URL`, `python -m alembic current` and the target file. Do not downgrade an existing database to troubleshoot.
- If the system temp drive is full, free space through your normal system maintenance or point `TEMP` and `TMP` at an appropriate writable directory before installation/tests.

To clean up a **disposable** local database, stop the server and other processes, confirm the exact path and that it contains no needed data, then remove that explicitly named file (for the default only: `Remove-Item -LiteralPath .\samadhan.db`). This is destructive; back up data first. Never remove an unknown database.

## Phase 3 workflow and migration

From an activated development environment and after configuring a disposable database, run `python -m alembic upgrade head`, `python -m alembic current` and `python -m alembic check`. Revision `a48f2b63091c` adds optional clarification answers. Downgrading it deletes those answers; never test downgrade on a user database. Authenticate with the configured opt-in authentication settings before using the citizen routes documented in [API contracts](API_CONTRACTS.md). Run `python -m pytest -v` and `python -m ruff check services/api`. PostgreSQL runtime testing remains pending.

## Phase 7 workflow integration

The isolated workflow test lane uses Python 3.11 with the reviewed optional workflow extra. After approval in a separate environment, the CI-equivalent dependency command is `python -m pip install -c services/api/workflow-constraints.txt -e '.[dev,workflow]'`. Run `python -m pip check` and `python -m pytest services/api/tests/test_workflow.py`. The ordinary application does not mount the router. [Dependency and runtime gates](PHASE7_WORKFLOWS.md)

## Phase 8 citizen portal

Start a disposable authenticated SQLite API on loopback port 8000 and the Vite proxy on 5173 using the [Phase 8 PowerShell instructions](PHASE8_CITIZEN_PORTAL.md).

## Phase 9 case management

Use the [Phase 9 three-terminal setup](PHASE9_OFFICER_PORTAL.md) for the guarded fictional SQLite API on port 8000, citizen portal on 5173 and officer portal on 5174. The fixture CLI requires an explicit case reference to grant initial review.

## Phase 11 offline verification

For the isolated trace journey, follow the [fictional auditor setup](PHASE11_ASSURANCE.md#officer-agent-trace-dashboard). The [evaluation methodology](EVALUATION_METHODOLOGY.md) describes the offline scorer and separate provider approval gates.
