"""Explicit confirmation and owner-only tracking, with transactional audit."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import DomainError
from app.core.logging import request_correlation_id
from app.models import (
    Category,
    ClarificationAnswer,
    Department,
    Grievance,
    GrievanceDraft,
    GrievanceStatusEvent,
)
from app.models.sla import SlaClock
from app.schemas.grievance_draft import DraftView
from app.schemas.grievance_registration import AnswerView, GrievanceView, PreviewView, StatusView
from app.services.classification import classify_local
from app.services.extraction import extract_local
from app.services.grievance_draft import EDITABLE, inaccessible, require_read
from app.services.grievance_lifecycle import validate_transition
from app.services.grievance_resource import load_owned_grievance
from app.services.mock_delivery import enqueue
from app.services.preview_token import issue_preview, validate_preview
from app.services.protected_mutation import ProtectedNoop, execute_protected_mutation
from app.services.release_locks import actor_version, advance_domains, lock_domains, lock_rows


def preview(session: Session, actor_id: str, draft_id: str, config: Settings, *, catalog=False) -> PreviewView:
    draft = session.get(GrievanceDraft, draft_id)
    if draft is None:
        raise inaccessible()
    require_read(session, actor_id, draft.owner_id)
    if draft.state not in EDITABLE:
        raise DomainError("draft_conflict", "Draft state or version conflict", 409)
    extraction = extract_local(draft)
    answers = list(
        session.scalars(
            select(ClarificationAnswer)
            .where(
                ClarificationAnswer.draft_id == draft.id,
                ClarificationAnswer.superseded_at.is_(None),
            )
            .order_by(ClarificationAnswer.created_at, ClarificationAnswer.id)
        )
    )
    answered_fields = {
        "incident_date" if answer.question_type == "onset" else answer.question_type
        for answer in answers
    }
    return PreviewView(
        draft=DraftView.model_validate(draft),
        classification=classify_local(session, draft.complaint_text, catalog=catalog),
        missing_information=[
            field for field in extraction.missing_information if field not in answered_fields
        ],
        clarification_answers=[AnswerView.model_validate(answer) for answer in answers],
        preview_token=issue_preview(actor_id, draft.id, draft.version, config),
    )


def tracking_reference() -> str:
    return "SAM-" + uuid4().hex.upper()


def confirm(
    session: Session, actor_id: str, draft_id: str, version: int, token: str, config: Settings,
    *, receipt_service=False,
) -> GrievanceView:
    preview_expired = validate_preview(token, actor_id, draft_id, version, config)
    domains = []

    def load(db):
        nonlocal domains
        domains = lock_domains(db)
        actor_version(db, actor_id, shared=True)
        drafts = lock_rows(db, GrievanceDraft, GrievanceDraft.id == draft_id)
        if not drafts:
            raise inaccessible()
        return drafts[0]

    def check(db, draft):
        require_read(db, actor_id, draft.owner_id)
        return True

    def mutate(db, draft):
        if draft.state == "confirmed":
            existing = db.scalar(
                select(Grievance).where(
                    Grievance.source_draft_id == draft.id, Grievance.owner_id == actor_id
                )
            )
            if existing is None or draft.version != version + 1:
                raise DomainError("draft_conflict", "Draft state or version conflict", 409)
            return ProtectedNoop(GrievanceView.model_validate(existing))
        if preview_expired:
            raise DomainError("preview_invalid", "Preview is invalid or expired", 409)
        validate_transition(draft.state, "confirmed")
        if not draft.complaint_text.strip():
            raise DomainError("draft_incomplete", "Draft requires a complaint", 409)
        from app.services import live_cases as live

        snapshot = live.active(db)
        now = live.clock(snapshot) if snapshot else datetime.now(UTC)
        category = None
        target_department_id = None
        was_classified = draft.classification_state == "classified"
        candidate_cat_id = (
            draft.proposed_category_id
            if draft.classification_state in ("classified", "proposed")
            else None
        )
        if candidate_cat_id is None and draft.classification_state == "unclassified":
            cls_res = classify_local(db, draft.complaint_text, catalog=True)
            candidate_cat_id = cls_res.candidate_category_id

        if candidate_cat_id:
            categories = lock_rows(
                db, Category, Category.id == candidate_cat_id, shared=True
            )
            category = categories[0] if categories else None
            if category and category.responsible_department_id:
                dep_exists = db.get(Department, category.responsible_department_id)
                if dep_exists is not None:
                    target_department_id = dep_exists.id

        is_ordinary_routed = (
            category is not None
            and target_department_id is not None
            and category.is_sensitive is False
            and category.is_identity_hiding is False
        )
        if not was_classified and not is_ordinary_routed:
            category = None
            target_department_id = None
        initial_status = "routed" if is_ordinary_routed else "awaiting_human_review"
        initial_review = not is_ordinary_routed
        initial_dep = target_department_id if is_ordinary_routed else None
        updated = db.execute(
            update(GrievanceDraft)
            .where(
                GrievanceDraft.id == draft_id,
                GrievanceDraft.owner_id == actor_id,
                GrievanceDraft.version == version,
                GrievanceDraft.state.in_(EDITABLE),
            )
            .values(
                state="confirmed",
                confirmed_by_id=actor_id,
                confirmed_at=now,
                updated_at=now,
                version=GrievanceDraft.version + 1,
            )
        )
        if updated.rowcount != 1:
            raise DomainError("draft_conflict", "Draft state or version conflict", 409)
        grievance = None
        dialect = db.get_bind().dialect.name
        if dialect not in {"sqlite", "postgresql"}:
            raise DomainError("database_unsupported", "Registration unavailable", 503)
        insert = sqlite_insert if dialect == "sqlite" else postgres_insert
        for _ in range(3):
            reference = tracking_reference()
            grievance_id = str(uuid4())
            stmt = (
                insert(Grievance)
                .values(
                    id=grievance_id,
                    reference=reference,
                    created_at=now,
                    source_draft_id=draft_id,
                    owner_id=actor_id,
                    category_id=category.id if category else None,
                    department_id=initial_dep,
                    complaint_text=draft.complaint_text,
                    language=draft.language,
                    locality=draft.locality,
                    taluka=draft.taluka,
                    sensitive_snapshot=category.is_sensitive if category else None,
                    identity_hiding_snapshot=category.is_identity_hiding if category else None,
                    human_review_required=initial_review,
                    status=initial_status,
                )
                .on_conflict_do_nothing(index_elements=["reference"])
            )
            if db.execute(stmt).rowcount == 1:
                grievance = db.get(Grievance, grievance_id)
                break
        else:
            raise DomainError("reference_unavailable", "Registration unavailable", 503)
        from app.models.field_review import GrievanceEvidence

        db.execute(
            update(GrievanceEvidence)
            .where(GrievanceEvidence.draft_id == draft_id, GrievanceEvidence.grievance_id.is_(None))
            .values(grievance_id=grievance.id)
        )
        db.add(
            GrievanceStatusEvent(
                grievance_id=grievance.id,
                previous_status=None,
                new_status=initial_status,
                actor_id=actor_id,
                actor_type="HUMAN",
                correlation_id=request_correlation_id.get(),
                reason_code="routed" if is_ordinary_routed else "review_required",
                created_at=now,
            )
        )
        if category is not None and isinstance(category.source_payload, dict):
            raw_prio = str(category.source_payload.get("default_priority") or "").upper()
            prio = raw_prio if raw_prio in ("LOW", "MEDIUM", "HIGH", "CRITICAL") else (
                "HIGH" if category.is_sensitive or category.is_identity_hiding else "MEDIUM"
            )
            raw_days = category.source_payload.get("sla_days")
            days = int(raw_days) if str(raw_days).isdigit() and 1 <= int(raw_days) <= 365 else 7
            db.add(
                SlaClock(
                    grievance_id=grievance.id,
                    policy={"priority": prio, "sla_days": days},
                    registration=now,
                    original_deadline=now + timedelta(days=days),
                )
            )
        db.flush()
        if snapshot and category and category.external_id in snapshot.policy["categories"]:
            live.refresh(db, grievance, snapshot, category.external_id, now, "Confirmed classification")
        enqueue(db, grievance.id, "registered", grievance.id, request_correlation_id.get())
        if receipt_service and dialect == "sqlite":
            from app.services.routine_receipt import issue_if_eligible
            issue_if_eligible(db, grievance, draft, request_correlation_id.get())
        advance_domains(db, domains)
        return GrievanceView.model_validate(grievance)

    def attempt():
        return execute_protected_mutation(
            session,
            actor_id=actor_id,
            permission="grievance.create_own",
            load_resource=load,
            check_resource=check,
            mutate=mutate,
            target_type="grievance_draft",
        )

    try:
        return attempt()
    except DomainError as exc:
        if exc.code != "draft_conflict":
            raise
        # A concurrent winner may have committed after our read. Recheck the
        # same version, owner and permission in a new transaction exactly once.
        return attempt()


def owned(session: Session, actor_id: str, grievance_id: str) -> Grievance:
    grievance = load_owned_grievance(session, actor_id, grievance_id)
    if grievance is None:
        raise inaccessible()
    return grievance


def list_owned(session: Session, actor_id: str, limit: int, offset: int) -> list[GrievanceView]:
    require_read(session, actor_id, actor_id)
    query = (
        select(Grievance)
        .join(GrievanceDraft, Grievance.source_draft_id == GrievanceDraft.id)
        .where(
            Grievance.owner_id == actor_id,
            GrievanceDraft.owner_id == actor_id,
            GrievanceDraft.state == "confirmed",
        )
        .order_by(Grievance.created_at.desc(), Grievance.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [GrievanceView.model_validate(item) for item in session.scalars(query)]


def status_history(
    session: Session, actor_id: str, grievance_id: str, limit: int, offset: int
) -> list[StatusView]:
    owned(session, actor_id, grievance_id)
    rows = session.scalars(
        select(GrievanceStatusEvent)
        .where(GrievanceStatusEvent.grievance_id == grievance_id)
        .order_by(GrievanceStatusEvent.created_at, GrievanceStatusEvent.id)
        .offset(offset)
        .limit(limit)
    )
    return [StatusView.model_validate(row) for row in rows]
