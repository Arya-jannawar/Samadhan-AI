"""Automated chat-intake orchestration with intent gate, Category Master, and RAG support."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Category, Department, GrievanceDraft
from app.rag.demo_historical import _history_directory, demo_release_enabled
from app.schemas.grievance_draft import DraftCreate, DraftView
from app.schemas.grievance_registration import PreviewView
from app.services.audit import AuditInput, append_audit
from app.services.catalog_advisory import concept_scores
from app.services.classification import classify_local
from app.services.extraction import extract_local
from app.services.grievance_draft import EDITABLE, analyze_draft, change_draft, create_draft
from app.services.grievance_registration import preview
from app.services.intent_gate import (
    IntentGateClass,
    NextAction,
    NormalizedIntent,
    evaluate_intent_gate,
)
from app.services.privacy import load_category_policy
from app.services.whatsapp_nlu import ReplyStyle, extract_entities


class ChatCategorySuggestion(BaseModel):
    category_id: str | None = None
    category_name: str | None = None
    department_id: str | None = None
    department_name: str | None = None
    human_review_required: bool = True
    sensitive: bool = False
    identity_hiding: bool = False


class ChatRagEvidence(BaseModel):
    status: Literal["advisory", "no_evidence", "unavailable"]
    supporting_ids: list[str] = Field(default_factory=list)
    scores: list[float] = Field(default_factory=list)
    summary: str | None = None


class ChatIntakeResponse(BaseModel):
    intent_class: IntentGateClass
    intent: NormalizedIntent
    reason_code: str
    confidence: float
    language: Literal["en", "hi", "mr"]
    reply: str
    next_action: NextAction
    draft: DraftView | None = None
    preview: PreviewView | None = None
    missing_information: list[str] = Field(default_factory=list)
    category_suggestion: ChatCategorySuggestion | None = None
    rag_evidence: ChatRagEvidence
    ollama_used: bool = False
    rag_used: bool = False
    audit_recorded: bool = True


def _missing_reply(style: ReplyStyle, missing: list[str]) -> str:
    labels = {
        "en": {"locality": "locality/ward", "taluka": "taluka", "incident_date": "date (YYYY-MM-DD)"},
        "hi": {"locality": "मोहल्ला/वार्ड", "taluka": "तालुका", "incident_date": "तारीख (YYYY-MM-DD)"},
        "mr": {"locality": "परिसर/प्रभाग", "taluka": "तालुका", "incident_date": "तारीख (YYYY-MM-DD)"},
    }
    names = ", ".join(labels.get(style, labels["en"]).get(m, m) for m in missing)
    if style == "hi":
        return f"मसौदा सहेजा गया (पंजीकृत नहीं)। कृपया बताएं: {names}।"
    if style == "mr":
        return f"मसुदा जतन केला (नोंदणीकृत नाही). कृपया कळवा: {names}."
    return f"Draft saved (not yet registered). Please share: {names}."


def _ready_reply(style: ReplyStyle, cat_name: str | None, dep_name: str | None) -> str:
    cat_part = f" ({cat_name} → {dep_name})" if cat_name and dep_name else ""
    if style == "hi":
        return f"मसौदा तैयार है{cat_part}। पंजीकरण के लिए नीचे समीक्षा करें और पुष्टि करें।"
    if style == "mr":
        return f"मसुदा तयार आहे{cat_part}. नोंदणीसाठी खाली तपासा आणि पुष्टी करा."
    return f"Your draft is ready{cat_part}. Please review the summary below and confirm to register."


def _retrieve_draft_rag_evidence(
    db: Session,
    complaint_text: str,
    category_id: str | None,
    department_id: str | None,
    *,
    sensitive: bool,
    identity_hiding: bool,
) -> tuple[ChatRagEvidence, bool]:
    """Retrieve approved historical evidence without inventing precedents or leaking PII."""
    if not demo_release_enabled():
        return ChatRagEvidence(status="unavailable", summary="No approved RAG index ready."), False
    if not category_id or not department_id or sensitive or identity_hiding:
        return ChatRagEvidence(status="unavailable", summary="Withheld by category policy."), False
    directory = _history_directory(db, category_id, department_id)
    if not directory:
        return ChatRagEvidence(status="no_evidence", summary="No approved historical precedents found."), True
    scored = []
    for item in directory:
        score = float(concept_scores(complaint_text, item["text"]))
        if score > 0.0:
            scored.append((score, item["id"]))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    top = scored[:3]
    if not top:
        return ChatRagEvidence(status="no_evidence", summary="No matching historical precedents found."), True
    return (
        ChatRagEvidence(
            status="advisory",
            supporting_ids=[item_id for _, item_id in top],
            scores=[round(score, 4) for score, _ in top],
            summary="Validated historical records retrieved as supporting context only.",
        ),
        True,
    )


def run_chat_intake(
    db: Session,
    *,
    actor_id: str,
    text: str,
    preferred_language: Literal["en", "hi", "mr"] = "en",
    active_draft_id: str | None = None,
    locality: str | None = None,
    taluka: str | None = None,
    settings: Settings,
    correlation_id: str | None = None,
) -> ChatIntakeResponse:
    """Run the ordered chat-intake pipeline without registering before explicit confirmation."""
    normalized = (text or "").strip()
    active_draft = None
    if active_draft_id:
        with Session(bind=db.get_bind(), expire_on_commit=False) as ro:
            row = ro.get(GrievanceDraft, active_draft_id)
            if row is not None and row.owner_id == actor_id and row.state in EDITABLE:
                active_draft = row

    gate = evaluate_intent_gate(
        normalized,
        preferred_language=preferred_language,
        has_active_draft=active_draft is not None,
    )

    if not gate.allow_draft_creation:
        with db.begin():
            append_audit(
                db,
                AuditInput(
                    "HUMAN",
                    actor_id,
                    "chat.intent_gate",
                    "grievance_draft",
                    active_draft.id if active_draft else "00000000-0000-0000-0000-000000000000",
                    "succeeded",
                    "non_grievance_blocked",
                    correlation_id,
                ),
            )
        return ChatIntakeResponse(
            intent_class=gate.intent_class,
            intent=gate.intent or "out_of_scope",
            reason_code=gate.reason_code,
            confidence=gate.confidence,
            language=gate.language,
            reply=gate.reply,
            next_action=gate.next_action or "show_reply",
            rag_evidence=ChatRagEvidence(status="unavailable"),
            ollama_used=gate.ollama_used,
            rag_used=False,
        )

    entities = extract_entities(normalized)
    eff_loc = (locality or "").strip() or entities.locality
    eff_tal = (taluka or "").strip() or entities.taluka

    if active_draft is not None and gate.intent_class == "FOLLOW_UP_ANSWER":
        draft_view = change_draft(
            db,
            actor_id,
            active_draft.id,
            active_draft.version,
            changes={
                k: v
                for k, v in {
                    "locality": eff_loc or active_draft.locality,
                    "taluka": eff_tal or active_draft.taluka,
                    "language": gate.language,
                }.items()
                if v is not None
            },
        )
    else:
        draft_view = create_draft(
            db,
            actor_id,
            DraftCreate(
                complaint_text=normalized,
                language=gate.language,
                locality=eff_loc,
                taluka=eff_tal,
            ),
        )

    if draft_view.classification_state == "unclassified":
        analyzed = analyze_draft(db, actor_id, draft_view.id, draft_view.version, catalog=True)
        current_draft = analyzed.draft
    else:
        current_draft = draft_view
    draft_row = db.get(GrievanceDraft, current_draft.id)
    cls_res = classify_local(db, draft_row.complaint_text, catalog=True)
    cat = db.get(Category, cls_res.candidate_category_id) if cls_res.candidate_category_id else None
    dep = (
        db.get(Department, cls_res.recommended_department_id)
        if cls_res.recommended_department_id
        else None
    )
    sensitive = bool(cat.is_sensitive) if cat else False
    identity_hiding = bool(cat.is_identity_hiding) if cat else False
    human_review = True
    if cat is not None:
        policy, _ = load_category_policy(db, cat.id)
        human_review = bool(policy.human_review_required or sensitive or identity_hiding)

    rag_evidence, rag_used = _retrieve_draft_rag_evidence(
        db,
        draft_row.complaint_text,
        cat.id if cat else None,
        dep.id if dep else None,
        sensitive=sensitive,
        identity_hiding=identity_hiding,
    )

    extraction = extract_local(draft_row)
    missing = list(extraction.missing_information)
    if draft_row.locality and "locality" in missing:
        missing.remove("locality")
    if draft_row.taluka and "taluka" in missing:
        missing.remove("taluka")
    if entities.incident_date and "incident_date" in missing:
        missing.remove("incident_date")

    # Treat location missing as incomplete for chat flow; incident_date is optional if location exists.
    missing_location = [m for m in missing if m in ("locality", "taluka")]
    final_intent: IntentGateClass = gate.intent_class
    if missing_location and final_intent == "VALID_GRIEVANCE":
        final_intent = "INCOMPLETE_GRIEVANCE"

    pv = None
    if not missing_location:
        pv = preview(db, actor_id, current_draft.id, settings, catalog=True)
        reply = _ready_reply(
            gate.language,
            cat.name if cat else None,
            dep.name if dep else None,
        )
    else:
        reply = _missing_reply(gate.language, missing_location)

    try:
        UUID(current_draft.id)
        target_id = current_draft.id
    except ValueError:
        target_id = "00000000-0000-0000-0000-000000000000"

    with Session(bind=db.get_bind()) as audit_db, audit_db.begin():
        append_audit(
            audit_db,
            AuditInput(
                "HUMAN",
                actor_id,
                "chat.intent_gate",
                "grievance_draft",
                target_id,
                "succeeded",
                "intent_classified",
                correlation_id,
            ),
        )

    if missing_location:
        norm_intent: NormalizedIntent = "incomplete_grievance"
        norm_reason = "missing_location_details"
        norm_action: NextAction = "ask_followup"
    elif human_review:
        norm_intent = "valid_grievance" if cat is not None else "uncertain"
        norm_reason = (
            "sensitive_or_review_required"
            if (sensitive or identity_hiding)
            else "human_review_required"
        )
        norm_action = "human_review"
    else:
        norm_intent = "valid_grievance"
        norm_reason = "valid_grievance"
        norm_action = "continue_intake"

    return ChatIntakeResponse(
        intent_class=final_intent,
        intent=norm_intent,
        reason_code=norm_reason,
        confidence=gate.confidence,
        language=gate.language,
        reply=reply,
        next_action=norm_action,
        draft=current_draft,
        preview=pv,
        missing_information=missing,
        category_suggestion=ChatCategorySuggestion(
            category_id=cat.id if cat else None,
            category_name=cat.name if cat else None,
            department_id=dep.id if dep else None,
            department_name=dep.name if dep else None,
            human_review_required=human_review,
            sensitive=sensitive,
            identity_hiding=identity_hiding,
        ),
        rag_evidence=rag_evidence,
        ollama_used=gate.ollama_used,
        rag_used=rag_used,
    )
