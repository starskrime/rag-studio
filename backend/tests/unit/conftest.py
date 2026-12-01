import pytest
import tiktoken

from app.prompts import encoding_for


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
    encoding_for.cache_clear()  # encoding_for is lru_cached: drop it before and after
    yield
    encoding_for.cache_clear()


SHA = "a" * 64
OTHER_SHA = "b" * 64


@pytest.fixture
def manifest() -> list[dict]:
    """A manifest with one PDF (SHA) and one HTML (OTHER_SHA) document."""
    return [
        {"document_sha256": SHA, "filename": "paper.pdf"},
        {"document_sha256": OTHER_SHA, "filename": "page.html", "format": "html"},
    ]


@pytest.fixture
def make_case():
    """Build a valid raw case dict (answerable, one PDF anchor) with overrides."""

    def build(case_id: str = "c1", **overrides) -> dict:
        case = {
            "case_id": case_id,
            "question": f"Question {case_id}?",
            "expected_answer": "Answer.",
            "answer_criteria": ["states the answer"],
            "evidence_anchors": [{"document_sha256": SHA, "page": 1}],
            "modality": "text",
            "category": "facts",
            "difficulty": "easy",
            "answerable": True,
            "parent_case_id": None,
        }
        return case | overrides

    return build
