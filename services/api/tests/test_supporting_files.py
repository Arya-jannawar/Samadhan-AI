"""Version-bound evidence upload and protected download using a fictional PDF."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_duplicates import case as duplicate_case  # noqa: F401 (pytest fixture)
from test_registration import BASE, confirm
from test_sla import sample  # noqa: F401 (pytest fixture)

from app.api.v1 import attachments
from app.models import AuditEvent, Category, DraftAttachment, Grievance


def test_file_bound_to_confirmed_draft_and_owner(auth_context):
    client, engine = auth_context
    client.app.include_router(attachments.router, prefix="/api/v1")
    owner = citizen(client, "file-owner")
    other = citizen(client, "file-other")
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional report", "language": "en"}
    ).json()
    path = f"/api/v1/supporting-files/drafts/{draft['id']}"
    pdf = b"%PDF-1.4\n% fictional fixture\n%%EOF"
    headers = {**owner, "Content-Type": "application/pdf"}
    review = client.get(f"{BASE}/{draft['id']}/preview", headers=owner).json()

    assert client.put(path + "?version=1", headers=headers, content=b"wrong type").status_code == 415
    assert client.put(
        path + "?version=1", headers=headers, content=pdf.ljust(attachments.LIMIT + 1, b" ")
    ).status_code == 413
    denied = client.put(
        path + "?version=1", headers={**other, "Content-Type": "application/pdf"}, content=pdf
    )
    assert denied.status_code == 404
    updated = client.put(path + "?version=1", headers=headers, content=pdf)
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == 2
    assert confirm(client, owner, draft, review["preview_token"]).status_code == 409
    assert client.get(path, headers=owner).json() == {"name": "supporting-file.pdf", "size": len(pdf)}
    assert client.get(path + "/download", headers=other).status_code == 404
    assert client.delete(path + "?version=1", headers=owner).status_code == 409
    assert client.delete(path + "?version=2", headers=owner).json()["version"] == 3
    assert client.get(path, headers=owner).json() is None
    assert client.put(path + "?version=3", headers=headers, content=pdf).status_code == 200

    review = client.get(f"{BASE}/{draft['id']}/preview", headers=owner).json()
    result = confirm(client, owner, review["draft"], review["preview_token"])
    assert result.status_code == 200
    case_path = "/api/v1/supporting-files/cases/" + result.json()["id"] + "/download"
    assert client.get(case_path, headers=other).status_code == 404
    assert client.get(case_path + "?staff=true", headers=other).status_code == 404
    response = client.get(case_path, headers=owner)
    assert response.content == pdf
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["cache-control"] == "no-store"
    assert client.delete(path + "?version=5", headers=owner).status_code == 409
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(AuditEvent).where(
            AuditEvent.action == "attachment.download"
        )) == 1


def test_staff_file_visibility_is_rechecked_on_download(request):
    fixture = request.getfixturevalue("sample")
    case = fixture.c
    case.client.app.include_router(attachments.router, prefix="/api/v1")
    with case.sessions.begin() as db:
        row = db.get(Grievance, fixture.gid)
        db.add(DraftAttachment(
            draft_id=row.source_draft_id, media_type="application/pdf", content=b"%PDF-1.4",
        ))
    path = f"/api/v1/supporting-files/cases/{fixture.gid}/download?staff=true"
    assert case.client.get(path, headers=case.headers).content == b"%PDF-1.4"
    with case.sessions.begin() as db:
        db.get(Category, case.cat.id).is_identity_hiding = True
    assert case.client.get(path, headers=case.headers).status_code == 404
