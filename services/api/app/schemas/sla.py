"""SLA data contracts. No complaint narrative or citizen identity is an input."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


Version = Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")]
Positive = Annotated[int, Field(strict=True, gt=0)]
Ratio = Annotated[float, Field(ge=0, le=1)]
Priority = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
State = Literal[
    "insufficient_information",
    "on_track",
    "approaching_deadline",
    "breached",
    "resolved_within_sla",
    "resolved_after_sla",
]
Band = Literal["unavailable", "low", "moderate", "high"]
AlertKind = Literal[
    "approaching_deadline",
    "elevated_risk",
    "actual_breach",
    "policy_unavailable",
    "escalation_review",
]
Lifecycle = Literal[
    "registered", "awaiting_human_review", "routed", "in_progress", "resolved", "closed", "reopened"
]


class Policy(Contract):
    category_id: UUID
    department_id: UUID
    version: Version
    days: Annotated[int, Field(strict=True, ge=1, le=3650)]
    priority: Priority
    effective_from: AwareDatetime
    effective_until: AwareDatetime | None = None
    unit: Literal["elapsed_24h_day"] = "elapsed_24h_day"
    basis: Literal["confirmed_registration_event_utc"] = "confirmed_registration_event_utc"
    provenance: Literal["provisional_category_master", "fictional_fixture"]
    applicable_states: tuple[Lifecycle, ...] = (
        "registered",
        "awaiting_human_review",
        "routed",
        "in_progress",
        "resolved",
        "closed",
        "reopened",
    )

    @model_validator(mode="after")
    def interval(self):
        if not self.applicable_states or (
            self.effective_until and self.effective_until <= self.effective_from
        ):
            raise ValueError("Invalid policy interval or states")
        return self


class Deadline(Contract):
    state: State = "insufficient_information"
    registration: AwareDatetime | None = None
    original_deadline: AwareDatetime | None = None
    deadline: AwareDatetime | None = None
    elapsed_seconds: Annotated[float, Field(ge=0)] | None = None
    remaining_seconds: Annotated[float, Field(ge=0)] | None = None
    overdue_seconds: Annotated[float, Field(ge=0)] | None = None
    resolution_seconds: Annotated[float, Field(ge=0)] | None = None
    consumption: Annotated[float, Field(ge=0)] | None = None


class Statistics(Contract):
    scope: Literal["category", "department"]
    scope_id: UUID
    source: Literal["fictional_fixture"]
    provenance: Version
    as_of: AwareDatetime
    latest_observation: AwareDatetime | None = None
    duration_buckets: tuple[int, int, int, int] | None = None
    completed: int
    censored: int
    median_seconds: float | None = None
    p90_seconds: float | None = None
    breach_rate_completed: Ratio | None = None


class Signals(Contract):
    severity: Ratio | None = None
    urgency: Ratio | None = None
    safety: Ratio | None = None
    affected_population: Annotated[int, Field(strict=True, ge=0)] | None = None
    workload_pressure: Ratio | None = None


class Risk(Contract):
    band: Band
    score: Ratio | None = None
    scoring_version: Version
    factors: dict[
        Literal[
            "time_consumed",
            "category_priority",
            "awaiting_work",
            "historical_breach_rate",
            "workload_pressure",
        ],
        Ratio,
    ] = Field(default_factory=dict)
    priority_signals: dict[Literal["severity", "urgency", "safety", "population"], Ratio] = Field(
        default_factory=dict
    )
    missing: tuple[str, ...] = ()
    priority_score: Ratio | None = None
    limitations: tuple[Literal["uncalibrated_heuristic", "completed_history_only"], ...] = (
        "uncalibrated_heuristic",
        "completed_history_only",
    )


class View(Contract):
    grievance_id: UUID
    reference: str
    lifecycle_status: Lifecycle
    last_event_id: UUID | None
    grievance_version: Positive
    policy: Policy | None
    adjustment_version: int
    observed: Deadline
    risk: Risk
    history: Statistics | None = None
    evaluated_at: AwareDatetime


class Alert(Contract):
    id: UUID
    grievance_id: UUID
    reference: str
    kind: AlertKind
    severity: Literal["info", "warning", "urgent"]
    policy_version: Version | None
    created_at: AwareDatetime
    review_state: Literal["open", "retired"]


class Proposal(Contract):
    id: UUID
    grievance_id: UUID
    version: Positive
    state: Literal["pending", "accepted", "rejected", "stale"]
    reason: Literal["actual_breach", "elevated_risk"]
    destination: Literal["department_supervisor_review"] = "department_supervisor_review"
    required_authority: Literal["department_update_and_sla_review_mandate"] = (
        "department_update_and_sla_review_mandate"
    )
    snapshot: View


class Verdict(Contract):
    version: Positive
    decision: Literal["accept", "reject"]
    reason: Literal["supervisor_review_needed", "already_addressed", "not_warranted"]


class Adjustment(Contract):
    policy_basis: Version
    reason: Literal["policy_correction", "authorized_extension"]


class MockAction(Contract):
    proposal_id: UUID
    grievance_id: UUID
    action: Literal["mock_supervisor_review", "no_action"]
    delivery: Literal["not_dispatched"] = "not_dispatched"


class Summary(Contract):
    items: tuple[View, ...]
    counts: dict[str, int]
    scope: Literal["authorized_page", "reviewed_roster"]
