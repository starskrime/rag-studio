from sqlalchemy import create_engine, inspect


def test_retrieval_runs_table_exists(migrated_db):
    """The migration creates retrieval_runs with its indexes and the unique message_id."""
    engine = create_engine(f"sqlite:///{migrated_db}")
    try:
        insp = inspect(engine)
        indexes = {i["name"]: i for i in insp.get_indexes("retrieval_runs")}
    finally:
        engine.dispose()
    assert {
        "ix_retrieval_runs_message_id",
        "ix_retrieval_runs_knowledge_base_id",
        "ix_retrieval_runs_created_at",
    } <= indexes.keys()
    assert indexes["ix_retrieval_runs_message_id"]["unique"]
