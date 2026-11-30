"""Partition failures through the real runner: stored message, failed status, retry, recovery after a killed child."""

import subprocess
import sys
import threading
from pathlib import Path

import pytest
from sqlalchemy import select
from test_partition_formats import failure
from test_partition_stage import artifacts, final_dir, run_stage, status

from app.config import get_settings
from app.db import session_scope
from app.ingestion import partition, pipeline
from app.ingestion.partition import run_child
from app.models import StageExecution

pytestmark = pytest.mark.integration
pytest_plugins = ["test_partition_stage"]  # its `pdf` and `child` fixtures


def fails_with(run_id: str, *words: str) -> None:
    """Assert the run failed and its stored message contains every word."""
    assert status(run_id) == "failed"
    assert all(w in failure(run_id)["message"] for w in words)
    assert artifacts(run_id) == []


def test_corrupt_pdf_fails_naming_the_cause(env, sent, pdf):
    """AC10: a PDF that cannot be opened fails the run with a message saying it is not a valid PDF."""
    pdf.write_bytes(b"not a pdf at all")
    fails_with(run_stage(env), "not a valid PDF", "Upload")


def test_encrypted_pdf_fails_naming_the_password(env, sent, pdf, make_pdf):
    """AC10: a password-protected PDF fails the run with a message saying so."""
    pdf.write_bytes(make_pdf(password="secret"))
    fails_with(run_stage(env), "password", "remove")


def test_missing_binaries_fail_naming_both_and_the_rebuild(
    env, sent, pdf, monkeypatch, tmp_path
):
    """AC10: without poppler and tesseract on PATH the run fails naming them and the rebuild command."""
    monkeypatch.setenv("PATH", str(tmp_path))
    fails_with(run_stage(env), "pdftoppm", "tesseract", "docker compose build worker")


def test_retry_after_a_failure_after_the_child_reuses_its_output(
    env, child, monkeypatch
):
    """AC9: the rerun of a run that failed after `partitioned` does not spawn the child again."""
    real = partition.remove_tree
    monkeypatch.setattr(
        partition, "remove_tree", lambda p: (_ for _ in ()).throw(RuntimeError)
    )
    run_id = run_stage(env)
    assert status(run_id) == "failed" and len(child) == 1
    monkeypatch.setattr(partition, "remove_tree", real)
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    assert status(run_id) == "completed" and len(child) == 1


def test_killed_child_fails_with_the_memory_hint_and_retry_completes(
    env, child, monkeypatch
):
    """AC9/AC10: a real child killed by SIGKILL fails the stage; the retry leaves one set of rows and no staging files."""
    canned, real = partition.run_child, subprocess.Popen

    def sleeping_child(argv, **kw):
        proc = real([sys.executable, "-c", "import time; time.sleep(60)"], **kw)
        threading.Timer(0.3, proc.kill).start()
        return proc

    monkeypatch.setattr(partition, "run_child", run_child)
    monkeypatch.setattr(
        partition.shutil, "which", lambda name: name
    )  # child is stubbed
    monkeypatch.setattr(partition.subprocess, "Popen", sleeping_child)
    run_id = run_stage(env)
    fails_with(run_id, "killed", "memory")
    monkeypatch.setattr(partition.subprocess, "Popen", real)
    monkeypatch.setattr(partition, "run_child", canned)
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    assert status(run_id) == "completed" and artifacts(run_id)
    assert len({r.id for r in artifacts(run_id)}) == len(artifacts(run_id))
    assert not list(final_dir(run_id).glob("*.part"))
    assert not (final_dir(run_id).parent / "build").exists()


def test_unreachable_hub_retries_then_fails_with_the_cache_hint(
    env, sent, pdf, monkeypatch, tmp_path
):
    """AC10: with the hub offline and an empty cache the real child fails; the run ends retries_exhausted naming HF_HOME."""
    pytest.importorskip("unstructured")  # the pdf group, worker image only
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("HF_HOME", str(tmp_path / "empty-cache"))
    monkeypatch.setattr(pipeline, "backoff_delay", lambda n, base, cap: 0)
    run_id = run_stage(env)
    assert status(run_id) == "failed"
    with session_scope() as s:
        error = (
            s.scalars(
                select(StageExecution)
                .where(StageExecution.run_id == run_id)
                .order_by(StageExecution.attempt.desc())
            )
            .first()
            .error
        )
    assert error["code"] == "retries_exhausted" and "HF_HOME" in error["message"]


def test_child_env_has_no_secrets_and_a_timeout_kills_the_whole_group(
    env, monkeypatch, tmp_path
):
    """The child never sees OPENAI_API_KEY, and a timeout kills its grandchildren too."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("PARTITION_TIMEOUT_S", "1")
    get_settings.cache_clear()
    monkeypatch.setattr(partition, "POLL_S", 0.1)
    monkeypatch.setattr(partition.shutil, "which", lambda name: name)
    grandchild, seen = tmp_path / "grandchild.pid", tmp_path / "env.txt"
    script = (
        f"import os, subprocess, sys, time\n"
        f"open({str(seen)!r}, 'w').write(os.environ.get('OPENAI_API_KEY', 'absent'))\n"
        f"p = subprocess.Popen(['sleep', '60'])\n"
        f"open({str(grandchild)!r}, 'w').write(str(p.pid))\n"
        f"time.sleep(60)\n"
    )
    real = subprocess.Popen
    monkeypatch.setattr(
        partition.subprocess,
        "Popen",
        lambda argv, **kw: real([sys.executable, "-c", script], **kw),
    )
    ctx = type("Ctx", (), {"check_cancelled": lambda self: None})()
    with pytest.raises(pipeline.StageError, match="longer than"):
        run_child(ctx, {"fmt": "txt", "params": {}})
    assert seen.read_text() == "absent"
    # a killed orphan may linger as a zombie until init reaps it; that is dead
    stat = Path(f"/proc/{grandchild.read_text()}/stat")
    assert not stat.exists() or stat.read_text().split(") ")[-1].startswith("Z")
