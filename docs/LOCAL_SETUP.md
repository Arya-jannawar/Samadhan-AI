# Local setup (Windows PowerShell)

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

Liveness reports `ok`; readiness checks the configured database with `SELECT 1`. It does not establish that migrations are current.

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
