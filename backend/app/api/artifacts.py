from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.db import session_scope
from app.errors import ApiError
from app.models import Artifact
from app.storage import safe_path

router = APIRouter(tags=["artifacts"])

SERVED_MIMES = {"image/png", "image/jpeg", "application/json"}


def artifact_file(row: Artifact) -> Path:
    """The stored file of an artifact row, or the 410 when the row points nowhere usable."""
    try:
        path = safe_path(row.relative_path)
    except ValueError:
        path = None
    if path is None or not path.is_file():
        raise ApiError("artifact_unavailable", "The artifact file is gone.", 410)
    return path


@router.get("/artifacts/{artifact_id}")
def read_artifact(artifact_id: str) -> FileResponse:
    """Serve one partition artifact by row id; the id is only a key, never part of a path."""
    # Short session: it must not stay open while the file streams.
    with session_scope() as session:
        row = session.get(Artifact, artifact_id)
        if row is None or row.mime not in SERVED_MIMES:
            raise ApiError("artifact_not_found", "No such artifact.", 404)
        session.expunge(row)
    return FileResponse(
        artifact_file(row),
        media_type=row.mime,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=31536000, immutable",
            "ETag": f'"{row.sha256}"',
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )
