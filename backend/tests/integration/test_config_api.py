"""Configuration routes over a migrated, seeded file DB."""

import pytest
from fastapi.testclient import TestClient

from app import pipeline_config as pc
from app.db import dispose_engine
from app.main import app
from app.pipeline_config import seed_default_profile
from app.prompts import seed_prompts

URL = "/api/v1"
MISSING = "00000000-0000-0000-0000-000000000000"


@pytest.fixture
def api(migrated_db, storage_root):
    seed_prompts()
    seed_default_profile()
    return TestClient(app)


@pytest.fixture
def default_profile(api) -> dict:
    return next(p for p in api.get(f"{URL}/config-profiles").json()["items"])


def _latest_effective(api, profile: dict) -> dict:
    return api.get(f"{URL}/config-versions/{profile['latest_version_id']}").json()[
        "effective"
    ]


def _save(api, profile_id: str, effective: dict, parent_revision: int, **extra):
    return api.post(
        f"{URL}/config-profiles/{profile_id}/versions",
        json={"effective": effective, "parent_revision": parent_revision, **extra},
    )


def test_schema_documents_every_group_with_defaults(api):
    """AC2: the schema route gives the form renderer everything, defaults filled."""
    body = api.get(f"{URL}/config-schema").json()
    assert {
        "schema_version",
        "json_schema",
        "groups",
        "ui_fields",
        "defaults",
        "index_affecting_paths",
        "model_catalog",
    } <= body.keys()
    assert {g["key"] for g in body["groups"]} == set(body["defaults"])
    assert all(g["title"] for g in body["groups"])
    assert body["defaults"]["generation"]["prompt_version_id"]
    assert "chunking.chunk_size" in body["index_affecting_paths"]
    assert "retrieval.top_k" not in body["index_affecting_paths"]
    assert all(f["description"] for f in body["ui_fields"])
    assert body["model_catalog"]


def test_create_profile_overlays_defaults_and_rejects_a_duplicate_name(api):
    """A new profile starts at revision 1 with the request laid over the defaults."""
    r = api.post(
        f"{URL}/config-profiles",
        json={"name": "tuned", "effective": {"retrieval": {"top_k": 9}}},
    )
    assert r.status_code == 201
    assert r.json()["latest_revision"] == 1
    assert _latest_effective(api, r.json())["retrieval"]["top_k"] == 9
    dup = api.post(f"{URL}/config-profiles", json={"name": "tuned"})
    assert (
        dup.status_code == 409 and dup.json()["error"]["code"] == "profile_name_taken"
    )
    assert api.post(f"{URL}/config-profiles", json={"name": " "}).status_code == 422


def test_save_is_201_then_200_for_identical_content(api, default_profile):
    """AC3: a changed save appends a revision, the same content returns the same row."""
    eff = _latest_effective(api, default_profile)
    eff["retrieval"]["top_k"] = 7
    first = _save(api, default_profile["id"], eff, 1, note="more")
    assert first.status_code == 201 and first.json()["revision"] == 2
    again = _save(api, default_profile["id"], eff, 2)
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    stale = _save(api, default_profile["id"], eff, 1)
    assert (
        stale.status_code == 409
        and stale.json()["error"]["code"] == "revision_conflict"
    )
    listed = api.get(f"{URL}/config-profiles/{default_profile['id']}/versions").json()
    assert [v["revision"] for v in listed["items"]] == [2, 1] and listed["total"] == 2


def test_invalid_save_lists_every_path_and_stores_nothing(api, default_profile):
    """AC4: a 422 names each bad path together and no revision is added."""
    eff = _latest_effective(api, default_profile)
    eff["bogus"] = 1
    eff["chunking"] = {"strategy": "recursive", "chunk_size": 100, "chunk_overlap": 500}
    r = _save(api, default_profile["id"], eff, 1)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert len(r.json()["error"]["details"]) >= 2
    assert (
        api.get(f"{URL}/config-profiles/{default_profile['id']}/versions").json()[
            "total"
        ]
        == 1
    )


def test_validate_answers_200_with_errors_and_disabled_fields(api, monkeypatch):
    """AC6: validate never 4xxs; it reports invalid configs and disabled fields."""
    bad = api.post(
        f"{URL}/config/validate",
        json={
            "effective": {
                "chunking": {
                    "strategy": "recursive",
                    "chunk_size": 100,
                    "chunk_overlap": 500,
                }
            }
        },
    )
    assert bad.status_code == 200 and bad.json()["valid"] is False
    assert bad.json()["errors"]
    catalog = {k: dict(v) for k, v in pc.static_catalog().items()}
    model = api.get(f"{URL}/config-schema").json()["defaults"]["generation"]["model"]
    catalog[model]["supports_temperature"] = False
    monkeypatch.setattr(pc, "load_catalog", lambda session: catalog)
    ok = api.post(f"{URL}/config/validate", json={"effective": {}}).json()
    assert ok["valid"] is True
    assert any(d["path"] == "generation.temperature" for d in ok["disabled_fields"])


def test_wrong_purpose_selector_names_search_text(api, default_profile):
    """AC7: a selector pointing at another purpose's version is a 422 naming both."""
    eff = _latest_effective(api, default_profile)
    answer_id = eff["generation"]["prompt_version_id"]
    eff["summarization"]["prompt_version_id"] = answer_id
    r = _save(api, default_profile["id"], eff, 1)
    assert r.status_code == 422
    assert "search_text" in r.text


def test_compare_flags_index_changes_and_404s(api, default_profile):
    """AC8: compare lists changes with per-change and top-level index flags."""
    eff = _latest_effective(api, default_profile)
    eff["retrieval"]["top_k"] = 3
    eff["chunking"]["max_characters"] = 3500
    v2 = _save(api, default_profile["id"], eff, 1).json()
    r = api.get(
        f"{URL}/config-versions/compare",
        params={"a": default_profile["latest_version_id"], "b": v2["id"]},
    ).json()
    by_path = {c["path"]: c for c in r["changes"]}
    assert by_path["retrieval.top_k"]["requires_new_index_variant"] is False
    assert by_path["chunking.max_characters"]["requires_new_index_variant"] is True
    assert r["requires_new_index_variant"] is True
    missing = api.get(
        f"{URL}/config-versions/compare", params={"a": v2["id"], "b": MISSING}
    )
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
    assert api.get(f"{URL}/config-versions/{MISSING}").status_code == 404


def test_reset_and_clone(api, default_profile):
    """AC9: reset appends the defaults; clone starts a new profile at revision 1."""
    eff = _latest_effective(api, default_profile)
    eff["retrieval"]["top_k"] = 3
    _save(api, default_profile["id"], eff, 1)
    reset = api.post(f"{URL}/config-profiles/{default_profile['id']}/reset")
    assert reset.status_code == 201 and reset.json()["revision"] == 3
    assert (
        reset.json()["effective"] == api.get(f"{URL}/config-schema").json()["defaults"]
    )
    again = api.post(f"{URL}/config-profiles/{default_profile['id']}/reset")
    assert again.status_code == 200 and again.json()["id"] == reset.json()["id"]
    clone = api.post(
        f"{URL}/config-profiles/{default_profile['id']}/clone",
        json={"name": "copy", "from_revision": 2},
    )
    assert clone.status_code == 201
    assert clone.json()["parent_profile_id"] == default_profile["id"]
    assert _latest_effective(api, clone.json())["retrieval"]["top_k"] == 3
    gone = api.post(f"{URL}/config-profiles/{MISSING}/clone", json={"name": "x"})
    assert gone.status_code == 404 and gone.json()["error"]["correlation_id"]


def test_settings_survive_engine_disposal(api, default_profile):
    """Spec 20: a saved version is read back from disk by a fresh engine."""
    eff = _latest_effective(api, default_profile)
    eff["retrieval"]["top_k"] = 11
    saved = _save(api, default_profile["id"], eff, 1).json()
    dispose_engine()
    fresh = TestClient(app)
    back = fresh.get(f"{URL}/config-versions/{saved['id']}").json()
    assert (
        back["effective"]["retrieval"]["top_k"] == 11 and back["hash"] == saved["hash"]
    )


def test_schema_has_per_strategy_chunking_units(api):
    """Each chunking strategy's overlap field carries its own unit, shown only for that strategy."""
    fields = api.get(f"{URL}/config-schema").json()["ui_fields"]
    unit = {
        f["variants"][0]: f["unit"] for f in fields if f["path"] == "chunking.overlap"
    }
    assert (unit["count"], unit["basic"]) == ("count", "characters")


def test_retrieval_preview_accepts_an_index_variant_id(
    api, default_profile, add_variant
):
    """The retrieval preview takes index_variant_id instead of rejecting it as an extra field."""
    add_variant("iv1")
    r = api.post(
        f"{URL}/snapshots/preview",
        json={
            "kind": "retrieval",
            "config_version_id": default_profile["latest_version_id"],
            "index_variant_id": "iv1",
        },
    )
    assert r.status_code == 200
