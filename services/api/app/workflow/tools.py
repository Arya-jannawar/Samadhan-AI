"""Server-owned tool bindings. Credentials and citizen replies stay off graph channels."""

from uuid import UUID, uuid5

from sqlalchemy import select, text

from app.core.errors import DomainError
from app.models import Grievance, GrievanceDraft
from app.rag.finalization import Decision, finalize
from app.rag.safety import staff_scope
from app.schemas.duplicates import Detection
from app.services.clarification import answer_question, questions_for
from app.services.duplicates import DuplicateService
from app.services.extraction import extract_local
from app.services.grievance_draft import EDITABLE, inaccessible, require_read
from app.services.grievance_registration import confirm
from app.services.privacy import load_category_policy
from app.services.sla import SlaService
from app.workflow.contracts import ExtractionOutput, ProposalOutput, StructuredProvider


def conflict():
    return DomainError("workflow_conflict", "Workflow context changed", 409)


class Tools:
    def __init__(
        self,
        sessions,
        settings,
        *,
        provider: StructuredProvider | None = None,
        receipt_service=False,
        rag=None,
        duplicates=None,
        sla=None,
    ):
        from app.rag.demo_historical import DemoHistoricalBackend

        if rag is not None and not isinstance(rag, DemoHistoricalBackend):
            if rag.spec.dataset != "fictional_fixture":
                raise ValueError("Only fictional workflow integration is supported")
        self.sessions = sessions
        self.receipt_service = receipt_service
        self.settings = settings
        self.provider = provider
        self.rag = rag
        self.duplicates = duplicates or DuplicateService(sessions)
        self.sla = sla or SlaService(sessions)

    def facts(self, s):
        actor, gid = s["actor"], s["resource"]
        with self.sessions() as db:
            if s["kind"] == "grievance":
                scope = staff_scope(db, actor, UUID(gid))
                return dict(
                    resource_version=scope.version,
                    approved_policy=True,
                    department=str(scope.department_id),
                )
            d = db.get(GrievanceDraft, gid)
            if d is None:
                raise inaccessible()
            require_read(db, actor, d.owner_id)
            if d.state == "abandoned":
                raise conflict()
            result = dict(
                resource_version=d.version,
                language=d.language,
                registered=None,
                approved_policy=False,
                category=None,
                department=None,
            )
            if d.state == "confirmed":
                result["registered"] = db.scalar(
                    select(Grievance.id).where(
                        Grievance.source_draft_id == gid, Grievance.owner_id == actor
                    )
                )
                if not result["registered"] or d.confirmed_by_id != actor:
                    raise conflict()
                return result
            if d.state not in EDITABLE:
                raise conflict()
            if d.language not in ("en", "hi", "mr"):
                raise DomainError("workflow_language", "Unsupported language", 422)
            if not d.proposed_category_id:
                return result
            policy, dep = load_category_policy(db, d.proposed_category_id)
            review = db.scalar(
                text("SELECT human_review_required FROM grievance_drafts WHERE id=:id"), {"id": gid}
            )
            if (
                not (review is False or type(review) is int and review == 0)
                or policy.human_review_required
            ):
                return result | {"gate": "sensitive_review"}
            if (
                policy.external_processing_allowed
                and not policy.human_review_required
                and dep
                and d.classification_state == "classified"
            ):
                result.update(approved_policy=True, category=d.proposed_category_id, department=dep)
                if self.receipt_service:
                    from app.models import Category
                    from app.services.routine_receipt import REQUEST, SERVICE
                    from app.services.routing_correction import PREFIX

                    category = db.get(Category, d.proposed_category_id)
                    if ((category.external_id == SERVICE and d.complaint_text.startswith(REQUEST))
                            or (category.external_id == "C028" and d.complaint_text.startswith(PREFIX))):
                        # Server-prepared digital requests have no locality or incident questions.
                        # The confirmation transaction rechecks current authority and fulfillment.
                        result["gate"] = "confirmation"
            return result

    def _current_projection(self, s):
        current = self.facts(s)
        if not current["approved_policy"] or any(
            current[name] != s[name]
            for name in ("category", "department", "resource_version", "language")
        ):
            raise conflict()

    def intake(self, s):
        with self.sessions() as db:
            draft = db.get(GrievanceDraft, s["resource"])
            if draft is None:
                raise inaccessible()
            questions = questions_for(db, s["actor"], draft)
            if draft.version != s["resource_version"]:
                raise conflict()
            statement = draft.complaint_text
            extraction = ExtractionOutput(missing=tuple(extract_local(draft).missing_information))
        if self.provider is not None:
            # Structured output may never suppress a server-required question.
            from app.services.voice_provider import GroqLabProvider

            if isinstance(self.provider, GroqLabProvider):
                self._current_projection(s)
                raw = self.provider.extract_draft(s["language"], extraction, statement)
                self._current_projection(s)
            else:
                raw = self.provider.extract(s["language"], extraction)
            reply = ExtractionOutput.model_validate(raw)
            if reply != extraction:
                raise ValueError("Invalid extraction")
        return questions[0].id if questions else None

    def classified(self, s):
        if self.provider is None:
            with self.sessions() as db:
                draft = db.get(GrievanceDraft, s["resource"])
                if draft is None or draft.version != s["resource_version"]:
                    raise conflict()
                return draft.classification_state == "classified" and bool(
                    draft.proposed_category_id
                )
        from app.services.voice_provider import GroqLabProvider
        from app.workflow.contracts import ProjectionWithheld

        c, d = UUID(s["category"]), UUID(s["department"])
        if isinstance(self.provider, GroqLabProvider):
            with self.sessions() as db:
                draft = db.get(GrievanceDraft, s["resource"])
                if draft is None or draft.version != s["resource_version"]:
                    raise conflict()
                require_read(db, s["actor"], draft.owner_id)
                try:
                    issue = self.provider.reviewed_issue(s["language"], draft.complaint_text)
                except ProjectionWithheld:
                    return False
            self._current_projection(s)
            proposal = self.provider.classify(s["language"], c, d, approved_issue=issue)
            self._current_projection(s)
        else:
            proposal = self.provider.classify(s["language"], c, d)
        result = ProposalOutput.model_validate(proposal)
        return (
            result.category == c
            and result.department == d
            and result.confidence is not None
            and result.confidence >= 0.8
        )

    def historical(self, s):
        rid = uuid5(UUID(s["run"]), "recommendation")
        req = Decision(rid, UUID(s["actor"]), UUID(s["resource"]), UUID(s["correlation"]))
        res = finalize(self.sessions, self.rag, req, 3, require_authorization_audit=True)
        return {
            "advisory_status": res.status,
            "receipt": str(rid) if res.status == "advisory" else None,
        }

    def related(self, s):
        rank = self.duplicates.detect(
            s["actor"], s["resource"], Detection(top_k=1), UUID(s["correlation"])
        )
        return rank

    def timing(self, s):
        args = (s["actor"], s["resource"], UUID(s["correlation"]))
        view = self.sla.refresh(*args)
        proposal = None
        if view.observed.state == "breached" or view.risk.band == "high":
            proposal = self.sla.propose(*args)
        return view.observed.state, proposal if proposal and proposal.state == "pending" else None

    def check_proposal(self, s):
        if s["gate"] == "duplicate_review":
            current = self.duplicates.candidates(s["actor"], s["resource"], 20, 0)
            if not any(
                str(p.pair_id) == s["proposal"] and p.version == s["proposal_version"]
                for p in current.candidates
            ):
                raise conflict()
        else:
            p = self.sla.inspect(s["actor"], s["proposal"])
            if (
                str(p.grievance_id) != s["resource"]
                or p.state != "pending"
                or p.version != s["proposal_version"]
            ):
                raise conflict()

    def apply(self, s, request):
        """Explicit human input only. Called once outside replayable graph nodes."""
        facts = self.facts(s)
        if facts["resource_version"] != s["resource_version"]:
            raise conflict()
        actor, gid = s["actor"], s["resource"]
        if request.decision in ("clarify", "confirm"):
            if not facts["approved_policy"] or (facts["category"], facts["department"]) != (
                s["category"],
                s["department"],
            ):
                raise conflict()
            with self.sessions() as db:
                if request.decision == "clarify":
                    p = request.clarification
                    if p.expected_version != s["resource_version"]:
                        raise conflict()
                    answer_question(db, actor, gid, s["question"], p)
                else:
                    p = request.confirmation
                    if p.expected_version != s["resource_version"]:
                        raise conflict()
                    confirm(db, actor, gid, p.expected_version, p.preview_token, self.settings,
                            receipt_service=self.receipt_service)
        elif request.decision == "review_duplicate":
            p = request.duplicate
            if p.version != s["proposal_version"]:
                raise conflict()
            self.duplicates.decide(
                actor, s["proposal"], p.version, p.decision, p.reason, UUID(s["correlation"])
            )
        elif request.decision == "review_escalation":
            p = request.escalation
            if p.version != s["proposal_version"]:
                raise conflict()
            self.sla.review(actor, s["proposal"], p, UUID(s["correlation"]))
        else:
            raise conflict()
