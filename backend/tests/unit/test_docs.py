import json
import re
import tomllib
from pathlib import Path

import pytest

from app.main import api
from scripts.export_docs import (
    render_api,
    render_configuration,
    render_readme,
    render_results,
)

REPO = Path(__file__).resolve().parents[3]
DOCS = [REPO / "README.md", *sorted((REPO / "docs").glob("*.md"))]


def _anchors(markdown: str) -> set[str]:
    """GitHub's heading anchors; a repeated heading gets -1, -2, ..."""
    seen: dict[str, int] = {}
    anchors = set()
    prose = re.sub(r"^```.*?^```", "", markdown, flags=re.MULTILINE | re.DOTALL)
    for heading in re.findall(r"^#{1,6} +(.+?) *$", prose, re.MULTILINE):
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading).lower()
        slug = re.sub(r"[^\w\- ]", "", text).replace(" ", "-")
        anchors.add(f"{slug}-{seen[slug]}" if slug in seen else slug)
        seen[slug] = seen.get(slug, 0) + 1
    return anchors


def _broken_links(doc: Path) -> list[str]:
    prose = re.sub(
        r"^```.*?^```|`[^`\n]*`", "", doc.read_text(), flags=re.MULTILINE | re.DOTALL
    )
    links = re.findall(r"\]\(([^)\s]+)", prose)
    links += re.findall(r'(?:href|src)="([^"]+)"', prose)
    broken = []
    for link in links:
        if re.match(r"[a-z][a-z0-9+.-]*:", link):
            continue
        path, _, anchor = link.partition("#")
        target = doc.parent / path if path else doc
        if not target.exists() or (
            anchor and anchor not in _anchors(target.read_text())
        ):
            broken.append(link)
    return broken


@pytest.mark.parametrize("doc", DOCS, ids=lambda d: d.name)
def test_relative_links_and_anchors_resolve(doc):
    """A reader never follows a relative link or anchor to nothing."""
    assert _broken_links(doc) == []


def test_link_check_finds_broken_links(tmp_path):
    """The link check itself reports missing files and anchors, and only those."""
    doc = tmp_path / "a.md"
    doc.write_text(
        "# One `two`: three\n## Same\n## Same\n"
        "[ok](#one-two-three) [ok](a.md#same-1) [ok](https://example.com/x) `[code](no.md)`\n"
        '[bad](gone.md) [bad](#same-2) <img src="gone.png">\n'
    )
    assert _broken_links(doc) == ["gone.md", "#same-2", "gone.png"]


@pytest.mark.parametrize(
    ("name", "render"),
    [
        ("api.md", render_api),
        ("configuration.md", render_configuration),
        ("results.md", render_results),
        ("../README.md", render_readme),
    ],
)
def test_generated_reference_matches_the_code(name, render):
    """A route, setting or result cannot change without its page: rerun scripts/export_docs.py."""
    assert (REPO / "docs" / name).read_text() == render()


def test_version_strings_match():
    """The backend package, the frontend package and the API schema name one version."""
    backend = tomllib.loads((REPO / "backend/pyproject.toml").read_text())
    frontend = json.loads((REPO / "frontend/package.json").read_text())
    assert backend["project"]["version"] == frontend["version"] == api.version


def test_committed_results_come_from_the_real_provider():
    """A fake-AI rehearsal can never be published as the paper results."""
    export = json.loads((REPO / "docs/results/transformer-v1.json").read_text())
    assert export["fake_provider"] is False
    assert export["manifest"]["status"] == "completed"
