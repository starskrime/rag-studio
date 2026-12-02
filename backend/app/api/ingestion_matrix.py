from fastapi import APIRouter, Response

from app.db import session_scope
from app.experiments.matrix import MatrixIn, launch_matrix, plan_matrix

router = APIRouter(tags=["experiments"])


@router.post("/knowledge-bases/{kb_id}/ingestion-matrix")
def ingestion_matrix(kb_id: str, body: MatrixIn, response: Response) -> dict:
    """Plan prompt x config ingestion variants (200), or launch the missing ones (202)."""
    with session_scope() as session:
        plan = plan_matrix(session, kb_id, body)
    if body.dry_run:
        return plan
    response.status_code = 202
    return launch_matrix(kb_id, body, plan)
