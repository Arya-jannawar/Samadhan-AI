# Backup, Migration, and Recovery Procedure (Railway SQLite)

## 1. Consistent Local Backup & Checksum Verification

Before transferring or upgrading data, create a consistent SQLite online backup using `scripts/railway_backup.py`:

```bash
.venv/Scripts/python.exe scripts/railway_backup.py --source ./samadhan.db --dest ./backups/samadhan-pre-railway.db
.venv/Scripts/python.exe scripts/railway_backup.py --verify ./backups/samadhan-pre-railway.db
```

The script uses `sqlite3.Connection.backup()`, records table row counts (`users`, `departments`, `categories`, `historical_grievances`, `grievances`, `grievance_drafts`, `whatsapp_notifications`, `audit_events`), and writes a `.manifest.json` with SHA-256 checksums.

## 2. Migrating Data to Railway Volume (`/data`)

1. Do **not** commit `.db` files to GitHub.
2. Before uploading an existing database to `/data/samadhan.db`, inspect `whatsapp_notifications` for any `pending` / `retry_scheduled` rows so stale notifications are not accidentally replayed on startup.
3. Upload the verified backup to `/data/samadhan.db` via `railway run` or an authorized SSH/volume transfer, then run `python -m alembic upgrade head` inside `samadhan-api`.
4. Verify `/api/v1/health/ready` returns `{"status": "ready"}` and verify row counts match the `.manifest.json`.

## 3. Organizer Dataset Initialization

On a fresh `/data/samadhan.db`, import the organizer CSVs once using `OfficialDatasetImporter(session, paths).import_hackfusion()`. Re-running with identical file checksums is idempotent and will not duplicate records.
