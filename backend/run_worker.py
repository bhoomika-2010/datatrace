"""Start the DataTrace execution worker (works on Windows, macOS and Linux).

    cd backend
    .venv\Scripts\python run_worker.py
"""
import os
import sys

from redis import Redis
from rq import Queue, SimpleWorker
from rq.timeouts import TimerDeathPenalty

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.execution.queue import QUEUE_NAME, REDIS_URL  # noqa: E402
from app.migrate import ensure_schema  # noqa: E402


class DataTraceWorker(SimpleWorker):
    # SIGALRM is unavailable on Windows; timer-based timeouts work everywhere.
    death_penalty_class = TimerDeathPenalty


if __name__ == "__main__":
    ensure_schema()
    connection = Redis.from_url(REDIS_URL)
    worker = DataTraceWorker([Queue(QUEUE_NAME, connection=connection)], connection=connection)
    print(f"DataTrace worker listening on '{QUEUE_NAME}' ({REDIS_URL})")
    worker.work(with_scheduler=False)
