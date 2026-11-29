from celery import Celery
from celery.signals import setup_logging

from app.config import get_settings
from app.logging import configure_logging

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


# Connecting any handler stops Celery from hijacking the root logger.
@setup_logging.connect
def _configure_worker_logging(**_):
    configure_logging(get_settings().log_level)


@celery_app.task(name="app.ping")
def ping() -> str:
    return "pong"
