"""Live (T15): one real chat answer through the API over an already indexed variant of the sample paper.

Run once, by hand, with the API running with RAG_FAKE_AI=false and a key, and the key also exported here (only checked
for presence, never printed):

    LIVE_KB_ID=<kb> LIVE_VARIANT_ID=<variant> API_PORT=8100 uv run pytest tests/integration/test_chat_live.py -m live -q -s

Billing is bounded: one profile copy with gpt-6-luna (the cheapest chat model in the catalog), one question with no
history so no rewrite call, no retry (max_retries 0), a 4000-token output limit that leaves room for reasoning models.
Results go to examples/data/spike-results/t15-live.json (git-ignored) before any assertion.
"""

import json
import os
import time
import uuid
from pathlib import Path

import httpx
import pytest

QUESTION = "What is the scaled dot-product attention equation?"
MODEL = "gpt-6-luna"
RESULTS = (
    Path(__file__).resolve().parents[3] / "examples/data/spike-results/t15-live.json"
)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not (
            os.environ.get("OPENAI_API_KEY")
            and os.environ.get("LIVE_KB_ID")
            and os.environ.get("LIVE_VARIANT_ID")
        ),
        reason="Blocked: OPENAI_API_KEY, LIVE_KB_ID and LIVE_VARIANT_ID are required",
    ),
]


def test_answer_cites_a_source_holding_the_attention_equation():
    """A real answer cites a valid source whose text holds the equation; the results are saved before asserting."""
    RESULTS.parent.mkdir(
        parents=True, exist_ok=True
    )  # created before the first API call
    client = httpx.Client(
        base_url=f"http://localhost:{os.environ.get('API_PORT', '8100')}/api/v1",
        timeout=60,
    )
    default = next(
        p
        for p in client.get("/config-profiles").json()["items"]
        if p["name"] == "default"
    )
    effective = client.get(f"/config-versions/{default['latest_version_id']}").json()[
        "effective"
    ]
    effective["generation"] |= {
        "model": MODEL,
        "max_output_tokens": 4000,
        "max_retries": 0,
    }
    profile = client.post(
        "/config-profiles",
        json={"name": f"live-t15-{uuid.uuid4().hex[:8]}", "effective": effective},
    ).json()
    conversation = client.post(
        f"/knowledge-bases/{os.environ['LIVE_KB_ID']}/conversations",
        json={"title": "live", "index_variant_id": os.environ["LIVE_VARIANT_ID"]},
    ).json()
    accepted = client.post(
        f"/conversations/{conversation['id']}/messages",
        json={
            "content": QUESTION,
            "idempotency_key": str(uuid.uuid4()),
            "config_version_id": profile["latest_version_id"],
        },
    ).json()
    message_id = accepted["assistant_message"]["id"]
    deadline = time.monotonic() + 120
    message = accepted["assistant_message"]
    while message["status"] in ("pending", "streaming") and time.monotonic() < deadline:
        time.sleep(2)
        items = client.get(f"/conversations/{conversation['id']}/messages").json()[
            "items"
        ]
        message = next(m for m in items if m["id"] == message_id)
    run = (
        client.get(f"/retrieval-runs/{message['retrieval_run_id']}").json()
        if message.get("retrieval_run_id")
        else {}
    )
    sources = {s["source_id"]: s for s in run.get("selected_sources", [])}
    RESULTS.write_text(
        json.dumps(
            {
                "question": QUESTION,
                "status": message["status"],
                "model": message.get("model"),
                "usage": message.get("usage"),
                "cost": message.get("cost"),
                "latency_ms": message.get("latency_ms"),
                "error": message.get("error"),
                "answer": message.get("content"),
                "citations": [
                    {
                        "source_id": c["source_id"],
                        "filename": c["filename"],
                        "primary_page": c["primary_page"],
                        "boxes": len(c["bbox_frac"]),
                    }
                    for c in message.get("citations", [])
                ],
            },
            indent=2,
        )
    )
    print(f"status {message['status']}, {len(message.get('citations', []))} citations")

    assert message["status"] == "completed"
    assert message["citations"]
    assert any(
        "softmax" in sources[c["source_id"]]["text"].lower()
        or "sqrt" in sources[c["source_id"]]["text"].lower()
        for c in message["citations"]
        if c["source_id"] in sources
    )
