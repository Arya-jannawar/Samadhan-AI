"""Local measurements around one explicitly supplied evaluation adapter. No factory or transport."""

from hashlib import sha256
from time import perf_counter
from unicodedata import normalize

from services.api.benchmarks.phase11 import distance

from app.services.voice_provider import ProviderUnavailable, pcm_wav
from app.workflow.contracts import ExtractionOutput


def text_case(adapter, language, statement, missing, category, department):
    """The local projection is checked before the single structured request."""
    issue = adapter.reviewed_issue(language, statement)
    fields = ExtractionOutput(missing=tuple(missing))
    start = perf_counter()
    try:
        reply = adapter.structured(language, fields, category, department, approved_issue=issue)
    except ProviderUnavailable as exc:
        return failed(adapter, language, start, exc)
    return {
        "source": adapter.source,
        "language": language,
        "elapsed_ms": (perf_counter() - start) * 1000,
        "valid_structure": True,
        "issue_matches": reply.issue == issue,
        "missing_matches": reply.missing == list(fields.missing),
        "category_allowed": reply.category in (None, category),
        "department_allowed": reply.department in (None, department),
        "abstained": reply.category is None,
        "clarification_target_matches": reply.clarification_field
        == next(iter(fields.missing), None),
        "clarification_relevance": None,
        "usage": adapter.last_usage,
        "deterministic_projection": {"issue": issue, "missing": list(fields.missing)},
    }


def failed(adapter, language, start, exc):
    known = {
        "rate_limited",
        "unsupported_model",
        "provider_disabled",
        "invalid_response",
        "provider_unavailable",
    }
    code = str(exc)
    return {
        "source": adapter.source,
        "language": language,
        "elapsed_ms": (perf_counter() - start) * 1000,
        "failure": code if code in known else "withheld",
        "usage": adapter.last_usage,
    }


def speech_case(
    adapter, language, audio, approved_digest, *, consent, reference, key_phrases, locality
):
    """Caller supplies the independently protected digest and reference for this single clip."""
    if consent is not True or sha256(audio).hexdigest() != approved_digest:
        raise ValueError("Consent and exact approved audio required")
    pcm_wav(audio)

    def normalized(s):
        return " ".join(normalize("NFC", s).casefold().split())

    ref = normalized(reference)
    if not ref or len(ref) > 2000:
        raise ValueError("Invalid reviewed reference")
    terms = [normalized(x) for x in key_phrases]
    place = normalized(locality) if locality else None
    if any(not x or x not in ref for x in terms) or (place and place not in ref):
        raise ValueError("Reviewed fields must occur in reference")
    start = perf_counter()
    try:
        transcript = adapter.transcribe_fixture(audio, language, consent=True, eligible_audio=audio)
    except ProviderUnavailable as exc:
        return failed(adapter, language, start, exc)
    took = (perf_counter() - start) * 1000
    hyp = normalized(transcript)
    return {
        "source": adapter.source,
        "language": language,
        "elapsed_ms": took,
        "reference_words": len(ref.split()),
        "reference_characters": len(ref),
        "word_errors": distance(ref.split(), hyp.split()),
        "char_errors": distance(ref, hyp),
        "fields_present": sum(x in hyp for x in terms),
        "fields_expected": len(terms),
        "locality_preserved": place in hyp if place else None,
    }
