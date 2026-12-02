from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.events import append_event
from app.models import Base, ExperimentEvent, PipelineEvent


def test_sequences_are_gap_free_per_owner_for_two_models() -> None:
    """append_event numbers each owner's events 1..n independently, for run and experiment events."""
    engine = create_engine("sqlite://")
    # FKs are off on a bare engine, so no parent rows are needed for the sequence logic
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        for model, column, owner in (
            (PipelineEvent, "run_id", "r1"),
            (PipelineEvent, "run_id", "r2"),
            (ExperimentEvent, "experiment_id", "e1"),
        ):
            got = [append_event(s, model, column, owner, "x", {}) for _ in range(3)]
            assert got == [1, 2, 3]
        assert s.scalar(select(ExperimentEvent.event_type)) == "x"
