import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).parents[2] / "pyproject.toml"


def test_live_and_slow_registered_and_deselected_by_default():
    """Markers are registered and the default run excludes live, slow and integration."""
    opts = tomllib.loads(PYPROJECT.read_text())["tool"]["pytest"]["ini_options"]
    names = {m.split(":")[0] for m in opts["markers"]}
    assert {"live", "slow", "integration"} <= names
    assert "not live and not slow and not integration" in opts["addopts"]
