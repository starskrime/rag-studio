import ast
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
MARKERS = {"unit", "integration", "slow", "live", "playwright"}
# The card's words: deleting a row must not leave a property unproven.
PROPERTIES = [
    "configuration immutability",
    "prompt versioning",
    "index isolation",
    "original evidence preservation",
    "cancellation",
    "retries",
    "SQLite concurrency",
    "duplicate handling",
    "document deletion",
    "resource cleanup",
    "storage consistency",
    "error recovery",
    "prompt injection defenses",
    "input validation",
    "secret handling",
    "upload restrictions",
    "request limits",
    "knowledge base isolation",
    "complete end-to-end workflows",
    "responsive UI checks",
]


def _rows() -> list[list[str]]:
    lines = (REPO / "docs/test-matrix.md").read_text().splitlines()
    cells = [
        [c.strip().strip("`") for c in ln.strip("|").split("|")]
        for ln in lines
        if ln.startswith("| ")
    ]
    return [c for c in cells[1:] if len(c) == 5 and not c[0].startswith("-")]


def test_every_matrix_row_points_at_a_real_test_and_every_card_property_has_a_row():
    """Every matrix row points at a real test, and every property the card lists has a row."""
    rows = _rows()
    assert {r[0] for r in rows} >= set(PROPERTIES)
    for prop, _, _, target, marker in rows:
        assert marker in MARKERS, f"{prop}: unknown marker {marker}"
        path, name = target.split("::", 1)
        text = (REPO / path).read_text()
        if path.endswith(".py"):
            defs = {
                n.name
                for n in ast.walk(ast.parse(text))
                if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
            }
            assert re.sub(r"\[.*\]$", "", name) in defs, f"{target} is not defined"
        else:
            assert name in text, f"{target} title not found"
