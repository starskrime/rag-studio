import pytest
import tiktoken


@pytest.fixture
def byte_encoding(monkeypatch):
    """A byte-level tiktoken encoding so token tests never download a vocabulary."""
    encoding = tiktoken.Encoding(
        name="bytes",
        pat_str=r"(?s).",
        mergeable_ranks={bytes([i]): i for i in range(256)},
        special_tokens={},
    )
    monkeypatch.setattr(tiktoken, "get_encoding", lambda name: encoding)
