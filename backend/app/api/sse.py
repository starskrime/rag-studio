import asyncio
from collections.abc import AsyncIterator, Callable, Collection, Sequence
from typing import Any

from fastapi.sse import ServerSentEvent


async def tail_events(
    read_status: Callable[[], str],
    read_events: Callable[[int], Sequence[Any]],
    terminal: Collection[str],
    after: int,
    poll_s: float,
) -> AsyncIterator[ServerSentEvent]:
    """Replay stored events after the cursor, then follow until the owner is terminal and nothing is left.
    Rows need `sequence`, `event_type`, `payload`, `created_at`; the readers are blocking and run in threads."""
    while True:
        # Status first: a terminal status seen before an empty read means nothing is left.
        status = await asyncio.to_thread(read_status)
        rows = await asyncio.to_thread(read_events, after)
        for row in rows:
            after = row.sequence
            yield ServerSentEvent(
                data={
                    "sequence": row.sequence,
                    "type": row.event_type,
                    "payload": row.payload,
                    "created_at": row.created_at.isoformat(),
                },
                event=row.event_type,
                id=str(row.sequence),
            )
        if not rows:
            if status in terminal:
                return
            await asyncio.sleep(poll_s)
