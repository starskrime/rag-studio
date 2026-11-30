"""Test stages, registered only under RAG_TEST_STAGES (APP_ENV=test).

Behaviour is steered by `<storage_root>/test-stages/<stage>.json` so a worker in another
process can be controlled: `transient_failures`, `fail`, `items` + `sleep_s`.
While it sleeps, the stage leaves `<stage>.sleeping.<pid>`: a lock-free point where a test may freeze it.
"""

import hashlib
import json
import os
import time
from pathlib import Path

from app.config import get_settings
from app.ingestion.pipeline import (
    STAGES,
    StageContext,
    StageResult,
    TransientStageError,
)


def _fake_stage(name: str):
    def stage(ctx: StageContext) -> StageResult:
        root = Path(get_settings().storage_root)
        control_file = root / "test-stages" / f"{name}.json"
        control = json.loads(control_file.read_text()) if control_file.exists() else {}
        if ctx.attempt <= control.get("transient_failures", 0):
            raise TransientStageError(f"{name} flaked")
        if control.get("fail"):
            raise ValueError(f"{name} was told to fail")
        start = (ctx.checkpoint or {}).get("done", 0)
        for i in range(start, control.get("items", 0)):
            ctx.check_cancelled()
            (control_file.parent / f"{name}.sleeping.{os.getpid()}").touch()
            time.sleep(control.get("sleep_s", 0))
            ctx.save_checkpoint({"done": i + 1})
            ctx.emit(
                "chunk.progress", {"stage": name, "done": i + 1, "pid": os.getpid()}
            )
        config = ctx.snapshot["config"]["effective"]
        body = json.dumps(
            {
                "stage": name,
                "config_version_id": ctx.snapshot["config"]["version_id"],
                "config_hash": ctx.snapshot["config"]["hash"],
                "search_text_version_id": ctx.snapshot["prompts"]["search_text"][
                    "version_id"
                ],
                "chunking": config.get("chunking"),
            },
            sort_keys=True,
        ).encode()
        ctx.artifact_dir.mkdir(parents=True, exist_ok=True)
        target = ctx.artifact_dir / "result.json"
        temp = target.with_suffix(".part")
        temp.write_bytes(body)
        os.replace(temp, target)
        ref = {
            "kind": "test_result",
            "path": str(target.relative_to(root)),
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
        }
        return StageResult(
            counts={"items": control.get("items", 0)}, artifact_refs=[ref]
        )

    return stage


FAKE_STAGES = {
    name: _fake_stage(name)
    for name in (
        "partition",
        "chunk",
        "classify",
        "prepare_documents",
        "embed",
        "index",
        "validate",
    )
}
STAGES.update(FAKE_STAGES)
