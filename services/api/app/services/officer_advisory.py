"""Bounded local English inference. Training phrases are development material only."""

import math
import re
from collections import Counter

MODEL = "centroid-extractive+sentiment-mnb-en-v2"
# Authored examples for fitting a small multinomial Naive Bayes model.
TRAINING = {
    "negative": (
        "frustrated upset angry annoyed disappointed",
        "missing acknowledgement frustrating delay",
        "unhappy disappointed with repeated delays",
        "upset and frustrated by poor service",
    ),
    "positive": (
        "pleased happy grateful satisfied delighted",
        "helpful staff prompt response",
        "thankful for excellent quick assistance",
        "happy and pleased with good service",
    ),
    "neutral": (
        "request information regarding registration",
        "please provide an update on status",
        "report submitted for inspection",
        "request a copy of the document",
    ),
}
STOP = frozenset("an the on of in my a is and to i for with am by that it".split())


def tokens(text):
    return [w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP]


COUNTS = {label: Counter(tokens(" ".join(samples))) for label, samples in TRAINING.items()}
VOCAB = set().union(*COUNTS.values())


def infer(text, language):
    """Select the sentence closest to the document centroid and infer expressed tone."""
    if language != "en" or not text or len(text) > 4000 or not text.isascii():
        return {"state": "unsupported"}
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    vectors = [Counter(tokens(s)) for s in sentences]
    centroid = sum(vectors, Counter())
    if not centroid:
        return {"state": "unsupported"}
    # Cosine ranking. The centroid norm is constant across all candidate sentences.
    scores = [
        sum(n * centroid[w] for w, n in v.items())
        / max(1, math.sqrt(sum(n * n for n in v.values())))
        for v in vectors
    ]
    summary = sentences[scores.index(max(scores))]
    result = dict(state="advisory", model=MODEL, summary=summary, sentiment=None, confidence=None)
    seen = centroid.keys() & VOCAB
    # This bag-of-words model cannot interpret polarity scope, contrasts or hypotheticals.
    uncertain = re.search(
        r"\b(no|not|never|neither|nor|without|hardly|barely|scarcely|"
        r"but|however|although|yet|maybe|perhaps|if|unsure|uncertain)\b|n't\b|\?",
        text.lower(),
    )
    positive = seen & (COUNTS["positive"].keys() - COUNTS["negative"].keys() - COUNTS["neutral"].keys())
    negative = seen & (COUNTS["negative"].keys() - COUNTS["positive"].keys() - COUNTS["neutral"].keys())
    if len(seen) < 2 or uncertain or (positive and negative):
        return result
    log_scores = {}
    for label, counts in COUNTS.items():
        denominator = counts.total() + 0.5 * len(VOCAB)
        log_scores[label] = sum(
            min(centroid[w], 2) * math.log((counts[w] + 0.5) / denominator) for w in sorted(seen)
        )
    winner = max(log_scores, key=log_scores.get)
    posterior = 1 / sum(math.exp(v - log_scores[winner]) for v in log_scores.values())
    if posterior >= 0.70:
        result.update(sentiment=winner, confidence=round(posterior, 4))
    return result


def officer_advisory(row, category):
    if (
        not category
        or any(
            flag is not False
            for flag in (
                row.sensitive_snapshot,
                row.identity_hiding_snapshot,
                row.human_review_required,
                category.is_sensitive,
                category.is_identity_hiding,
            )
        )
        or category.responsible_department_id != row.department_id
    ):
        return {"state": "policy_withheld"}
    if category.external_id == "lab-tracking-receipt" or (category.external_id == "C028"
            and row.complaint_text.startswith("Correct the department routing for grievance ")):
        return {"state": "unsupported"}  # A system-authored template cannot express citizen tone.
    try:
        return infer(row.complaint_text, row.language)
    except (ValueError, ArithmeticError, RuntimeError):
        return {"state": "unavailable"}
