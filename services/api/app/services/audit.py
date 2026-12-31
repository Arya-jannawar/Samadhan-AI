"""Validated append-only service. Transaction ownership remains with the caller."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.logging import request_correlation_id
from app.models import AuditEvent

RAG_OUTCOMES = frozenset(
    {
        ("advisory", "verified_resolution_evidence"),
        ("insufficient_evidence", "projection_unapproved"),
        ("insufficient_evidence", "no_eligible_history"),
        ("insufficient_evidence", "resolution_unverified"),
        ("unavailable", "domain_not_ready"),
        ("unavailable", "generation_incompatible"),
        ("unavailable", "authority_unavailable"),
        ("unavailable", "adapter_unavailable"),
        ("unavailable", "consistency_retry_exhausted"),
        ("denied", "resource_unavailable"),
    }
)

TARGET_TYPES = {"category", "grievance", "grievance_draft", "system"}


@dataclass(frozen=True)
class AuditInput:
    actor_type: str
    actor_id: str | None
    action: str
    target_type: str
    target_id: str
    outcome: str
    reason_code: str
    correlation_id: str | None = None
    model_id: str | None = None
    confidence: float | None = None


def _uuid(value: str | None) -> bool:
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except (ValueError, TypeError, AttributeError):
        return False


def append_audit(session: Session, item: AuditInput) -> AuditEvent:
    """Flush a validated event into the caller's active transaction; never commit or rollback."""
    if not session.in_transaction():
        raise RuntimeError("Audit requires a caller-owned active transaction")
    if any(
        type(value) is not str
        for value in (
            item.actor_type,
            item.action,
            item.target_type,
            item.target_id,
            item.outcome,
            item.reason_code,
        )
    ):
        raise ValueError("Invalid audit classification")
    if (
        item.actor_type not in {"HUMAN", "SYSTEM"}
        or (item.actor_type == "HUMAN" and not _uuid(item.actor_id))
        or (item.actor_type == "SYSTEM" and item.actor_id is not None)
    ):
        raise ValueError("Invalid audit actor")
    if item.action == "advisory.infer":
        from app.services.officer_advisory import MODEL

        if (item.actor_type != "SYSTEM" or item.target_type != "grievance" or not _uuid(item.target_id)
                or item.model_id != MODEL or not _uuid(item.correlation_id)
                or (item.confidence is not None and (type(item.confidence) is not float
                    or not 0 <= item.confidence <= 1))):
            raise ValueError("Invalid local model audit")
    elif item.model_id is not None or item.confidence is not None:
        raise ValueError("AI audit metadata requires a future trusted AI integration")
    if item.target_type not in TARGET_TYPES:
        raise ValueError("Invalid audit target type")
    if item.action == "rag.recommendation" and (
        item.actor_type != "HUMAN"
        or item.target_type != "grievance"
        or (item.target_id == "unresolved") != (item.outcome == "denied")
    ):
        raise ValueError("Invalid recommendation audit")
    if item.action.startswith("duplicates.") and (
        item.actor_type != "HUMAN" or item.target_type != "grievance"
        or not _uuid(item.target_id) or not _uuid(item.correlation_id)
    ):
        raise ValueError("Invalid duplicate audit")
    if item.action == "agent.intake_turn":
        if (
            item.actor_type != "SYSTEM"
            or item.target_type != "grievance_draft"
            or not _uuid(item.target_id)
        ):
            raise ValueError("Invalid agent intake audit")
    elif item.action == "agent.autopilot":
        if (
            item.actor_type != "SYSTEM"
            or item.target_type != "grievance"
            or not _uuid(item.target_id)
        ):
            raise ValueError("Invalid agent autopilot audit")
    elif item.action.startswith(("sla.", "case.", "agent.")) and (
        item.actor_type != "HUMAN" or item.target_type != "grievance"
        or not _uuid(item.target_id) or not _uuid(item.correlation_id)
    ):
        raise ValueError("Invalid SLA audit")
    if item.action in ("receipt.issue", "routing.fulfill") and (
        item.actor_type != "SYSTEM" or item.target_type != "grievance"
        or not _uuid(item.target_id) or not _uuid(item.correlation_id)
    ):
        raise ValueError("Invalid receipt audit")
    valid = {
        "case.refer": {("succeeded", "citizen_catalog_referral")},
        "case.delegate": {("succeeded", "protected_review_delegated")},
        "case.field_review": {("succeeded", "field_observations_recorded")},
        "case.clarification_requested": {("succeeded", "clarification_requested")},
        "case.rejected_invalid": {("succeeded", "invalid_report_rejected")},
        "case.before_photo_requested": {("succeeded", "before_photo_requested")},
        "citizen.before_photo_uploaded": {
            ("succeeded", reason)
            for reason in (
                "location_consented",
                "location_reused",
                "location_declined",
                "location_unavailable",
            )
        },
        "officer.after_photo_captured": {
            ("succeeded", reason)
            for reason in (
                "location_consented",
                "location_declined",
                "location_unavailable",
            )
        },
        "case.task": {("succeeded", reason) for reason in (
            "created", "started", "completed", "transferred", "loop_stopped", "resumed",
        )},
        "advisory.infer": {("advisory", "tone_scored"), ("advisory", "tone_abstained")},
        "routing.fulfill": {("succeeded", "routing_corrected")},
        "receipt.issue": {("succeeded", "tracking_receipt_issued")},
        **{f"case.{action}": {("succeeded", reason)} for action, reason in (
            ("route", "review_completed"), ("transfer", "transfer_reviewed"), ("assign", "officer_assigned"),
            ("start", "work_started"), ("resolve", "resolution_submitted"),
            ("accept", "citizen_accepted"), ("dispute", "citizen_dispute"),
        )},
        "voice.fixture_transcription": {("allowed","reviewed_fixture")},
        "attachment.download": {("allowed", "private_file_released")},
        "intake.structured_advisory": {
            ("allowed", "fictional_transport"),
            ("allowed", "groq_intake"),
            ("allowed", "openai_intake"),
        },
        "agent.propose": {("succeeded","proposal_recorded")},
        "agent.review": {("succeeded","human_rejected"),("succeeded","human_approved")},
        "agent.intake_turn": {("succeeded", "agent_projection")},
        "agent.autopilot": {
            ("succeeded", "intake_verified"),
            ("succeeded", "review_required"),
            ("succeeded", "review_completed"),
            ("succeeded", "officer_assigned"),
            ("succeeded", "work_started"),
            ("succeeded", "resolved"),
            ("succeeded", "closed"),
        },
        "sla.refresh": {("succeeded", "assessment_recorded")},
        "escalation.review_timeout": {("succeeded", "supervisor_review_timeout")},
        "sla.adjust": {("succeeded","policy_correction"), ("succeeded","authorized_extension")},
        "sla.review": {("succeeded","supervisor_review_needed"), ("succeeded","already_addressed"), ("succeeded","not_warranted")},
        "duplicates.detect": {("succeeded", "assessment_completed")},
        "duplicates.withdraw_group": {("succeeded","incorrect_link"),("succeeded","new_information")},
        "duplicates.group": {("succeeded", "same_incident")},
        "duplicates.accept": {("succeeded", "same_incident")},
        "duplicates.reject": {("succeeded", "different_incident"), ("succeeded", "insufficient_support")},
        "duplicates.withdraw": {("succeeded", "incorrect_link"), ("succeeded", "new_information")},
        "rag.recommendation": RAG_OUTCOMES,
        "authorization.check": {("allowed", "permission_granted"), ("denied", "permission_denied")},
        "privacy.provider_access": {
            ("allowed", "policy_permitted"),
            ("denied", "policy_denied"),
            ("denied", "permission_denied"),
            ("denied", "payload_disallowed"),
        },
        "protected.mutation": {("succeeded", "mutation_completed")},
        "protected.replay": {("succeeded", "request_replayed")},
        "integration.probe": {("allowed", "probed")},
        "integration.job_retry": {("allowed", "retried")},
        "integration.job_cancel": {("allowed", "cancelled")},
        "integration.recover": {("allowed", "recovered")},
        "grievance.refer": {("succeeded", "referral_recorded")},
        "chat.intent_gate": {
            ("succeeded", "intent_classified"),
            ("succeeded", "non_grievance_blocked"),
        },
        "privacy.anonymous_submit": {("succeeded", "anonymous_created")},
        "privacy.identity_disclose": {
            ("allowed", "disclosure_granted"),
            ("denied", "disclosure_denied"),
        },
    }
    if (item.outcome, item.reason_code) not in valid.get(item.action, ()):
        raise ValueError("Inconsistent audit outcome")
    if item.target_id != "unresolved" and not _uuid(item.target_id):
        raise ValueError("Invalid audit target")
    correlation = (
        item.correlation_id if item.correlation_id is not None else request_correlation_id.get()
    )
    if (item.action == "rag.recommendation" or correlation is not None) and not _uuid(correlation):
        raise ValueError("Invalid correlation identifier")
    event = AuditEvent(
        actor_type=item.actor_type,
        actor_id=item.actor_id,
        action=item.action,
        target_type=item.target_type,
        target_id=item.target_id,
        outcome=item.outcome,
        reason_code=item.reason_code,
        reason="structured_policy_event",
        model_id=item.model_id,
        confidence=item.confidence,
        correlation_id=correlation,
        created_at=datetime.now(UTC),
    )
    session.add(event)
    session.flush()
    return event
