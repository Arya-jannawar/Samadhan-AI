# WhatsApp Cloud API

Use the regular FastAPI application and the citizen portal. Keep the officer lab and its fictional WhatsApp sandbox private. The cloud routes are disabled by default. Apply the database migration even when the channel is off so the readiness check sees the latest revision.

## Configure the server

1. Follow [Meta’s Cloud API setup](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started) to create a WhatsApp app and select a test sender. Add your test recipient in Meta. Use fictional reports while testing.
2. Copy the WhatsApp section of [.env.example](../.env.example) into the untracked root `.env` or your server secret manager. Enable `SAMADHAN_AUTH_ENABLED` and configure `SAMADHAN_JWT_SECRET` as described in that file. Keep all tokens server-side.
3. Fill in the settings below, set `WHATSAPP_ENABLED=true` and restart the API. The server rejects incomplete enabled configurations.

| Variable | Value |
| --- | --- |
| `WHATSAPP_ACCESS_TOKEN` | Meta token with `whatsapp_business_messaging` access to the sender. Replace the temporary test token before it expires. |
| `WHATSAPP_PHONE_NUMBER_ID` | Meta's numeric sender ID |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | WhatsApp Business Account ID (WABA ID) |
| `WHATSAPP_BUSINESS_NUMBER` | Actual WhatsApp sender number with country code, digits only. The portal uses this for the chat link. |
| `WHATSAPP_APP_SECRET` | App secret from Meta app settings. Used for webhook signatures and pairing digests. Rotating it requires citizens to unlink and pair again. |
| `WHATSAPP_VERIFY_TOKEN` | A separate random value you generate locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Enter the same value in Meta. |
| `WHATSAPP_API_VERSION` | Supported Graph API version shown in Meta's example request, including the leading v |
| `WHATSAPP_PORTAL_URL` | Public HTTPS citizen portal origin, such as `https://portal.example.org`. Serve client-side routes including /draft and /citizen/settings. |
| `WHATSAPP_APP_ID`, `WHATSAPP_WEBHOOK_URL` | Optional dashboard references. Setting them does not register a webhook. |

Run from the repository root with the project virtual environment active and the intended database configured.

```sh
python -m pip install -e .
python -m alembic upgrade head
python -m uvicorn app.main:app --no-access-log
```

## Connect and test

1. Route public HTTPS requests to `/api/v1/whatsapp/webhook` on the normal API. Preserve the raw request body and signature header. Disable query-string and body logging at the proxy because verification carries a token and incoming messages contain private text. Serve the authenticated portal API through its same-origin proxy.
2. In Meta's [webhook configuration](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/), enter the full callback URL, for example `https://portal.example.org/api/v1/whatsapp/webhook`, and your verify token. Verify and save. Subscribe to the WhatsApp Business Account `messages` field and ensure the app is subscribed to your WABA.
3. Sign in as a citizen, open **Settings → WhatsApp**, select your preferred portal language and request a code for your own phone. Send the displayed `LINK <code>` from that phone to the business number within ten minutes. Only send a code you requested yourself. Check the connection in Settings.
4. Send one text report. Open the returned draft link, sign in and review it before confirming registration. Send `TRACK <reference>` for your own ordinary case. Sensitive, identity-hidden, unknown-policy and inaccessible cases direct you to the portal. Send `HELP` for commands or `STOP` to unlink. Links expire after 30 days.

## Delivery boundaries

Only inbound text and direct text replies are supported. Media, delivery status notifications and unrelated account events are ignored. No proactive templates or automatic registration are sent. Each report becomes a separate draft in the language selected at pairing.

The API accepts signed messages less than 24 hours old and rejects timestamps more than five minutes ahead. It stores keyed digests for pairing and a receipt per message ID. The complaint stays in the normal draft workflow. Failed replies are retained for webhook retries. Successful replies are cleared, and receipts older than two days are pruned on subsequent traffic. A timeout after Meta accepts a reply can cause a repeated reply. Replaying the same message does not create another draft.

Run `python -m pytest services/api/tests/test_whatsapp_cloud.py` for offline tests against a disposable database with simulated Graph responses.
