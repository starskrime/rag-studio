"""The stage modules must import in the API image, which has only base Unstructured (T09 chunking)."""

import subprocess
import sys
from pathlib import Path


def test_importing_the_stages_does_not_import_the_hi_res_stack():
    """The hi_res Unstructured stack is imported only inside the child, so the API process never loads it."""
    code = (
        "import sys; from app.ingestion.pipeline import plan;"
        "assert 'partition' in plan();"
        "heavy = {'torch', 'cv2', 'onnxruntime', 'unstructured_inference', 'unstructured_pytesseract'};"
        "assert not heavy & {m.split('.')[0] for m in sys.modules}"
    )
    subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )
