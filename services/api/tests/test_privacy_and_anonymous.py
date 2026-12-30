"""Acceptance tests for Feature 13: Anonymous submission, PII redaction, and identity protection."""

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_gmail_integration import _b64, _gmail_cfg
from test_whatsapp_cloud import cloud as cloud
from test_whatsapp_cloud import inbound, pair

from app.api.v1.gmail import gmail_router
from app.models import AuditEvent, Department, Grievance, Role, User, UserRole
from app.models.privacy import AnonymousSubmission, IdentityDisclosureLog
from app.services.privacy_protection import detect_sensitive_content, redact_pii


def test_pii_redaction_and_sensitive_detection():
    raw = "My name is Test Citizen, phone +919876543210, email test@example.com, Aadhaar 2345 6789 0123."
    redacted, kinds = redact_pii(raw)
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_ID]" in redacted
    assert "Test Citizen" not in redacted
    assert set(kinds) >= {"phone", "email", "gov_id", "name"}

    is_sens, _ = detect_sensitive_content("Officer demanded a bribe and threatened retaliation")
    assert is_sens is True


def test_anonymous_submission_tracking_isolation_and_disclosure(auth_context):
    client, engine = auth_context
    cit_headers = citizen(client, "priv-cit")
    off_headers = citizen(client, "priv-off")
    adm_headers = citizen(client, "priv-adm")

    # 1. Anonymous submission without login or identity fields; PII redacted & sensitive detected
    sub = client.post(
        "/api/v1/privacy/anonymous/submit",
        json={
            "complaint_text": "Bribery demand by clerk. Contact me at 9876543210 or victim@example.com.",
            "locality": "Camp",
            "taluka": "Haveli",
            "language": "en",
        },
    )
    assert sub.status_code == 200
    data = sub.json()
    ref = data["reference"]
    token = data["tracking_token"]
    assert ref.startswith("SAM-") and token

    # Plaintext token is never stored in DB
    with Session(engine) as db:
        row = db.scalar(select(AnonymousSubmission).where(AnonymousSubmission.reference == ref))
        assert row is not None and token not in row.credential_hash
        assert "9876543210" not in row.redacted_summary
        assert "victim@example.com" not in row.redacted_summary
        g = db.get(Grievance, row.grievance_id)
        assert g.sensitive_snapshot is True and g.identity_hiding_snapshot is True
        assert g.human_review_required is True
        gid = g.id

    # 2. Anonymous tracking succeeds with valid token and rejects invalid token (404)
    trk = client.post(
        "/api/v1/privacy/anonymous/track",
        json={"reference": ref, "tracking_token": token},
    )
    assert trk.status_code == 200 and trk.json()["reference"] == ref
    bad = client.post(
        "/api/v1/privacy/anonymous/track",
        json={"reference": ref, "tracking_token": "wrong-token-value-123"},
    )
    assert bad.status_code == 404

    # 3. Anonymous grievance is isolated from authenticated citizen accounts
    assert client.get("/api/v1/grievances", headers=cit_headers).json() == []

    # 4. Routine officer view hides identity; unauthorized disclosure is denied & audited
    with Session(engine) as db, db.begin():
        dep = Department(id="dep-p13-1", external_id="DEP-P13", name="Vigilance")
        db.add(dep)
        g = db.get(Grievance, gid)
        g.department_id = dep.id
        off_user = db.scalar(select(User).where(User.email == "priv-off@example.com"))
        adm_user = db.scalar(select(User).where(User.email == "priv-adm@example.com"))
        off_role = db.scalar(select(Role).where(Role.code == "officer"))
        adm_role = db.scalar(select(Role).where(Role.code == "system_admin"))
        db.add(
            UserRole(
                user_id=off_user.id,
                role_id=off_role.id,
                scope_type="department",
                department_id=dep.id,
            )
        )
        db.add(UserRole(user_id=adm_user.id, role_id=adm_role.id, scope_type="global"))

    ov = client.get(f"/api/v1/privacy/grievances/{gid}/officer-view", headers=off_headers)
    assert ov.status_code == 200
    assert ov.json()["identity_disclosed"] is False
    assert "9876543210" not in ov.json()["redacted_description"]

    denied = client.post(
        f"/api/v1/privacy/grievances/{gid}/disclose",
        headers=off_headers,
        json={"purpose": "Checking caller"},
    )
    assert denied.status_code == 404

    granted = client.post(
        f"/api/v1/privacy/grievances/{gid}/disclose",
        headers=adm_headers,
        json={"purpose": "Authorized vigilance review"},
    )
    assert granted.status_code == 200 and granted.json()["anonymous"] is True

    with Session(engine) as db:
        logs = list(db.scalars(select(IdentityDisclosureLog).where(IdentityDisclosureLog.grievance_id == gid)))
        assert len(logs) == 2 and {lg.granted for lg in logs} == {False, True}
        audits = list(db.scalars(select(AuditEvent).where(AuditEvent.action == "privacy.identity_disclose")))
        assert len(audits) == 2


def test_confidential_whatsapp_and_gmail_disclosures(cloud, monkeypatch, auth_context):
    client, out = cloud
    engine = auth_context[1]
    owner = citizen(client, "priv-ch")
    assert inbound(client, "p13-p1", pair(client, owner)).status_code == 200

    # WhatsApp confidential request discloses phone number limitation
    assert inbound(client, "p13-w1", "Keep my identity private").status_code == 200
    assert "exposes your phone number" in out[-1]["text"]["body"].lower()

    # Gmail confidential request discloses email exposure limitation
    gm_cfg = _gmail_cfg()
    client.app.include_router(gmail_router(gm_cfg), prefix="/api/v1")
    staff = citizen(client, "priv-gm-staff")
    with Session(engine) as db, db.begin():
        dep = Department(id="dep-p13-g", external_id="DEP-P13G", name="Admin")
        db.add(dep)
        st_u = db.scalar(select(User).where(User.email == "priv-gm-staff@example.com"))
        st_r = db.scalar(select(Role).where(Role.code == "officer"))
        db.add(UserRole(user_id=st_u.id, role_id=st_r.id, scope_type="department", department_id=dep.id))

    sent_emails = []
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kw: (
            httpx.Response(200, json={"access_token": "a", "refresh_token": "r", "expires_in": 3600})
            if "oauth2.googleapis.com" in url
            else (sent_emails.append(kw["json"]), httpx.Response(200, json={"id": "gm-1"}))[1]
        ),
    )
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, **kw: (
            httpx.Response(200, json={"emailAddress": "intake@samadhan.example", "historyId": "400"})
            if url.endswith("/profile")
            else httpx.Response(
                200,
                json={"historyId": "401", "history": [{"messagesAdded": [{"message": {"id": "gm-c1"}}]}]},
            )
            if url.endswith("/history")
            else httpx.Response(
                200,
                json={
                    "id": "gm-c1",
                    "threadId": "t-p13",
                    "historyId": "401",
                    "payload": {
                        "headers": [{"name": "From", "value": "priv-ch@example.com"}],
                        "mimeType": "text/plain",
                        "body": {"data": _b64(b"Please keep my identity confidential")},
                    },
                },
            )
        ),
    )
    assert client.get("/api/v1/gmail/oauth/callback?code=c", headers=staff).status_code == 200
    assert client.post("/api/v1/gmail/poll", headers=staff).json()["processed"] == 1
    assert len(sent_emails) == 1
