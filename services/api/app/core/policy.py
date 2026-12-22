from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PrivacyDecision:
    external_processing_allowed: bool
    human_review_required: bool
    reason: str


def evaluate_privacy_policy(*, is_sensitive: bool | None, is_identity_hiding: bool | None) -> PrivacyDecision:
    """Fail closed before classification or a future provider call."""
    if is_sensitive is None or is_identity_hiding is None:
        return PrivacyDecision(False, True, "category_policy_unknown")
    if is_sensitive or is_identity_hiding:
        return PrivacyDecision(False, True, "restricted_category_policy")
    return PrivacyDecision(True, False, "category_policy_allows_minimised_processing")
