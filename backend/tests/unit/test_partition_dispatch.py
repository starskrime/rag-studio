"""The child calls the Unstructured function of the document's format (stubbed modules, no Unstructured needed)."""

import json
import sys
import types

import pytest

from app.ingestion import partition


@pytest.mark.parametrize(
    ("fmt", "module", "func"),
    [
        ("pdf", "pdf", "partition_pdf"),
        ("docx", "docx", "partition_docx"),
        ("html", "html", "partition_html"),
        ("txt", "text", "partition_text"),
    ],
)
def test_child_calls_only_the_partitioner_of_its_format(
    monkeypatch, tmp_path, fmt, module, func
):
    """Each format reaches its own partition function with the given parameters and nothing else."""
    calls = []
    for m, f in [("pdf", "partition_pdf"), ("docx", "partition_docx"),
                 ("html", "partition_html"), ("text", "partition_text")]:  # fmt: skip
        stub = types.ModuleType(f"unstructured.partition.{m}")
        setattr(stub, f, lambda name=f, **kw: calls.append((name, kw)) or [])
        monkeypatch.setitem(sys.modules, f"unstructured.partition.{m}", stub)
    staging = types.ModuleType("unstructured.staging.base")
    staging.elements_to_dicts = lambda elements: elements
    monkeypatch.setitem(sys.modules, "unstructured.staging.base", staging)
    monkeypatch.setattr(partition, "version", lambda name: "x")

    partition.partition_child("in.bin", fmt, {"a": 1}, str(tmp_path), 200)

    assert calls == [(func, {"filename": "in.bin", "a": 1})]
    assert json.loads((tmp_path / "elements_raw_unstructured.json").read_text()) == []
