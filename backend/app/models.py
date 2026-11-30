import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Dialect,
    ForeignKey,
    Index,
    MetaData,
    String,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    column_property,
    mapped_column,
    relationship,
)
from sqlalchemy.types import TypeDecorator


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def name_key(name: str) -> str:
    """The uniqueness key of a name; SQLite's lower() is ASCII-only, so it is done here."""
    return name.strip().casefold()


class UTCDateTime(TypeDecorator[datetime]):
    """Timestamps stored as UTC; SQLite drops the zone, so reads re-attach it."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect):
        if value is not None and value.tzinfo is None:
            raise ValueError("timestamps must be timezone-aware")
        return value and value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect):
        return value and value.replace(tzinfo=UTC)


def _new_id() -> str:
    return str(uuid.uuid4())


class KnowledgeBase(Base):
    __tablename__ = "knowledge_bases"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    name: Mapped[str] = mapped_column(String)
    name_key: Mapped[str] = mapped_column(String, unique=True)
    description: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("format IN ('pdf', 'docx', 'html', 'txt')", name="format"),
        CheckConstraint(
            "status IN ('uploaded', 'processing', 'ready', 'failed')", name="status"
        ),
        # Page count exists for PDF only.
        CheckConstraint(
            "(format = 'pdf') = (page_count IS NOT NULL)", name="page_count_pdf_only"
        ),
        UniqueConstraint(
            "knowledge_base_id", "checksum", name="uq_documents_kb_checksum"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    knowledge_base_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE")
    )
    filename: Mapped[str] = mapped_column(String)
    format: Mapped[str] = mapped_column(String)
    checksum: Mapped[str] = mapped_column(String)
    size_bytes: Mapped[int]
    page_count: Mapped[int | None]
    source_uri: Mapped[str | None] = mapped_column(String)
    file_path: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    active_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("document_versions.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)

    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document",
        foreign_keys="DocumentVersion.document_id",
        order_by="DocumentVersion.version_number",
        passive_deletes=True,
    )
    active_version: Mapped["DocumentVersion | None"] = relationship(
        foreign_keys=active_version_id, post_update=True
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('uploaded', 'processing', 'ready', 'failed')", name="status"
        ),
        UniqueConstraint(
            "document_id", "version_number", name="uq_document_versions_doc_number"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    version_number: Mapped[int]
    status: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)

    document: Mapped[Document] = relationship(
        back_populates="versions", foreign_keys=document_id
    )


_PURPOSES = "purpose IN ('search_text', 'query_rewrite', 'answer', 'eval_judge')"


class Prompt(Base):
    __tablename__ = "prompts"
    __table_args__ = (
        CheckConstraint(_PURPOSES, name="purpose"),
        UniqueConstraint("purpose", "name_key", name="uq_prompts_purpose_name_key"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    purpose: Mapped[str] = mapped_column(String)
    name: Mapped[str] = mapped_column(String)
    name_key: Mapped[str] = mapped_column(String)
    description: Mapped[str | None] = mapped_column(String)
    seed_key: Mapped[str | None] = mapped_column(String, unique=True)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class PromptVersion(Base):
    """Write-once: SQLite triggers (migration 0003) abort every UPDATE and DELETE."""

    __tablename__ = "prompt_versions"
    __table_args__ = (
        UniqueConstraint(
            "prompt_id", "revision", name="uq_prompt_versions_prompt_id_revision"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    prompt_id: Mapped[str] = mapped_column(
        ForeignKey("prompts.id", ondelete="RESTRICT"), index=True
    )
    revision: Mapped[int]
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("prompt_versions.id", ondelete="RESTRICT")
    )
    template: Mapped[dict] = mapped_column(JSON)
    variable_schema: Mapped[list[dict]] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String)
    note: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class PromptDefault(Base):
    __tablename__ = "prompt_defaults"
    __table_args__ = (CheckConstraint(_PURPOSES, name="purpose"),)

    purpose: Mapped[str] = mapped_column(String, primary_key=True)
    prompt_version_id: Mapped[str] = mapped_column(
        ForeignKey("prompt_versions.id", ondelete="RESTRICT")
    )
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)


class ConfigProfile(Base):
    __tablename__ = "config_profiles"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    name: Mapped[str] = mapped_column(String, unique=True)
    parent_profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("config_profiles.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class ConfigVersion(Base):
    """Write-once: SQLite triggers (migration 0004) abort every UPDATE, DELETE and replace."""

    __tablename__ = "config_versions"
    __table_args__ = (
        UniqueConstraint(
            "profile_id", "revision", name="uq_config_versions_profile_id_revision"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("config_profiles.id", ondelete="RESTRICT"), index=True
    )
    revision: Mapped[int]
    parent_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("config_versions.id", ondelete="RESTRICT")
    )
    effective: Mapped[dict] = mapped_column(JSON)
    hash: Mapped[str] = mapped_column(String)
    schema_version: Mapped[int]
    note: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class RunSnapshot(Base):
    """Write-once: SQLite triggers (migration 0004) abort every UPDATE, DELETE and replace."""

    __tablename__ = "run_snapshots"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('ingestion', 'retrieval', 'generation', 'judge')", name="kind"
        ),
        UniqueConstraint("kind", "hash", name="uq_run_snapshots_kind_hash"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    kind: Mapped[str] = mapped_column(String)
    canonical: Mapped[dict] = mapped_column(JSON)
    hash: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class PipelineRun(Base):
    """Mutable state: one run of one document version against one frozen snapshot."""

    __tablename__ = "pipeline_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'retrying', 'cancelled')",
            name="status",
        ),
        Index("ix_pipeline_runs_status_heartbeat_at", "status", "heartbeat_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    document_version_id: Mapped[str] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("run_snapshots.id", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(String)
    idempotency_key: Mapped[str] = mapped_column(String, unique=True)
    attempt: Mapped[int]
    cancel_requested: Mapped[bool] = mapped_column(Boolean, server_default="0")
    celery_task_id: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    error: Mapped[dict | None] = mapped_column(JSON)


class StageExecution(Base):
    """One attempt of one stage; a retry adds a row, so attempts stay inspectable."""

    __tablename__ = "stage_executions"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('upload', 'partition', 'chunk', 'classify', 'summarize', "
            "'prepare_documents', 'embed', 'index', 'validate')",
            name="stage",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'skipped', 'failed', "
            "'retrying', 'cancelled')",
            name="status",
        ),
        UniqueConstraint(
            "run_id",
            "stage",
            "attempt",
            name="uq_stage_executions_run_id_stage_attempt",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("pipeline_runs.id", ondelete="CASCADE"), index=True
    )
    stage: Mapped[str] = mapped_column(String)
    attempt: Mapped[int]
    status: Mapped[str] = mapped_column(String)
    counts: Mapped[dict | None] = mapped_column(JSON)
    artifact_refs: Mapped[list[dict] | None] = mapped_column(JSON)
    checkpoint: Mapped[dict | None] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    duration_ms: Mapped[int | None]
    error: Mapped[dict | None] = mapped_column(JSON)


class PipelineEvent(Base):
    """Append-only: SQLite triggers (migration 0005) abort every UPDATE and replace."""

    __tablename__ = "pipeline_events"
    __table_args__ = (
        UniqueConstraint(
            "run_id", "sequence", name="uq_pipeline_events_run_id_sequence"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("pipeline_runs.id", ondelete="CASCADE")
    )
    sequence: Mapped[int]
    event_type: Mapped[str] = mapped_column(String)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Outbox(Base):
    """A pending row means the run still needs a queue message (see the reconciler)."""

    __tablename__ = "outbox"
    __table_args__ = (CheckConstraint("status IN ('pending', 'sent')", name="status"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("pipeline_runs.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String)
    attempts: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


# Loaded with every knowledge base as one correlated count (no N+1 on the list route).
KnowledgeBase.document_count = column_property(
    select(func.count(Document.id))
    .where(Document.knowledge_base_id == KnowledgeBase.id)
    .scalar_subquery()
)


# The newest run of any version of a document, as two correlated scalars (no N+1 on lists).
_latest_run = (
    select(PipelineRun.id, PipelineRun.status)
    .join(DocumentVersion, DocumentVersion.id == PipelineRun.document_version_id)
    .where(DocumentVersion.document_id == Document.id)
    .order_by(PipelineRun.created_at.desc(), PipelineRun.id)
    .limit(1)
)
Document.latest_run_id = column_property(
    _latest_run.with_only_columns(PipelineRun.id).scalar_subquery()
)
Document.latest_run_status = column_property(
    _latest_run.with_only_columns(PipelineRun.status).scalar_subquery()
)


class Artifact(Base):
    """A file a stage produced for a document version; the stage owns every row of its run."""

    __tablename__ = "artifacts"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('raw_partition_json', 'elements_enriched', 'image', "
            "'table_image', 'formula_crop')",
            name="kind",
        ),
        Index("ix_artifacts_run_id_kind", "run_id", "kind"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("pipeline_runs.id", ondelete="CASCADE")
    )
    document_version_id: Mapped[str] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String)
    relative_path: Mapped[str] = mapped_column(String)
    mime: Mapped[str] = mapped_column(String)
    sha256: Mapped[str] = mapped_column(String)
    bytes: Mapped[int]
    width_px: Mapped[int | None]
    height_px: Mapped[int | None]
    page_number: Mapped[int | None]
    element_id: Mapped[str | None] = mapped_column(String)
    bbox_pts: Mapped[list | None] = mapped_column(JSON)
    provenance: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Chunk(Base):
    """One original chunk of a run; `classify` fills the nullable columns, nothing else changes."""

    __tablename__ = "chunks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('chunked', 'classified', 'skipped')", name="status"
        ),
        UniqueConstraint("run_id", "ordinal", name="uq_chunks_run_id_ordinal"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("pipeline_runs.id", ondelete="CASCADE"), index=True
    )
    document_version_id: Mapped[str] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    ordinal: Mapped[int]
    strategy: Mapped[str] = mapped_column(String)
    section_title: Mapped[str | None] = mapped_column(String)
    section_path: Mapped[list] = mapped_column(JSON)
    original_text: Mapped[str] = mapped_column(String)
    pages: Mapped[list] = mapped_column(JSON)
    page_start: Mapped[int | None]
    page_end: Mapped[int | None]
    source_elements: Mapped[list] = mapped_column(JSON)
    asset_refs: Mapped[list] = mapped_column(JSON)
    table_html: Mapped[str | None] = mapped_column(String)
    bboxes: Mapped[list] = mapped_column(JSON)
    association: Mapped[list] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String)
    params: Mapped[dict] = mapped_column(
        JSON
    )  # effective chunking parameters and library versions
    modalities: Mapped[list | None] = mapped_column(JSON)
    summarization_required: Mapped[bool | None]
    classification: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String)
    skip_reason: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class SearchRepresentationRow(Base):
    """The searchable text of one chunk and, for a model call, everything that produced it."""

    __tablename__ = "search_representations"
    __table_args__ = (
        CheckConstraint(
            "representation_type IN ('original_text', 'ai_search_text')",
            name="representation_type",
        ),
        CheckConstraint("status IN ('completed', 'skipped', 'failed')", name="status"),
        CheckConstraint(
            "skip_reason IS NULL OR skip_reason IN "
            "('text_only', 'empty', 'diagnostic_raw_text', 'diagnostic_no_text')",
            name="skip_reason",
        ),
        Index("ix_search_representations_run_id_status", "run_id", "status"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    chunk_id: Mapped[str] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), unique=True
    )
    run_id: Mapped[str] = mapped_column(
        ForeignKey("pipeline_runs.id", ondelete="CASCADE")
    )
    representation_type: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    skip_reason: Mapped[str | None] = mapped_column(String)
    search_text: Mapped[str | None] = mapped_column(String)
    formula_transcriptions: Mapped[list] = mapped_column(JSON)
    warnings: Mapped[list] = mapped_column(JSON)
    model: Mapped[str | None] = mapped_column(String)
    provider_model: Mapped[str | None] = mapped_column(String)
    prompt_version_id: Mapped[str | None] = mapped_column(String)
    prompt_hash: Mapped[str | None] = mapped_column(String)
    schema_version: Mapped[int]
    ai_input: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    ai_output: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    usage: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    duration_ms: Mapped[int | None]
    cost: Mapped[float | None]
    currency: Mapped[str | None] = mapped_column(String)
    cache_key: Mapped[str] = mapped_column(String, index=True)
    cache_hit: Mapped[bool] = mapped_column(Boolean, server_default="0")
    cache_source_id: Mapped[str | None] = mapped_column(String)  # no FK: see design 4
    attempt: Mapped[int]
    error: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    vector_id: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)
