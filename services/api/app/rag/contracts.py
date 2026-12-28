"""Internal boundaries for historical RAG. Validation does not confer authorization."""

from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    StringConstraints,
    field_validator,
    model_validator,
)

CONTRACT_VERSION = "1"
MAX_TOP_K = 50
MAX_TEXT_LENGTH = 4096
HistoricalGrievanceId = Annotated[UUID, Field(description="Opaque SQL historical row ID")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}$")]
ApprovedText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH)
]
Embedding = Annotated[tuple[FiniteFloat, ...], Field(min_length=1, max_length=8192)]
TopK = Annotated[int, Field(ge=1, le=MAX_TOP_K)]
Limitations = tuple[
    Literal["similarity_unverified", "resolution_data_unavailable", "human_review_required"], ...
]


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)


class ApprovedMetadata(Contract):
    category_id: UUID
    department_id: UUID


class SourceProvenance(Contract):
    dataset: Literal["official_historical", "fictional_fixture"]
    dataset_version: Identifier
    document_revision: UUID
    policy_version: Identifier


class ApprovedHistoricalDocument(Contract):
    historical_id: HistoricalGrievanceId
    metadata: ApprovedMetadata
    provenance: SourceProvenance
    approved_text: ApprovedText


class EmbeddingModel(Contract):
    model_id: Identifier
    model_revision: Identifier
    dimensions: Annotated[int, Field(ge=1, le=8192)]


class IndexSpec(Contract):
    index_version: Identifier
    contract_version: Literal["1"] = CONTRACT_VERSION
    model: EmbeddingModel
    dataset: Literal["official_historical", "fictional_fixture"]
    dataset_version: Identifier
    policy_version: Identifier


class EmbeddingProvider(Protocol):
    """Run locally on approved text. Preserve batch ordering and dimensions."""

    @property
    def model(self) -> EmbeddingModel: ...

    def embed(self, texts: tuple[ApprovedText, ...]) -> tuple[Embedding, ...]: ...


class IndexedDocument(Contract):
    historical_id: HistoricalGrievanceId
    metadata: ApprovedMetadata
    provenance: SourceProvenance
    embedding: Embedding


class MetadataFilter(Contract):
    department_id: UUID
    category_id: UUID | None = None


class RetrievalQuery(Contract):
    """Internal query created after server-side authorization and privacy checks."""

    grievance_id: UUID
    approved_query_text: ApprovedText
    filters: MetadataFilter
    top_k: TopK = 5


class VectorQuery(Contract):
    embedding: Embedding
    filters: MetadataFilter
    top_k: TopK


class VectorHit(Contract):
    historical_id: HistoricalGrievanceId
    metadata: ApprovedMetadata
    provenance: SourceProvenance
    similarity: Annotated[FiniteFloat, Field(ge=-1, le=1)]


ErrorCode = Literal[
    "invalid_input",
    "not_ready",
    "incompatible_index",
    "adapter_unavailable",
    "invalid_adapter_output",
]


class RAGError(Exception):
    """Only the stable code can cross the adapter boundary."""

    def __init__(self, code: ErrorCode) -> None:
        self.code: ErrorCode = code
        super().__init__(code)


class IndexHealth(Contract):
    status: Literal["ready", "not_ready", "unavailable"]
    spec: IndexSpec | None = None
    error: ErrorCode | None = None

    @model_validator(mode="after")
    def consistent(self):
        if self.status == "ready" and (self.spec is None or self.error is not None):
            raise ValueError("Ready index requires a spec and no error")
        if self.status != "ready" and self.error is None:
            raise ValueError("Non-ready index requires a safe error code")
        return self


class VectorIndexAdapter(Protocol):
    """Local index. Operations either succeed or raise a safe RAGError."""

    def create(self, spec: IndexSpec) -> None: ...

    def upsert(self, spec: IndexSpec, documents: tuple[IndexedDocument, ...]) -> None: ...

    def search(self, spec: IndexSpec, query: VectorQuery) -> tuple[VectorHit, ...]: ...

    def health(self) -> IndexHealth: ...


class RetrievedEvidence(Contract):
    """Construct only after current SQL policy, scope and provenance checks."""

    historical_id: HistoricalGrievanceId
    metadata: ApprovedMetadata
    provenance: SourceProvenance
    index_version: Identifier
    verification_source: Literal["authoritative_sql"] = "authoritative_sql"


class RetrievalResult(Contract):
    status: Literal["ok", "no_evidence", "unavailable"]
    evidence: Annotated[tuple[RetrievedEvidence, ...], Field(max_length=MAX_TOP_K)] = ()
    error: ErrorCode | None = None

    @model_validator(mode="after")
    def consistent(self):
        if bool(self.evidence) != (self.status == "ok"):
            raise ValueError("Evidence requires an ok result")
        if (self.error is not None) != (self.status == "unavailable"):
            raise ValueError("Only unavailable results carry an error code")
        if len({item.historical_id for item in self.evidence}) != len(self.evidence):
            raise ValueError("Duplicate evidence identifiers")
        return self


class RecommendationResult(Contract):
    status: Literal["advisory", "insufficient_evidence", "unavailable"]
    supporting_ids: tuple[HistoricalGrievanceId, ...] = ()
    suggestion: Literal["review_validated_precedents"] | None = None
    evidence_summary: Literal["validated_historical_records"] | None = None
    human_review_required: Literal[True] = True
    provenance: Literal["deterministic_local"] = "deterministic_local"
    limitations: Limitations = ("human_review_required",)
    error: ErrorCode | None = None

    @field_validator("human_review_required", mode="before")
    @classmethod
    def require_literal_true(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("Human review is required")
        return True

    @model_validator(mode="after")
    def consistent(self):
        if (self.error is not None) != (self.status == "unavailable"):
            raise ValueError("Only unavailable recommendations carry an error code")
        if (self.suggestion is not None) != (self.status == "advisory"):
            raise ValueError("Advisory results require an approved suggestion")
        if bool(self.supporting_ids) != (self.evidence_summary is not None):
            raise ValueError("Evidence summaries require supporting IDs")
        if (self.status == "advisory" and not self.supporting_ids) or (
            self.status == "unavailable" and self.supporting_ids
        ):
            raise ValueError("Recommendation status conflicts with supporting evidence")
        if (
            len(set(self.supporting_ids)) != len(self.supporting_ids)
            or len(self.supporting_ids) > MAX_TOP_K
        ):
            raise ValueError("Supporting IDs must be distinct and bounded")
        return self
