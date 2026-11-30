from functools import lru_cache

import chromadb
import httpx
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from app.ai import embedding_model
from app.config import get_settings
from app.models import IndexVariant


@lru_cache
def chroma_client() -> chromadb.ClientAPI:
    """The shared HTTP client. Chroma connects eagerly and raises ValueError when unreachable, a live client raises
    httpx.ConnectError; converting here gives every caller one transport error type."""
    settings = get_settings()
    try:
        return chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
    except ValueError as exc:
        raise httpx.ConnectError(str(exc)) from exc


def chroma_store(variant: IndexVariant, embedding: Embeddings | None = None) -> Chroma:
    """The variant's collection (created on first use, cosine or as configured). Queries embed with the
    variant's own model; the index stage passes StoredVectors so it never calls the provider."""
    params = variant.embedding_params
    return Chroma(
        client=chroma_client(),
        collection_name=variant.collection_name,
        embedding_function=embedding
        or embedding_model(
            variant.embedding_model,
            params["dimensions"],
            batch_size=params["batch_size"],
            timeout_s=params["timeout_s"],
            max_retries=params["max_retries"],
        ),
        collection_configuration={
            "hnsw": {"space": variant.distance_metric, **params["hnsw"]}
        },
    )
