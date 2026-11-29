import sqlite3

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
