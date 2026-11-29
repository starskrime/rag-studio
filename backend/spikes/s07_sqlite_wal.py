"""S7: SQLite WAL contention between OS processes writing one database file.

`python s07_sqlite_wal.py <directory> <leg label>`: the directory decides which filesystem is measured (the compose
volume at /data, or a macOS bind mount under /repo). Each writer is its own process with its own connection.
"""

import itertools
import multiprocessing as mp
import sqlite3
import statistics
import sys
import time
from pathlib import Path

from common import measure, write_result

BUSY_MS = (5000, 30000)
BEGINS = (
    "BEGIN IMMEDIATE",
    "BEGIN",
)  # BEGIN = deferred: reads first, then upgrades to a write
WRITERS = (2, 4, 8)
# (rows per transaction, seconds the write lock is held after the inserts, transactions per writer)
SHORT = (1, 0.0, 300)  # an API request: one row
LONG = (
    100,
    1.0,
    3,
)  # a worker stage: a batch while it does other work inside the transaction


def writer(db, busy_ms, begin, spec, barrier, results):
    rows, hold_s, txns = spec
    con = sqlite3.connect(db, timeout=busy_ms / 1000, isolation_level=None)
    con.execute("PRAGMA synchronous=NORMAL")
    locked, committed, latencies = 0, 0, []
    barrier.wait()
    for _ in range(txns):
        start = time.perf_counter()
        try:
            con.execute(begin)
            con.execute(
                "SELECT count(*) FROM t"
            ).fetchone()  # read first, as an ORM session does
            con.executemany("INSERT INTO t(v) VALUES (?)", [("x" * 100,)] * rows)
            time.sleep(hold_s)
            con.execute("COMMIT")
            committed += rows
        except sqlite3.OperationalError as e:
            if "database is locked" not in str(e):
                raise
            locked += 1
            if con.in_transaction:  # a failed BEGIN IMMEDIATE never opened one
                con.execute("ROLLBACK")
        latencies.append(time.perf_counter() - start)
    results.put(
        {"spec": spec, "locked": locked, "committed": committed, "latencies": latencies}
    )


def run_cell(directory: Path, busy_ms: int, begin: str, specs: list) -> dict:
    db = directory / "s07.db"
    for f in directory.glob("s07.db*"):
        f.unlink()
    con = sqlite3.connect(db)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE t(id INTEGER PRIMARY KEY, v TEXT)")
    con.commit()
    con.close()

    ctx = mp.get_context("spawn")
    barrier, results = ctx.Barrier(len(specs)), ctx.Queue()
    procs = [
        ctx.Process(target=writer, args=(db, busy_ms, begin, spec, barrier, results))
        for spec in specs
    ]
    with measure() as m:
        for p in procs:
            p.start()
        done = [results.get() for _ in procs]
        for p in procs:
            p.join()

    def role(spec) -> dict:
        mine = [d for d in done if d["spec"] == spec]
        lat = sorted(x for d in mine for x in d["latencies"])
        return {
            "writers": len(mine),
            "locked": sum(d["locked"] for d in mine),
            "transactions": len(lat),
            "p50_ms": round(statistics.median(lat) * 1000, 1),
            "p99_ms": round(lat[int(len(lat) * 0.99)] * 1000, 1),
            "max_ms": round(lat[-1] * 1000, 1),
        }

    committed = sum(d["committed"] for d in done)
    return {
        "busy_timeout_ms": busy_ms,
        "begin": begin,
        "roles": {str(spec): role(spec) for spec in dict.fromkeys(specs)},
        "locked_total": sum(d["locked"] for d in done),
        "rows_committed": committed,
        "rows_expected": sum(s[0] * s[2] for s in specs),
        "wall_s": m["wall_s"],
        "rows_per_s": round(committed / m["wall_s"]),
    }


if __name__ == "__main__":  # spawned writers re-import this module
    directory, leg = Path(sys.argv[1]), sys.argv[2]
    directory.mkdir(parents=True, exist_ok=True)
    cells = []
    for busy_ms, begin, n in itertools.product(BUSY_MS, BEGINS, WRITERS):
        for kind, spec in (("short", SHORT), ("long", LONG)):
            cells.append(
                {
                    "kind": kind,
                    "n": n,
                    **run_cell(directory, busy_ms, begin, [spec] * n),
                }
            )
    for busy_ms, begin in itertools.product(
        BUSY_MS, BEGINS
    ):  # one worker holding the lock, three API writers
        cells.append(
            {
                "kind": "mixed",
                "n": 4,
                **run_cell(directory, busy_ms, begin, [LONG] + [SHORT] * 3),
            }
        )
    for f in directory.glob("s07.db*"):
        f.unlink()
    write_result(
        f"s07-{leg}",
        {
            "directory": str(directory),
            "specs": {"short": SHORT, "long": LONG},
            "cells": cells,
        },
    )
