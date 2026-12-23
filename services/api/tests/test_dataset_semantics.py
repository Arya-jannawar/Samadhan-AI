"""Entirely fictional CSVs for contract tests. No organizer records are used."""

import csv
import hashlib
import io
import json
import socket
from dataclasses import asdict

import pytest
from sqlalchemy import func, select
from test_dataset_importer import fictional as fictional

from app.models import (
    Category,
    HistoricalApprovalRevision,
    HistoricalGrievance,
    ImportRun,
    ReleaseDomain,
    ResolutionAttestation,
)
from app.services import dataset_importer as importer
from app.services.dataset_semantics import (
    CATEGORIES,
    DEPARTMENTS,
    HEADERS,
    HISTORY,
    VERSION,
    validate_sources,
)
from app.services.release_writers import set_category_privacy


def fictional_row(name):
    row = dict.fromkeys(HEADERS[name], "private-fictional")
    if name == DEPARTMENTS:
        row.update(
            department_id="D",
            department_name="Fictional",
            is_real_contact="False",
            contact_email_demo="fixture@example.invalid",
            contact_channel="Mock email + mock webhook",
            mock_webhook_id="fixture-hook",
        )
    elif name == CATEGORIES:
        row.update(
            category_id="C",
            responsible_department_id="D",
            responsible_department="Fictional",
            sla_days="47",
            sensitive="False",
            identity_hiding="True",
            auto_resolution_allowed="False",
            default_priority="HIGH",
        )
    else:
        row.update(
            grievance_id="H",
            category_id="C",
            department_id="D",
            sla_days="73",
            sensitive="False",
            identity_hiding="True",
            submission_date="2024-02-29",
            resolution_date="",
            status="In Progress",
            resolution_text="",
            priority="LOW",
            resolution_actor="NOT_RESOLVED",
            ai_auto_closed="False",
            data_origin="SYNTHETIC_DEMO",
        )
    return row


def encode(name, rows, headers=None):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(HEADERS[name] if headers is None else headers)
    for row in rows:
        writer.writerow(row.values())
    return stream.getvalue().encode("utf-8-sig")


def sources(name=HISTORY, **changes):
    rows = {n: fictional_row(n) for n in HEADERS}
    rows[name].update(changes)
    return {n: encode(n, [r]) for n, r in rows.items()}


def check(inputs, code):
    report = validate_sources(inputs)
    assert report.outcome == "blocked"
    assert code in {f.code for f in report.findings if f.severity == "blocking"}
    assert report == validate_sources(dict(reversed(inputs.items())))


def test_valid_general_contract_and_fixed_batch_counts():
    # Independent 12A header fingerprints exclude the UTF-8 BOM and line ending.
    # This catches accidental contract drift even though fixtures use HEADERS.
    assert {
        n: hashlib.sha256(",".join(fields).encode()).hexdigest()
        for n, fields in HEADERS.items()
    } == {
        DEPARTMENTS: "a3322cdae29beb46b4518ae36f65ab7f3016a983afa0a3cc1aac9bbd3878a2db",
        CATEGORIES: "1560bdfafc0dc1ee826af12272fdbbbd6e269fef8c104dbd3f77bdf4a9d36b31",
        HISTORY: "e63343b23028acbcf01b7c6cfae982e8f807922cca146409e332c31b24e29881",
    }
    inputs = sources()
    report = validate_sources(inputs)
    assert report.source_contract == VERSION and report.outcome == "accepted"
    assert report.counts == dict.fromkeys(HEADERS, 1)
    assert {f.code for f in validate_sources(inputs, fixed_batch=True).findings} == {"record_count"}
    assert (
        validate_sources({n: b.decode("utf-8-sig").encode() for n, b in inputs.items()}) == report
    )


@pytest.mark.parametrize(
    ("name", "field", "value", "code"),
    [
        (DEPARTMENTS, "is_real_contact", "True", "unsafe_demo_routing"),
        (DEPARTMENTS, "is_real_contact", "unknown", "invalid_boolean"),
        (DEPARTMENTS, "contact_email_demo", "someone@fictional.test", "unsafe_demo_routing"),
        (DEPARTMENTS, "contact_channel", "live", "unsafe_demo_routing"),
        (DEPARTMENTS, "mock_webhook_id", "https://fixture.invalid", "unsafe_demo_routing"),
        (CATEGORIES, "responsible_department_id", "absent", "department_reference"),
        (CATEGORIES, "identity_hiding", "unknown", "invalid_boolean"),
        (CATEGORIES, "default_priority", "undefined", "unsupported_priority"),
        (HISTORY, "sensitive", "True", "privacy_conflict"),
        (HISTORY, "identity_hiding", "False", "privacy_conflict"),
        (HISTORY, "category_id", "absent", "category_reference"),
        (HISTORY, "department_id", "absent", "department_reference"),
        (HISTORY, "submission_date", "2023-02-29", "invalid_submission_date"),
        (HISTORY, "submission_date", "20240229", "invalid_submission_date"),
        (HISTORY, "resolution_date", "2024-13-01", "invalid_resolution_date"),
        (HISTORY, "resolution_date", "2024-02-28", "reversed_chronology"),
        (HISTORY, "sla_days", "-1", "invalid_sla_days"),
        (HISTORY, "sla_days", "0", "invalid_sla_days"),
        (HISTORY, "priority", "urgent", "unsupported_priority"),
        (HISTORY, "status", "finished", "unsupported_status"),
        (HISTORY, "resolution_actor", "unknown", "unsupported_actor"),
        (HISTORY, "status", "Closed", "missing_outcome"),
        (HISTORY, "ai_auto_closed", "True", "contradictory_outcome"),
        (HISTORY, "resolution_text", "private-fictional", "contradictory_outcome"),
        (HISTORY, "data_origin", "unknown", "invalid_origin"),
        (HISTORY, "grievance_id", "x" * 129, "invalid_id"),
        (HISTORY, "complaint_text", "", "required_value"),
    ],
)
def test_blocking_values(name, field, value, code):
    check(sources(name, **{field: value}), code)


@pytest.mark.parametrize(
    "shape", ["missing_header", "duplicate_header", "unexpected_header", "header_order"]
)
def test_exact_headers(shape):
    cols = list(HEADERS[HISTORY])
    if shape == "missing_header":
        cols.pop()
    elif shape == "duplicate_header":
        cols.append(cols[0])
    elif shape == "unexpected_header":
        cols.append("fictional_extra")
    else:
        cols.reverse()
    check(sources() | {HISTORY: encode(HISTORY, [], cols)}, shape)


@pytest.mark.parametrize(
    ("tail", "code"),
    [(b"x,y\n", "row_width"), (b'"unfinished', "invalid_csv"), (b"\xff", "invalid_encoding")],
)
def test_invalid_structure(tail, code):
    inputs = sources()
    inputs[HISTORY] += tail
    check(inputs, code)


@pytest.mark.parametrize("name", HEADERS)
def test_duplicate_ids(name):
    check(sources() | {name: encode(name, [fictional_row(name)] * 2)}, "duplicate_id")


@pytest.mark.parametrize(
    "sensitive,hidden", [("True", "False"), ("False", "True"), ("True", "True"), ("False", "False")]
)
def test_independent_source_privacy(sensitive, hidden):
    inputs = sources()
    for name in (CATEGORIES, HISTORY):
        inputs[name] = encode(
            name, [fictional_row(name) | {"sensitive": sensitive, "identity_hiding": hidden}]
        )
    assert validate_sources(inputs).outcome == "accepted"


def test_review_only_and_safe_report(monkeypatch):
    def no_network(*args):
        pytest.fail("Network use during source validation")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    report = validate_sources(
        sources(
            status="Resolved",
            resolution_date="2024-02-29",
            resolution_text="private-fictional",
            resolution_actor="AI_SYSTEM_DEMO",
            ai_auto_closed="True",
        )
    )
    assert report.outcome == "review_required"
    assert [(f.code, f.occurrences) for f in report.findings] == [
        ("ambiguous_automation", 1),
        ("restricted_automation", 1),
    ]
    output = json.dumps(asdict(report))
    for fragment in ("private-fictional", "fixture-hook", "@", "2024-02-29"):
        assert fragment not in output


def test_strict_import_atomic_snapshot_and_reimport(fictional, monkeypatch):
    from app.services import dataset_semantics

    db, paths, _, _ = fictional
    # Use the same small batch sizing as the existing disposable importer fixture.
    monkeypatch.setattr(dataset_semantics, "EXPECTED_COUNTS", importer.EXPECTED_COUNTS)
    originals = {}
    for name, path in paths.items():
        row = fictional_row(name)
        second = row | {HEADERS[name][0]: row[HEADERS[name][0]] + "2"}
        if name == HISTORY:
            second.update(
                status="Resolved",
                resolution_date="2024-03-01",
                resolution_text="fictional outcome",
                ai_auto_closed="True",
                resolution_actor="AI_SYSTEM_DEMO",
            )
        originals[name] = encode(name, [row, second])
        path.write_bytes(originals[name])
    batch = importer.OfficialDatasetImporter(db, paths)
    paths[HISTORY].write_bytes(originals[HISTORY] + b"bad row")
    report, results = batch.import_hackfusion()
    assert report.outcome == "blocked" and results == []
    assert not db.in_transaction()
    for model in (ImportRun, Category, HistoricalGrievance):
        assert db.scalar(select(func.count()).select_from(model)) == 0
    assert list(db.scalars(select(ReleaseDomain.epoch))) == [1, 1]
    db.rollback()
    paths[HISTORY].write_bytes(originals[HISTORY])

    def change_file_after_validation(raw, **kwargs):
        report = validate_sources(raw, **kwargs)
        paths[HISTORY].write_bytes(b"replaced fictional file")
        return report

    with monkeypatch.context() as scoped:
        scoped.setattr(importer, "validate_sources", change_file_after_validation)
        report, results = batch.import_hackfusion()
    assert (
        report.outcome == "review_required"
        and len(results) == 3
        and all(r.imported for r in results)
    )
    stored = db.scalar(select(HistoricalGrievance).where(HistoricalGrievance.external_id == "H2"))
    assert (
        stored.source_payload["status"] == "Resolved"
        and stored.source_payload["ai_auto_closed"] == "True"
    )
    assert (
        db.scalar(select(ImportRun.checksum).where(ImportRun.dataset_name == HISTORY))
        == hashlib.sha256(originals[HISTORY]).hexdigest()
    )
    key = db.scalar(select(Category.id).where(Category.external_id == "C"))
    db.rollback()
    paths[HISTORY].write_bytes(originals[HISTORY])
    assert all(not r.imported for r in batch.import_hackfusion()[1])
    with db.begin():
        set_category_privacy(db, key, sensitive=True, identity_hiding=True)
    report, results = batch.import_hackfusion()
    assert (
        report.outcome == "review_required"
        and len(results) == 3
        and all(not r.imported for r in results)
    )
    current = db.get(Category, key)
    assert current.is_sensitive and current.source_payload["sensitive"] == "False"
    assert list(db.scalars(select(ReleaseDomain.epoch))) == [3, 3]
    assert db.scalar(select(func.count()).select_from(ImportRun)) == 3
    for model in (HistoricalApprovalRevision, ResolutionAttestation):
        assert db.scalar(select(func.count()).select_from(model)) == 0
