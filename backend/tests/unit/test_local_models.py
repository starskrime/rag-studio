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
FILE = "bge-q8_0.gguf"
FILES = {
    "bge-f16.gguf": 70_000_000,
    FILE: 36_000_000,
    "bge-q4_k_m.gguf": 20_000_000,
    "README.md": 100,
}
BERT = {"architecture": "bert", "context_length": 512}


def fake_hub(monkeypatch, files=FILES, gguf=BERT, license="apache-2.0"):
    """Point the hub calls at an in-memory GGUF repo."""
    info = SimpleNamespace(
        sha=SHA,
        gated=False,
        gguf=gguf,
        card_data=ModelCardData(license=license),
        siblings=[SimpleNamespace(rfilename=f, size=s) for f, s in files.items()],
    )
    monkeypatch.setattr(
        local_models,
        "HfApi",
        lambda token: SimpleNamespace(model_info=lambda *a, **k: info),
    )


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


def test_preview_picks_q8_gguf_and_reads_metadata(monkeypatch, sqlite_env):
    """Preview picks the Q8_0 file and sizes the download by that one file."""
    fake_hub(monkeypatch)
    out = local_models.preview("sentence-transformers/all-MiniLM-L6-v2", None)
    assert (out["revision"], out["file"], out["max_input_tokens"]) == (SHA, FILE, 512)
    assert out["size_bytes"] == 36_000_000
    assert out["catalog_id"] == "hf:sentence-transformers/all-MiniLM-L6-v2@aaaaaaa"
    assert out["license_needs_accept"] is False
    assert (out["query_prefix"], out["document_prefix"]) == ("", "")


@pytest.mark.parametrize(
    "files,chosen",
    [
        ({"a-F16.gguf": 70, "a-Q4_K_M.gguf": 20}, "a-F16.gguf"),
        ({"a-Q5_K_M.gguf": 30, "a-Q4_K_M.gguf": 20}, "a-Q4_K_M.gguf"),
    ],
    ids=["f16_without_q8", "smallest_otherwise"],
)
def test_preview_falls_back_to_f16_then_smallest(
    monkeypatch, sqlite_env, files, chosen
):
    """Without Q8_0 the pick is F16, else the smallest GGUF."""
    fake_hub(monkeypatch, files=files)
    assert local_models.preview("org/name", None)["file"] == chosen


@pytest.mark.parametrize(
    "files,gguf",
    [
        (FILES, {"architecture": "llama", "context_length": 4096}),
        (FILES, None),
        ({**FILES, "modeling.py": 10}, BERT),
        ({"model.safetensors": 90, "config.json": 1}, BERT),
    ],
    ids=["architecture", "no_gguf_metadata", "python_file", "no_gguf_file"],
)
def test_preview_refuses_unsupported_repos(monkeypatch, sqlite_env, files, gguf):
    """Only GGUF repos of an allowlisted embedding architecture with no code pass."""
    fake_hub(monkeypatch, files=files, gguf=gguf)
    assert refusal(local_models.preview, "org/name", None).status_code == 422


def test_model_dir_is_the_router_model_id(sqlite_env, monkeypatch, tmp_path):
    """The folder name doubles as the llama.cpp router model id."""
    monkeypatch.setenv("HF_MODELS_DIR", str(tmp_path))
    get_settings.cache_clear()
    assert local_models.model_dir("org/name", SHA) == tmp_path / "org--name@aaaaaaa"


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


def fake_download(monkeypatch, fail: Exception | None = None):
    """Stand in for hf_hub_download: write the picked GGUF, report its bytes, maybe fail."""
    fake_hub(monkeypatch)

    def download(repo_id, filename, *, revision, local_dir, token, tqdm_class):
        Path(local_dir).mkdir(parents=True, exist_ok=True)
        (Path(local_dir) / filename).write_bytes(b"x" * 10)
        bar = tqdm_class(total=10, name="huggingface_hub.http_get")
        bar.update(4)
        if fail:
            raise fail
        bar.update(6)
        bar.close()
        return str(Path(local_dir) / filename)

    monkeypatch.setattr(local_models, "hf_hub_download", download)


def fake_router(
    monkeypatch, served: tuple[str, ...] | None = ("org--name@aaaaaaa",)
) -> list[dict]:
    """Stand in for the llama.cpp router: list `served` ids (meta once tokenized), refuse the connection when None."""
    posts: list[dict] = []

    def get(url, timeout):
        if served is None:
            raise httpx.ConnectError("refused")
        assert url.endswith("/v1/models")
        meta = {"n_embd": 384, "n_ctx_train": 512} if posts else None
        data = [{"id": i, "status": {"value": "loaded"}, "meta": meta} for i in served]
        return httpx.Response(
            200, json={"data": data}, request=httpx.Request("GET", url)
        )

    def post(url, json, timeout):
        assert url.endswith("/tokenize")
        posts.append(json)
        tokens = list(range(len(json["content"].split()) + 2))  # + [CLS] and [SEP]
        return httpx.Response(
            200, json={"tokens": tokens}, request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(local_models.httpx, "get", get)
    monkeypatch.setattr(local_models.httpx, "post", post)
    return posts


def test_download_model_marks_ready(client, monkeypatch):
    """The worker task fills the folder, waits for the router and stores its dims and context."""
    fake_download(monkeypatch)
    fake_router(monkeypatch)
    model_id = add_row("queued")
    local_models.download_model(model_id)
    row = client.get("/api/v1/embeddings/models").json()[0]
    assert (row["status"], row["progress_bytes"], row["error"]) == ("ready", 10, None)
    assert (row["dimensions"], row["max_input_tokens"]) == (384, 512)
    assert (local_models.model_dir("org/name", SHA) / FILE).exists()


def test_download_fails_when_the_router_never_lists_the_model(client, monkeypatch):
    """A model the router does not pick up ends failed with its folder removed, not ready at 0 dims."""
    fake_download(monkeypatch)
    fake_router(monkeypatch, served=())
    monkeypatch.setattr(local_models.time, "sleep", lambda s: None)
    model_id = add_row("queued")
    local_models.download_model(model_id)
    row = client.get("/api/v1/embeddings/models").json()[0]
    assert row["status"] == "failed" and row["error"]["code"] == "download_failed"
    assert not local_models.model_dir("org/name", SHA).exists()


def test_download_failure_cleans_folder_and_redacts(client, monkeypatch):
    """A failed download leaves no partial files and stores a redacted error."""
    fake_download(monkeypatch, fail=OSError("auth hf_secret123 refused"))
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
    fake_download(monkeypatch)
    fake_router(monkeypatch)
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
    assert entry["kind"] == "embedding" and entry["runtime"] == "llama.cpp"
    assert (entry["revision"], entry["dimensions"], entry["max_input_tokens"]) == (
        SHA,
        384,
        256,
    )
    assert entry["supports_dimensions"] is False and "pricing" not in entry
    assert entry["source_url"] == f"https://huggingface.co/org/name/tree/{SHA}"


CAPS = {"repo_id": "org/name", "revision": SHA}


def add_gguf() -> None:
    folder = local_models.model_dir("org/name", SHA)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model-q8_0.gguf").touch()


@pytest.mark.parametrize(
    ("served", "gguf", "expected"),
    [
        (("org--name@aaaaaaa",), True, None),
        (None, True, "docker compose --profile local-embeddings up -d embeddings"),
        (("other--model@bbbbbbb",), True, "restarting"),
        (("org--name@aaaaaaa",), False, "needs a GGUF re-download"),
    ],
)
def test_local_problem(client, monkeypatch, served, gguf, expected):
    """A served model is usable; a stopped router gives the start command; an unlisted model says it is restarting; a safetensors-only download asks for a GGUF."""
    fake_router(monkeypatch, served=served)
    if gguf:
        add_gguf()
    problem = local_models.local_problem(CAPS)
    assert problem is None if expected is None else expected in problem


def test_count_tokens_asks_the_router(monkeypatch):
    """Token counts come from the router's /tokenize for that model, special tokens included."""
    posts = fake_router(monkeypatch)
    assert local_models.count_tokens("org--name@aaaaaaa", "two words") == 4
    assert posts == [
        {"content": "two words", "model": "org--name@aaaaaaa", "add_special": True}
    ]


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


def test_runtime_lists_the_served_catalog_models(client, monkeypatch):
    """The runtime maps the router's ids back to downloaded catalog models."""
    add_row("ready")
    add_gguf()
    fake_router(monkeypatch, served=("org--name@aaaaaaa", "stray--file@bbbbbbb"))
    assert client.get("/api/v1/embeddings/runtime").json() == {
        "reachable": True,
        "catalog_ids": ["hf:org/name@aaaaaaa"],
        "needs_gguf": [],
    }


def test_safetensors_download_needs_gguf(client, monkeypatch):
    """A ready TEI-era download (no .gguf) is flagged on the models list and in the runtime, never silently served."""
    add_row("ready")
    fake_router(monkeypatch)
    assert client.get("/api/v1/embeddings/models").json()[0]["needs_gguf"] is True
    assert client.get("/api/v1/embeddings/runtime").json()["needs_gguf"] == [
        "hf:org/name@aaaaaaa"
    ]


def test_runtime_unreachable(client, monkeypatch):
    """A stopped router reads as unreachable, never as an error page."""
    fake_router(monkeypatch, served=None)
    assert client.get("/api/v1/embeddings/runtime").json() == {
        "reachable": False,
        "catalog_ids": [],
        "needs_gguf": [],
    }
    status = client.get("/api/v1/settings/status").json()
    assert status["local_embeddings"] == {"reachable": False}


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
