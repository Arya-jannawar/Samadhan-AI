# Railway Environment Configuration Checklist

Never commit real secrets to Git. Set these variables in each Railway service's **Variables** tab.

## 1. Backend Service (`samadhan-api`)

| Variable | Required | Example / Notes |
|---|---|---|
| `SAMADHAN_ENVIRONMENT` | Yes | `production` |
| `SAMADHAN_LOG_LEVEL` | Yes | `INFO` |
| `SAMADHAN_DATA_DIR` | Yes | `/data` (Railway persistent volume mount) |
| `SAMADHAN_DATABASE_URL` | Yes | `sqlite:////data/samadhan.db` |
| `SAMADHAN_AUTH_ENABLED` | Yes | `true` |
| `SAMADHAN_JWT_SECRET` | Yes | Strong 32+ byte base64 secret (never placeholder) |
| `SAMADHAN_JWT_ALGORITHM` | Yes | `HS256` |
| `SAMADHAN_ACCESS_TOKEN_MINUTES` | Yes | `15` |
| `SAMADHAN_JWT_ISSUER` | Yes | `samadhan-ai` |
| `SAMADHAN_JWT_AUDIENCE` | Yes | `samadhan-ai-api` |
| `SAMADHAN_CORS_ORIGINS` | Yes | `https://<citizen-domain>,https://<officer-domain>` |
| `GROQ_API_KEY` | Optional | Groq free-tier key for LLM/Whisper |
| `GEMINI_API_KEY` | Optional | Gemini fallback key |
| `WHATSAPP_ENABLED` | Optional | `true` or `false` |
| `WHATSAPP_ACCESS_TOKEN` | If WA enabled | Meta Graph API token |
| `WHATSAPP_PHONE_NUMBER_ID` | If WA enabled | Meta phone number ID |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | If WA enabled | Meta WABA ID |
| `WHATSAPP_APP_SECRET` | If WA enabled | Meta app secret for `X-Hub-Signature-256` |
| `WHATSAPP_VERIFY_TOKEN` | If WA enabled | Webhook verification token |
| `WHATSAPP_PORTAL_URL` | If WA enabled | `https://<citizen-domain>` |
| `GMAIL_ENABLED` | Optional | `true` or `false` |
| `GMAIL_CLIENT_ID` | If Gmail enabled | Google OAuth client ID |
| `GMAIL_CLIENT_SECRET` | If Gmail enabled | Google OAuth client secret |
| `GMAIL_REDIRECT_URI` | If Gmail enabled | `https://<backend-domain>/api/v1/gmail/oauth/callback` |
| `GMAIL_PORTAL_URL` | If Gmail enabled | `https://<citizen-domain>` |
| `LANGFUSE_PUBLIC_KEY` | Optional | Langfuse public key |
| `LANGFUSE_SECRET_KEY` | Optional | Langfuse secret key |
| `LANGFUSE_HOST` | Optional | Langfuse host URL |

## 2. Frontend Services (`samadhan-citizen` & `samadhan-officer`)

| Variable | Scope | Notes |
|---|---|---|
| `VITE_API_BASE_URL` | Build arg | `https://<backend-domain>/api/v1` (or `/api/v1` with `API_UPSTREAM_URL`) |
| `API_UPSTREAM_URL` | Runtime (optional) | `https://<backend-domain>` if proxying `/api/*` through `serve-spa.mjs` |
| `VITE_DEMO_LOGIN` | Build arg | `false` in production |
| `VITE_PHASE10_LAB` | Build arg | `false` in production |
| `VITE_LIVE_POLICY` | Build arg | `false` in production |
