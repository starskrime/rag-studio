"""The token estimate never invents a number."""

import tiktoken

from app.prompts import encoding_for, estimate_tokens


def test_estimate_counts_system_and_user_with_encoding_name():
    """A loaded encoding yields exact per-field counts, their sum and the encoding name."""
    enc = tiktoken.get_encoding("o200k_base")
    system, user = "Be exact and brief.", "How many heads?"
    assert estimate_tokens(system, user) == {
        "system": len(enc.encode(system)),
        "user": len(enc.encode(user)),
        "total": len(enc.encode(system)) + len(enc.encode(user)),
        "encoding": "o200k_base",
        "approximate": True,
    }


def test_estimate_is_none_when_encoding_fails(monkeypatch):
    """A failing load gives None, not a guessed count (and is not cached)."""

    def offline(name):
        raise OSError("offline")

    monkeypatch.setattr(tiktoken, "get_encoding", offline)
    encoding_for.cache_clear()
    try:
        assert estimate_tokens("a", "b") is None
    finally:
        encoding_for.cache_clear()
