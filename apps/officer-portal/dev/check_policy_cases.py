"""Read the organizer examples in isolation without connecting to any database."""

import argparse
import csv
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from app.services.live_policy import evaluate, read_policy


def check(directory):
    for version in ("V2", "V3", "V4"):
        policy = read_policy(version)
        counts = Counter()
        with (directory / version / "policy_cases.csv").open(
            encoding="utf-8-sig", newline=""
        ) as stream:
            for line, row in enumerate(csv.DictReader(stream), 2):
                code, place = row["category_id"], row["taluka"]
                submitted = date.fromisoformat(row["submitted_on"])
                answers = json.loads(row["answers_json"])
                result = evaluate(policy, code, place, submitted, answers)
                master = policy["categories"][code]
                override = policy["local"].get(code, {}).get(place)
                days = int((override or master)["sla_days"])
                department = (
                    override["department_id"] if override else master["responsible_department_id"]
                )
                protected = any(master[k] == "True" for k in ("sensitive", "identity_hiding"))
                review = (
                    protected
                    or master["auto_resolution_allowed"] == "False"
                    or bool(override and override["require_review"] == "True")
                )
                expected = dict(
                    department=department,
                    due=(submitted + timedelta(days=days)).isoformat(),
                    protected=protected,
                    review=review,
                    evidence=master.get("evidence_mode", "original"),
                    hours=[int(x) for x in master.get("escalation_hours", "24|12").split("|")],
                )
                missing = set()
                for key in master["required_fields"].split("|"):
                    field = policy["fields"][key]
                    value = answers.get(key)
                    match field["type"]:
                        case "text":
                            ok = isinstance(value, str) and value.strip()
                        case "integer":
                            low, high = map(int, field["constraint"].split(".."))
                            ok = type(value) is int and value in range(low, high + 1)
                        case "boolean":
                            ok = value is True or value is False
                        case "enum":
                            ok = value in field["constraint"].split("|")
                        case _:
                            raise ValueError("Unexpected field type")
                    if not ok:
                        missing.add(key)
                if any(result[k] != v for k, v in expected.items()) or missing != {
                    f["field_id"] for f in result["missing"]
                }:
                    raise ValueError(f"{version} row {line}: decision mismatch")
                counts[row["state"]] += 1
                counts["follow_up"] += bool(missing)
                counts["overdue_on_demo_date"] += submitted + timedelta(days=days) < date(
                    2026, 12, 29
                )
        if counts["NEW"] + counts["OPEN"] != 8000:
            raise ValueError(f"Incomplete {version} examples")
        print(version, dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    check(parser.parse_args().directory)
