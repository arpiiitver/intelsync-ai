"""The research queue: rows in `jobs`, claimed one at a time by workers."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Job, JobStatus

STALLED_AFTER = timedelta(minutes=15)
MAX_ATTEMPTS = 2


def enqueue(db: Session, company_id: UUID, requested_by: UUID | None = None) -> UUID | None:
    """Queue research. Returns None if the company already has an unfinished job."""
    return db.scalar(
        insert(Job)
        .values(company_id=company_id, requested_by=requested_by)
        .on_conflict_do_nothing(
            index_elements=[Job.company_id],
            index_where=Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
        )
        .returning(Job.id)
    )


def claim(db: Session) -> Job | None:
    """Take the oldest waiting job. SKIP LOCKED keeps two workers off the same one."""
    job = db.scalar(
        select(Job)
        .where(Job.status == JobStatus.QUEUED)
        .order_by(Job.requested_by.is_(None), Job.created_at)  # people before the schedule
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job:
        now = datetime.now(UTC)
        job.status, job.started_at, job.heartbeat_at = JobStatus.RUNNING, now, now
        job.attempts += 1
        job.log = []
        db.commit()
    return job


def recover_stalled(db: Session) -> None:
    """Retry jobs whose worker died, and give up on ones that keep dying."""
    cutoff = datetime.now(UTC) - STALLED_AFTER
    stalled = (
        Job.status == JobStatus.RUNNING,
        or_(Job.heartbeat_at.is_(None), Job.heartbeat_at < cutoff),
    )
    db.execute(
        update(Job)
        .where(*stalled, Job.attempts >= MAX_ATTEMPTS)
        .values(
            status=JobStatus.FAILED,
            stage=None,
            finished_at=datetime.now(UTC),
            error="Research stopped unexpectedly twice.",
        )
    )
    db.execute(update(Job).where(*stalled).values(status=JobStatus.QUEUED, stage=None))
    db.commit()


def beat(db: Session, job_ids: list[UUID]) -> None:
    """Show that these jobs are still being worked on."""
    db.execute(
        update(Job)
        .where(Job.id.in_(job_ids), Job.status == JobStatus.RUNNING)
        .values(heartbeat_at=datetime.now(UTC))
    )
    db.commit()
