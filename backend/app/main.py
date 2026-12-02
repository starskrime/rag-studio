import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.artifacts import router as artifacts_router
from app.api.chunk_preview import router as chunk_preview_router
from app.api.chunks import router as chunks_router
from app.api.config import router as config_router
from app.api.conversations import router as conversations_router
from app.api.documents import router as documents_router
from app.api.elements import router as elements_router
from app.api.evaluation_datasets import router as evaluation_datasets_router
from app.api.evaluation_metrics import router as evaluation_metrics_router
from app.api.experiments import router as experiments_router
from app.api.health import router as health_router
from app.api.index_variants import router as index_variants_router
from app.api.ingestion_matrix import router as ingestion_matrix_router
from app.api.knowledge_bases import router as knowledge_bases_router
from app.api.local_models import router as local_models_router
from app.api.overview import router as overview_router
from app.api.partition_samples import router as partition_samples_router
from app.api.prompts import router as prompts_router
from app.api.retrieval import router as retrieval_router
from app.api.runs import router as runs_router
from app.api.search_representations import router as search_representations_router
from app.api.settings import router as settings_router
from app.api.vectors import router as vectors_router
from app.chat import interrupt_streaming
from app.config import get_settings, log_startup_summary
from app.errors import install_error_handling
from app.experiments.run import reconcile_experiments
from app.ingestion.pipeline import reconcile
from app.limits import RateLimitMiddleware
from app.logging import configure_logging
from app.pipeline_config import seed_default_profile
from app.prompts import seed_prompts
from app.storage import sweep
from app.vector_store import drain_cleanup, reconcile_collections

settings = get_settings()
configure_logging(settings.log_level)


async def reconcile_forever() -> None:
    """Recover lost runs, stalled experiments and unsent outbox rows; the blocking pass runs in a thread."""
    while True:
        try:
            await asyncio.to_thread(reconcile)
            await asyncio.to_thread(reconcile_experiments)
            await asyncio.to_thread(reconcile_collections)
            await asyncio.to_thread(drain_cleanup)
        except Exception:  # a failed pass (database busy) must not end the loop
            logging.getLogger(__name__).exception("reconcile pass failed")
        await asyncio.sleep(settings.pipeline_reconcile_interval_s)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log_startup_summary(settings)
    sweep()
    interrupt_streaming()
    seed_prompts()
    seed_default_profile()
    reconciler = asyncio.create_task(reconcile_forever())
    yield
    reconciler.cancel()
    with suppress(asyncio.CancelledError):
        await reconciler


api = FastAPI(title="RAG Studio", lifespan=lifespan)
api.add_middleware(
    RateLimitMiddleware
)  # before the correlation middleware, so it runs inside it
install_error_handling(api)
api.include_router(health_router, prefix="/api/v1")
api.include_router(knowledge_bases_router, prefix="/api/v1")
api.include_router(documents_router, prefix="/api/v1")
api.include_router(prompts_router, prefix="/api/v1")
api.include_router(config_router, prefix="/api/v1")
api.include_router(runs_router, prefix="/api/v1")
api.include_router(artifacts_router, prefix="/api/v1")
api.include_router(chunk_preview_router, prefix="/api/v1")
api.include_router(partition_samples_router, prefix="/api/v1")
api.include_router(elements_router, prefix="/api/v1")
api.include_router(search_representations_router, prefix="/api/v1")
api.include_router(index_variants_router, prefix="/api/v1")
api.include_router(chunks_router, prefix="/api/v1")
api.include_router(overview_router, prefix="/api/v1")
api.include_router(settings_router, prefix="/api/v1")
api.include_router(vectors_router, prefix="/api/v1")
api.include_router(retrieval_router, prefix="/api/v1")
api.include_router(conversations_router, prefix="/api/v1")
api.include_router(evaluation_datasets_router, prefix="/api/v1")
api.include_router(ingestion_matrix_router, prefix="/api/v1")
api.include_router(experiments_router, prefix="/api/v1")
api.include_router(evaluation_metrics_router, prefix="/api/v1")
api.include_router(local_models_router, prefix="/api/v1")

# CORS wraps the whole FastAPI app, outside ServerErrorMiddleware, so 500 responses get
# CORS headers too (middleware added with add_middleware sits inside it).
app = CORSMiddleware(
    api,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Correlation-ID"],
)
