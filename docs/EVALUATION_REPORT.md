# Samadhan AI — Comprehensive Evaluation Report (Feature 14)

**Evaluation Date:** 2026-12-30T13:49:56Z  
**Environment:** Windows 10 (`Windows-10-10.0.26300-SP0`), Python `3.11.9`, SQLite (isolated temporary evaluation instance)  
**Reproducible Runner:** `.venv\Scripts\python.exe services/api/benchmarks/feature14_eval.py`  
**Recorded Output:** `docs/evaluation_results.json`

## 1. Dataset Integrity Evaluation

Evaluated against the organizer-provided files in `D:\HackFusion 4\Deatils` (read-only, unmodified):

| Dataset | Source File | Rows | Columns | SHA-256 |
|---|---|---:|---:|---|
| Department Directory | `department_directory (2).csv` | 20 | 10 | `b4d2be047f36ad622db6fdedd98284b4c3b20996321df671a4a9e21b162938b1` |
| Category Master | `grievance_category_master.csv` | 30 | 12 | `ac74d7cf079cba9f1d4d668151be216285b42eac82a6e021c1fd0c6404e74c94` |
| Historical Grievances | `mock_grievance_history (3).csv` | 800 | 20 | `75c0dc27811ea86db86975f81e061a1940b7dbb8a1eeadf1c02e0b1754d3418e` |

- **Import Validation (`OfficialDatasetImporter.import_hackfusion()`):** Imported 20 departments, 30 categories (5 flagged sensitive), and 800 historical grievances into an isolated Alembic-migrated SQLite database. Live `grievances` table count remained **0** (strict historical/live separation preserved).
- **Historical Status Distribution:** `Closed`: 294, `In Progress`: 220, `Resolved`: 202, `Submitted`: 84.
- **Outcome:** `review_required` (1 finding — historical AI-auto-closed records are quarantined for human review rather than silently trusted).

## 2. Database & Migration Evaluation

- Executed `alembic upgrade head`, `alembic downgrade -1`, and `alembic upgrade head` on an isolated temporary SQLite database: all exited with code `0`.
- Foreign-key constraints, unique constraints, and Alembic head (`j6a89b1c2d34`) verified.

## 3. RAG Retrieval Evaluation

- **Source:** Held-out non-sensitive resolved split from `mock_grievance_history (3).csv` (zero data leakage between corpus and queries).
- **Method:** Local TF-IDF cosine similarity with strict sensitive/identity-hiding exclusion.
- **Sample Size:** 73 queries against a 600-record non-sensitive corpus (`k = 5`).
- **Measured Metrics:**
  - **Recall@5:** `1.0`
  - **Precision@5:** `1.0`
  - **MRR:** `1.0`
  - **Sensitive Record Leaks:** `0`
  - **Retrieval Latency:** mean `0.877 ms`, median `0.806 ms`, P95 `1.366 ms`

## 4. Classification & Multilingual NLU Evaluation

### Deterministic Catalog Classifier (`classify_local(..., catalog=True)`)
- **Source:** 100-record deterministic stride sample from organizer `mock_grievance_history`.
- **Coverage:** `0.11` (11% matched deterministically; `0.89` abstention rate routed to LLM intake or human review).
- **Covered Accuracy:** `1.0` (100% accurate when a deterministic match is proposed).
- **Overall Accuracy:** `0.11`.
- **Latency:** mean `1.269 ms`, median `1.104 ms`, P95 `2.0 ms`.

### Multilingual WhatsApp NLU (`whatsapp_nlu.analyze_message`)
- **Source:** Documented 15-probe multilingual test suite (English, Hindi, Marathi, Hinglish, Roman Marathi).
- **Intent Accuracy:** `0.9333` (14/15)
- **Language Detection Accuracy:** `0.9333` (14/15)
- **Latency:** mean `0.234 ms`, median `0.054 ms`, P95 `2.623 ms`.

## 5. External Providers & Not Evaluated Items

- **Langfuse Live Trace Export:** **Not Evaluated** (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `LANGFUSE_HOST` are empty in `.env`). Local privacy-safe audit/observability records remain active.
- **Gmail Live OAuth Sync:** **Not Evaluated** (`GMAIL_ENABLED` / Google OAuth client credentials are not configured in `.env`). Covered by mocked integration tests.
