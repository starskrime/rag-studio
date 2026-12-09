"""Hugging Face embedding models: repo checks, hub preview, size limits and folders."""

import json
import logging
import re
import shutil
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import httpx2
from huggingface_hub import HfApi, hf_hub_download
from huggingface_hub.errors import (
    GatedRepoError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
)
from huggingface_hub.utils import tqdm as hf_tqdm
from sqlalchemy import update

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.logging import redact
from app.models import LocalEmbeddingModel

REPO_ID = re.compile(r"^[\w.-]+/[\w.-]+$")
# GGUF general.architecture of the BERT-family encoders llama.cpp embeds.
ARCHITECTURES = {"bert", "nomic-bert", "jina-bert-v2"}
OPEN_LICENSES = {"apache-2.0", "mit", "bsd-3-clause", "cc-by-4.0"}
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
    return (
        Path(get_settings().hf_models_dir) / f"{repo_id.replace('/', '--')}@{sha[:7]}"
    )


def gguf_file(sizes: dict[str, int]) -> str | None:
    """The one .gguf to serve: Q8_0 (near-lossless), else F16, else the smallest."""
    names = sorted(n for n in sizes if n.lower().endswith(".gguf"))
    for quant in ("q8_0", "f16"):
        if match := next((n for n in names if quant in n.lower()), None):
            return match
    return min(names, key=sizes.__getitem__, default=None)


def served_models() -> dict[str, dict | None] | None:
    """The llama.cpp router's model ids with their meta (None until loaded), or None when it is unreachable."""
    try:
        data = httpx.get(
            f"{get_settings().local_embeddings_url}/v1/models", timeout=5
        ).json()["data"]
    except (httpx.HTTPError, ValueError, KeyError):
        return None
    return {m["id"]: m.get("meta") for m in data}


def needs_gguf(repo_id: str, sha: str) -> bool:
    """A download from the TEI era holds safetensors only, which llama.cpp cannot serve."""
    return not any(model_dir(repo_id, sha).glob("*.gguf"))


def local_problem(caps: dict) -> str | None:
    """None when the router serves this catalog model; otherwise the actionable message."""
    if needs_gguf(caps["repo_id"], caps["revision"]):
        return (
            f"{caps['repo_id']}@{caps['revision'][:7]} needs a GGUF re-download: it was downloaded "
            "as safetensors for the old TEI server. Delete it and download a GGUF build on the Embeddings page."
        )
    served = served_models()
    if served is None:
        return (
            "The local embeddings server is not running: "
            "docker compose --profile local-embeddings up -d embeddings"
        )
    if model_dir(caps["repo_id"], caps["revision"]).name not in served:
        return (
            f"{caps['repo_id']}@{caps['revision'][:7]} is not served: the embeddings server "
            "is restarting to pick up model changes; retry in a few seconds, or re-download it if it was deleted."
        )
    return None


def count_tokens(router_id: str, text: str) -> int:
    """Tokens the router's model sees for text, [CLS]/[SEP] included (its own tokenizer, so counts match)."""
    response = httpx.post(
        f"{get_settings().local_embeddings_url}/tokenize",
        json={"content": text, "model": router_id, "add_special": True},
        timeout=60,
    )
    response.raise_for_status()
    return len(response.json()["tokens"])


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
        file = gguf_file(sizes)
        if not file:
            raise refuse("The repo has no GGUF file for llama.cpp to serve.")
        st_config = {}
        if "config_sentence_transformers.json" in sizes:
            with TemporaryDirectory() as tmp:
                st_config = json.loads(
                    Path(
                        hf_hub_download(
                            repo_id,
                            "config_sentence_transformers.json",
                            revision=info.sha,
                            local_dir=tmp,
                            token=token,
                        )
                    ).read_text()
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

    gguf = info.gguf or {}
    if gguf.get("architecture") not in ARCHITECTURES:
        raise refuse("Only BERT-family embedding models in GGUF are supported.")
    license_ = info.card_data.license if info.card_data else None
    # e5-style models are trained with these prefixes; sentence-transformers names the document one either way.
    prompts = st_config.get("prompts") or {}
    return {
        "repo_id": repo_id,
        "revision": info.sha,
        "catalog_id": f"hf:{repo_id}@{info.sha[:7]}",
        "file": file,
        # The hub's GGUF summary has no width: task 3 reads n_embd from the llama.cpp router.
        "dimensions": 0,
        "max_input_tokens": gguf["context_length"],
        "size_bytes": sizes[file],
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
    """Worker task: fetch the one GGUF file into hf_models, reporting bytes as they arrive."""
    with session_scope() as session:
        row = session.get(LocalEmbeddingModel, model_id)
        repo_id, revision, size = row.repo_id, row.revision, row.size_bytes
    folder = model_dir(repo_id, revision)
    set_row(model_id, status="downloading", progress_bytes=0)
    done, last = [0], [0.0]

    class Progress(hf_tqdm):
        # Disabled bars keep n at 0, so count the bytes here and write them at most once a second.
        def update(self, n=1):
            super().update(n)
            done[0] += n or 0
            if time.monotonic() - last[0] >= 1:
                last[0] = time.monotonic()
                set_row(model_id, progress_bytes=done[0])

    try:
        info = HfApi(token=hf_token()).model_info(
            repo_id, revision=revision, files_metadata=True
        )
        hf_hub_download(
            repo_id,
            gguf_file({f.rfilename: f.size or 0 for f in info.siblings}),
            revision=revision,
            local_dir=folder,
            token=hf_token(),
            tqdm_class=Progress,
        )
        # ponytail: poll for 60 s (the router restarts ~5 s after a new GGUF), a push signal if that proves flaky.
        for _ in range(60):
            if folder.name in (served_models() or {}):
                break
            time.sleep(1)
        else:
            raise RuntimeError(
                f"the embeddings server did not list {folder.name} within 60 s; is it running?"
            )
        count_tokens(
            folder.name, "x"
        )  # loads the model, so /v1/models carries its meta
        meta = served_models()[folder.name]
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
    set_row(
        model_id,
        status="ready",
        progress_bytes=size,
        error=None,
        dimensions=meta["n_embd"],
        max_input_tokens=meta["n_ctx_train"],
    )
