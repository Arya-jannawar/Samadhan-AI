"""Bind provisional elapsed-day policies only from the reviewed local organizer import."""

from datetime import UTC

from sqlalchemy import select

from app.models import Category, ImportRun
from app.schemas.sla import Policy
from app.services.review_source import APPROVED_HASHES
from app.services.sla import SlaService
from app.services.sla_analysis import utc


class CatalogSla(SlaService):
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
