"""Tests for persistent background scheduler and Railway initialization helpers."""

import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.gmail import GmailSettings
from app.core.whatsapp import WhatsAppSettings
from app.models import User
from app.models.integrations import IntegrationHealthRecord
from app.models.whatsapp import WhatsAppNotification


def test_scheduler_tick_recovers_stalled_jobs_and_records_heartbeat(tmp_path):
    from app.services.scheduler import run_scheduler_tick

    db_path = tmp_path / "sched.db"
    db_url = f"sqlite:///{db_path}"
    import os

    env = os.environ.copy()
    env["SAMADHAN_DATABASE_URL"] = db_url
    mig = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert mig.returncode == 0, mig.stderr

    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    now = int(time.time())
    stalled_id = str(uuid4())
    with Session(engine) as db:
        user = User(email="sched-user@example.com", password_hash="x", display_name="Sched User")
        db.add(user)
        db.flush()
        db.add(
            WhatsAppNotification(
                id=stalled_id,
                idempotency_key="sched-stalled-1",
                recipient_id=user.id,
                notification_type="registration_ack",
                channel="whatsapp",
                language="en",
                template_params=[],
                message_text="ack",
                scheduled_at=now - 400,
                status="processing",
                created_at=now - 400,
            )
        )
        db.commit()

        summary = run_scheduler_tick(
            db,
            cloud=WhatsAppSettings(enabled=False),
            gmail=GmailSettings(enabled=False),
            now=now,
        )
        assert summary["recovered_stalled"] == 1

        # Second tick is idempotent
        summary2 = run_scheduler_tick(
            db,
            cloud=WhatsAppSettings(enabled=False),
            gmail=GmailSettings(enabled=False),
            now=now + 10,
        )
        assert summary2["recovered_stalled"] == 0

        hb = db.get(IntegrationHealthRecord, "background_workers")
        assert hb is not None and hb.status == "healthy"
        assert db.get(WhatsAppNotification, stalled_id).status == "retry_scheduled"

    engine.dispose()


def test_railway_init_accounts_idempotent(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root))
    from scripts.railway_init import init_staff_accounts

    db_path = tmp_path / "init.db"
    db_url = f"sqlite:///{db_path}"
    import os

    env = os.environ.copy()
    env["SAMADHAN_DATABASE_URL"] = db_url
    mig = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert mig.returncode == 0, mig.stderr

    monkeypatch.setenv("SAMADHAN_ADMIN_EMAIL", "prod.admin@example.com")
    monkeypatch.setenv("SAMADHAN_ADMIN_PASSWORD", "Prod-Admin-Strong-2026!")

    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    with Session(engine) as db:
        first = init_staff_accounts(db)
        assert first == {"admin": "created"}
        second = init_staff_accounts(db)
        assert second == {"admin": "exists"}
        assert len(list(db.scalars(select(User).where(User.email == "prod.admin@example.com")))) == 1
    engine.dispose()
    assert settings.app_name
