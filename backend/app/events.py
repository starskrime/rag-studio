from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def append_event(
    session: Session,
    model: type,
    owner_column: str,
    owner_id: str,
    event_type: str,
    payload: dict,
) -> int:
    """Add the owner's next event row; the caller's BEGIN IMMEDIATE keeps sequences gap-free."""
    owner = getattr(model, owner_column)
    sequence = (
        session.scalar(select(func.max(model.sequence)).where(owner == owner_id)) or 0
    ) + 1
    session.add(
        model(
            **{owner_column: owner_id},
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            created_at=datetime.now(UTC),
        )
    )
    session.flush()
    return sequence
