"""A supporting file belongs to a draft and follows it into the confirmed grievance."""

from sqlalchemy import ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DraftAttachment(Base):
    __tablename__ = "draft_attachments"

    draft_id: Mapped[str] = mapped_column(ForeignKey("grievance_drafts.id"), primary_key=True)
    media_type: Mapped[str] = mapped_column(String(32))
    content: Mapped[bytes] = mapped_column(LargeBinary)
