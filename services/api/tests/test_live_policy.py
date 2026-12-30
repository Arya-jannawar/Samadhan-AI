"""Synthetic organizer policy checks. No case examples are imported."""

from datetime import date

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.services import live_cases as live
from app.services.live_policy import evaluate, read_policy, valid


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("duplicate_id", "row 52: duplicate"),
        ("unknown_department", "row 9: unknown department"),
        ("unknown_field", "row 8: unknown"),
        ("unsafe_closure", "row 18: unsafe closure"),
    ],
)
def test_invalid_snapshot(name, reason):
    with pytest.raises(ValueError, match=reason):
        read_policy("V3", name)


def test_pothole_and_exact_local_override():
    submitted = date(2026, 12, 29)
    result = evaluate(read_policy("V2"), "C001", "Nanded", submitted, {})
    assert (result["department"], result["due"]) == ("D021", "2027-01-02")
    assert [f["field_id"] for f in result["missing"]] == ["landmark"]
    local = evaluate(
        read_policy("V3"),
        "C001",
        "Kinwat",
        submitted,
        {"landmark": "Market", "access_blocked": False},
    )
    assert local["review"] and not local["missing"] and local["department"] == "D001"
    assert local["days"] == 1 and local["hours"] == [24, 12]
    latest = evaluate(
        read_policy("V4"),
        "C001",
        "Nanded",
        submitted,
        {"landmark": "Market", "access_blocked": False},
    )
    assert latest["hours"] == [12, 6] and latest["evidence"] == "before_after"
    assert [f["field_id"] for f in latest["missing"]] == ["days_seen"]


def test_revalidate_answers():
    v3 = read_policy("V3")["fields"]
    v4 = read_policy("V4")["fields"]
    assert valid(v3["affected_sites"], 101)
    for invalid in (0, 101, True, 1.2, "1", None):
        assert not valid(v4["affected_sites"], invalid)
    assert valid(v4["affected_sites"], 100)
    assert not valid(v4["landmark"], "   ")
    assert not valid(v4["access_blocked"], 1)
    assert not valid(v4["impact"], "District")
    assert valid(v4["impact"], "district")


def test_atomic_order_and_replay():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    live.Lab.metadata.create_all(engine)
    with Session(engine, info={"live_policy": True}) as db:
        # Avoid requiring ignored V1 data on CI.
        db.add(
            live.Snapshot(
                version="V1", policy={"categories": {}}, activated="initial", actor="test", offset=0
            )
        )
        db.flush()
        with pytest.raises(ValueError, match="order"):
            live.activate(db, read_policy("V3"), "test")
        for version in ("V2", "V3", "V4"):
            live.activate(db, read_policy(version), "test")
            live.activate(db, read_policy(version), "test")
        assert list(db.scalars(select(live.Snapshot.version).order_by(live.Snapshot.version))) == [
            "V1",
            "V2",
            "V3",
            "V4",
        ]
