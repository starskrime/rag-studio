"""S8: Celery 5.7 + redis-py + the product's celery_app settings (acks_late, reject_on_worker_lost, prefetch 1).

Run with `PYTHONPATH=/app REDIS_URL=redis://redis:6379/1 python s08_celery.py` inside the worker container. The same
file is the Celery app of the throw-away worker the driver starts (`celery -A s08_celery worker -Q s08`), on its own
Redis database and queue so the compose worker is never involved.
"""

import importlib.metadata as md
import os
import signal
import subprocess
import time
from urllib.parse import urlparse

import redis
from common import write_result
from kombu import Connection, Exchange, Queue

from app.worker import celery_app

TASK_SECONDS = 6
_url = urlparse(os.environ["REDIS_URL"])
# The driver flushes its database: never the product's (db 0) and never another host.
assert _url.hostname == "redis" and _url.path not in ("", "/", "/0"), (
    "REDIS_URL must be the compose redis on a spike database (/1 or /15)"
)
r = redis.Redis.from_url(os.environ["REDIS_URL"])


def record_run(key: str) -> None:
    r.rpush(f"{key}:start", os.getpid())
    time.sleep(TASK_SECONDS)  # the long task being killed
    r.rpush(f"{key}:done", os.getpid())


@celery_app.task(
    name="s08.requeued"
)  # inherits acks_late and reject_on_worker_lost from the product config
def requeued(key: str) -> None:
    record_run(key)


@celery_app.task(
    name="s08.lost", reject_on_worker_lost=False
)  # control: acks_late alone
def lost(key: str) -> None:
    record_run(key)


@celery_app.task(name="s08.roundtrip")
def roundtrip(key: str) -> None:
    r.set(key, "ran")


def wait_for(cond, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.1)
    return False


def start_worker() -> subprocess.Popen:
    worker = subprocess.Popen(
        [
            "celery",
            "-A",
            "s08_celery",
            "worker",
            "-Q",
            "s08",
            "-c",
            "1",
            "--loglevel=WARNING",
        ],
        env={**os.environ, "PYTHONPATH": f"/app:{os.getcwd()}"},
    )
    assert wait_for(lambda: celery_app.control.ping(timeout=0.5), 30), (
        "worker did not start"
    )
    return worker


def kill_mid_task(task, key: str, victim: str) -> dict:
    """Send a task, SIGKILL `victim` ('child' = the pool process running it, 'main' = the whole worker) mid-run."""
    worker = start_worker()
    task.apply_async(args=[key], queue="s08")
    assert wait_for(lambda: r.llen(f"{key}:start") == 1, 15)
    child = int(r.lindex(f"{key}:start", 0))
    killed_at = time.monotonic()
    os.kill(child if victim == "child" else worker.pid, signal.SIGKILL)
    if victim == "main":
        os.kill(child, signal.SIGKILL)
    redelivered = wait_for(lambda: r.llen(f"{key}:start") == 2, 20)
    redelivered_after_s = (
        round(time.monotonic() - killed_at, 2) if redelivered else None
    )
    finished = wait_for(lambda: r.llen(f"{key}:done") >= 1, TASK_SECONDS + 10)
    time.sleep(TASK_SECONDS)  # a duplicate completion would show up here
    out = {
        "starts": r.llen(f"{key}:start"),
        "completions": r.llen(f"{key}:done"),
        "redelivered_after_s": redelivered_after_s,
        "finished": finished,
        "queue_length_after": r.llen("s08"),
        "unacked_after": r.hlen("unacked"),
    }
    worker.terminate()
    worker.wait(30)
    return out


if __name__ == "__main__":
    r.flushdb()
    broker = Connection(os.environ["REDIS_URL"])
    queue = Queue("s08_kombu", Exchange("s08_kombu"), "s08_kombu")
    with broker.SimpleQueue(queue) as q:
        q.put({"hello": "kombu"})
        message = q.get(timeout=5)
        message.ack()  # an unacked message would sit in Redis's `unacked` hash and distort the counts below
        kombu_roundtrip = message.payload

    worker = start_worker()
    roundtrip.apply_async(args=["rt"], queue="s08")
    celery_roundtrip = wait_for(lambda: r.get("rt") == b"ran", 15)
    worker.terminate()
    worker.wait(30)

    result = {
        "versions": {
            p: md.version(p) for p in ("celery", "kombu", "redis", "billiard", "vine")
        },
        "redis_server": r.info("server")["redis_version"],
        "redis_ping": r.ping(),
        "kombu_roundtrip": kombu_roundtrip,
        "celery_task_roundtrip": celery_roundtrip,
        "conf": {
            k: celery_app.conf[k]
            for k in (
                "task_acks_late",
                "task_reject_on_worker_lost",
                "worker_prefetch_multiplier",
                "broker_transport_options",
            )
        },
    }
    result["child_killed_reject_on_worker_lost"] = kill_mid_task(requeued, "a", "child")
    r.flushdb()
    result["child_killed_acks_late_only"] = kill_mid_task(lost, "b", "child")
    r.flushdb()
    result["whole_worker_killed"] = kill_mid_task(requeued, "c", "main")
    r.flushdb()
    write_result("s08", result)
