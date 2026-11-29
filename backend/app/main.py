from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.config import get_settings, log_startup_summary
from app.errors import install_error_handling
from app.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log_startup_summary(settings)
    yield


app = FastAPI(title="openRag", lifespan=lifespan)
cors_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
install_error_handling(app, cors_origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Correlation-ID"],
)
app.include_router(health_router, prefix="/api/v1")
