"""Bounded structured advisory for reviewed fictional intake fixtures only."""

from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import GrievanceDraft
from app.schemas.grievance_draft import (
    DraftView,
    IntakeAdvisoryView,
    StructuredIntakeEligibility,
    StructuredIntakeView,
)
from app.services.audit import AuditInput, append_audit
from app.services.classification import classify_local
from app.services.extraction import extract_local
from app.services.grievance_draft import EDITABLE, inaccessible, require_read
from app.services.privacy import load_category_policy
from app.services.protected_mutation import execute_protected_mutation
from app.services.structured_intake_llm import ProviderUnavailable, reviewed_issue
from app.services.voice_provider import GroqLabProvider
from app.workflow.contracts import ProjectionWithheld


def _policy_allows(session: Session, complaint_text: str) -> None:
    classification = classify_local(session, complaint_text)
    if classification.state != "proposed" or not classification.candidate_category_id:
        return
    policy, _ = load_category_policy(session, classification.candidate_category_id)
    if not policy.external_processing_allowed:
        raise DomainError(
            "intake_withheld",
            "Structured intake is not allowed for this category",
            403,
        )


def eligibility(
    session: Session, actor_id: str, draft_id: str, version: int, *, provider_available: bool
) -> StructuredIntakeEligibility:
    draft = session.get(GrievanceDraft, draft_id)
    if draft is None:
        raise inaccessible()
    require_read(session, actor_id, draft.owner_id)
    eligible = False
    if provider_available and draft.version == version and draft.state in EDITABLE:
        try:
            reviewed_issue(draft.language, draft.complaint_text)
            _policy_allows(session, draft.complaint_text)
            eligible = True
        except (ProjectionWithheld, DomainError):
            pass
    return StructuredIntakeEligibility(provider_available=provider_available, eligible=eligible)


def structured_intake_draft(
    session: Session,
    actor_id: str,
    draft_id: str,
    expected_version: int,
    provider,
    *,
    correlation_id: str | None,
):
    from app.schemas.classification import ClassificationResult
    from app.schemas.extraction import ExtractionResult
    from app.workflow.contracts import ExtractionOutput

    if provider is None or not provider.available:
        raise DomainError("intake_unavailable", "Structured intake unavailable", 503)

    def load(db):
        resource = db.get(GrievanceDraft, draft_id)
        if resource is None:
            raise inaccessible()
        return resource

    def check(db, resource):
        require_read(db, actor_id, resource.owner_id)
        return True

    def mutate(db, resource):
        if resource.version != expected_version or resource.state not in EDITABLE:
            raise DomainError("draft_conflict", "Draft state or version conflict", 409)
        try:
            issue = reviewed_issue(resource.language, resource.complaint_text)
        except ProjectionWithheld as exc:
            raise DomainError(
                "intake_withheld",
                "Use the approved fictional water fixture for structured intake",
                403,
            ) from exc
        extraction_local = extract_local(resource)
        missing = ExtractionOutput(missing=tuple(extraction_local.missing_information))
        classification = ClassificationResult.model_validate(
            classify_local(db, resource.complaint_text)
        )
        _policy_allows(db, resource.complaint_text)
        try:
            parsed = provider.structured(resource.language, missing, approved_issue=issue)
        except ProviderUnavailable as exc:
            raise DomainError("intake_unavailable", "Structured intake unavailable", 503) from exc
        append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor_id,
                "intake.structured_advisory",
                "grievance_draft",
                draft_id,
                "allowed",
                getattr(provider, "source", "openai_intake"),
                correlation_id,
            ),
        )
        changed = db.execute(
            update(GrievanceDraft)
            .where(
                GrievanceDraft.id == draft_id,
                GrievanceDraft.owner_id == actor_id,
                GrievanceDraft.version == expected_version,
                GrievanceDraft.state.in_(EDITABLE),
            )
            .values(
                summary=parsed.summary,
                proposed_category_id=classification.candidate_category_id,
                classification_state=classification.state,
                human_review_required=True,
                version=GrievanceDraft.version + 1,
                updated_at=datetime.now(UTC),
            )
        )
        if changed.rowcount != 1:
            raise DomainError("draft_conflict", "Draft state or version conflict", 409)
        db.flush()
        db.expire_all()
        row = db.get(GrievanceDraft, draft_id)
        advisory = IntakeAdvisoryView(
            provider=getattr(provider, "source", "openai_intake"),
            summary=parsed.summary,
            clarification_field=parsed.clarification_field,
            clarification=parsed.clarification,
            missing_information=list(parsed.missing),
        )
        return StructuredIntakeView(
            draft=DraftView.model_validate(row),
            extraction=ExtractionResult.model_validate(extraction_local),
            classification=classification,
            advisory=advisory,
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