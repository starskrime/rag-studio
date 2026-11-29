#!/usr/bin/env python3
"""Download "Attention Is All You Need" and verify it against a stored sha256.

Exit codes: 0 ok, 1 checksum mismatch or empty download (file deleted), 2 network error.
"""

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
# v7 is the latest version on https://arxiv.org/abs/1706.03762 (read 2026-11-29).
URL = "https://arxiv.org/pdf/1706.03762v7"
LISTING = "https://arxiv.org/abs/1706.03762v7"
TITLE = "Attention Is All You Need"
AUTHORS = (
    "Ashish Vaswani, Noam Shazeer, Niki Parmar, Jakob Uszkoreit, "
    "Llion Jones, Aidan N. Gomez, Lukasz Kaiser, Illia Polosukhin"
)


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=HERE / "data" / "attention-is-all-you-need.pdf")
    p.add_argument("--url", default=URL, help="source URL (file:// accepted, for tests)")
    p.add_argument("--checksum-file", type=Path, default=HERE / "transformer-paper.sha256")
    args = p.parse_args(argv)

    expected = args.checksum_file.read_text().split()[0].lower()
    print(f"title:   {TITLE}\nauthors: {AUTHORS}\nlisting: {LISTING}\npdf:     {args.url}")

    if args.out.exists() and sha256_of(args.out) == expected:
        print(f"sha256:  {expected} (already present, not downloaded)")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    part = args.out.with_name(args.out.name + ".part")
    try:
        with urllib.request.urlopen(args.url, timeout=60) as resp:
            part.write_bytes(resp.read())
    except (OSError, ValueError) as exc:  # URLError and HTTPError are OSErrors
        part.unlink(missing_ok=True)
        print(f"network error: {exc}", file=sys.stderr)
        return 2

    actual = sha256_of(part)
    print(f"sha256:  {actual}")
    if part.stat().st_size == 0 or actual != expected:
        part.unlink()
        args.out.unlink(missing_ok=True)
        print(f"checksum mismatch (expected {expected}); file deleted", file=sys.stderr)
        return 1
    part.replace(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
