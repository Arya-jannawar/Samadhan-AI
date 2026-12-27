import math
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


Score = Annotated[float, Field(ge=0, le=1)]
Version = Annotated[int, Field(strict=True, ge=1)]
Reason = Literal["similar_issue", "same_category", "same_locality", "same_taluka", "within_window"]


class Detection(Contract):
    top_k: Annotated[int, Field(strict=True, ge=1, le=20)] = 5


class RankingPolicy(Contract):
    window_days: Annotated[int, Field(strict=True, ge=1, le=90)] = 7
    candidate_limit: Annotated[int, Field(strict=True, ge=1, le=256)] = 100
    threshold: Score = 0.78
    semantic_floor: Score = 0.55
    semantic: Score = 0.45
    category: Score = 0.15
    locality: Score = 0.20
    taluka: Score = 0.10
    temporal: Score = 0.10

    @model_validator(mode="after")
    def weights(self):
        if not math.isclose(
            self.semantic + self.category + self.locality + self.taluka + self.temporal, 1
        ):
            raise ValueError("Weights must sum to one")
        return self


class Similarity(Contract):
    policy: RankingPolicy
    semantic: Score
    category: Score
    locality: Score | None
    taluka: Score | None
    temporal: Score
    score: Score
    reasons: tuple[Reason, ...]


class Candidate(Contract):
    pair_id: UUID
    other_grievance_id: UUID
    version: Version
    similarity: Similarity


class Ranking(Contract):
    status: Literal["candidates", "insufficient_information", "unavailable"]
    candidates: tuple[Candidate, ...] = ()


class Review(Contract):
    decision: Literal["accept", "reject"]
    reason: Literal["same_incident", "different_incident", "insufficient_support"]
    version: Version


class Withdrawal(Contract):
    reason: Literal["incorrect_link", "new_information"]
    version: Version


class Relationship(Contract):
    pair_id: UUID
    members: tuple[UUID, UUID]
    version: Version
    state: Literal["pending", "accepted", "rejected", "withdrawn"]


class Member(Contract):
    grievance_id: UUID
    version: Version


class GroupReview(Contract):
    members: Annotated[tuple[Member, ...], Field(min_length=3, max_length=8)]
    reason: Literal["same_incident"]

    @model_validator(mode="after")
    def distinct_members(self):
        if len({item.grievance_id for item in self.members}) != len(self.members):
            raise ValueError("Expected distinct group members")
        return self


class ReviewedGroup(Contract):
    group_id: UUID
    members: tuple[Member, ...]
    state: Literal["accepted", "withdrawn"] = "accepted"
    version: Version = 1
