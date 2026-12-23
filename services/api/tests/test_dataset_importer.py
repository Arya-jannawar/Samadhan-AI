"""Fictional fixtures only; these are not official datasets."""

import csv
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.db.session import create_db_engine
from app.models import Category, Department, Grievance, HistoricalGrievance, ImportRun
from app.services import dataset_importer as importer


@pytest.fixture
def fictional(tmp_path, monkeypatch):
    monkeypatch.setattr(
        importer, "EXPECTED_COUNTS", {name: 2 for name in importer.DATASET_CONTRACT}
    )
    data = {
        "department_directory": [
            {"department_id": "D1", "department_name": "Fictional A"},
            {"department_id": "D2", "department_name": "Fictional B"},
        ],
        "grievance_category_master": [
            {
                "category_id": "C1",
                "category": "Fictional",
                "responsible_department_id": "D1",
                "sensitive": "false",
                "identity_hiding": "true",
            },
            {
                "category_id": "C2",
                "category": "Fictional",
                "responsible_department_id": "D2",
                "sensitive": "true",
                "identity_hiding": "false",
            },
        ],
        "mock_grievance_history": [
            {
                "grievance_id": "H1",
                "category_id": "C1",
                "department_id": "D2",
                "extra": "preserved",
            },
            {
                "grievance_id": "H2",
                "category_id": "C2",
                "department_id": "D2",
                "extra": "fictional",
            },
        ],
    }
    paths = {name: tmp_path / f"{name}.csv" for name in data}

    def write(name):
        with paths[name].open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(data[name][0]))
            writer.writeheader()
            writer.writerows(data[name])

    for name in data:
        write(name)
    url = f"sqlite:///{(tmp_path / 'fixture.sqlite').as_posix()}"
    env = os.environ.copy()
    env["SAMADHAN_DATABASE_URL"] = url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[3],
        env=env,
        check=True,
        capture_output=True,
    )
    engine = create_db_engine(url)
    with Session(engine) as session:
        yield session, paths, data, write
    engine.dispose()


def counts(session):
    return tuple(
        session.scalar(select(func.count()).select_from(model))
        for model in (Department, Category, HistoricalGrievance, ImportRun, Grievance)
    )


def test_success_idempotent_and_sources_preserved(fictional):
    from app.models import ReleaseDomain

    session, paths, data, _ = fictional
    hashes = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}
    result = importer.OfficialDatasetImporter(session, paths).import_all()
    assert all(item.imported and item.record_count == 2 for item in result)
    assert list(session.scalars(select(ReleaseDomain.epoch))) == [2, 2]
    assert counts(session) == (2, 2, 2, 3, 0)
    history = session.scalar(
        select(HistoricalGrievance).where(HistoricalGrievance.external_id == "H1")
    )
    assert history.source_payload == data["mock_grievance_history"][0]
    assert history.category.external_id == "C1" and history.department.external_id == "D2"
    assert {run.dataset_name: run.checksum for run in session.scalars(select(ImportRun))} == hashes
    session.rollback()
    assert not any(
        item.imported for item in importer.OfficialDatasetImporter(session, paths).import_all()
    )
    assert list(session.scalars(select(ReleaseDomain.epoch))) == [2, 2]
    assert counts(session) == (2, 2, 2, 3, 0)
    assert {
        name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()
    } == hashes


@pytest.mark.parametrize(
    "name,field,value,code",
    [
        ("department_directory", "department_id", "", "dataset_value_invalid"),
        ("department_directory", "department_id", "D1", "dataset_ids_invalid"),
        ("grievance_category_master", "category_id", "C1", "dataset_ids_invalid"),
        ("mock_grievance_history", "grievance_id", "H1", "dataset_ids_invalid"),
        ("grievance_category_master", "sensitive", "maybe", "dataset_value_invalid"),
        (
            "grievance_category_master",
            "responsible_department_id",
            "missing",
            "dataset_foreign_key_invalid",
        ),
        ("mock_grievance_history", "category_id", "missing", "dataset_foreign_key_invalid"),
        ("mock_grievance_history", "department_id", "missing", "dataset_foreign_key_invalid"),
    ],
)
def test_invalid_fields_leave_database_empty(fictional, name, field, value, code):
    session, paths, data, write = fictional
    data[name][1][field] = value
    write(name)
    with pytest.raises(DomainError) as error:
        importer.OfficialDatasetImporter(session, paths).import_all()
    assert error.value.code == code
    assert counts(session) == (0, 0, 0, 0, 0)


@pytest.mark.parametrize("kind", ["missing", "header", "duplicate_header", "malformed", "count"])
def test_invalid_files_leave_database_empty(fictional, kind):
    session, paths, data, write = fictional
    path = paths["department_directory"]
    if kind == "missing":
        path.unlink()
    elif kind == "header":
        path.write_text("wrong,header\na,b\n", encoding="utf-8")
    elif kind == "duplicate_header":
        path.write_text("department_id,department_id,department_name\nD1,D1,A\n", encoding="utf-8")
    elif kind == "malformed":
        path.write_text("department_id,department_name\nD1,A,extra\nD2,B\n", encoding="utf-8")
    else:
        data["department_directory"].pop()
        write("department_directory")
    with pytest.raises(DomainError):
        importer.OfficialDatasetImporter(session, paths).import_all()
    assert counts(session) == (0, 0, 0, 0, 0)


def test_changed_checksum_rejected(fictional):
    session, paths, data, write = fictional
    importer.OfficialDatasetImporter(session, paths).import_all()
    data["department_directory"][0]["department_name"] = "Changed fictional"
    write("department_directory")
    with pytest.raises(DomainError, match="manual review"):
        importer.OfficialDatasetImporter(session, paths).import_all()
    assert counts(session) == (2, 2, 2, 3, 0)


def test_existing_id_conflict(fictional):
    session, paths, _, _ = fictional
    session.add(Department(external_id="D1", name="Existing", source_payload={}))
    session.commit()
    with pytest.raises(DomainError) as error:
        importer.OfficialDatasetImporter(session, paths).import_all()
    assert error.value.code == "dataset_ids_conflict"
    assert counts(session) == (1, 0, 0, 0, 0)


def test_database_failure_rolls_back_everything(fictional):
    session, paths, _, _ = fictional

    def fail_insert(*args, **kwargs):
        raise RuntimeError("fictional database failure")

    event.listen(HistoricalGrievance, "before_insert", fail_insert)
    try:
        with pytest.raises(RuntimeError):
            importer.OfficialDatasetImporter(session, paths).import_all()
    finally:
        event.remove(HistoricalGrievance, "before_insert", fail_insert)
    assert counts(session) == (0, 0, 0, 0, 0)


def test_query_transaction_is_rejected_without_ending_it(fictional):
    session, paths, _, _ = fictional
    session.scalar(select(func.count()).select_from(Grievance))
    with pytest.raises(DomainError) as error:
        importer.OfficialDatasetImporter(session, paths).import_all()
    assert error.value.code == "dataset_transaction_active"
    assert session.in_transaction()
    assert counts(session) == (0, 0, 0, 0, 0)


def test_explicit_transaction_preserves_caller_work(fictional):
    session, paths, _, _ = fictional
    with session.begin():
        session.add(Grievance(reference="CALLER-WORK", status="registered"))
        with pytest.raises(DomainError) as error:
            importer.OfficialDatasetImporter(session, paths).import_all()
        assert error.value.code == "dataset_transaction_active"
        assert session.in_transaction()
    assert counts(session) == (0, 0, 0, 0, 1)


@pytest.mark.parametrize(
    "mutation", ["missing", "payload", "metadata_count", "metadata_status", "relationship"]
)
def test_rerun_detects_missing_or_inconsistent_import(fictional, mutation):
    session, paths, _, _ = fictional
    importer.OfficialDatasetImporter(session, paths).import_all()
    record = session.scalar(
        select(HistoricalGrievance).where(HistoricalGrievance.external_id == "H1")
    )
    if mutation == "missing":
        session.delete(record)
    elif mutation == "payload":
        record.source_payload = {"fictional": "changed"}
    elif mutation == "relationship":
        record.department = session.scalar(select(Department).where(Department.external_id == "D1"))
    else:
        run = session.scalar(
            select(ImportRun).where(ImportRun.dataset_name == "department_directory")
        )
        if mutation == "metadata_count":
            run.record_count = 999
        else:
            run.status = "failed"
    session.commit()
    with pytest.raises(DomainError) as error:
        importer.OfficialDatasetImporter(session, paths).import_all()
    assert error.value.code == "dataset_integrity_mismatch"
    assert session.scalar(select(func.count()).select_from(ImportRun)) == 3
