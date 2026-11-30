"""How `run_child` turns a failed partition subprocess into a stored message: fixed cause and fix, never raw exception text."""

import signal
import subprocess
import sys
from types import SimpleNamespace

import pytest

from app.ingestion import partition
from app.ingestion.pipeline import StageError, TransientStageError

CTX = SimpleNamespace(check_cancelled=lambda: None)


def run_script(monkeypatch, tmp_path, script: str, timeout_s: int = 60) -> None:
    """Run `run_child` with the child command replaced by `python -c script` (argv: out_dir)."""
    real = subprocess.Popen
    monkeypatch.setattr(
        partition.subprocess,
        "Popen",
        lambda argv, **kw: real([sys.executable, "-c", script, str(tmp_path)], **kw),
    )
    monkeypatch.setattr(
        partition,
        "get_settings",
        lambda: SimpleNamespace(partition_timeout_s=timeout_s),
    )
    monkeypatch.setattr(partition, "POLL_S", 0.1)
    partition.run_child(CTX, {"out_dir": str(tmp_path), "fmt": "txt"})


def fails_with(error: str) -> str:
    """A child script that records `error` as its exception class (and a secret message) then exits 1."""
    return (
        "import json, sys, pathlib; "
        f"pathlib.Path(sys.argv[1], 'child.json').write_text(json.dumps({{'error': {error!r}}})); "
        "sys.exit(1)"
    )


def test_unreachable_hub_is_transient_and_names_the_cache(monkeypatch, tmp_path):
    """AC10: a missing layout model is a retryable failure whose text says to check network and HF_HOME."""
    with pytest.raises(TransientStageError, match="HF_HOME"):
        run_script(monkeypatch, tmp_path, fails_with("LocalEntryNotFoundError"))


def test_unknown_child_exception_names_only_its_class(monkeypatch, tmp_path):
    """AC10: any other child exception is final and shows its class name, nothing else from the child."""
    with pytest.raises(StageError, match="ValueError") as err:
        run_script(monkeypatch, tmp_path, fails_with("ValueError"))
    assert not isinstance(err.value, TransientStageError)
    assert "worker log" in str(err.value)


def test_child_without_a_record_reports_the_exit_code(monkeypatch, tmp_path):
    """AC10: a child that dies before it can record an error is reported by exit code."""
    with pytest.raises(StageError, match="exit code 3"):
        run_script(monkeypatch, tmp_path, "import sys; sys.exit(3)")


def test_killed_child_hints_at_memory(monkeypatch, tmp_path):
    """AC10: a child killed by a signal gets the out-of-memory cause and the fix."""
    script = f"import os; os.kill(os.getpid(), {int(signal.SIGKILL)})"
    with pytest.raises(StageError, match="memory"):
        run_script(monkeypatch, tmp_path, script)


def test_timeout_names_the_setting(monkeypatch, tmp_path):
    """AC10: a child over the time limit is stopped and the message names PARTITION_TIMEOUT_S."""
    with pytest.raises(StageError, match="PARTITION_TIMEOUT_S"):
        run_script(monkeypatch, tmp_path, "import time; time.sleep(60)", timeout_s=1)
