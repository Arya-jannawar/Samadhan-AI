from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PrivacyDecision:
    external_processing_allowed: bool
    human_review_required: bool
    reason: str
    autonomous_resolution_allowed: bool = False
    identity_disclosure_allowed: bool = False
    autonomous_rejection_allowed: bool = False
    automated_legal_liability_allowed: bool = False


def evaluate_privacy_policy(*, is_sensitive: bool | None, is_identity_hiding: bool | None) -> PrivacyDecision:
    """Fail closed before classification or a future provider call."""
    if type(is_sensitive) is not bool or type(is_identity_hiding) is not bool:
        return PrivacyDecision(False, True, "category_policy_unknown")
    if is_sensitive or is_identity_hiding:
        return PrivacyDecision(False, True, "restricted_category_policy")
    return PrivacyDecision(True, False, "category_policy_allows_minimised_processing")
