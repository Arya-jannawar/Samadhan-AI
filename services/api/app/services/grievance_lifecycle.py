"""Draft transition policy; no grievance resolution or closure workflow."""

from app.core.errors import DomainError

DRAFT_TRANSITIONS = {
    "captured": {
        "captured",
        "awaiting_clarification",
        "awaiting_citizen_confirmation",
        "confirmed",
        "abandoned",
    },
    "awaiting_clarification": {
        "awaiting_clarification",
        "awaiting_citizen_confirmation",
        "captured",
        "confirmed",
        "abandoned",
    },
    "awaiting_citizen_confirmation": {
        "awaiting_clarification",
        "awaiting_citizen_confirmation",
        "captured",
        "confirmed",
        "abandoned",
    },
    "needs_human_review": {
        "awaiting_clarification",
        "awaiting_citizen_confirmation",
        "captured",
        "confirmed",
        "abandoned",
    },
    "confirmed": set(),
    "abandoned": set(),
}


def validate_transition(current: str, target: str) -> None:
    if target not in DRAFT_TRANSITIONS.get(current, set()):
        raise DomainError("draft_conflict", "Draft state or version conflict", 409)
