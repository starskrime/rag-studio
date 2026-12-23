import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

PYPROJECT = Path(__file__).parents[2] / "pyproject.toml"


def test_live_and_slow_registered_and_deselected_by_default():
    """Markers are registered and the default run excludes live, slow and integration."""
    opts = tomllib.loads(PYPROJECT.read_text())["tool"]["pytest"]["ini_options"]
    names = {m.split(":")[0] for m in opts["markers"]}
    assert {"live", "slow", "integration"} <= names
    assert "not live and not slow and not integration" in opts["addopts"]


def test_integration_selection_never_includes_live_tests():
    """`pytest -m integration` must not make paid calls when a real key is set."""
    collected = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "tests/integration"]
        + ["-m", "integration and live"],
        check=False,
        cwd=PYPROJECT.parent,
        capture_output=True,
        text=True,
    )
    assert collected.returncode == pytest.ExitCode.NO_TESTS_COLLECTED, collected.stdout
