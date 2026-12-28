"""Local catalog similarity. Fit IDF only on master labels, never on grievance history."""

import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache

from sqlalchemy import select

from app.models import Category, Department
from app.services.classification import ALIASES


def features(text):
    text = unicodedata.normalize("NFC", text).casefold()
    words = re.findall(r"[\w\u0900-\u097f]+", text)
    result = Counter()
    for word in words:
        if len(word) < 3:
            continue
        result["word:" + word] += 2
        padded = "^" + word + "$"
        result.update(padded[i : i + 3] for i in range(len(padded) - 2))
    return result


@lru_cache(maxsize=2)
def index(directory):
    # The cache holds only master features. Requests and citizen text are never cached.
    vectors = [features(label) for _, label in directory]
    df = Counter(term for vector in vectors for term in vector)
    weights = {term: 1 + math.log((len(vectors) + 1) / (count + 1)) for term, count in df.items()}
    weighted = [
        {term: (1 + math.log(n)) * weights[term] for term, n in vector.items()}
        for vector in vectors
    ]
    return weights, [
        (key, vec, math.hypot(*vec.values()))
        for (key, _), vec in zip(directory, weighted, strict=True)
    ]


def spelling_features(text, weights):
    """Add evidence for an unambiguous single-character error in a catalog word."""
    from difflib import get_close_matches

    query = features(text)
    vocabulary = [term[5:] for term in weights if term.startswith("word:")]
    corrections = []
    for term in query:
        if not term.startswith("word:") or term in weights:
            continue
        word = term[5:]
        if not 5 <= len(word) <= 32:
            continue
        matches = get_close_matches(word, vocabulary, n=2, cutoff=0.83)
        if len(matches) == 1:
            corrections.append(matches[0])
    for match in corrections:
        query.update(features(match))
    return query


def suggest(db, text):
    rows = db.execute(
        select(Category, Department)
        .join(Department, Category.responsible_department_id == Department.id)
        .order_by(Category.external_id)
        .limit(501)
    ).all()
    choices = {
        c.id: (c, d)
        for c, d in rows
        if c.source_payload.get("category_id") == c.external_id
        and c.source_payload.get("responsible_department_id") == d.external_id
    }
    unavailable = {"state": "abstained", "model": "catalog-tfidf-v1"}
    if not choices or len(rows) > 500 or len(text) > 4000:
        return unavailable
    directory = tuple(
        (
            key,
            " ".join(
                (c.name, c.source_payload.get("subcategory", ""), *ALIASES.get(c.external_id, ()))
            ),
        )
        for key, (c, _) in choices.items()
    )
    scores = sorted(concept_scores(directory, text), reverse=True)
    if not scores or scores[0][0] < 0.30 or len(scores) > 1 and scores[0][0] - scores[1][0] < 0.08:
        return unavailable
    score, key = scores[0]
    c, d = choices[key]
    return {
        "state": "proposed",
        "model": "catalog-tfidf-v1",
        "category_id": c.id,
        "department_id": d.id,
        "category": c.source_payload["subcategory"],
        "department": d.name,
        "similarity": round(score, 4),
        "requires_review": True,
    }


def concept_scores(directory, text):
    """Project a statement onto fixed directory concepts with TF-IDF cosine."""
    weights, candidates = index(directory)
    query = {t: (1 + math.log(n)) * weights[t] for t, n in spelling_features(text, weights).items() if t in weights}
    norm = math.hypot(*query.values())
    if not norm:
        return ()
    return tuple(
        (
            (sum(v * query.get(t, 0) for t, v in vec.items()) / (norm * length), key)
            for key, vec, length in candidates
            if length
        )
    )
