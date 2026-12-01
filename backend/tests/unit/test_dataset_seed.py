import json
from collections import Counter
from pathlib import Path

from app.evaluation.datasets import Rubric, content_hash, validate_cases

SEED = Path(__file__).parents[2] / "app/evaluation/transformer-v1.json"
PAPER_SHA = "bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697"
SPEC_QUESTIONS = [
    "What is the main contribution of the Transformer?",
    "Explain the encoder and decoder in Figure 1.",
    "What is the scaled dot-product attention equation?",
    "Why divide by the square root of the key dimension?",
    "Explain multi-head attention using Figure 2.",
    "What are the positional encoding equations?",
    "Compare self-attention and recurrent layer complexity.",
    "What BLEU scores are reported for the relevant translation tasks?",
    "Compare base and big model configurations.",
    "What does the paper say about GPT-5?",
]
MODALITIES = ("text", "diagram", "formula", "table", "cross_section")


def load() -> dict:
    return json.loads(SEED.read_text(encoding="utf-8"))


def test_seed_validates_with_no_issues() -> None:
    """The shipped seed passes the same validation as an import."""
    seed = load()
    _, _, issues = validate_cases(seed["cases"], seed["source_manifest"])
    assert issues == []


def test_seed_ids_unique_and_parents_resolve() -> None:
    """Case ids are unique, at least 20 cases, at least 5 follow-ups, every parent exists."""
    cases = load()["cases"]
    ids = [c["case_id"] for c in cases]
    assert len(cases) >= 20 and len(set(ids)) == len(ids)
    parents = [c["parent_case_id"] for c in cases if c.get("parent_case_id")]
    assert len(parents) >= 5 and set(parents) <= set(ids)


def test_seed_carries_the_ten_spec_questions_verbatim() -> None:
    """RAG_STUDIO_SPEC section 10 questions appear as exact strings."""
    questions = {c["question"] for c in load()["cases"]}
    assert set(SPEC_QUESTIONS) <= questions


def test_seed_covers_every_modality_and_abstains() -> None:
    """At least two cases per modality, and genuine unanswerable cases with modality none and no anchors."""
    cases = load()["cases"]
    counts = Counter(c["modality"] for c in cases)
    assert all(counts[m] >= 2 for m in MODALITIES)
    unanswerable = [c for c in cases if not c["answerable"]]
    assert len(unanswerable) >= 2
    assert any("GPT-5" in c["question"] for c in unanswerable)
    assert all(
        c["modality"] == "none" and not c["evidence_anchors"] for c in unanswerable
    )


def test_seed_answerable_cases_have_located_quotes() -> None:
    """Every answerable case has anchors with a quote on a page of the 15-page paper."""
    for case in load()["cases"]:
        if case["answerable"]:
            assert case["evidence_anchors"], case["case_id"]
            for a in case["evidence_anchors"]:
                assert a["quote"] and 1 <= a["page"] <= 15, case["case_id"]


def test_seed_manifest_pins_the_paper_and_hash_is_deterministic() -> None:
    """The manifest sha is the recorded paper edition, and hashing twice agrees."""
    seed = load()
    assert [m["document_sha256"] for m in seed["source_manifest"]] == [PAPER_SHA]
    hashes = []
    for _ in range(2):
        cases, entries, _ = validate_cases(seed["cases"], seed["source_manifest"])
        hashes.append(content_hash(cases, entries, Rubric(**seed["rubric"])))
    assert hashes[0] == hashes[1]
