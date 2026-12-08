"""Real Hugging Face download of a small encoder into hf_models (needs network)."""

import pytest

from app import local_models
from app.config import get_settings
from app.db import session_scope
from app.models import LocalEmbeddingModel

pytestmark = pytest.mark.slow
REPO = "sentence-transformers/paraphrase-MiniLM-L3-v2"


def test_download_minilm_l3(migrated_db, tmp_path, monkeypatch):
    """Preview and the worker task fetch only safetensors weights and end ready."""
    monkeypatch.setenv("HF_MODELS_DIR", str(tmp_path))
    get_settings.cache_clear()
    info = local_models.preview(REPO, None)
    assert info["dimensions"] == 384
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
        assert (row.status, row.progress_bytes) == ("ready", info["size_bytes"])
    folder = local_models.model_dir(REPO, info["revision"])
    assert (folder / "model.safetensors").exists()
    assert not list(folder.rglob("*.bin")) and not list(folder.rglob("*.onnx"))
