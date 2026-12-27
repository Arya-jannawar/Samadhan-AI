"""Only allowlisted codes, counters and opaque references may cross a checkpoint."""

from datetime import datetime
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing_extensions import TypedDict

from app.schemas.clarification import ClarificationInput
from app.schemas.duplicates import Review
from app.schemas.grievance_registration import ConfirmationInput
from app.schemas.sla import State as DeadlineState
from app.schemas.sla import Verdict

Kind = Literal["draft", "grievance"]
Gate = Literal[
    "clarification",
    "confirmation",
    "sensitive_review",
    "classification_review",
    "duplicate_review",
    "escalation_review",
]
Node = Literal["privacy", "intake", "classification", "rag", "duplicate", "sla", "human", "finish"]
Outcome = Literal[
    "running",
    "waiting",
    "registered",
    "advisory",
    "cancelled",
    "unavailable",
    "denied",
    "conflict",
    "reconcile",
    "budget_exhausted",
]
Version = Annotated[int, Field(strict=True, ge=1)]
Language = Literal["en", "hi", "mr"]


class Safe(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Start(Safe):
    kind: Kind
    resource: UUID


class Resume(Safe):
    revision: Version
    interrupt_id: UUID
    decision: Literal[
        "recheck", "cancel", "confirm", "clarify", "review_duplicate", "review_escalation", "defer"
    ]
    confirmation: ConfirmationInput | None = None
    clarification: ClarificationInput | None = None
    duplicate: Review | None = None
    escalation: Verdict | None = None

    @model_validator(mode="after")
    def one_payload(self):
        fields = {
            "confirm": "confirmation",
            "clarify": "clarification",
            "review_duplicate": "duplicate",
            "review_escalation": "escalation",
        }
        supplied = {f for f in fields.values() if getattr(self, f) is not None}
        if supplied != ({fields[self.decision]} if self.decision in fields else set()):
            raise ValueError("Invalid decision payload")
        return self


Failure = Literal[
    "invalid_structured_output",
    "provider_timeout",
    "dependency_unavailable",
    "permission_denied",
    "stale_version",
    "transaction_uncertain",
    "budget_exhausted",
]


class PublicStatus(Safe):
    run: UUID
    revision: Version
    outcome: Outcome
    error: Failure | None = None
    gate: Gate | None = None
    interrupt_id: UUID | None = None
    resource_version: Version | None = None
    registered_grievance: UUID | None = None
    historical_outcome: Literal["advisory", "insufficient_evidence", "unavailable"] | None = None
    duplicate_outcome: Literal["candidates", "insufficient_information", "unavailable"] | None = (
        None
    )
    deadline_state: DeadlineState | None = None
    target: UUID | None = None
    target_version: Version | None = None
    result: (
        Literal["registered", "clarified", "duplicate_reviewed", "escalation_reviewed"] | None
    ) = None


# Existing SQL-backed registration, duplicate and escalation gates keep their own receipts.
# Case tools add a separate per-case human decision through the isolated action registry.
CaseTool = Literal["work_order", "start", "resolve", "route", "assign"]

ToolId = Literal[
    CaseTool,
    "simulated_notification",
    "structured_extraction",
    "current_scope",
    "local_extraction",
    "category_check",
    "recommendation_receipt",
    "duplicate_detection",
    "sla_assessment",
    "clarification",
    "registration",
    "duplicate_decision",
    "escalation_decision",
]


class Event(Safe):
    execution: Literal["local", "provider_configured", "human"] = "local"
    reason: Gate | None = None
    run: UUID
    correlation: UUID
    node: Node
    tool: ToolId | None = None
    error: Failure | None = None
    started: datetime
    finished: datetime
    handoff: str = Field(
        pattern="^(privacy|intake|classification|rag|duplicate|sla|human|finish|end)$"
    )
    outcome: Outcome
    retry: int = Field(ge=0, le=1)


class EventSink(Protocol):
    def __call__(self, event: Event) -> None: ...


class State(TypedDict, total=False):
    error: Failure | None
    schema_version: int
    run: str
    correlation: str
    actor: str
    kind: Kind
    resource: str
    resource_version: int
    language: Language
    node: Node
    outcome: Outcome
    gate: Gate | None
    question: str | None
    proposal: str | None
    proposal_version: int | None
    receipt: str | None
    registered: str | None
    category: str | None
    department: str | None
    approved_policy: bool
    advisory_status: Literal["advisory", "insufficient_evidence", "unavailable"]
    duplicate_outcome: Literal["candidates", "insufficient_information", "unavailable"]
    deadline_state: DeadlineState
    retry: int
    decisions: int


class ProposalOutput(Safe):
    category: UUID | None
    department: UUID | None
    confidence: Annotated[float, Field(strict=True, ge=0, le=1)] | None


class ExtractionOutput(Safe):
    missing: tuple[Literal["locality", "taluka", "incident_date"], ...] = Field(max_length=3)


class ProjectionWithheld(Exception):
    """The current source has no approved minimized projection."""


class StructuredProvider(Protocol):
    """Offline test composition. Receives only approved codes, never citizen text."""

    def extract(self, language: Language, missing: ExtractionOutput) -> ExtractionOutput: ...
    def classify(self, language: Language, category: UUID, department: UUID) -> ProposalOutput: ...


class FictionalProvider:
    def extract(self, language, missing):
        return missing

    def classify(self, language, category, department):
        return ProposalOutput(category=category, department=department, confidence=1.0)
