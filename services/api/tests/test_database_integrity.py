import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import create_db_engine
from app.models import Department, Grievance, HistoricalGrievance


def test_constraints_and_rollback(tmp_path):
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'isolated.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        assert session.scalar(text("PRAGMA foreign_keys")) == 1
        session.rollback()
        session.add(Department(external_id="fictional", name="Fictional", source_payload={}))
        session.commit()
        session.add(Department(external_id="fictional", name="Duplicate", source_payload={}))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        session.add(
            HistoricalGrievance(
                external_id="H", category_id="missing", department_id="missing", source_payload={}
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        session.add(Grievance(reference=None, status="registered"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        assert session.query(HistoricalGrievance).count() == 0
        assert session.query(Grievance).count() == 0
    engine.dispose()
