from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class WhatsAppLink(Base):
    __tablename__ = "whatsapp_links"

    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    challenge: Mapped[str | None] = mapped_column(String(64), unique=True)
    sender: Mapped[str | None] = mapped_column(String(64), unique=True)
    language: Mapped[str] = mapped_column(String(2))
    expires: Mapped[int] = mapped_column(BigInteger)
    opted_in: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notifications_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_inbound_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class WhatsAppReceipt(Base):
    __tablename__ = "whatsapp_receipts"

    message_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    reply: Mapped[str | None] = mapped_column(String(1024))
    lease_until: Mapped[int] = mapped_column(BigInteger)
    created: Mapped[int] = mapped_column(BigInteger, index=True)
    status: Mapped[str] = mapped_column(String(32), default="received", nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(128), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    status_updated_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(256))


class WhatsAppConversation(Base):
    __tablename__ = "whatsapp_conversations"

    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    preferred_language: Mapped[str] = mapped_column(String(2), default="en", nullable=False)
    reply_style: Mapped[str] = mapped_column(String(20), default="en", nullable=False)
    current_intent: Mapped[str] = mapped_column(String(32), default="idle", nullable=False)
    active_draft_id: Mapped[str | None] = mapped_column(
        ForeignKey("grievance_drafts.id", ondelete="SET NULL")
    )
    supplied_fields: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    missing_fields: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    pending_confirmation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    authorized_reference: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class WhatsAppEvidence(Base):
    __tablename__ = "whatsapp_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    draft_id: Mapped[str | None] = mapped_column(
        ForeignKey("grievance_drafts.id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    evidence_type: Mapped[str] = mapped_column(String(16), nullable=False)  # "image" | "location"
    provider_message_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    media_type: Mapped[str | None] = mapped_column(String(64))
    content: Mapped[bytes | None] = mapped_column(LargeBinary)
    caption: Mapped[str | None] = mapped_column(Text)
    ai_observation: Mapped[str | None] = mapped_column(Text)
    ai_category: Mapped[str | None] = mapped_column(String(128))
    ai_confidence: Mapped[float | None] = mapped_column(Float)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    location_name: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(String(512))
    verification_status: Mapped[str] = mapped_column(
        String(32), default="unverified", nullable=False
    )
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class WhatsAppNotification(Base):
    __tablename__ = "whatsapp_notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    grievance_id: Mapped[str | None] = mapped_column(
        ForeignKey("grievances.id", ondelete="CASCADE"), index=True
    )
    draft_id: Mapped[str | None] = mapped_column(
        ForeignKey("grievance_drafts.id", ondelete="CASCADE"), index=True
    )
    recipient_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    notification_type: Mapped[str] = mapped_column(String(48), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), default="whatsapp", nullable=False)
    language: Mapped[str] = mapped_column(String(2), default="en", nullable=False)
    template_name: Mapped[str | None] = mapped_column(String(128))
    template_params: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    scheduled_at: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(128), index=True)
    thread_id: Mapped[str | None] = mapped_column(String(128), index=True)
    subject: Mapped[str | None] = mapped_column(String(255))
    html_body: Mapped[str | None] = mapped_column(Text)
    failure_category: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    completed_at: Mapped[int | None] = mapped_column(BigInteger)


class CommunicationPreference(Base):
    __tablename__ = "communication_preferences"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    email_opted_in: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    whatsapp_opted_in: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    preferred_channel: Mapped[str] = mapped_column(String(16), default="both", nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(2), default="en", nullable=False)
    reminder_cooldown_seconds: Mapped[int] = mapped_column(Integer, default=21600, nullable=False)
    updated_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class OmnichannelMemory(Base):
    __tablename__ = "omnichannel_memories"

    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    preferred_language: Mapped[str] = mapped_column(String(2), default="en", nullable=False)
    active_draft_id: Mapped[str | None] = mapped_column(
        ForeignKey("grievance_drafts.id", ondelete="SET NULL")
    )
    expected_draft_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_intent: Mapped[str] = mapped_column(String(32), default="idle", nullable=False)
    supplied_fields: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    missing_fields: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    pending_confirmation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_channel: Mapped[str] = mapped_column(String(16), default="web", nullable=False)
    last_grievance_ref: Mapped[str | None] = mapped_column(String(64))
    recent_turns: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    updated_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
