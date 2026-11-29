#!/usr/bin/env python3
"""Write the ```svg block under section 19 of RAG_STUDIO_SPEC.md to docs/mockups/pipeline-original.svg."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    spec = (ROOT / "RAG_STUDIO_SPEC.md").read_bytes().decode("utf-8")
    section = spec.split("\n## 19.", 1)[1].split("\n## 20.", 1)[0]
    blocks = re.findall(r"```svg\n(.*?)\n```", section, re.DOTALL)
    if len(blocks) != 1:
        print(f"expected one svg block in section 19, found {len(blocks)}", file=sys.stderr)
        return 1
    out = ROOT / "docs" / "mockups" / "pipeline-original.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blocks[0].encode("utf-8"))
    print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
