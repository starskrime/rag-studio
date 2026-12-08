import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient
from huggingface_hub import ModelCardData
from huggingface_hub.errors import GatedRepoError, RepositoryNotFoundError
from sqlalchemy import select

from app import local_models
from app.api import local_models as route
from app.config import get_settings
from app.db import get_engine, session_scope
from app.errors import ApiError
from app.models import Base, LocalEmbeddingModel

SHA = "a" * 40
GIB = 1024**3
BERT = {
    "architectures": ["BertModel"],
    "hidden_size": 384,
    "max_position_embeddings": 512,
}
FILES = {
    "model.safetensors": 90_000_000,
    "pytorch_model.bin": 90_000_000,
    "onnx/model.onnx": 90_000_000,
    "config.json": 600,
    "tokenizer.json": 400_000,
    "1_Pooling/config.json": 200,
    "sentence_bert_config.json": 50,
}


def fake_hub(
    monkeypatch,
    config=BERT,
    files=FILES,
    license="apache-2.0",
    sbert=None,
    prompts=None,
):
    """Point the hub calls at an in-memory repo."""
    info = SimpleNamespace(
        sha=SHA,
        gated=False,
        card_data=ModelCardData(license=license),
        siblings=[SimpleNamespace(rfilename=f, size=s) for f, s in files.items()],
    )
    contents = {
        "config.json": config,
        "sentence_bert_config.json": sbert or {"max_seq_length": 256},
        "config_sentence_transformers.json": {"prompts": prompts or {}},
    }

    def download(repo_id, filename, *, revision, local_dir, token):
        path = Path(local_dir) / filename
        path.write_text(json.dumps(contents[filename]))
        return str(path)

    monkeypatch.setattr(
        local_models,
        "HfApi",
        lambda token: SimpleNamespace(model_info=lambda *a, **k: info),
    )
    monkeypatch.setattr(local_models, "hf_hub_download", download)


@pytest.fixture
def client(sqlite_env, tmp_path, monkeypatch):
    monkeypatch.setenv("HF_MODELS_DIR", str(tmp_path / "hf_models"))
    get_settings.cache_clear()
    (tmp_path / "hf_models").mkdir()
    Base.metadata.create_all(get_engine())
    from app.main import app

    return TestClient(app, raise_server_exceptions=False)


def refusal(fn, *args) -> ApiError:
    with pytest.raises(ApiError) as exc:
        fn(*args)
    return exc.value


@pytest.mark.parametrize(
    "bad", ["", "noslash", "a/b/c", "../x", "a/..", "a b/c", "a/b?x"]
)
def test_validate_repo_id_rejects_bad_shapes(bad):
    """A repo id that is not org/name cannot reach the hub or the file system."""
    assert refusal(local_models.validate_repo_id, bad).status_code == 422


def test_preview_reads_metadata_and_counts_only_allowed_files(monkeypatch, sqlite_env):
    """Preview resolves the sha, dims and size of the safetensors download set only."""
    fake_hub(monkeypatch)
    out = local_models.preview("sentence-transformers/all-MiniLM-L6-v2", None)
    assert (out["revision"], out["dimensions"], out["max_input_tokens"]) == (
        SHA,
        384,
        256,
    )
    assert out["size_bytes"] == 90_000_000 + 600 + 400_000 + 200 + 50
    assert out["catalog_id"] == "hf:sentence-transformers/all-MiniLM-L6-v2@aaaaaaa"
    assert out["license_needs_accept"] is False
    assert (out["query_prefix"], out["document_prefix"]) == ("", "")


@pytest.mark.parametrize("doc_key", ["document", "passage"])
def test_preview_reads_prompt_prefixes(monkeypatch, sqlite_env, doc_key):
    """Prefixes come from config_sentence_transformers.json, so e5-style models embed as trained."""
    files = {**FILES, "config_sentence_transformers.json": 80}
    fake_hub(
        monkeypatch, files=files, prompts={"query": "query: ", doc_key: "passage: "}
    )
    out = local_models.preview("intfloat/e5-small-v2", None)
    assert (out["query_prefix"], out["document_prefix"]) == ("query: ", "passage: ")


@pytest.mark.parametrize(
    "config,files",
    [
        ({"architectures": ["LlamaForCausalLM"], "hidden_size": 4096}, FILES),
        ({**BERT, "auto_map": {"AutoModel": "x.Model"}}, FILES),
        (BERT, {**FILES, "modeling.py": 10}),
        (BERT, {"config.json": 600, "pytorch_model.bin": 1}),
    ],
    ids=["architecture", "auto_map", "python_file", "no_safetensors"],
)
def test_preview_refuses_unsupported_repos(monkeypatch, sqlite_env, config, files):
    """Only allowlisted encoders with safetensors and no remote code pass."""
    fake_hub(monkeypatch, config=config, files=files)
    assert refusal(local_models.preview, "org/name", None).status_code == 422


def test_preview_maps_hub_errors(monkeypatch, sqlite_env):
    """Missing repos are 404, gated repos 422 and an unreachable hub 502."""
    req = httpx2.Request("GET", "https://huggingface.co")
    cases = [
        (RepositoryNotFoundError("x", response=httpx2.Response(404, request=req)), 404),
        (GatedRepoError("x", response=httpx2.Response(401, request=req)), 422),
        (httpx2.ConnectError("down", request=req), 502),
    ]
    for error, status in cases:

        def boom(*a, error=error, **k):
            raise error

        monkeypatch.setattr(
            local_models, "HfApi", lambda token: SimpleNamespace(model_info=boom)
        )
        assert refusal(local_models.preview, "org/name", None).status_code == status


def test_preview_maps_file_download_errors(monkeypatch, sqlite_env):
    """A gated repo whose metadata is public still refuses cleanly when config.json is 401."""
    fake_hub(monkeypatch)
    req = httpx2.Request("GET", "https://huggingface.co")

    def gated(*a, **k):
        raise GatedRepoError("x", response=httpx2.Response(401, request=req))

    monkeypatch.setattr(local_models, "hf_hub_download", gated)
    error = refusal(local_models.preview, "org/name", None)
    assert (error.status_code, error.code) == (422, "gated_repo")


def test_preview_reads_distilbert_dim_and_refuses_unknown_shape(
    monkeypatch, sqlite_env
):
    """DistilBERT names its width "dim"; a config with no width is a 422, not a 500."""
    distil = {
        "architectures": ["DistilBertModel"],
        "dim": 768,
        "max_position_embeddings": 512,
    }
    fake_hub(monkeypatch, config=distil)
    assert local_models.preview("org/name", None)["dimensions"] == 768
    fake_hub(monkeypatch, config={"architectures": ["BertModel"]}, sbert={"x": 1})
    assert refusal(local_models.preview, "org/name", None).status_code == 422


def test_check_limits_refuses_cap_and_low_disk(monkeypatch, sqlite_env, tmp_path):
    """Downloads stop at the 10 GiB total cap and at 5 GiB of free disk."""
    monkeypatch.setenv("HF_MODELS_DIR", str(tmp_path))
    monkeypatch.setattr(
        local_models.shutil, "disk_usage", lambda p: SimpleNamespace(free=6 * GIB)
    )
    assert refusal(local_models.check_limits, 2 * GIB, 9 * GIB).code == "models_cap"
    assert refusal(local_models.check_limits, 2 * GIB, 0).code == "disk_full"
    local_models.check_limits(GIB // 2, 0)


def test_preview_post_writes_no_row(client, monkeypatch):
    """The preview call is read-only: no row appears until Download."""
    fake_hub(monkeypatch)
    resp = client.post("/api/v1/embeddings/models", json={"repo_id": "org/name"})
    assert resp.status_code == 200 and resp.json()["revision"] == SHA
    assert client.get("/api/v1/embeddings/models").json() == []


def test_download_needs_license_acceptance(client, monkeypatch):
    """A license outside the open list needs an explicit accept."""
    fake_hub(monkeypatch, license="llama2")
    body = {"repo_id": "org/name", "revision": SHA}
    assert (
        client.post("/api/v1/embeddings/models/download", json=body).status_code == 422
    )


def test_download_queues_row_and_task(client, monkeypatch):
    """Download stores a queued row and sends the worker task once."""
    fake_hub(monkeypatch)
    sent = []
    monkeypatch.setattr(
        route.celery_app, "send_task", lambda name, args: sent.append((name, args))
    )
    body = {"repo_id": "org/name", "revision": SHA, "accept_license": False}
    resp = client.post("/api/v1/embeddings/models/download", json=body)
    assert resp.status_code == 202 and resp.json()["status"] == "queued"
    assert sent == [("app.download_local_model", [resp.json()["id"]])]
    assert (
        client.post("/api/v1/embeddings/models/download", json=body).status_code == 409
    )


def add_row(status: str) -> str:
    row = LocalEmbeddingModel(
        repo_id="org/name",
        revision=SHA,
        catalog_id="hf:org/name@aaaaaaa",
        dimensions=384,
        max_input_tokens=256,
        license="mit",
        size_bytes=10,
        status=status,
        progress_bytes=0,
    )
    with session_scope(write=True) as session:
        session.add(row)
        session.flush()
        return row.id


def test_delete_refused_while_downloading(client):
    """A running download cannot be deleted from under the worker."""
    model_id = add_row("downloading")
    assert client.delete(f"/api/v1/embeddings/models/{model_id}").status_code == 409


def test_delete_removes_files_and_row(client):
    """Delete removes the model folder and its row."""
    model_id = add_row("ready")
    folder = local_models.model_dir("org/name", SHA)
    folder.mkdir(parents=True)
    (folder / "model.safetensors").write_bytes(b"x")
    assert client.delete(f"/api/v1/embeddings/models/{model_id}").status_code == 204
    assert not folder.exists()
    with session_scope() as session:
        assert session.scalars(select(LocalEmbeddingModel)).all() == []


def fake_snapshot(monkeypatch, fail: Exception | None = None):
    """Stand in for snapshot_download: write one weight file, report its bytes, maybe fail."""

    def snapshot(repo_id, *, revision, local_dir, token, allow_patterns, tqdm_class):
        Path(local_dir).mkdir(parents=True, exist_ok=True)
        (Path(local_dir) / "model.safetensors").write_bytes(b"x" * 10)
        bar = tqdm_class(total=10, name="huggingface_hub.snapshot_download")
        bar.update(4)
        if fail:
            raise fail
        bar.update(6)
        bar.close()

    monkeypatch.setattr(local_models, "snapshot_download", snapshot)


def test_download_model_marks_ready(client, monkeypatch):
    """The worker task fills the folder and ends ready with every byte counted."""
    fake_snapshot(monkeypatch)
    model_id = add_row("queued")
    local_models.download_model(model_id)
    row = client.get("/api/v1/embeddings/models").json()[0]
    assert (row["status"], row["progress_bytes"], row["error"]) == ("ready", 10, None)
    assert (local_models.model_dir("org/name", SHA) / "model.safetensors").exists()


def test_download_failure_cleans_folder_and_redacts(client, monkeypatch):
    """A failed download leaves no partial files and stores a redacted error."""
    fake_snapshot(monkeypatch, fail=OSError("auth hf_secret123 refused"))
    model_id = add_row("queued")
    local_models.download_model(model_id)
    row = client.get("/api/v1/embeddings/models").json()[0]
    assert row["status"] == "failed" and row["error"]["code"] == "download_failed"
    assert "hf_secret123" not in json.dumps(row) and row["error"]["correlation_id"]
    assert not local_models.model_dir("org/name", SHA).exists()


def test_hf_token_never_leaves_the_server(client, monkeypatch, caplog):
    """HF_TOKEN reaches the hub calls but no response or log line."""
    monkeypatch.setenv("HF_TOKEN", "hf_testtoken123")
    get_settings.cache_clear()
    fake_hub(monkeypatch)
    fake_snapshot(monkeypatch)
    monkeypatch.setattr(route.celery_app, "send_task", lambda name, args: None)
    body = {"repo_id": "org/name", "revision": SHA}
    bodies = [
        client.post("/api/v1/embeddings/models", json=body).text,
        client.post("/api/v1/embeddings/models/download", json=body).text,
    ]
    local_models.download_model(json.loads(bodies[1])["id"])
    status = client.get("/api/v1/settings/status")
    bodies += [client.get("/api/v1/embeddings/models").text, status.text]
    assert status.json()["credentials"]["hf_token"] == {"configured": True}
    assert all("hf_testtoken123" not in text for text in [*bodies, caplog.text])


def test_catalog_lists_ready_local_models_only(client):
    """Only a ready download becomes a pickable, unpriced catalog entry pinned to its sha."""
    from app.pipeline_config import load_catalog

    add_row("ready")
    with session_scope(write=True) as session:
        session.add(
            LocalEmbeddingModel(
                repo_id="org/other",
                revision="b" * 40,
                catalog_id="hf:org/other@bbbbbbb",
                dimensions=768,
                max_input_tokens=512,
                size_bytes=10,
                status="downloading",
            )
        )
    with session_scope() as session:
        catalog = load_catalog(session)
    assert "text-embedding-3-small" in catalog
    assert "hf:org/other@bbbbbbb" not in catalog
    entry = catalog["hf:org/name@aaaaaaa"]
    assert entry["kind"] == "embedding" and entry["runtime"] == "tei"
    assert (entry["revision"], entry["dimensions"], entry["max_input_tokens"]) == (
        SHA,
        384,
        256,
    )
    assert entry["supports_dimensions"] is False and "pricing" not in entry
    assert entry["source_url"] == f"https://huggingface.co/org/name/tree/{SHA}"


CAPS = {"repo_id": "org/name", "revision": SHA}


def tei_serving(monkeypatch, info):
    def get(url, timeout):
        if isinstance(info, Exception):
            raise info
        return SimpleNamespace(json=lambda: info)

    monkeypatch.setattr(local_models.httpx, "get", get)


def test_tei_problem_none_when_the_model_runs(monkeypatch):
    """TEI /info naming this model's mounted dir means the index can be used."""
    tei_serving(monkeypatch, {"model_id": f"/data/org--name/{SHA}"})
    assert local_models.tei_problem(CAPS) is None


@pytest.mark.parametrize(
    "info",
    [{"model_id": "/data/other--model/" + "b" * 40}, httpx.ConnectError("x"), {}],
)
def test_tei_problem_gives_start_command(monkeypatch, info):
    """Another running model, an unreachable TEI or a malformed /info all give the start command for this model."""
    tei_serving(monkeypatch, info)
    problem = local_models.tei_problem(CAPS)
    assert f"LOCAL_EMBEDDINGS_MODEL=org--name/{SHA} docker compose" in problem


def add_variant(embedding_model: str) -> None:
    """Seed one ready index variant (and its parents) built with this embedding model."""
    from datetime import UTC, datetime

    from app.models import IndexVariant, KnowledgeBase, RunSnapshot

    now = datetime.now(UTC)
    with session_scope(write=True) as session:
        session.add(
            KnowledgeBase(
                id="kb1",
                name="Papers",
                name_key="papers",
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            RunSnapshot(
                id="s1", kind="ingestion", canonical={}, hash="h", created_at=now
            )
        )
        session.flush()
        session.add(
            IndexVariant(
                id="v1",
                knowledge_base_id="kb1",
                index_variant_key="k",
                revision=2,
                ingestion_snapshot_id="s1",
                source_manifest=[],
                source_manifest_hash="h",
                collection_name="idx_v1",
                status="ready",
                embedding_model=embedding_model,
                embedding_dimensions=384,
                distance_metric="cosine",
                embedding_params={},
                created_at=now,
            )
        )


def fake_info(monkeypatch, model_id: str | None) -> None:
    """Stand in for TEI /info: serve model_id, or refuse the connection when None."""

    def get(url, timeout):
        if model_id is None:
            raise httpx.ConnectError("refused")
        return httpx.Response(
            200, json={"model_id": model_id}, request=httpx.Request("GET", url)
        )

    monkeypatch.setattr(local_models.httpx, "get", get)


def test_runtime_names_the_running_catalog_model(client, monkeypatch):
    """The runtime reports what TEI serves and which downloaded model that is."""
    add_row("ready")
    fake_info(monkeypatch, f"/data/org--name/{SHA}")
    assert client.get("/api/v1/embeddings/runtime").json() == {
        "reachable": True,
        "model_id": f"/data/org--name/{SHA}",
        "catalog_id": "hf:org/name@aaaaaaa",
    }


def test_runtime_unreachable(client, monkeypatch):
    """A stopped TEI reads as unreachable, never as an error page."""
    fake_info(monkeypatch, None)
    assert client.get("/api/v1/embeddings/runtime").json() == {
        "reachable": False,
        "model_id": None,
        "catalog_id": None,
    }
    status = client.get("/api/v1/settings/status").json()
    assert status["local_embeddings"] == {"reachable": False, "model_id": None}


def test_delete_refused_while_a_variant_uses_the_model(client):
    """An index built with the model keeps its model; the list names that index."""
    model_id = add_row("ready")
    add_variant("hf:org/name@aaaaaaa")
    resp = client.delete(f"/api/v1/embeddings/models/{model_id}")
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "model_in_use"
    variants = client.get("/api/v1/embeddings/models").json()[0]["variants"]
    assert variants == [
        {
            "id": "v1",
            "knowledge_base_id": "kb1",
            "knowledge_base": "Papers",
            "revision": 2,
        }
    ]
