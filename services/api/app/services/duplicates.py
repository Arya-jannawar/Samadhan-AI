"""Experimental local pair assessment. All user-facing operations own a fresh root transaction."""

from contextlib import contextmanager
from datetime import timedelta
from hashlib import sha256
from itertools import combinations
from uuid import UUID

from sqlalchemy import case, or_, select, text, update
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import DomainError
from app.models import Grievance
from app.models.duplicates import (
    DuplicateDecision,
    DuplicateGroup,
    DuplicateGroupWithdrawal,
    DuplicateMandate,
    DuplicateMember,
    DuplicatePair,
)
from app.rag.safety import staff_scope
from app.schemas.duplicates import (
    Candidate,
    Member,
    Ranking,
    RankingPolicy,
    Relationship,
    ReviewedGroup,
    Similarity,
)
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.duplicate_similarity import (
    AdapterUnavailable,
    ApprovedVectors,
    approved_unit,
    compare,
)
from app.services.release_locks import lock_domains

ACTIVE = ("registered", "routed", "in_progress", "reopened")


def hidden():
    return DomainError("resource_unavailable", "Resource unavailable", 404)


def stale():
    return DomainError("stale_relationship", "Relationship changed; refresh before review", 409)


@contextmanager
def transaction(sessions):
    try:
        with sessions.begin() as db:
            # SQLite ignores row locks. Reserve the writer before reading eligibility.
            if db.get_bind().dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))
            lock_domains(db)
            yield db
    except (SQLAlchemyError, AdapterUnavailable):
        raise DomainError(
            "duplicate_unavailable", "Duplicate assessment unavailable", 503
        ) from None


def eligible(db, actor, gid):
    staff_scope(db, actor, UUID(gid))
    row = db.get(Grievance, gid)
    if row.status not in ACTIVE:
        raise hidden()
    return row


def audit(db, actor, gid, operation, reason, correlation):
    try:
        return append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor,
                "duplicates." + operation,
                "grievance",
                gid,
                "succeeded",
                reason,
                str(correlation),
            ),
        )
    except (ValueError, RuntimeError, SQLAlchemyError):
        raise DomainError("duplicate_unavailable", "Decision audit unavailable", 503) from None


def pair_rows(db, actor, pair, *, withdrawing=False):
    if pair is None:
        raise hidden()
    if withdrawing:
        # Removal can follow a status/version change. Both current authorization and
        # privacy checks still apply, including the original department boundary.
        for member in (pair.first_id, pair.second_id):
            staff_scope(db, actor, UUID(member))
        first, second = (db.get(Grievance, member) for member in (pair.first_id, pair.second_id))
    else:
        first = eligible(db, actor, pair.first_id)
        second = eligible(db, actor, pair.second_id)
    if first.department_id != pair.department_id or second.department_id != pair.department_id:
        raise hidden()
    if not withdrawing and (
        (first.version, second.version)
        != (
            pair.first_version,
            pair.second_version,
        )
        or first.category_id != second.category_id
    ):
        raise stale()
    return first, second


def relationship(pair):
    return Relationship(
        pair_id=pair.id,
        members=(pair.first_id, pair.second_id),
        version=pair.version,
        state=pair.state,
    )


def require_review(db, actor, department):
    if not authorize(
        db, actor, "grievance.update_department", department_id=department
    ).allowed or (
        db.scalar(
            select(DuplicateMandate)
            .where(
                DuplicateMandate.actor_id == actor,
                DuplicateMandate.department_id == department,
            )
            .with_for_update(read=True)
        )
        is None
    ):
        raise DomainError("permission_denied", "Review permission required", 403)


class DuplicateService:
    def __init__(
        self, sessions, vectors: ApprovedVectors | None = None, policy: RankingPolicy | None = None
    ):
        self.sessions = sessions
        self.vectors = vectors
        self.policy = policy or RankingPolicy()

    def detect(self, actor, gid, request, correlation):
        try:
            with transaction(self.sessions) as db:
                target = eligible(db, actor, gid)
                if target.created_at is None or not (target.locality or target.taluka):
                    return Ranking(status="insufficient_information")
                if self.vectors is None:
                    return Ranking(status="unavailable")
                first = approved_unit(self.vectors, target)
                if first is None:
                    return Ranking(status="insufficient_information")
                delta = timedelta(days=self.policy.window_days)
                ids = db.scalars(
                    select(Grievance.id)
                    .where(
                        Grievance.id != gid,
                        Grievance.department_id == target.department_id,
                        Grievance.category_id == target.category_id,
                        Grievance.source_draft_id.is_not(None),
                        Grievance.status.in_(ACTIVE),
                        Grievance.sensitive_snapshot.is_(False),
                        Grievance.identity_hiding_snapshot.is_(False),
                        Grievance.human_review_required.is_(False),
                        Grievance.created_at.between(
                            target.created_at - delta, target.created_at + delta
                        ),
                    )
                    .order_by(Grievance.created_at.desc(), Grievance.id)
                    .limit(self.policy.candidate_limit)
                ).all()
                ranked = []
                for other_id in ids:
                    try:
                        other = eligible(db, actor, other_id)
                    except DomainError as error:
                        if error.status_code != 404:
                            raise
                        continue
                    similarity = compare(
                        target, other, first, approved_unit(self.vectors, other), self.policy
                    )
                    if similarity is None:
                        continue
                    left, right = sorted((target, other), key=lambda r: r.id)
                    pair = db.scalar(
                        select(DuplicatePair).where(
                            DuplicatePair.first_id == left.id, DuplicatePair.second_id == right.id
                        )
                    )
                    if pair is None or pair.state == "pending":
                        ranked.append((similarity, other_id, left, right, pair))
                ranked.sort(key=lambda item: (-item[0].score, item[1]))
                candidates = []
                for similarity, other_id, left, right, pair in ranked[: request.top_k]:
                    values = similarity.model_dump(mode="json")
                    if pair is None:
                        pair = DuplicatePair(
                            first_id=left.id,
                            second_id=right.id,
                            department_id=target.department_id,
                            first_version=left.version,
                            second_version=right.version,
                            assessment=values,
                        )
                        db.add(pair)
                    elif (
                        pair.first_version,
                        pair.second_version,
                        pair.assessment,
                        pair.department_id,
                    ) != (left.version, right.version, values, target.department_id):
                        pair.first_version, pair.second_version = left.version, right.version
                        pair.assessment, pair.department_id = values, target.department_id
                        pair.version += 1
                    db.flush()
                    candidates.append(
                        Candidate(
                            pair_id=pair.id,
                            other_grievance_id=other_id,
                            version=pair.version,
                            similarity=similarity,
                        )
                    )
                audit(db, actor, gid, "detect", "assessment_completed", correlation)
                return Ranking(status="candidates", candidates=tuple(candidates))
        except DomainError as exc:
            if exc.code == "duplicate_unavailable":
                return Ranking(status="unavailable")
            raise

    def current_score(self, first, second):
        if self.vectors is None:
            raise AdapterUnavailable()
        return compare(
            first,
            second,
            approved_unit(self.vectors, first),
            approved_unit(self.vectors, second),
            self.policy,
        )

    def candidates(self, actor, gid, limit, offset):
        if not (1 <= limit <= 20 and 0 <= offset <= 10000):
            raise DomainError("invalid_page", "Invalid candidate page", 422)
        with transaction(self.sessions) as db:
            target = eligible(db, actor, gid)
            pairs = db.scalars(
                select(DuplicatePair)
                .where(
                    or_(DuplicatePair.first_id == gid, DuplicatePair.second_id == gid),
                    DuplicatePair.department_id == target.department_id,
                    DuplicatePair.state == "pending",
                )
                .order_by(
                    DuplicatePair.assessment["score"].as_float().desc(),
                    case(
                        (DuplicatePair.first_id == gid, DuplicatePair.second_id),
                        else_=DuplicatePair.first_id,
                    ),
                )
                .limit(limit)
                .offset(offset)
            )
            results = []
            for pair in pairs:
                try:
                    first, second = pair_rows(db, actor, pair)
                    current = self.current_score(first, second)
                    if current is None or current.model_dump(mode="json") != pair.assessment:
                        continue
                except DomainError as exc:
                    if exc.status_code in (404, 409):
                        continue
                    raise
                results.append(
                    Candidate(
                        pair_id=pair.id,
                        version=pair.version,
                        other_grievance_id=pair.second_id
                        if pair.first_id == gid
                        else pair.first_id,
                        similarity=Similarity.model_validate(pair.assessment),
                    )
                )
            return Ranking(status="candidates", candidates=tuple(results))

    def _verified_roster(self, db, actor, members, *, for_review=False):
        ids = sorted(members)
        if not 3 <= len(ids) <= 8:
            raise hidden()
        rows = [eligible(db, actor, gid) for gid in ids]
        department = rows[0].department_id
        if any(
            row.department_id != department or row.category_id != rows[0].category_id
            for row in rows
        ):
            raise hidden()
        if for_review:
            require_review(db, actor, department)
        versions = {row.id: row.version for row in rows}
        if versions != members:
            raise stale()
        approved = db.scalars(
            select(DuplicatePair).where(
                DuplicatePair.first_id.in_(ids),
                DuplicatePair.second_id.in_(ids),
                DuplicatePair.department_id == department,
                DuplicatePair.state == "accepted",
            )
        )
        current = {
            (pair.first_id, pair.second_id)
            for pair in approved
            if (pair.first_version, pair.second_version)
            == (versions[pair.first_id], versions[pair.second_id])
        }
        if current != set(combinations(ids, 2)):
            raise stale()
        return department

    def assemble(self, actor, request, correlation):
        members = {str(m.grievance_id): m.version for m in request.members}
        with transaction(self.sessions) as db:
            department = self._verified_roster(db, actor, members, for_review=True)
            ids = sorted(members)
            key = sha256("|".join(ids).encode("ascii")).hexdigest()
            group = db.scalar(select(DuplicateGroup).where(DuplicateGroup.roster_key == key))
            if group is None:
                event = audit(db, actor, ids[0], "group", "same_incident", correlation)
                group = DuplicateGroup(department_id=department, roster_key=key, audit_id=event.id)
                db.add(group)
                db.flush()
                db.add_all(
                    [
                        DuplicateMember(
                            group_id=group.id, grievance_id=gid, grievance_version=members[gid]
                        )
                        for gid in ids
                    ]
                )
                db.flush()
            return self._group_view(db, actor, group)

    def _group_view(self, db, actor, group):
        if db.get(DuplicateGroupWithdrawal, group.id) is not None:
            raise hidden()
        saved = db.scalars(
            select(DuplicateMember)
            .where(DuplicateMember.group_id == group.id)
            .order_by(DuplicateMember.grievance_id)
            .limit(9)
        ).all()
        members = {row.grievance_id: row.grievance_version for row in saved}
        try:
            dep = self._verified_roster(db, actor, members)
        except DomainError:
            raise hidden() from None
        if (
            dep != group.department_id
            or sha256("|".join(sorted(members)).encode("ascii")).hexdigest() != group.roster_key
        ):
            raise hidden()
        return ReviewedGroup(
            group_id=group.id,
            members=tuple(Member(grievance_id=k, version=v) for k, v in members.items()),
        )

    def group(self, actor, pair_id):
        with transaction(self.sessions) as db:
            return self.visible_group(db,actor,pair_id)

    def visible_group(self,db,actor,pair_id):
        """Resolve a roster inside the caller's coordinated transaction."""
        pair=db.get(DuplicatePair,pair_id)
        if pair is None:
            group=db.get(DuplicateGroup,pair_id)
            if group is None: raise hidden()
            return self._group_view(db,actor,group)
        if pair.state!="accepted": raise hidden()
        pair_rows(db,actor,pair)
        return relationship(pair)

    def decide(self, actor, pair_id, version, operation, reason, correlation):
        transitions = {
            "accept": ("pending", "accepted", ("same_incident",)),
            "reject": ("pending", "rejected", ("different_incident", "insufficient_support")),
            "withdraw": ("accepted", "withdrawn", ("incorrect_link", "new_information")),
        }
        if operation not in transitions or reason not in transitions[operation][2]:
            raise DomainError("invalid_decision", "Incompatible decision reason", 422)
        previous, state, _ = transitions[operation]
        with transaction(self.sessions) as db:
            pair = db.get(DuplicatePair, pair_id)
            if pair is None and operation == "withdraw":
                group = db.get(DuplicateGroup, pair_id)
                if group is None:
                    raise hidden()
                members = db.scalars(
                    select(DuplicateMember)
                    .where(DuplicateMember.group_id == group.id)
                    .order_by(DuplicateMember.grievance_id)
                    .limit(9)
                ).all()
                ids = [m.grievance_id for m in members]
                if (
                    not 3 <= len(ids) <= 8
                    or sha256("|".join(ids).encode("ascii")).hexdigest() != group.roster_key
                ):
                    raise hidden()
                for gid in ids:
                    scope = staff_scope(db, actor, UUID(gid))
                    if str(scope.department_id) != group.department_id:
                        raise hidden()
                require_review(db, actor, group.department_id)
                if version != 1 or db.get(DuplicateGroupWithdrawal, group.id) is not None:
                    raise stale()
                event = audit(db, actor, ids[0], "withdraw_group", reason, correlation)
                db.add(DuplicateGroupWithdrawal(group_id=group.id, audit_id=event.id))
                db.flush()
                return ReviewedGroup(
                    group_id=group.id,
                    members=tuple(
                        Member(grievance_id=m.grievance_id, version=m.grievance_version)
                        for m in members
                    ),
                    state="withdrawn",
                    version=2,
                )
            first, second = pair_rows(db, actor, pair, withdrawing=operation == "withdraw")
            require_review(db, actor, first.department_id)
            if pair.version != version or pair.state != previous:
                raise stale()
            if operation == "accept":
                current = self.current_score(first, second)
                if current is None or current.model_dump(mode="json") != pair.assessment:
                    raise stale()
            changed = db.execute(
                update(DuplicatePair)
                .where(
                    DuplicatePair.id == pair.id,
                    DuplicatePair.version == version,
                    DuplicatePair.state == previous,
                )
                .values(state=state, version=version + 1)
            )
            if changed.rowcount != 1:
                raise stale()
            event = audit(db, actor, first.id, operation, reason, correlation)
            db.add(
                DuplicateDecision(
                    audit_id=event.id,
                    pair_id=pair.id,
                    pair_version=version + 1,
                    first_version=first.version,
                    second_version=second.version,
                    decision=state,
                )
            )
            db.flush()
            return relationship(pair)
