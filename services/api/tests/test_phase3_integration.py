"""Fictional end-to-end scenarios; never use authentic records."""

import logging
import socket

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_draft_api import citizen

from app.models import AuditEvent, Category, Department, Grievance, GrievanceStatusEvent

BASE = "/api/v1/grievance-drafts"


@pytest.mark.parametrize(
    "language,text",
    [
        ("en", "Fictional topic needs attention"),
        ("hi", "Fictional topic काल्पनिक समस्या"),
        ("mr", "Fictional topic काल्पनिक अडचण"),
    ],
)
def test_full_citizen_flow_with_restricted_candidate(auth_context, language, text, monkeypatch):
    client, engine = auth_context
    owner = citizen(client, "owner")
    other = citizen(client, "other")
    with Session(engine) as db:
        department = Department(
            external_id="fixture-department", name="Fictional", source_payload={}
        )
        db.add(department)
        db.flush()
        db.add(
            Category(
                external_id="fixture-category",
                name="Fictional topic",
                responsible_department_id=department.id,
                is_sensitive=True,
                is_identity_hiding=True,
                source_payload={},
            )
        )
        db.commit()
    emitted = []

    class Collector(logging.Handler):
        def emit(self, record):
            emitted.append(self.format(record))

    handler = Collector()
    logger = logging.getLogger("app")
    logger.addHandler(handler)
    monkeypatch.setattr(
        socket.socket, "connect", lambda *args: pytest.fail("Unexpected network call")
    )
    try:
        created = client.post(
            BASE, headers=owner, json={"complaint_text": text, "language": language}
        )
        assert created.status_code == 201
        draft = created.json()
        analysis = client.post(
            f"{BASE}/{draft['id']}/analyze", headers=owner, json={"expected_version": 1}
        )
        assert (
            analysis.status_code == 200
            and analysis.json()["classification"]["human_review_required"]
        )
        questions = client.get(f"{BASE}/{draft['id']}/clarifications", headers=owner).json()
        question = questions[0]
        answer = client.post(
            f"{BASE}/{draft['id']}/clarifications/{question['id']}/answer",
            headers=owner,
            json={"expected_version": 2, "unknown": True},
        )
        assert answer.status_code == 200 and answer.json()["version"] == 3
        preview = client.get(f"{BASE}/{draft['id']}/preview", headers=owner)
        assert preview.status_code == 200 and preview.json()["draft"]["complaint_text"] == text
        payload = {
            "expected_version": 3,
            "confirmed": True,
            "preview_token": preview.json()["preview_token"],
        }
        result = client.post(f"{BASE}/{draft['id']}/confirm", headers=owner, json=payload)
        assert result.status_code == 200 and result.json()["status"] == "awaiting_human_review"
        grievance = result.json()
        assert grievance["complaint_text"] == text and result.headers["cache-control"] == "no-store"
        assert client.get(f"/api/v1/grievances/{grievance['id']}", headers=other).status_code == 404
        history = client.get(f"/api/v1/grievances/{grievance['id']}/history", headers=owner)
        assert (
            len(history.json()) == 1 and history.json()[0]["new_status"] == "awaiting_human_review"
        )
        with Session(engine) as db:
            stored = db.get(Grievance, grievance["id"])
            assert stored.category_id is None and stored.department_id is None
            assert db.scalar(select(func.count()).select_from(GrievanceStatusEvent)) == 1
            audit = list(db.scalars(select(AuditEvent).where(AuditEvent.target_id == draft["id"])))
            assert len(audit) >= 4
            assert all(item.correlation_id and text not in item.reason for item in audit)
    finally:
        logger.removeHandler(handler)
    assert text not in "\n".join(emitted)
