import shutil
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Response
from kombu.exceptions import OperationalError
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update

from app import local_models
from app.api.partition_samples import BROKER_DOWN
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.models import LocalEmbeddingModel
from app.pipeline_config import not_found
from app.worker import celery_app

router = APIRouter(tags=["local embedding models"])

# A queued or downloading row the worker has not touched for this long is dead (worker restart).
STALE = timedelta(seconds=300)
RUNNING = ("queued", "downloading")


class PreviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repo_id: str
    revision: str | None = None


class DownloadIn(PreviewIn):
    revision: str
    accept_license: bool = False


class ModelOut(BaseModel):
    id: str
    repo_id: str
    revision: str
    catalog_id: str
    dimensions: int
    max_input_tokens: int
    license: str | None
    size_bytes: int
    progress_bytes: int
    status: str
    error: dict | None
    created_at: datetime
    updated_at: datetime


def stale(row: LocalEmbeddingModel) -> bool:
    return row.status in RUNNING and datetime.now(UTC) - row.updated_at > STALE


def model_out(row: LocalEmbeddingModel) -> ModelOut:
    out = ModelOut.model_validate(row, from_attributes=True)
    if stale(row):
        message = "The download stopped (worker restarted). Download again."
        out.status, out.error = "failed", {"message": message, "correlation_id": None}
    return out


@router.get("/embeddings/models")
def list_models() -> list[ModelOut]:
    with session_scope() as session:
        rows = session.scalars(
            select(LocalEmbeddingModel).order_by(LocalEmbeddingModel.created_at)
        ).all()
        return [model_out(row) for row in rows]


@router.post("/embeddings/models")
def preview_model(body: PreviewIn) -> dict:
    return local_models.preview(body.repo_id, body.revision)


@router.post("/embeddings/models/download", status_code=202)
def download_model(body: DownloadIn) -> ModelOut:
    # Hub calls first; the write below is short and holds no transaction across them.
    info = local_models.preview(body.repo_id, body.revision)
    if info["license_needs_accept"] and not body.accept_license:
        raise ApiError(
            "license_not_accepted",
            f"The license is {info['license'] or 'unknown'}: accept it to download.",
            422,
        )

    def upsert(session) -> str:
        rows = session.scalars(select(LocalEmbeddingModel)).all()
        row = next(
            (
                r
                for r in rows
                if (r.repo_id, r.revision) == (body.repo_id, info["revision"])
            ),
            None,
        )
        if row and row.status != "failed" and not stale(row):
            raise ApiError(
                "model_exists", f"{body.repo_id} is already {row.status}.", 409
            )
        used = sum(r.size_bytes for r in rows if r is not row and r.status != "failed")
        local_models.check_limits(info["size_bytes"], used)
        fields = {
            k: info[k]
            for k in (
                "catalog_id",
                "dimensions",
                "max_input_tokens",
                "license",
                "query_prefix",
                "document_prefix",
            )
        }
        if row is None:
            row = LocalEmbeddingModel(repo_id=body.repo_id, revision=info["revision"])
            session.add(row)
        for key, value in fields.items():
            setattr(row, key, value)
        row.size_bytes, row.progress_bytes = info["size_bytes"], 0
        row.status, row.error, row.updated_at = "queued", None, datetime.now(UTC)
        session.flush()
        return row.id

    model_id = write_with_retry(upsert)
    try:
        celery_app.send_task("app.download_local_model", args=[model_id])
    except OperationalError:
        error = {
            "code": "broker_unavailable",
            "message": BROKER_DOWN,
            "correlation_id": None,
        }
        write_with_retry(
            lambda s: s.execute(
                update(LocalEmbeddingModel)
                .where(LocalEmbeddingModel.id == model_id)
                .values(status="failed", error=error)
            )
        )
        raise ApiError("broker_unavailable", BROKER_DOWN, 503) from None
    with session_scope() as session:
        return model_out(session.get(LocalEmbeddingModel, model_id))


@router.delete("/embeddings/models/{model_id}", status_code=204)
def delete_model(model_id: str) -> Response:
    def mark(session) -> tuple[str, str]:
        row = session.get(LocalEmbeddingModel, model_id)
        if row is None:
            raise not_found("Model")
        if row.status in RUNNING and not stale(row):
            raise ApiError(
                "model_busy", "Wait for the download to finish, then delete.", 409
            )
        row.status, row.updated_at = "deleting", datetime.now(UTC)
        return row.repo_id, row.revision

    repo_id, revision = write_with_retry(mark)
    shutil.rmtree(local_models.model_dir(repo_id, revision), ignore_errors=True)
    write_with_retry(lambda s: s.delete(s.get(LocalEmbeddingModel, model_id)))
    return Response(status_code=204)
