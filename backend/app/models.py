import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Dialect,
    Float,
    ForeignKey,
    Index,
    LargeBinary,
    MetaData,
    String,
    UniqueConstraint,
    func,
    select,
    text,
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


class PartitionSample(Base):
    """A real partition of a document's first pages for one set of partition inputs (setup preview, not a run)."""

    __tablename__ = "partition_samples"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'completed', 'failed')", name="status"),
        UniqueConstraint("document_version_id", "inputs_hash"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    document_version_id: Mapped[str] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE")
    )
    inputs_hash: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    settings: Mapped[dict] = mapped_column(JSON)
    pages_sampled: Mapped[int | None]
    page_count: Mapped[int | None]
    counts: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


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


class IndexVariant(Base):
    """One immutable searchable index: a Chroma collection built from one snapshot and one set of documents."""

    __tablename__ = "index_variants"
    __table_args__ = (
        CheckConstraint(
            "status IN ('building', 'ready', 'failed', 'purged')", name="status"
        ),
        UniqueConstraint("knowledge_base_id", "revision"),
        Index(
            "uq_index_variants_building",
            "knowledge_base_id",
            "index_variant_key",
            unique=True,
            sqlite_where=text("status = 'building'"),
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    knowledge_base_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE")
    )
    index_variant_key: Mapped[str] = mapped_column(String)
    revision: Mapped[int]
    diagnostic: Mapped[bool] = mapped_column(Boolean, server_default="0")
    ingestion_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("run_snapshots.id", ondelete="RESTRICT")
    )
    created_by_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("pipeline_runs.id", ondelete="SET NULL"), unique=True
    )
    base_variant_id: Mapped[str | None] = mapped_column(
        ForeignKey("index_variants.id", ondelete="SET NULL")
    )
    source_manifest: Mapped[list] = mapped_column(JSON)
    source_manifest_hash: Mapped[str] = mapped_column(String)
    collection_name: Mapped[str] = mapped_column(String, unique=True)
    status: Mapped[str] = mapped_column(String)
    embedding_model: Mapped[str] = mapped_column(String)
    embedding_dimensions: Mapped[int]
    distance_metric: Mapped[str] = mapped_column(String)
    embedding_params: Mapped[dict] = mapped_column(JSON)
    usage: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    validation_report: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    purged_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class IndexVariantDocument(Base):
    """Lineage: which document version (and which run's chunks) a variant holds."""

    __tablename__ = "index_variant_documents"

    variant_id: Mapped[str] = mapped_column(
        ForeignKey("index_variants.id", ondelete="CASCADE"), primary_key=True
    )
    # plain strings, no FKs: deleting a document must keep this row (with removed_at set)
    document_version_id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(String)
    removed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class IndexRecord(Base):
    """One chunk's Document and vector, kept in SQLite so a variant can be rebuilt without re-embedding."""

    __tablename__ = "index_records"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'indexed', 'skipped', 'failed')", name="status"
        ),
    )

    run_id: Mapped[str] = mapped_column(
        ForeignKey("pipeline_runs.id", ondelete="CASCADE"), primary_key=True
    )
    chunk_id: Mapped[str] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String)
    reason: Mapped[str | None] = mapped_column(String)
    representation_type: Mapped[str | None] = mapped_column(String)
    document_json: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    embedding_input_hash: Mapped[str | None] = mapped_column(String, index=True)
    token_estimate: Mapped[int | None]
    vector: Mapped[bytes | None] = mapped_column(LargeBinary)  # float32
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class KbChatSelection(Base):
    """The variant chat searches for a knowledge base."""

    __tablename__ = "kb_chat_selection"
    __table_args__ = (
        CheckConstraint("selected_by IN ('auto', 'user')", name="selected_by"),
    )

    knowledge_base_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"), primary_key=True
    )
    index_variant_id: Mapped[str] = mapped_column(
        ForeignKey("index_variants.id", ondelete="CASCADE")
    )
    selected_by: Mapped[str] = mapped_column(String)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)


class VectorCleanupTask(Base):
    """A Chroma delete that must survive a crash: retried until done."""

    __tablename__ = "vector_cleanup_tasks"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'done', 'failed')", name="status"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    collection_name: Mapped[str] = mapped_column(String)
    where_json: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    status: Mapped[str] = mapped_column(String)
    attempts: Mapped[int]
    last_error: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)


class RetrievalRun(Base):
    """One retrieval execution: the query, every candidate with its distance, the sources sent, and the effective config."""

    __tablename__ = "retrieval_runs"
    __table_args__ = (
        CheckConstraint(
            "rewrite_status IN ('disabled', 'no_history', 'rewritten', 'failed_fallback')",
            name="rewrite_status",
        ),
        CheckConstraint("status IN ('completed', 'failed')", name="status"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    # No FK: `messages` belongs to T15, whose migration may add it. SQLite UNIQUE allows many NULLs.
    message_id: Mapped[str | None] = mapped_column(String, unique=True, index=True)
    knowledge_base_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    index_variant_id: Mapped[str] = mapped_column(
        ForeignKey("index_variants.id", ondelete="CASCADE")
    )
    query: Mapped[str] = mapped_column(String)
    rewritten_query: Mapped[str | None] = mapped_column(String)
    rewrite_status: Mapped[str] = mapped_column(String)
    rewrite_prompt_version_id: Mapped[str | None] = mapped_column(String)
    rewrite_usage: Mapped[dict | None] = mapped_column(JSON)
    embedding_model: Mapped[str] = mapped_column(String)
    embedding_tokens_estimated: Mapped[int]
    metric: Mapped[dict] = mapped_column(JSON)
    top_k: Mapped[int]
    score_threshold: Mapped[float | None]
    candidates: Mapped[list] = mapped_column(JSON)
    selected_sources: Mapped[list] = mapped_column(JSON)
    budgets: Mapped[dict] = mapped_column(JSON)
    metrics: Mapped[dict] = mapped_column(JSON)
    config: Mapped[dict] = mapped_column(JSON)
    retrieval_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("run_snapshots.id", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(String)
    error: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)


class Conversation(Base):
    """A chat thread pinned to one index variant for its whole life."""

    __tablename__ = "conversations"
    __table_args__ = (
        Index(
            "ix_conversations_knowledge_base_id_updated_at",
            "knowledge_base_id",
            "updated_at",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    knowledge_base_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE")
    )
    index_variant_id: Mapped[str] = mapped_column(
        ForeignKey("index_variants.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Message(Base):
    """A user turn or an assistant answer; the assistant row carries usage, latency, cost and the generation snapshot."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="role"),
        CheckConstraint(
            "status IN ('pending', 'streaming', 'completed', 'failed', 'interrupted')",
            name="status",
        ),
        UniqueConstraint(
            "conversation_id",
            "idempotency_key",
            name="uq_messages_conversation_id_idempotency_key",
        ),
        Index(
            "ix_messages_conversation_id_created_at", "conversation_id", "created_at"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    role: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    reply_to_message_id: Mapped[str | None] = mapped_column(
        String
    )  # no FK, like retrieval_runs.message_id
    idempotency_key: Mapped[str | None] = mapped_column(String)
    request_hash: Mapped[str | None] = mapped_column(String)
    request_options: Mapped[dict | None] = mapped_column(JSON)
    model: Mapped[str | None] = mapped_column(String)
    usage: Mapped[dict | None] = mapped_column(JSON)
    latency_ms: Mapped[dict | None] = mapped_column(JSON)
    cost: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[dict | None] = mapped_column(JSON)
    abstained: Mapped[bool] = mapped_column(Boolean, default=False)
    citation_warnings: Mapped[list | None] = mapped_column(JSON)
    generation_snapshot_id: Mapped[str | None] = mapped_column(
        ForeignKey("run_snapshots.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class MessageEvent(Base):
    """Append-only by convention: the replayable SSE log of one assistant message."""

    __tablename__ = "message_events"

    message_id: Mapped[str] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    sequence: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    event_type: Mapped[str] = mapped_column(String)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Citation(Base):
    """A verified [S#] reference; plain id columns (no FK) so a card survives document deletion."""

    __tablename__ = "citations"
    __table_args__ = (
        CheckConstraint("reference_status IN ('valid')", name="reference_status"),
        CheckConstraint("support_status IN ('unverified')", name="support_status"),
        UniqueConstraint(
            "message_id", "source_id", name="uq_citations_message_id_source_id"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    message_id: Mapped[str] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE")
    )
    source_id: Mapped[str] = mapped_column(String)
    chunk_id: Mapped[str] = mapped_column(String)
    document_id: Mapped[str] = mapped_column(String)
    document_version_id: Mapped[str] = mapped_column(String)
    filename: Mapped[str] = mapped_column(String)
    section_path: Mapped[list] = mapped_column(JSON)
    pages: Mapped[list] = mapped_column(JSON)
    primary_page: Mapped[int | None]
    element_refs: Mapped[list] = mapped_column(JSON)
    bbox_frac: Mapped[list] = mapped_column(JSON)
    marker_spans: Mapped[list] = mapped_column(JSON)
    reference_status: Mapped[str] = mapped_column(String)
    support_status: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


MODALITIES = ("text", "diagram", "formula", "table", "cross_section", "mixed", "none")
DIFFICULTIES = ("easy", "medium", "hard")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class EvaluationDataset(Base):
    """Only archived_at is ever updated; versions hold the content."""

    __tablename__ = "evaluation_datasets"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    name: Mapped[str] = mapped_column(String, unique=True)
    description: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class DatasetVersion(Base):
    """Write-once: SQLite triggers (migration 0013) abort every UPDATE, DELETE and replace."""

    __tablename__ = "dataset_versions"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="revision"),
        UniqueConstraint(
            "dataset_id", "revision", name="uq_dataset_versions_dataset_id_revision"
        ),
        UniqueConstraint(
            "dataset_id",
            "content_hash",
            name="uq_dataset_versions_dataset_id_content_hash",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    dataset_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_datasets.id", ondelete="RESTRICT"), index=True
    )
    revision: Mapped[int]
    parent_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="RESTRICT")
    )
    content_hash: Mapped[str] = mapped_column(String(64))
    source_manifest: Mapped[list] = mapped_column(JSON)
    rubric: Mapped[dict] = mapped_column(JSON)
    note: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class EvaluationCase(Base):
    """Write-once like DatasetVersion; parent_case_id is a stable case_id, not a row id."""

    __tablename__ = "evaluation_cases"
    __table_args__ = (
        CheckConstraint(_in("modality", MODALITIES), name="modality"),
        CheckConstraint(_in("difficulty", DIFFICULTIES), name="difficulty"),
        UniqueConstraint(
            "version_id", "case_id", name="uq_evaluation_cases_version_id_case_id"
        ),
        UniqueConstraint(
            "version_id", "position", name="uq_evaluation_cases_version_id_position"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    version_id: Mapped[str] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="RESTRICT"), index=True
    )
    case_id: Mapped[str] = mapped_column(String)
    position: Mapped[int]
    question: Mapped[str] = mapped_column(String)
    expected_answer: Mapped[str] = mapped_column(String, default="")
    answer_criteria: Mapped[list] = mapped_column(JSON)
    evidence_anchors: Mapped[list] = mapped_column(JSON)
    modality: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String)
    difficulty: Mapped[str] = mapped_column(String)
    answerable: Mapped[bool] = mapped_column(Boolean)
    parent_case_id: Mapped[str | None] = mapped_column(String)


EXPERIMENT_STATUSES = (
    "draft",
    "queued",
    "running",
    "completed",
    "completed_with_failures",
    "cancelled",
    "budget_stopped",
    "failed",
)
RESULT_STATUSES = ("pending", "running", "succeeded", "failed", "cancelled")
JUDGMENT_STATUSES = ("pending", "running", "succeeded", "failed")


class Experiment(Base):
    """Frozen inputs (manifest, dataset, limits) are guarded by migration 0014 triggers; only status fields move."""

    __tablename__ = "experiments"
    __table_args__ = (
        CheckConstraint(_in("status", EXPERIMENT_STATUSES), name="status"),
        CheckConstraint("repetitions BETWEEN 1 AND 5", name="repetitions"),
        CheckConstraint("case_concurrency >= 1", name="case_concurrency"),
        CheckConstraint("max_llm_calls >= 1", name="max_llm_calls"),
        Index("ix_experiments_status_created_at", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    name: Mapped[str] = mapped_column(String)
    dataset_version_id: Mapped[str] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="RESTRICT"), index=True
    )
    manifest: Mapped[dict] = mapped_column(JSON)
    manifest_hash: Mapped[str] = mapped_column(String(64))
    source_manifest_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String, default="draft")
    repetitions: Mapped[int]
    case_concurrency: Mapped[int]
    include_followups: Mapped[bool] = mapped_column(Boolean)
    cost_ceiling_usd: Mapped[str | None] = mapped_column(String)
    max_llm_calls: Mapped[int]
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    idempotency_key: Mapped[str | None] = mapped_column(String, unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    error: Mapped[dict | None] = mapped_column(JSON)


class ExperimentVariant(Base):
    """Write-once: SQLite triggers (migration 0014) abort every UPDATE, DELETE and replace."""

    __tablename__ = "experiment_variants"
    __table_args__ = (
        UniqueConstraint(
            "experiment_id", "label", name="uq_experiment_variants_experiment_id_label"
        ),
        UniqueConstraint(
            "experiment_id",
            "index_variant_id",
            "retrieval_snapshot_id",
            "generation_snapshot_id",
            name="uq_experiment_variants_experiment_id_index_variant_id",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    experiment_id: Mapped[str] = mapped_column(
        ForeignKey("experiments.id", ondelete="RESTRICT"), index=True
    )
    label: Mapped[str] = mapped_column(String)
    position: Mapped[int]
    index_variant_id: Mapped[str] = mapped_column(
        ForeignKey("index_variants.id", ondelete="RESTRICT")
    )
    retrieval_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("run_snapshots.id", ondelete="RESTRICT")
    )
    generation_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("run_snapshots.id", ondelete="RESTRICT")
    )
    judge_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("run_snapshots.id", ondelete="RESTRICT")
    )
    factors: Mapped[dict] = mapped_column(JSON)


class EvaluationRun(Base):
    """One (variant, repetition) group; status is derived when the loop ends it."""

    __tablename__ = "evaluation_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', "
            "'completed_with_failures', 'cancelled')",
            name="status",
        ),
        UniqueConstraint(
            "experiment_variant_id",
            "repetition",
            name="uq_evaluation_runs_experiment_variant_id_repetition",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    experiment_id: Mapped[str] = mapped_column(
        ForeignKey("experiments.id", ondelete="RESTRICT"), index=True
    )
    experiment_variant_id: Mapped[str] = mapped_column(
        ForeignKey("experiment_variants.id", ondelete="RESTRICT")
    )
    repetition: Mapped[int]
    status: Mapped[str] = mapped_column(String, default="pending")
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class EvaluationResult(Base):
    """One question answered by one variant; the unique key makes enqueue and retry idempotent."""

    __tablename__ = "evaluation_results"
    __table_args__ = (
        CheckConstraint(_in("status", RESULT_STATUSES), name="status"),
        UniqueConstraint(
            "experiment_variant_id",
            "repetition",
            "case_id",
            name="uq_evaluation_results_variant_rep_case",
        ),
        Index("ix_evaluation_results_experiment_id_status", "experiment_id", "status"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="RESTRICT"), index=True
    )
    experiment_id: Mapped[str] = mapped_column(
        ForeignKey("experiments.id", ondelete="RESTRICT")
    )
    experiment_variant_id: Mapped[str] = mapped_column(
        ForeignKey("experiment_variants.id", ondelete="RESTRICT")
    )
    repetition: Mapped[int]
    case_id: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="pending")
    attempt: Mapped[int] = mapped_column(default=0)
    attempts: Mapped[list] = mapped_column(JSON, default=list)
    question_sent: Mapped[str | None] = mapped_column(String)
    history_sent: Mapped[list | None] = mapped_column(JSON)
    rewritten_query: Mapped[str | None] = mapped_column(String)
    answer: Mapped[str | None] = mapped_column(String)
    candidates: Mapped[list | None] = mapped_column(JSON)
    selected_sources: Mapped[list | None] = mapped_column(JSON)
    citations: Mapped[list | None] = mapped_column(JSON)
    trace_ref: Mapped[dict | None] = mapped_column(JSON)
    usage: Mapped[dict | None] = mapped_column(JSON)
    retrieval_ms: Mapped[int | None]
    generation_ms: Mapped[int | None]
    total_ms: Mapped[int | None]
    cost_usd: Mapped[str | None] = mapped_column(String)
    error_code: Mapped[str | None] = mapped_column(String)
    error_message: Mapped[str | None] = mapped_column(String)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class EvaluationResultMetrics(Base):
    """Deterministic metrics derived once per succeeded result, so a later chunk purge cannot change history."""

    __tablename__ = "evaluation_result_metrics"

    result_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_results.id", ondelete="RESTRICT"), primary_key=True
    )
    metrics_version: Mapped[str] = mapped_column(String)
    anchors_total: Mapped[int]
    covered_at: Mapped[dict] = mapped_column(JSON)
    reciprocal_rank: Mapped[float | None] = mapped_column(Float)
    anchor_hits: Mapped[list] = mapped_column(JSON)
    candidate_hits: Mapped[list] = mapped_column(JSON)
    citations_total: Mapped[int]
    citations_valid: Mapped[int]
    citations_on_anchor: Mapped[int]
    abstained: Mapped[bool] = mapped_column(Boolean)
    unavailable_reason: Mapped[str | None] = mapped_column(String)
    computed_at: Mapped[datetime] = mapped_column(UTCDateTime)


class EvaluationJudgment(Base):
    """One LLM judgment per (result, judge snapshot); SQLite triggers (migration 0015) freeze a succeeded row."""

    __tablename__ = "evaluation_judgments"
    __table_args__ = (
        CheckConstraint(_in("status", JUDGMENT_STATUSES), name="status"),
        UniqueConstraint(
            "result_id",
            "judge_snapshot_id",
            name="uq_evaluation_judgments_result_id_judge_snapshot_id",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    result_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_results.id", ondelete="RESTRICT")
    )
    judge_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("run_snapshots.id", ondelete="RESTRICT")
    )
    prompt_version_id: Mapped[str] = mapped_column(String)
    requested_model: Mapped[str] = mapped_column(String)
    returned_model: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="pending")
    attempt: Mapped[int] = mapped_column(default=0)
    attempts: Mapped[list] = mapped_column(JSON, default=list)
    output: Mapped[dict | None] = mapped_column(JSON)
    usage: Mapped[dict | None] = mapped_column(JSON)
    cost_usd: Mapped[str | None] = mapped_column(String)
    latency_ms: Mapped[int | None]
    error_code: Mapped[str | None] = mapped_column(String)
    error_message: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class EvaluationReview(Base):
    """Append-only human review of a judgment: SQLite triggers (migration 0015) abort UPDATE and DELETE."""

    __tablename__ = "evaluation_reviews"
    __table_args__ = (
        CheckConstraint("correctness BETWEEN 0 AND 2", name="correctness"),
        CheckConstraint("faithfulness BETWEEN 0 AND 2", name="faithfulness"),
        Index("ix_evaluation_reviews_judgment_id", "judgment_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    judgment_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_judgments.id", ondelete="RESTRICT")
    )
    correctness: Mapped[int | None]
    faithfulness: Mapped[int | None]
    note: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class ExperimentEvent(Base):
    """Append-only: SQLite triggers (migration 0014) abort UPDATE, DELETE and replace."""

    __tablename__ = "experiment_events"

    experiment_id: Mapped[str] = mapped_column(
        ForeignKey("experiments.id", ondelete="RESTRICT"), primary_key=True
    )
    sequence: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    event_type: Mapped[str] = mapped_column(String)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class LocalEmbeddingModel(Base):
    """A Hugging Face embedding model downloaded into hf_models, pinned to one commit sha."""

    __tablename__ = "local_embedding_models"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'downloading', 'ready', 'failed', 'deleting')",
            name="status",
        ),
        UniqueConstraint("repo_id", "revision"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_new_id)
    repo_id: Mapped[str] = mapped_column(String)
    revision: Mapped[str] = mapped_column(String)
    catalog_id: Mapped[str] = mapped_column(String)
    dimensions: Mapped[int]
    max_input_tokens: Mapped[int]
    query_prefix: Mapped[str] = mapped_column(String, default="")
    document_prefix: Mapped[str] = mapped_column(String, default="")
    license: Mapped[str | None]
    size_bytes: Mapped[int]
    progress_bytes: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String)
    error: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=lambda: datetime.now(UTC)
    )


class EmbeddingConnection(Base):
    """A user-hosted OpenAI-compatible embedding server, offered in the catalog as conn:<name>."""

    __tablename__ = "embedding_connections"

    name: Mapped[str] = mapped_column(String, primary_key=True)
    base_url: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    # ponytail: plain text in the server-only SQLite (same trust boundary as .env); encrypt at rest if the DB ever leaves the host.
    api_key: Mapped[str] = mapped_column(String)
    dimensions: Mapped[int]
    max_input_tokens: Mapped[int] = mapped_column(default=8191)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=lambda: datetime.now(UTC)
    )
