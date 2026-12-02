"""Experiment event stream against a real uvicorn process: replay, Last-Event-ID resume, end and idle."""
# ruff: noqa: F811

import httpx
from sqlalchemy import update

from app.db import write_with_retry
from app.events import append_event
from app.models import Experiment, ExperimentEvent
from tests.integration.test_experiment_create_api import (  # noqa: F401 (fixtures)
    URL,
    api,
    body,
    dataset,
    ids,
)


def read(
    base: str,
    experiment_id: str,
    last: int | None = None,
    stop_after: int | None = None,
):
    """Collect (id, event) pairs until the stream ends, `stop_after` events, or two idle seconds."""
    headers = {"Last-Event-ID": str(last)} if last else {}
    got: list[tuple[int, str]] = []
    current: dict[str, str] = {}
    try:
        with httpx.stream(
            "GET",
            f"{base}/experiments/{experiment_id}/events",
            headers=headers,
            timeout=2,
        ) as r:
            assert r.status_code == 200
            for line in r.iter_lines():
                if line.startswith(("id: ", "event: ")):
                    key, value = line.split(": ", 1)
                    current[key] = value
                elif line == "" and current:
                    got.append((int(current["id"]), current["event"]))
                    current = {}
                    if stop_after and len(got) >= stop_after:
                        break
    except httpx.ReadTimeout:
        pass
    return got


def test_replay_resume_and_end(api, ids, start_api):
    """Events 1-20 replay once in order; a resume from 12 yields 13-20 exactly; the stream ends after the terminal status."""
    base = start_api()
    experiment_id = api.post(URL, json=body(ids)).json()["id"]

    def fill(s):
        for n in range(2, 20):
            append_event(
                s, ExperimentEvent, "experiment_id", experiment_id, "progress", {"n": n}
            )
        append_event(
            s,
            ExperimentEvent,
            "experiment_id",
            experiment_id,
            "experiment_status",
            {"status": "completed"},
        )
        s.execute(update(Experiment).values(status="completed"))

    write_with_retry(fill)
    first = read(base, experiment_id, stop_after=12)
    rest = read(base, experiment_id, last=12)
    assert [i for i, _ in first] == list(range(1, 13))
    assert [i for i, _ in rest] == list(range(13, 21))
    assert first + rest == read(base, experiment_id)
    assert httpx.get(f"{base}/experiments/nope/events").status_code == 404


def test_draft_stream_stays_open(api, ids, start_api):
    """A draft experiment is not terminal: after its one event the stream idles until the client gives up."""
    base = start_api()
    experiment_id = api.post(URL, json=body(ids)).json()["id"]
    assert read(base, experiment_id) == [(1, "experiment_status")]
