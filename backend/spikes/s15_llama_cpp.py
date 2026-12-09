"""S15: local embeddings through llama.cpp server (llama-server --embeddings). No OpenAI calls.

Start the server on a GGUF first (see docs/spike.md S15), then from the worker image:
  LLAMA_URL=http://host.docker.internal:8191 uv run --no-sync python s15_llama_cpp.py
"""

import os
import time

import httpx
import numpy as np
from common import write_result
from langchain_openai import OpenAIEmbeddings

LLAMA = os.environ.get("LLAMA_URL", "http://embeddings:8080")
BATCH = 32
N_DOCS = 256
WORDS = [
    "attention",
    "transformer",
    "encoder",
    "decoder",
    "layer",
    "head",
    "query",
    "key",
    "value",
    "softmax",
    "embedding",
    "position",
    "residual",
    "norm",
    "dropout",
    "token",
    "sequence",
    "model",
    "training",
    "translation",
    "benchmark",
    "parallel",
    "recurrent",
    "convolution",
    "vector",
    "matrix",
    "weight",
]


def check() -> None:
    health = httpx.get(f"{LLAMA}/health", timeout=10).json()
    meta = httpx.get(f"{LLAMA}/v1/models", timeout=10).json()["data"][0]
    props = httpx.get(f"{LLAMA}/props", timeout=10).json()
    tokens = httpx.post(
        f"{LLAMA}/tokenize", json={"content": "The cat sits on the mat."}, timeout=10
    ).json()["tokens"]
    rng = np.random.default_rng(0)
    docs = [" ".join(rng.choice(WORDS, 200)) for _ in range(N_DOCS)]
    native = httpx.post(
        f"{LLAMA}/v1/embeddings",
        json={"input": docs[:8], "model": meta["id"]},
        timeout=60,
    ).json()["data"]
    client = OpenAIEmbeddings(
        base_url=f"{LLAMA}/v1",
        api_key="dummy",
        model=meta["id"],
        check_embedding_ctx_length=False,
        chunk_size=BATCH,
    )
    a = np.array([d["embedding"] for d in native])
    b = np.array(client.embed_documents(docs[:8]))
    cosine = (a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
    over = httpx.post(
        f"{LLAMA}/v1/embeddings",
        json={"input": "word " * 700, "model": "x"},
        timeout=60,
    )
    start = time.perf_counter()
    vectors = client.embed_documents(docs)
    wall = time.perf_counter() - start
    result = {
        "health": health,
        "model": meta["id"],
        "n_embd": meta["meta"]["n_embd"],
        "n_ctx_train": meta["meta"]["n_ctx_train"],
        "n_ctx": props["default_generation_settings"]["n_ctx"],
        "tokenize_count": len(tokens),
        "dims": len(vectors[0]),
        "l2_norm": float(np.linalg.norm(vectors[0])),
        "cosine_min": float(cosine.min()),
        "over_ctx_status": over.status_code,
        "over_ctx_message": over.json()["error"]["message"],
        "docs": N_DOCS,
        "batch": BATCH,
        "avg_chars": sum(map(len, docs)) / N_DOCS,
        "wall_s": round(wall, 2),
        "docs_per_s": round(N_DOCS / wall, 1),
    }
    write_result("s15_llama_cpp", result)
    assert result["dims"] == result["n_embd"]
    assert result["cosine_min"] > 0.999


if __name__ == "__main__":
    check()
