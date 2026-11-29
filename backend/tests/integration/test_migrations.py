import sqlite3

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
