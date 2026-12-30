# Samadhan AI

Team BedRock built Samadhan AI for the HackFusion district grievance challenge. A citizen describes an issue, checks the proposed details and confirms registration. Officers see cases within their mandate, investigate them and record actions. The citizen can accept the outcome or dispute it and reopen the case.

## HackFusion quick start (Linux unified lab)

From the repository root with Python 3.11 venv (`.venv`) and Node 24.x:

```bash
bash scripts/linux-lab.sh
```

This starts one **unified FastAPI** on `http://127.0.0.1:8000` (citizen drafts, LangGraph `/workflows`, officer casework, duplicates, SLA, demo RAG precedents). Citizens: `http://127.0.0.1:5173` · Officers: `http://127.0.0.1:5174`. Credentials are written to `$SAMADHAN_OFFICER_LAB/demo-credentials.txt` (default `/tmp/samadhan-lab-run`).

| Variable | Purpose |
|---|---|
| `SAMADHAN_DEMO_MODE=unified` | Single demo API factory ([`app/demo_factory.py`](services/api/app/demo_factory.py)) |
| `SAMADHAN_RAG_DEMO_RELEASE=approved` | Similar resolved records with active review and independent resolution attestation |
| `SAMADHAN_AGENT_AUTOPILOT=approved` | Lab-only duty assignment and investigation opening for authorized, verified ordinary cases. Officers record resolutions and citizens accept or dispute them. |
| `SAMADHAN_AGENT_INTAKE=approved` | Optional, consented assistance for reviewed fictional inputs under verified ordinary policy. The provider receives only the issue code, language and field-presence flags. |
| `SAMADHAN_STRUCTURED_INTAKE=approved` | OpenAI/Groq structured intake ([`OPENAI_API_KEY`](.env.example), `GROQ_API_KEY`) |
| `LANGFUSE_*` | Optional public trace export ([`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md)) |

Place HackFusion CSVs under [`data/official/`](data/official/) before first lab start (see [dataset setup](docs/DATASET_SETUP.md)).

## HackFusion extensions

Run `bash scripts/policy-lab.sh` for the persistent V1–V4 demo, including the live policy desk and simulated clock. See the [seven extension walkthrough](docs/EXTENSIONS_STATUS.md) for setup, staff roles and acceptance scenarios.

## What judges can exercise

- **Routine correction.** In organizer category C028, an authorized officer transfers the original grievance to the correct department. The backend verifies the transfer before automatically resolving the separate routing-correction request and issuing its receipt. The physical grievance keeps its own status and SLA.
- **Sensitive report.** Independent sensitivity and identity-hiding flags govern handling. Unknown policy or a sensitive C017 complaint goes to human review. An unclassified case requires authorized initial review.
- **Duplicates and escalation.** Officers can inspect candidate pairs, review groups and see individual deadlines and breach alerts. The rehearsal uses a controlled clock and simulated notifications. Grouping retains each citizen's tracking reference.
- **Local AI pilot.** Qwen proposes structured fields, multilingual E5 compares ordinary catalog labels and scoped historical passages, and Whisper produces an editable transcript. Pilot inputs are explicit fictional fixtures. The officer's ordinary-case extractive summary and sentiment use a separate local model. Its score is uncalibrated.

## Architecture and API

The [optional WhatsApp Cloud API integration](docs/WHATSAPP.md) lets citizens link their number in Settings, save drafts by text and check status. It is disabled by default and runs separately from the lab sandbox.

| Component | Responsibility |
|---|---|
| React, TypeScript and Vite | Separate citizen and officer portals. The portals call the same-origin API proxy. |
| FastAPI, Pydantic and SQLAlchemy | Validate requests, enforce ownership and department scope, handle case/version checks and write audit records. |
| LangGraph | Coordinate policy, intake, retrieval, duplicate and SLA steps. Local events supply the officer timeline. Human review gates consequential actions. |
| SQLite and Alembic | Persist accounts, cases, decisions and audit history in the Windows judging environment. PostgreSQL deployment and multi-worker recovery remain separate acceptance work. |
| Isolated CPU workers | Run Qwen2.5-1.5B-Instruct Q4_K_M, Whisper small and multilingual-e5-small sequentially with pinned local files and Windows AppContainer isolation. The optional pilot requires at least 4 GiB available RAM and 8 GiB free storage. |

The normal application exposes **17 paths and 19 HTTP operations**. Under `/api/v1`, use `/auth/login` to authenticate, `/grievance-drafts` to create an owned draft, the draft's analyze and preview operations to review it, and its confirm operation to register. The isolated officer lab adds departmental casework, workflow monitoring and the allowlisted fixture pilot. The [API contracts](docs/API_CONTRACTS.md) describe permissions, payloads and version checks. [Architecture](docs/ARCHITECTURE.md) · [Database design](docs/DATABASE_DESIGN.md) · [Security](docs/SECURITY.md)

## Run the Windows judging lab

On a fresh checkout, use Python 3.11 and Node 24.11.1 or a compatible 24.x release. Run these setup commands once, from the repository root, when dependency installation is authorized:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c services/api/workflow-constraints.txt -e ".[dev,workflow]"
foreach ($portal in 'citizen-portal','officer-portal') {
    Push-Location "apps/$portal"
    try { npm ci --legacy-peer-deps --ignore-scripts --engine-strict --no-audit --no-fund }
    finally { Pop-Location }
}
```

On a prepared machine, run `.\Start-Samadhan.cmd`. For a previously provisioned rehearsal, pass `--data-dir "<existing marked rehearsal directory>"` to reopen its accounts and cases. Wait for **Ready**, then open [citizen services](http://127.0.0.1:5193) or the [officer portal](http://127.0.0.1:5194). The [API readiness endpoint](http://127.0.0.1:8190/api/v1/health/ready) is available on loopback. The citizen portal supports signup. On a fresh workspace, stop the launcher before running its explicit staff provisioning command. Password entry uses a masked confirmation dialog.

For an independent fictional scenario use the [judging setup guide](docs/PRODUCT_READINESS.md) and the [scenario script](docs/DEMO_SCRIPT.md). The organizer directory, category master and mock history must be supplied separately for the populated rehearsal. The public source does not bundle model weights, consented inputs, databases, accounts or signing keys. An existing installation with a digest-verified pilot can enable fixture controls for that launch by setting `SAMADHAN_NATIVE_FIXTURE_PILOT=approved`. A fresh clone alone cannot reproduce the native pilot. See [local model prerequisites](docs/LOCAL_MODEL_PILOT.md) and [E5 isolation](docs/SEMANTIC_MULTILINGUAL_VALIDATION.md).

## Evidence and limits

The frozen local implementation passed 593 backend tests, with three skips for Windows symlink privileges and optional product NumPy checks. Citizen and officer suites passed 24 and 13 tests respectively. Both frontend builds passed. The recorded browser rehearsal exercised transfer, sensitive review, grouping, escalation, citizen feedback and signed-in model controls.

On four fictional versions of one pipe-leak report, the final pilot proposed C003 in English and Marathi and abstained for Hindi and code-mixed text. Marathi synthetic transcription still had six word edits on five reference words. On five positive retrieval queries, recall@3 was 0.90; three unsupported queries returned no candidates. A different-fault pair scored higher than a paraphrase, so officers must review duplicate suggestions. Independent accuracy, natural-speech quality, calibrated risk and population impact remain unmeasured. The organizer's synthetic history supports local development. The organizer evaluates on other inputs.

[Current 33-clause review and measurements](docs/MODEL_RELIABILITY_AND_JUDGING.md) · [Phase 11 assurance](docs/PHASE11_ASSURANCE.md) · [Original judging requirements](https://hackfusion.in/problem-statement)
