"""Row locks for one coordinated operation per caller-owned root transaction."""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import (
    ActorAuthorizationVersion,
    Category,
    Grievance,
    GrievanceDraft,
    HistoricalApprovalRevision,
    QueryProjectionRevision,
    ReleaseDomain,
    ResolutionAttestation,
)

LOCK_ORDER = (
    ActorAuthorizationVersion,
    Grievance,
    GrievanceDraft,
    QueryProjectionRevision,
    Category,
    HistoricalApprovalRevision,
    ResolutionAttestation,
)

DATASETS = ("official_historical", "fictional_fixture")


def lock_domains(db: Session, datasets=DATASETS, *, shared=False):
    """First database locks in this operation. A domain also guards absent children."""
    tx = db.get_transaction()
    if tx is None or db.in_nested_transaction() or db.info.get("release_writer_tx") is tx:
        raise ValueError("One coordinated operation requires its own root transaction")
    if db.new or db.dirty or db.deleted:
        raise ValueError("Acquire domain locks before making changes")
    requested = set(datasets)
    if not requested or not requested.issubset(DATASETS):
        raise ValueError("Unknown release domain")
    db.info["release_writer_tx"] = tx
    db.info["release_lock_rank"] = -1
    rows = list(
        db.scalars(
            select(ReleaseDomain)
            .where(ReleaseDomain.dataset.in_(requested))
            .order_by(ReleaseDomain.id)
            .with_for_update(read=shared)
            .execution_options(populate_existing=True)
        )
    )
    if {row.dataset for row in rows} != requested:
        raise ValueError("Release domain unavailable")
    db.info["release_epochs"] = {} if shared else {row.id: row.epoch for row in rows}
    return rows


def lock_rows(db, model, *criteria, shared=False):
    """Caller selects classes in protocol order; order rows within each table by PK."""
    if db.get_transaction() is None or db.info.get("release_writer_tx") is not db.get_transaction():
        raise ValueError("Domain locks required")
    rank = LOCK_ORDER.index(model)
    if rank <= db.info["release_lock_rank"]:
        raise ValueError("Acquire each lock class once in protocol order")
    db.info["release_lock_rank"] = rank
    return list(
        db.scalars(
            select(model)
            .where(*criteria)
            .order_by(*model.__table__.primary_key.columns)
            .with_for_update(read=shared)
            .execution_options(populate_existing=True)
        )
    )


def actor_version(db, actor_id, *, shared=False):
    rows = lock_rows(
        db, ActorAuthorizationVersion, ActorAuthorizationVersion.actor_id == actor_id, shared=shared
    )
    if not rows:
        raise ValueError("Actor authorization version unavailable")
    return rows[0]


def advance_domains(db, rows):
    epochs = db.info.get("release_epochs", {})
    if (
        not rows
        or db.get_transaction() is None
        or db.info.get("release_writer_tx") is not db.get_transaction()
        or [row.id for row in rows] != list(epochs)
    ):
        raise ValueError("Advance all exclusively locked epochs once")
    for domain in rows:
        result = db.execute(
            update(ReleaseDomain)
            .where(ReleaseDomain.id == domain.id, ReleaseDomain.epoch == epochs[domain.id])
            .values(epoch=ReleaseDomain.epoch + 1)
        )
        if result.rowcount != 1:
            raise ValueError("Release epoch changed during write")
    db.info["release_epochs"] = {}
