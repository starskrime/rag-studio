"""Snapshots against real migrations: resolved content, dedupe, immutability of content, no secrets."""

import json
import logging
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.main import app
from app.models import (
    ConfigVersion,
    Document,
    DocumentVersion,
    KnowledgeBase,
    LocalEmbeddingModel,
    Prompt,
    PromptVersion,
    RunSnapshot,
)
from app.pipeline_config import save_version, seed_default_profile
from app.prompts import (
    PURPOSES,
    archive_prompt,
    create_prompt,
    seed_prompts,
    set_default,
)
from app.prompts import save_version as save_prompt
from app.snapshots import KIND_GROUPS, create_snapshot

URL = "/api/v1"
SECRET = "sk-test-SECRET"


@pytest.fixture
def env(migrated_db, storage_root):
    seed_prompts()
    seed_default_profile()
    now = datetime.now(UTC)
    with session_scope(write=True) as s:
        s.add(
            KnowledgeBase(
                id="kb", name="n", name_key="n", created_at=now, updated_at=now
            )
        )
        s.flush()
        for n in ("d1", "d2"):
            s.add(
                Document(
                    id=n,
                    knowledge_base_id="kb",
                    filename=f"{n}.pdf",
                    format="pdf",
                    checksum=n * 32,
                    size_bytes=1,
                    page_count=3,
                    file_path=f"documents/{n}/original.pdf",
                    status="uploaded",
                    created_at=now,
                    updated_at=now,
                )
            )
            s.flush()
            s.add(
                DocumentVersion(
                    id=f"v-{n}",
                    document_id=n,
                    version_number=1,
                    status="uploaded",
                    created_at=now,
                )
            )
        return s.scalar(select(ConfigVersion.id))


def _seed(marker: str) -> dict:
    """The search_text seed with a marker line added to the system text."""
    seed = PURPOSES["search_text"].seed
    return {**seed, "system": f"{seed['system']}\n{marker}"}


def _snap(version_id, **kw):
    kw.setdefault("kind", "ingestion")
    if kw["kind"] == "ingestion":
        kw.setdefault("document_version_id", "v-d1")
    return write_with_retry(
        lambda s: create_snapshot(s, config_version_id=version_id, **kw)
    )


def _canonical(snapshot_id) -> dict:
    with session_scope() as s:
        return s.get(RunSnapshot, snapshot_id).canonical


def _new_version(version_id, mutate) -> str:
    """Save a changed copy of a config version and return the new version id."""

    def save(s):
        v = s.get(ConfigVersion, version_id)
        eff = json.loads(json.dumps(v.effective))
        mutate(eff)
        latest = s.scalar(
            select(func.max(ConfigVersion.revision)).where(
                ConfigVersion.profile_id == v.profile_id
            )
        )
        return save_version(
            s, v.profile_id, effective=eff, note=None, parent_revision=latest
        )[0].id

    return write_with_retry(save)


def test_ingestion_snapshot_holds_resolved_content(env, migration_head):
    """AC10: keys, full prompt text, models, source, code and dependencies are stored and hashed."""
    snap = _snap(env)
    c = _canonical(snap.id)
    assert len(snap.hash) == 64
    assert {
        "schema_version", "kind", "config", "prompts", "models", "pricing",
        "source", "diagnostic", "index_variant_key", "code", "dependencies",
        "schema_versions", "overrides", "index_variant_id",
    } <= c.keys()  # fmt: skip
    assert c["config"]["version_id"] == env and len(c["config"]["hash"]) == 64
    p = c["prompts"]["search_text"]
    assert p["template"]["system"] and p["variable_schema"] and len(p["hash"]) == 64
    assert (
        c["models"]["summarization"]["id"]
        and "capabilities" in c["models"]["summarization"]
    )
    assert c["source"] == {
        "document_id": "d1", "document_version_id": "v-d1",
        "sha256": "d1" * 32, "page_count": 3,
    }  # fmt: skip
    assert c["code"] == {"git_revision": get_settings().git_revision}
    assert c["dependencies"]["pydantic"]
    assert c["schema_versions"]["db_migration_head"] == migration_head
    assert set(c["config"]["effective"]) == set(KIND_GROUPS["ingestion"])


def test_identical_inputs_share_one_row(env):
    """Same inputs give one id and hash (AC10); a different document version gives another."""
    a, b = _snap(env), _snap(env)
    assert a.id == b.id
    other = _snap(env, document_version_id="v-d2")
    assert other.hash != a.hash
    assert (
        _canonical(other.id)["index_variant_key"]
        == _canonical(a.id)["index_variant_key"]
    )
    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(RunSnapshot)) == 2


def test_index_variant_key_follows_index_affecting_inputs(env):
    """AC10b: chunk size and diagnostic change the key, a retrieval-only change does not."""
    base = _canonical(_snap(env).id)["index_variant_key"]
    size = _new_version(env, lambda e: e["chunking"].update(max_characters=5000))
    assert _canonical(_snap(size).id)["index_variant_key"] != base
    top_k = _new_version(env, lambda e: e["retrieval"].update(top_k=3))
    assert _canonical(_snap(top_k).id)["index_variant_key"] == base
    diag = _canonical(_snap(env, diagnostic="raw_text_only").id)
    assert diag["index_variant_key"] != base and diag["diagnostic"] == "raw_text_only"


def test_kind_rules(env, add_variant):
    """Required and rejected inputs per kind are 422; an unknown diagnostic raises."""
    with pytest.raises(ApiError) as e:
        _snap(env, document_version_id=None)
    assert (e.value.status_code, e.value.code) == (422, "document_version_required")
    with pytest.raises(ApiError) as e:
        _snap(env, kind="retrieval")
    assert e.value.status_code == 422
    with pytest.raises(ValueError):
        _snap(env, diagnostic="x")
    add_variant("iv1")
    r = _canonical(_snap(env, kind="retrieval", index_variant_id="iv1").id)
    assert r["index_variant_id"] == "iv1" and "index_variant_key" not in r
    assert set(r["config"]["effective"]) == set(KIND_GROUPS["retrieval"])
    assert set(r["prompts"]) == {"query_rewrite"} and r["source"] is None


def test_retrieval_snapshot_prices_the_variants_embedding_model(env, add_variant):
    """Queries embed with the index variant's model, so the snapshot names and prices it."""

    def price(eff):
        eff["pricing"]["models"]["v-model"] = {
            "input_per_1m": 0.02,
            "output_per_1m": None,
        }

    add_variant("iv-v", embedding_model="v-model", embedding_dimensions=8)
    r = _canonical(
        _snap(_new_version(env, price), kind="retrieval", index_variant_id="iv-v").id
    )
    assert r["models"]["embedding"]["id"] == "v-model"
    assert "v-model" in r["pricing"]["models"]


def test_overrides_and_prompt_ids(env, add_variant):
    """Overrides are applied, recorded and re-validated; prompt ids win and are purpose-checked."""
    add_variant("iv")
    c = _canonical(
        _snap(
            env,
            kind="retrieval",
            index_variant_id="iv",
            overrides={"retrieval": {"top_k": 3}},
        ).id
    )
    assert c["config"]["effective"]["retrieval"]["top_k"] == 3
    assert c["overrides"] == {"retrieval": {"top_k": 3}}
    with pytest.raises(ApiError) as e:
        _snap(
            env,
            kind="retrieval",
            index_variant_id="iv",
            overrides={"retrieval": {"top_k": -1}},
        )
    assert e.value.status_code == 422
    with session_scope() as s:
        other = s.scalar(
            select(PromptVersion.id).join(Prompt).where(Prompt.purpose == "answer")
        )
    with pytest.raises(ApiError) as e:
        _snap(env, prompt_version_ids={"search_text": other})
    assert e.value.status_code == 422
    with session_scope(write=True) as s:
        p = create_prompt(
            s, purpose="search_text", name="Mine", description=None, template=None
        )
        mine = s.scalar(select(PromptVersion.id).where(PromptVersion.prompt_id == p.id))
    got = _canonical(_snap(env, prompt_version_ids={"search_text": mine}).id)
    assert got["prompts"]["search_text"]["version_id"] == mine


def test_snapshot_keeps_prompt_text_after_edit_and_archive(env):
    """AC12 and review focus 4: later prompt edits or archiving never change a stored snapshot."""
    with session_scope() as s:
        vid = s.get(ConfigVersion, env).effective["summarization"]["prompt_version_id"]
        prompt_id = s.get(PromptVersion, vid).prompt_id
    first = _snap(env)
    with session_scope(write=True) as s:
        save_prompt(
            s, prompt_id, template=_seed("changed"),
            restore_from_version_id=None, parent_id=vid, note=None, expected_latest_id=vid,
        )  # fmt: skip
    again = _snap(env)
    assert again.id == first.id
    assert "changed" not in json.dumps(_canonical(first.id))
    with session_scope(write=True) as s:
        other = create_prompt(
            s, purpose="search_text", name="O", description=None, template=None
        )
        set_default(
            s,
            "search_text",
            s.scalar(
                select(PromptVersion.id).where(PromptVersion.prompt_id == other.id)
            ),
        )
        archive_prompt(s, prompt_id)
    assert _snap(env).id == first.id


def test_api_key_never_appears(env, monkeypatch, caplog):
    """AC11: the configured API key is absent from stored JSON, responses and logs."""
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    from app.config import get_settings

    get_settings.cache_clear()
    client = TestClient(app)
    with caplog.at_level(logging.DEBUG):
        snap = _snap(env)
        body = {
            "kind": "ingestion",
            "config_version_id": env,
            "document_version_id": "v-d1",
        }
        preview = client.post(f"{URL}/snapshots/preview", json=body)
        stored = client.get(f"{URL}/snapshots/{snap.id}")
    assert preview.status_code == 200 and stored.status_code == 200
    assert "SECRET" not in json.dumps(_canonical(snap.id))
    assert "SECRET" not in preview.text + stored.text + caplog.text


def test_builder_refuses_a_canonical_holding_the_key(env, monkeypatch):
    """The last-line check raises when the key value reached the dict (here via a prompt)."""
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    from app.config import get_settings

    get_settings.cache_clear()
    with session_scope(write=True) as s:
        p = create_prompt(
            s, purpose="search_text", name="Leaky", description=None,
            template=_seed(SECRET),
        )  # fmt: skip
        leaky = s.scalar(
            select(PromptVersion.id).where(PromptVersion.prompt_id == p.id)
        )
    with pytest.raises(RuntimeError):
        _snap(env, prompt_version_ids={"search_text": leaky})
    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(RunSnapshot)) == 0


def test_preview_embedding_override_changes_the_index_variant_key(env):
    """Choosing an in-app model with dimensions null previews a snapshot that names it and keys a new index variant."""
    write_with_retry(
        lambda s: s.add(
            LocalEmbeddingModel(
                repo_id="org/name",
                revision="a" * 40,
                catalog_id="hf:org/name@aaaaaaa",
                dimensions=384,
                max_input_tokens=512,
                query_prefix="",
                document_prefix="",
                license=None,
                size_bytes=1,
                status="ready",
            )
        )
    )
    body = {
        "kind": "ingestion",
        "config_version_id": env,
        "document_version_id": "v-d1",
    }
    client = TestClient(app)
    plain = client.post(f"{URL}/snapshots/preview", json=body).json()
    ov = {"embedding": {"model": "hf:org/name@aaaaaaa", "dimensions": None}}
    r = client.post(f"{URL}/snapshots/preview", json={**body, "overrides": ov})
    assert r.status_code == 200
    out = r.json()
    assert out["canonical"]["models"]["embedding"]["id"] == "hf:org/name@aaaaaaa"
    assert out["index_variant_key"] != plain["index_variant_key"]


def test_preview_persists_nothing_and_get_404s(env):
    """Preview returns canonical, hash and key without inserting; unknown snapshot is 404."""
    client = TestClient(app)
    r = client.post(
        f"{URL}/snapshots/preview",
        json={
            "kind": "ingestion",
            "config_version_id": env,
            "document_version_id": "v-d1",
        },
    )
    assert r.status_code == 200
    out = r.json()
    assert out["hash"] == _snap(env).hash and out["index_variant_key"]
    assert client.get(f"{URL}/snapshots/nope").status_code == 404
    got = client.get(f"{URL}/snapshots/{_snap(env).id}").json()
    assert got["hash"] == out["hash"] and got["canonical"] == out["canonical"]


def test_pin_sets_the_selector_and_the_key_ignores_the_config_version(env):
    """A pinned prompt is the effective selector, so equal pins give equal index keys and archived pins are 422."""
    with session_scope(write=True) as s:
        ids = []
        for name in ("Pin", "Alt"):
            p = create_prompt(
                s, purpose="search_text", name=name, description=None, template=None
            )
            ids.append(
                (
                    p.id,
                    s.scalar(
                        select(PromptVersion.id).where(PromptVersion.prompt_id == p.id)
                    ),
                )
            )
    (pin_prompt, mine), (_, alt) = ids
    other = _new_version(
        env, lambda e: e["summarization"].update(prompt_version_id=alt)
    )
    pin = {"search_text": mine}
    a = _canonical(_snap(env, prompt_version_ids=pin).id)
    b = _canonical(_snap(other, prompt_version_ids=pin).id)
    assert a["config"]["effective"]["summarization"]["prompt_version_id"] == mine
    assert a["index_variant_key"] == b["index_variant_key"]
    with session_scope(write=True) as s:
        archive_prompt(s, pin_prompt)
    with pytest.raises(ApiError) as e:
        _snap(env, prompt_version_ids=pin)
    assert e.value.status_code == 422
