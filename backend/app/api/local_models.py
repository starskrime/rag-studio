import re
import shutil
from datetime import UTC, datetime, timedelta

import openai
from fastapi import APIRouter, Response
from kombu.exceptions import OperationalError
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import or_, select, update

from app import local_models
from app.ai import connection_error, embedding_model
from app.api.partition_samples import BROKER_DOWN
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.models import (
    EmbeddingConnection,
    IndexVariant,
    KnowledgeBase,
    LocalEmbeddingModel,
)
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
    variants: list[dict] = []
    needs_gguf: bool = False


def stale(row: LocalEmbeddingModel) -> bool:
    return row.status in RUNNING and datetime.now(UTC) - row.updated_at > STALE


def model_out(row: LocalEmbeddingModel) -> ModelOut:
    out = ModelOut.model_validate(row, from_attributes=True)
    if stale(row):
        message = "The download stopped (worker restarted). Download again."
        out.status, out.error = "failed", {"message": message, "correlation_id": None}
    out.needs_gguf = row.status == "ready" and local_models.needs_gguf(
        row.repo_id, row.revision
    )
    return out


def in_use(session, catalog_id: str | None = None):
    """Live index variants built with a local model or a connection (purged ones no longer need it)."""
    query = (
        select(IndexVariant, KnowledgeBase.name)
        .join(KnowledgeBase)
        .where(
            or_(
                IndexVariant.embedding_model.startswith("hf:"),
                IndexVariant.embedding_model.startswith("conn:"),
            ),
            IndexVariant.status != "purged",
        )
        .order_by(KnowledgeBase.name, IndexVariant.revision)
    )
    if catalog_id:
        query = query.where(IndexVariant.embedding_model == catalog_id)
    return session.execute(query).all()


@router.get("/embeddings/models")
def list_models() -> list[ModelOut]:
    with session_scope() as session:
        rows = session.scalars(
            select(LocalEmbeddingModel).order_by(LocalEmbeddingModel.created_at)
        ).all()
        return with_variants(session, {row.catalog_id: model_out(row) for row in rows})


def with_variants(session, outs: dict) -> list:
    """The outs (keyed by catalog id) with the live index variants that use each one."""
    for variant, kb_name in in_use(session):
        if out := outs.get(variant.embedding_model):
            out.variants.append(
                {
                    "id": variant.id,
                    "knowledge_base_id": variant.knowledge_base_id,
                    "knowledge_base": kb_name,
                    "revision": variant.revision,
                }
            )
    return list(outs.values())


@router.get("/embeddings/runtime")
def runtime() -> dict:
    """Which downloaded models the llama.cpp router serves now; nothing is stored, so it cannot drift."""
    served = local_models.served_models()
    with session_scope() as session:
        rows = session.execute(
            select(
                LocalEmbeddingModel.catalog_id,
                LocalEmbeddingModel.repo_id,
                LocalEmbeddingModel.revision,
            ).where(LocalEmbeddingModel.status == "ready")
        ).all()
    return {
        "reachable": served is not None,
        "catalog_ids": [
            catalog_id
            for catalog_id, repo_id, revision in rows
            if local_models.model_dir(repo_id, revision).name in (served or {})
        ],
        "needs_gguf": [
            catalog_id
            for catalog_id, repo_id, revision in rows
            if local_models.needs_gguf(repo_id, revision)
        ],
    }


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
        if in_use(session, row.catalog_id):
            raise ApiError(
                "model_in_use",
                "An index uses this model. Purge that index, then delete.",
                409,
            )
        row.status, row.updated_at = "deleting", datetime.now(UTC)
        return row.repo_id, row.revision

    repo_id, revision = write_with_retry(mark)
    shutil.rmtree(local_models.model_dir(repo_id, revision), ignore_errors=True)
    write_with_retry(lambda s: s.delete(s.get(LocalEmbeddingModel, model_id)))
    return Response(status_code=204)


class ConnectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    base_url: str = Field(pattern=r"^https?://\S+$")
    model: str = Field(min_length=1)
    api_key: str = ""

    @field_validator("base_url")
    @classmethod
    def no_credentials(cls, value: str) -> str:
        # base_url is returned by the API and snapshotted. A regex, because urlsplit errors echo the host part.
        if re.search(r"^https?://[^/]*@|[?#]", value):
            raise ValueError(
                "The URL must not contain credentials, a query string or a fragment. Put the key in the API key field."
            )
        return value


class ConnectionOut(BaseModel):
    name: str
    base_url: str
    model: str
    dimensions: int
    max_input_tokens: int
    created_at: datetime
    key_set: bool
    variants: list[dict] = []


def connection_out(row: EmbeddingConnection) -> ConnectionOut:
    return ConnectionOut(
        **{
            f: getattr(row, f)
            for f in ConnectionOut.model_fields
            if f not in ("variants", "key_set")
        }
        | {"key_set": bool(row.api_key)}
    )


def probe(row: EmbeddingConnection) -> int:
    """Embed one string through the connection: its dimension, or an actionable 422."""
    client = embedding_model(
        f"conn:{row.name}",
        None,
        batch_size=1,
        timeout_s=30,
        max_retries=0,
        connection=row,
    )
    try:
        return len(client.embed_query("ping"))
    except openai.OpenAIError as exc:
        if not (error := connection_error(exc)):
            raise
        raise ApiError(*error, 422) from None


@router.get("/embeddings/connections")
def list_connections() -> list[ConnectionOut]:
    with session_scope() as session:
        rows = session.scalars(
            select(EmbeddingConnection).order_by(EmbeddingConnection.created_at)
        ).all()
        return with_variants(
            session, {f"conn:{r.name}": connection_out(r) for r in rows}
        )


@router.post("/embeddings/connections", status_code=201)
def add_connection(body: ConnectionIn) -> ConnectionOut:
    row = EmbeddingConnection(**body.model_dump(), dimensions=0)
    row.dimensions = probe(row)  # outside any transaction: a network call

    def insert(session) -> ConnectionOut:
        if session.get(EmbeddingConnection, row.name):
            raise ApiError(
                "connection_exists", "A connection with this name exists.", 409
            )
        session.add(row)
        session.flush()
        return connection_out(row)

    return write_with_retry(insert)


@router.post("/embeddings/connections/{name}/test")
def test_connection(name: str) -> dict:
    with session_scope() as session:
        row = session.get(EmbeddingConnection, name)
        if row is None:
            raise not_found("Connection")
    return {"dimensions": probe(row)}


@router.delete("/embeddings/connections/{name}", status_code=204)
def delete_connection(name: str) -> Response:
    def remove(session) -> None:
        row = session.get(EmbeddingConnection, name)
        if row is None:
            raise not_found("Connection")
        if in_use(session, f"conn:{name}"):
            raise ApiError(
                "model_in_use",
                "An index uses this connection. Purge that index, then delete.",
                409,
            )
        session.delete(row)

    write_with_retry(remove)
    return Response(status_code=204)
