"""Tests use fictional data only; no official dataset is present."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.core.logging import redact_fields
from app.core.policy import evaluate_privacy_policy
from app.db.base import Base
from app.main import app
from app.models import Department, Grievance, HistoricalGrievance
from app.services.dataset_importer import OfficialDatasetImporter


def test_health_endpoints() -> None:
    client = TestClient(app)
    assert client.get("/api/v1/health/live").json() == {"status": "ok"}
    assert client.get("/api/v1/health/ready").status_code == 200


def test_policy_fails_closed_and_redacts() -> None:
    assert not evaluate_privacy_policy(is_sensitive=None, is_identity_hiding=False).external_processing_allowed
    assert evaluate_privacy_policy(is_sensitive=False, is_identity_hiding=False).external_processing_allowed
    assert redact_fields({"complaint_text": "fictional secret", "status": "ok"})["complaint_text"] == "[REDACTED]"


def test_relationship_and_historical_live_separation() -> None:
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        dept = Department(external_id="D-FICTIONAL", name="Fictional", source_payload={})
        session.add(dept)
        session.add(Grievance(reference="LIVE-1", status="registered"))
        session.add(HistoricalGrievance(external_id="H-FICTIONAL", category_id="missing", department=dept, source_payload={}))
        with pytest.raises(IntegrityError):
            session.commit()


def test_missing_dataset_fails_without_writes(tmp_path: Path) -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        importer = OfficialDatasetImporter(session, {name: tmp_path / f"{name}.csv" for name in ("department_directory", "grievance_category_master", "mock_grievance_history")})
        with pytest.raises(DomainError, match="Required dataset is missing"):
            importer.import_all()
        assert session.query(Department).count() == 0
