"""Writer process for the concurrency tests: `_writer.py DB MODE [PREFIX COUNT]`.

Prints `ready`, waits for a line on stdin, then acts. Mode `insert` writes COUNT rows
through write_with_retry; mode `hold` flushes one row in an open transaction and blocks.
"""

import os
import sys

from app.db import session_scope, write_with_retry
from app.models import KnowledgeBase, name_key


def _kb(name: str) -> KnowledgeBase:
    return KnowledgeBase(name=name, name_key=name_key(name))


def main(mode: str, prefix: str = "w", count: int = 0) -> None:
    if mode == "hold":
        with session_scope(write=True) as session:
            session.add(_kb("partial"))
            session.flush()
            print("ready", flush=True)
            sys.stdin.readline()  # blocks until the test kills this process
        return
    print("ready", flush=True)
    sys.stdin.readline()
    for i in range(count):
        write_with_retry(lambda s, i=i: s.add(_kb(f"{prefix}-{i}")))


if __name__ == "__main__":
    os.environ["SQLITE_PATH"] = sys.argv[1]
    main(sys.argv[2], *sys.argv[3:4], *map(int, sys.argv[4:5]))
