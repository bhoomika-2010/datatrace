"""Minimal, additive schema migration.

`Base.metadata.create_all` creates missing tables but never adds columns to
existing ones. This helper adds any model column that is missing from an
existing table (nullable / with server default), so existing databases keep
all their data while gaining the new versioning fields.
"""
from sqlalchemy import inspect, text

from .database import Base, engine
from . import models  # noqa: F401  (register models)


def _default_sql(column) -> str:
    default = column.default.arg if column.default is not None and not callable(column.default.arg) else None
    if default is None:
        return ""
    if isinstance(default, (int, float)):
        return f" DEFAULT {default}"
    return " DEFAULT '" + str(default).replace("'", "''") + "'"


def ensure_schema() -> list[str]:
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    added: list[str] = []
    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                continue
            existing = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing:
                    continue
                column_type = column.type.compile(dialect=engine.dialect)
                connection.execute(text(
                    f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {column_type}{_default_sql(column)}'
                ))
                added.append(f"{table.name}.{column.name}")
    return added


def reap_stale_jobs() -> int:
    """Mark executions that can never finish as failed (pre-versioning jobs left
    queued/running, or jobs whose worker died past the hard timeout)."""
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import select
    from .database import SessionLocal
    from .execution.queue import JOB_TIMEOUT_SECONDS
    from .models import ExecutionJob

    now = datetime.now(timezone.utc)
    reaped = 0
    with SessionLocal() as db:
        for job in db.scalars(select(ExecutionJob).where(ExecutionJob.status.in_(["queued", "running"]))):
            created = job.created_at if job.created_at.tzinfo else job.created_at.replace(tzinfo=timezone.utc)
            legacy = job.project_version_id is None and now - created > timedelta(hours=1)
            expired = now - created > timedelta(seconds=JOB_TIMEOUT_SECONDS + 600)
            if legacy or expired:
                job.status = "failed"
                job.error_message = (job.error_message or "") + ("Abandoned: legacy execution never completed" if legacy else "Worker lost: execution exceeded the hard timeout")
                job.completed_at = now
                reaped += 1
        db.commit()
    return reaped
