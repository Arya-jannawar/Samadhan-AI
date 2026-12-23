"""Fictional contract fixtures only."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.rag.contracts import (
    ApprovedMetadata,
    EmbeddingModel,
    IndexedDocument,
    IndexSpec,
    MetadataFilter,
    RAGError,
    RecommendationResult,
    RetrievalResult,
    RetrievedEvidence,
    SourceProvenance,
    VectorIndexAdapter,
    VectorQuery,
)
from app.rag.fictional_adapter import FictionalInMemoryIndex


@pytest.fixture
def spec():
    return IndexSpec(
        index_version="fictional-index-1",
        model=EmbeddingModel(model_id="fictional-vector", model_revision="1", dimensions=2),
        dataset="fictional_fixture",
        dataset_version="fictional-batch-1",
        policy_version="fictional-policy-1",
    )


def document(spec, department, category, embedding):
    return IndexedDocument(
        historical_id=uuid4(),
        metadata=ApprovedMetadata(department_id=department, category_id=category),
        provenance=SourceProvenance(
            dataset=spec.dataset,
            dataset_version=spec.dataset_version,
            document_revision=uuid4(),
            policy_version=spec.policy_version,
        ),
        embedding=embedding,
    )


def test_index_filters_orders_and_limits_fictional_hits(spec):
    index: VectorIndexAdapter = FictionalInMemoryIndex()
    department, category = uuid4(), uuid4()
    best = document(spec, department, category, (1.0, 0.0))
    second = document(spec, department, category, (0.0, 1.0))
    other_category = document(spec, department, uuid4(), (1.0, 0.0))
    other_department = document(spec, uuid4(), category, (1.0, 0.0))
    query = VectorQuery(
        embedding=(1.0, 0.0),
        filters=MetadataFilter(department_id=department, category_id=category),
        top_k=1,
    )
    with pytest.raises(RAGError, match="not_ready"):
        index.search(spec, query)
    assert index.health().status == "not_ready"
    index.create(spec)
    assert index.search(spec, query) == ()
    index.upsert(spec, (second, other_category, other_department, best))
    index.create(spec)
    assert index.health().spec == spec
    (hit,) = index.search(spec, query)
    assert hit.historical_id == best.historical_id
    assert hit.provenance == best.provenance
    assert "embedding" not in hit.model_dump()
    hits = index.search(
        spec, VectorQuery(embedding=query.embedding, filters=query.filters, top_k=5)
    )
    assert [item.historical_id for item in hits] == [best.historical_id, second.historical_id]


def test_incompatible_index_and_atomic_invalid_upsert(spec):
    index = FictionalInMemoryIndex()
    with pytest.raises(RAGError, match="invalid_input"):
        index.create(spec.model_copy(update={"dataset": "official_historical"}))
    index.create(spec)
    department, category = uuid4(), uuid4()
    good = document(spec, department, category, (1.0, 0.0))
    bad = document(spec, department, category, (0.0,))
    query = VectorQuery(
        embedding=(1.0, 0.0), filters=MetadataFilter(department_id=department), top_k=5
    )
    with pytest.raises(RAGError, match="incompatible_index"):
        index.search(spec.model_copy(update={"index_version": "other"}), query)
    with pytest.raises(RAGError, match="invalid_input"):
        index.upsert(spec, (good, bad))
    assert index.search(spec, query) == ()
    index.upsert(spec, (good,))
    index.upsert(spec, (good,))
    assert len(index.search(spec, query)) == 1


def test_contract_rejects_unapproved_fields_and_invalid_states():
    filters = MetadataFilter(department_id=uuid4())
    with pytest.raises(ValidationError):
        ApprovedMetadata(department_id=uuid4(), category_id=uuid4(), source_payload={})
    with pytest.raises(ValidationError):
        VectorQuery(embedding=(float("inf"),), filters=filters, top_k=1)
    with pytest.raises(ValidationError):
        VectorQuery(embedding=(1.0,), filters=filters, top_k=51)
    with pytest.raises(ValidationError):
        RetrievalResult(status="ok")
    with pytest.raises(ValidationError):
        RecommendationResult(status="advisory", suggestion="review_validated_precedents")
    with pytest.raises(ValidationError):
        RecommendationResult(status="insufficient_evidence", human_review_required=1)
    assert RecommendationResult(status="insufficient_evidence").human_review_required is True


def test_result_preserves_fictional_evidence_provenance(spec):
    row = document(spec, uuid4(), uuid4(), (1.0, 0.0))
    evidence = RetrievedEvidence(
        historical_id=row.historical_id,
        metadata=row.metadata,
        provenance=row.provenance,
        index_version=spec.index_version,
    )
    result = RetrievalResult(status="ok", evidence=(evidence,))
    assert result.evidence[0].verification_source == "authoritative_sql"
    assert result.evidence[0].provenance.dataset == "fictional_fixture"
    advisory = RecommendationResult(
        status="advisory",
        suggestion="review_validated_precedents",
        evidence_summary="validated_historical_records",
        supporting_ids=(evidence.historical_id,),
    )
    assert advisory.supporting_ids == (row.historical_id,)
    assert advisory.human_review_required is True
    with pytest.raises(ValidationError):
        RetrievalResult(status="ok", evidence=(evidence, evidence))
