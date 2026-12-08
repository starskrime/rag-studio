import os
import shutil
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.local_models import tei_model_id
from app.pipeline_config import load_catalog

router = APIRouter(tags=["settings"])

CAPABILITIES = (
    "vision",
    "structured_output",
    "supports_temperature",
    "supports_dimensions",
)


@router.get("/settings/status")
def settings_status(session: Annotated[Session, Depends(get_session)]) -> dict:
    """Deployment facts for the Settings screen; no provider call, no key characters, no paths."""
    s = get_settings()
    configured = bool(s.openai_api_key.get_secret_value())
    model_id = tei_model_id()
    return {
        "credentials": {
            "openai_api_key": {"configured": configured},
            "hf_token": {"configured": bool(s.hf_token.get_secret_value())},
        },
        # Catalog membership is all we know; probing the provider needs a billable call.
        "models": [
            {
                "id": m["id"],
                "kind": m["kind"],
                "available": True if configured else None,
                "capabilities": [c for c in CAPABILITIES if m.get(c)],
                "verified": m["verified"],
            }
            for m in load_catalog(session).values()
        ],
        "local_embeddings": {"reachable": model_id is not None, "model_id": model_id},
        "limits": {
            "max_upload_mb": s.max_upload_mb,
            "max_pdf_pages": s.max_pdf_pages,
            "max_concurrency": s.max_concurrency,
            "max_render_dpi": s.max_render_dpi,
        },
        "storage": {
            "db_bytes": os.stat(s.sqlite_path).st_size,
            "artifacts_bytes": sum(
                f.stat().st_size for f in Path(s.storage_root).rglob("*") if f.is_file()
            ),
            "free_bytes": shutil.disk_usage(Path(s.sqlite_path).parent).free,
        },
    }
