"""Integration tests for RAG retrieval wired into normal confirmed-grievance analysis."""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_registration import confirm, make_preview

from app.api.v1 import casework
from app.api.v1 import rag as rag_api
from app.models import AuditEvent, Category, Department, Grievance, Role, UserRole
from app.rag.contracts import RecommendationResult
from app.services.audit import AuditInput, append_audit


def _setup_case(client, engine, *, human_review_required: bool, suffix: str):
    client.app.include_router(casework.router, prefix="/api/v1")
    owner = citizen(client, f"rag-owner-{suffix}")
    staff = citizen(client, f"rag-staff-{suffix}")
    staff_id = client.get("/api/v1/auth/me", headers=staff).json()["id"]
    draft_id, token = make_preview(client, owner)
    gid = confirm(client, owner, draft_id, token).json()["id"]

    with Session(engine) as db, db.begin():
        dep = Department(name=f"Water Supply {suffix}", external_id=f"D-WATER-{suffix}")
        db.add(dep)
        db.flush()
        cat = Category(
            name=f"Water Leak {suffix}",
            external_id=f"C-WATER-{suffix}",
            responsible_department_id=dep.id,
            is_sensitive=False,
            is_identity_hiding=False,
        )
        db.add(cat)
        db.flush()
        g = db.get(Grievance, gid)
        g.category_id = cat.id
        g.department_id = dep.id
        g.sensitive_snapshot = False
        g.identity_hiding_snapshot = False
        g.human_review_required = human_review_required
        db.add(
            UserRole(
                user_id=staff_id,
                role_id=db.scalar(select(Role.id).where(Role.code == "department_admin")),
                scope_type="department",
                department_id=dep.id,
            )
        )
        dep_id = dep.id
    return owner, staff, dep_id, gid


def test_confirmed_grievance_analysis_rag_unavailable_and_withheld(auth_context, monkeypatch):
    client, engine = auth_context
    _, staff, dep_id, gid = _setup_case(client, engine, human_review_required=False, suffix="u1")

    # 1. No approved index ready -> explicit unavailable state, no invented precedent
    monkeypatch.setattr(rag_api, "recommendation_services", lambda: None)
    resp = client.get(f"/api/v1/casework/departments/{dep_id}/cases/{gid}", headers=staff)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["rag_evidence"]["status"] == "unavailable"
    assert body["rag_evidence"]["supporting_ids"] == []
    assert body["rag_evidence"]["human_review_required"] is True

    # 2. Case requiring human review -> RAG withheld by policy
    _, staff2, dep2, gid2 = _setup_case(client, engine, human_review_required=True, suffix="u2")
    resp2 = client.get(f"/api/v1/casework/departments/{dep2}/cases/{gid2}", headers=staff2)
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert body2["rag_evidence"]["status"] == "withheld"
    assert body2["rag_evidence"]["supporting_ids"] == []
    assert body2["rag_evidence"]["human_review_required"] is True


def test_confirmed_grievance_analysis_retrieves_authorized_evidence_and_audits(
    auth_context, monkeypatch
):
    client, engine = auth_context
    _, staff, dep_id, gid = _setup_case(client, engine, human_review_required=False, suffix="a1")

    hist_id = uuid4()
    called = []

    def fake_finalize(sessions, backend, request, top_k, *, require_authorization_audit=False):
        called.append((request.grievance, top_k, require_authorization_audit))
        with casework.cases.transaction(sessions, write=True) as db:
            append_audit(
                db,
                AuditInput(
                    "HUMAN",
                    str(request.actor),
                    "rag.recommendation",
                    "grievance",
                    str(request.grievance),
                    "advisory",
                    "verified_resolution_evidence",
                    str(request.correlation),
                ),
            )
        return RecommendationResult(
            status="advisory",
            supporting_ids=(hist_id,),
            suggestion="review_validated_precedents",
            evidence_summary="validated_historical_records",
            human_review_required=True,
        )

    monkeypatch.setattr(casework, "finalize", fake_finalize)
    monkeypatch.setattr(rag_api, "recommendation_services", lambda: object())
    client.raise_server_exceptions = True

    resp = client.get(f"/api/v1/casework/departments/{dep_id}/cases/{gid}", headers=staff)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert len(called) == 1
    assert called[0][0] == UUID(gid)
    assert called[0][2] is True

    ev = body["rag_evidence"]
    assert ev["status"] == "advisory"
    assert ev["supporting_ids"] == [str(hist_id)]
    assert ev["evidence_summary"] == "validated_historical_records"
    assert ev["human_review_required"] is True
    # No personal data leaked in rag_evidence
    assert "phone" not in ev and "email" not in ev and "owner_id" not in ev

    with Session(engine) as db:
        audit_row = db.scalar(
            select(AuditEvent).where(
                AuditEvent.target_id == gid,
                AuditEvent.action == "rag.recommendation",
            )
        )
        assert audit_row is not None
        assert audit_row.outcome == "advisory"
