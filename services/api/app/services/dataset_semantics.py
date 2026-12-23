"""Exact local prototype profile. Reports contain only fixed labels and aggregate counts."""

import csv
import io
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Literal

VERSION = "hackfusion-synthetic-v1"
DEPARTMENTS = "department_directory"
CATEGORIES = "grievance_category_master"
HISTORY = "mock_grievance_history"
HEADERS = {
    DEPARTMENTS: tuple(
        "department_id department_name service_scope jurisdiction_type jurisdiction_mapping contact_email_demo contact_channel mock_webhook_id is_real_contact notes".split()
    ),
    CATEGORIES: tuple(
        "category_id category subcategory responsible_department_id responsible_department default_assignee sla_days sensitive identity_hiding default_priority auto_resolution_allowed policy_note".split()
    ),
    HISTORY: tuple(
        "grievance_id complaint_text category_id category subcategory department_id broad_location_taluka broad_location_locality submission_date resolution_date status resolution_text citizen_feedback priority sla_days sensitive identity_hiding resolution_actor ai_auto_closed data_origin".split()
    ),
}
EXPECTED_COUNTS = {DEPARTMENTS: 20, CATEGORIES: 30, HISTORY: 800}
OPTIONAL = {"resolution_text", "resolution_date"}
PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
Severity = Literal["blocking", "review_required"]


@dataclass(frozen=True)
class Finding:
    dataset: str
    severity: Severity
    code: str
    occurrences: int


@dataclass(frozen=True)
class ValidationReport:
    source_contract: str
    counts: dict[str, int]
    outcome: Literal["accepted", "review_required", "blocked"]
    findings: tuple[Finding, ...]


def csv_stream(raw: bytes) -> io.StringIO:
    return io.StringIO(raw.decode("utf-8-sig"), newline="")


def _parse(raw, name, issue):
    reader = csv.reader(csv_stream(raw), strict=True)
    headers = next(reader, [])
    expected = HEADERS[name]
    if len(set(headers)) != len(headers):
        issue("duplicate_header")
    if set(expected) - set(headers):
        issue("missing_header")
    if set(headers) - set(expected):
        issue("unexpected_header")
    if set(headers) == set(expected) and tuple(headers) != expected:
        issue("header_order")
    rows = []
    count = 0
    seen = set()
    for values in reader:
        count += 1
        if len(values) != len(headers):
            issue("row_width")
            continue
        if tuple(headers) != expected:
            continue
        row = dict(zip(headers, values, strict=True))
        if any(not value.strip() for field, value in row.items() if field not in OPTIONAL):
            issue("required_value")
        key = values[0]
        if not key or key != key.strip() or len(key) > 128:
            issue("invalid_id")
        if key in seen:
            issue("duplicate_id")
        seen.add(key)
        rows.append(row)
    return rows, count


def _date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _history(row, issue):
    if row["data_origin"] != "SYNTHETIC_DEMO":
        issue("invalid_origin")
    status, actor = row["status"], row["resolution_actor"]
    if status not in {"Submitted", "In Progress", "Resolved", "Closed"}:
        issue("unsupported_status")
    if actor not in {"NOT_RESOLVED", "HUMAN_OFFICER", "AI_SYSTEM_DEMO"}:
        issue("unsupported_actor")
    submitted = _date(row["submission_date"])
    resolved = _date(row["resolution_date"])
    if submitted is None:
        issue("invalid_submission_date")
    if row["resolution_date"] and resolved is None:
        issue("invalid_resolution_date")
    if submitted and resolved and submitted > resolved:
        issue("reversed_chronology")
    if status in {"Resolved", "Closed"}:
        if not resolved or not row["resolution_text"].strip() or actor == "NOT_RESOLVED":
            issue("missing_outcome")
    elif status in {"Submitted", "In Progress"} and (
        row["resolution_date"]
        or row["resolution_text"]
        or actor != "NOT_RESOLVED"
        or row["ai_auto_closed"] == "True"
    ):
        issue("contradictory_outcome")
    if row["ai_auto_closed"] == "True":
        if "True" in (row["sensitive"], row["identity_hiding"]):
            issue("restricted_automation", "review_required")
        if status != "Closed" or actor != "AI_SYSTEM_DEMO":
            issue("ambiguous_automation", "review_required")
    elif actor == "AI_SYSTEM_DEMO":
        issue("ambiguous_automation", "review_required")


def validate_sources(
    sources: Mapping[str, bytes], *, fixed_batch: bool = False
) -> ValidationReport:
    """Validate immutable byte inputs without reading paths, calling providers or writing state."""
    findings = Counter()
    counts = {}
    parsed = {}

    def record(dataset, code, severity="blocking"):
        findings[dataset, severity, code] += 1

    if set(sources) - HEADERS.keys():
        record("batch", "unexpected_dataset")
    for name in HEADERS:
        rows, count = [], 0
        if name not in sources:
            record(name, "missing_dataset")
        else:
            try:
                rows, count = _parse(sources[name], name, lambda code, n=name: record(n, code))
            except UnicodeError:
                record(name, "invalid_encoding")
            except csv.Error:
                record(name, "invalid_csv")
        counts[name] = count
        parsed[name] = rows
        if fixed_batch and count != EXPECTED_COUNTS[name]:
            record(name, "record_count")
    depts = {r["department_id"]: r for r in parsed[DEPARTMENTS]}
    cats = {r["category_id"]: r for r in parsed[CATEGORIES]}
    for name, rows in parsed.items():

        def issue(code, severity="blocking", dataset=name):
            record(dataset, code, severity)

        for r in rows:
            for field in (
                "is_real_contact",
                "sensitive",
                "identity_hiding",
                "ai_auto_closed",
                "auto_resolution_allowed",
            ):
                if field in r and r[field] not in {"True", "False"}:
                    issue("invalid_boolean")
            if name == DEPARTMENTS:
                if len(r["department_name"]) > 255:
                    issue("name_length")
                if (
                    r["is_real_contact"] != "False"
                    or not re.fullmatch(
                        r"[A-Za-z0-9._+-]+@example\.invalid", r["contact_email_demo"]
                    )
                    or r["contact_channel"] != "Mock email + mock webhook"
                    or not re.fullmatch(r"[A-Za-z0-9_-]+", r["mock_webhook_id"])
                ):
                    issue("unsafe_demo_routing")
                continue
            if not re.fullmatch(r"0*[1-9][0-9]*", r["sla_days"]):
                issue("invalid_sla_days")
            if r.get("priority", r.get("default_priority")) not in PRIORITIES:
                issue("unsupported_priority")
            if name == CATEGORIES:
                if len(r["category"]) > 255:
                    issue("name_length")
                dept = depts.get(r["responsible_department_id"])
                if dept is None:
                    issue("department_reference")
                elif dept["department_name"] != r["responsible_department"]:
                    issue("department_label_drift", "review_required")
                continue
            if r["department_id"] not in depts:
                issue("department_reference")
            cat = cats.get(r["category_id"])
            if cat is None:
                issue("category_reference")
            else:
                if any(cat[f] != r[f] for f in ("sensitive", "identity_hiding")):
                    issue("privacy_conflict")
                if any(cat[f] != r[f] for f in ("category", "subcategory")):
                    issue("category_label_drift", "review_required")
            _history(r, issue)
    ordered = tuple(Finding(*key, n) for key, n in sorted(findings.items()))
    outcome = (
        "blocked"
        if any(f.severity == "blocking" for f in ordered)
        else ("review_required" if ordered else "accepted")
    )
    return ValidationReport(VERSION, counts, outcome, ordered)
