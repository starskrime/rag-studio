"""Live: five short chunks embedded with the real text-embedding-3-small through the four index stages.

Run once, by hand, in the worker image with the key in `.env` (only read from the environment, never printed):

    docker compose exec -T -e RAG_FAKE_AI=false worker uv run pytest tests/integration/test_embed_live.py -m live -q -s

Billing is bounded: five sentences of at most 40 tokens, one stage batch plus one extra raw call for the provider
usage. Measured values go to examples/data/spike-results/t11-live.json (git-ignored).
"""

import json
import os
from pathlib import Path

import pytest

from app.ai import embedding_model
from app.config import get_settings
from tests.integration.test_index_stages import FOUR, count, variants
from tests.integration.test_prepare_embed_stages import seed_run, stage_of, text_chunk

MODEL = "text-embedding-3-small"
RESULTS = (
    Path(__file__).resolve().parents[3] / "examples/data/spike-results/t11-live.json"
)
SENTENCES = [
    "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks.",
    "We propose a new simple network architecture, the Transformer, based solely on attention mechanisms.",
    "The Transformer allows for significantly more parallelization.",
    "An attention function maps a query and a set of key-value pairs to an output.",
    "Self-attention relates different positions of a single sequence to compute a representation of it.",
]

pytestmark = [
    pytest.mark.live,
    pytest.mark.slow,
    pytest.mark.skipif(
        not os.environ.get("OPENAI_API_KEY"),
        reason="Blocked: OPENAI_API_KEY is not set",
    ),
]


def test_real_embeddings_have_native_size_and_fill_the_collection(env, monkeypatch):
    """The real model returns 1536-dimension vectors for every eligible chunk; the token estimate and provider usage are recorded."""
    monkeypatch.setenv("RAG_FAKE_AI", "false")
    get_settings.cache_clear()
    RESULTS.parent.mkdir(exist_ok=True)  # created before any API call
    run_id = seed_run(env, [text_chunk(t) for t in SENTENCES], monkeypatch, stages=FOUR)
    (variant,) = variants()
    embedder = embedding_model(
        MODEL, None, batch_size=len(SENTENCES), timeout_s=60, max_retries=0
    )
    usage = embedder.client.create(input=SENTENCES, model=MODEL).usage
    estimated = stage_of(run_id, "embed").counts["tokens_estimated"]
    RESULTS.write_text(
        json.dumps(
            {
                "model": variant.embedding_model,
                "dimensions": variant.embedding_dimensions,
                "tokens_estimated": estimated,
                "provider_prompt_tokens": usage.prompt_tokens,
            },
            indent=2,
        )
    )
    print(f"estimated {estimated} tokens, provider reported {usage.prompt_tokens}")

    assert variant.status == "ready"
    assert variant.embedding_model == MODEL
    assert variant.embedding_dimensions == 1536
    assert count(variant) == len(SENTENCES)
