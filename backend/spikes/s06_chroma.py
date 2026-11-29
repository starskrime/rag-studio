"""S6: Chroma behind langchain_chroma (plan D22), against the compose `chroma` service. No OpenAI calls.

`python s06_chroma.py` runs everything and leaves one collection behind; after `docker compose restart chroma`,
`python s06_chroma.py after-restart` checks that it survived.
"""

import hashlib
import json
import os
import sys

import chromadb
import numpy as np
from common import RESULTS, measure, write_result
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
    except Exception as e:
        return f"{type(e).__name__}: {str(e)[:240]}"
    return "accepted"


def names() -> list[str]:
    return [c.name for c in client.list_collections()]


def fresh(name: str, **kwargs):
    """A new raw collection with embedding_function=None (the default ONNX embedder must never be used)."""
    if name in names():
        client.delete_collection(name)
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
        "none_value_stored_as": one.get(ids=["n"])["metadatas"][0],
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


def bulk_checks() -> dict:
    rng = np.random.default_rng(1)
    n, dim = 5000, 256
    col = fresh("s06_bulk", configuration=COSINE)
    vectors = rng.normal(size=(n, dim)).tolist()
    with measure() as upsert:
        for i in range(0, n, 1000):
            col.upsert(
                ids=[f"b{j}" for j in range(i, i + 1000)],
                embeddings=vectors[i : i + 1000],
            )
    with measure() as query:
        for v in vectors[:100]:
            col.query(query_embeddings=[v], n_results=10)
    client.delete_collection("s06_bulk")
    return {
        "vectors": n,
        "dim": dim,
        "upsert_wall_s": upsert["wall_s"],
        "query_100_wall_s": query["wall_s"],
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
        if name in names():
            client.delete_collection(name)

    # Cosine: the two knobs of the pinned langchain-chroma.
    emb = CountingEmbeddings()
    store = Chroma(
        client=client,
        collection_name="s06_lc",
        embedding_function=emb,
        collection_configuration=COSINE,
    )
    Chroma(  # constructing it creates the collection; only the readback below is used
        client=client,
        collection_name="s06_lc_legacy",
        embedding_function=emb,
        collection_metadata={"hnsw:space": "cosine"},
    )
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
    store = Chroma(
        client=client,
        collection_name="s06_lc",
        embedding_function=emb,
        collection_configuration=COSINE,
    )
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
    stage = Chroma(
        client=client,
        collection_name="s06_lc_cached",
        embedding_function=cached,
        collection_configuration=COSINE,
    )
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


def persist_marker() -> dict:
    col = fresh(PERSIST, configuration=COSINE)
    col.upsert(
        ids=[f"p{i}" for i in range(5)],
        embeddings=np.random.default_rng(2).normal(size=(5, DIM)).tolist(),
    )
    return {"count_before_restart": col.count()}


if sys.argv[1:] == ["after-restart"]:
    path = RESULTS / "s06.json"
    result = json.loads(path.read_text())
    col = client.get_collection(PERSIST)
    result["after_restart"] = {
        "count": col.count(),
        "configuration": col.configuration,
        "heartbeat_ok": client.heartbeat() > 0,
    }
    client.delete_collection(PERSIST)
    write_result(
        "s06", {k: v for k, v in result.items() if k not in ("sid", "machine")}
    )
else:
    with measure() as total:
        result = {
            "chromadb": chromadb.__version__,
            "server_version": client.get_version(),
            "raw": raw_client_checks(),
            "bulk": bulk_checks(),
            "langchain": langchain_checks(),
            "persist": persist_marker(),
        }
    for name in names():
        if name != PERSIST:
            client.delete_collection(name)
    write_result("s06", {**result, "total": total})
