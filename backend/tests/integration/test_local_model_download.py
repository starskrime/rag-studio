"""Real Hugging Face download of a small encoder into hf_models (needs network)."""

import pytest

from app import local_models
from app.config import get_settings
from app.db import session_scope
from app.models import LocalEmbeddingModel

pytestmark = pytest.mark.slow
REPO = "CompendiumLabs/bge-small-en-v1.5-gguf"


def test_download_one_gguf(migrated_db, tmp_path, monkeypatch):
    """Preview and the worker task fetch exactly one GGUF and end ready with the router's dims."""
    monkeypatch.setenv("HF_MODELS_DIR", str(tmp_path))
    get_settings.cache_clear()
    # The router watches the real volume, not tmp_path: stand in for it (S15 covers the real one).
    monkeypatch.setattr(
        local_models,
        "served_models",
        lambda: {
            local_models.model_dir(REPO, info["revision"]).name: {
                "n_embd": 384,
                "n_ctx_train": 512,
            }
        },
    )
    monkeypatch.setattr(local_models, "count_tokens", lambda model, text: 1)
    info = local_models.preview(REPO, None)
    with session_scope(write=True) as session:
        row = LocalEmbeddingModel(
            repo_id=REPO,
            revision=info["revision"],
            status="queued",
            progress_bytes=0,
            **{
                k: info[k]
                for k in (
                    "catalog_id",
                    "dimensions",
                    "max_input_tokens",
                    "license",
                    "size_bytes",
                )
            },
        )
        session.add(row)
        session.flush()
        model_id = row.id

    local_models.download_model(model_id)

    with session_scope() as session:
        row = session.get(LocalEmbeddingModel, model_id)
        assert (row.status, row.progress_bytes, row.dimensions) == (
            "ready",
            info["size_bytes"],
            384,
        )
    files = [
        p
        for p in local_models.model_dir(REPO, info["revision"]).rglob("*")
        if p.is_file() and ".cache" not in p.parts
    ]
    assert [p.suffix for p in files] == [".gguf"] and files[0].stat().st_size == info[
        "size_bytes"
    ]
