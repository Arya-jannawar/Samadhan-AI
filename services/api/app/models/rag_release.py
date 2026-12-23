"""Restricted, versioned RAG release records. No grievance content is stored here."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ReleaseDomain(Base):
    __tablename__ = "rag_release_domains"
    __table_args__ = (
        UniqueConstraint("dataset"),
        CheckConstraint("dataset IN ('official_historical','fictional_fixture')"),
        CheckConstraint("epoch > 0"),
        CheckConstraint("status IN ('disabled','enabled')"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    dataset: Mapped[str] = mapped_column(String(32), nullable=False)
    epoch: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)


class ActorAuthorizationVersion(Base):
    __tablename__ = "actor_authorization_versions"
    __table_args__ = (CheckConstraint("version > 0"),)
    actor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(BigInteger, nullable=False)


class ReleaseGeneration(Base):
    __tablename__ = "rag_generations"
    __table_args__ = (
        UniqueConstraint("domain_id", "id"),
        UniqueConstraint("domain_id", "active_slot"),
        CheckConstraint("active_slot IS NULL OR active_slot = 1"),
        CheckConstraint("row_count BETWEEN 0 AND 10000 AND dimensions BETWEEN 1 AND 8192"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    domain_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rag_release_domains.id"), nullable=False
    )
    dataset_version: Mapped[str] = mapped_column(String(128), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    index_version: Mapped[str] = mapped_column(String(128), nullable=False)
    contract_version: Mapped[str] = mapped_column(String(128), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    model_revision: Mapped[str] = mapped_column(String(128), nullable=False)
    active_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)


class GenerationIntegrity(Base):
    """Write-once binding for one SQL generation. Legacy generations have no row."""

    __tablename__ = "rag_generation_integrity"
    __table_args__ = (
        CheckConstraint("artifact_format = 'sqlite-f32le-v1'"),
        CheckConstraint("length(artifact_sha256) = 64 AND length(manifest_sha256) = 64"),
    )
    generation_id: Mapped[str] = mapped_column(ForeignKey("rag_generations.id"), primary_key=True)
    artifact_format: Mapped[str] = mapped_column(String(32), nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class QueryProjectionRevision(Base):
    __tablename__ = "rag_query_projections"
    __table_args__ = (
        UniqueConstraint("domain_id", "grievance_id", "active_slot"),
        CheckConstraint(
            "((status = 'approved' AND active_slot IS NOT NULL AND active_slot = 1) OR (status = 'revoked' AND active_slot IS NULL))"
        ),
        CheckConstraint("length(digest) = 64"),
        CheckConstraint("grievance_version > 0"),
        UniqueConstraint("domain_id", "grievance_id", "grievance_version", "id", "digest"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    domain_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rag_release_domains.id"), nullable=False
    )
    grievance_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("grievances.id"), nullable=False
    )
    grievance_version: Mapped[int] = mapped_column(BigInteger, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    active_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)


class HistoricalApprovalRevision(Base):
    __tablename__ = "rag_historical_approvals"
    __table_args__ = (
        UniqueConstraint("domain_id", "historical_id", "active_slot"),
        CheckConstraint(
            "((status = 'approved' AND active_slot IS NOT NULL AND active_slot = 1) OR (status = 'revoked' AND active_slot IS NULL))"
        ),
        CheckConstraint("length(digest) = 64"),
        UniqueConstraint("domain_id", "historical_id", "id", "digest"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    domain_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rag_release_domains.id"), nullable=False
    )
    historical_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("historical_grievances.id"), nullable=False
    )
    dataset_version: Mapped[str] = mapped_column(String(128), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    active_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ResolutionAttestation(Base):
    __tablename__ = "rag_resolution_attestations"
    __table_args__ = (
        UniqueConstraint("domain_id", "historical_id", "document_revision", "active_slot"),
        CheckConstraint(
            "((status = 'approved' AND active_slot IS NOT NULL AND active_slot = 1) OR (status = 'revoked' AND active_slot IS NULL))"
        ),
        CheckConstraint("length(digest) = 64"),
        UniqueConstraint("domain_id", "historical_id", "document_revision", "digest", "id"),
        ForeignKeyConstraint(
            ["domain_id", "historical_id", "document_revision", "digest"],
            [
                "rag_historical_approvals.domain_id",
                "rag_historical_approvals.historical_id",
                "rag_historical_approvals.id",
                "rag_historical_approvals.digest",
            ],
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    domain_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rag_release_domains.id"), nullable=False
    )
    historical_id: Mapped[str] = mapped_column(String(36), nullable=False)
    document_revision: Mapped[str] = mapped_column(String(36), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    active_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ReleaseReceipt(Base):
    __tablename__ = "rag_release_receipts"
    __table_args__ = (
        UniqueConstraint("audit_event_id"),
        UniqueConstraint("decision_id", "outcome", "domain_id"),
        ForeignKeyConstraint(
            ["domain_id", "generation_id"], ["rag_generations.domain_id", "rag_generations.id"]
        ),
        ForeignKeyConstraint(
            [
                "domain_id",
                "grievance_id",
                "grievance_version",
                "projection_revision",
                "projection_digest",
            ],
            [
                "rag_query_projections.domain_id",
                "rag_query_projections.grievance_id",
                "rag_query_projections.grievance_version",
                "rag_query_projections.id",
                "rag_query_projections.digest",
            ],
        ),
        CheckConstraint("outcome IN ('advisory','insufficient_evidence','unavailable','denied')"),
        CheckConstraint(
            "(outcome = 'denied' AND grievance_id IS NULL) OR (outcome <> 'denied' AND grievance_id IS NOT NULL)"
        ),
        CheckConstraint(
            "(outcome = 'advisory' AND domain_id IS NOT NULL AND generation_id IS NOT NULL AND projection_revision IS NOT NULL AND projection_digest IS NOT NULL AND grievance_version IS NOT NULL AND actor_version IS NOT NULL AND domain_epoch IS NOT NULL AND grievance_version > 0 AND actor_version > 0 AND domain_epoch > 0) OR (outcome <> 'advisory' AND domain_id IS NULL AND generation_id IS NULL AND projection_revision IS NULL AND projection_digest IS NULL AND grievance_version IS NULL AND actor_version IS NULL AND domain_epoch IS NULL)"
        ),
    )
    decision_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    audit_event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("audit_events.id"), nullable=False
    )
    actor_id: Mapped[str] = mapped_column(String(36), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    grievance_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("grievances.id"), nullable=True
    )
    domain_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    generation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    projection_revision: Mapped[str | None] = mapped_column(String(36), nullable=True)
    projection_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    grievance_version: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    actor_version: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    domain_epoch: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class ReceiptEvidence(Base):
    __tablename__ = "rag_receipt_evidence"
    __table_args__ = (
        UniqueConstraint("decision_id", "historical_id"),
        CheckConstraint("outcome = 'advisory'"),
        CheckConstraint("position BETWEEN 1 AND 50"),
        ForeignKeyConstraint(
            ["decision_id", "outcome", "domain_id"],
            [
                "rag_release_receipts.decision_id",
                "rag_release_receipts.outcome",
                "rag_release_receipts.domain_id",
            ],
        ),
        ForeignKeyConstraint(
            ["domain_id", "historical_id", "document_revision", "digest", "attestation_revision"],
            [
                "rag_resolution_attestations.domain_id",
                "rag_resolution_attestations.historical_id",
                "rag_resolution_attestations.document_revision",
                "rag_resolution_attestations.digest",
                "rag_resolution_attestations.id",
            ],
        ),
    )
    decision_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    domain_id: Mapped[str] = mapped_column(String(36), nullable=False)
    historical_id: Mapped[str] = mapped_column(String(36), nullable=False)
    document_revision: Mapped[str] = mapped_column(String(36), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    attestation_revision: Mapped[str] = mapped_column(String(36), nullable=False)
