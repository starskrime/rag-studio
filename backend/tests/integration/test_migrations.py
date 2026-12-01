import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect


def _tables(path) -> set[str]:
    engine = create_engine(f"sqlite:///{path}")
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_upgrade_downgrade_upgrade_and_no_drift(alembic, tmp_path):
    """The baseline applies, reverses, reapplies, and matches the models."""
    db = tmp_path / "data" / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    assert "knowledge_bases" in _tables(db)
    with sqlite3.connect(db) as conn:
        ddl = conn.execute(
            "SELECT sql FROM sqlite_master WHERE name='knowledge_bases'"
        ).fetchone()[0]
    assert "pk_knowledge_bases" in ddl
    assert "uq_knowledge_bases_name_key" in ddl
    assert db.stat().st_mode & 0o777 == 0o600
    assert alembic(db, "downgrade", "base").returncode == 0
    assert "knowledge_bases" not in _tables(db)
    assert alembic(db, "upgrade", "head").returncode == 0
    checked = alembic(db, "check")
    assert checked.returncode == 0, checked.stderr


def test_unknown_revision_fails_with_clear_message(alembic, tmp_path):
    """A database stamped with a revision this code lacks is refused, naming it."""
    db = tmp_path / "app.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        conn.execute("INSERT INTO alembic_version VALUES ('bogus_revision')")
    result = alembic(db, "upgrade", "head")
    assert result.returncode != 0
    assert "bogus_revision" in result.stderr


_DOC = (
    "INSERT INTO documents (id, knowledge_base_id, filename, format, checksum,"
    " size_bytes, page_count, file_path, status, created_at, updated_at)"
    " VALUES (?, 'kb', 'a', ?, ?, 1, ?, 'p', ?, 'now', 'now')"
)


@pytest.fixture
def docs_db(alembic, tmp_path):
    """A migrated database (foreign keys on) holding one knowledge base."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    conn = sqlite3.connect(db, isolation_level=None)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute(
        "INSERT INTO knowledge_bases VALUES ('kb', 'n', 'n', NULL, 'now', 'now')"
    )
    yield conn, db
    conn.close()


@pytest.mark.parametrize(
    ("fmt", "checksum", "pages", "status"),
    [
        ("rtf", "c1", None, "uploaded"),  # format outside the four
        ("pdf", "c1", 1, "bogus"),  # status outside the lifecycle
        ("txt", "c1", 3, "uploaded"),  # page count on a non-PDF
        ("pdf", "c1", None, "uploaded"),  # PDF without a page count
    ],
)
def test_documents_checks_reject_bad_rows(docs_db, fmt, checksum, pages, status):
    """Each CHECK on documents refuses its invalid row."""
    conn, _ = docs_db
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute(_DOC, ("d1", fmt, checksum, pages, status))


def test_documents_unique_checksum_per_kb(docs_db):
    """The same checksum is refused in one knowledge base and allowed in another."""
    conn, _ = docs_db
    conn.execute("INSERT INTO knowledge_bases VALUES ('kb2', 'm', 'm', NULL, 'n', 'n')")
    conn.execute(_DOC, ("d1", "txt", "same", None, "uploaded"))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        conn.execute(_DOC, ("d2", "txt", "same", None, "uploaded"))
    conn.execute(_DOC.replace("'kb'", "'kb2'"), ("d3", "txt", "same", None, "uploaded"))


def test_documents_cascade_and_set_null(docs_db):
    """KB delete cascades to documents and versions; version delete nulls the pointer."""
    conn, _ = docs_db
    conn.execute(_DOC, ("d1", "txt", "c1", None, "uploaded"))
    conn.execute(
        "INSERT INTO document_versions VALUES ('v1', 'd1', 1, 'uploaded', 'now')"
    )
    conn.execute("UPDATE documents SET active_version_id = 'v1' WHERE id = 'd1'")
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        conn.execute(
            "INSERT INTO document_versions VALUES ('v2', 'd1', 1, 'uploaded', 'now')"
        )
    conn.execute("DELETE FROM document_versions WHERE id = 'v1'")
    assert conn.execute("SELECT active_version_id FROM documents").fetchone() == (None,)
    conn.execute(
        "INSERT INTO document_versions VALUES ('v3', 'd1', 2, 'uploaded', 'now')"
    )
    conn.execute("DELETE FROM knowledge_bases WHERE id = 'kb'")
    assert conn.execute("SELECT count(*) FROM documents").fetchone() == (0,)
    assert conn.execute("SELECT count(*) FROM document_versions").fetchone() == (0,)


def test_documents_schema_matches_models(alembic, docs_db):
    """After the documents migration `alembic check` finds no drift."""
    _, db = docs_db
    checked = alembic(db, "check")
    assert checked.returncode == 0, checked.stderr


_TRIGGERS = {
    "prompt_versions_no_update",
    "prompt_versions_no_delete",
    "prompt_versions_no_replace",
}
_CONFIG_TRIGGERS = {
    f"{table}_no_{event}"
    for table in ("config_versions", "run_snapshots")
    for event in ("update", "delete", "replace")
}
_PIPELINE_TRIGGERS = {"pipeline_events_no_update", "pipeline_events_no_replace"}
_TRIGGER_SQL = "SELECT name FROM sqlite_master WHERE type='trigger'"
_REPLACE = "INSERT OR REPLACE INTO prompt_versions VALUES "
_VERSION = (
    "INSERT INTO prompt_versions VALUES"
    " ('v1', 'p1', 1, NULL, '{}', '[]', 'h', NULL, 'now')"
)


@pytest.fixture
def prompts_db(alembic, tmp_path):
    """A database migrated to head holding one prompt and one prompt version."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    conn = sqlite3.connect(db, isolation_level=None)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute(
        "INSERT INTO prompts VALUES ('p1', 'answer', 'n', 'n', NULL, NULL, NULL, 'now')"
    )
    conn.execute(_VERSION)
    yield conn, db
    conn.close()


def test_0003_upgrade_downgrade_roundtrip(alembic, tmp_path):
    """Migration 0003 applies, reverses to 0002 (tables and triggers gone), reapplies."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    assert {"prompts", "prompt_versions", "prompt_defaults"} <= _tables(db)
    assert alembic(db, "downgrade", "0002_documents").returncode == 0
    assert not {"prompts", "prompt_versions", "prompt_defaults"} & _tables(db)
    with sqlite3.connect(db) as conn:
        assert not _TRIGGERS & {r[0] for r in conn.execute(_TRIGGER_SQL)}
    assert alembic(db, "upgrade", "head").returncode == 0


def test_0004_upgrade_downgrade_roundtrip(alembic, tmp_path):
    """Migration 0004 applies, reverses to 0003 (tables and triggers gone), reapplies."""
    db = tmp_path / "app.db"
    tables = {"config_profiles", "config_versions", "run_snapshots"}
    assert alembic(db, "upgrade", "head").returncode == 0
    assert tables <= _tables(db)
    assert alembic(db, "downgrade", "0003_prompts").returncode == 0
    assert not tables & _tables(db)
    with sqlite3.connect(db) as conn:
        assert not _CONFIG_TRIGGERS & {r[0] for r in conn.execute(_TRIGGER_SQL)}
    assert alembic(db, "upgrade", "head").returncode == 0


def test_alembic_check_clean_after_0004(alembic, tmp_path):
    """The models match the migrated schema: alembic check finds no drift."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    checked = alembic(db, "check")
    assert checked.returncode == 0, checked.stderr


def test_config_triggers_exist_after_upgrade(alembic, tmp_path):
    """All six immutability triggers exist at head."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    with sqlite3.connect(db) as conn:
        assert _CONFIG_TRIGGERS <= {r[0] for r in conn.execute(_TRIGGER_SQL)}


def test_triggers_survive_a_later_batch_alter(tmp_path, migration_head):
    """A later batch_alter_table of another table keeps both triggers (settled call 8)."""
    backend = Path(__file__).resolve().parents[2]
    scripts = tmp_path / "migrations"
    shutil.copytree(backend / "migrations", scripts)
    (scripts / "versions" / "9999_batch_alter.py").write_text(
        'revision = "9999_batch_alter"\n'
        f'down_revision = "{migration_head}"\n'
        "branch_labels = None\n"
        "depends_on = None\n"
        "import sqlalchemy as sa\n"
        "from alembic import op\n\n\n"
        "def upgrade() -> None:\n"
        '    with op.batch_alter_table("knowledge_bases", recreate="always") as batch:\n'
        '        batch.add_column(sa.Column("scratch", sa.String(), nullable=True))\n\n\n'
        "def downgrade() -> None:\n"
        "    pass\n"
    )
    ini = tmp_path / "alembic.ini"
    ini.write_text(
        f"[alembic]\nscript_location = {scripts}\nprepend_sys_path = {backend}\n"
    )
    db = tmp_path / "app.db"
    done = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ini), "upgrade", "head"],
        cwd=backend,
        env={**os.environ, "SQLITE_PATH": str(db)},
        check=False,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    with sqlite3.connect(db) as conn:
        columns = {r[1] for r in conn.execute("PRAGMA table_info(knowledge_bases)")}
        assert "scratch" in columns
        assert (_TRIGGERS | _CONFIG_TRIGGERS | _PIPELINE_TRIGGERS) <= {
            r[0] for r in conn.execute(_TRIGGER_SQL)
        }


def test_0005_upgrade_downgrade_roundtrip(alembic, tmp_path):
    """Migration 0005 applies, reverses to 0004 (tables and triggers gone), reapplies."""
    db = tmp_path / "app.db"
    tables = {"pipeline_runs", "stage_executions", "pipeline_events", "outbox"}
    assert alembic(db, "upgrade", "head").returncode == 0
    assert tables <= _tables(db)
    assert alembic(db, "downgrade", "0004_config").returncode == 0
    assert not tables & _tables(db)
    with sqlite3.connect(db) as conn:
        assert not _PIPELINE_TRIGGERS & {r[0] for r in conn.execute(_TRIGGER_SQL)}
    assert alembic(db, "upgrade", "head").returncode == 0


def test_alembic_check_clean_after_0005(alembic, tmp_path):
    """The models match the schema after 0005: alembic check finds no drift."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    checked = alembic(db, "check")
    assert checked.returncode == 0, checked.stderr


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE prompt_versions SET note = 'x'",
        "DELETE FROM prompt_versions",
        _REPLACE + "('v1', 'p1', 2, NULL, 'new', '[]', 'h2', NULL, 'now')",
        _REPLACE + "('v2', 'p1', 1, NULL, 'new', '[]', 'h2', NULL, 'now')",
    ],
)
def test_raw_sql_cannot_change_remove_or_replace_a_version(prompts_db, statement):
    """Raw UPDATE, DELETE or REPLACE (by id or by revision) aborts; the row is untouched."""
    conn, _ = prompts_db
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        conn.execute(statement)
    assert conn.execute("SELECT note, template FROM prompt_versions").fetchall() == [
        (None, "{}")
    ]


def test_0006_upgrade_downgrade_roundtrip(alembic, tmp_path):
    """Migration 0006 applies, reverses to 0005 (table gone), reapplies, and the models match."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    assert "artifacts" in _tables(db)
    assert alembic(db, "downgrade", "0005_pipeline_runs").returncode == 0
    assert "artifacts" not in _tables(db)
    assert alembic(db, "upgrade", "head").returncode == 0
    checked = alembic(db, "check")
    assert checked.returncode == 0, checked.stderr


def _artifact_conn(docs_db):
    """The docs_db connection plus a document, a version, a snapshot and a run."""
    conn, _ = docs_db
    conn.execute(_DOC, ("d", "pdf", "c1", 1, "uploaded"))
    conn.execute(
        "INSERT INTO document_versions (id, document_id, version_number, status, created_at)"
        " VALUES ('v', 'd', 1, 'uploaded', 'now')"
    )
    conn.execute(
        "INSERT INTO run_snapshots (id, kind, canonical, hash, created_at)"
        " VALUES ('s', 'ingestion', '{}', 'h', 'now')"
    )
    conn.execute(
        "INSERT INTO pipeline_runs (id, document_version_id, snapshot_id, status,"
        " idempotency_key, attempt, created_at) VALUES ('r', 'v', 's', 'pending', 'k', 1, 'now')"
    )
    return conn


def _artifact(conn, kind="image") -> None:
    conn.execute(
        "INSERT INTO artifacts (id, run_id, document_version_id, kind, relative_path,"
        " mime, sha256, bytes, provenance, created_at)"
        " VALUES ('a', 'r', 'v', ?, 'p', 'image/png', 's', 1, '{}', 'now')",
        (kind,),
    )


@pytest.mark.parametrize("parent", ["pipeline_runs", "document_versions"])
def test_artifacts_cascade_from_run_and_version(docs_db, parent):
    """Deleting a run or a document version removes its artifact rows."""
    conn = _artifact_conn(docs_db)
    _artifact(conn)
    if parent == "document_versions":
        conn.execute("DELETE FROM pipeline_runs")
    conn.execute(f"DELETE FROM {parent}")
    assert conn.execute("SELECT count(*) FROM artifacts").fetchone() == (0,)


def test_artifacts_reject_a_kind_outside_the_five(docs_db):
    """The CHECK on kind refuses anything but the five artifact kinds."""
    conn = _artifact_conn(docs_db)
    with pytest.raises(sqlite3.IntegrityError):
        _artifact(conn, kind="bogus")


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE artifacts SET bytes = 2",
        (
            "INSERT OR REPLACE INTO artifacts (id, run_id, document_version_id, kind,"
            " relative_path, mime, sha256, bytes, provenance, created_at)"
            " VALUES ('a', 'r', 'v', 'image', 'p', 'image/png', 's', 9, '{}', 'now')"
        ),
    ],
)
def test_artifacts_cannot_be_updated_or_replaced(docs_db, statement):
    """The triggers refuse an UPDATE and an INSERT OR REPLACE of an artifact row, but DELETE still works."""
    conn = _artifact_conn(docs_db)
    _artifact(conn)
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        conn.execute(statement)
    conn.execute("DELETE FROM artifacts")


def test_0007_upgrade_downgrade_roundtrip(alembic, tmp_path):
    """Migration 0007 applies, reverses to 0006 (table gone), reapplies, and the models match."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    assert "chunks" in _tables(db)
    assert alembic(db, "downgrade", "0006_artifacts").returncode == 0
    assert "chunks" not in _tables(db)
    assert alembic(db, "upgrade", "head").returncode == 0
    checked = alembic(db, "check")
    assert checked.returncode == 0, checked.stderr


def _chunk(conn, id="c", ordinal=0, status="chunked") -> None:
    conn.execute(
        "INSERT INTO chunks (id, run_id, document_version_id, ordinal, strategy, section_path,"
        " original_text, pages, source_elements, asset_refs, bboxes, association, content_hash,"
        " params, status, created_at) VALUES (?, 'r', 'v', ?, 'title', '[]', 'text', '[]', '[]',"
        " '[]', '[]', '[]', 'h', '{}', ?, 'now')",
        (id, ordinal, status),
    )


@pytest.mark.parametrize("parent", ["pipeline_runs", "document_versions"])
def test_chunks_cascade_from_run_and_version(docs_db, parent):
    """Deleting a run or a document version removes its chunk rows."""
    conn = _artifact_conn(docs_db)
    _chunk(conn)
    if parent == "document_versions":
        conn.execute("DELETE FROM pipeline_runs")
    conn.execute(f"DELETE FROM {parent}")
    assert conn.execute("SELECT count(*) FROM chunks").fetchone() == (0,)


def test_chunks_reject_a_bad_status_and_a_repeated_ordinal(docs_db):
    """The CHECK refuses an unknown status and UNIQUE(run_id, ordinal) refuses a second chunk 0."""
    conn = _artifact_conn(docs_db)
    with pytest.raises(sqlite3.IntegrityError):
        _chunk(conn, status="bogus")
    _chunk(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _chunk(conn, id="d")


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE chunks SET original_text = 'edited'",
        "UPDATE chunks SET source_elements = '[1]'",
        (
            "INSERT OR REPLACE INTO chunks (id, run_id, document_version_id, ordinal, strategy,"
            " section_path, original_text, pages, source_elements, asset_refs, bboxes, association,"
            " content_hash, params, status, created_at) VALUES ('c', 'r', 'v', 5, 'title', '[]',"
            " 'x', '[]', '[]', '[]', '[]', '[]', 'h', '{}', 'chunked', 'now')"
        ),
    ],
)
def test_chunk_originals_cannot_be_updated_or_replaced(docs_db, statement):
    """The triggers refuse editing an original column and INSERT OR REPLACE; DELETE still works."""
    conn = _artifact_conn(docs_db)
    _chunk(conn)
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        conn.execute(statement)
    conn.execute("DELETE FROM chunks")


def test_classify_columns_of_a_chunk_stay_writable(docs_db):
    """modalities, summarization_required, classification and status can be filled after the chunk stage."""
    conn = _artifact_conn(docs_db)
    _chunk(conn)
    conn.execute(
        "UPDATE chunks SET modalities = '[\"text\"]', summarization_required = 0,"
        " classification = '{}', status = 'classified'"
    )
    assert conn.execute("SELECT status FROM chunks").fetchone() == ("classified",)


_CHAT_TABLES = {"conversations", "messages", "message_events", "citations"}


def _chat_rows(conn):
    """Insert a conversation with one user message, one event and one citation (parents unchecked)."""
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute("INSERT INTO conversations VALUES ('c', 'kb', 'v', 't', 'now', 'now')")
    conn.execute(
        "INSERT INTO messages (id, conversation_id, role, content, status, idempotency_key, abstained, created_at)"
        " VALUES ('m', 'c', 'user', 'hi', 'completed', 'k1', 0, 'now')"
    )
    conn.execute("INSERT INTO message_events VALUES ('m', 1, 'delta', '{}', 'now')")
    conn.execute(
        "INSERT INTO citations VALUES ('ci', 'm', 'S1', 'ch', 'd', 'dv', 'f.pdf', '[]', '[1]', 1,"
        " '[]', '[]', '[]', 'valid', 'unverified', 'now')"
    )
    conn.execute("PRAGMA foreign_keys=ON")


def test_0012_chat_tables_roundtrip_and_head(alembic, tmp_path, migration_head):
    """0012 creates the four chat tables, reverses cleanly and reapplies without drift."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    assert migration_head == "0012_conversations"
    assert _CHAT_TABLES <= _tables(db)
    assert alembic(db, "downgrade", "0011_retrieval_runs").returncode == 0
    assert not _CHAT_TABLES & _tables(db)
    assert alembic(db, "upgrade", "head").returncode == 0
    checked = alembic(db, "check")
    assert checked.returncode == 0, checked.stderr


def test_messages_refuse_a_repeated_idempotency_key_but_allow_many_nulls(docs_db):
    """UNIQUE(conversation_id, idempotency_key) refuses a repeat; assistant rows (NULL key) may repeat."""
    conn, _ = docs_db
    _chat_rows(conn)
    insert = (
        "INSERT INTO messages (id, conversation_id, role, content, status, idempotency_key, abstained, created_at)"
        " VALUES (?, 'c', ?, '', 'pending', ?, 0, 'now')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert, ("m2", "user", "k1"))
    conn.execute(insert, ("a1", "assistant", None))
    conn.execute(insert, ("a2", "assistant", None))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert, ("m3", "bot", None))


def test_deleting_a_knowledge_base_cascades_the_whole_conversation(docs_db):
    """KB delete removes conversations, messages, events and citations through ondelete=CASCADE."""
    conn, _ = docs_db
    _chat_rows(conn)
    conn.execute("DELETE FROM knowledge_bases WHERE id = 'kb'")
    for table in _CHAT_TABLES:
        assert conn.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
