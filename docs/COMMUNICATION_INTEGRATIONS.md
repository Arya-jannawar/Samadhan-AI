# Communication Integrations — WhatsApp Cloud API (Feature 3)

This document describes the end-to-end Meta WhatsApp Cloud API integration in Samadhan AI (`services/api`), covering inbound webhook processing, authenticated citizen pairing, outbound reply delivery, persistent delivery-status tracking, failure recovery, and manual live verification.

## 1. Architecture Overview

| Component | File | Responsibility |
| --- | --- | --- |
| Configuration | `services/api/app/core/whatsapp.py` | Validates `WHATSAPP_*` settings (`SecretStr` for tokens/secrets, HTTPS `WHATSAPP_PORTAL_URL`, HMAC-SHA256 pairing/sender digests). |
| Persistence | `services/api/app/models/whatsapp.py` | `WhatsAppLink` (citizen pairing challenge, hashed sender, language, expiry) and `WhatsAppReceipt` (idempotency key, lease, reply, delivery status, `provider_message_id`, retry metadata). |
| Migration | `services/api/alembic/versions/b7e91f2a3c45_whatsapp_delivery_tracking.py` | Adds persistent delivery status, `provider_message_id`, `attempts`, `next_retry_at`, `status_updated_at`, and `last_error` to `whatsapp_receipts`. |
| Webhook & Pairing API | `services/api/app/api/v1/whatsapp.py` | `GET /api/v1/whatsapp/webhook` (challenge verification), `POST /api/v1/whatsapp/webhook` (HMAC-SHA256 signature verification, inbound messages, delivery statuses), and `/api/v1/whatsapp/link` (`GET`, `POST`, `DELETE`). |
| Delivery & State Service | `services/api/app/services/whatsapp.py` | Account pairing, greeting/help/tracking/draft routing, Graph API `send_text`, retryable vs. permanent error classification, and monotonic status updates. |
| Citizen Portal UI | `apps/citizen-portal/src/WhatsAppSettings.tsx` | Authenticated **Settings -> WhatsApp** pairing and unlink controls. |

## 2. Inbound & Outbound Message Flow

1. **Webhook verification (`GET /api/v1/whatsapp/webhook`)**: Validates `hub.mode == "subscribe"` and constant-time compares `hub.verify_token`.
2. **Signature & scope validation (`POST /api/v1/whatsapp/webhook`)**:
   - Enforces a 1 MiB body limit and verifies `X-Hub-Signature-256` against `WHATSAPP_APP_SECRET`.
   - Filters events to matching `WHATSAPP_BUSINESS_ACCOUNT_ID` and `WHATSAPP_PHONE_NUMBER_ID`.
   - Rejects messages older than 24 hours or more than 5 minutes in the future.
3. **Idempotency & routing (`deliver`)**:
   - Deduplicates by `SHA-256(phone_number_id:message_id)`.
   - Transitions `WhatsAppReceipt.status` through `received` -> `processing` -> `processed` -> `pending_delivery`.
   - `LINK <code>`: Binds the sender digest to the citizen account for 30 days and clears the one-time challenge.
   - Unlinked senders receive pairing instructions pointing to `/citizen/settings`.
   - Unsupported media/message types (e.g., `image`, `audio`, `location`) receive a safe text-only notice without creating drafts.
   - Greetings (`HI`, `HELLO`, `HEY`, `START`, `NAMASTE`, etc.) and `HELP` commands return welcome/help instructions without creating drafts.
   - `TRACK <reference>` returns status only for the linked owner's non-sensitive, non-identity-hiding grievances.
   - Other text (1..10,000 chars) creates a `GrievanceDraft` via `create_draft` inside a savepoint and returns `/draft/<id>` for portal review and confirmation.
4. **Outbound send (`send_text`)**:
   - Calls `POST https://graph.facebook.com/{api_version}/{phone_number_id}/messages`.
   - Requires HTTP `2xx` **and** a non-empty `messages[0]["id"]` (`wamid`) before marking `accepted_by_provider`.
   - Never marks a message as `delivered` from the Graph API HTTP `200` alone.

## 3. Persistent Delivery Status Tracking

`WhatsAppReceipt.status` tracks the full lifecycle:

`received` -> `processing` -> `processed` -> `pending_delivery` / `retry_pending` -> `accepted_by_provider` -> `sent` -> `delivered` -> `read` (or `failed`).

Meta delivery-status webhook events (`value.statuses[]`) are matched by `provider_message_id` and applied monotonically using `STATUS_RANK`, so duplicate or out-of-order events (e.g., `sent` arriving after `delivered` or `read`) never revert status.

## 4. Failure Recovery & Security

- **Retryable failures** (network errors, `429`, `5xx`, `401`/`403` token errors, or `2xx` missing `messages[0].id`): Increment `attempts`, record `next_retry_at` with bounded exponential backoff (`min(300, 2 ** attempts)` seconds, up to `MAX_ATTEMPTS = 5`), set `retry_pending`, and return HTTP `503` so Meta retries.
- **Permanent failures** (`400`/`404` or exhausted retries): Set `status = "failed"`, clear `reply`, and return `200` to stop infinite retries.
- **Unknown outcome protection**: Receipts with an existing `provider_message_id` or active 30s `lease_until` are never resent.
- **Privacy**: Tokens and secrets are never logged; phone numbers are masked (`****1234`) in logs; pairing/sender keys use HMAC-SHA256 digests.

## 5. Manual Live Verification Instructions

1. Ensure the database is migrated to the latest revision (`b7e91f2a3c45`) and start the API from the repository root (where `.env` is located):
   ```powershell
   .venv\Scripts\python.exe -m alembic upgrade head
   .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
   ```
2. Expose port `8000` over HTTPS using your configured tunnel (`WHATSAPP_PORTAL_URL` / `WHATSAPP_WEBHOOK_URL`, e.g., `ngrok http 8000`).
3. In the Meta App Dashboard -> **WhatsApp -> Configuration**, verify the callback URL (`https://<your-tunnel>/api/v1/whatsapp/webhook`) and verify token, and ensure the `messages` webhook field is subscribed.
4. Sign in to the Citizen Portal, open **Settings -> WhatsApp**, enter your authorized test recipient number, and click **Get linking code**.
5. From that WhatsApp number, send `LINK <code>` to `WHATSAPP_BUSINESS_NUMBER`, then send `Hi` (verify no draft is created), then send a fictional complaint text (verify draft link reply and `sent`/`delivered`/`read` status updates in `whatsapp_receipts`).

## 6. Feature 4 — Multilingual Conversation & Intent Detection

| Component | File | Responsibility |
| --- | --- | --- |
| Multilingual NLU | `services/api/app/services/whatsapp_nlu.py` | Detects English, Hindi, Marathi, Hinglish, Roman Marathi, and mixed-language inputs; classifies 12 intents with deterministic rules first and optional schema-validated LLM fallback; extracts locality, taluka, date, urgency, and reference. |
| Conversation State | `services/api/app/models/whatsapp.py` (`WhatsAppConversation`) | Persists `preferred_language`, `reply_style`, `current_intent`, `active_draft_id`, `supplied_fields`, `missing_fields`, `pending_confirmation`, and `authorized_reference` per `owner_id` across restarts. |
| Migration | `services/api/alembic/versions/c8f12a4b5d67_whatsapp_conversations.py` | Creates `whatsapp_conversations` table on top of `b7e91f2a3c45`. |

### Supported Intents & Guardrails
- **Intents**: `greeting`, `new_grievance`, `complaint_clarification`, `grievance_confirmation`, `grievance_cancellation`, `status_tracking`, `resolution_dispute`, `general_info`, `help_request`, `emergency_sensitive`, `unrelated`, `spam_malicious`.
- **Language switching**: Citizens can switch mid-conversation using `LANG EN`, `LANG HI`, `LANG MR`, `HINGLISH`, or `ROMAN MARATHI` (or natural phrases like `speak in hindi`).
- **Clarification & confirmation**: Missing fields (`locality`, `taluka`, `incident_date`) are requested without repeating answered questions; citizens can correct fields before confirming (`CONFIRM` registers once via `preview()` + `confirm()`; `CANCEL` abandons the draft without registering).
- **Responsible AI**: Prompt injection and officer impersonation are blocked (`spam_malicious`); emergency/sensitive complaints are flagged for human review and never auto-confirmed.

## 7. Feature 5 — WhatsApp Voice Notes & Multilingual Speech-to-Text

| Component | File | Responsibility |
| --- | --- | --- |
| Voice Service | `services/api/app/services/whatsapp_voice.py` | Retrieves media from Meta Graph API (`media_id` only, verified HTTPS Meta CDN host), validates audio magic bytes (`.ogg`, `.wav`, `.mp3`, `.m4a`, `.webm`, `.flac`) and `WHATSAPP_VOICE_MAX_BYTES`, manages temporary files with guaranteed cleanup, and transcribes via Groq `whisper-large-v3-turbo`. |
| Configuration | `services/api/app/core/whatsapp.py`, `.env.example` | `WHATSAPP_VOICE_ENABLED`, `WHATSAPP_VOICE_MAX_BYTES` (default 5 MiB), `WHATSAPP_VOICE_MAX_SECONDS` (default 120s). |
| Webhook & Continuity | `services/api/app/api/v1/whatsapp.py`, `services/api/app/services/whatsapp.py` | Routes `audio` messages through the same `WhatsAppConversation` and `reply_for()` pipeline so voice and text turns share draft state, clarifications, corrections, and confirmation gates. |

## 8. Feature 6 — WhatsApp Image Evidence & GPS Location Processing

| Component | File | Responsibility |
| --- | --- | --- |
| Media & Location Service | `services/api/app/services/whatsapp_media.py` | Retrieves JPEG/PNG images via Meta Graph API (`media_id` only), enforces 2 MiB size and `4096x4096` dimension limits (decompression bomb guard), hashes with SHA-256, optionally runs Groq vision analysis (`WHATSAPP_VISION_MODEL`), and validates GPS coordinates (`[-90, 90]`, `[-180, 180]`). |
| Evidence Persistence | `services/api/app/models/whatsapp.py` (`WhatsAppEvidence`), `services/api/alembic/versions/d9a23b5c6e78_whatsapp_evidence.py` | Stores multiple photographs (deduplicated by SHA-256 per draft), captions, clearly labelled AI observations, GPS coordinates, and timestamps; syncs the primary image to `DraftAttachment`. |
| Authorized Evidence API | `services/api/app/api/v1/whatsapp.py` | `GET /api/v1/whatsapp/evidence/drafts/{draft_id}`, `GET /api/v1/whatsapp/evidence/grievances/{grievance_id}`, and `GET /api/v1/whatsapp/evidence/files/{evidence_id}` restricted to the draft/grievance owner or authorized staff (`staff_scope`), with `attachment.download` audit logging. |

## 9. Feature 7 — WhatsApp Grievance Tracking, Disputes, and Reopening

- **Natural-Language Tracking (`whatsapp_nlu.py`, `whatsapp.py`)**: Supports English, Hindi, Marathi, Hinglish, and Roman Marathi status queries (`TRACK <ref>` or natural language), disambiguates multiple owned grievances by number or reference, and reports citizen-authorized status, category, department, submission date, `DepartmentTask` progress, `FieldReview` status, `SlaClock` / `SlaAdjustment` deadline + overdue flag, `SlaAlert` escalation status, and citizen-visible `CaseDecision` updates.
- **Resolution Disputes & Reopening**: Detects dispute intent, verifies ownership and `resolved` state, collects the dispute reason, requires explicit `CONFIRM` (or `CANCEL`), and submits via `casework.apply_locked(..., Command(action="dispute", ...))` so the original grievance transitions to `reopened` and appears in all existing officer portal views without creating duplicate grievances.

## 10. Feature 8 — Autonomous WhatsApp Notifications, SLA Reminders & Escalation Alerts

| Component | File | Responsibility |
| --- | --- | --- |
| Outbox & Preferences | `services/api/app/models/whatsapp.py` (`WhatsAppNotification`, `WhatsAppLink`), `services/api/alembic/versions/e1b34c6d7f89_whatsapp_notifications_outbox.py` | Tracks `opted_in`, `notifications_paused`, `last_inbound_at` (24h window), and persistent outbox rows with `idempotency_key`, `status`, `retry_count`, `next_retry_at`, `provider_message_id`, and `failure_category`. |
| Notification & SLA Engine | `services/api/app/services/whatsapp_notifications.py` | Deterministic multilingual formatting (`en`/`hi`/`mr`), idempotent `enqueue_notification`, controlled-clock `scan_sla_and_reminders` (draft reminders, `SlaClock` warnings/breaches, overdue `DepartmentTask`s), `process_outbox` worker with 24h window/template compliance and bounded exponential backoff, and monotonic `record_notification_status`. |
| Citizen & Officer APIs | `services/api/app/api/v1/whatsapp.py` | `GET`/`PUT /api/v1/whatsapp/preferences`, `GET /api/v1/whatsapp/notifications`, `GET /api/v1/whatsapp/admin/notifications`, and `POST /api/v1/whatsapp/admin/notifications/{id}/retry`. |

## 11. Feature 9 — Gmail Integration & Automatic Grievance Intake

| Component | File | Responsibility |
| --- | --- | --- |
| Configuration | `services/api/app/core/gmail.py`, `.env.example` | `GMAIL_ENABLED`, `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REDIRECT_URI`, `GMAIL_MAILBOX`, `GMAIL_INTAKE_LABEL`, `GMAIL_POLL_INTERVAL_SECONDS`, `GMAIL_ATTACHMENT_MAX_BYTES`, `GMAIL_PORTAL_URL`. |
| Models & Migration | `services/api/app/models/gmail.py`, `services/api/alembic/versions/f2c45d7e8a90_gmail_integration.py` | `GmailConnection` (OAuth tokens, `history_id`, status), `GmailThreadState` (per-thread conversation state), `GmailProcessedMessage` (idempotent message log). |
| OAuth & Intake Service | `services/api/app/services/gmail.py` | OAuth 2.0 (`gmail.readonly`, `gmail.send` minimal scopes), automatic refresh & `invalid_grant` revocation detection, incremental History API polling with bounded label fallback, safe HTML-to-text, loop/spam filtering, verified citizen matching via `normalize_email`, attachment validation (`DraftAttachment`), and threaded clarification/confirmation replies. |
| Staff API | `services/api/app/api/v1/gmail.py`, `services/api/app/main.py` | Staff-only `/api/v1/gmail/status`, `/oauth/start`, `/oauth/callback`, `/connection` (`DELETE`), and `/poll`. |

### Google Cloud Console Setup (Manual)
1. In Google Cloud Console, enable the **Gmail API**.
2. Configure the **OAuth consent screen** (External or Internal), add test users if in Testing mode, and add only the `.../auth/gmail.readonly` and `.../auth/gmail.send` scopes.
3. Create an **OAuth 2.0 Client ID** (Web application) and add your callback URL (e.g., `https://<your-host>/api/v1/gmail/oauth/callback` or `http://127.0.0.1:8000/api/v1/gmail/oauth/callback`) under **Authorized redirect URIs**.
4. Set `GMAIL_*` variables in `.env`, run `alembic upgrade head`, and complete authorization via `GET /api/v1/gmail/oauth/start`.

## 12. Feature 10 — Intelligent Gmail Replies, Tracking & Automated Notifications

| Component | File | Responsibility |
| --- | --- | --- |
| Email Templates | `services/api/app/services/email_templates.py` | Multilingual (`en`/`hi`/`mr`) plain-text and HTML-escaped templates with sanitized headers and zero unresolved placeholders. |
| Unified Outbox & Preferences | `services/api/app/models/whatsapp.py` (`WhatsAppNotification`, `CommunicationPreference`), `services/api/alembic/versions/g3d56e8f9a01_unified_email_outbox.py` | Adds `thread_id`, `subject`, `html_body` for `channel="email"` and per-user `CommunicationPreference` (`email_opted_in`, `whatsapp_opted_in`, `preferred_channel`, `preferred_language`). |
| Threading, Tracking & Disputes | `services/api/app/services/gmail.py`, `services/api/app/api/v1/gmail.py` | Strips quoted replies (`strip_quoted_reply`), preserves `In-Reply-To`/`References`/`threadId`, supports natural-language tracking + multi-grievance disambiguation + confirmed `casework.apply_change` disputes, and processes the email outbox (`process_email_outbox`) distinguishing Gmail API acceptance (`sent`) from confirmed delivery. |

## 13. Feature 11 — Unified Omnichannel Communication & Cross-Channel Memory

| Component | File | Responsibility |
| --- | --- | --- |
| Adapter & Memory | `services/api/app/schemas/omnichannel.py`, `services/api/app/models/whatsapp.py` (`OmnichannelMemory`), `services/api/alembic/versions/h4e67f9a0b12_omnichannel_memory.py` | Normalizes inbound events (`ChannelMessage`) across `whatsapp`, `gmail`, `web`, and `voice`; persists `active_draft_id`, `expected_draft_version` (stale confirmation guard), `supplied_fields`, `missing_fields`, `last_channel`, and privacy-safe `recent_turns`. |
| Sync & Fallback | `services/api/app/services/omnichannel.py` | `sync_memory_turn`, `is_stale_confirmation`, `dispatch_with_fallback` (WhatsApp -> authorized Email fallback -> Portal retention), `build_citizen_omnichannel_view`, and `build_officer_timeline`. |
| Omnichannel API | `services/api/app/api/v1/omnichannel.py`, `services/api/app/main.py` | `GET /api/v1/omnichannel/me`, `POST /api/v1/omnichannel/drafts/{id}/select`, and `GET /api/v1/omnichannel/grievances/{id}/timeline`. |

## 14. Feature 12 — Integration Management, Health Monitoring & Automatic Recovery

| Component | File | Responsibility |
| --- | --- | --- |
| Models & Migration | `services/api/app/models/integrations.py`, `services/api/alembic/versions/i5f78a0b1c23_integration_monitoring.py` | Persists `IntegrationHealthRecord` (status, latency, last success/failure, error category, recovery status) and deduplicated `IntegrationAlert` rows. |
| Diagnostics & Recovery | `services/api/app/services/integrations.py` | Evaluates 15 backend integrations (`database`, `attachment_storage`, `whatsapp`, `gmail`, `groq_llm`, `gemini_llm`, `speech_to_text`, `embedding_model`, `vector_index`, `rag_pipeline`, `langgraph_workflow`, `langfuse`, `background_workers`, `notification_scheduler`, `sla_engine`), deduplicates/auto-resolves alerts, manages failed jobs, and recovers stalled `processing` jobs (`>120s`). |
| Admin API & Portal UI | `services/api/app/api/v1/integrations.py`, `apps/officer-portal/src/integrations.tsx`, `apps/officer-portal/src/App.tsx` | `system.manage_configuration`-gated endpoints (`/api/v1/integrations/dashboard`, `/{integration}/probe`, `/recover`, `/jobs/{id}/retry`, `/jobs/{id}/cancel`) and the **Integrations** view in the Officer Portal. |

## 15. Feature 13 — Anonymous Submission & Sensitive Identity Protection

| Component | File | Responsibility |
| --- | --- | --- |
| Models & Migration | `services/api/app/models/privacy.py`, `services/api/alembic/versions/j6a89b1c2d34_anonymous_privacy_modes.py` | `AnonymousSubmission` (HMAC-SHA256 `credential_hash`, `privacy_mode`, `redacted_summary`) and `IdentityDisclosureLog` (purpose-bound granted/denied disclosure records). |
| Privacy Service | `services/api/app/services/privacy_protection.py` | Deterministic `redact_pii`, `detect_sensitive_content`, `detect_confidential_request`, `create_anonymous_grievance`, `track_anonymous_grievance`, `dispute_anonymous_grievance`, `get_officer_privacy_view`, and `request_identity_disclosure` (audited via `privacy.anonymous_submit` / `privacy.identity_disclose`). |
| Privacy API | `services/api/app/api/v1/privacy.py`, `services/api/app/main.py` | `/api/v1/privacy/anonymous/submit`, `/track`, `/dispute`, `/grievances/{id}/officer-view`, and `/grievances/{id}/disclose`. |


## Feature 14 — Comprehensive Evaluation & Readiness

- **Evaluation Runner:** `services/api/benchmarks/feature14_eval.py` produces `docs/evaluation_results.json` on an isolated temporary SQLite DB using read-only organizer datasets (`D:\HackFusion 4\Deatils`).
- **Admin Evaluation Dashboard:** `GET /api/v1/integrations/evaluation` (`services/api/app/api/v1/integrations.py`) and Officer Portal `/admin/evaluation` (`apps/officer-portal/src/evaluation.tsx`).
- **Supporting Reports:** `docs/FEATURE_VERIFICATION_MATRIX.md`, `docs/EVALUATION_REPORT.md`, `docs/SECURITY_EVALUATION.md`, `docs/PERFORMANCE_BENCHMARKS.md`, and `docs/KNOWN_LIMITATIONS.md`.


## Railway Production Webhook & OAuth Callbacks

Once `samadhan-api` is deployed to Railway with HTTPS (`https://<backend-domain>`):

- **WhatsApp Cloud API Webhook Callback URL:** `https://<backend-domain>/api/v1/whatsapp/webhook`
  - Configure in Meta Developer Console -> WhatsApp -> Configuration using `WHATSAPP_VERIFY_TOKEN` and `WHATSAPP_APP_SECRET`.
- **Gmail OAuth 2.0 Redirect URI:** `https://<backend-domain>/api/v1/gmail/oauth/callback`
  - Add to Google Cloud Console -> APIs & Services -> Credentials -> Authorized redirect URIs and set `GMAIL_REDIRECT_URI` to the same URL.
