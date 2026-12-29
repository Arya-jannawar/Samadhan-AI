"""Exercise the simulated channel against disposable citizen accounts and SQLite."""

from uuid import uuid4

from test_draft_api import citizen
from test_registration import BASE, confirm

from app.api.v1 import whatsapp_sandbox

MESSAGES = "/api/v1/whatsapp-sandbox/messages"


def test_sandbox_delivery_replay_confirmation_and_tracking(auth_context):
    client, _ = auth_context
    assert MESSAGES not in client.app.openapi()["paths"]
    client.app.include_router(whatsapp_sandbox.router, prefix="/api/v1")

    owner = citizen(client, "channel-owner")
    other = citizen(client, "channel-other")
    message = {
        "message_id": str(uuid4()),
        "complaint_text": "कालपासून पाणी येत नाही.",
        "language": "mr",
    }
    assert client.post(MESSAGES, json=message).status_code == 401
    assert client.post(MESSAGES, headers=owner, json={**message, "from": "sender"}).status_code == 422
    first = client.post(MESSAGES, headers=owner, json=message)
    assert first.status_code == 200, first.text
    assert first.headers["cache-control"] == "no-store"
    draft_id = first.json()["draft_id"]
    replay = client.post(MESSAGES, headers=owner, json={**message, "complaint_text": "Changed"})
    assert replay.json() == first.json()
    assert client.get(f"{BASE}/{draft_id}", headers=other).status_code == 404
    assert client.post(MESSAGES, headers=other, json=message).json()["draft_id"] != draft_id
    drafts = client.get(BASE, headers=owner).json()
    assert [(row["id"], row["complaint_text"]) for row in drafts] == [
        (draft_id, message["complaint_text"])
    ]
    assert client.get("/api/v1/grievances", headers=owner).json() == []

    review = client.get(f"{BASE}/{draft_id}/preview", headers=owner).json()
    registered = confirm(client, owner, review["draft"], review["preview_token"])
    assert registered.status_code == 200
    result = registered.json()
    assert result["human_review_required"]
    reference = f"/api/v1/grievances/by-reference/{result['reference']}"
    assert client.get(reference, headers=owner).json()["id"] == result["id"]
    assert client.get(reference, headers=other).status_code == 404
    assert client.post(MESSAGES, headers=owner, json=message).json() == first.json()
    assert len(client.get("/api/v1/grievances", headers=owner).json()) == 1
