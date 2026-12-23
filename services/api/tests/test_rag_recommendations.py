"""Recommendations remain advisory and avoid unsupported resolution claims."""

from uuid import uuid4

from app.rag.contracts import ApprovedMetadata, RetrievalResult, RetrievedEvidence, SourceProvenance
from app.rag.recommendations import recommend


def test_missing_resolution_yields_insufficient_evidence():
    evidence = RetrievedEvidence(
        historical_id=uuid4(),
        metadata=ApprovedMetadata(category_id=uuid4(), department_id=uuid4()),
        provenance=SourceProvenance(
            dataset="fictional_fixture",
            dataset_version="fixture-batch",
            document_revision=uuid4(),
            policy_version="fixture-policy",
        ),
        index_version="fixture-index",
    )
    retrieval = RetrievalResult(status="ok", evidence=(evidence,))
    for verify in (None, lambda *_: False, lambda *_: 1):
        result = recommend(None, retrieval, verify)
        assert result.status == "insufficient_evidence"
        assert not result.supporting_ids and result.suggestion is None
    result = recommend(None, retrieval, lambda *_: True)
    assert result.status == "advisory" and result.supporting_ids == (evidence.historical_id,)
    assert result.suggestion == "review_validated_precedents"
    assert result.human_review_required is True


def test_unavailable_and_empty_results():
    assert (
        recommend(None, RetrievalResult(status="no_evidence"), None).status
        == "insufficient_evidence"
    )
    result = recommend(None, RetrievalResult(status="unavailable", error="not_ready"), None)
    assert result.status == "unavailable" and result.error == "not_ready"
