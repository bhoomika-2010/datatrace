"""Job dispatch: Redis/RQ when available, in-process thread as a fallback.

Start a worker (from the backend directory):
    .venv\Scripts\python run_worker.py
"""
import logging
import os
import threading

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
EXECUTION_MODE = os.getenv("EXECUTION_MODE", "auto")  # auto | queue | thread
QUEUE_NAME = os.getenv("EXECUTION_QUEUE", "datatrace-exec")
# Docker timeout (<=3600s) + image build headroom. Must exceed the container timeout.
JOB_TIMEOUT_SECONDS = int(os.getenv("EXECUTION_JOB_TIMEOUT", "5400"))

logger = logging.getLogger("datatrace.queue")


def get_queue():
    from redis import Redis
    from rq import Queue

    connection = Redis.from_url(REDIS_URL, socket_connect_timeout=2)
    connection.ping()
    return Queue(QUEUE_NAME, connection=connection)


def _has_live_worker(queue) -> bool:
    from rq import Worker

    try:
        return any(QUEUE_NAME in w.queue_names() for w in Worker.all(connection=queue.connection))
    except Exception:
        return False


def enqueue_execution(job_id: int) -> tuple[str, str]:
    """Returns (mode, queue_job_id)."""
    from .worker import process_execution_job

    if EXECUTION_MODE in ("auto", "queue"):
        try:
            queue = get_queue()
            if EXECUTION_MODE == "queue" or _has_live_worker(queue):
                job = queue.enqueue(process_execution_job, job_id, job_timeout=JOB_TIMEOUT_SECONDS, result_ttl=86400, failure_ttl=86400)
                return "queue", job.id
            logger.warning("No RQ worker listening on '%s'; running execution %s in-process", QUEUE_NAME, job_id)
        except Exception as error:
            if EXECUTION_MODE == "queue":
                raise
            logger.warning("Redis unavailable (%s); running execution %s in-process", error, job_id)
    thread = threading.Thread(target=process_execution_job, args=(job_id,), name=f"execution-{job_id}", daemon=True)
    thread.start()
    return "thread", f"thread-{job_id}"
