"""The optional native pilot accepts a single fictional fixture. No model runs here."""

from pathlib import Path
from types import SimpleNamespace

from test_casework import lab  # noqa: F401


def test_native_pilot_scope(lab, monkeypatch):  # noqa: F811
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[3] / "apps/officer-portal/dev")
    )
    import native_model_pilot as pilot

    lab.c.app.include_router(pilot.router, prefix="/api/v1")
    base = "/api/v1/local-model-pilot/"
    payload = {"fixture": "approved-pipe-sentence", "consent": "explicit"}
    assert lab.c.post(base + "speech", json=payload).status_code == 401
    monkeypatch.delenv("SAMADHAN_NATIVE_FIXTURE_PILOT", raising=False)
    assert lab.c.post(base + "speech", json=payload, headers=lab.owner).status_code == 403
    monkeypatch.setenv("SAMADHAN_NATIVE_FIXTURE_PILOT", "approved")
    assert lab.c.post(base + "intake", json=payload, headers=lab.owner).status_code == 403
    assert (
        lab.c.post(
            base + "speech", json={**payload, "text": "outside scope"}, headers=lab.owner
        ).status_code
        == 422
    )
    assert (
        lab.c.post(
            base + "speech", json={"fixture": payload["fixture"]}, headers=lab.owner
        ).status_code
        == 422
    )
    monkeypatch.setattr(pilot.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    called = []

    def intercepted(args, **kw):
        called.append(args[-1])
        return SimpleNamespace(returncode=0, stdout=b'{"test_transport":true}')

    monkeypatch.setattr(pilot.subprocess, "run", intercepted)
    monkeypatch.setattr(pilot, "last_run", 0)
    assert lab.c.post(base + "intake", json=payload, headers=lab.staff).status_code == 200
    assert lab.c.post(base + "speech", json=payload, headers=lab.owner).status_code == 429
    monkeypatch.setattr(pilot, "last_run", 0)
    assert lab.c.post(base + "speech", json=payload, headers=lab.owner).status_code == 200
    assert called == ["intake", "speech"]
