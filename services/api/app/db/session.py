import sqlite3
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, ExceptionContext
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def _sqlite_foreign_key_error(context: ExceptionContext) -> IntegrityError | None:
    """SQLite 3.38.4 misreports foreign-key violations on INSERT ... RETURNING."""
    error = context.original_exception
    if (
        isinstance(error, sqlite3.OperationalError)
        and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_ERROR
        and str(error) == "FOREIGN KEY constraint failed"
        and " RETURNING " in (context.statement or "").upper()
    ):
        return IntegrityError(context.statement, context.parameters, error)
    return None


def create_db_engine(database_url: str) -> Engine:
    result = create_engine(database_url, future=True, pool_pre_ping=True, connect_args={"check_same_thread": False} if database_url.startswith("sqlite") else {})
    if database_url.startswith("sqlite"):
        if result.dialect.dbapi is sqlite3.dbapi2 and sqlite3.sqlite_version_info == (3, 38, 4):
            event.listen(result, "handle_error", _sqlite_foreign_key_error, retval=True)
        event.listen(result, "connect", lambda connection, _: (
            connection.execute("PRAGMA foreign_keys=ON"),
            connection.execute("PRAGMA journal_mode=WAL"),
            connection.execute("PRAGMA busy_timeout=5000"),
        ))
    return result


engine = create_db_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
