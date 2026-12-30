"""Gmail API OAuth 2.0, incremental History polling, email parsing, and grievance intake."""

import base64
import email.utils
import logging
import re
import time
from email.message import EmailMessage
from html.parser import HTMLParser
from urllib.parse import urlencode
from uuid import uuid4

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
from app.models.casework import CaseDecision
from app.models.gmail import GmailConnection, GmailProcessedMessage, GmailThreadState
from app.models.whatsapp import CommunicationPreference, WhatsAppNotification
from app.schemas.grievance_draft import DraftCreate
from app.services import casework
from app.services.classification import classify_local
from app.services.email_templates import _safe_header, render_email_template
from app.services.extraction import extract_local
from app.services.grievance_draft import change_draft, create_draft, require_read
from app.services.grievance_registration import confirm, preview
from app.services.omnichannel import sync_memory_turn
from app.services.privacy_protection import detect_confidential_request
from app.services.whatsapp import _format_grievance_status, _ordinary_grievance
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


def strip_quoted_reply(text: str) -> str:
    """Remove quoted email replies and signatures so old text is not re-processed."""
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(">"):
            continue
        if re.match(r"^On .+ wrote:$", stripped) or stripped.startswith("-----Original Message-----"):
            break
        if stripped == "--":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def _send_gmail_reply(
    access_token: str,
    to_email: str,
    subject: str,
    thread_id: str | None,
    body: str,
    *,
    in_reply_to: str | None = None,
    references: str | None = None,
    html_body: str | None = None,
) -> tuple[bool, str | None, bool, str | None]:
    msg = EmailMessage()
    msg["To"] = _safe_header(to_email)
    subj = subject if subject.lower().startswith("re:") else f"Re: {subject or 'Samadhan AI'}"
    msg["Subject"] = _safe_header(subj)
    if in_reply_to:
        msg["In-Reply-To"] = _safe_header(in_reply_to)
    if references:
        msg["References"] = _safe_header(references)
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    payload = {"raw": raw}
    if thread_id:
        payload["threadId"] = thread_id
    try:
        resp = httpx.post(
            f"{GMAIL_API_BASE}/messages/send",
            headers={"Authorization": f"Bearer {access_token}"},
            json=payload,
            timeout=8,
            follow_redirects=False,
        )
        if resp.is_success:
            data = resp.json() if resp.content else {}
            gid = data.get("id") if isinstance(data, dict) else None
            if isinstance(gid, str) and gid.strip():
                return True, gid.strip(), False, None
            return False, None, True, "missing_gmail_message_id"
        if resp.status_code in (401, 403, 429) or resp.status_code >= 500:
            return False, None, True, f"gmail_http_{resp.status_code}"
        return False, None, False, f"gmail_http_{resp.status_code}"
    except (httpx.HTTPError, ValueError):
        return False, None, True, "gmail_network_error"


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
    body_text = strip_quoted_reply(body_text)
    combined = f"{subject}\n{body_text}".strip() if subject else body_text
    if not combined:
        db.add(GmailProcessedMessage(message_id=msg_id, thread_id=thread_id, status="ignored", processed_at=now))
        db.commit()
        return "ignored"
    msg_id_hdr = headers.get("message-id")
    refs_hdr = " ".join(p for p in (headers.get("references"), msg_id_hdr) if p) or None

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

    text_for_nlu = (
        body_text
        if (thread.active_draft_id is not None or thread.pending_confirmation) and body_text
        else combined
    )
    nlu = analyze_message(
        text_for_nlu,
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
    dispute_exec = None
    supplied_map = dict(thread.supplied_fields or {})
    candidates = supplied_map.get("candidate_references") or []

    if (
        verified
        and user is not None
        and isinstance(candidates, list)
        and body_text.strip().isdigit()
        and 1 <= int(body_text.strip()) <= len(candidates)
    ):
        chosen_ref = candidates[int(body_text.strip()) - 1]
        case = _ordinary_grievance(db, user.id, chosen_ref)
        supplied_map.pop("candidate_references", None)
        thread.supplied_fields = supplied_map
        if case:
            thread.authorized_reference = case.reference
            reply_text = _format_grievance_status(db, case, now, cfg)
    elif not verified or user is None:
        reply_text = (
            "Please register or sign in with this email address in Samadhan AI before submitting or tracking grievances: "
            f"{portal_base}"
        )
    elif detect_confidential_request(body_text or combined) and not supplied_map.get("confidential_ack"):
        supplied_map["confidential_mode"] = True
        supplied_map["confidential_ack"] = True
        thread.supplied_fields = supplied_map
        reply_text = (
            "Note: Gmail exposes your email address and headers to the receiving service, so email cannot provide complete anonymity. "
            "We will hide your identity from routine officer workflows, or you may submit anonymously via the web portal: "
            f"{portal_base}/intake. Reply with your complaint details to proceed confidentially."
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
    elif nlu.intent == "resolution_dispute":
        ref = nlu.entities.reference or thread.authorized_reference
        case = _ordinary_grievance(db, user.id, ref) if ref else None
        if case is None:
            case = db.scalar(
                select(Grievance)
                .where(
                    Grievance.owner_id == user.id,
                    Grievance.status == "resolved",
                    Grievance.sensitive_snapshot.is_(False),
                    Grievance.identity_hiding_snapshot.is_(False),
                )
                .order_by(Grievance.created_at.desc())
                .limit(1)
            )
        if case is None:
            reply_text = f"Sign in to check or dispute your grievance: {portal_base}/track"
        elif case.status == "reopened":
            reply_text = f"Grievance {case.reference} is already reopened for officer review."
        elif case.status != "resolved":
            reply_text = f"Grievance {case.reference} has status {case.status.replace('_', ' ')} and cannot be disputed here."
        else:
            thread.authorized_reference = case.reference
            thread.current_intent = "dispute_confirmation"
            thread.pending_confirmation = True
            supplied_map["dispute_gid"] = case.id
            supplied_map["dispute_ref"] = case.reference
            supplied_map["dispute_reason"] = (body_text or combined)[:500]
            thread.supplied_fields = supplied_map
            reply_text = (
                f"Dispute summary for {case.reference}: \"{(body_text or combined)[:140]}\". "
                "Reply CONFIRM to submit this dispute or CANCEL to abort."
            )
    elif nlu.intent == "status_tracking":
        ref = nlu.entities.reference
        if ref:
            case = _ordinary_grievance(db, user.id, ref)
            if case:
                thread.authorized_reference = case.reference
                reply_text = _format_grievance_status(db, case, now, cfg)
            else:
                reply_text = f"Sign in to view your grievance status: {portal_base}/track"
        else:
            owned_cases = list(
                db.scalars(
                    select(Grievance)
                    .where(
                        Grievance.owner_id == user.id,
                        Grievance.sensitive_snapshot.is_(False),
                        Grievance.identity_hiding_snapshot.is_(False),
                    )
                    .order_by(Grievance.created_at.desc())
                    .limit(5)
                )
            )
            if not owned_cases:
                reply_text = f"Sign in to view your grievance status: {portal_base}/track"
            elif len(owned_cases) == 1:
                thread.authorized_reference = owned_cases[0].reference
                reply_text = _format_grievance_status(db, owned_cases[0], now, cfg)
            else:
                supplied_map["candidate_references"] = [c.reference for c in owned_cases]
                thread.supplied_fields = supplied_map
                listing = "; ".join(
                    f"{i}) {c.reference} ({c.status.replace('_', ' ')})"
                    for i, c in enumerate(owned_cases, start=1)
                )
                reply_text = f"Multiple grievances found: {listing}. Reply with the number or TRACK <reference>."
    elif supplied_map.get("dispute_gid") and body_text.strip().upper() in ("CANCEL", "ABORT"):
        for k in ("dispute_gid", "dispute_ref", "dispute_reason"):
            supplied_map.pop(k, None)
        thread.supplied_fields = supplied_map
        thread.pending_confirmation = False
        reply_text = "Dispute cancelled. Your grievance status was not changed."
    elif supplied_map.get("dispute_gid") and body_text.strip().upper() in ("CONFIRM", "YES", "SUBMIT"):
        case = db.get(Grievance, supplied_map["dispute_gid"])
        res_dec = (
            db.scalar(
                select(CaseDecision)
                .where(CaseDecision.grievance_id == case.id, CaseDecision.action == "resolve")
                .order_by(CaseDecision.version.desc())
                .limit(1)
            )
            if case
            else None
        )
        reason = supplied_map.get("dispute_reason") or "Citizen reported issue unresolved"
        for k in ("dispute_gid", "dispute_ref", "dispute_reason"):
            supplied_map.pop(k, None)
        thread.supplied_fields = supplied_map
        thread.pending_confirmation = False
        if case and case.owner_id == user.id and case.status == "resolved" and res_dec:
            dispute_exec = (case.id, case.version, res_dec.id, case.reference, reason)
        else:
            reply_text = f"Grievance is no longer in resolved state. {portal_base}/track"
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
            enqueue_email_notification(
                db,
                cfg,
                idempotency_key=f"email:registration_ack:{grievance.id}",
                recipient_id=user.id,
                recipient_email=sender,
                notification_type="registration_ack",
                grievance_id=grievance.id,
                thread_id=thread_id,
                reference=grievance.reference,
                now=now,
            )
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
            sync_memory_turn(
                db,
                user.id,
                channel="gmail",
                intent=nlu.intent,
                language=nlu.language,
                draft_id=draft.id,
                draft_version=draft.version,
                supplied=supplied,
                missing=[],
                pending_confirmation=True,
                now=now,
            )
            cat_str = classification.candidate_category_id or "Pending review"
            reply_text = (
                f"Summary: Category={cat_str}, Locality={supplied.get('locality')}, "
                f"Taluka={supplied.get('taluka')}, Date={supplied.get('incident_date')}. "
                f"Reply CONFIRM to submit or CANCEL to discard. Portal: {portal_base}/draft/{draft.id}"
            )
        else:
            thread.pending_confirmation = False
            sync_memory_turn(
                db,
                user.id,
                channel="gmail",
                intent=nlu.intent,
                language=nlu.language,
                draft_id=draft.id,
                draft_version=draft.version,
                supplied=supplied,
                missing=missing,
                pending_confirmation=False,
                now=now,
            )
            reply_text = (
                f"Draft saved. Please reply with missing details ({', '.join(missing)}), "
                f"or review in portal: {portal_base}/draft/{draft.id}"
            )

    db.add(
        GmailProcessedMessage(
            message_id=msg_id, thread_id=thread_id, status="processed", processed_at=now
        )
    )
    db.commit()

    if dispute_exec is not None:
        d_gid, d_ver, d_res, d_ref, d_note = dispute_exec
        with Session(bind=db.get_bind()) as case_db, case_db.begin():
            try:
                casework.apply_change(
                    case_db,
                    user.id,
                    d_gid,
                    None,
                    casework.Command(
                        action="dispute",
                        version=d_ver,
                        resolution=d_res,
                        note=d_note,
                        confirmed=True,
                    ),
                    str(uuid4()),
                )
                reply_text = f"Dispute submitted. Grievance {d_ref} is now reopened for officer review."
            except DomainError:
                reply_text = f"Grievance is no longer in resolved state. {portal_base}/track"

    if reply_text:
        _send_gmail_reply(
            access_token,
            sender,
            subject,
            thread_id,
            reply_text,
            in_reply_to=msg_id_hdr,
            references=refs_hdr,
        )
    return "processed"


def enqueue_email_notification(
    db: Session,
    cfg: GmailSettings,
    *,
    idempotency_key: str,
    recipient_id: str,
    recipient_email: str,
    notification_type: str,
    grievance_id: str | None = None,
    draft_id: str | None = None,
    thread_id: str | None = None,
    reference: str | None = None,
    detail: str | None = None,
    sensitive: bool = False,
    scheduled_at: int | None = None,
    now: int | None = None,
) -> WhatsAppNotification | None:
    ts = int(time.time()) if now is None else now
    existing = db.scalar(
        select(WhatsAppNotification).where(WhatsAppNotification.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return existing
    pref = db.get(CommunicationPreference, recipient_id)
    opted_out = pref is not None and (
        not pref.email_opted_in or pref.preferred_channel == "whatsapp"
    )
    lang = (pref.preferred_language if pref else "en") or "en"
    rendered = render_email_template(
        notification_type,
        lang,
        reference=reference,
        detail=detail,
        portal_url=cfg.portal_url,
        sensitive=sensitive,
    )
    status = "cancelled" if opted_out else "pending"
    row = WhatsAppNotification(
        id=str(uuid4()),
        idempotency_key=idempotency_key,
        grievance_id=grievance_id,
        draft_id=draft_id,
        recipient_id=recipient_id,
        notification_type=notification_type,
        channel="email",
        language=lang,
        template_name=f"email_{notification_type}",
        template_params=[recipient_email],
        subject=rendered.subject,
        message_text=rendered.text_body,
        html_body=rendered.html_body,
        thread_id=thread_id,
        scheduled_at=ts if scheduled_at is None else scheduled_at,
        status=status,
        failure_category="opted_out" if status == "cancelled" else None,
        created_at=ts,
        completed_at=ts if status == "cancelled" else None,
    )
    db.add(row)
    db.flush()
    return row


def process_email_outbox(
    db: Session,
    cfg: GmailSettings,
    *,
    now: int | None = None,
    limit: int = 25,
) -> dict[str, int]:
    ts = int(time.time()) if now is None else now
    stats = {"sent": 0, "retried": 0, "failed": 0, "cancelled": 0}
    conn = db.get(GmailConnection, normalize_email(cfg.mailbox))
    if conn is None or conn.status != "connected":
        return stats
    token = ensure_access_token(db, cfg, conn)

    due_ids = list(
        db.scalars(
            select(WhatsAppNotification.id)
            .where(
                WhatsAppNotification.channel == "email",
                WhatsAppNotification.status.in_(("pending", "retry_scheduled")),
                WhatsAppNotification.scheduled_at <= ts,
                WhatsAppNotification.next_retry_at <= ts,
            )
            .order_by(WhatsAppNotification.scheduled_at.asc())
            .limit(limit)
        )
    )
    for nid in due_ids:
        row = db.get(WhatsAppNotification, nid, with_for_update=True)
        if row is None or row.status not in ("pending", "retry_scheduled"):
            continue
        if row.provider_message_id is not None:
            row.status = "sent"
            continue
        pref = db.get(CommunicationPreference, row.recipient_id)
        if pref and (not pref.email_opted_in or pref.preferred_channel == "whatsapp"):
            row.status = "cancelled"
            row.failure_category = "opted_out"
            row.completed_at = ts
            stats["cancelled"] += 1
            continue
        user = db.get(User, row.recipient_id)
        to_email = user.email if user else (row.template_params[0] if row.template_params else None)
        if not to_email:
            row.status = "failed"
            row.failure_category = "recipient_unavailable"
            row.completed_at = ts
            stats["failed"] += 1
            continue

        row.status = "processing"
        db.flush()
        ok, gmail_mid, retryable, err = _send_gmail_reply(
            token,
            to_email,
            row.subject or "Samadhan AI Update",
            row.thread_id,
            row.message_text,
            html_body=row.html_body,
        )
        if ok:
            # Gmail API acceptance sets status="sent" (never "delivered"/"read" without evidence).
            row.provider_message_id = gmail_mid
            row.status = "sent"
            row.failure_category = None
            row.completed_at = ts
            stats["sent"] += 1
        elif retryable and row.retry_count + 1 < 5:
            row.retry_count += 1
            row.next_retry_at = ts + min(300, 2 ** min(row.retry_count, 8))
            row.status = "retry_scheduled"
            row.failure_category = err
            stats["retried"] += 1
        else:
            row.retry_count += 1
            row.status = "failed"
            row.failure_category = err
            row.completed_at = ts
            stats["failed"] += 1
    db.flush()
    return stats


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
