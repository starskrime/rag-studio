"""Every OpenAPI operation is classified by how it is scoped to a knowledge base; the ones that are get a cross-KB probe."""

import uuid
from datetime import UTC, datetime
from functools import partial

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import session_scope, write_with_retry
from app.ingestion.pipeline import StageResult
from app.main import api as fastapi_app
from app.main import app
from app.models import Chunk, Document, DocumentVersion
from app.prompts import get_default_version_id
from tests.integration.test_prepare_embed_stages import seed_run, text_chunk

NO_KB = "global data with no knowledge base: config, prompts, datasets, experiments, embedding models and connections, health"
KB_PATH = "the knowledge base is in the path"
KB_OWNED = "a request body or query names a knowledge base and a KB-owned id"
GLOBAL_ID = "the id alone is the address of one knowledge base's row"

# Experiments carry no KB column: their scope is their variants' source manifest, and a
# mixed manifest is refused (test_experiment_create_api.py, source_manifest_mismatch).
CLASSIFICATION = {
    op: kind
    for kind, ops in {
        NO_KB: """
            POST /chunk-preview
            GET /config-profiles
            POST /config-profiles
            GET /config-profiles/{profile_id}
            POST /config-profiles/{profile_id}/clone
            POST /config-profiles/{profile_id}/reset
            GET /config-profiles/{profile_id}/versions
            POST /config-profiles/{profile_id}/versions
            GET /config-schema
            GET /config-versions/compare
            GET /config-versions/{version_id}
            POST /config/validate
            GET /embeddings/connections
            POST /embeddings/connections
            DELETE /embeddings/connections/{name}
            POST /embeddings/connections/{name}/test
            GET /embeddings/models
            POST /embeddings/models
            POST /embeddings/models/download
            DELETE /embeddings/models/{model_id}
            GET /embeddings/runtime
            GET /evaluation-datasets
            POST /evaluation-datasets
            POST /evaluation-datasets/import
            GET /evaluation-datasets/{dataset_id}
            POST /evaluation-datasets/{dataset_id}/archive
            GET /evaluation-datasets/{dataset_id}/versions
            POST /evaluation-datasets/{dataset_id}/versions
            GET /evaluation-datasets/{dataset_id}/versions/{version_id}
            GET /evaluation-datasets/{dataset_id}/versions/{version_id}/diff
            GET /evaluation/overview
            POST /experiments
            GET /experiments
            GET /experiments/{experiment_id}
            POST /experiments/{experiment_id}/cancel
            GET /experiments/{experiment_id}/events
            GET /experiments/{experiment_id}/export
            POST /experiments/{experiment_id}/judge
            GET /experiments/{experiment_id}/results
            GET /experiments/{experiment_id}/results/cases/{case_id}
            POST /experiments/{experiment_id}/run
            GET /health
            POST /judgments/{judgment_id}/reviews
            GET /knowledge-bases
            POST /knowledge-bases
            POST /partition-samples
            GET /partition-samples/{sample_id}
            GET /prompt-defaults
            PUT /prompt-defaults/{purpose}
            GET /prompt-purposes
            GET /prompt-versions/{version_id}
            GET /prompts
            POST /prompts
            POST /prompts/preview
            GET /prompts/{prompt_id}
            POST /prompts/{prompt_id}/archive
            POST /prompts/{prompt_id}/clone
            GET /prompts/{prompt_id}/versions
            POST /prompts/{prompt_id}/versions
            GET /ready
            GET /settings/status
            POST /snapshots/preview
            GET /snapshots/{snapshot_id}
        """,
        KB_PATH: """
            GET /knowledge-bases/{kb_id}
            PATCH /knowledge-bases/{kb_id}
            DELETE /knowledge-bases/{kb_id}
            PUT /knowledge-bases/{kb_id}/chat-variant
            GET /knowledge-bases/{kb_id}/conversations
            POST /knowledge-bases/{kb_id}/conversations
            POST /knowledge-bases/{kb_id}/diagnostic-baseline
            POST /knowledge-bases/{kb_id}/documents
            GET /knowledge-bases/{kb_id}/documents
            GET /knowledge-bases/{kb_id}/index-variants
            POST /knowledge-bases/{kb_id}/ingestion-matrix
            GET /knowledge-bases/{kb_id}/runs
            POST /knowledge-bases/{kb_id}/sample-document
            GET /knowledge-bases/{kb_id}/vectors
            GET /knowledge-bases/{kb_id}/vectors/projection
            GET /knowledge-bases/{kb_id}/vectors/{record_id}
        """,
        KB_OWNED: """
            GET /overview/ingestion
            POST /retrieval/search
        """,
        GLOBAL_ID: """
            GET /artifacts/{artifact_id}
            GET /chunks/{chunk_id}
            PATCH /conversations/{conversation_id}
            DELETE /conversations/{conversation_id}
            GET /conversations/{conversation_id}/messages
            POST /conversations/{conversation_id}/messages
            GET /conversations/{conversation_id}/messages/{message_id}/events
            POST /conversations/{conversation_id}/messages/{message_id}/retry
            GET /documents/{doc_id}
            DELETE /documents/{doc_id}
            GET /documents/{doc_id}/file
            POST /documents/{doc_id}/ingest
            GET /documents/{doc_id}/runs
            POST /documents/{doc_id}/versions
            GET /index-variants/{variant_id}
            POST /index-variants/{variant_id}/purge
            GET /pipeline-runs/{run_id}
            POST /pipeline-runs/{run_id}/cancel
            GET /pipeline-runs/{run_id}/chunks
            GET /pipeline-runs/{run_id}/elements
            GET /pipeline-runs/{run_id}/elements/{element_id}
            GET /pipeline-runs/{run_id}/events
            POST /pipeline-runs/{run_id}/retry
            GET /pipeline-runs/{run_id}/search-representations
            GET /pipeline-runs/{run_id}/stages
            GET /retrieval-runs/{run_id}
        """,
    }.items()
    for op in ops.strip().splitlines()
    for op in [op.strip()]
}

# Probes. Each takes the two seeded KBs' id maps (a, b) and returns the request that names a
# KB-A address together with a KB-B reference; the API must answer 404.
CROSS_404 = {
    "PUT /knowledge-bases/{kb_id}/chat-variant": lambda a, b: (
        "PUT", f"/knowledge-bases/{a['kb']}/chat-variant", {"json": {"index_variant_id": b["variant"]}}),
    "POST /knowledge-bases/{kb_id}/conversations": lambda a, b: (
        "POST", f"/knowledge-bases/{a['kb']}/conversations", {"json": {"index_variant_id": b["variant"]}}),
    "POST /knowledge-bases/{kb_id}/diagnostic-baseline": lambda a, b: (
        "POST", f"/knowledge-bases/{a['kb']}/diagnostic-baseline",
        {"json": {"document_version_ids": [b["version"]], "config_version_id": a["config"]}}),
    "POST /knowledge-bases/{kb_id}/ingestion-matrix": lambda a, b: (
        "POST", f"/knowledge-bases/{a['kb']}/ingestion-matrix",
        {"json": {"document_version_ids": [b["version"]], "dry_run": True,
                  "search_text_prompt_version_ids": [a["search_text_prompt"]],
                  "config_version_ids": [a["config"]]}}),
    "GET /knowledge-bases/{kb_id}/vectors": lambda a, b: (
        "GET", f"/knowledge-bases/{a['kb']}/vectors", {"params": {"variant_id": b["variant"]}}),
    "GET /knowledge-bases/{kb_id}/vectors/projection": lambda a, b: (
        "GET", f"/knowledge-bases/{a['kb']}/vectors/projection", {"params": {"variant_id": b["variant"]}}),
    "GET /knowledge-bases/{kb_id}/vectors/{record_id}": lambda a, b: (
        "GET", f"/knowledge-bases/{a['kb']}/vectors/{b['chunk']}", {"params": {"variant_id": b["variant"]}}),
    "POST /retrieval/search": lambda a, b: (
        "POST", "/retrieval/search",
        {"json": {"knowledge_base_id": a["kb"], "index_variant_id": b["variant"], "query": "q"}}),
    "GET /chunks/{chunk_id}": lambda a, b: (
        "GET", f"/chunks/{b['chunk']}", {"params": {"variant_id": a["variant"]}}),
}  # fmt: skip

# Reads addressed to one KB's data: each KB's response holds none of the other's ids.
READS = {
    "GET /knowledge-bases/{kb_id}": lambda x: f"/knowledge-bases/{x['kb']}",
    "GET /knowledge-bases/{kb_id}/conversations": lambda x: f"/knowledge-bases/{x['kb']}/conversations",
    "GET /knowledge-bases/{kb_id}/documents": lambda x: f"/knowledge-bases/{x['kb']}/documents",
    "GET /knowledge-bases/{kb_id}/index-variants": lambda x: f"/knowledge-bases/{x['kb']}/index-variants",
    "GET /knowledge-bases/{kb_id}/runs": lambda x: f"/knowledge-bases/{x['kb']}/runs",
    "GET /overview/ingestion": lambda x: f"/overview/ingestion?knowledge_base_id={x['kb']}",
    "GET /conversations/{conversation_id}/messages": lambda x: f"/conversations/{x['conversation']}/messages",
    "GET /documents/{doc_id}": lambda x: f"/documents/{x['doc']}",
    "GET /documents/{doc_id}/runs": lambda x: f"/documents/{x['doc']}/runs",
    "GET /index-variants/{variant_id}": lambda x: f"/index-variants/{x['variant']}",
    "GET /pipeline-runs/{run_id}": lambda x: f"/pipeline-runs/{x['run']}",
    "GET /pipeline-runs/{run_id}/chunks": lambda x: f"/pipeline-runs/{x['run']}/chunks",
    "GET /pipeline-runs/{run_id}/search-representations": lambda x: f"/pipeline-runs/{x['run']}/search-representations",
    "GET /pipeline-runs/{run_id}/stages": lambda x: f"/pipeline-runs/{x['run']}/stages",
}  # fmt: skip

WRITE = "a write on one id: the request carries no second KB reference to cross"
STREAM = "an SSE stream of the same lookup as its sibling read"
UNSEEDED = "its row kind is not seeded here (needs files, Chroma or a model); its lookup is the same id lookup"
EXEMPT = {
    "PATCH /knowledge-bases/{kb_id}": WRITE,
    "DELETE /knowledge-bases/{kb_id}": WRITE,
    "POST /knowledge-bases/{kb_id}/documents": "a multipart upload: no id in the request",
    "POST /knowledge-bases/{kb_id}/sample-document": "no id in the request",
    "GET /artifacts/{artifact_id}": UNSEEDED,
    "PATCH /conversations/{conversation_id}": WRITE,
    "DELETE /conversations/{conversation_id}": WRITE,
    "POST /conversations/{conversation_id}/messages": WRITE,
    "GET /conversations/{conversation_id}/messages/{message_id}/events": STREAM,
    "POST /conversations/{conversation_id}/messages/{message_id}/retry": WRITE,
    "DELETE /documents/{doc_id}": WRITE,
    "GET /documents/{doc_id}/file": UNSEEDED,
    "POST /documents/{doc_id}/ingest": WRITE,
    "POST /documents/{doc_id}/versions": WRITE,
    "POST /index-variants/{variant_id}/purge": WRITE,
    "POST /pipeline-runs/{run_id}/cancel": WRITE,
    "GET /pipeline-runs/{run_id}/elements": UNSEEDED,
    "GET /pipeline-runs/{run_id}/elements/{element_id}": UNSEEDED,
    "GET /pipeline-runs/{run_id}/events": STREAM,
    "POST /pipeline-runs/{run_id}/retry": WRITE,
    "GET /retrieval-runs/{run_id}": UNSEEDED,
}


def operations() -> set[str]:
    return {
        f"{method.upper()} {path.removeprefix('/api/v1')}"
        for path, item in fastapi_app.openapi()["paths"].items()
        for method in item
    }


def test_every_operation_is_classified_and_no_entry_is_stale():
    """AC9: a new route cannot escape the sweep, and a deleted route cannot linger in the table."""
    assert sorted(operations() - CLASSIFICATION.keys()) == []
    assert sorted(CLASSIFICATION.keys() - operations()) == []


def test_every_kb_scoped_operation_has_exactly_one_probe_or_a_reason():
    """AC9: each operation that touches a KB's data is probed, read-checked or exempt with a stated reason."""
    scoped = {op for op, kind in CLASSIFICATION.items() if kind != NO_KB}
    probes = [CROSS_404.keys(), READS.keys(), EXEMPT.keys()]
    assert sorted(scoped - set().union(*probes)) == []
    assert sorted(set().union(*probes) - scoped) == []
    assert sum(map(len, probes)) == len(scoped)


def add_document(s, doc: str, kb: str, version: str) -> None:
    now = datetime.now(UTC)
    s.add(
        Document(
            id=doc, knowledge_base_id=kb, filename="b.pdf", format="pdf", checksum="b" * 32,
            size_bytes=1, page_count=1, file_path=f"documents/{doc}/original.pdf",
            status="uploaded", created_at=now, updated_at=now,
        )
    )  # fmt: skip
    s.flush()
    s.add(DocumentVersion(id=version, document_id=doc, version_number=1, status="uploaded", created_at=now))  # fmt: skip


@pytest.fixture
def two_kbs(env, add_variant, monkeypatch):
    """KB A (`kb`, from env) and KB B, each with a document, a ready variant, a run with chunks and a conversation."""
    client = TestClient(app)
    noop = {"noop": lambda ctx: StageResult(counts={}, artifact_refs=[])}
    maps = {}
    for tag, kb, doc_int, version in (("a", "kb", 0, "v0"), ("b", "kbB", 100, "vb0")):
        variant = add_variant(f"iv{tag.upper()}", kb)
        doc = str(uuid.UUID(int=doc_int))
        if tag == "b":
            write_with_retry(partial(add_document, doc=doc, kb=kb, version=version))
        run = seed_run(env, [text_chunk(f"{tag} one"), text_chunk(f"{tag} two")], monkeypatch,
                       key=f"k-{tag}", version=version, stages=noop)  # fmt: skip
        with session_scope() as s:
            chunk = s.scalar(select(Chunk.id).where(Chunk.run_id == run))
            search_text, config = (get_default_version_id(s, "search_text"), env)
        conversation = client.post(
            f"/api/v1/knowledge-bases/{kb}/conversations",
            json={"index_variant_id": variant},
        ).json()["id"]
        maps[tag] = {
            "kb": kb, "doc": doc, "version": version, "variant": variant, "run": run, "chunk": chunk,
            "conversation": conversation, "config": config, "search_text_prompt": search_text,
        }  # fmt: skip
    return client, maps["a"], maps["b"]


def leaks(response, other: dict) -> list[str]:
    """The other KB's ids (as JSON strings) found in a response about `owner`'s data."""
    return [
        k
        for k, v in other.items()
        if k in ("kb", "doc", "variant", "run", "chunk", "conversation")
        and f'"{v}"' in response.text
    ]


@pytest.mark.parametrize("op", sorted(CROSS_404))
def test_a_kb_a_address_with_a_kb_b_reference_is_404(two_kbs, op):
    """AC9: naming a KB and another KB's variant, document version or chunk is 404, never 403, data or 500."""
    client, a, b = two_kbs
    method, url, kwargs = CROSS_404[op](a, b)
    r = client.request(method, f"/api/v1{url}", **kwargs)
    assert r.status_code == 404, (op, r.status_code, r.text)
    assert leaks(r, b) == []


@pytest.mark.parametrize("op", sorted(READS))
def test_a_read_of_one_kbs_data_holds_none_of_the_others_ids(two_kbs, op):
    """AC9: reads addressed to KB A hold no KB B id, and the reverse."""
    client, a, b = two_kbs
    for owner, other in ((a, b), (b, a)):
        r = client.get(f"/api/v1{READS[op](owner)}")
        assert r.status_code == 200, (op, r.status_code, r.text)
        assert leaks(r, other) == [], op
