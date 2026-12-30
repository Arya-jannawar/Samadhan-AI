"""Owner-only, transaction-owning draft operations."""

from datetime import UTC, datetime
from uuid import UUID, uuid4, uuid5

from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import Category, ClarificationAnswer, GrievanceDraft
from app.schemas.grievance_draft import DraftCreate, DraftView
from app.services.authorization import authorize
from app.services.grievance_lifecycle import validate_transition
from app.services.protected_mutation import ProtectedNoop, execute_protected_mutation

WHATSAPP_SANDBOX_NAMESPACE = UUID("cbda7b4d-048b-4c9a-b146-5cf94ef755b1")

EDITABLE = (
    "captured",
    "awaiting_clarification",
    "awaiting_citizen_confirmation",
    "needs_human_review",
)


def inaccessible():
    return DomainError("resource_unavailable", "Resource unavailable", 404)


def require_read(session: Session, actor_id: str, owner_id: str) -> None:
    if (
        owner_id != actor_id
        or not authorize(session, actor_id, "grievance.read_own", owner_id=owner_id).allowed
    ):
        raise inaccessible()


def create_draft(
    session: Session, actor_id: str, payload: DraftCreate, *, sandbox_message_id: UUID | None = None
) -> DraftView:
    fields = payload.model_dump()
    identifier = (
        uuid5(WHATSAPP_SANDBOX_NAMESPACE, f"{actor_id}:{sandbox_message_id}")
        if sandbox_message_id is not None
        else uuid4()
    )
    draft = GrievanceDraft(id=str(identifier), owner_id=actor_id, **fields)

    def mutate(db, resource):
        if sandbox_message_id is not None:
            # The local SQLite lab treats the first delivery for each account/message as authoritative.
            statement = (
                insert(GrievanceDraft)
                .values(id=resource.id, owner_id=actor_id, **fields)
                .on_conflict_do_nothing(index_elements=[GrievanceDraft.id])
                .returning(GrievanceDraft)
            )
            created = db.scalars(statement).one_or_none()
            if created is None:
                return ProtectedNoop(get_draft(db, actor_id, resource.id))
            return DraftView.model_validate(created)
        db.add(resource)
        db.flush()
        return DraftView.model_validate(resource)

    return execute_protected_mutation(
        session,
        actor_id=actor_id,
        permission="grievance.create_own",
        load_resource=lambda db: draft,
        check_resource=lambda db, resource: resource.owner_id == actor_id,
        mutate=mutate,
        target_type="grievance_draft",
    )


def get_draft(session: Session, actor_id: str, draft_id: str) -> DraftView:
    draft = session.get(GrievanceDraft, draft_id)
    if draft is None:
        raise inaccessible()
    require_read(session, actor_id, draft.owner_id)
    return DraftView.model_validate(draft)


def list_drafts(session: Session, actor_id: str, limit: int, offset: int) -> list[DraftView]:
    require_read(session, actor_id, actor_id)
    rows = session.scalars(
        select(GrievanceDraft)
        .where(GrievanceDraft.owner_id == actor_id)
        .order_by(GrievanceDraft.created_at.desc(), GrievanceDraft.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [DraftView.model_validate(row) for row in rows]


def change_draft(
    session: Session,
    actor_id: str,
    draft_id: str,
    expected_version: int,
    *,
    changes: dict | None = None,
    abandon: bool = False,
) -> DraftView:
    def load(db):
        resource = db.get(GrievanceDraft, draft_id)
        if resource is None:
            raise inaccessible()
        return resource

    def check(db, resource):
        if (
            resource.owner_id != actor_id
            or not authorize(db, actor_id, "grievance.read_own", owner_id=resource.owner_id).allowed
        ):
            raise inaccessible()
        return True

    def mutate(db, resource):
        validate_transition(resource.state, "abandoned" if abandon else "captured")
        now = datetime.now(UTC)
        affected = {
            field
            for field in ("locality", "taluka")
            if not abandon
            and changes
            and field in changes
            and (changes[field] is None or changes[field] != getattr(resource, field))
        }
        if (
            not abandon
            and changes
            and "complaint_text" in changes
            and changes["complaint_text"] != resource.complaint_text
        ):
            affected.add("onset")
        values = {"version": GrievanceDraft.version + 1, "updated_at": now}
        if abandon:
            values["state"] = "abandoned"
        else:
            values.update(changes or {})
            values.update(
                summary=None,
                proposed_category_id=None,
                classification_state="unclassified",
                human_review_required=True,
                state="captured",
            )
        result = db.execute(
            update(GrievanceDraft)
            .where(
                GrievanceDraft.id == draft_id,
                GrievanceDraft.owner_id == actor_id,
                GrievanceDraft.version == expected_version,
                GrievanceDraft.state.in_(EDITABLE),
            )
            .values(**values)
        )
        if result.rowcount != 1:
            raise DomainError("draft_conflict", "Draft state or version conflict", 409)
        if affected:
            db.execute(
                update(ClarificationAnswer)
                .where(
                    ClarificationAnswer.draft_id == draft_id,
                    ClarificationAnswer.question_type.in_(affected),
                    ClarificationAnswer.superseded_at.is_(None),
                )
                .values(superseded_at=now)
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


def analyze_draft(session: Session, actor_id: str, draft_id: str, expected_version: int, *, catalog=False):
    from app.schemas.classification import ClassificationResult
    from app.schemas.extraction import ExtractionResult
    from app.schemas.grievance_draft import AnalysisView
    from app.services.classification import classify_local
    from app.services.extraction import extract_local

    def load(db):
        resource = db.get(GrievanceDraft, draft_id)
        if resource is None:
            raise inaccessible()
        return resource

    def check(db, resource):
        require_read(db, actor_id, resource.owner_id)
        return True

    def mutate(db, resource):
        result = ExtractionResult.model_validate(extract_local(resource))
        classification = ClassificationResult.model_validate(
            classify_local(db, resource.complaint_text, catalog=True) if catalog else classify_local(db, resource.complaint_text)
        )
        from app.services.agent_autopilot import draft_human_review_default

        category = (
            db.get(Category, classification.candidate_category_id)
            if classification.candidate_category_id
            else None
        )
        human_review = draft_human_review_default(classification.state, category=category)
        changed = db.execute(
            update(GrievanceDraft)
            .where(
                GrievanceDraft.id == draft_id,
                GrievanceDraft.owner_id == actor_id,
                GrievanceDraft.version == expected_version,
                GrievanceDraft.state.in_(EDITABLE),
            )
            .values(
                summary=result.summary,
                proposed_category_id=classification.candidate_category_id,
                classification_state=classification.state,
                human_review_required=human_review,
                version=GrievanceDraft.version + 1,
                updated_at=datetime.now(UTC),
            )
        )
        if changed.rowcount != 1:
            raise DomainError("draft_conflict", "Draft state or version conflict", 409)
        db.flush()
        db.expire_all()
        return AnalysisView(
            draft=DraftView.model_validate(db.get(GrievanceDraft, draft_id)),
            extraction=result,
            classification=classification,
        )

    return execute_protected_mutation(
        session,
        actor_id=actor_id,
        permission="grievance.create_own",
        load_resource=load,
        check_resource=check,
        mutate=mutate,
        target_type="grievance_draft",
    )
