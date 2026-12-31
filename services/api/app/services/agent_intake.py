"""Conversational agent turns: dynamic questions, field extraction, auto-analyze."""

from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import GrievanceDraft
from app.schemas.agent_intake import AgentEligibility, AgentTurnRequest, AgentTurnResponse
from app.schemas.grievance_draft import DraftView
from app.services import structured_intake
from app.services.agent_intake_llm import (
    agent_intake_approved,
    agent_request_body,
    parse_agent_completion,
)
from app.services.audit import AuditInput, append_audit
from app.services.grievance_draft import EDITABLE, analyze_draft, inaccessible, require_read
from app.services.grievance_registration import preview as build_preview
from app.services.intake_provider import FallbackIntakeProvider, OpenAIIntakeProvider
from app.services.protected_mutation import execute_protected_mutation
from app.services.structured_intake_llm import ProviderUnavailable, reviewed_issue
from app.services.voice_provider import TEXT_MODEL, GroqIntakeProvider
from app.workflow.contracts import ProjectionWithheld


def eligibility(
    session: Session, actor_id: str, draft_id: str, version: int, *, provider
) -> AgentEligibility:
    gate = structured_intake.eligibility(
        session,
        actor_id,
        draft_id,
        version,
        provider_available=bool(agent_intake_approved() and provider and provider.available),
    )
    return AgentEligibility(provider_available=gate.provider_available, eligible=gate.eligible)


def _provider_source(provider) -> str:
    if isinstance(provider, FallbackIntakeProvider):
        return provider.source
    return getattr(provider, "source", "openai_intake")


def _chat(provider, body: dict) -> dict:
    errors: list[Exception] = []
    candidates: tuple = (provider,)
    if isinstance(provider, FallbackIntakeProvider):
        candidates = tuple(c for c in (provider._primary, provider._fallback) if c is not None)
    for candidate in candidates:
        if not getattr(candidate, "available", False):
            continue
        try:
            if isinstance(candidate, OpenAIIntakeProvider):
                result = candidate._post_chat(body)
            elif isinstance(candidate, GroqIntakeProvider):
                groq_body = dict(body)
                groq_body["model"] = TEXT_MODEL
                if "max_tokens" in groq_body:
                    groq_body["max_completion_tokens"] = groq_body.pop("max_tokens")
                result = candidate._request("chat/completions", json=groq_body)
            else:
                continue
            if isinstance(provider, FallbackIntakeProvider):
                provider._last_source.set(candidate.source)
            return result
        except Exception as exc:
            errors.append(exc)
    if errors:
        raise ProviderUnavailable("provider_unavailable")
    raise ProviderUnavailable("provider_disabled")


def _model_name(provider) -> str:
    if isinstance(provider, OpenAIIntakeProvider):
        return provider._model()
    if isinstance(provider, FallbackIntakeProvider) and provider._primary.available:
        return provider._primary._model()
    if isinstance(provider, GroqIntakeProvider):
        return TEXT_MODEL
    if isinstance(provider, FallbackIntakeProvider) and provider._fallback.available:
        return TEXT_MODEL
    return TEXT_MODEL


def agent_turn(
    session: Session,
    actor_id: str,
    draft_id: str,
    payload: AgentTurnRequest,
    provider,
    *,
    settings,
    correlation_id: str | None,
    catalog: bool = False,
) -> AgentTurnResponse:
    if not agent_intake_approved() or provider is None or not provider.available:
        raise DomainError("agent_unavailable", "Agent intake unavailable", 503)

    projection_holder: dict = {}

    def load(db):
        resource = db.get(GrievanceDraft, draft_id)
        if resource is None:
            raise inaccessible()
        return resource

    def check(db, resource):
        require_read(db, actor_id, resource.owner_id)
        return True

    def mutate(db, resource):
        if resource.version != payload.expected_version or resource.state not in EDITABLE:
            raise DomainError("draft_conflict", "Draft state or version conflict", 409)
        structured_intake.require_ordinary_policy(db, resource)
        try:
            issue = reviewed_issue(resource.language, resource.complaint_text)
        except ProjectionWithheld as exc:
            raise DomainError(
                "intake_withheld", "Reviewed fictional fixture required", 403
            ) from exc
        body = agent_request_body(
            model=_model_name(provider),
            language=resource.language,
            issue=issue,
            location_supplied=bool(resource.locality or resource.taluka),
            reply_supplied=bool(payload.citizen_message),
            completion_limit_key="max_tokens",
        )
        try:
            parsed = parse_agent_completion(_chat(provider, body))
        except (ProviderUnavailable, ValueError) as exc:
            raise DomainError("agent_unavailable", "Agent intake unavailable", 503) from exc
        projection_holder["parsed"] = parsed
        updates = {"updated_at": datetime.now(UTC), "version": GrievanceDraft.version + 1}
        # Parse the optional "locality, taluka" reply locally, ignoring model guesses.
        if payload.citizen_message:
            parts = [part.strip() for part in payload.citizen_message.split(",")]
            if len(parts) == 2 and all(0 < len(part) <= 255 for part in parts):
                if not resource.locality:
                    updates["locality"] = parts[0]
                if not resource.taluka:
                    updates["taluka"] = parts[1]
        changed = db.execute(
            update(GrievanceDraft)
            .where(
                GrievanceDraft.id == draft_id,
                GrievanceDraft.owner_id == actor_id,
                GrievanceDraft.version == payload.expected_version,
                GrievanceDraft.state.in_(EDITABLE),
            )
            .values(**updates),
        )
        if changed.rowcount != 1:
            raise DomainError("draft_conflict", "Draft state or version conflict", 409)
        append_audit(
            db,
            AuditInput(
                "SYSTEM",
                None,
                "agent.intake_turn",
                "grievance_draft",
                draft_id,
                "succeeded",
                "agent_projection",
                correlation_id,
            ),
        )
        db.flush()
        db.expire_all()
        return DraftView.model_validate(db.get(GrievanceDraft, draft_id))

    draft_view = execute_protected_mutation(
        session,
        actor_id=actor_id,
        permission="grievance.create_own",
        load_resource=load,
        check_resource=check,
        mutate=mutate,
        target_type="grievance_draft",
    )
    parsed = projection_holder["parsed"]
    analysis = preview = None
    status = "questioning"
    if parsed.ready_for_analysis:
        analysis = analyze_draft(session, actor_id, draft_id, draft_view.version, catalog=catalog)
        draft_view = analysis.draft
        preview = build_preview(session, actor_id, draft_id, settings, catalog=catalog)
        status = "ready_for_preview"
    return AgentTurnResponse(
        draft=draft_view,
        assistant_message=parsed.assistant_message,
        status=status,
        provider=_provider_source(provider),  # type: ignore[arg-type]
        analysis=analysis,
        preview=preview,
    )
