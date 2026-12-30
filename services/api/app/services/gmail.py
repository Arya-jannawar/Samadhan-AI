"""Gmail API OAuth 2.0, incremental History polling, email parsing, and grievance intake."""

import base64
import email.utils
import logging
import time
from email.message import EmailMessage
from html.parser import HTMLParser
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.attachments import LIMIT as ATTACHMENT_LIMIT
from app.api.v1.attachments import resolve_media_type
from app.core.config import settings
from app.core.email import normalize_email
from app.core.errors import DomainError
from app.core.gmail import GmailSettings
from app.models import DraftAttachment, Grievance, GrievanceDraft, User
from app.models.gmail import GmailConnection, GmailProcessedMessage, GmailThreadState
from app.schemas.grievance_draft import DraftCreate
from app.services.classification import classify_local
from app.services.extraction import extract_local
from app.services.grievance_draft import change_draft, create_draft, require_read
from app.services.grievance_registration import confirm, preview
from app.services.whatsapp_nlu import analyze_message

logger = logging.getLogger(__name__)

GMAIL_SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
)
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


class _SafeTextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._skip = False
        self._chunks: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style"):
            self._skip = True

    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style"):
            self._skip = False
        elif tag.lower() in ("p", "br", "div", "li"):
            self._chunks.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self._chunks.append(data)

    def text(self) -> str:
        return " ".join("".join(self._chunks).split())


def html_to_text(raw_html: str) -> str:
    parser = _SafeTextExtractor()
    parser.feed(raw_html)
    parser.close()
    return parser.text()


def oauth_authorize_url(cfg: GmailSettings, state: str) -> str:
    params = {
        "client_id": cfg.client_id,
        "redirect_uri": cfg.redirect_uri,
        "response_type": "code",
        "scope": " ".join(GMAIL_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def exchange_code(db: Session, cfg: GmailSettings, code: str) -> GmailConnection:
    now = int(time.time())
    try:
        tok_resp = httpx.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": cfg.client_id,
                "client_secret": cfg.client_secret.get_secret_value(),
                "redirect_uri": cfg.redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=8,
            follow_redirects=False,
        )
    except httpx.HTTPError as exc:
        raise DomainError("gmail_oauth_failed", "OAuth exchange failed", 502) from exc
    if not tok_resp.is_success:
        raise DomainError("gmail_oauth_failed", "OAuth exchange rejected", 400)
    tok = tok_resp.json()
    access = tok.get("access_token")
    refresh = tok.get("refresh_token", "")
    expires_in = int(tok.get("expires_in") or 3600)
    if not isinstance(access, str) or not access:
        raise DomainError("gmail_oauth_failed", "Missing access token", 400)

    prof = httpx.get(
        f"{GMAIL_API_BASE}/profile",
        headers={"Authorization": f"Bearer {access}"},
        timeout=5,
        follow_redirects=False,
    )
    if not prof.is_success:
        raise DomainError("gmail_profile_failed", "Unable to verify Gmail profile", 400)
    profile = prof.json()
    mailbox = normalize_email(profile.get("emailAddress", ""))
    if mailbox != normalize_email(cfg.mailbox):
        raise DomainError("gmail_mailbox_mismatch", "Authorized mailbox does not match configuration", 403)

    conn = db.get(GmailConnection, mailbox)
    if conn is None:
        conn = GmailConnection(mailbox=mailbox)
        db.add(conn)
    conn.access_token = access
    if refresh:
        conn.refresh_token = refresh
    conn.token_expires_at = now + expires_in
    conn.status = "connected"
    if profile.get("historyId") and not conn.history_id:
        conn.history_id = str(profile["historyId"])
    conn.updated_at = now
    db.commit()
    return conn


def ensure_access_token(db: Session, cfg: GmailSettings, conn: GmailConnection) -> str:
    now = int(time.time())
    if conn.status == "disconnected":
        raise DomainError("gmail_disconnected", "Gmail account is disconnected", 409)
    if conn.access_token and conn.token_expires_at > now + 60:
        return conn.access_token
    if not conn.refresh_token:
        conn.status = "revoked"
        db.commit()
        raise DomainError("gmail_revoked", "Gmail authorization expired or revoked", 401)
    try:
        resp = httpx.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": cfg.client_id,
                "client_secret": cfg.client_secret.get_secret_value(),
                "refresh_token": conn.refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=8,
            follow_redirects=False,
        )
    except httpx.HTTPError as exc:
        raise DomainError("gmail_unavailable", "Unable to refresh Gmail token", 503) from exc
    if resp.status_code in (400, 401):
        conn.status = "revoked"
        conn.access_token = ""
        db.commit()
        raise DomainError("gmail_revoked", "Gmail authorization was revoked", 401)
    if not resp.is_success:
        raise DomainError("gmail_unavailable", "Unable to refresh Gmail token", 503)
    data = resp.json()
    conn.access_token = data["access_token"]
    conn.token_expires_at = now + int(data.get("expires_in") or 3600)
    conn.status = "connected"
    conn.updated_at = now
    db.commit()
    return conn.access_token


def disconnect_mailbox(db: Session, mailbox: str) -> None:
    conn = db.get(GmailConnection, normalize_email(mailbox))
    if conn:
        conn.access_token = ""
        conn.refresh_token = ""
        conn.token_expires_at = 0
        conn.status = "disconnected"
        conn.updated_at = int(time.time())
        db.commit()


def _decode_b64url(data: str) -> bytes:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _header_map(payload: dict) -> dict[str, str]:
    headers = {}
    for h in payload.get("headers") or []:
        if isinstance(h, dict) and isinstance(h.get("name"), str) and isinstance(h.get("value"), str):
            headers[h["name"].lower()] = h["value"].strip()
    return headers


def is_automated_or_loop(headers: dict[str, str], sender: str, cfg: GmailSettings) -> bool:
    if sender == normalize_email(cfg.mailbox):
        return True
    auto_sub = headers.get("auto-submitted", "").lower()
    if auto_sub and auto_sub != "no":
        return True
    if headers.get("x-autoreply") or headers.get("x-auto-response-suppress"):
        return True
    if headers.get("precedence", "").lower() in ("bulk", "list", "junk"):
        return True
    if headers.get("list-unsubscribe"):
        return True
    return False


def extract_email_parts(message: dict) -> tuple[str, str, list[dict]]:
    """Return (body_text, subject, attachment_stubs) from a Gmail message resource."""
    payload = message.get("payload") or {}
    headers = _header_map(payload)
    subject = headers.get("subject", "")
    plain_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[dict] = []

    def walk(part: dict):
        mime = (part.get("mimeType") or "").lower()
        body = part.get("body") or {}
        filename = part.get("filename") or ""
        if filename and body.get("attachmentId"):
            attachments.append(
                {
                    "attachment_id": body["attachmentId"],
                    "filename": filename,
                    "mime_type": mime,
                    "size": int(body.get("size") or 0),
                }
            )
        elif body.get("data"):
            decoded = _decode_b64url(body["data"]).decode("utf-8", errors="replace")
            if mime == "text/plain":
                plain_parts.append(decoded)
            elif mime == "text/html":
                html_parts.append(html_to_text(decoded))
        for sub in part.get("parts") or []:
            walk(sub)

    walk(payload)
    text = "\n".join(plain_parts).strip() if plain_parts else "\n".join(html_parts).strip()
    return text, subject, attachments


def _send_gmail_reply(
    access_token: str, to_email: str, subject: str, thread_id: str, body: str
) -> bool:
    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject or 'Samadhan AI'}"
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    try:
        resp = httpx.post(
            f"{GMAIL_API_BASE}/messages/send",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"raw": raw, "threadId": thread_id},
            timeout=8,
            follow_redirects=False,
        )
        return resp.is_success
    except httpx.HTTPError:
        return False


def _download_attachment(
    access_token: str, msg_id: str, att_stub: dict, max_bytes: int
) -> tuple[str, bytes] | None:
    limit = min(max_bytes, ATTACHMENT_LIMIT)
    if att_stub.get("size", 0) > limit:
        return None
    try:
        resp = httpx.get(
            f"{GMAIL_API_BASE}/messages/{msg_id}/attachments/{att_stub['attachment_id']}",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=8,
            follow_redirects=False,
        )
        if not resp.is_success:
            return None
        data = _decode_b64url(resp.json()["data"])
        if len(data) > limit:
            return None
        media_type = resolve_media_type(att_stub.get("mime_type"), data)
        return media_type, data
    except (httpx.HTTPError, DomainError, KeyError, ValueError):
        return None


def process_gmail_message(
    db: Session, cfg: GmailSettings, access_token: str, msg: dict
) -> str:
    msg_id = str(msg.get("id") or "")
    thread_id = str(msg.get("threadId") or msg_id)
    now = int(time.time())
    if not msg_id:
        return "ignored"
    if db.get(GmailProcessedMessage, msg_id) is not None:
        return "duplicate"

    headers = _header_map(msg.get("payload") or {})
    _, raw_addr = email.utils.parseaddr(headers.get("from", ""))
    try:
        sender = normalize_email(raw_addr)
    except ValueError:
        db.add(GmailProcessedMessage(message_id=msg_id, thread_id=thread_id, status="ignored", processed_at=now))
        db.commit()
        return "ignored"

    if is_automated_or_loop(headers, sender, cfg):
        db.add(GmailProcessedMessage(message_id=msg_id, thread_id=thread_id, status="ignored", processed_at=now))
        db.commit()
        return "ignored"

    body_text, subject, att_stubs = extract_email_parts(msg)
    combined = f"{subject}\n{body_text}".strip() if subject else body_text
    if not combined:
        db.add(GmailProcessedMessage(message_id=msg_id, thread_id=thread_id, status="ignored", processed_at=now))
        db.commit()
        return "ignored"

    user = db.scalar(select(User).where(User.email == sender, User.is_active.is_(True)))
    verified = user is not None

    thread = db.get(GmailThreadState, thread_id)
    if thread is None:
        thread = GmailThreadState(
            thread_id=thread_id,
            owner_id=user.id if user else None,
            sender_email=sender,
            verified_sender=verified,
            preferred_language="en",
            current_intent="idle",
            supplied_fields={},
            missing_fields=[],
            pending_confirmation=False,
            updated_at=now,
        )
        db.add(thread)
        db.flush()
    elif thread.owner_id and user and thread.owner_id != user.id:
        # Never allow cross-account thread hijacking
        db.add(GmailProcessedMessage(message_id=msg_id, thread_id=thread_id, status="ignored", processed_at=now))
        db.commit()
        return "ignored"

    nlu = analyze_message(
        combined,
        current_lang=thread.preferred_language,
        current_style=thread.preferred_language,
        has_active_draft=thread.active_draft_id is not None,
        pending_confirmation=thread.pending_confirmation,
    )
    thread.preferred_language = nlu.language
    thread.current_intent = nlu.intent
    thread.updated_at = now

    portal_base = cfg.portal_url or "https://samadhan.example"
    reply_text = ""

    if not verified or user is None:
        reply_text = (
            "Please register or sign in with this email address in Samadhan AI before submitting or tracking grievances: "
            f"{portal_base}"
        )
    elif nlu.intent in ("spam_malicious", "unrelated", "greeting", "help_request", "general_info"):
        if nlu.intent == "spam_malicious":
            reply_text = "Request blocked. Only authorized citizen grievance submissions are supported."
        elif nlu.intent == "greeting":
            reply_text = (
                "Welcome to Samadhan AI. Reply with your grievance details (including locality, taluka, and date YYYY-MM-DD) to save a draft."
            )
        else:
            reply_text = (
                "Send your grievance description with locality, taluka, and date (YYYY-MM-DD) to start a draft, or TRACK <reference> to check status."
            )
    elif nlu.intent == "status_tracking":
        ref = nlu.entities.reference or thread.authorized_reference
        case = (
            db.scalar(
                select(Grievance).where(
                    Grievance.owner_id == user.id,
                    Grievance.reference == ref,
                    Grievance.sensitive_snapshot.is_(False),
                    Grievance.identity_hiding_snapshot.is_(False),
                )
            )
            if ref
            else None
        )
        if case:
            thread.authorized_reference = case.reference
            reply_text = f"Grievance {case.reference} status: {case.status.replace('_', ' ')}. View details: {portal_base}/track"
        else:
            reply_text = f"Sign in to view your grievance status: {portal_base}/track"
    elif nlu.intent == "grievance_cancellation" and thread.active_draft_id:
        draft = db.get(GrievanceDraft, thread.active_draft_id)
        if draft and draft.owner_id == user.id and draft.state not in ("confirmed", "abandoned"):
            with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as owned:
                change_draft(owned, user.id, draft.id, draft.version, abandon=True)
        thread.active_draft_id = None
        thread.pending_confirmation = False
        thread.supplied_fields = {}
        thread.missing_fields = []
        reply_text = "Draft cancelled. No grievance was registered."
    elif nlu.intent == "grievance_confirmation" and thread.active_draft_id:
        draft = db.get(GrievanceDraft, thread.active_draft_id)
        if draft and draft.owner_id == user.id:
            with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as pv_db:
                pv = preview(pv_db, user.id, draft.id, settings, catalog=True)
            with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as owned:
                grievance = confirm(
                    owned,
                    user.id,
                    draft.id,
                    pv.draft.version,
                    pv.preview_token,
                    settings,
                    receipt_service=True,
                )
            thread.active_draft_id = None
            thread.pending_confirmation = False
            thread.supplied_fields = {}
            thread.missing_fields = []
            thread.authorized_reference = grievance.reference
            reply_text = f"Grievance registered. Reference: {grievance.reference}"
    else:
        require_read(db, user.id, user.id)
        active = db.get(GrievanceDraft, thread.active_draft_id) if thread.active_draft_id else None
        if active and (active.owner_id != user.id or active.state in ("confirmed", "abandoned")):
            active = None
        with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as owned:
            if active is not None and nlu.intent == "complaint_clarification":
                patch = {
                    k: v
                    for k, v in {
                        "locality": nlu.entities.locality or active.locality,
                        "taluka": nlu.entities.taluka or active.taluka,
                        "language": nlu.language,
                    }.items()
                    if v is not None
                }
                draft = change_draft(owned, user.id, active.id, active.version, changes=patch)
            else:
                draft = create_draft(
                    owned,
                    user.id,
                    DraftCreate(
                        complaint_text=body_text or combined,
                        locality=nlu.entities.locality,
                        taluka=nlu.entities.taluka,
                        language=nlu.language,
                    ),
                )
                thread.active_draft_id = draft.id
                thread.supplied_fields = {}
            draft_row = owned.get(GrievanceDraft, draft.id)
            extraction = extract_local(draft_row)
            classification = classify_local(owned, draft_row.complaint_text, catalog=True)

        if att_stubs and db.get(DraftAttachment, draft.id) is None:
            downloaded = _download_attachment(access_token, msg_id, att_stubs[0], cfg.attachment_max_bytes)
            if downloaded is not None:
                mtype, content = downloaded
                db.add(DraftAttachment(draft_id=draft.id, media_type=mtype, content=content))

        supplied = dict(thread.supplied_fields or {})
        if draft.locality:
            supplied["locality"] = draft.locality
        if draft.taluka:
            supplied["taluka"] = draft.taluka
        if nlu.entities.incident_date:
            supplied["incident_date"] = nlu.entities.incident_date
        elif extraction.incident_date:
            supplied["incident_date"] = extraction.incident_date.isoformat()
        thread.supplied_fields = supplied
        missing = [f for f in extraction.missing_information if f not in supplied]
        thread.missing_fields = missing

        if nlu.intent == "emergency_sensitive":
            thread.pending_confirmation = False
            reply_text = f"Urgent/sensitive draft saved for human review: {portal_base}/draft/{draft.id}"
        elif not missing:
            thread.pending_confirmation = True
            cat_str = classification.candidate_category_id or "Pending review"
            reply_text = (
                f"Summary: Category={cat_str}, Locality={supplied.get('locality')}, "
                f"Taluka={supplied.get('taluka')}, Date={supplied.get('incident_date')}. "
                f"Reply CONFIRM to submit or CANCEL to discard. Portal: {portal_base}/draft/{draft.id}"
            )
        else:
            thread.pending_confirmation = False
            reply_text = (
                f"Draft saved. Please reply with missing details ({', '.join(missing)}), "
                f"or review in portal: {portal_base}/draft/{draft.id}"
            )

    if reply_text:
        _send_gmail_reply(access_token, sender, subject, thread_id, reply_text)

    db.add(
        GmailProcessedMessage(
            message_id=msg_id, thread_id=thread_id, status="processed", processed_at=now
        )
    )
    db.commit()
    return "processed"


def poll_mailbox(db: Session, cfg: GmailSettings) -> dict[str, int]:
    """Incrementally poll Gmail using History API, falling back to bounded label listing."""
    conn = db.get(GmailConnection, normalize_email(cfg.mailbox))
    if conn is None or conn.status != "connected":
        return {"processed": 0, "ignored": 0}
    token = ensure_access_token(db, cfg, conn)
    headers = {"Authorization": f"Bearer {token}"}
    message_ids: list[str] = []
    latest_history = conn.history_id

    if conn.history_id:
        hist = httpx.get(
            f"{GMAIL_API_BASE}/history",
            headers=headers,
            params={"startHistoryId": conn.history_id, "historyTypes": "messageAdded"},
            timeout=8,
            follow_redirects=False,
        )
        if hist.status_code == 404:
            conn.history_id = None
        elif hist.is_success:
            hdata = hist.json()
            latest_history = str(hdata.get("historyId") or conn.history_id)
            for item in hdata.get("history") or []:
                for added in item.get("messagesAdded") or []:
                    mid = (added.get("message") or {}).get("id")
                    if mid:
                        message_ids.append(mid)

    if not conn.history_id:
        lst = httpx.get(
            f"{GMAIL_API_BASE}/messages",
            headers=headers,
            params={"q": f"label:{cfg.intake_label}", "maxResults": 20},
            timeout=8,
            follow_redirects=False,
        )
        if lst.is_success:
            for item in lst.json().get("messages") or []:
                if item.get("id"):
                    message_ids.append(item["id"])

    counts = {"processed": 0, "ignored": 0}
    for mid in dict.fromkeys(message_ids):
        if db.get(GmailProcessedMessage, mid) is not None:
            continue
        m_resp = httpx.get(
            f"{GMAIL_API_BASE}/messages/{mid}",
            headers=headers,
            params={"format": "full"},
            timeout=8,
            follow_redirects=False,
        )
        if not m_resp.is_success:
            continue
        m_json = m_resp.json()
        if m_json.get("historyId"):
            latest_history = str(m_json["historyId"])
        outcome = process_gmail_message(db, cfg, token, m_json)
        if outcome in counts:
            counts[outcome] += 1

    if latest_history:
        conn.history_id = latest_history
        conn.updated_at = int(time.time())
        db.commit()
    return counts
