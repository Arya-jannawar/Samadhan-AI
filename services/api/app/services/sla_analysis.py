"""Pure deadline arithmetic, approved fictional cohort summaries and a replaceable risk baseline."""

import math
from datetime import UTC, datetime
from statistics import median
from typing import Literal, Protocol
from uuid import UUID

from pydantic import AwareDatetime, StrictBool, model_validator

from app.schemas.sla import Contract, Deadline, Policy, Ratio, Risk, Signals, Statistics, Version


def utc(value: datetime):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("An aware timestamp is required")
    return value.astimezone(UTC)


def deadline(start, original, due, now, resolved=None):
    start, original, due, now = map(utc, (start, original, due, now))
    end = utc(resolved) if resolved is not None else now
    if not start <= end <= now or min(due, original) <= start:
        return Deadline()
    elapsed = (end - start).total_seconds()
    left = (due - end).total_seconds()
    ratio = elapsed / (due - start).total_seconds()
    if resolved is not None:
        state = "resolved_within_sla" if left >= 0 else "resolved_after_sla"
    elif left < 0:
        state = "breached"
    elif ratio >= 0.8:
        state = "approaching_deadline"
    else:
        state = "on_track"
    return Deadline(
        state=state,
        registration=start,
        original_deadline=original,
        deadline=due,
        elapsed_seconds=elapsed,
        remaining_seconds=max(0, left),
        overdue_seconds=max(0, -left),
        resolution_seconds=elapsed if resolved is not None else None,
        consumption=ratio,
    )


class Observation(Contract):
    """Returned only by a trusted current review authority, never parsed from an HTTP request."""

    source: Literal["fictional_fixture"]
    record_id: UUID
    category_id: UUID
    department_id: UUID
    observed_at: AwareDatetime
    submitted: AwareDatetime
    deadline: AwareDatetime
    resolved: AwareDatetime | None = None
    resolution_actor: Literal["HUMAN_OFFICER", "AI_SYSTEM_DEMO"] | None = None
    approved_by: UUID | None = None
    attested_by: UUID | None = None
    restricted: StrictBool | None = None
    requires_review: StrictBool | None = None


class History(Protocol):
    def current(
        self, department: UUID, category: UUID, at: datetime
    ) -> tuple[Observation, ...]: ...


def summarize(
    rows,
    *,
    department: UUID,
    category: UUID | None,
    at: datetime,
    provenance: str,
    minimum: int = 5,
):
    at = utc(at)
    if minimum < 2 or len(rows) > 1000:
        raise ValueError("Invalid cohort bounds")
    seen = set()
    durations = []
    fresh = []
    breaches = 0
    censored = 0
    for observation in rows:
        row = Observation.model_validate(observation)
        if (
            row.department_id != department
            or (category and row.category_id != category)
            or row.restricted is not False
            or row.requires_review is not False
            or row.approved_by is None
            or row.observed_at > at
            or (at - row.observed_at).days >= 365
            or row.observed_at < row.submitted
            or row.deadline <= row.submitted
        ):
            continue
        if row.record_id in seen:
            raise ValueError("Ambiguous historical membership")
        seen.add(row.record_id)
        if row.resolved is None:
            censored += 1
            fresh.append(row.observed_at)
        elif (
            row.resolution_actor == "HUMAN_OFFICER"
            and row.attested_by
            and row.attested_by != row.approved_by
            and row.submitted <= row.resolved <= row.observed_at
        ):
            fresh.append(row.observed_at)
            durations.append((row.resolved - row.submitted).total_seconds())
            breaches += int(row.resolved > row.deadline)
    durations.sort()
    enough = len(durations) >= minimum
    return Statistics(
        scope="category" if category else "department",
        scope_id=category or department,
        source="fictional_fixture",
        provenance=provenance,
        as_of=at,
        latest_observation=max(fresh, default=None),
        completed=len(durations),
        censored=censored,
        duration_buckets=(
            sum(x <= 86400 for x in durations),
            sum(86400 < x <= 3 * 86400 for x in durations),
            sum(3 * 86400 < x <= 7 * 86400 for x in durations),
            sum(x > 7 * 86400 for x in durations),
        )
        if enough
        else None,
        median_seconds=median(durations) if enough else None,
        p90_seconds=durations[math.ceil(0.9 * len(durations)) - 1] if enough else None,
        breach_rate_completed=breaches / len(durations) if enough else None,
    )


class RiskPolicy(Contract):
    version: Version = "provisional-v1"
    moderate: Ratio = 0.45
    high: Ratio = 0.72

    @model_validator(mode="after")
    def ordered(self):
        if not self.moderate < self.high:
            raise ValueError("Invalid bands")
        return self


class RiskEngine(Protocol):
    def assess(
        self,
        observed: Deadline,
        policy: Policy | None,
        status: str,
        signals: Signals,
        history: Statistics | None,
    ) -> Risk: ...


class Baseline:
    def __init__(self, config: RiskPolicy | None = None):
        self.config = config or RiskPolicy()

    def assess(self, observed, policy, status, signals, history):
        if (
            observed.consumption is None
            or observed.resolution_seconds is not None
            or policy is None
        ):
            return Risk(
                band="unavailable",
                scoring_version=self.config.version,
                missing=("active_deadline",),
            )
        values = {
            "time_consumed": min(1.0, observed.consumption),
            "category_priority": {"LOW": 0.0, "MEDIUM": 0.33, "HIGH": 0.67, "CRITICAL": 1.0}[
                policy.priority
            ],
            "awaiting_work": float(
                status in {"registered", "routed", "reopened", "awaiting_human_review"}
            ),
            "historical_breach_rate": history.breach_rate_completed if history else None,
            "workload_pressure": signals.workload_pressure,
        }
        weights = {
            "time_consumed": 0.65,
            "category_priority": 0.15,
            "awaiting_work": 0.10,
            "historical_breach_rate": 0.05,
            "workload_pressure": 0.05,
        }
        total = sum(weights[k] for k, v in values.items() if v is not None)
        factors = {k: round(v * weights[k] / total, 6) for k, v in values.items() if v is not None}
        score = min(1.0, round(sum(factors.values()), 6))
        band = (
            "high"
            if score >= self.config.high
            else "moderate"
            if score >= self.config.moderate
            else "low"
        )
        extra = {k: getattr(signals, k) for k in ("severity", "urgency", "safety")}
        extra["population"] = (
            None
            if signals.affected_population is None
            else min(1.0, math.log1p(signals.affected_population) / math.log(1001))
        )
        available = [v for v in extra.values() if v is not None]
        priority = (score + sum(0.25 * v for v in available)) / (1 + 0.25 * len(available))
        if observed.state == "breached":
            priority = max(priority, 0.9)
        return Risk(
            band="unavailable" if observed.state == "breached" else band,
            score=None if observed.state == "breached" else score,
            scoring_version=self.config.version,
            factors=factors,
            priority_signals={k: v for k, v in extra.items() if v is not None},
            priority_score=round(priority, 6),
            missing=tuple(k for k, v in (values | extra).items() if v is None),
        )
