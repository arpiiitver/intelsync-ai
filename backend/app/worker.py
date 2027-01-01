"""Background worker: python -m app.worker

Run as many of these as you like; they share the queue in the database.
"""

import logging
import signal
import threading
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.jobs import beat, claim, enqueue_due, recover_stalled
from app.models import Company
from app.research.pipeline import Research
from app.research.web import Crawler

log = logging.getLogger("app.worker")
IDLE_SECONDS = 2
UPKEEP_SECONDS = 60
_active: set[UUID] = set()  # jobs this process is working on


def work_once() -> bool:
    """Run one job. Returns False if there was nothing to do."""
    with Session(get_engine(), expire_on_commit=False) as db:
        job = claim(db)
        if job is None:
            return False
        company = db.get_one(Company, job.company_id)
        log.info("Researching %s", company.id)
        _active.add(job.id)
        try:
            with Crawler() as crawler:
                Research(db, job, company, crawler).run()
        finally:
            _active.discard(job.id)
        log.info("Finished %s: %s", company.id, job.status)
        return True


def _work(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            if work_once():
                continue
        except Exception:
            log.exception("Worker error")  # the job is retried once its heartbeat goes stale
        stop.wait(IDLE_SECONDS)


def upkeep() -> None:
    with Session(get_engine()) as db:
        beat(db, list(_active))
        recover_stalled(db)
        if queued := enqueue_due(db):
            log.info("Queued %d companies for a re-check", queued)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its info lines include full addresses
    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())
    threads = [
        threading.Thread(target=_work, args=(stop,)) for _ in range(get_settings().worker_threads)
    ]
    for thread in threads:
        thread.start()
    log.info("Worker ready with %d threads", len(threads))
    while not stop.is_set():
        try:
            upkeep()
        except Exception:
            log.exception("Upkeep failed")
        # Short waits keep Ctrl+C responsive on Windows.
        for _ in range(UPKEEP_SECONDS):
            if stop.wait(1):
                break
    log.info("Stopping after the current jobs finish")
    for thread in threads:
        thread.join()


if __name__ == "__main__":
    main()
