import itertools

import pytest

from app.core.policy import evaluate_privacy_policy


@pytest.mark.parametrize("sensitive,hidden", list(itertools.product([False, True, None], repeat=2)))
def test_policy_matrix(sensitive, hidden):
    result = evaluate_privacy_policy(is_sensitive=sensitive, is_identity_hiding=hidden)
    allowed = sensitive is False and hidden is False
    assert result.external_processing_allowed is allowed
    assert result.human_review_required is not allowed
    assert result.reason == (
        "category_policy_unknown"
        if None in (sensitive, hidden)
        else "category_policy_allows_minimised_processing"
        if allowed
        else "restricted_category_policy"
    )
