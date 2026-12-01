import json
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from kombu.exceptions import OperationalError
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update

from app.canonical import canonical_hash
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.ingestion.partition import partition_inputs
from app.models import DocumentVersion, PartitionSample
from app.pipeline_config import not_found, resolve_effective
from app.storage import sample_elements_file
from app.worker import celery_app

router = APIRouter(tags=["partition samples"])

BROKER_DOWN = "The job queue is unreachable. Check that Redis is up, then retry."
ELEMENT_ROWS = 8
TEXT_CHARS = 160


class SampleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_version_id: str
    config_version_id: str | None = None
    partition: dict | None = None
    visual_association: dict | None = None


class SampleOut(BaseModel):
    id: str
    document_version_id: str
    status: str
    pages_sampled: int | None
    page_count: int | None
    counts: dict | None
    error: dict | None
    created_at: datetime
    finished_at: datetime | None
    elements: list[dict]


def _expired() -> datetime:
    """A running row is trusted for one partition timeout: older than this, its worker is gone."""
    return datetime.now(UTC) - timedelta(seconds=get_settings().partition_timeout_s)


def read_sample(sample_id: str) -> SampleOut:
    """The row plus the first elements of its file; element text comes from the uploaded document: untrusted data."""
    with session_scope() as session:
        row = session.get(PartitionSample, sample_id)
        if row is None:
            raise not_found("The partition sample")
        elements = []
        if row.status == "completed":
            file = sample_elements_file(
                session.get(DocumentVersion, row.document_version_id), row.inputs_hash
            )
            elements = [
                {
                    "category": e["category"],
                    "page": e["page_number"],
                    "text": e["text"][:TEXT_CHARS],
                }
                for e in json.loads(file.read_text())["elements"][:ELEMENT_ROWS]
            ]
        fields = {k: getattr(row, k) for k in SampleOut.model_fields if k != "elements"}
        if row.status == "running" and row.created_at < _expired():
            # Its worker is gone: report it failed so the UI offers Retry (the POST re-enqueues it).
            fields["status"] = "failed"
            fields["error"] = {
                "code": "partition_timeout",
                "message": "The sample partition did not finish in time. Retry it.",
                "correlation_id": None,
            }
        return SampleOut(**fields, elements=elements)


@router.post("/partition-samples", status_code=202)
def start_sample(body: SampleIn) -> SampleOut:
    """Start (or return) the sample partition of a document's first pages for these partition settings."""
    with session_scope() as session:
        if session.get(DocumentVersion, body.document_version_id) is None:
            raise not_found("The document version")
        settings = partition_inputs(
            resolve_effective(
                session,
                body.config_version_id,
                {
                    "partition": body.partition,
                    "visual_association": body.visual_association,
                },
            )
        )
    inputs_hash = canonical_hash(settings)
    now, expired = datetime.now(UTC), _expired()

    def upsert(session) -> tuple[str, bool]:
        row = session.scalar(
            select(PartitionSample).where(
                PartitionSample.document_version_id == body.document_version_id,
                PartitionSample.inputs_hash == inputs_hash,
            )
        )
        if row is None:
            row = PartitionSample(
                document_version_id=body.document_version_id,
                inputs_hash=inputs_hash,
                settings=settings,
                status="running",
                created_at=now,
            )
            session.add(row)
        elif row.status == "failed" or (
            row.status == "running" and row.created_at < expired
        ):
            row.status, row.error, row.created_at, row.finished_at = (
                "running",
                None,
                now,
                None,
            )
        else:
            return row.id, False
        session.flush()
        return row.id, True

    sample_id, enqueue = write_with_retry(upsert)
    if enqueue:
        try:
            celery_app.send_task("app.sample_partition", args=[sample_id])
        except OperationalError:
            write_with_retry(
                lambda s: s.execute(
                    update(PartitionSample)
                    .where(PartitionSample.id == sample_id)
                    .values(
                        status="failed",
                        finished_at=datetime.now(UTC),
                        error={
                            "code": "broker_unavailable",
                            "message": BROKER_DOWN,
                            "correlation_id": None,
                        },
                    )
                )
            )
            raise ApiError(
                "broker_unavailable",
                BROKER_DOWN,
                503,
            ) from None
    return read_sample(sample_id)


@router.get("/partition-samples/{sample_id}")
def get_sample(sample_id: str) -> SampleOut:
    return read_sample(sample_id)
