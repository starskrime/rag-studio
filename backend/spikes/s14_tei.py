"""S14: local embeddings through TEI (docs/superpowers/plans/local-embeddings-plan.md, card 1). No OpenAI calls.

`python s14_tei.py download` puts the model snapshot into the hf_models volume (mounted rw at /hf_models);
`python s14_tei.py` checks the compose `embeddings` service: /info, /embed, OpenAIEmbeddings against /v1, docs/sec.
RSS is read from the host with `docker stats` (docs/spike.md S14).
"""

import os
import sys
import time

import httpx
import numpy as np
from common import write_result

REPO = "sentence-transformers/all-mpnet-base-v2"
PATTERNS = [
    "*.safetensors",
    "*.json",
    "tokenizer*",
    "*.txt",
    "1_Pooling/*",
    "modules.json",
]
TEI = os.environ.get("TEI_URL", "http://embeddings:80")
BATCH = 32  # TEI --max-client-batch-size default
N_DOCS = 256
WORDS = [
    "retrieval",
    "chunk",
    "table",
    "figure",
    "attention",
    "encoder",
    "decoder",
    "layer",
    "token",
    "vector",
    "index",
    "query",
    "answer",
    "citation",
    "page",
]


def download() -> None:
    from huggingface_hub import HfApi, snapshot_download

    sha = HfApi().model_info(REPO).sha
    plan = snapshot_download(REPO, revision=sha, allow_patterns=PATTERNS, dry_run=True)
    path = snapshot_download(
        REPO,
        revision=sha,
        local_dir=f"/hf_models/{REPO.replace('/', '--')}/{sha}",
        allow_patterns=PATTERNS,
    )
    write_result(
        "s14-download",
        {
            "repo": REPO,
            "sha": sha,
            "path": path,
            "dry_run_files": len(plan),
            "dry_run_bytes": sum(f.file_size for f in plan),
        },
    )


def check() -> None:
    from langchain_openai import OpenAIEmbeddings

    info = httpx.get(f"{TEI}/info").raise_for_status().json()
    rng = np.random.default_rng(0)
    # ~200-word texts, about one default chunk (plan section 3.3), deterministic.
    docs = [" ".join(rng.choice(WORDS, 200)) for _ in range(N_DOCS)]
    native = np.array(
        httpx.post(f"{TEI}/embed", json={"inputs": docs[:BATCH]}, timeout=120)
        .raise_for_status()
        .json()
    )
    client = OpenAIEmbeddings(
        base_url=f"{TEI}/v1",
        api_key="dummy",
        model=info["model_id"],
        check_embedding_ctx_length=False,
        chunk_size=BATCH,
    )
    compat = np.array(client.embed_documents(docs[:BATCH]))
    cosine = (native * compat).sum(axis=1) / (
        np.linalg.norm(native, axis=1) * np.linalg.norm(compat, axis=1)
    )
    start = time.perf_counter()
    client.embed_documents(docs)
    wall = time.perf_counter() - start
    result = {
        "info": {
            k: info.get(k)
            for k in (
                "model_id",
                "model_dtype",
                "max_input_length",
                "max_client_batch_size",
                "auto_truncate",
                "version",
            )
        },
        "dims": {"embed": native.shape[1], "openai_compat": compat.shape[1]},
        "cosine_min": float(cosine.min()),
        "docs": N_DOCS,
        "batch": BATCH,
        "avg_chars": sum(map(len, docs)) / N_DOCS,
        "wall_s": round(wall, 2),
        "docs_per_s": round(N_DOCS / wall, 1),
    }
    write_result("s14_tei", result)  # written before asserting (accepted lesson)
    assert result["dims"] == {"embed": 768, "openai_compat": 768}, result["dims"]
    assert result["cosine_min"] > 0.999, result["cosine_min"]


if __name__ == "__main__":
    download() if sys.argv[1:] == ["download"] else check()
