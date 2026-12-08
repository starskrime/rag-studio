"""Hugging Face embedding models: repo checks, hub preview, size limits and folders."""

import json
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx2
from huggingface_hub import HfApi, hf_hub_download
from huggingface_hub.errors import (
    GatedRepoError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
)
from huggingface_hub.utils import filter_repo_objects

from app.config import get_settings
from app.errors import ApiError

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


def preview(repo_id: str, revision: str | None) -> dict:
    """Resolve a repo to one commit and check it is a safe, supported encoder; writes nothing."""
    validate_repo_id(repo_id)
    token = hf_token()
    try:
        info = HfApi(token=token).model_info(
            repo_id, revision=revision, files_metadata=True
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

    sizes = {f.rfilename: f.size or 0 for f in info.siblings}
    if any(name.endswith(".py") for name in sizes):
        raise refuse("The repo ships Python code (remote code), which is not allowed.")
    if (
        not any(name.endswith(".safetensors") for name in sizes)
        or "config.json" not in sizes
    ):
        raise refuse("The repo needs config.json and safetensors weights.")

    with TemporaryDirectory() as tmp:
        config, sbert = (
            json.loads(
                Path(
                    hf_hub_download(
                        repo_id, name, revision=info.sha, local_dir=tmp, token=token
                    )
                ).read_text()
            )
            if name in sizes
            else {}
            for name in ("config.json", "sentence_bert_config.json")
        )
    if "auto_map" in config:
        raise refuse(
            "The model config needs remote code (auto_map), which is not allowed."
        )
    if not (ARCHITECTURES & set(config.get("architectures") or [])) and (
        config.get("model_type") not in MODEL_TYPES
    ):
        raise refuse("Only BERT-family encoder models are supported.")

    license_ = info.card_data.license if info.card_data else None
    return {
        "repo_id": repo_id,
        "revision": info.sha,
        "catalog_id": f"hf:{repo_id}@{info.sha[:7]}",
        "dimensions": config["hidden_size"],
        "max_input_tokens": sbert.get("max_seq_length")
        or config["max_position_embeddings"],
        "size_bytes": sum(
            sizes[n] for n in filter_repo_objects(sizes, allow_patterns=ALLOW_PATTERNS)
        ),
        "license": license_,
        "license_needs_accept": license_ not in OPEN_LICENSES,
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
