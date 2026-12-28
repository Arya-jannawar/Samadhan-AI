"""Loopback rehearsal projections and permission-checked group discovery."""

import json
import re
import unicodedata
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.v1.casework import Actor, Sessions, private
from app.core.errors import DomainError
from app.db.session import SessionLocal
from app.models import Category, Grievance
from app.models.duplicates import DuplicateMember
from app.services.duplicates import DuplicateService, eligible, transaction

router = APIRouter(prefix="/casework", dependencies=[Depends(private)])
PHRASES = (
    "Fictional park streetlight is broken",
    "Fictional park lamp has failed",
    "Fictional park street light does not work",
)
CONCEPTS = (
    ("park", "बगीचा", "उद्यान"),
    ("lamp", "streetlight", "street light", "स्ट्रीट लाइट", "पथदिवा"),
    ("broken", "failed", "does not work", "खराब", "बंद"),
    ("pipeline", "pipe", "पाइप", "पाईप"),
    ("leak", "leaking", "leakage", "रिसाव", "गळती"),
    ("overflow", "overflowing", "उफान", "ओसंडत"),
)


def incident_concepts(text):
    normalized = unicodedata.normalize("NFC", text).casefold()
    vector = tuple(float(any(re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", normalized)
                             for word in concept)) for concept in CONCEPTS)
    return vector if any(vector) else None


class RehearsalVectors:
    def __init__(self, folder):
        self.folder = folder

    def vector(self, key, version):
        binding = self.folder / "fixture-projections.json"
        if (
            version != 1
            or not (self.folder / ".browser-scenario").is_file()
            or not binding.exists()
        ):
            return None
        if binding.stat().st_size > 256:
            return None
        keys = json.loads(binding.read_text("ascii"))
        if not isinstance(keys, list) or len(keys) != 3 or len(set(keys)) != 3 or key not in keys:
            return None
        with SessionLocal() as db:
            row = db.get(Grievance, key)
            if not row or row.version != version or row.human_review_required is not False:
                return None
            cat = db.get(Category, row.category_id) if row.category_id else None
            if not cat or cat.responsible_department_id != row.department_id or any(flag is not False for flag in
                (cat.is_sensitive, cat.is_identity_hiding, row.sensitive_snapshot, row.identity_hiding_snapshot)):
                return None
            return incident_concepts(row.complaint_text or "")


@router.get("/cases/{gid}/reviewed-groups")
def groups(gid: UUID, actor: Actor, sessions: Sessions):
    service = DuplicateService(sessions)
    with transaction(sessions) as db:
        eligible(db, actor.id, str(gid))
        ids = db.scalars(
            select(DuplicateMember.group_id)
            .where(DuplicateMember.grievance_id == str(gid))
            .order_by(DuplicateMember.group_id)
            .limit(20)
        ).all()
        visible = []
        for group_id in ids:
            try:
                visible.append(service.visible_group(db, actor.id, group_id))
            except DomainError as exc:
                if exc.status_code not in (403, 404, 409):
                    raise
        return visible
