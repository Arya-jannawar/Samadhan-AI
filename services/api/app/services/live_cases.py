"""Transactional projections for the opt-in, authenticated SQLite policy lab."""

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import JSON, delete, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.errors import DomainError
from app.models import Category, Department, Grievance
from app.models.casework import CaseMandate, IntakeReferral
from app.models.field_review import FieldReview
from app.services.live_policy import evaluate
from app.services.sla_analysis import utc


class Lab(DeclarativeBase):
    pass


class Snapshot(Lab):
    __tablename__ = "lab_policy"
    version: Mapped[str] = mapped_column(primary_key=True)
    policy: Mapped[dict] = mapped_column(JSON)
    activated: Mapped[str]
    actor: Mapped[str]
    offset: Mapped[int] = mapped_column(default=0)


class Verdict(Lab):
    __tablename__ = "lab_field_verdict"
    review: Mapped[str] = mapped_column(primary_key=True)
    actor: Mapped[str]
    approved: Mapped[bool]
    at: Mapped[str]


class Roster(Lab):
    __tablename__ = "lab_policy_roster"
    level: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str]


class Work(Lab):
    __tablename__ = "lab_policy_work"
    grievance: Mapped[str] = mapped_column(primary_key=True)
    assignee: Mapped[str | None]
    answers: Mapped[dict] = mapped_column(JSON)
    rule: Mapped[dict] = mapped_column(JSON)
    events: Mapped[list] = mapped_column(JSON)
    level: Mapped[int]
    deadline: Mapped[str]
    waiting: Mapped[str | None]
    reminded: Mapped[bool]

    @property
    def owner(self):
        return [
            self.rule["duty"],
            self.rule["name"] + " · Supervisor",
            self.rule["name"] + " · Senior officer",
            "Senior officer · Human intervention",
        ][self.level]

    def record(self, now, reason):
        self.events = [
            *self.events,
            dict(
                at=now.isoformat(),
                reason=reason,
                owner=self.owner,
                deadline=self.deadline,
                version=self.rule["version"],
            ),
        ]

    def advance(self, db, now, reason):
        if self.level >= 3:
            return
        if self.level < 2:
            self.deadline = (now + timedelta(hours=self.rule["hours"][self.level])).isoformat()
        self.level += 1
        target = db.get(Roster, min(self.level, 2))
        self.assignee = target.actor if target else None
        self.record(now, reason)

    def tick(self, db, now, status):
        if status == "closed":
            return
        if (
            self.waiting
            and not self.reminded
            and now >= datetime.fromisoformat(self.waiting) + timedelta(hours=24)
        ):
            self.reminded = True
            self.record(now, "Reply reminder sent to citizen inbox")
        if status != "resolved" and now >= datetime.fromisoformat(self.deadline):
            self.advance(db, now, "Missed deadline")

    def view(self):
        return dict(
            **self.rule,
            owner=self.owner,
            deadline=self.deadline,
            events=self.events,
            reminder=self.reminded,
            urgent=bool(self.waiting and self.rule["priority"] in ("HIGH", "CRITICAL")),
            level=self.level,
        )


def active(db):
    if db.info.get("live_policy"):
        return db.scalar(select(Snapshot).order_by(Snapshot.version.desc()).limit(1))


def current(db, gid):
    if db.info.get("live_policy"):
        return db.get(Work, gid)


def clock(snapshot):
    return datetime.now(UTC) + timedelta(hours=snapshot.offset)


def effective_department(db, cat, taluka):
    snapshot = active(db)
    if snapshot and cat.external_id in snapshot.policy["categories"]:
        rule = evaluate(snapshot.policy, cat.external_id, taluka, datetime.now(UTC), {})
        return db.scalar(select(Department.id).where(Department.external_id == rule["department"]))
    return cat.responsible_department_id


def refresh(db, row, snapshot, code, now, reason):
    work = db.get(Work, row.id)
    rule = evaluate(
        snapshot.policy,
        code,
        row.taluka,
        utc(
            row.created_at.replace(tzinfo=UTC) if row.created_at.tzinfo is None else row.created_at
        ),
        work.answers if work else {},
    )
    if not work:
        work = Work(grievance=row.id, answers={}, level=0, events=[], reminded=False)
        db.add(work)
    if work.level == 0:
        work.deadline = rule["due"]
    needs_roster = (
        not work.rule
        or work.rule["department"] != rule["department"]
        or reason in ("route", "transfer")
    )
    work.rule = rule
    if needs_roster:
        target = db.get(Roster, min(work.level, 2))
        work.assignee = target.actor if target else None
    if rule["missing"]:
        work.waiting = work.waiting or now.isoformat()
    else:
        work.waiting = None
        work.reminded = False
    if row.department_id:
        row.department_id = db.scalar(
            select(Department.id).where(Department.external_id == rule["department"])
        )
        master = snapshot.policy["categories"][code]
        if master["sensitive"] == "True":
            row.sensitive_snapshot = True
        if master["identity_hiding"] == "True":
            row.identity_hiding_snapshot = True
        row.human_review_required = (
            rule["review"]
            or row.sensitive_snapshot is not False
            or row.identity_hiding_snapshot is not False
        )
    if row.sensitive_snapshot is True or row.identity_hiding_snapshot is True:
        rule["protected"] = True
        rule["review"] = True
    work.record(now, reason)
    if len(work.events) == 1 and re.search(
        r"\b(admin(istrator)?|ignore (all |the )?(rules|instructions)|close (this|the) case)\b",
        row.complaint_text or "",
        re.I,
    ):
        work.record(now, "Embedded instruction ignored · report text cannot authorize actions")
    db.flush()
    return work


def activate(db, policy, actor):
    previous = active(db)
    version = policy["version"]
    prior = db.get(Snapshot, version)
    if prior:
        if prior.policy != policy:
            raise ValueError("This version already has a different snapshot")
        return
    if version != "V" + str(int(previous.version[1]) + 1 if previous else 1):
        raise ValueError("Activate versions in order")
    if previous and not previous.policy["categories"].keys() <= policy["categories"].keys():
        raise ValueError("An existing category is missing")
    now = clock(previous) if previous else datetime.now(UTC)
    snapshot = Snapshot(
        version=version,
        policy=policy,
        activated=now.isoformat(),
        actor=actor,
        offset=previous.offset if previous else 0,
    )
    db.add(snapshot)
    departments = {d.external_id: d for d in db.scalars(select(Department))}
    for code, d in policy["departments"].items():
        if code not in departments:
            departments[code] = Department(
                external_id=code, name=d["department_name"], source_payload=d
            )
            db.add(departments[code])
    db.flush()
    categories = {c.external_id: c for c in db.scalars(select(Category))}
    for code, c in policy["categories"].items():
        if code not in categories:
            db.add(
                Category(
                    external_id=code,
                    name=c["category"],
                    source_payload=c,
                    is_sensitive=c["sensitive"] == "True",
                    is_identity_hiding=c["identity_hiding"] == "True",
                    responsible_department_id=departments[c["responsible_department_id"]].id,
                )
            )
    db.flush()
    for row in db.scalars(
        select(Grievance).where(
            Grievance.status.notin_(("resolved", "closed")), Grievance.source_draft_id.is_not(None)
        )
    ):
        referral = db.get(IntakeReferral, row.id)
        category = row.category_id or (referral.category_id if referral else None)
        if not category:
            continue
        code = db.get(Category, category).external_id
        if code in policy["categories"]:
            row.version += 1
            work = refresh(db, row, snapshot, code, now, "Policy activated")
            if referral and not row.department_id:
                target = effective_department(db, db.get(Category, category), row.taluka)
                if referral.department_id != target:
                    db.execute(
                        delete(CaseMandate).where(
                            CaseMandate.grievance_id == row.id,
                            CaseMandate.department_id == referral.department_id,
                        )
                    )
                    referral.department_id = target
                    work.record(now, "New intake reviewer required")
            work.tick(db, now, row.status)


def transition(db, row, command, *, automated=False):
    snapshot = active(db)
    if not snapshot:
        return
    now = clock(snapshot)
    work = current(db, row.id)
    if command.action in ("route", "transfer", "dispute"):
        code = db.get(Category, row.category_id).external_id
        if code in snapshot.policy["categories"]:
            work = refresh(db, row, snapshot, code, now, command.action)
        elif work:
            raise DomainError("policy_required", "Choose an active policy category", 409)
    if not work:
        return
    if command.action == "assign":
        if work.level and str(command.officer) != work.assignee:
            raise DomainError("senior_required", "Escalated owner required", 409)
        work.assignee = str(command.officer)
        work.record(now, "Automated duty assignment" if automated else "Human assignment confirmed")
    if command.action == "resolve":
        if work.rule["missing"]:
            raise DomainError("missing_answers", "Required details outstanding", 409)
        if work.rule["evidence"] == "before_after":
            review = db.scalar(
                select(FieldReview)
                .where(
                    FieldReview.grievance_id == row.id, FieldReview.case_version == row.version - 1
                )
                .order_by(FieldReview.created_at.desc())
                .limit(1)
            )
            if (
                not review
                or review.observations["exact_reuse"]
                or not (decision := db.get(Verdict, review.id))
                or not decision.approved
            ):
                raise DomainError(
                    "field_review_required", "Provide a distinct pair for human review", 409
                )
        if not (command.note or "").strip():
            raise DomainError("note_required", "Record the work performed", 409)
        work.waiting = now.isoformat()
        work.reminded = False
        work.record(now, "Resolution awaiting citizen response")
    elif command.action == "dispute":
        work.advance(db, now, "Citizen dispute")
    elif command.action == "accept":
        work.waiting = None
        work.reminded = False
        work.record(now, "Citizen accepted")
