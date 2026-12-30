"""Organizer snapshots. No file paths or actions are taken from complaint text."""

import csv
import re
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "data"
MASTER = "grievance_category_master"
INVALID = ("duplicate_id", "unknown_department", "unknown_field", "unsafe_closure")


def read_policy(version, invalid=None, root=ROOT):
    if (
        version not in ("V1", "V2", "V3", "V4")
        or invalid
        and (version != "V3" or invalid not in INVALID)
    ):
        raise ValueError("Unknown policy package")
    folder = root / ("official" if version == "V1" else "policies/" + version)
    n = int(version[1])

    def rows(name, key, count, columns):
        path = folder / (name + ".csv")
        if invalid and name == MASTER:
            path = folder.parent / "invalid_V3" / (invalid + ".csv")
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            if not reader.fieldnames or sorted(reader.fieldnames) != sorted(columns.split()):
                raise ValueError(f"{name} row 1: unexpected headers")
            seen = set()
            for line, r in enumerate(reader, 2):

                def check(ok, reason, line=line):
                    if not ok:
                        raise ValueError(f"{name} row {line}: {reason}")

                check(
                    None not in r
                    and all(
                        isinstance(v, str) and (k == "constraint" or v.strip())
                        for k, v in r.items()
                    ),
                    "missing or extra value",
                )
                identity = tuple(r[k] for k in key.split())
                check(identity not in seen, "duplicate " + key)
                seen.add(identity)
                for flag in (
                    "sensitive",
                    "identity_hiding",
                    "auto_resolution_allowed",
                    "require_review",
                    "is_real_contact",
                ):
                    if flag in r:
                        check(r[flag] in ("True", "False"), "invalid boolean " + flag)
                if "sla_days" in r:
                    check(
                        re.fullmatch("[0-9]{1,4}", r["sla_days"])
                        and 0 < int(r["sla_days"]) <= 3650,
                        "invalid SLA days",
                    )
                yield r, check
            if len(seen) != count:
                raise ValueError(f"{name}: expected {count} rows")

    departments = {}
    for r, check in rows(
        "department_directory",
        "department_id",
        20 if n == 1 else 28,
        "department_id department_name service_scope jurisdiction_type jurisdiction_mapping contact_email_demo contact_channel mock_webhook_id is_real_contact notes",
    ):
        check(
            r["is_real_contact"] == "False" and re.fullmatch("D[0-9]{3}", r["department_id"]),
            "invalid demo department",
        )
        departments[r["department_id"]] = r
    fields = {}
    if n >= 2:
        for r, check in rows("fields", "field_id", 2 * n, "field_id prompt type constraint"):
            kind, c = r["type"], r["constraint"]
            check(re.fullmatch("[a-z_]+", r["field_id"]), "invalid field id")
            if kind == "integer":
                check(
                    re.fullmatch(r"-?\d+\.\.-?\d+", c)
                    and int(c.split("..")[0]) <= int(c.split("..")[1]),
                    "invalid integer range",
                )
            elif kind == "enum":
                check(
                    all(c.split("|")) and len(set(c.split("|"))) == len(c.split("|")),
                    "invalid enum",
                )
            else:
                check(kind in ("boolean", "text") and not c, "invalid field definition")
            fields[r["field_id"]] = r
    categories = {}
    columns = "category_id category subcategory responsible_department_id responsible_department default_assignee sla_days sensitive identity_hiding default_priority auto_resolution_allowed policy_note"
    columns += " " + " ".join(["required_fields", "evidence_mode", "escalation_hours"][: n - 1])
    for r, check in rows(MASTER, "category_id", 20 + 10 * n, columns):
        check(re.fullmatch("C[0-9]{3}", r["category_id"]), "invalid category id")
        dep = r["responsible_department_id"]
        check(dep in departments, "unknown department")
        check(
            r["responsible_department"] == departments[dep]["department_name"],
            "department name mismatch",
        )
        check(r["default_priority"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL"), "invalid priority")
        check(
            r["auto_resolution_allowed"] == "False"
            or r["sensitive"] == r["identity_hiding"] == "False",
            "unsafe closure of protected category",
        )
        required = r.get("required_fields", "").split("|") if n >= 2 else []
        check(
            set(required) <= fields.keys() and len(set(required)) == len(required),
            "unknown or duplicate field",
        )
        if n >= 3:
            check(r["evidence_mode"] in ("before_after", "officer_note"), "invalid evidence mode")
        check(
            re.fullmatch(r"[1-9]\d{0,4}\|[1-9]\d{0,4}", r.get("escalation_hours", "24|12")),
            "invalid escalation hours",
        )
        categories[r["category_id"]] = r
    local = {}
    if n >= 2:
        for r, check in rows(
            "local_rules",
            "category_id taluka",
            4 * len(categories),
            "category_id taluka department_id sla_days require_review",
        ):
            check(r["department_id"] in departments, "unknown department")
            check(r["category_id"] in categories, "unknown category")
            local.setdefault(r["category_id"], {})[r["taluka"]] = r
    return dict(
        version=version, departments=departments, categories=categories, fields=fields, local=local
    )


def valid(field, value):
    kind, c = field["type"], field["constraint"]
    if kind == "integer":
        low, high = map(int, c.split(".."))
        return type(value) is int and low <= value <= high
    if kind == "boolean":
        return type(value) is bool
    if kind == "enum":
        return value in c.split("|")
    return isinstance(value, str) and bool(value.strip())


def evaluate(policy, code, taluka, submitted, answers):
    category = policy["categories"][code]
    local = policy["local"].get(code, {}).get(taluka, {})
    dep = local.get("department_id", category["responsible_department_id"])
    department = policy["departments"][dep]
    days = int(local.get("sla_days", category["sla_days"]))
    protected = "True" in (category["sensitive"], category["identity_hiding"])
    questions = [policy["fields"][k] for k in category.get("required_fields", "").split("|") if k]
    return dict(
        version=policy["version"],
        code=code,
        department=dep,
        name=department["department_name"],
        webhook=department["mock_webhook_id"],
        days=days,
        due=(submitted + timedelta(days=days)).isoformat(),
        duty=department["department_name"] + " - Duty Officer (Demo)"
        if local
        else category["default_assignee"],
        protected=protected,
        review=protected
        or category["auto_resolution_allowed"] == "False"
        or local.get("require_review") == "True",
        priority=category["default_priority"],
        evidence=category.get("evidence_mode", "original"),
        hours=list(map(int, category.get("escalation_hours", "24|12").split("|"))),
        missing=[f for f in questions if not valid(f, answers.get(f["field_id"]))],
    )
