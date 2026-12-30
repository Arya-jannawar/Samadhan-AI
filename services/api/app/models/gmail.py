"""Persistent Gmail OAuth connection, thread conversation state, and processed message log."""

from sqlalchemy import JSON, BigInteger, Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GmailConnection(Base):
    __tablename__ = "gmail_connections"

    mailbox: Mapped[str] = mapped_column(String(255), primary_key=True)
    access_token: Mapped[str] = mapped_column(Text, default="", nullable=False)
    refresh_token: Mapped[str] = mapped_column(Text, default="", nullable=False)
    token_expires_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="disconnected", nullable=False)
    history_id: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class GmailThreadState(Base):
    __tablename__ = "gmail_threads"

    thread_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    sender_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    verified_sender: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(2), default="en", nullable=False)
    current_intent: Mapped[str] = mapped_column(String(32), default="idle", nullable=False)
    active_draft_id: Mapped[str | None] = mapped_column(
        ForeignKey("grievance_drafts.id", ondelete="SET NULL")
    )
    supplied_fields: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    missing_fields: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    pending_confirmation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    authorized_reference: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class GmailProcessedMessage(Base):
    __tablename__ = "gmail_processed_messages"

    message_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    processed_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
