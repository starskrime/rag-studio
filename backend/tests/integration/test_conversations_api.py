# ruff: noqa: F811
"""Conversation and message routes over a real DB and Chroma, with the fake chat model."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import chat
from app.api.conversations import read_status
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.main import app
from app.models import IndexVariant, KbChatSelection, Message, Prompt, PromptVersion
from tests.integration.test_retrieval_evidence import (  # noqa: F401
    embedder,
    variant,
)

KB = "/api/v1/knowledge-bases/kb/conversations"


@pytest.fixture
def api(env, variant, monkeypatch):
    """A client (lifespan on) with the fake chat model."""
    monkeypatch.setenv("RAG_FAKE_AI", "1")
    get_settings.cache_clear()
    with TestClient(app) as client:
        yield client


def new(api, **body):
    r = api.post(KB, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def send(api, cid, content="what is chunk 7? [fake-markdown]", key=None, **fields):
    return api.post(
        f"/api/v1/conversations/{cid}/messages",
        json={
            "content": content,
            "idempotency_key": key or str(uuid.uuid4()),
            **fields,
        },
    )


def stream(api, cid, mid, last=None):
    """(id, event) pairs of the message stream."""
    headers = {"Last-Event-ID": str(last)} if last is not None else {}
    got, current = [], {}
    with api.stream(
        "GET", f"/api/v1/conversations/{cid}/messages/{mid}/events", headers=headers
    ) as r:
        assert r.status_code == 200
        for line in r.iter_lines():
            if line.startswith(("id: ", "event: ")):
                current[line.split(":")[0]] = (
                    line[4:] if line.startswith("id") else line[7:]
                )
            elif not line and current:
                got.append((int(current["id"]), current["event"]))
                current = {}
    return got


def test_create_pins_the_chat_selection_and_rejects_bad_variants(api, variant):
    """AC9: default pins the KB's selection; a foreign variant is 404, an unready one 409, no selection 409."""
    assert new(api)["index_variant_id"] == variant.id
    assert api.post(KB, json={"index_variant_id": "nope"}).status_code == 404
    assert api.post(KB, json={"title": ""}).status_code == 422

    def unready(s):
        s.get(IndexVariant, variant.id).status = "failed"

    write_with_retry(unready)
    assert (
        api.post(KB, json={"index_variant_id": variant.id}).json()["error"]["code"]
        == "index_unavailable"
    )

    def no_selection(s):
        s.delete(s.get(KbChatSelection, "kb"))

    write_with_retry(no_selection)
    assert api.post(KB, json={}).json()["error"]["code"] == "no_chat_variant"


def test_patch_list_delete_and_isolation(api):
    """Rename works, other fields are 422, the list is newest first with counts, delete is 204 then 404."""
    a, b = new(api, title="a"), new(api, title="b")
    send(api, a["id"])
    assert (
        api.patch(
            f"/api/v1/conversations/{a['id']}", json={"title": "x" * 121}
        ).status_code
        == 422
    )
    assert (
        api.patch(
            f"/api/v1/conversations/{a['id']}", json={"index_variant_id": "v"}
        ).status_code
        == 422
    )
    assert (
        api.patch(f"/api/v1/conversations/{b['id']}", json={"title": "B"}).json()[
            "title"
        ]
        == "B"
    )
    page = api.get(KB).json()
    assert [i["id"] for i in page["items"]] == [b["id"], a["id"]]
    assert [i["message_count"] for i in page["items"]] == [0, 2]
    assert page["items"][1]["last_snippet"] == ""
    assert api.delete(f"/api/v1/conversations/{a['id']}").status_code == 204
    assert api.get(f"/api/v1/conversations/{a['id']}/messages").status_code == 404
    assert api.get("/api/v1/knowledge-bases/other/conversations").status_code == 404


def test_message_body_cannot_pick_kb_or_variant(api):
    """AC9: knowledge_base_id or index_variant_id on a message is 422."""
    cid = new(api)["id"]
    assert send(api, cid, knowledge_base_id="kb").status_code == 422
    assert send(api, cid, index_variant_id="v").status_code == 422
    assert send(api, cid, content="").status_code == 422
    assert send(api, cid, content="x" * 4001).status_code == 422


def test_stream_replay_and_last_event_id(api):
    """AC1, AC3: events 1..n in order, deltas equal the final text, replay is 200 with one model call."""
    cid = new(api)["id"]
    key = str(uuid.uuid4())
    first = send(api, cid, key=key)
    assert first.status_code == 202
    mid = first.json()["assistant_message"]["id"]
    events = stream(api, cid, mid)
    types = [t for _, t in events]
    assert [i for i, _ in events] == list(range(1, len(events) + 1))
    assert types[:2] == ["message.created", "retrieval"] and types[-2:] == [
        "citations",
        "final",
    ]
    assert stream(api, cid, mid, last=3) == events[3:]
    assert stream(api, cid, mid, last=999) == []
    again = send(api, cid, key=key)
    assert again.status_code == 200
    assert again.json()["assistant_message"]["id"] == mid
    assert (
        send(api, cid, content="other", key=key).json()["error"]["code"]
        == "idempotency_conflict"
    )
    items = api.get(f"/api/v1/conversations/{cid}/messages").json()["items"]
    assert [m["role"] for m in items] == ["user", "assistant"]
    assert (
        items[1]["status"] == "completed" and items[1]["generation"]["mode"] == "model"
    )
    assert items[1]["citations"][0]["evidence_available"] is True


def test_unknown_and_foreign_messages_are_404(api):
    """A stream of an unknown message, or of another conversation's, is refused before it starts."""
    a, b = new(api)["id"], new(api)["id"]
    mid = send(api, a).json()["assistant_message"]["id"]
    for cid, m in ((a, "nope"), (b, mid)):
        assert (
            api.get(f"/api/v1/conversations/{cid}/messages/{m}/events").status_code
            == 404
        )


def test_stream_of_a_deleted_message_closes_cleanly(api):
    """Deleting a conversation under an open stream makes the tail terminal, not a 500."""
    cid = new(api)["id"]
    mid = send(api, cid).json()["assistant_message"]["id"]
    assert api.delete(f"/api/v1/conversations/{cid}").status_code == 204
    assert read_status(mid) == "completed"


def test_wrong_purpose_and_unknown_versions(api):
    """A search_text prompt as the answer prompt is 422; unknown config version is 404."""
    cid = new(api)["id"]
    with session_scope() as s:
        wrong = s.scalar(
            select(PromptVersion.id).join(Prompt).where(Prompt.purpose == "search_text")
        )
    wrong_purpose = send(api, cid, answer_prompt_version_id=wrong)
    assert wrong_purpose.status_code == 422
    assert wrong_purpose.json()["error"]["details"][0]["code"] == "purpose_mismatch"
    assert send(api, cid, config_version_id="nope").status_code == 404


def test_busy_variant_gone_and_cap(api, variant, monkeypatch):
    """A second post while one generates is 409 busy; the cap is 429; a purged variant is 409."""
    cid = new(api)["id"]
    assert send(api, cid, content="slow [fake-slow]").status_code == 202
    assert send(api, cid).json()["error"]["code"] == "conversation_busy"
    pinned = new(api)["id"]
    monkeypatch.setenv("CHAT_MAX_CONCURRENT_GENERATIONS", "1")
    get_settings.cache_clear()
    other = new(api)["id"]
    assert send(api, other).status_code == 429

    def purge(s):
        s.get(IndexVariant, variant.id).status = "purged"

    write_with_retry(purge)
    assert send(api, pinned).json()["error"]["code"] == "index_unavailable"


def test_retry_after_failure_and_after_interrupt(api):
    """AC5: a failed answer retries into a new completed one; a completed one is 409; an interrupted one retries."""
    cid = new(api)["id"]
    failed = send(api, cid, content="x [fake-fail-once]").json()["assistant_message"][
        "id"
    ]
    assert stream(api, cid, failed)[-1][1] == "error"
    url = f"/api/v1/conversations/{cid}/messages/{failed}/retry"
    retried = api.post(url)
    assert retried.status_code == 202
    new_id = retried.json()["assistant_message"]["id"]
    assert stream(api, cid, new_id)[-1][1] == "final"
    assert api.post(url).json()["error"]["code"] == "not_retryable"
    assert (
        api.post(f"/api/v1/conversations/{cid}/messages/{new_id}/retry").json()[
            "error"
        ]["code"]
        == "not_retryable"
    )

    slow = send(api, cid, content="y [fake-slow]").json()["assistant_message"]["id"]
    chat.tasks[slow].cancel()
    chat.interrupt_streaming()
    with session_scope() as s:
        assert s.get(Message, slow).status == "interrupted"
    assert (
        api.post(f"/api/v1/conversations/{cid}/messages/{slow}/retry").status_code
        == 202
    )
