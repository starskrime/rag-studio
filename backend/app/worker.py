from celery import Celery

from app.config import get_settings

celery_app = Celery("app", broker=get_settings().redis_url, backend=None)
celery_app.conf.update(
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
    # Ack after the task so a crashed worker's job is redelivered.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Must exceed the longest task, or Redis redelivers it while it still runs (4h).
    broker_transport_options={"visibility_timeout": 14400},
)


@celery_app.task(name="app.ping")
def ping() -> str:
    return "pong"
