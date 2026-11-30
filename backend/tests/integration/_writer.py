"""Writer process for the concurrency tests: `_writer.py DB MODE [PREFIX COUNT]`.

Prints `ready`, waits for a line on stdin, then acts. Mode `insert` behaves like a Celery
pool child: it runs the `worker_process_init` handlers, then writes COUNT rows through
write_with_retry and prints the start and end times of its writes. Mode `hold` flushes
one row in an open transaction and blocks.
"""

import importlib
import os
import sys
import time
from datetime import UTC, datetime

from celery.signals import worker_process_init

from app.db import session_scope, write_with_retry
from app.models import KnowledgeBase, name_key


def _kb(name: str) -> KnowledgeBase:
    now = datetime.now(UTC)
    return KnowledgeBase(
        name=name, name_key=name_key(name), created_at=now, updated_at=now
    )


def main(mode: str, prefix: str = "w", count: int = 0) -> None:
    if mode == "hold":
        with session_scope(write=True) as session:
            session.add(_kb("partial"))
            session.flush()
            print("ready", flush=True)
            sys.stdin.readline()  # blocks until the test kills this process
        return
    importlib.import_module("app.worker")  # registers the worker_process_init handler
    worker_process_init.send(sender=None)
    print(
        "ready", flush=True
    )  # imports are slow; only the writes belong to the timed window
    sys.stdin.readline()
    start = time.time()
    for i in range(count):
        write_with_retry(lambda s, i=i: s.add(_kb(f"{prefix}-{i}")))
    print(start, time.time(), flush=True)


if __name__ == "__main__":
    os.environ["SQLITE_PATH"] = sys.argv[1]
    main(sys.argv[2], *sys.argv[3:4], *map(int, sys.argv[4:5]))
