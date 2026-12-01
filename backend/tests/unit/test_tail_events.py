"""The shared SSE tail: ordering, cursor and the status-first stop rule."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from app.api.sse import tail_events


def row(n: int):
    return SimpleNamespace(
        sequence=n, event_type="e", payload={"n": n}, created_at=datetime.now(UTC)
    )


def collect(status, rows, after=0):
    async def run():
        return [
            e.id
            async for e in tail_events(
                status,
                lambda a: [r for r in rows() if r.sequence > a],
                {"done"},
                after,
                0,
            )
        ]

    return asyncio.run(run())


def test_replays_in_order_and_stops_when_terminal():
    """Stored events come out ascending and a terminal owner ends the stream."""
    assert collect(lambda: "done", lambda: [row(1), row(2), row(3)]) == ["1", "2", "3"]


def test_cursor_skips_seen_events_and_beyond_last_is_empty():
    """Last-Event-ID resumes after n; an id past the end yields nothing and ends."""
    assert collect(lambda: "done", lambda: [row(1), row(2), row(3)], after=2) == ["3"]
    assert collect(lambda: "done", lambda: [row(1)], after=9) == []


def test_terminal_status_read_before_the_events_drains_late_rows():
    """A row written between the status read and the event read is delivered, not lost."""
    states = iter(["running", "done", "done"])
    rows = [row(1)]

    def status():
        value = next(states)
        if value == "running":
            rows.append(
                row(2)
            )  # lands after this status read, before the first event read
        return value

    assert collect(status, lambda: rows) == ["1", "2"]
