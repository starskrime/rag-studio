"""Hugging Face embedding models: repo checks, hub preview, size limits and folders."""

import json
import logging
import re
import shutil
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import httpx2
from huggingface_hub import HfApi, hf_hub_download, snapshot_download
from huggingface_hub.errors import (
    GatedRepoError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
)
from huggingface_hub.utils import filter_repo_objects
from huggingface_hub.utils import tqdm as hf_tqdm
from sqlalchemy import update

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.logging import redact
from app.models import LocalEmbeddingModel

REPO_ID = re.compile(r"^[\w.-]+/[\w.-]+$")
ARCHITECTURES = {
    "BertModel",
    "XLMRobertaModel",
    "RobertaModel",
    "MPNetModel",
    "NomicBertModel",
    "DistilBertModel",
    "ModernBertModel",
}
MODEL_TYPES = {
    "bert",
    "xlm-roberta",
    "roberta",
    "mpnet",
    "nomic_bert",
    "distilbert",
    "modernbert",
}
OPEN_LICENSES = {"apache-2.0", "mit", "bsd-3-clause", "cc-by-4.0"}
# Never *.bin / *.pt: pickled weights can run code on load.
ALLOW_PATTERNS = [
    "*.safetensors",
    "*.json",
    "tokenizer*",
    "*.txt",
    "1_Pooling/*",
    "modules.json",
]
GIB = 1024**3


def refuse(
    message: str, code: str = "unsupported_model", status: int = 422
) -> ApiError:
    return ApiError(code, message, status)


def validate_repo_id(repo_id: str) -> None:
    if (
        not REPO_ID.match(repo_id)
        or ".." in repo_id
        or any(p == "." for p in repo_id.split("/"))
    ):
        raise refuse("Use a Hugging Face repo id like org/name.", "invalid_repo_id")


def hf_token() -> str | None:
    return get_settings().hf_token.get_secret_value() or None


def model_dir(repo_id: str, sha: str) -> Path:
    return Path(get_settings().hf_models_dir) / repo_id.replace("/", "--") / sha


def tei_model_id() -> str | None:
    """What the running TEI serves (its /info is the only truth), or None when it is unreachable."""
    try:
        return httpx.get(
            f"{get_settings().local_embeddings_url}/info", timeout=5
        ).json()["model_id"]
    except (httpx.HTTPError, ValueError, KeyError):
        return None


def tei_problem(caps: dict) -> str | None:
    """None when the running TEI serves this catalog model; otherwise the actionable message."""
    want = f"/data/{caps['repo_id'].replace('/', '--')}/{caps['revision']}"
    if tei_model_id() == want:
        return None
    return (
        f"Start {caps['repo_id']}@{caps['revision'][:7]} to use this index: "
        f"LOCAL_EMBEDDINGS_MODEL={want.removeprefix('/data/')} "
        "docker compose --profile local-embeddings up -d embeddings"
    )


def preview(repo_id: str, revision: str | None) -> dict:
    """Resolve a repo to one commit and check it is a safe, supported encoder; writes nothing."""
    validate_repo_id(repo_id)
    token = hf_token()
    try:
        info = HfApi(token=token).model_info(
            repo_id, revision=revision, files_metadata=True
        )
        sizes = {f.rfilename: f.size or 0 for f in info.siblings}
        if any(name.endswith(".py") for name in sizes):
            raise refuse(
                "The repo ships Python code (remote code), which is not allowed."
            )
        if (
            not any(name.endswith(".safetensors") for name in sizes)
            or "config.json" not in sizes
        ):
            raise refuse("The repo needs config.json and safetensors weights.")

        with TemporaryDirectory() as tmp:
            config, sbert, st_config = (
                json.loads(
                    Path(
                        hf_hub_download(
                            repo_id, name, revision=info.sha, local_dir=tmp, token=token
                        )
                    ).read_text()
                )
                if name in sizes
                else {}
                for name in (
                    "config.json",
                    "sentence_bert_config.json",
                    "config_sentence_transformers.json",
                )
            )
    # GatedRepoError subclasses RepositoryNotFoundError, so it goes first.
    except GatedRepoError:
        raise refuse(
            "This repo is gated: accept its terms on Hugging Face and set HF_TOKEN.",
            "gated_repo",
        ) from None
    except (RepositoryNotFoundError, RevisionNotFoundError):
        raise refuse(
            f"{repo_id} (or that revision) does not exist.", "not_found", 404
        ) from None
    except httpx2.HTTPError:
        raise refuse(
            "Hugging Face is unreachable. Retry later.", "hub_unreachable", 502
        ) from None

    if "auto_map" in config:
        raise refuse(
            "The model config needs remote code (auto_map), which is not allowed."
        )
    if not (ARCHITECTURES & set(config.get("architectures") or [])) and (
        config.get("model_type") not in MODEL_TYPES
    ):
        raise refuse("Only BERT-family encoder models are supported.")

    # DistilBERT names the width "dim"; the rest of the family "hidden_size".
    dimensions = config.get("hidden_size") or config.get("dim")
    max_input_tokens = sbert.get("max_seq_length") or config.get(
        "max_position_embeddings"
    )
    if not (dimensions and max_input_tokens):
        raise refuse("The model config does not state its width and input length.")
    license_ = info.card_data.license if info.card_data else None
    # e5-style models are trained with these prefixes; sentence-transformers names the document one either way.
    prompts = st_config.get("prompts") or {}
    return {
        "repo_id": repo_id,
        "revision": info.sha,
        "catalog_id": f"hf:{repo_id}@{info.sha[:7]}",
        "dimensions": dimensions,
        "max_input_tokens": max_input_tokens,
        "size_bytes": sum(
            sizes[n] for n in filter_repo_objects(sizes, allow_patterns=ALLOW_PATTERNS)
        ),
        "license": license_,
        "license_needs_accept": license_ not in OPEN_LICENSES,
        "query_prefix": prompts.get("query", ""),
        "document_prefix": prompts.get("document") or prompts.get("passage") or "",
        "gated": bool(info.gated),
    }


def check_limits(size: int, used: int) -> None:
    """Refuse a download over the total models cap or one that would leave too little disk."""
    settings = get_settings()
    if used + size > settings.local_models_max_gb * GIB:
        raise refuse(
            f"Local models would exceed the {settings.local_models_max_gb} GB cap. Delete one first.",
            "models_cap",
            507,
        )
    free = shutil.disk_usage(settings.hf_models_dir).free
    if size > free - settings.local_models_min_free_gb * GIB:
        raise refuse(
            f"Not enough disk: keep {settings.local_models_min_free_gb} GB free after the download.",
            "disk_full",
            507,
        )


def set_row(model_id: str, **values) -> None:
    write_with_retry(
        lambda s: s.execute(
            update(LocalEmbeddingModel)
            .where(LocalEmbeddingModel.id == model_id)
            .values(**values, updated_at=datetime.now(UTC))
        )
    )


def download_model(model_id: str) -> None:
    """Worker task: fetch the safetensors set into hf_models, reporting bytes as they arrive."""
    with session_scope() as session:
        row = session.get(LocalEmbeddingModel, model_id)
        repo_id, revision, size = row.repo_id, row.revision, row.size_bytes
    folder = model_dir(repo_id, revision)
    set_row(model_id, status="downloading", progress_bytes=0)
    lock, done, last = threading.Lock(), [0], [0.0]

    class Progress(hf_tqdm):
        # snapshot_download makes one bytes bar shared by its download threads; disabled bars
        # keep n at 0, so count the bytes here and write them at most once a second.
        def __init__(self, *args, name=None, **kwargs):
            self.is_bytes = name == "huggingface_hub.snapshot_download"
            super().__init__(*args, name=name, **kwargs)

        def update(self, n=1):
            super().update(n)
            if not self.is_bytes:
                return
            with lock:
                done[0] += n or 0
                if time.monotonic() - last[0] < 1:
                    return
                last[0] = time.monotonic()
                progress = done[0]
            set_row(model_id, progress_bytes=progress)

    try:
        snapshot_download(
            repo_id,
            revision=revision,
            local_dir=str(folder),
            token=hf_token(),
            allow_patterns=ALLOW_PATTERNS,
            tqdm_class=Progress,
        )
    except Exception as exc:
        shutil.rmtree(folder, ignore_errors=True)
        correlation_id = uuid.uuid4().hex
        logging.getLogger(__name__).exception(
            "model download failed", extra={"correlation_id": correlation_id}
        )
        error = {
            "code": "download_failed",
            "message": redact(str(exc)),
            "correlation_id": correlation_id,
        }
        set_row(model_id, status="failed", error=error)
        return
    set_row(model_id, status="ready", progress_bytes=size, error=None)
