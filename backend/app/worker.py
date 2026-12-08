import logging

from celery import Celery
from celery.signals import setup_logging, worker_process_init, worker_ready

from app.config import get_settings
from app.db import dispose_engine
from app.logging import configure_logging
from app.vector_store import reconcile_collections

_settings = get_settings()
celery_app = Celery("app", broker=_settings.redis_url, backend=None)
celery_app.conf.update(
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
    # Ack after the task so a crashed worker's job is redelivered.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_time_limit=_settings.pipeline_max_run_s,
    task_soft_time_limit=_settings.pipeline_max_run_s - 60,
    # With Redis down a publish fails in a few seconds, so the API can still answer 202.
    broker_connection_timeout=2,
    task_publish_retry_policy={
        "max_retries": 2,
        "interval_start": 0,
        "interval_step": 0.5,
        "interval_max": 1,
    },
    broker_transport_options={
        "visibility_timeout": _settings.celery_visibility_timeout_s,
        "socket_connect_timeout": 2,
    },
)


# Connecting any handler stops Celery from hijacking the root logger.
@setup_logging.connect
def _configure_worker_logging(**_):
    configure_logging(get_settings().log_level)


# A forked child must not reuse SQLite connections opened by its parent.
@worker_process_init.connect
def _drop_inherited_connections(**_):
    dispose_engine()


# Collections left by a crash or a deleted knowledge base are cleaned when a worker starts.
@worker_ready.connect
def _reconcile_collections(**_):
    try:
        reconcile_collections()
    except Exception:  # a failed pass (Chroma not up yet) must not stop the worker
        logging.getLogger(__name__).exception("collection reconcile failed")


@celery_app.task(name="app.ping")
def ping() -> str:
    return "pong"


@celery_app.task(name="app.run_pipeline")
def run_pipeline(run_id: str) -> None:
    # Imported here because pipeline.py imports celery_app from this module.
    from app.ingestion.pipeline import run_pipeline_task

    run_pipeline_task(run_id)


@celery_app.task(name="app.sample_partition")
def sample_partition(sample_id: str) -> None:
    from app.ingestion.partition import sample_partition as run_sample

    run_sample(sample_id)


@celery_app.task(name="app.run_experiment")
def run_experiment(experiment_id: str) -> None:
    from app.experiments.run import run_experiment_task

    run_experiment_task(experiment_id)


@celery_app.task(name="app.run_judge")
def run_judge(experiment_id: str) -> None:
    from app.evaluation.judge import run_judge_task

    run_judge_task(experiment_id)


@celery_app.task(name="app.download_local_model")
def download_local_model(model_id: str) -> None:
    from app.local_models import download_model

    download_model(model_id)
