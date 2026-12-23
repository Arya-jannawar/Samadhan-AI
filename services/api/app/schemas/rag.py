"""Citizen grievance recommendation request contract for authorized staff."""

from pydantic import BaseModel, ConfigDict

from app.rag.contracts import TopK


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    top_k: TopK = 5
