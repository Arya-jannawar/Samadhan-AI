from sqlalchemy import JSON, BigInteger, Boolean, ForeignKey, Integer, String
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
