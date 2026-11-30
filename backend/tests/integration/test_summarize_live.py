"""AC14: the real partition, chunk, classify chain on the Transformer paper, then three real summarization calls.

Run once, by hand, in the worker image with the repo mounted and the key in `.env`
(the key is only read from the environment, never printed or written):

    docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec -T worker sh -c 'cd /repo/backend && python -m pytest -m "live and slow" tests/integration/test_summarize_live.py -q -s'

Billing is bounded: the model is the cheapest vision and structured-output chat model in the T06 catalog
(`gpt-6-luna`; the research notes in docs/research/backend-libraries.md list it as the small tier, priced
below every other catalog chat model), only three chunks are kept (Figure 1, one table, the softmax formula),
`max_retries` is 0 and `concurrency` 1, so each call is made exactly once and a failure is recorded, not retried.
Measured values go to examples/data/spike-results/t10-live.json (git-ignored). The price (0.10 / 0.50 per 1M tokens, docs/research/backend-libraries.md) is set by hand in the snapshot.
"""

import json
import os
import shutil
from pathlib import Path

import pytest
from sqlalchemy import delete

from app.config import get_settings
from app.db import write_with_retry
from app.ingestion import chunk, pipeline, summarize
from app.models import Chunk, ConfigVersion
from app.pipeline_config import save_version
from tests.integration.test_chunk_paper import PAPER
from tests.integration.test_chunk_stage import rows
from tests.integration.test_partition_stage import DOC, run_stage, status
from tests.integration.test_summarize_stage import rows_of, run_state

MODEL = "gpt-6-luna"
RESULTS = PAPER.parent / "spike-results/t10-live.json"

pytestmark = [
    pytest.mark.live,
    pytest.mark.slow,
    pytest.mark.skipif(
        not os.environ.get("OPENAI_API_KEY"), reason="needs OPENAI_API_KEY"
    ),
    pytest.mark.skipif(
        not PAPER.exists(), reason="run examples/download_transformer_paper.py"
    ),
]


def three_chunks(ctx):
    """Delete every chunk but Figure 1, one table and the softmax formula, then run the real stage."""
    live = [c for c in rows(ctx.run_id) if c.summarization_required]
    figure = next(
        c for c in live if "image" in c.modalities and "Figure 1:" in c.original_text
    )
    table = next(c for c in live if c.table_html)
    formula = next(
        c for c in live if "formula" in c.modalities and "softmax" in c.original_text
    )
    keep = {figure.id, table.id, formula.id}
    assert len(keep) == 3
    ctx.write(
        lambda s: s.execute(
            delete(Chunk).where(Chunk.run_id == ctx.run_id, Chunk.id.not_in(keep))
        )
    )
    return summarize.summarize_stage(ctx)


def test_three_real_chunks_are_summarized_and_measured(env):
    """AC14: image, table and formula chunks each get one real structured result with usage; the numbers go to a file."""
    target = Path(get_settings().storage_root) / f"documents/{DOC}/original.pdf"
    target.parent.mkdir(parents=True)
    shutil.copy(PAPER, target)

    def configure(s):
        v = s.get(ConfigVersion, env)
        eff = {
            **v.effective,
            "summarization": {
                **v.effective["summarization"],
                "model": MODEL,
                "max_retries": 0,
                "concurrency": 1,
            },
            "pricing": {
                **v.effective["pricing"],
                "models": {MODEL: {"input_per_1m": 0.10, "output_per_1m": 0.50}},
            },
        }
        return save_version(
            s, v.profile_id, effective=eff, note=None, parent_revision=v.revision
        )[0].id

    pipeline.STAGES["chunk"] = chunk.chunk_stage
    pipeline.STAGES["classify"] = chunk.classify_stage
    pipeline.STAGES["summarize"] = three_chunks
    run_id = run_stage(write_with_retry(configure))

    by_id = {c.id: c for c in rows(run_id)}
    measured = [
        {
            "modalities": by_id[r.chunk_id].modalities,
            "status": r.status,
            "model": r.model,
            "provider_model": r.provider_model,
            "usage": r.usage,
            "duration_ms": r.duration_ms,
            "cost": r.cost,
            "error": r.error,
            "search_text_chars": len(r.search_text or ""),
        }
        for r in rows_of(run_id)
    ]
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(
        json.dumps({"run_status": run_state(run_id)[0], "chunks": measured}, indent=2)
    )

    assert status(run_id) == "completed", run_state(run_id)[1]
    assert len(measured) == 3
    for m in measured:
        assert m["status"] == "completed" and m["search_text_chars"] > 0
        assert m["provider_model"] and m["usage"]["total_tokens"] > 0
