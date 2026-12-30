"""Transactional release for the isolated fictional workflow."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import DomainError
from app.models import (
    ActorAuthorizationVersion,
    AuditEvent,
    Category,
    Grievance,
    GrievanceDraft,
    HistoricalApprovalRevision,
    QueryProjectionRevision,
    ReceiptEvidence,
    ReleaseReceipt,
    ResolutionAttestation,
)
from app.rag.contracts import RecommendationResult
from app.rag.integrated import IntegratedRecommendations
from app.rag.preparation import (
    DENIED,
    STALE,
    UNAVAILABLE,
    Prepared,
    StaleCandidate,
    Withheld,
    prepare,
)
from app.rag.recommendations import verified_recommendation
from app.rag.release import ReceiptMismatch, ReleaseCandidate, append_receipt
from app.rag.safety import staff_scope
from app.services.audit import AuditInput, append_audit
from app.services.release_locks import lock_domains, lock_rows

MAX_ATTEMPTS = 2


@dataclass(frozen=True)
class Decision:
    id: UUID
    actor: UUID
    grievance: UUID
    correlation: UUID


def _locked_outcome(db, request, prepared):
    (domain,) = lock_domains(
        db, (db.info.get("recommendation_dataset", "fictional_fixture"),), shared=True
    )
    versions = lock_rows(
        db,
        ActorAuthorizationVersion,
        ActorAuthorizationVersion.actor_id == str(request.actor),
        shared=True,
    )
    records = lock_rows(db, Grievance, Grievance.id == str(request.grievance), shared=True)
    if not records:
        return DENIED
    row = records[0]
    drafts = lock_rows(db, GrievanceDraft, GrievanceDraft.id == row.source_draft_id, shared=True)
    if (
        not drafts
        or drafts[0].state != "confirmed"
        or drafts[0].owner_id != row.owner_id
        or drafts[0].confirmed_by_id != row.owner_id
        or drafts[0].confirmed_at is None
    ):
        return DENIED
    lock_rows(
        db,
        QueryProjectionRevision,
        QueryProjectionRevision.domain_id == domain.id,
        QueryProjectionRevision.grievance_id == row.id,
        QueryProjectionRevision.active_slot == 1,
        shared=True,
    )
    lock_rows(db, Category, Category.id == row.category_id, shared=True)
    try:
        scope = staff_scope(db, str(request.actor), request.grievance)
    except DomainError:
        return DENIED
    if prepared == DENIED:
        return DENIED
    if domain.status != "enabled":
        return Withheld("unavailable", "domain_not_ready")
    if not versions:
        return UNAVAILABLE
    if isinstance(prepared, Withheld):
        return prepared
    c = prepared.candidate
    if (c.decision_id, c.actor_id, c.grievance_id, str(c.domain_id)) != (
        request.id,
        request.actor,
        request.grievance,
        domain.id,
    ):
        return UNAVAILABLE
    if (
        scope != prepared.scope
        or domain.epoch != c.domain_epoch
        or versions[0].version != c.actor_version
    ):
        raise StaleCandidate
    lock_rows(
        db,
        HistoricalApprovalRevision,
        HistoricalApprovalRevision.domain_id == domain.id,
        HistoricalApprovalRevision.id.in_([str(item.document_revision) for item in c.evidence]),
        shared=True,
    )
    lock_rows(
        db,
        ResolutionAttestation,
        ResolutionAttestation.domain_id == domain.id,
        ResolutionAttestation.id.in_([str(item.attestation_revision) for item in c.evidence]),
        shared=True,
    )
    return prepared


def _result(outcome):
    if isinstance(outcome, Prepared):
        return verified_recommendation(
            tuple(item.historical_id for item in outcome.candidate.evidence)
        )
    if outcome.outcome == "insufficient_evidence":
        return verified_recommendation(())
    error = {
        "generation_incompatible": "incompatible_index",
        "adapter_unavailable": "adapter_unavailable",
    }
    return RecommendationResult(status="unavailable", error=error.get(outcome.reason, "not_ready"))


def _record(db, request, outcome):
    advisory = isinstance(outcome, Prepared)
    audit = AuditInput(
        actor_type="HUMAN",
        actor_id=str(request.actor),
        action="rag.recommendation",
        target_type="grievance",
        target_id="unresolved" if outcome == DENIED else str(request.grievance),
        correlation_id=str(request.correlation),
        outcome="advisory" if advisory else outcome.outcome,
        reason_code="verified_resolution_evidence" if advisory else outcome.reason,
    )
    candidate = outcome.candidate if advisory else None
    append_receipt(
        db,
        decision_id=request.id,
        audit=audit,
        candidate=candidate,
        searched=outcome.searched if advisory else None,
    )
    return audit, candidate


def reconcile_decision(
    sessions: sessionmaker, decision_id: UUID, audit: AuditInput, candidate: ReleaseCandidate | None
) -> bool:
    """Restricted primary lookup. False includes unknown. Never returns a deliverable result."""
    with sessions.begin() as db:
        receipt = db.get(ReleaseReceipt, str(decision_id))
        if receipt is None:
            return False
        event = db.get(AuditEvent, receipt.audit_event_id)
        if event is None or any(
            getattr(event, field) != getattr(audit, field)
            for field in (
                "actor_type",
                "actor_id",
                "action",
                "target_type",
                "target_id",
                "correlation_id",
                "outcome",
                "reason_code",
            )
        ):
            return False
        if (receipt.actor_id, receipt.grievance_id, receipt.outcome) != (
            audit.actor_id,
            None if audit.outcome == "denied" else audit.target_id,
            audit.outcome,
        ):
            return False
        rows = db.scalars(
            select(ReceiptEvidence)
            .where(ReceiptEvidence.decision_id == receipt.decision_id)
            .order_by(ReceiptEvidence.position)
        ).all()
        if candidate is None:
            return audit.outcome != "advisory" and not rows
        c = candidate
        return (
            audit.outcome == "advisory"
            and c.decision_id == decision_id
            and str(c.actor_id) == receipt.actor_id
            and str(c.grievance_id) == receipt.grievance_id
            and (
                receipt.actor_version,
                receipt.grievance_version,
                receipt.domain_id,
                receipt.domain_epoch,
                receipt.projection_revision,
                receipt.projection_digest,
                receipt.generation_id,
            )
            == (
                c.actor_version,
                c.grievance_version,
                str(c.domain_id),
                c.domain_epoch,
                str(c.projection_revision),
                c.projection_digest,
                str(c.generation_id),
            )
            and [
                (r.position, r.historical_id, r.document_revision, r.digest, r.attestation_revision)
                for r in rows
            ]
            == [
                (
                    i,
                    str(e.historical_id),
                    str(e.document_revision),
                    e.sanitized_digest,
                    str(e.attestation_revision),
                )
                for i, e in enumerate(c.evidence, 1)
            ]
        )


def _known_abort(exc):
    return (
        isinstance(exc, DBAPIError)
        and not exc.connection_invalidated
        and (getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None))
        in {"40001", "40P01", "55P03"}
    )


def finalize(
    sessions: sessionmaker[Session],
    backend: IntegratedRecommendations | None,
    request: Decision,
    top_k: int,
    *,
    require_authorization_audit: bool = False,
) -> RecommendationResult:
    """Caller supplies a fresh-session primary factory and a single decision/correlation identity."""
    from app.rag.demo_historical import DemoHistoricalBackend, finalize_demo

    if isinstance(backend, DemoHistoricalBackend):
        return finalize_demo(
            sessions, request, top_k, require_authorization_audit=require_authorization_audit
        )
    if any(
        type(v) is not UUID
        for v in (request.id, request.actor, request.grievance, request.correlation)
    ):
        return _result(UNAVAILABLE)
    for attempt in range(MAX_ATTEMPTS + 1):
        pending = None
        body_error = None
        recording = False
        try:
            if backend is None or (
                backend.spec.dataset == "official_historical"
                and not backend.embedder.verified_local
            ):
                prepared = Withheld("unavailable", "domain_not_ready")
            elif attempt == MAX_ATTEMPTS:
                prepared = STALE  # Final evidence-free audit only.
            else:
                with sessions() as reader:
                    if reader.get(ReleaseReceipt, str(request.id)) is not None:
                        return _result(UNAVAILABLE)
                    try:
                        prepared = prepare(
                            reader, backend, request.actor, request.grievance, request.id, top_k
                        )
                    except (StaleCandidate, DBAPIError):
                        raise
                    except Exception:
                        prepared = UNAVAILABLE
            with sessions.begin() as db:
                try:
                    if backend is not None:
                        db.info["recommendation_dataset"] = backend.spec.dataset
                    outcome = _locked_outcome(db, request, prepared)
                    response = _result(outcome)
                    recording = True
                    if require_authorization_audit:
                        allowed = outcome != DENIED
                        append_audit(
                            db,
                            AuditInput(
                                actor_type="HUMAN",
                                actor_id=str(request.actor),
                                action="authorization.check",
                                target_type="grievance",
                                target_id=str(request.grievance) if allowed else "unresolved",
                                outcome="allowed" if allowed else "denied",
                                reason_code="permission_granted"
                                if allowed
                                else "permission_denied",
                                correlation_id=str(request.correlation),
                            ),
                        )
                    pending = _record(db, request, outcome)
                except Exception as exc:
                    body_error = exc
                    raise
            # Commit acknowledgement precedes any return of supporting IDs.
        except Exception as exc:
            if pending is not None:
                # Failure leaving the commit boundary may follow a successful commit.
                try:
                    reconcile_decision(sessions, request.id, *pending)
                except Exception:
                    pass  # Primary unreachable; status remains unknown, no replay.
                if require_authorization_audit:
                    raise RuntimeError("Decision commitment unavailable") from None
                return _result(UNAVAILABLE)
            # If unwinding replaced a body exception, rollback was not confirmed.
            if body_error is not None and body_error is not exc:
                return _result(UNAVAILABLE)
            revision_changed = isinstance(exc, ReceiptMismatch) and exc.args in {
                ("stale_candidate",),
                ("generation_incompatible",),
                ("projection_unapproved",),
                ("no_eligible_history",),
                ("resolution_unverified",),
            }
            if isinstance(exc, StaleCandidate) or revision_changed or _known_abort(exc):
                continue
            if recording and require_authorization_audit:
                raise RuntimeError("Decision recording unavailable") from None
            return _result(UNAVAILABLE)
        if outcome == DENIED:
            raise DomainError("resource_unavailable", "Resource unavailable", 404)
        return response
    return _result(STALE)
