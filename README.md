# JanSetu

JanSetu helps citizens report civic problems and follow them through resolution. Team BedRock built it for the HackFusion district grievance challenge. It is a demonstration project, not an official government service.

## How a complaint moves through JanSetu

1. **Report and confirm.** Citizens can use a form, chat or editable voice transcript. Intake supports English, Hindi and Marathi. Optional WhatsApp and Gmail integrations require separate configuration. Citizens can review a draft before registration.
2. **Review and route.** Authorized reviewers handle unclassified or protected submissions in Initial Review. Department access, assignment and transfers depend on the officer's permissions. Anonymous tracking and confidential reporting have separate identity protections.
3. **Investigate.** Officers can see task owners, departments, deadlines and prerequisites. Assigned staff can start and complete eligible work. Open department tasks block resolution and acceptance. The error identifies the unfinished work.
4. **Verify field evidence.** Officers can select existing before and after photos for the same case or provide new images, record observations and review the comparison. The API checks the case and photo side. Image matching alone cannot establish that a repair succeeded.
5. **Follow up.** Citizens can track progress and accept or dispute the recorded resolution.

Historical evidence, possible duplicates and SLA alerts support reviewer decisions. Model availability depends on local configuration. Keep private data out of demonstrations and provider tests.

## HackFusion Extensions

- **Live policy & schema updates**: Activate validated policy and form-schema snapshots while running without losing open case IDs or history.
- **Adversarial & prompt-injection protection**: Treat citizen text, attachments, WhatsApp messages, and retrieved records as untrusted input; preserve valid complaints while rejecting unauthorized instructions.
- **Multi-department tasks & hand-off loop detection**: Track parallel and prerequisite department work orders, block resolution until required tasks complete, and escalate repeated no-progress hand-offs.
- **Field photo verification & anti-spoofing**: Capture citizen before-photos and officer after-photos, compare visual changes with metadata checks, record officer observations separately from advisory checks, and require independent human review.
- **Historical evidence (RAG) & duplicate advisory**: Retrieve eligible historical cases using E5 embeddings and cosine similarity, and flag potential duplicates for human review.
- **SLA monitoring & escalation**: Compute deadlines from active policy and original submission timestamps, and escalate overdue reviews.
- **Omnichannel intake & privacy controls**: Support Web form, AI Chatbot, Voice Assistant, WhatsApp, and anonymous/confidential reporting with sealed identity protections.

## Architecture

The two portals call a shared FastAPI backend. SQLAlchemy stores case state and Alembic manages migrations. The API enforces permissions and workflow transitions. The browser displays the actions available to each user.

The product was previously called Samadhan AI. The repository URL, package names, launcher, `SAMADHAN_*` settings, database locations and browser storage keys retain their original names for compatibility.

| Path | Responsibility |
|---|---|
| [`apps/citizen-portal`](apps/citizen-portal) | React, TypeScript, Vite citizen portal (port `5173`) |
| [`apps/officer-portal`](apps/officer-portal) | React, TypeScript, Vite officer & admin workspace (port `5174`) |
| [`services/api`](services/api) | FastAPI backend, SQLAlchemy + Alembic, LangGraph workflows, RAG, SLA, WhatsApp & Gmail services (port `8000`) |
| [`infra/docker`](infra/docker) & [`DEPLOYMENT.md`](DEPLOYMENT.md) | Dockerfiles, Railway service configs, backup/init scripts, and deployment guides |
| [`docs/`](docs/) | Architecture, API contracts, security, Railway deployment, and environment configuration |

## Local quick start

### Windows (PowerShell)

From the repository root with Python 3.11 and Node 24.11.1 or later in the 24.x series:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c services/api/workflow-constraints.txt -e ".[dev,workflow]"
foreach ($portal in 'citizen-portal','officer-portal') {
    Push-Location "apps/$portal"
    try { npm ci --legacy-peer-deps --ignore-scripts --engine-strict --no-audit --no-fund }
    finally { Pop-Location }
}
```

For an existing Windows judging workspace, run the launcher from the repository root.

```powershell
.\Start-Samadhan.cmd
```

The launcher migrates its local SQLite database and starts the [citizen portal](http://127.0.0.1:5193), [officer portal](http://127.0.0.1:5194) and [API readiness check](http://127.0.0.1:8190/api/v1/health/ready). These ports differ from the standalone development defaults above. The default workspace is `%LOCALAPPDATA%\SamadhanAI\judging`.

For a **new fictional rehearsal** with permission to use the organizer data, run the following once. Replace the example directory with the folder containing the three [expected CSV filenames](apps/officer-portal/dev/import_demo.py).

```powershell
.\Start-Samadhan.cmd --new-rehearsal --organizer-dir "D:\path\to\organizer-files"
```

Set passwords in the masked dialog. Save the printed workspace path and pass it to `.\Start-Samadhan.cmd --data-dir "path-to-workspace"` to reopen that rehearsal. Keep credentials, CSVs, SQLite databases and their journal files outside version control.

### Linux Unified Lab

```bash
bash scripts/linux-lab.sh
```

This starts one unified FastAPI on `http://127.0.0.1:8000`, Citizen Portal on `http://127.0.0.1:5173`, and Officer Portal on `http://127.0.0.1:5174`. Place HackFusion CSVs under `data/official/` before first start (see [dataset setup](docs/DATASET_SETUP.md)).

## Railway Deployment

Production deployment guides and configs for Railway (`services/api/railway.toml`, `apps/citizen-portal/railway.toml`, `apps/officer-portal/railway.toml`) are documented in:

- [Deployment Overview](DEPLOYMENT.md)
- [Frontend & Portal Guide](docs/FRONTEND.md)
- [Windows Judging Guide](docs/PRODUCT_READINESS.md)
- [Railway Deployment Guide](docs/RAILWAY_DEPLOYMENT.md)
- [Environment Configuration](docs/ENVIRONMENT_CONFIGURATION.md)
- [Backup and Recovery](docs/BACKUP_AND_RECOVERY.md)
- [Communication Integrations (WhatsApp & Gmail)](docs/COMMUNICATION_INTEGRATIONS.md)

## Local checks

Run these from the repository root with the development environment installed.

```powershell
.\.venv\Scripts\python.exe -m pytest services/api/tests
foreach ($portal in 'citizen-portal','officer-portal') {
    Push-Location "apps/$portal"
    try { npm test; npm run lint; npm run build }
    finally { Pop-Location }
}
```

## Earlier pilot evidence and limits

The earlier frozen pilot passed 593 backend tests, with three skips for Windows symlink privileges and optional product NumPy checks. Citizen and officer suites passed 24 and 13 tests respectively. Both frontend builds passed. The recorded browser rehearsal exercised transfer, sensitive review, grouping, escalation, citizen feedback and signed-in model controls.

On four fictional versions of one pipe-leak report, the final pilot proposed C003 in English and Marathi and abstained for Hindi and code-mixed text. Marathi synthetic transcription still had six word edits on five reference words. On five positive retrieval queries, recall@3 was 0.90. Three unsupported queries returned no candidates. A different-fault pair scored higher than a paraphrase, so officers must review duplicate suggestions. Independent accuracy, natural-speech quality, calibrated risk and population impact remain unmeasured. The organizer's synthetic history supports local development. The organizer evaluates on other inputs.

[Pilot 33-clause review and measurements](docs/MODEL_RELIABILITY_AND_JUDGING.md) · [Phase 11 assurance](docs/PHASE11_ASSURANCE.md) · [Original judging requirements](https://hackfusion.in/problem-statement)
