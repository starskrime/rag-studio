"""Prompt, version, preview and default routes over a migrated, seeded file DB."""

from datetime import UTC, datetime

import pytest
import tiktoken
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import session_scope
from app.main import app
from app.models import Prompt, PromptVersion
from app.prompts import (
    PURPOSES,
    SAMPLE_VALUES,
    SECURITY_BOUNDARIES,
    content_hash,
    encoding_for,
    seed_prompts,
)

URL = "/api/v1"
SEARCH = PURPOSES["search_text"].seed
ANSWER = PURPOSES["answer"].seed


def _tpl(tag: str, base: dict[str, str] = ANSWER) -> dict[str, str]:
    return {**base, "user": f"{base['user']} {tag}"}


@pytest.fixture
def api(migrated_db, storage_root):
    seed_prompts()
    return TestClient(app)


@pytest.fixture
def make_prompt(api):
    def _make(name="Concise", purpose="answer", template=None) -> dict:
        body = {"purpose": purpose, "name": name, "description": None}
        r = api.post(f"{URL}/prompts", json={**body, "template": template})
        assert r.status_code == 201, r.text
        return r.json()

    return _make


def _default_prompt(api, purpose: str) -> dict:
    items = api.get(f"{URL}/prompts", params={"purpose": purpose}).json()["items"]
    return next(p for p in items if p["default_version_id"])


def _listed(api, **params) -> set[str]:
    return {p["id"] for p in api.get(f"{URL}/prompts", params=params).json()["items"]}


def _versions(api, prompt_id: str) -> list[dict]:
    return api.get(f"{URL}/prompts/{prompt_id}/versions").json()["items"]


def _rows(model) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(model))


def test_defaults_lists_four_purposes(api):
    """AC1: four purposes, four seeded prompts at revision 1, four defaults pointing at them."""
    purposes = api.get(f"{URL}/prompt-purposes").json()
    assert {p["purpose"] for p in purposes} == set(PURPOSES)
    assert {v["name"] for v in purposes[0]["variables"]} <= {
        v.name for d in PURPOSES.values() for v in d.variables
    }
    page = api.get(f"{URL}/prompts").json()
    assert (page["total"], page["limit"], page["offset"]) == (4, 50, 0)
    assert {p["latest_version"]["revision"] for p in page["items"]} == {1}
    defaults = api.get(f"{URL}/prompt-defaults").json()
    assert {d["purpose"] for d in defaults} == set(PURPOSES)
    assert {d["prompt_version_id"] for d in defaults} == {
        p["default_version_id"] for p in page["items"]
    }


def test_create_prompt_201_with_seed_template_when_omitted(api, make_prompt):
    """No template means the purpose seed, stored as revision 1."""
    prompt = make_prompt()
    assert prompt["latest_version"]["revision"] == 1
    assert prompt["default_version_id"] is None
    (version,) = _versions(api, prompt["id"])
    assert version["template"] == ANSWER
    assert version["parent_id"] is None


def test_create_name_taken_409(api, make_prompt):
    """Names are unique per purpose, case-insensitively."""
    make_prompt("Concise")
    r = api.post(f"{URL}/prompts", json={"purpose": "answer", "name": "CONCISE"})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "prompt_name_taken")


def test_unknown_purpose_422(api):
    """A purpose outside the registry is refused with its own code."""
    r = api.post(f"{URL}/prompts", json={"purpose": "nope", "name": "X"})
    assert (r.status_code, r.json()["error"]["code"]) == (422, "unknown_purpose")


def test_save_version_201(api, make_prompt):
    """AC4: an edit answers 201 with revision 2, its note and the parent."""
    prompt = make_prompt()
    body = {"template": _tpl("edited"), "note": "tighten"}
    r = api.post(f"{URL}/prompts/{prompt['id']}/versions", json=body)
    assert r.status_code == 201
    assert (r.json()["revision"], r.json()["note"]) == (2, "tighten")
    assert r.json()["parent_id"] == prompt["latest_version"]["id"]


BAD_TEMPLATES = [
    ("unknown_placeholder", {"user": "{{section_path}} {{original_text}} {{unknown}}"}),
    ("invalid_placeholder", {"user": "{{section_path}} {{original_text}} {{x.y}}"}),
    ("invalid_placeholder", {"user": "{{section_path}} {{original_text}} {{"}),
    ("missing_required_placeholder", {"user": "{{section_path}}"}),
    ("untrusted_in_system", {"system": "Leak {{original_text}}"}),
]


@pytest.mark.parametrize(("code", "override"), BAD_TEMPLATES)
def test_invalid_template_422_issue_codes(api, make_prompt, code, override):
    """AC6: save answers 422 invalid_template with the issue codes, and creates no row."""
    prompt = make_prompt("Search", "search_text", SEARCH)
    versions_before = _rows(PromptVersion)
    r = api.post(
        f"{URL}/prompts/{prompt['id']}/versions",
        json={"template": {**SEARCH, **override}},
    )
    assert (r.status_code, r.json()["error"]["code"]) == (422, "invalid_template")
    assert code in {d["code"] for d in r.json()["error"]["details"]}
    assert _rows(PromptVersion) == versions_before


def test_preview_same_inputs_200_valid_false_same_codes(api):
    """AC6: preview reports exactly the codes a save of that template is refused with."""
    template = {**SEARCH, "system": "Leak {{original_text}} {{unknown}} {{"}
    saved = api.post(
        f"{URL}/prompts",
        json={"purpose": "search_text", "name": "Bad", "template": template},
    )
    r = api.post(
        f"{URL}/prompts/preview", json={"purpose": "search_text", "template": template}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["valid"] is False
    assert body["rendered"] is None
    assert [e["code"] for e in body["errors"]] == [
        d["code"] for d in saved.json()["error"]["details"]
    ]


def test_preview_literal_braces_in_value(api):
    """AC7: a supplied value holding {{x}} and backslashes is rendered literally."""
    value = r"{{section_path}} \1 {x}"
    r = api.post(
        f"{URL}/prompts/preview",
        json={
            "purpose": "search_text",
            "template": SEARCH,
            "variables": {"original_text": value},
        },
    )
    assert value in r.json()["rendered"]["user"]


def test_preview_boundary_last_and_samples_listed_and_approximate(api):
    """AC8: the boundary ends the system text and is counted; unsupplied variables use samples."""
    r = api.post(
        f"{URL}/prompts/preview",
        json={
            "purpose": "search_text",
            "template": SEARCH,
            "variables": {"section_path": "S"},
        },
    ).json()
    boundary = SECURITY_BOUNDARIES["search_text"]
    assert r["valid"] is True
    assert r["fixed_boundary"] == boundary
    assert r["rendered"]["system"].endswith(boundary)
    used = set(r["sample_values_used"])
    assert "section_path" not in used
    assert "original_text" in used
    assert SAMPLE_VALUES["search_text"]["original_text"] in r["rendered"]["user"]
    enc = tiktoken.get_encoding("o200k_base")
    estimate = r["token_estimate"]
    assert estimate["system"] == len(enc.encode(r["rendered"]["system"]))
    assert estimate["total"] == estimate["system"] + estimate["user"]
    assert (estimate["encoding"], estimate["approximate"]) == ("o200k_base", True)
    assert r["token_estimate_unavailable_reason"] is None


def test_preview_by_prompt_version_id_uses_stored_schema(api):
    """Settled call 6: a stored version renders against its own schema, not today's registry."""
    prompt = _default_prompt(api, "answer")
    template = {"system": "Context {{evidence_text}}", "user": "{{question}}"}
    schema = [
        {"name": "question", "required": True, "untrusted": True},
        {"name": "evidence_text", "required": True, "untrusted": False},
    ]
    with session_scope() as s:
        old = PromptVersion(
            prompt_id=prompt["id"],
            revision=2,
            template=template,
            variable_schema=schema,
            content_hash=content_hash(template, schema),
            created_at=datetime.now(UTC),
        )
        s.add(old)
        s.flush()
        version_id = old.id
    by_id = api.post(
        f"{URL}/prompts/preview",
        json={"prompt_version_id": version_id, "variables": {"question": "Q?"}},
    ).json()
    assert by_id["valid"] is True
    assert by_id["rendered"]["user"] == "Q?"
    assert by_id["variables"] == schema
    assert by_id["sample_values_used"] == ["evidence_text"]
    live = api.post(
        f"{URL}/prompts/preview", json={"purpose": "answer", "template": template}
    ).json()
    assert "untrusted_in_system" in {e["code"] for e in live["errors"]}


def test_preview_token_estimate_null_with_reason_when_unavailable(api, monkeypatch):
    """AC8: with no encoding the estimate is null, a reason is given, rendering still works."""

    def offline(name):
        raise OSError("offline")

    monkeypatch.setattr(tiktoken, "get_encoding", offline)
    encoding_for.cache_clear()
    try:
        r = api.post(
            f"{URL}/prompts/preview",
            json={"purpose": "search_text", "template": SEARCH},
        ).json()
    finally:
        encoding_for.cache_clear()
    assert r["token_estimate"] is None
    assert r["token_estimate_unavailable_reason"]
    assert r["rendered"]["user"]


def test_preview_needs_exactly_one_form(api):
    """Both forms at once, or neither, is a validation error."""
    both = {"purpose": "answer", "template": ANSWER, "prompt_version_id": "x"}
    assert api.post(f"{URL}/prompts/preview", json=both).status_code == 422
    assert api.post(f"{URL}/prompts/preview", json={}).status_code == 422


def test_versions_list_newest_first_with_templates(api, make_prompt):
    """History is newest first and carries each full template."""
    prompt = make_prompt()
    api.post(f"{URL}/prompts/{prompt['id']}/versions", json={"template": _tpl("b")})
    items = _versions(api, prompt["id"])
    assert [v["revision"] for v in items] == [2, 1]
    assert items[0]["template"] == _tpl("b")
    assert api.get(f"{URL}/prompt-versions/{items[1]['id']}").json() == items[1]


def test_expected_latest_id_conflict_409_revision_conflict(api, make_prompt):
    """AC13: of two saves from the same base, the second is told to refetch."""
    prompt = make_prompt()
    base = prompt["latest_version"]["id"]
    path = f"{URL}/prompts/{prompt['id']}/versions"
    first = api.post(path, json={"template": _tpl("a"), "expected_latest_id": base})
    second = api.post(path, json={"template": _tpl("b"), "expected_latest_id": base})
    assert first.status_code == 201
    assert (second.status_code, second.json()["error"]["code"]) == (
        409,
        "revision_conflict",
    )
    assert len(_versions(api, prompt["id"])) == 2


def test_restore_route_exclusive_with_template_422(api, make_prompt):
    """A body with both a template and a restore id is refused."""
    prompt = make_prompt()
    r = api.post(
        f"{URL}/prompts/{prompt['id']}/versions",
        json={
            "template": _tpl("x"),
            "restore_from_version_id": prompt["latest_version"]["id"],
        },
    )
    assert (r.status_code, r.json()["error"]["code"]) == (422, "invalid_request")


def test_clone_route_201(api, make_prompt):
    """AC12: cloning answers 201 with a new prompt holding a single revision."""
    prompt = make_prompt()
    r = api.post(f"{URL}/prompts/{prompt['id']}/clone", json={"name": "Copy"})
    assert r.status_code == 201
    assert r.json()["id"] != prompt["id"]
    assert len(_versions(api, r.json()["id"])) == 1


def test_archive_hides_from_default_list_and_include_archived_shows(api, make_prompt):
    """AC11: archive is idempotent, hides the prompt, and blocks new versions."""
    prompt = make_prompt()
    for _ in range(2):
        r = api.post(f"{URL}/prompts/{prompt['id']}/archive")
        assert (r.status_code, r.json()["archived_at"] is not None) == (200, True)
    assert prompt["id"] not in _listed(api)
    assert prompt["id"] in _listed(api, include_archived="true")
    blocked = api.post(
        f"{URL}/prompts/{prompt['id']}/versions", json={"template": _tpl("z")}
    )
    assert (blocked.status_code, blocked.json()["error"]["code"]) == (
        409,
        "prompt_archived",
    )


def test_put_default_switches_and_unknown_purpose_is_422(api, make_prompt):
    """AC9: a version becomes the default; an unknown purpose is 422."""
    prompt = make_prompt()
    version_id = prompt["latest_version"]["id"]
    ok = api.put(
        f"{URL}/prompt-defaults/answer", json={"prompt_version_id": version_id}
    )
    assert (ok.status_code, ok.json()["prompt_version_id"]) == (200, version_id)
    assert (
        api.get(f"{URL}/prompts/{prompt['id']}").json()["default_version_id"]
        == version_id
    )
    unknown = api.put(
        f"{URL}/prompt-defaults/nope", json={"prompt_version_id": version_id}
    )
    assert (unknown.status_code, unknown.json()["error"]["code"]) == (
        422,
        "unknown_purpose",
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/prompts/nope"),
        ("get", "/prompts/nope/versions"),
        ("get", "/prompt-versions/nope"),
        ("post", "/prompts/nope/archive"),
        ("post", "/prompts/nope/clone"),
        ("post", "/prompts/preview"),
    ],
)
def test_unknown_ids_404_envelope_with_correlation_id(api, method, path):
    """Missing ids answer 404 not_found in the standard envelope."""
    body = {"name": "X"} if path.endswith("clone") else {"prompt_version_id": "nope"}
    kwargs = {"json": body} if method == "post" else {}
    r = getattr(api, method)(
        f"{URL}{path}", headers={"X-Correlation-ID": "cid-1"}, **kwargs
    )
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
    assert r.json()["error"]["correlation_id"] == "cid-1"


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_no_update_or_delete_routes_for_versions(api, make_prompt, method):
    """There is no way to edit or remove a version over HTTP."""
    prompt = make_prompt()
    version_id = prompt["latest_version"]["id"]
    for path in (f"/prompt-versions/{version_id}", f"/prompts/{prompt['id']}/versions"):
        assert getattr(api, method)(f"{URL}{path}").status_code in (404, 405)
    assert _rows(Prompt) == 5
