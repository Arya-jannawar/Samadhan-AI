"""PII redaction, sensitive grievance detection, anonymous submission, and identity disclosure."""

import hashlib
import hmac
import re
import secrets
import time
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import DomainError
from app.models import Category, Grievance, GrievanceStatusEvent, User
from app.models.casework import CaseDecision
from app.models.privacy import AnonymousSubmission, IdentityDisclosureLog
from app.services import casework
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.classification import classify_local
from app.services.grievance_draft import inaccessible
from app.services.grievance_registration import tracking_reference

ANONYMOUS_VAULT_ID = "anonymous-vault"
ANONYMOUS_VAULT_EMAIL = "anonymous-vault@system.local"

SENSITIVE_KEYWORDS = (
    r"\b(?:sexual harassment|harassment|molest\w*|assault|stalking|retaliat\w*|whistleblow\w*)\b",
    r"\b(?:bribe|bribery|corruption|extortion|kickback|abuse of authority|threat\w*)\b",
    r"\b(?:discrimination|casteist|domestic violence|child safety|child abuse|minor safety)\b",
    r"(?:उत्पीड़न|छळ|लाच|भ्रष्टाचार|धमकी|मारहाण)",
)

CONFIDENTIAL_PATTERNS = (
    r"\b(?:keep my identity private|report anonymously|anonymous(?:ly)?|confidential(?:ly)?|hide my (?:name|identity))\b",
    r"(?:माझे नाव गोपनीय|गोपनीय ठेवा|नाव लपवा|मेरी पहचान गोपनीय|नाम मत दिखाना|confidential rakho)",
)


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Deterministically mask PII before external AI calls or routine officer views."""
    found: list[str] = []
    out = text

    def _sub(pattern: str, repl: str, tag: str, flags: int = 0) -> None:
        nonlocal out
        new_out, count = re.subn(pattern, repl, out, flags=flags)
        if count > 0:
            out = new_out
            if tag not in found:
                found.append(tag)

    _sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[REDACTED_EMAIL]", "email")
    _sub(r"(?<!\d)(?:\+91[\s-]?)?[6-9][0-9]{9}(?!\d)", "[REDACTED_PHONE]", "phone")
    _sub(r"\b[2-9][0-9]{3}[\s-]?[0-9]{4}[\s-]?[0-9]{4}\b", "[REDACTED_ID]", "gov_id")
    _sub(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", "[REDACTED_ID]", "pan")
    _sub(r"\b[0-9]{11,18}\b", "[REDACTED_ACCOUNT]", "account")
    _sub(
        r"(?:my name is|name\s*[:=])\s*([A-Za-z\u0900-\u097F .]{2,40}?)(?=[,;.\n]|$)",
        "name: [REDACTED_NAME]",
        "name",
        re.I,
    )
    _sub(
        r"(?:address\s*[:=]|resident of)\s*([A-Za-z0-9\u0900-\u097F ,.-]{4,80}?)(?=[;\n]|$)",
        "address: [REDACTED_ADDRESS]",
        "address",
        re.I,
    )
    return out, found


def detect_sensitive_content(text: str) -> tuple[bool, str | None]:
    for pat in SENSITIVE_KEYWORDS:
        if re.search(pat, text, re.I):
            return True, "sensitive_keyword_policy"
    return False, None


def detect_confidential_request(text: str) -> bool:
    return any(re.search(pat, text, re.I) for pat in CONFIDENTIAL_PATTERNS)


def _credential_hash(token: str, config: Settings) -> str:
    secret = config.jwt_secret.get_secret_value().encode() or b"samadhan-anon-fallback"
    return hmac.new(secret, token.encode(), hashlib.sha256).hexdigest()


def _ensure_anonymous_vault(db: Session) -> User:
    vault = db.get(User, ANONYMOUS_VAULT_ID)
    if vault is None:
        vault = User(
            id=ANONYMOUS_VAULT_ID,
            email=ANONYMOUS_VAULT_EMAIL,
            display_name="Anonymous Vault",
            password_hash="!",
            is_active=False,
        )
        db.add(vault)
        db.flush()
    return vault


def create_anonymous_grievance(
    db: Session,
    *,
    complaint_text: str,
    locality: str | None = None,
    taluka: str | None = None,
    language: str = "en",
    category_id: str | None = None,
    config: Settings,
) -> dict:
    """Create an anonymous grievance with a hashed private tracking credential."""
    if not complaint_text.strip():
        raise DomainError("draft_incomplete", "Complaint description is required", 422)
    _ensure_anonymous_vault(db)
    now_dt = datetime.now(UTC)
    now_ts = int(time.time())
    redacted_text, pii_types = redact_pii(complaint_text)
    sensitive_kw, _ = detect_sensitive_content(complaint_text)
    cls_res = classify_local(db, complaint_text, catalog=True)
    cat = db.get(Category, category_id) if category_id else (
        db.get(Category, cls_res.candidate_category_id) if cls_res.candidate_category_id else None
    )
    is_sensitive = sensitive_kw or (cat.is_sensitive if cat and cat.is_sensitive is not None else False)
    is_hidden = True  # Anonymous grievances always hide identity fields from routine workflows

    gid = str(uuid4())
    ref = tracking_reference()
    tracking_token = secrets.token_urlsafe(24)
    cred_hash = _credential_hash(tracking_token, config)

    grievance = Grievance(
        id=gid,
        reference=ref,
        created_at=now_dt,
        source_draft_id=None,
        owner_id=ANONYMOUS_VAULT_ID,
        category_id=cat.id if cat else None,
        department_id=None,
        complaint_text=redacted_text,
        language=language if language in ("en", "hi", "mr") else "en",
        locality=locality,
        taluka=taluka,
        sensitive_snapshot=bool(is_sensitive),
        identity_hiding_snapshot=bool(is_hidden),
        human_review_required=True,
        status="awaiting_human_review",
    )
    db.add(grievance)
    db.flush()
    corr = str(uuid4())
    db.add(
        GrievanceStatusEvent(
            grievance_id=gid,
            previous_status=None,
            new_status="awaiting_human_review",
            actor_id=None,
            actor_type="SYSTEM",
            correlation_id=corr,
            reason_code="review_required",
            created_at=now_dt,
        )
    )
    db.add(
        AnonymousSubmission(
            id=str(uuid4()),
            grievance_id=gid,
            reference=ref,
            credential_hash=cred_hash,
            privacy_mode="anonymous",
            redacted_summary=redacted_text[:1000],
            created_at=now_ts,
        )
    )
    append_audit(
        db,
        AuditInput(
            "SYSTEM",
            None,
            "privacy.anonymous_submit",
            "grievance",
            gid,
            "succeeded",
            "anonymous_created",
            corr,
        ),
    )
    db.commit()
    return {
        "reference": ref,
        "tracking_token": tracking_token,
        "status": grievance.status,
        "privacy_mode": "anonymous",
        "pii_redacted": pii_types,
        "notice": "Save this tracking token securely. It cannot be recovered if lost.",
    }


def _verify_anonymous(db: Session, reference: str, tracking_token: str, config: Settings) -> tuple[AnonymousSubmission, Grievance]:
    sub = db.scalar(select(AnonymousSubmission).where(AnonymousSubmission.reference == reference.strip().upper()))
    if sub is None:
        raise inaccessible()
    expected = _credential_hash(tracking_token, config)
    if not hmac.compare_digest(sub.credential_hash, expected):
        raise inaccessible()
    case = db.get(Grievance, sub.grievance_id)
    if case is None:
        raise inaccessible()
    return sub, case


def track_anonymous_grievance(db: Session, *, reference: str, tracking_token: str, config: Settings) -> dict:
    sub, case = _verify_anonymous(db, reference, tracking_token, config)
    return {
        "reference": case.reference,
        "status": case.status,
        "privacy_mode": sub.privacy_mode,
        "redacted_summary": sub.redacted_summary,
        "submitted_at": case.created_at.isoformat(),
    }


def dispute_anonymous_grievance(
    db: Session, *, reference: str, tracking_token: str, reason: str, config: Settings
) -> dict:
    _, case = _verify_anonymous(db, reference, tracking_token, config)
    if case.status != "resolved":
        raise DomainError("draft_conflict", "Grievance is not in resolved state", 409)
    resolve_dec = db.scalar(
        select(CaseDecision)
        .where(CaseDecision.grievance_id == case.id, CaseDecision.action == "resolve")
        .order_by(CaseDecision.version.desc())
        .limit(1)
    )
    if resolve_dec is None:
        raise DomainError("draft_conflict", "Resolution record unavailable", 409)
    # Execute through casework with anonymous vault owner inside root transaction
    with Session(bind=db.get_bind()) as case_db, case_db.begin():
        casework.apply_change(
            case_db,
            ANONYMOUS_VAULT_ID,
            case.id,
            None,
            casework.Command(
                action="dispute",
                version=case.version,
                resolution=resolve_dec.id,
                note=redact_pii(reason)[0],
                confirmed=True,
            ),
            str(uuid4()),
        )
    return {"reference": case.reference, "status": "reopened"}


def get_officer_privacy_view(db: Session, actor_id: str, grievance_id: str) -> dict:
    case = db.get(Grievance, grievance_id)
    if case is None:
        raise inaccessible()
    is_owner = case.owner_id == actor_id
    is_dept = bool(
        case.department_id
        and authorize(db, actor_id, "grievance.read_department", department_id=case.department_id).allowed
    )
    if not (is_owner or is_dept):
        raise inaccessible()
    redacted, _ = redact_pii(case.complaint_text)
    anon = db.scalar(select(AnonymousSubmission).where(AnonymousSubmission.grievance_id == case.id))
    mode = anon.privacy_mode if anon else ("confidential" if case.identity_hiding_snapshot else "identified")
    return {
        "id": case.id,
        "reference": case.reference,
        "status": case.status,
        "privacy_mode": mode,
        "sensitive": bool(case.sensitive_snapshot),
        "identity_hidden": bool(case.identity_hiding_snapshot),
        "redacted_description": redacted,
        "locality": case.locality,
        "taluka": case.taluka,
        "identity_disclosed": False,
    }


def request_identity_disclosure(
    db: Session, actor_id: str, grievance_id: str, purpose: str
) -> dict:
    if not purpose.strip():
        raise DomainError("purpose_required", "Documented purpose is required", 422)
    case = db.get(Grievance, grievance_id)
    if case is None:
        raise inaccessible()
    now = int(time.time())
    permitted = authorize(
        db, actor_id, "case.handle_identity_hidden", department_id=case.department_id
    ).allowed or authorize(db, actor_id, "system.manage_configuration").allowed
    db.add(
        IdentityDisclosureLog(
            id=str(uuid4()),
            grievance_id=case.id,
            actor_id=actor_id,
            purpose=purpose.strip()[:255],
            granted=permitted,
            expires_at=now + 3600 if permitted else None,
            created_at=now,
        )
    )
    append_audit(
        db,
        AuditInput(
            "HUMAN",
            actor_id,
            "privacy.identity_disclose",
            "grievance",
            case.id,
            "allowed" if permitted else "denied",
            "disclosure_granted" if permitted else "disclosure_denied",
            str(uuid4()),
        ),
    )
    db.commit()
    if not permitted:
        raise inaccessible()
    if case.owner_id == ANONYMOUS_VAULT_ID:
        return {"grievance_id": case.id, "anonymous": True, "owner_email": None}
    owner = db.get(User, case.owner_id)
    return {
        "grievance_id": case.id,
        "anonymous": False,
        "owner_email": owner.email if owner else None,
        "expires_at": now + 3600,
    }
