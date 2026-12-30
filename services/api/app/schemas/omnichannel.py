"""Normalized omnichannel message envelope and portal view schemas."""

from typing import Any, Literal

from pydantic import BaseModel, Field

ChannelName = Literal["whatsapp", "gmail", "web", "voice"]
MessageKind = Literal["text", "audio", "image", "location", "email", "web_form"]


class ChannelMessage(BaseModel):
    internal_message_id: str
    provider_message_id: str | None = None
    channel: ChannelName
    citizen_id: str | None = None
    conversation_id: str
    message_type: MessageKind
    content: str = ""
    language: str = "en"
    attachment_refs: list[str] = Field(default_factory=list)
    location: dict[str, float | str | None] | None = None
    timestamp: int
    auth_verified: bool = False
    status: str = "received"
    metadata: dict[str, Any] = Field(default_factory=dict)
