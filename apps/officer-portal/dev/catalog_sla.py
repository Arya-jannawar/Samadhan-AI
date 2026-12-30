"""Bind provisional elapsed-day policies only from the reviewed local organizer import."""

from datetime import UTC, datetime

from sqlalchemy import select

from app.models import Category, ImportRun
from app.schemas.sla import Policy, Signals
from app.services import live_cases as live
from app.services.review_source import APPROVED_HASHES
from app.services.sla import SlaService
from app.services.sla_analysis import deadline, utc


class CatalogSla(SlaService):
    def _view(self, db, actor, gid, now, *, bind=False):
        work = live.current(db, gid)
        if not work:
            return super()._view(db, actor, gid, now, bind=bind)
        from app.models import Grievance
        from app.services.sla import chronology

        row = db.get(Grievance, gid)
        now = live.clock(live.active(db))
        view = super()._view(db, actor, gid, now, bind=False)
        start, resolution, _ = chronology(db, row, now)
        if not start or not row.department_id:
            return view
        policy = Policy(
            category_id=row.category_id,
            department_id=row.department_id,
            version=work.rule["version"],
            days=work.rule["days"],
            priority=work.rule["priority"],
            effective_from=start,
            provenance="provisional_category_master",
        )
        observed = deadline(
            start,
            datetime.fromisoformat(work.events[0]["deadline"]),
            datetime.fromisoformat(work.deadline),
            now,
            resolution,
        )
        return view.model_copy(
            update=dict(
                policy=policy,
                observed=observed,
                risk=self.risk.assess(observed, policy, row.status, Signals(), view.history),
            )
        )

    def _policy(self, db, row, start):
        run = db.scalar(
            select(ImportRun).where(
                ImportRun.dataset_name == "grievance_category_master",
                ImportRun.checksum == APPROVED_HASHES["grievance_category_master"],
                ImportRun.status == "completed",
            )
        )
        cat = db.get(Category, row.category_id) if row.category_id else None
        if not cat or not run or not isinstance(cat.source_payload, dict):
            return None
        fields = cat.source_payload
        days = fields.get("sla_days")
        if (
            fields.get("category_id") != cat.external_id
            or not isinstance(days, str)
            or not days.isascii()
            or not days.isdigit()
            or not 1 <= int(days) <= 3650
            or fields.get("default_priority") not in ("LOW", "MEDIUM", "HIGH", "CRITICAL")
        ):
            return None
        policy = Policy(
            category_id=cat.id,
            department_id=cat.responsible_department_id,
            version=run.checksum,
            days=int(days),
            priority=fields["default_priority"],
            effective_from=utc(
                run.imported_at.replace(tzinfo=UTC)
                if run.imported_at.tzinfo is None
                else run.imported_at
            ),
            provenance="provisional_category_master",
        )
        # Reuse the existing original-category, current-directory and effective-date checks.
        return SlaService(self.sessions, policies=(policy,))._policy(db, row, start)
