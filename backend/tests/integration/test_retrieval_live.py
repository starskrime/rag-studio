"""Live (AC14): one real evidence search through `POST /retrieval/search` against an already indexed variant.

Run once, by hand, with the API running with RAG_FAKE_AI=false and a key, and the key also exported here (only checked
for presence, never printed):

    LIVE_KB_ID=<kb> LIVE_VARIANT_ID=<variant> API_PORT=8100 uv run pytest tests/integration/test_retrieval_live.py -m live -q -s

Billing is bounded: one query embedding, no history so no rewrite call, no retry. Results go to
examples/data/spike-results/t14-live.json (git-ignored) before any assertion.
"""

import json
import os
from pathlib import Path

import httpx
import pytest

QUERY = "What is the scaled dot-product attention equation?"
RESULTS = (
    Path(__file__).resolve().parents[3] / "examples/data/spike-results/t14-live.json"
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


def test_evidence_search_returns_the_attention_equation_chunk():
    """A real evidence search selects a chunk holding the attention equation; the results are saved before asserting."""
    RESULTS.parent.mkdir(parents=True, exist_ok=True)  # created before the API call
    base = f"http://localhost:{os.environ.get('API_PORT', '8100')}/api/v1"
    response = httpx.post(
        f"{base}/retrieval/search",
        json={
            "knowledge_base_id": os.environ["LIVE_KB_ID"],
            "index_variant_id": os.environ["LIVE_VARIANT_ID"],
            "query": QUERY,
            "mode": "evidence",
            "top_k": 8,
        },
        timeout=60,
    )
    body = response.json() if response.is_success else {}
    sources = body.get("sources", [])
    RESULTS.write_text(
        json.dumps(
            {
                "status": response.status_code,
                "query": QUERY,
                "rewritten_query": body.get("rewritten_query"),
                "retrieval_run_id": body.get("retrieval_run_id"),
                "budgets": body.get("budgets"),
                "counts": body.get("metrics", {}).get("counts"),
                "sources": [
                    {
                        "source_id": s["source_id"],
                        "chunk_id": s["chunk_id"],
                        "pages": s["pages"],
                        "section_path": s["section_path"],
                        "content_hash": s["content_hash"],
                        "asset_kinds": [a["kind"] for a in s["assets"]],
                    }
                    for s in sources
                ],
            },
            indent=2,
        )
    )
    print(f"status {response.status_code}, {len(sources)} sources")

    assert response.status_code == 200
    assert sources
    assert any(
        "softmax" in s["text"].lower()
        or "sqrt" in s["text"].lower()
        or any(a["kind"] == "formula_crop" for a in s["assets"])
        for s in sources
    )
