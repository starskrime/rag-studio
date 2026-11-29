"""S6: Chroma behind langchain_chroma (plan D22), against the compose `chroma` service. No OpenAI calls.

`python s06_chroma.py` runs everything and leaves one collection behind; after `docker compose restart chroma`,
`python s06_chroma.py after-restart` checks that it survived (its own result file, s06-restart.json).
"""

import hashlib
import importlib.metadata
import os
import sys
import time

import chromadb
import numpy as np
from chromadb.errors import ChromaError
from common import measure, write_result
from langchain_chroma import Chroma
from langchain_classic.embeddings import CacheBackedEmbeddings
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.stores import InMemoryByteStore

DIM = 8
COSINE = {"hnsw": {"space": "cosine"}}
PERSIST = "s06_persist"
client = chromadb.HttpClient(
    host=os.environ.get("CHROMA_HOST", "chroma"),
    port=int(os.environ.get("CHROMA_PORT", "8000")),
)


def error_of(fn) -> str:
    """'accepted', or the exception type and the start of its message."""
    try:
        fn()
    except (ValueError, ChromaError) as e:
        return f"{type(e).__name__}: {str(e)[:240]}"
    return "accepted"


def names() -> list[str]:
    return [c.name for c in client.list_collections()]


def drop(name: str) -> None:
    if name in names():
        client.delete_collection(name)


def fresh(name: str, **kwargs):
    """A new raw collection with embedding_function=None (the default ONNX embedder must never be used)."""
    drop(name)
    return client.create_collection(name, embedding_function=None, **kwargs)


def cosine_distance(a, b) -> float:
    a, b = np.asarray(a), np.asarray(b)
    return float(1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


class CountingEmbeddings(Embeddings):
    """Deterministic fake: the vector is seeded by the text's sha256. Counts the calls it receives."""

    def __init__(self):
        self.document_calls: list[int] = []
        self.query_calls = 0

    def _vector(self, text: str) -> list[float]:
        seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")
        return np.random.default_rng(seed).normal(size=DIM).tolist()

    def embed_documents(self, texts):
        self.document_calls.append(len(texts))
        return [self._vector(t) for t in texts]

    def embed_query(self, text):
        self.query_calls += 1
        return self._vector(text)


def lc_store(name: str, embedding: Embeddings, **config) -> Chroma:
    """D22: Chroma over the HTTP client; cosine through collection_configuration unless `config` says otherwise."""
    return Chroma(
        client=client,
        collection_name=name,
        embedding_function=embedding,
        **(config or {"collection_configuration": COSINE}),
    )


def raw_client_checks() -> dict:
    rng = np.random.default_rng(0)
    vectors = rng.normal(size=(20, DIM))
    ids = [f"v{i}" for i in range(20)]
    docs = [f"doc {i}" for i in range(20)]
    metas = [
        {"kb": "a" if i % 2 else "b", "page": i, "tags": ["x", "y"]} for i in range(20)
    ]

    col = fresh("s06_raw", configuration=COSINE)
    col.upsert(ids=ids, embeddings=vectors.tolist(), documents=docs, metadatas=metas)
    query = rng.normal(size=DIM)
    res = col.query(
        query_embeddings=[query.tolist()],
        n_results=3,
        include=["documents", "metadatas", "distances"],
    )
    by_hand = [cosine_distance(query, vectors[int(i[1:])]) for i in res["ids"][0]]
    # Both ways of asking for cosine, then which one the index really uses (L2 and cosine rank and measure differently).
    legacy = fresh("s06_legacy", metadata={"hnsw:space": "cosine"})
    legacy.upsert(ids=ids, embeddings=vectors.tolist())
    legacy_d = legacy.query(
        query_embeddings=[query.tolist()], n_results=1, include=["distances"]
    )
    default = fresh("s06_default")
    default.upsert(ids=ids, embeddings=vectors.tolist())
    default_d = default.query(
        query_embeddings=[query.tolist()], n_results=1, include=["distances"]
    )
    both = error_of(
        lambda: fresh(
            "s06_both", configuration=COSINE, metadata={"hnsw:space": "cosine"}
        )
    )

    one = fresh("s06_types")
    vec = [vectors[0].tolist()]

    def meta_error(meta):
        return error_of(lambda: one.upsert(ids=["m"], embeddings=vec, metadatas=[meta]))

    types = {
        "list_of_str": meta_error({"k": ["a", "b"]}),
        "list_of_int": meta_error({"k": [1, 2]}),
        "empty_list": meta_error({"k": []}),
        "mixed_list": meta_error({"k": ["a", 1]}),
        "nested_list": meta_error({"k": [["a"]]}),
        "none_value": meta_error({"k": None}),
        "dict_value": meta_error({"k": {"a": 1}}),
        "bool_value": meta_error({"k": True}),
    }
    one.upsert(ids=["n"], embeddings=vec, metadatas=[{"k": None, "j": 1}])
    none_readback = one.get(ids=["n"])["metadatas"][0]
    # Does metadata of a deleted collection reach records of other collections? A key unique to this run tells.
    leak = {}
    for kind, value in (("list", ["x"]), ("scalar", "x")):
        key = f"leak_{kind}_{time.time_ns()}"
        src = fresh("s06_leak_src")
        src.upsert(ids=["s"], embeddings=vec, metadatas=[{key: value}])
        created_before = fresh("s06_leak_before")
        client.delete_collection("s06_leak_src")
        created_after = fresh("s06_leak_after")
        leaked = {}
        for label, target in (
            ("created_before_delete", created_before),
            ("created_after_delete", created_after),
        ):
            target.upsert(ids=["p"], embeddings=vec, metadatas=[{"j": 1}])
            leaked[label] = key in target.get(ids=["p"])["metadatas"][0]
        leak[kind] = leaked
    contains = col.get(where={"tags": {"$contains": "x"}}, include=[])["ids"]
    and_filter = col.get(
        where={"$and": [{"kb": "a"}, {"page": {"$gte": 10}}]}, include=["metadatas"]
    )
    return {
        "configuration_readback": col.configuration,
        "legacy_metadata_configuration_readback": legacy.configuration,
        "default_configuration_readback": default.configuration,
        "both_configuration_and_metadata": both,
        "top3_ids": res["ids"][0],
        "top3_chroma_distances": res["distances"][0],
        "top3_by_hand_1_minus_cosine": by_hand,
        "max_abs_diff_distance_vs_hand": max(
            abs(a - b) for a, b in zip(res["distances"][0], by_hand, strict=True)
        ),
        "legacy_metadata_top1_distance": legacy_d["distances"][0][0],
        "default_top1_distance": default_d["distances"][0][0],
        "default_top1_by_hand_cosine": cosine_distance(
            query, vectors[int(default_d["ids"][0][0][1:])]
        ),
        "metadata_types": types,
        "none_value_key_stored": "k" in none_readback,
        "none_value_other_key_kept": none_readback.get("j") == 1,
        "metadata_leak_after_delete_collection": leak,
        "list_metadata_contains_filter_hits": len(contains),
        "and_filter_ids": and_filter["ids"],
        "and_filter_all_match": all(
            m["kb"] == "a" and m["page"] >= 10 for m in and_filter["metadatas"]
        ),
        "max_batch_size": client.get_max_batch_size(),
        "dimension_mismatch": error_of(
            lambda: col.upsert(ids=["bad"], embeddings=[[0.1] * (DIM + 1)])
        ),
    }


def langchain_checks() -> dict:
    out: dict = {}
    docs = [
        Document(
            page_content=f"chunk {i}",
            metadata={"kb": "a" if i % 2 else "b", "page": i, "tags": ["x", "y"]},
        )
        for i in range(10)
    ]
    ids = [f"c{i}" for i in range(10)]
    for name in ("s06_lc", "s06_lc_legacy", "s06_lc_cached"):
        drop(name)

    # Cosine: the two knobs of the pinned langchain-chroma.
    emb = CountingEmbeddings()
    store = lc_store("s06_lc", emb)
    lc_store(
        "s06_lc_legacy", emb, collection_metadata={"hnsw:space": "cosine"}
    )  # creates the collection
    out["collection_configuration_readback"] = client.get_collection(
        "s06_lc"
    ).configuration
    out["collection_metadata_readback"] = client.get_collection(
        "s06_lc_legacy"
    ).configuration

    # Idempotent re-upsert, with a changed text on the second pass; no cache, so every add re-embeds.
    store.add_documents(docs, ids=ids)
    changed = [
        d.model_copy(update={"page_content": d.page_content + " v2"}) for d in docs[:3]
    ]
    store.add_documents(changed + docs[3:], ids=ids)
    got = store.get(ids=ids[:4], include=["documents"])
    out["reupsert"] = {
        "count_after_two_adds": store._collection.count(),
        "texts_of_first_four": dict(zip(got["ids"], got["documents"], strict=True)),
        "embedder_document_calls_without_cache": emb.document_calls,
    }

    # Score: distance, checked against the fake's own vectors.
    emb = CountingEmbeddings()
    store = lc_store("s06_lc", emb)
    hits = store.similarity_search_with_score("chunk 4 v2", k=3, filter={"kb": "b"})
    hand = [
        cosine_distance(emb._vector("chunk 4 v2"), emb._vector(d.page_content))
        for d, _ in hits
    ]
    out["search"] = {
        "hits": [(d.page_content, d.metadata["kb"], s) for d, s in hits],
        "by_hand_1_minus_cosine": hand,
        "all_hits_match_filter": all(d.metadata["kb"] == "b" for d, _ in hits),
        "and_filter_hits": len(
            store.similarity_search(
                "chunk", k=10, filter={"$and": [{"kb": "a"}, {"page": {"$gte": 5}}]}
            )
        ),
        "relevance_scores_default_fn": [
            s
            for _, s in store.similarity_search_with_relevance_scores(
                "chunk 4 v2", k=3, filter={"kb": "b"}
            )
        ],
    }

    page = store.get(
        include=["embeddings", "documents", "metadatas"], limit=4, offset=0
    )
    nxt = store.get(include=["embeddings", "documents", "metadatas"], limit=4, offset=4)
    out["get"] = {
        "keys": sorted(page),
        "embedding_dim": len(page["embeddings"][0]),
        "embedding_type": type(page["embeddings"]).__name__,
        "pages_disjoint": not set(page["ids"]) & set(nxt["ids"]),
        "page_sizes": [len(page["ids"]), len(nxt["ids"])],
        "stored_vector_equals_embedder": bool(
            np.allclose(page["embeddings"][0], emb._vector(page["documents"][0]))
        ),
        "where_filtered_ids": store.get(where={"kb": "a"}, include=[])["ids"],
        "list_metadata_roundtrip": page["metadatas"][0]["tags"],
    }

    # CacheBackedEmbeddings: embed stage first, then index: the index step must not call the embedder again.
    inner = CountingEmbeddings()
    cached = CacheBackedEmbeddings.from_bytes_store(
        inner, InMemoryByteStore(), namespace="s06-fake-8d"
    )
    texts = [d.page_content for d in docs]
    cached.embed_documents(texts)
    after_embed_stage = list(inner.document_calls)
    stage = lc_store("s06_lc_cached", cached)
    stage.add_documents(docs, ids=ids)
    stage.add_documents(docs, ids=ids)
    stage.similarity_search("chunk 1", k=2)
    stage.similarity_search("chunk 1", k=2)
    out["cache_backed"] = {
        "underlying_document_calls_after_embed_stage": after_embed_stage,
        "underlying_document_calls_after_two_add_documents": inner.document_calls,
        "underlying_query_calls_after_two_searches": inner.query_calls,
    }

    # Cleanup.
    stage.delete(ids=ids[:2])
    out["delete_ids_count"] = stage._collection.count()
    stage.delete_collection()
    client.delete_collection("s06_lc_legacy")
    store.delete_collection()
    out["listed_after_delete_collection"] = [
        n for n in names() if n.startswith("s06_lc")
    ]
    return out


def main() -> None:
    if sys.argv[1:] == ["after-restart"]:
        col = client.get_collection(PERSIST)
        result = {
            "count": col.count(),
            "configuration": col.configuration,
            "heartbeat_ok": client.heartbeat() > 0,
        }
        client.delete_collection(PERSIST)
        write_result("s06-restart", result)
        return

    with measure() as total:
        result = {
            "packages": {
                p: importlib.metadata.version(p)
                for p in (
                    "chromadb",
                    "langchain-chroma",
                    "langchain-core",
                    "langchain-classic",
                    "numpy",
                )
            },
            "server_get_version": client.get_version(),
            "raw": raw_client_checks(),
            "langchain": langchain_checks(),
        }
        col = fresh(PERSIST, configuration=COSINE)
        col.upsert(
            ids=[f"p{i}" for i in range(5)],
            embeddings=np.random.default_rng(2).normal(size=(5, DIM)).tolist(),
        )
        result["count_before_restart"] = col.count()
    for name in names():
        if name != PERSIST:
            client.delete_collection(name)
    write_result("s06", {**result, "total": total})


if __name__ == "__main__":
    main()
