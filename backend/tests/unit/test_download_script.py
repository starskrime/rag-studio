import hashlib
import importlib.util
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[3] / "examples" / "download_transformer_paper.py"
)
spec = importlib.util.spec_from_file_location("download_transformer_paper", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

PAYLOAD = b"%PDF-1.5 fake paper bytes"


def run(tmp_path, source: Path, sha: str) -> tuple[int, Path]:
    checksum = tmp_path / "paper.sha256"
    checksum.write_text(f"{sha}  paper.pdf\n")
    out = tmp_path / "data" / "paper.pdf"
    code = script.main(
        ["--url", source.as_uri(), "--out", str(out), "--checksum-file", str(checksum)]
    )
    return code, out


def test_mismatch_deletes_file_and_exits_1(tmp_path):
    """A download whose sha256 differs from the stored one is removed and exits 1."""
    src = tmp_path / "src.pdf"
    src.write_bytes(PAYLOAD)
    code, out = run(tmp_path, src, "0" * 64)
    assert code == 1
    assert not out.exists()


def test_matching_checksum_keeps_file_and_second_run_skips_download(tmp_path):
    """A matching file is kept, and a second run succeeds without the source."""
    src = tmp_path / "src.pdf"
    src.write_bytes(PAYLOAD)
    sha = hashlib.sha256(PAYLOAD).hexdigest()
    code, out = run(tmp_path, src, sha)
    assert code == 0
    assert out.read_bytes() == PAYLOAD
    src.unlink()
    code, out = run(tmp_path, src, sha)
    assert code == 0
    assert out.exists()


def test_empty_or_truncated_download_never_kept(tmp_path):
    """A zero-byte download is rejected and leaves no file behind (RF 5)."""
    src = tmp_path / "src.pdf"
    src.write_bytes(b"")
    code, out = run(tmp_path, src, hashlib.sha256(PAYLOAD).hexdigest())
    assert code == 1
    assert not out.exists()
    assert not list(out.parent.glob("*.part"))


def test_unreachable_url_exits_2(tmp_path):
    """A source that cannot be opened is a network error with exit code 2."""
    code, out = run(tmp_path, tmp_path / "nonexistent.pdf", "0" * 64)
    assert code == 2
    assert not out.exists()
