# Performance Benchmarks (Feature 14)

**Measurement Date:** 2026-12-30T13:49:56Z  
**Environment:** Windows 10 (`Windows-10-10.0.26300-SP0`), Python `3.11.9`, FastAPI `TestClient`, isolated temporary SQLite database  
**Source:** `services/api/benchmarks/feature14_eval.py` -> `docs/evaluation_results.json`

| Operation | Sample Size | Mean (ms) | Median (ms) | P95 (ms) | Error Rate |
|---|---:|---:|---:|---:|---:|
| `GET /api/v1/health/ready` | 10 | 51.164 | 48.573 | 72.280 | 0.0% |
| `POST /api/v1/auth/register` | 1 | 98.399 | 98.399 | 98.399 | 0.0% |
| `POST /api/v1/grievance-drafts` | 5 | 18.622 | 15.926 | 28.729 | 0.0% |
| `POST /api/v1/privacy/anonymous/submit` + `track` | 1 | 34.944 | 34.944 | 34.944 | 0.0% |
| Local TF-IDF RAG Retrieval (`k=5`, 600 docs) | 73 | 0.877 | 0.806 | 1.366 | 0.0% |
| Deterministic Classifier (`classify_local`) | 100 | 1.269 | 1.104 | 2.000 | 0.0% |
| Multilingual NLU (`analyze_message`) | 15 | 0.234 | 0.054 | 2.623 | 0.0% |

**Note:** External LLM/STT/Graph API latencies depend on upstream provider network conditions (Groq, Gemini, Meta Graph API) and are excluded from local deterministic benchmarks to avoid consuming free-tier quotas.
