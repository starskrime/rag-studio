"""The partition module must import in the API image, which has no Unstructured."""

import subprocess
import sys
from pathlib import Path


def test_importing_the_stage_module_does_not_import_unstructured():
    """Unstructured is imported only inside the child, so the API process never loads it."""
    code = (
        "import sys; from app.ingestion.pipeline import plan;"
        "assert 'partition' in plan();"
        "assert not any(m.split('.')[0] == 'unstructured' for m in sys.modules)"
    )
    subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )
