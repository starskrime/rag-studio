"""Live (AC12): one real query embedding through `POST /retrieval/search` against an already indexed variant.

Run once, by hand, with the API running with RAG_FAKE_AI=false and a key, and the key also exported here (only checked
for presence, never printed):

    LIVE_KB_ID=<kb> LIVE_VARIANT_ID=<variant> API_PORT=8100 uv run pytest tests/integration/test_vectors_live.py -m live -q -s

Billing is bounded: exactly one embedding call of a four-word query, with the variant's own embedding model (the
query must live in the same vector space, so the model cannot be chosen here). Results go to
examples/data/spike-results/t13-live.json (git-ignored) before any assertion.
"""

import json
import os
from pathlib import Path

import httpx
import pytest

QUERY = "scaled dot-product attention"
RESULTS = (
    Path(__file__).resolve().parents[3] / "examples/data/spike-results/t13-live.json"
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


def test_real_query_embedding_ranks_chunks_by_cosine_distance():
    """A real embedded query returns ascending distances in the index's dimensions; the results are saved before asserting."""
    RESULTS.parent.mkdir(parents=True, exist_ok=True)  # created before the API call
    base = f"http://localhost:{os.environ.get('API_PORT', '8100')}/api/v1"
    response = httpx.post(
        f"{base}/retrieval/search",
        json={
            "knowledge_base_id": os.environ["LIVE_KB_ID"],
            "index_variant_id": os.environ["LIVE_VARIANT_ID"],
            "query": QUERY,
            "top_k": 5,
        },
        timeout=60,
    )
    body = response.json() if response.is_success else {}
    RESULTS.write_text(
        json.dumps(
            {
                "status": response.status_code,
                "query": QUERY,
                "model": body.get("index_variant", {}).get("embedding_model"),
                "dimensions": body.get("index_variant", {}).get("dimensions"),
                "metric": body.get("metric"),
                "tokens_estimated": body.get("embedding", {}).get("tokens_estimated"),
                "latency_ms": body.get("latency_ms"),
                "results": [
                    {
                        "chunk_id": r["chunk_id"],
                        "distance": r["distance"],
                        "snippet": r["document"][:160],
                    }
                    for r in body.get("results", [])
                ],
            },
            indent=2,
        )
    )
    print(f"status {response.status_code}, {len(body.get('results', []))} results")

    assert response.status_code == 200
    distances = [r["distance"] for r in body["results"]]
    assert distances and distances == sorted(distances)
    assert all(0 <= d <= 2 for d in distances)
