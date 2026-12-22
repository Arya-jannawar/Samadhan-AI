# Dataset setup

Authentic CSVs and the original dataset guide have not been located; official ingestion and schema validation have not been performed. Do not fabricate replacements. Expected files under `data/official/` are:

| File | Expected rows |
| --- | ---: |
| `department_directory.csv` | 20 |
| `grievance_category_master.csv` | 30 |
| `mock_grievance_history.csv` | 800 |

The repository ignores `data/official/*.csv` and retains `.gitkeep`. Keep source files unchanged and outside version control. The current **provisional**, unverified required header subsets are:

- Department: `department_id`, `department_name`.
- Category: `category_id`, `category`, `responsible_department_id`, `sensitive`, `identity_hiding`.
- History: `grievance_id`, `category_id`, `department_id`.

The importer reads UTF-8/UTF-8-BOM CSV, checks headers, malformed rows, required values, ID uniqueness and lengths, boolean values, row counts and department/category references. It preserves all source columns in JSON and uses stable external IDs. It writes the three datasets and checksums in one transaction; it never writes live grievances. Repeating an identical batch is a no-op. Changed checksums, partial prior import metadata and pre-existing external-ID conflicts are rejected for manual review; records are never silently overwritten or merged. A historical record's assigned department can differ from the category's default.

Transaction ownership: pass a fresh, transaction-free SQLAlchemy session. A query or an explicit transaction activates the session; the importer rejects it with `dataset_transaction_active` without committing or rolling back caller work. On a fresh session the importer owns its transaction and rolls back its own failed batch. An identical-checksum rerun checks success status, recorded counts, every expected external ID and source payload, mapped fields and relationships; mismatches require manual review and are not repaired. This check does not establish provenance for unrelated extra records or guard against concurrent changes after the transaction completes.

The importer currently has no command-line entry point. Once the guide and files are supplied and the provisional contract reviewed, an authorized developer can invoke the Python API against a **new isolated migrated database** from the repository root:

```powershell
@'
from pathlib import Path
from app.db.session import SessionLocal
from app.services.dataset_importer import OfficialDatasetImporter

root = Path("data/official")
paths = {name: root / f"{name}.csv" for name in (
    "department_directory", "grievance_category_master", "mock_grievance_history"
)}
with SessionLocal() as session:
    for result in OfficialDatasetImporter(session, paths).import_all():
        print(result)
'@ | python -
```

Before running, explicitly set `SAMADHAN_DATABASE_URL` to a new isolated SQLite file and apply `python -m alembic upgrade head`. Check SHA-256 hashes before and after, validate the guide's fields and semantics, run twice, inspect 20/30/800 imported records and zero live grievances, and review all relationships. Do not execute against a database containing real submissions. Fictional test fixtures are generated in temporary directories and use smaller test-only counts; they are not official data.
