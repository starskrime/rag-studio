from functools import lru_cache

import chromadb
import httpx

from app.config import get_settings


@lru_cache
def chroma_client() -> chromadb.ClientAPI:
    """The shared HTTP client. Chroma connects eagerly and raises ValueError when unreachable, a live client raises
    httpx.ConnectError; converting here gives every caller one transport error type."""
    settings = get_settings()
    try:
        return chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
    except ValueError as exc:
        raise httpx.ConnectError(str(exc)) from exc
