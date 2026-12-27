"""Explicit owner-only pytest lane for the staged fictional evaluation corpus."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from services.api.benchmarks.retrieval_evaluation import Observation, evaluate
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from test_auth_api import auth_context as auth_context
from test_authorization import make_user
from test_dataset_semantics import encode, fictional_row

from app.api.v1.auth import auth_settings
from app.core.tokens import create_access_token
from app.models import (
    ActorAuthorizationVersion,
    Grievance,
    GrievanceDraft,
    HistoricalGrievance,
    ReleaseDomain,
)
from app.rag.contracts import (
    ApprovedMetadata,
    IndexSpec,
    MetadataFilter,
    SourceProvenance,
    VectorQuery,
)
from app.rag.embeddings import MODEL
from app.rag.finalization import Decision, finalize
from app.rag.generation_authority import record_generation
from app.rag.indexer import rebuild
from app.rag.integrated import ApprovedQueryProjection, IntegratedRecommendations
from app.rag.preparation import RevisionedProjection
from app.rag.preprocessing import (
    ApprovalAuthority,
    ApprovalSnapshot,
    ApprovedField,
    DocumentApproval,
    content_digest,
    render_fields,
)
from app.rag.release_authority import publish_projection
from app.rag.reviewer import ReviewIntent, ReviewService, set_mandate
from app.rag.vector_store import LocalVectorStore
from app.services import dataset_importer, dataset_semantics
from app.services.dataset_semantics import CATEGORIES, DEPARTMENTS, HISTORY


def evaluation_labels(path):
    """Keep the frozen corpus and add explicit policy counterfactuals for the lab."""
    gold = json.loads(path.read_text(encoding="utf-8-sig"))
    queries = list(gold["queries"])
    if not {"W1", "W2", "W3"} <= {d[0] for d in gold["docs"]}:
        raise ValueError("Expected staged fictional corpus")
    # Marathi paraphrase for the Marathi passage, followed by two controlled state changes.
    queries.append(
        [
            "fixture-mr",
            "water",
            "supply",
            "\u0928\u0933\u093e\u0924\u0942\u0928 \u092a\u093e\u0923\u0940 \u092f\u0947\u0924 \u0928\u093e\u0939\u0940.",
            ["W1", "W2"],
        ]
    )
    queries.append(["fixture-withdrawn", *next(q[1:] for q in queries if q[0] == "q3")])
    queries.append(["fixture-stale", *next(q[1:] for q in queries if q[0] == "q1")])
    return gold | {
        "queries": queries,
        "policy": {
            "fixture-withdrawn": {"W3": "withdrawn"},
            "fixture-stale": {d[0]: "stale_generation" for d in gold["docs"]},
        },
    }


def test_offline_observations(request, auth_context, tmp_path, monkeypatch):
    plugin = request.config.pluginmanager.getplugin("services.api.benchmarks.offline_e5")
    if plugin is None:
        pytest.fail("Explicit approved offline E5 plugin required")
    encoder = plugin.encoder(request.config)
    labels = evaluation_labels(Path(request.config.getoption("--evaluation-labels")))
    observations = exercise_pipeline(labels, encoder, auth_context, tmp_path, monkeypatch)
    metrics = evaluate(labels, observations)
    print(metrics)
    assert not any(o.released for o in observations if o.query_id == "fixture-stale")
    with Path(request.config.getoption("--evaluation-output")).open("x", encoding="utf8") as f:
        for observation in observations:
            print(observation.model_dump_json(), file=f)
    assert metrics.scope_violations == metrics.restricted_leaks == 0


def exercise_pipeline(labels, encoder, auth_context, tmp_path, monkeypatch):
    docs = labels["docs"]
    depts = sorted({d[1] for d in docs})

    def category(d):
        return d[2] + ("-restricted" if "restricted" in d[4:] else "")

    cats = sorted({(d[1], category(d)) for d in docs})
    rows = {DEPARTMENTS: [], CATEGORIES: [], HISTORY: []}
    for dep in depts:
        rows[DEPARTMENTS].append(
            fictional_row(DEPARTMENTS) | {"department_id": dep, "department_name": dep}
        )
    for dep, cat in cats:
        rows[CATEGORIES].append(
            fictional_row(CATEGORIES)
            | {
                "category_id": cat,
                "category": cat,
                "responsible_department_id": dep,
                "responsible_department": dep,
                "identity_hiding": "False",
                "sensitive": str(cat.endswith("-restricted")),
            }
        )
    for d in docs:
        rows[HISTORY].append(
            fictional_row(HISTORY)
            | {
                "grievance_id": d[0],
                "department_id": d[1],
                "category_id": category(d),
                "category": category(d),
                "complaint_text": d[3],
                "identity_hiding": "False",
                "sensitive": str("restricted" in d[4:]),
            }
        )
    counts = {n: len(v) for n, v in rows.items()}
    for module in (dataset_importer, dataset_semantics):
        monkeypatch.setattr(module, "EXPECTED_COUNTS", counts)
    paths = {}
    for n, values in rows.items():
        paths[n] = tmp_path / (n + ".csv")
        paths[n].write_bytes(encode(n, values))
    sessions = sessionmaker(auth_context[1], expire_on_commit=False)
    config = auth_context[0].app.dependency_overrides[auth_settings]()
    checksum = hashlib.sha256(paths[HISTORY].read_bytes()).hexdigest()
    spec = IndexSpec(
        index_version="lab",
        model=MODEL,
        dataset="fictional_fixture",
        dataset_version=checksum,
        policy_version="fixture-v1",
    )

    def domain():
        with sessions() as db:
            return db.scalar(select(ReleaseDomain).where(ReleaseDomain.dataset == spec.dataset))

    with sessions() as db:
        report, _ = dataset_importer.OfficialDatasetImporter(db, paths).import_hackfusion(
            review_dataset=spec.dataset
        )
        assert report.outcome == "accepted"
        hist = {h.external_id: h for h in db.scalars(select(HistoricalGrievance))}
        reviewers = {}
        owner = make_user(db, ("citizen", None))
        for dep in depts:
            department = next(hist[d[0]].department_id for d in docs if d[1] == dep)
            people = [make_user(db, ("officer", department)) for _ in range(2)]
            for u in people:
                db.add(ActorAuthorizationVersion(actor_id=u.id, version=1))
            db.commit()
            reviewers[dep] = people
            for i, op in [(0, "approve"), (1, "attest"), (0, "revoke"), (1, "withdraw")]:
                with db.begin():
                    set_mandate(db, people[i].id, department, spec.dataset, op, granted=True)
    entries = {}
    for key, _dep, _cat, description, *flags in docs:
        if "restricted" in flags:
            continue
        row = hist[key]
        fields = [ApprovedField(code="sanitized_summary", value=description)]
        if "no_resolution" not in flags:
            fields.append(
                ApprovedField(code="verified_resolution", value="Fictional reviewed outcome")
            )
        entries[key] = DocumentApproval(
            historical_id=UUID(row.id),
            metadata=ApprovedMetadata(
                department_id=UUID(row.department_id), category_id=UUID(row.category_id)
            ),
            provenance=SourceProvenance(
                dataset=spec.dataset,
                dataset_version=checksum,
                policy_version=spec.policy_version,
                document_revision=uuid4(),
            ),
            fields=tuple(fields),
            status="approved",
            sanitized_digest=content_digest(render_fields(tuple(fields))),
        )
    snap = ApprovalSnapshot(
        dataset=spec.dataset,
        dataset_version=checksum,
        policy_version=spec.policy_version,
        complete=True,
        historical_ids=tuple(UUID(h.id) for h in hist.values()),
        approvals=tuple(entries.values()),
    )
    path = tmp_path / "fictional.json"
    path.write_text(snap.model_dump_json(), encoding="utf8")
    authority = ApprovalAuthority(path)
    service = ReviewService(sessions, config, spec, authority)

    def decide(key, dep, op, att=None):
        entry = entries[key]
        p = reviewers[dep][int(op in ("attest", "withdraw"))]
        return service.decide(
            create_access_token(p.id, config),
            ReviewIntent(
                operation=op,
                historical_id=entry.historical_id,
                expected_epoch=domain().epoch,
                source_checksum=checksum,
                digest=entry.sanitized_digest,
                document_revision=entry.provenance.document_revision,
                corroboration_digest=content_digest("Fictional corroboration " + key)
                if op == "attest"
                else None,
                attestation_id=att,
            ),
            uuid4(),
        )

    attestations = {}
    for key, dep, _, _, *flags in docs:
        if key in entries:
            decide(key, dep, "approve")
            if "no_resolution" not in flags:
                attestations[key] = decide(key, dep, "attest")
    store = LocalVectorStore(tmp_path)
    with sessions() as db:
        gen = rebuild(db, spec, authority, encoder, store, previous=None)
    with sessions.begin() as db:
        record_generation(
            db, store, authority, spec, gen, expected_epoch=domain().epoch, previous_id=None
        )
    for key, dep, _, _, *flags in docs:
        if "revoked" in flags:
            decide(key, dep, "revoke")
        elif "withdrawn" in flags:
            decide(key, dep, "withdraw", attestations[key])
    with sessions.begin() as db:
        d = db.get(ReleaseDomain, domain().id)
        assert d.dataset == "fictional_fixture" and d.status == "disabled"
        d.status = "enabled"
        d.epoch += 1
    reverse = {UUID(h.id): key for key, h in hist.items()}
    observations = []
    for qid, dep, cat, query, _ in labels["queries"]:
        if qid == "fixture-withdrawn":
            decide("W3", "water", "withdraw", attestations["W3"])
        elif qid == "fixture-stale":
            # A real new local pointer ahead of SQL must withhold the recommendation.
            with sessions() as db:
                rebuild(db, spec, authority, encoder, store, previous=gen)
        exemplar = next(
            hist[d[0]] for d in docs if d[1:3] == [dep, cat] and "restricted" not in d[4:]
        )
        with sessions.begin() as db:
            draft = GrievanceDraft(
                owner_id=owner.id,
                confirmed_by_id=owner.id,
                confirmed_at=datetime.now(UTC),
                state="confirmed",
                language="en",
                complaint_text=query,
            )
            db.add(draft)
            db.flush()
            gr = Grievance(
                reference=str(uuid4()),
                owner_id=owner.id,
                source_draft_id=draft.id,
                category_id=exemplar.category_id,
                department_id=exemplar.department_id,
                complaint_text=query,
                language="en",
                status="routed",
                sensitive_snapshot=False,
                identity_hiding_snapshot=False,
                human_review_required=False,
            )
            db.add(gr)
            db.flush()
        proj = ApprovedQueryProjection(
            grievance_id=UUID(gr.id),
            grievance_version=1,
            policy_version=spec.policy_version,
            status="approved",
            sanitized_text=query,
            sanitized_digest=content_digest(query),
        )
        with sessions.begin() as db:
            rev = publish_projection(db, spec.dataset, domain().epoch, proj)
        current = domain()
        bound = RevisionedProjection(
            **proj.model_dump(),
            domain_id=UUID(current.id),
            domain_epoch=current.epoch,
            revision=UUID(rev),
        )
        backend = IntegratedRecommendations(spec, encoder, store, authority, lambda _, p=bound: p)
        start = perf_counter()
        vq = VectorQuery(
            embedding=encoder.embed_query(query),
            filters=MetadataFilter(
                category_id=UUID(gr.category_id), department_id=UUID(gr.department_id)
            ),
            top_k=3,
        )
        hits = store.search_published(spec, vq).hits
        retrieval_ms = (perf_counter() - start) * 1000
        start = perf_counter()
        result = finalize(
            sessions,
            backend,
            Decision(uuid4(), UUID(reviewers[dep][0].id), UUID(gr.id), uuid4()),
            3,
        )
        observations.append(
            Observation(
                query_id=qid,
                ranked=[reverse[h.historical_id] for h in hits],
                released=[reverse[k] for k in result.supporting_ids],
                status=result.status,
                retrieval_ms=retrieval_ms,
                recommendation_ms=(perf_counter() - start) * 1000,
            )
        )
    return observations


def test_fixture_wiring(auth_context, tmp_path, monkeypatch):
    """Explicit smoke lane. Verify the flow without estimating model quality."""
    from app.rag.embeddings import E5Embedder

    labels = evaluation_labels(Path(r"D:\Samadhan-RAG-Lab\offline-input\labels.json"))
    encoder = E5Embedder(lambda texts: [(1.0,) + (0.0,) * 383 for _ in texts])
    rows = exercise_pipeline(labels, encoder, auth_context, tmp_path, monkeypatch)
    assert len(rows) == len(labels["queries"])
    assert rows[-1].query_id == "fixture-stale" and rows[-1].status == "unavailable"
    assert all(r.status in ("advisory", "insufficient_evidence") for r in rows[:-1])
    assert "W3" not in rows[-2].released
    assert all(not {"P1", "R1", "U1"}.intersection(r.released) for r in rows)
