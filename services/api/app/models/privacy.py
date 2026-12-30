"""Anonymous grievance submission credentials and authorized identity disclosure logs."""

from sqlalchemy import BigInteger, Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AnonymousSubmission(Base):
    __tablename__ = "anonymous_submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    grievance_id: Mapped[str] = mapped_column(
        ForeignKey("grievances.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    reference: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    credential_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    privacy_mode: Mapped[str] = mapped_column(String(24), default="anonymous", nullable=False)
    redacted_summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class IdentityDisclosureLog(Base):
    __tablename__ = "identity_disclosure_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    grievance_id: Mapped[str] = mapped_column(
        ForeignKey("grievances.id", ondelete="CASCADE"), index=True, nullable=False
    )
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(255), nullable=False)
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    expires_at: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
