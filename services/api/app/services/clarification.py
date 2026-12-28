"""Deterministic optional questions; unknown responses are remembered."""

from datetime import UTC, datetime
from uuid import UUID, uuid5

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import ClarificationAnswer, GrievanceDraft
from app.schemas.clarification import ClarificationInput, QuestionView
from app.schemas.grievance_draft import DraftView
from app.services.extraction import reported_start
from app.services.grievance_draft import EDITABLE, inaccessible, require_read
from app.services.grievance_lifecycle import validate_transition
from app.services.protected_mutation import execute_protected_mutation

QUESTIONS = {
    "en": {
        "locality": "Which broad locality is affected, if known?",
        "taluka": "Which taluka is affected, if known?",
        "onset": "When did the issue begin, if known?",
    },
    "hi": {
        "locality": "यदि पता हो, तो कौन सा इलाका प्रभावित है?",
        "taluka": "यदि पता हो, तो कौन सा तालुका प्रभावित है?",
        "onset": "यदि पता हो, तो समस्या कब शुरू हुई?",
    },
    "mr": {
        "locality": "माहित असल्यास, कोणता परिसर प्रभावित आहे?",
        "taluka": "माहित असल्यास, कोणता तालुका प्रभावित आहे?",
        "onset": "माहित असल्यास, समस्या कधी सुरू झाली?",
    },
}


def questions_for(session: Session, actor_id: str, draft: GrievanceDraft) -> list[QuestionView]:
    require_read(session, actor_id, draft.owner_id)
    if draft.state not in EDITABLE:
        raise DomainError("draft_conflict", "Draft state or version conflict", 409)
    answered = set(
        session.scalars(
            select(ClarificationAnswer.question_type).where(
                ClarificationAnswer.draft_id == draft.id,
                ClarificationAnswer.superseded_at.is_(None),
            )
        )
    )
    eligible = {"onset"} if reported_start(draft.complaint_text) is None else set()
    if not draft.locality:
        eligible.add("locality")
    if not draft.taluka:
        eligible.add("taluka")
    return [
        QuestionView(
            id=str(uuid5(UUID(draft.id), code)),
            question_type=code,
            question=QUESTIONS[draft.language][code],
        )
        for code in ("locality", "taluka", "onset")
        if code in eligible and code not in answered
    ]


def answer_question(
    session: Session, actor_id: str, draft_id: str, question_id: str, payload: ClarificationInput
) -> DraftView:
    def load(db):
        draft = db.get(GrievanceDraft, draft_id)
        if draft is None:
            raise inaccessible()
        return draft

    def check(db, draft):
        require_read(db, actor_id, draft.owner_id)
        return True

    def mutate(db, draft):
        available = {q.id: q.question_type for q in questions_for(db, actor_id, draft)}
        if question_id not in available:
            raise DomainError("question_unavailable", "Question unavailable", 404)
        question_type = available[question_id]
        target = "awaiting_clarification" if len(available) > 1 else "awaiting_citizen_confirmation"
        validate_transition(draft.state, target)
        values = {
            "version": GrievanceDraft.version + 1,
            "updated_at": datetime.now(UTC),
            "state": target,
        }
        if question_type in {"locality", "taluka"} and not payload.unknown:
            values.update(
                {
                    question_type: payload.answer,
                    "summary": None,
                    "classification_state": "unclassified",
                    "proposed_category_id": None,
                    "human_review_required": True,
                }
            )
        changed = db.execute(
            update(GrievanceDraft)
            .where(
                GrievanceDraft.id == draft_id,
                GrievanceDraft.owner_id == actor_id,
                GrievanceDraft.version == payload.expected_version,
                GrievanceDraft.state.in_(EDITABLE),
            )
            .values(**values)
        )
        if changed.rowcount != 1:
            raise DomainError("draft_conflict", "Draft state or version conflict", 409)
        db.add(
            ClarificationAnswer(
                draft_id=draft_id,
                question_type=question_type,
                language=draft.language,
                answer=payload.answer,
                is_unknown=payload.unknown,
            )
        )
        db.flush()
        db.expire_all()
        return DraftView.model_validate(db.get(GrievanceDraft, draft_id))

    return execute_protected_mutation(
        session,
        actor_id=actor_id,
        permission="grievance.create_own",
        load_resource=load,
        check_resource=check,
        mutate=mutate,
        target_type="grievance_draft",
    )
